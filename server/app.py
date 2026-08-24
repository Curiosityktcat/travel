"""旅行采集 API。启动方式：``flask --app server.app run``。"""

from __future__ import annotations

import json
import hashlib
import io
import math
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import requests as http_requests
from flask import Flask, Response, g, jsonify, redirect, request, send_file, send_from_directory, session
from flask.sessions import SecureCookieSessionInterface
from werkzeug.security import check_password_hash, generate_password_hash

from . import storage
from .db import connect
from .init_db import init_database
from .mailer import send_verification_email
from .ratelimit import consume as consume_rate_limit
from .worker import start_worker


SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SAFE_SEGMENT_PATTERN = re.compile(r"[^0-9A-Za-z._\-\u4e00-\u9fff]+")
CAPTURE_KINDS = {"voice", "photo", "text", "expense", "guide"}
SPLIT_METHODS = {"equal", "family", "exact", "percentage", "shares"}
PAYMENT_METHODS = {"cash", "credit_card", "debit_card", "mobile_pay"}
ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = ROOT / "dist"
PUBLIC_DIR = ROOT / "public"
DATA_DIR = ROOT / "src" / "data"
CAPTCHA_URL = os.environ.get("CAPTCHA_URL", "http://127.0.0.1:3060")
UGC_HOST = os.environ.get("TRAVEL_UGC_HOST", "ugc.curiosityktcat.cn").lower()
HTML_MAX_BYTES = 2 * 1024 * 1024

# 这里按城市列出景点，不从逐日行程生成公开结构，避免一次重构把日期关系也带出去。
PUBLIC_PLACE_CITIES = {
    "伊斯坦布尔": {"istiklal", "galata", "hagia", "blue", "cistern", "galatabridge", "rooftop", "balat", "ortakoy", "dolma", "kadikoy", "bazaar"},
    "赫尔格达": {"orange"},
    "阿斯旺": {"philae", "felucca"},
    "卢克索": {"luxortemple", "balloon", "valley", "habu", "memnon", "karnak"},
    "锡瓦": {"salt", "sandsea", "shali"},
    "马特鲁": {"ageeba", "cleopatra"},
    "亚历山大": {"qaitbay", "library"},
    "开罗": {"giza", "gem", "nmec", "khan"},
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def error(message: str, status: int = 400):
    return jsonify({"error": message}), status


def json_body() -> dict:
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def safe_segment(value: object, fallback: str) -> str:
    cleaned = SAFE_SEGMENT_PATTERN.sub("-", str(value or "")).strip(".-")
    return cleaned[:100] or fallback


def find_day(connection, trip_id: str, occurred_at: str):
    date = occurred_at[:10]
    return connection.execute("SELECT id, day_number, date FROM days WHERE trip_id = ? AND date = ?", (trip_id, date)).fetchone()


def ensure_trip(connection, trip_id: str):
    return connection.execute("SELECT id FROM trips WHERE id = ?", (trip_id,)).fetchone()


def media_payload(row, user_id: str) -> dict:
    signed = ""
    if row["status"] == "verified" and row["original_path"]:
        signed = storage.signed_url(row["original_path"], user_id, row["original_filename"], inline=True)
    return {
        "id": row["id"],
        "clientId": row["client_id"],
        "status": row["status"],
        "filename": row["original_filename"],
        "fileSize": row["file_size"],
        "mimeType": row["mime_type"],
        "sha256": row["checksum"],
        "partSize": row["upload_part_size"],
        "receivedParts": json.loads(row["upload_parts_json"]),
        "url": signed or None,
    }


def capture_payload(connection, row, user_id: str) -> dict:
    media_rows = connection.execute("SELECT * FROM media_assets WHERE capture_id = ? ORDER BY created_at", (row["id"],)).fetchall()
    return {
        "id": row["id"],
        "clientId": row["client_id"],
        "tripId": row["trip_id"],
        "dayId": row["day_id"],
        "kind": row["kind"],
        "occurredAt": row["occurred_at"],
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "locationName": row["location_name"],
        "text": row["text_content"],
        "sensitive": bool(row["sensitive"]),
        "status": row["status"],
        "media": [media_payload(media, user_id) for media in media_rows],
    }


def current_user_id() -> str:
    return str(session.get("user_id") or "")


def membership(connection, trip_id: str):
    return connection.execute(
        "SELECT role, family, nickname, color FROM trip_members WHERE trip_id = ? AND user_id = ?",
        (trip_id, current_user_id()),
    ).fetchone()


def can_write(role: str) -> bool:
    return role in {"owner", "member"}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def captcha_ok(token: str, action: str = "travel_login") -> bool:
    if os.environ.get("TRAVEL_CAPTCHA_ON", "1") == "0":
        return True
    if not token:
        return False
    try:
        response = http_requests.post(
            f"{CAPTCHA_URL}/verify_token",
            json={"token": token, "action": action},
            timeout=6,
        )
        return response.status_code == 200 and bool(response.json().get("ok"))
    except (http_requests.RequestException, ValueError):
        # 验证服务异常时保持关闭，不能因为依赖不可用而绕过公网入口。
        return False


def public_guide_payload(trip: dict, places: list, routes: list, budget: list, packing: dict, sources: list) -> dict:
    """公开攻略白名单序列化器；未列出的源字段默认永远不公开。"""
    public_places = []
    for place in places:
        city = next((name for name, keys in PUBLIC_PLACE_CITIES.items() if place.get("key") in keys), "其他")
        public_places.append({
            "key": place.get("key"),
            "city": city,
            "name": place.get("name"),
            "coordinates": place.get("coordinates"),
            "mapLink": place.get("mapLink"),
            "introduction": place.get("introduction"),
            "sourceUrl": place.get("sourceUrl"),
            "photos": [{
                "url": photo.get("url"), "source": photo.get("source"),
                "title": photo.get("title"), "isOwn": False,
            } for photo in place.get("photos", [])],
        })
    return {
        "trip": {
            "id": trip.get("id"), "title": trip.get("title"), "countries": trip.get("countries"),
            "cities": trip.get("cities"), "travelers": trip.get("travelers"), "status": trip.get("status"),
            "summary": trip.get("summary"), "routeSummary": trip.get("routeSummary"),
            "roadEstimateKm": trip.get("roadEstimateKm"), "overviewStops": trip.get("overviewStops"),
        },
        "places": public_places,
        "routes": [{
            "key": route.get("key"), "label": route.get("label"), "start": route.get("start"),
            "end": route.get("end"), "km": route.get("km"), "hours": route.get("hours"),
            "suggestedHours": route.get("suggestedHours"), "geometry": route.get("geometry"),
            "google": route.get("google"), "osm": route.get("osm"), "intercity": route.get("intercity"),
        } for route in routes],
        "budget": [{
            "key": item.get("key"), "category": item.get("category"),
            "planned": item.get("planned"), "note": item.get("note"),
        } for item in budget],
        "packing": {
            "categories": list(packing.get("categories", [])),
            "items": [{
                "id": item.get("id"), "category": item.get("category"), "name": item.get("name"),
                "detail": item.get("detail"), "shared": bool(item.get("shared")),
            } for item in packing.get("items", [])],
        },
        "sources": [{"key": item.get("key"), "url": item.get("url")} for item in sources],
        "safetyTips": [
            "沙漠路段只走确认开放的主公路，避免夜间跨城驾驶。",
            "大沙海只乘当地持证向导驾驶的四驱车，不把租赁车辆开入沙漠。",
            "宗教场所遵守着装和拍摄规定，博物馆禁拍区域不举相机。",
            "海滩和悬崖先确认风浪与开放情况，不跨围栏、不靠近湿滑边缘。",
            "门票、签证、租车条款和道路规定都应在出发前重新核对。",
        ],
    }


def public_comment_payload(row, image_ids: list[str] | None = None) -> dict:
    """评论响应不携带邮箱等账号字段，昵称也只作为纯文本交给 React。"""
    return {
        "id": row["id"], "targetType": row["target_type"], "targetId": row["target_id"],
        "parentId": row["parent_id"], "body": "评论已删除" if row["status"] == "deleted" else row["body"],
        "status": row["status"], "createdAt": row["created_at"], "authorId": row["user_id"],
        "authorName": row["display_name"],
        "images": [f"/api/public/media/{media_id}" for media_id in (image_ids or [])],
    }


class UgcAwareSessionInterface(SecureCookieSessionInterface):
    """UGC 是独立源，不在上面解析也不下发任何会话 cookie。

    不这么做的话，用户上传的 HTML 所在的源上就会存在一条 cookie；
    虽然沙箱 iframe 不给 allow-same-origin、读不到它，
    但少一层状态就少一个可被利用的面。
    """

    def open_session(self, app, request):
        if request.host.split(":", 1)[0].lower() == UGC_HOST:
            return None
        return super().open_session(app, request)

    def save_session(self, app, session, response):
        if request.host.split(":", 1)[0].lower() == UGC_HOST:
            return
        return super().save_session(app, session, response)


def create_app() -> Flask:
    secret_key = os.environ.get("SECRET_KEY")
    if not secret_key:
        raise RuntimeError("缺少环境变量 SECRET_KEY，拒绝以不稳定会话密钥启动")
    app = Flask(__name__, static_folder=None)
    app.secret_key = secret_key
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        # 生产走 cloudflared 是 https，Secure 必须开；
        # 只有本机裸 HTTP 的自动化验收才用 TRAVEL_COOKIE_SECURE=0 临时关掉。
        SESSION_COOKIE_SECURE=os.environ.get("TRAVEL_COOKIE_SECURE", "1") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )
    # 单个分片限制在 8MB，弱网失败只重传小片，也避开反代的大请求限制。
    app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("TRAVEL_MAX_PART_BYTES", str(8 * 1024 * 1024)))
    app.session_interface = UgcAwareSessionInterface()
    init_database()
    if os.environ.get("TRAVEL_DISABLE_WORKER") != "1":
        start_worker()

    @app.before_request
    def authentication_gate():
        path = request.path
        host = request.host.split(":", 1)[0].lower()
        if host == UGC_HOST:
            # UGC 源只允许读取已发布 HTML；在这里返回 404，连主站路由形状也不向该源暴露。
            if request.method == "GET" and re.fullmatch(r"/ugc/[^/]+", path):
                g.is_ugc_origin = True
                return None
            return error("页面不存在", 404)

        public_exact = {
            "/", "/login", "/register", "/verify-email", "/api/auth/login", "/api/auth/logout",
            "/api/auth/register", "/api/auth/verify-email", "/manifest.webmanifest", "/sw.js", "/favicon.ico",
        }
        public_prefixes = ("/guide/", "/journal/", "/post/", "/api/public/", "/captcha/", "/assets/", "/icons/")
        if path in public_exact or path.startswith(public_prefixes):
            return None
        user_id = current_user_id()
        if not user_id:
            if path.startswith("/api/"):
                return error("请先登录", 401)
            return redirect(f"/login?next={quote(request.full_path.rstrip('?'))}")

        with connect() as connection:
            user = connection.execute(
                "SELECT id, must_change_password, status, email_verified FROM users WHERE id = ?", (user_id,),
            ).fetchone()
        if not user or user["status"] != "active":
            session.clear()
            return error("账号不可用", 401) if path.startswith("/api/") else redirect("/login")
        g.user_id = user_id
        g.must_change_password = bool(user["must_change_password"])
        g.email_verified = bool(user["email_verified"])
        change_paths = {"/change-password", "/api/auth/change-password", "/api/auth/me", "/api/auth/logout"}
        if g.must_change_password and path not in change_paths and not path.startswith(("/assets/", "/icons/")):
            if path.startswith("/api/"):
                return jsonify({"error": "请先修改初始密码", "must_change_password": True}), 403
            return redirect("/change-password")

        verified_write_prefixes = ("/api/comments", "/api/posts", "/api/uploads/")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and path.startswith(verified_write_prefixes) and not g.email_verified:
            return error("请先完成邮箱验证，再评论、上传或发帖", 403)

        match = re.match(r"^/api/trips/([^/]+)(?:/|$)", path)
        if match:
            trip_id = match.group(1)
            with connect() as connection:
                member = membership(connection, trip_id)
            if not member:
                return error("旅行不存在", 404)
            g.trip_membership = dict(member)
            if request.method not in {"GET", "HEAD", "OPTIONS"} and not can_write(member["role"]):
                return error("只读成员不能修改旅行", 403)

        page_match = re.match(r"^/trip/([^/]+)(?:/|$)", path)
        if page_match:
            with connect() as connection:
                if not membership(connection, page_match.group(1)):
                    return error("页面不存在", 404)

        if path == "/m" or path.startswith(("/m/", "/admin/moderation", "/api/moderation")):
            with connect() as connection:
                any_membership = connection.execute(
                    "SELECT 1 FROM trip_members WHERE user_id = ? LIMIT 1", (user_id,),
                ).fetchone()
            if not any_membership:
                return error("页面不存在", 404)
        return None

    @app.route("/captcha/<path:sub>", methods=["GET", "POST"])
    def captcha_proxy(sub: str):
        url = f"{CAPTCHA_URL}/captcha/{sub}"
        try:
            if request.method == "GET":
                upstream = http_requests.get(url, params=request.args, timeout=10)
            else:
                headers = {"Content-Type": request.content_type} if request.content_type else {}
                upstream = http_requests.post(url, params=request.args, data=request.get_data(), headers=headers, timeout=10)
        except http_requests.RequestException:
            return error("安全验证服务暂不可用", 502)
        return Response(upstream.content, status=upstream.status_code, content_type=upstream.headers.get("Content-Type"))

    @app.post("/api/auth/login")
    def login():
        body = json_body()
        if not captcha_ok(str(body.get("captcha_token") or body.get("captchaToken") or "")):
            return jsonify({"error": "请完成安全验证", "need_captcha": True}), 400
        email = str(body.get("email") or "").strip().lower()
        password = str(body.get("password") or "")
        with connect() as connection:
            user = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if not user or user["status"] != "active" or not user["password_hash"] or not check_password_hash(user["password_hash"], password):
                return error("邮箱或密码错误", 401)
            connection.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), user["id"]))
        session.clear()
        session.permanent = True
        session["user_id"] = user["id"]
        return jsonify({"ok": True, "must_change_password": bool(user["must_change_password"])})

    @app.post("/api/auth/register")
    def register():
        body = json_body()
        if not captcha_ok(str(body.get("captcha_token") or body.get("captchaToken") or ""), "travel_register"):
            return jsonify({"error": "请完成安全验证", "need_captcha": True}), 400
        email = str(body.get("email") or "").strip().lower()
        password = str(body.get("password") or "")
        display_name = str(body.get("displayName") or body.get("display_name") or "").strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            return error("请输入有效邮箱")
        if len(password) < 10:
            return error("密码至少 10 位")
        if not display_name or len(display_name) > 80:
            return error("昵称不能为空且不能超过 80 字")
        client_ip = request.access_route[0] if request.access_route else (request.remote_addr or "unknown")
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        user_id = new_id("user")
        with connect() as connection:
            if not consume_rate_limit(connection, "register", client_ip, 3, 3600):
                return error("注册过于频繁，请一小时后再试", 429)
            if connection.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                return error("该邮箱已注册", 409)
            connection.execute(
                """INSERT INTO users(id, email, password_hash, display_name, must_change_password,
                     status, email_verified) VALUES (?, ?, ?, ?, 0, 'active', 0)""",
                (user_id, email, generate_password_hash(password), display_name),
            )
            connection.execute(
                """INSERT INTO email_verification_tokens(id, user_id, token_hash, expires_at)
                   VALUES (?, ?, ?, ?)""",
                (new_id("verify"), user_id, token_hash, (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(timespec="seconds")),
            )
        base_url = os.environ.get("TRAVEL_PUBLIC_URL", "https://travel.curiosityktcat.cn").rstrip("/")
        sent = send_verification_email(email, f"{base_url}/verify-email?token={quote(raw_token)}")
        return jsonify({
            "ok": True, "emailSent": sent,
            "message": "注册成功，请查收验证邮件" if sent else "注册成功，但验证邮件暂未发出，请联系管理员重发",
        }), 201

    @app.route("/api/auth/verify-email", methods=["GET", "POST"])
    def verify_email():
        token = request.args.get("token", "") if request.method == "GET" else str(json_body().get("token") or "")
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with connect() as connection:
            row = connection.execute(
                "SELECT id, user_id, expires_at, used_at FROM email_verification_tokens WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
            if not row or row["used_at"] or row["expires_at"] <= now_iso():
                return error("验证链接无效或已过期", 400)
            connection.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (row["user_id"],))
            connection.execute("UPDATE email_verification_tokens SET used_at = ? WHERE id = ?", (now_iso(), row["id"]))
        return jsonify({"ok": True, "message": "邮箱验证成功"})

    @app.post("/api/auth/logout")
    def logout():
        session.clear()
        return jsonify({"ok": True})

    @app.get("/api/auth/me")
    def me():
        with connect() as connection:
            user = connection.execute(
                "SELECT id, email, display_name, color, must_change_password, email_verified FROM users WHERE id = ?",
                (current_user_id(),),
            ).fetchone()
            memberships = connection.execute(
                "SELECT trip_id, role, family, nickname, color FROM trip_members WHERE user_id = ? ORDER BY joined_at",
                (current_user_id(),),
            ).fetchall()
        return jsonify({
            "user": {
                "id": user["id"], "email": user["email"], "displayName": user["display_name"],
                "color": user["color"], "mustChangePassword": bool(user["must_change_password"]),
                "emailVerified": bool(user["email_verified"]),
                "memberships": [{
                    "tripId": row["trip_id"], "role": row["role"], "family": row["family"],
                    "nickname": row["nickname"], "color": row["color"],
                } for row in memberships],
            }
        })

    @app.post("/api/auth/change-password")
    def change_password():
        body = json_body()
        current_password = str(body.get("current_password") or body.get("currentPassword") or "")
        new_password = str(body.get("new_password") or body.get("newPassword") or "")
        if len(new_password) < 10:
            return error("新密码至少 10 位")
        with connect() as connection:
            user = connection.execute("SELECT password_hash FROM users WHERE id = ?", (current_user_id(),)).fetchone()
            if not user or not check_password_hash(user["password_hash"], current_password):
                return error("当前密码错误", 401)
            if check_password_hash(user["password_hash"], new_password):
                return error("新密码不能与当前密码相同")
            connection.execute(
                "UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
                (generate_password_hash(new_password), current_user_id()),
            )
        g.must_change_password = False
        return jsonify({"ok": True})

    @app.get("/api/trips")
    def trips_index():
        items = read_json(DATA_DIR / "trips.json")
        with connect() as connection:
            allowed = {row["trip_id"] for row in connection.execute(
                "SELECT trip_id FROM trip_members WHERE user_id = ?", (current_user_id(),),
            )}
        return jsonify({"items": [item for item in items if item.get("id") in allowed]})

    @app.get("/api/trips/<trip_id>/plan")
    def trip_plan(trip_id: str):
        trip_dir = DATA_DIR / "trips" / safe_segment(trip_id, "invalid")
        files = {name: trip_dir / f"{name}.json" for name in ("trip", "days", "places", "routes", "budget", "packing", "sources")}
        if not all(path.is_file() for path in files.values()):
            return error("旅行不存在", 404)
        return jsonify({name: read_json(path) for name, path in files.items()})

    @app.get("/api/public/trips")
    def public_trips_index():
        items = read_json(DATA_DIR / "trips.json")
        with connect() as connection:
            visible = {row["id"] for row in connection.execute("SELECT id FROM trips WHERE guide_public = 1")}
        return jsonify({"items": [{
            "id": item.get("id"), "title": item.get("title"), "cover": item.get("cover"),
            "countries": item.get("countries"), "cities": item.get("cities"),
            "year": str(item.get("startDate", ""))[:4], "status": item.get("status"),
            "summary": item.get("summary"), "plannedBudget": item.get("plannedBudget"),
            "photoCount": item.get("photoCount"), "searchTerms": item.get("searchTerms"),
        } for item in items if item.get("id") in visible]})

    @app.get("/api/public/guide/<trip_id>")
    def public_guide(trip_id: str):
        with connect() as connection:
            row = connection.execute("SELECT guide_public FROM trips WHERE id = ?", (trip_id,)).fetchone()
        trip_dir = DATA_DIR / "trips" / safe_segment(trip_id, "invalid")
        if not row or not row["guide_public"] or not trip_dir.is_dir():
            return error("攻略不存在", 404)
        return jsonify(public_guide_payload(
            read_json(trip_dir / "trip.json"), read_json(trip_dir / "places.json"),
            read_json(trip_dir / "routes.json"), read_json(trip_dir / "budget.json"),
            read_json(trip_dir / "packing.json"), read_json(trip_dir / "sources.json"),
        ))

    @app.get("/api/public/itinerary/<trip_id>")
    def public_itinerary(trip_id: str):
        with connect() as connection:
            row = connection.execute("SELECT itinerary_public FROM trips WHERE id = ?", (trip_id,)).fetchone()
        if not row or not row["itinerary_public"]:
            # 关闭时隐藏旅行是否存在，不能用 403 暴露状态。
            return error("公开行程不存在", 404)
        trip_dir = DATA_DIR / "trips" / safe_segment(trip_id, "invalid")
        files = {name: trip_dir / f"{name}.json" for name in ("trip", "days", "places", "routes", "budget", "packing", "sources")}
        if not all(path.is_file() for path in files.values()):
            return error("公开行程不存在", 404)
        return jsonify({name: read_json(path) for name, path in files.items()})

    @app.patch("/api/trips/<trip_id>/visibility")
    def update_trip_visibility(trip_id: str):
        if g.trip_membership["role"] != "owner":
            return error("仅旅行所有者可修改公开状态", 403)
        body = json_body()
        if "itineraryPublic" not in body or not isinstance(body["itineraryPublic"], bool):
            return error("itineraryPublic 必须是布尔值")
        with connect() as connection:
            connection.execute(
                "UPDATE trips SET itinerary_public = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (int(body["itineraryPublic"]), trip_id),
            )
        return jsonify({"ok": True, "itineraryPublic": body["itineraryPublic"]})

    @app.get("/api/trips/<trip_id>/visibility")
    def trip_visibility(trip_id: str):
        with connect() as connection:
            row = connection.execute(
                "SELECT guide_public, itinerary_public FROM trips WHERE id = ?", (trip_id,),
            ).fetchone()
        if not row:
            return error("旅行不存在", 404)
        return jsonify({"guidePublic": bool(row["guide_public"]), "itineraryPublic": bool(row["itinerary_public"])})

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True})

    @app.get("/api/public/comments")
    def public_comments():
        target_type = request.args.get("targetType", "")
        target_id = request.args.get("targetId", "")
        if target_type not in {"guide", "journal", "post"} or not target_id:
            return error("评论目标不合法")
        with connect() as connection:
            if target_type == "guide":
                target_visible = connection.execute("SELECT 1 FROM trips WHERE id = ? AND guide_public = 1", (target_id,)).fetchone()
            elif target_type == "post":
                target_visible = connection.execute("SELECT 1 FROM posts WHERE id = ? AND status = 'published'", (target_id,)).fetchone()
            else:
                journal = connection.execute(
                    "SELECT trip_id, visibility FROM journal_entries WHERE id = ? AND status = 'confirmed'", (target_id,),
                ).fetchone()
                target_visible = journal and (
                    journal["visibility"] == "public" or
                    (journal["visibility"] == "members" and current_user_id() and membership(connection, journal["trip_id"]))
                )
            if not target_visible:
                return error("评论目标不存在", 404)
            rows = connection.execute(
                """SELECT c.*, u.display_name FROM comments c JOIN users u ON u.id = c.user_id
                   WHERE c.target_type = ? AND c.target_id = ? AND c.status IN ('published', 'deleted')
                   ORDER BY c.created_at, c.id LIMIT 300""",
                (target_type, target_id),
            ).fetchall()
            payloads = []
            for row in rows:
                image_ids = [image["media_id"] for image in connection.execute(
                    "SELECT media_id FROM comment_images WHERE comment_id = ? ORDER BY sort_order, id", (row["id"],),
                ).fetchall()] if row["status"] == "published" else []
                payloads.append(public_comment_payload(row, image_ids))
        return jsonify({"items": payloads})

    @app.get("/api/public/media/<media_id>")
    def public_media(media_id: str):
        with connect() as connection:
            row = connection.execute(
                """SELECT m.original_path, m.original_filename, m.mime_type
                   FROM media_assets m
                   WHERE m.id = ? AND m.status = 'verified' AND m.mime_type != 'text/html'
                     AND (EXISTS (
                       SELECT 1 FROM comment_images ci JOIN comments c ON c.id = ci.comment_id
                       WHERE ci.media_id = m.id AND c.status = 'published'
                     ) OR EXISTS (
                       SELECT 1 FROM posts p WHERE p.cover_media_id = m.id AND p.status = 'published'
                     ))""", (media_id,),
            ).fetchone()
        if not row:
            return error("媒体不存在", 404)
        location, value = storage.resolve(row["original_path"])
        if location != "local" or not value:
            return error("媒体不存在", 404)
        response = send_file(value, mimetype=row["mime_type"], download_name=row["original_filename"])
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.post("/api/comments")
    def create_comment():
        body = json_body()
        target_type = str(body.get("targetType") or "")
        target_id = str(body.get("targetId") or "")
        content = str(body.get("body") or "").strip()
        parent_id = str(body.get("parentId") or "") or None
        image_ids = body.get("imageIds") if isinstance(body.get("imageIds"), list) else []
        if target_type not in {"guide", "journal", "post"} or not target_id or not content or len(content) > 5000:
            return error("评论目标、正文或长度不合法")
        client_ip = request.access_route[0] if request.access_route else (request.remote_addr or "unknown")
        with connect() as connection:
            if not consume_rate_limit(connection, "comment", client_ip, 5, 60):
                return error("评论过于频繁，请稍后再试", 429)
            target_exists = (
                connection.execute("SELECT 1 FROM trips WHERE id = ? AND guide_public = 1", (target_id,)).fetchone()
                if target_type == "guide" else
                connection.execute("SELECT 1 FROM journal_entries WHERE id = ? AND status = 'confirmed'", (target_id,)).fetchone()
                if target_type == "journal" else
                connection.execute("SELECT 1 FROM posts WHERE id = ? AND status = 'published'", (target_id,)).fetchone()
            )
            if not target_exists:
                return error("评论目标不存在", 404)
            if parent_id and not connection.execute(
                "SELECT 1 FROM comments WHERE id = ? AND target_type = ? AND target_id = ?",
                (parent_id, target_type, target_id),
            ).fetchone():
                return error("回复的评论不存在", 404)
            comment_id = new_id("comment")
            connection.execute(
                """INSERT INTO comments(id, target_type, target_id, parent_id, user_id, body, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (comment_id, target_type, target_id, parent_id, current_user_id(), content, now_iso()),
            )
            attached_image_ids = []
            for order, media_id in enumerate(image_ids[:9]):
                asset = connection.execute(
                    "SELECT id FROM media_assets WHERE id = ? AND owner_id = ? AND status = 'verified'",
                    (str(media_id), current_user_id()),
                ).fetchone()
                if asset:
                    attached_image_ids.append(asset["id"])
                    connection.execute(
                        "INSERT INTO comment_images(id, comment_id, media_id, sort_order) VALUES (?, ?, ?, ?)",
                        (new_id("comment_image"), comment_id, asset["id"], order),
                    )
            row = connection.execute(
                """SELECT c.*, u.display_name FROM comments c JOIN users u ON u.id = c.user_id
                   WHERE c.id = ?""", (comment_id,),
            ).fetchone()
        return jsonify(public_comment_payload(row, attached_image_ids)), 201

    @app.patch("/api/comments/<comment_id>")
    def moderate_comment(comment_id: str):
        body = json_body()
        status = str(body.get("status") or "")
        if status not in {"hidden", "deleted"}:
            return error("只能隐藏或删除评论")
        with connect() as connection:
            row = connection.execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
            if not row:
                return error("评论不存在", 404)
            is_author_delete = row["user_id"] == current_user_id() and status == "deleted"
            is_member = connection.execute(
                "SELECT 1 FROM trip_members WHERE user_id = ? AND role IN ('owner', 'member') LIMIT 1",
                (current_user_id(),),
            ).fetchone()
            if not is_author_delete and not is_member:
                return error("没有管理这条评论的权限", 403)
            connection.execute("UPDATE comments SET status = ? WHERE id = ?", (status, comment_id))
        return jsonify({"ok": True, "status": status})

    @app.post("/api/uploads/html")
    def upload_html():
        uploaded = request.files.get("file")
        if not uploaded:
            return error("请选择 HTML 文件")
        filename = Path(uploaded.filename or "").name
        if Path(filename).suffix.lower() not in {".html", ".htm"}:
            return error("只允许上传 .html 或 .htm 文件")
        content = uploaded.stream.read(HTML_MAX_BYTES + 1)
        if len(content) > HTML_MAX_BYTES:
            return error("HTML 文件不能超过 2MB", 413)
        asset_id = new_id("media")
        rel_path = f"ugc/{asset_id}/{safe_segment(filename, 'index.html')}"
        checksum = hashlib.sha256(content).hexdigest()
        with connect() as connection:
            if not ensure_trip(connection, "2026-egypt"):
                return error("基础旅行数据尚未初始化", 503)
        storage.save(io.BytesIO(content), rel_path)
        try:
            with connect() as connection:
                connection.execute(
                    """INSERT INTO media_assets(
                         id, client_id, trip_id, owner_id, source_device, source_type, original_filename,
                         original_path, uploaded_at, checksum, mime_type, file_size, upload_part_size,
                         upload_parts_json, status)
                       VALUES (?, ?, '2026-egypt', ?, 'web', 'phone', ?, ?, ?, ?, 'text/html', ?, ?, '[]', 'verified')""",
                    (asset_id, new_id("upload"), current_user_id(), filename, rel_path, now_iso(), checksum,
                     len(content), max(1, len(content))),
                )
        except Exception:
            # 数据库写失败时移除刚保存的孤儿文件，避免无记录内容长期占用存储。
            storage.delete(rel_path)
            raise
        return jsonify({"id": asset_id, "filename": filename, "mimeType": "text/html", "fileSize": len(content)}), 201

    @app.post("/api/posts")
    def create_post():
        body = json_body()
        title = str(body.get("title") or "").strip()
        kind = str(body.get("kind") or "markdown")
        body_md = str(body.get("bodyMd") or "") if kind == "markdown" else None
        html_asset_id = str(body.get("htmlAssetId") or "") if kind == "html" else None
        if not title or len(title) > 160 or kind not in {"markdown", "html"}:
            return error("帖子标题或类型不合法")
        if (kind == "markdown" and not body_md.strip()) or (kind == "html" and not html_asset_id):
            return error("帖子正文不能为空")
        with connect() as connection:
            if not consume_rate_limit(connection, "post", current_user_id(), 10, 86400):
                return error("今天发帖已达上限，请明天再试", 429)
            is_member = bool(connection.execute(
                "SELECT 1 FROM trip_members WHERE user_id = ? AND role IN ('owner', 'member') LIMIT 1",
                (current_user_id(),),
            ).fetchone())
            published_count = connection.execute(
                "SELECT COUNT(*) FROM posts WHERE author_id = ? AND status = 'published'", (current_user_id(),),
            ).fetchone()[0]
            if html_asset_id and not connection.execute(
                """SELECT 1 FROM media_assets WHERE id = ? AND owner_id = ? AND mime_type = 'text/html'
                   AND status = 'verified'""", (html_asset_id, current_user_id()),
            ).fetchone():
                return error("HTML 文件不存在", 404)
            status = "published" if is_member or published_count >= 3 else "pending"
            post_id = new_id("post")
            created_at = now_iso()
            connection.execute(
                """INSERT INTO posts(id, author_id, title, kind, body_md, html_asset_id, cover_media_id,
                     status, ai_assisted, created_at, published_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (post_id, current_user_id(), title, kind, body_md, html_asset_id,
                 body.get("coverMediaId"), status, int(bool(body.get("aiAssisted"))), created_at,
                 created_at if status == "published" else None),
            )
        return jsonify({"id": post_id, "status": status}), 201

    @app.get("/api/public/posts")
    def public_posts():
        with connect() as connection:
            rows = connection.execute(
                """SELECT p.id, p.title, p.kind, p.ai_assisted, p.created_at, p.published_at,
                          u.display_name AS author_name
                   FROM posts p JOIN users u ON u.id = p.author_id
                   WHERE p.status = 'published' ORDER BY p.published_at DESC LIMIT 100""",
            ).fetchall()
        return jsonify({"items": [{
            "id": row["id"], "title": row["title"], "kind": row["kind"],
            "aiAssisted": bool(row["ai_assisted"]), "createdAt": row["created_at"],
            "publishedAt": row["published_at"], "authorName": row["author_name"],
        } for row in rows]})

    @app.get("/api/public/posts/<post_id>")
    def public_post(post_id: str):
        with connect() as connection:
            row = connection.execute(
                """SELECT p.*, u.display_name AS author_name FROM posts p JOIN users u ON u.id = p.author_id
                   WHERE p.id = ? AND p.status = 'published'""", (post_id,),
            ).fetchone()
        if not row:
            return error("帖子不存在", 404)
        return jsonify({
            "id": row["id"], "title": row["title"], "kind": row["kind"], "bodyMd": row["body_md"],
            "htmlUrl": f"https://{UGC_HOST}/ugc/{row['id']}" if row["kind"] == "html" else None,
            "aiAssisted": bool(row["ai_assisted"]), "authorName": row["author_name"],
            "publishedAt": row["published_at"],
        })

    @app.get("/api/public/journals/<journal_id>")
    def public_journal(journal_id: str):
        with connect() as connection:
            row = connection.execute(
                """SELECT id, trip_id, title, content, visibility, published_at
                   FROM journal_entries WHERE id = ? AND status = 'confirmed'""", (journal_id,),
            ).fetchone()
            allowed = bool(row and row["visibility"] == "public")
            if row and row["visibility"] == "members" and current_user_id():
                allowed = bool(membership(connection, row["trip_id"]))
        if not row or not allowed:
            return error("游记不存在", 404)
        return jsonify({
            "id": row["id"], "title": row["title"], "content": row["content"],
            "visibility": row["visibility"], "publishedAt": row["published_at"],
        })

    @app.get("/api/public/journals")
    def public_journals():
        with connect() as connection:
            rows = connection.execute(
                """SELECT id, title, published_at FROM journal_entries
                   WHERE status = 'confirmed' AND visibility = 'public'
                   ORDER BY published_at DESC, updated_at DESC LIMIT 100""",
            ).fetchall()
        return jsonify({"items": [dict(row) for row in rows]})

    @app.get("/api/me/activity")
    def my_activity():
        with connect() as connection:
            comments = connection.execute(
                """SELECT id, target_type, target_id, body, status, created_at FROM comments
                   WHERE user_id = ? ORDER BY created_at DESC LIMIT 100""", (current_user_id(),),
            ).fetchall()
            posts = connection.execute(
                """SELECT id, title, kind, status, reject_reason, created_at, published_at FROM posts
                   WHERE author_id = ? ORDER BY created_at DESC LIMIT 100""", (current_user_id(),),
            ).fetchall()
        return jsonify({"comments": [dict(row) for row in comments], "posts": [dict(row) for row in posts]})

    @app.get("/api/moderation/posts")
    def moderation_posts():
        with connect() as connection:
            rows = connection.execute(
                """SELECT p.id, p.title, p.kind, p.created_at, u.display_name AS author_name
                   FROM posts p JOIN users u ON u.id = p.author_id
                   WHERE p.status = 'pending' ORDER BY p.created_at""",
            ).fetchall()
        return jsonify({"items": [dict(row) for row in rows]})

    @app.patch("/api/moderation/posts/<post_id>")
    def moderate_post(post_id: str):
        body = json_body()
        decision = str(body.get("decision") or "")
        reason = str(body.get("reason") or "").strip()
        if decision not in {"approve", "reject"} or (decision == "reject" and not reason):
            return error("审核决定或驳回理由不完整")
        status = "published" if decision == "approve" else "rejected"
        with connect() as connection:
            updated = connection.execute(
                """UPDATE posts SET status = ?, reject_reason = ?, published_at = ?
                   WHERE id = ? AND status = 'pending'""",
                (status, reason or None, now_iso() if status == "published" else None, post_id),
            ).rowcount
        if not updated:
            return error("待审帖子不存在", 404)
        return jsonify({"ok": True, "status": status})

    @app.post("/api/posts/ai-draft")
    def ai_post_draft():
        prompt = str(json_body().get("prompt") or "").strip()
        if not prompt:
            return error("请先描述想写的内容")
        gateway = os.environ.get("TRAVEL_LLM_URL", "http://172.1.14.12:8600").rstrip("/")
        try:
            response = http_requests.post(
                f"{gateway}/v1/chat/completions",
                json={"messages": [{"role": "user", "content": f"请写一篇中文旅行帖子 Markdown 草稿：{prompt}"}]},
                timeout=30,
            )
            response.raise_for_status()
            draft = response.json()["choices"][0]["message"]["content"]
        except (http_requests.RequestException, KeyError, IndexError, TypeError, ValueError):
            return error("AI 草稿服务暂不可用", 502)
        # 这里只返回编辑器内容，不创建 posts 记录，确保 AI 永远不能绕过人工发布按钮。
        return jsonify({"draft": str(draft), "aiAssisted": True})

    @app.post("/api/uploads/init")
    def init_upload():
        body = json_body()
        required = ["clientId", "tripId", "filename", "fileSize", "sha256", "mimeType"]
        missing = [key for key in required if body.get(key) in (None, "")]
        if missing:
            return error(f"缺少字段：{', '.join(missing)}")
        checksum = str(body["sha256"]).lower()
        if not SHA256_PATTERN.fullmatch(checksum):
            return error("sha256 必须是 64 位十六进制")
        try:
            file_size = int(body["fileSize"])
        except (TypeError, ValueError):
            return error("fileSize 必须是整数")
        if file_size < 0:
            return error("fileSize 不能为负数")
        original_filename = Path(str(body["filename"]).replace("\\", "/")).name
        if original_filename in ("", ".", ".."):
            return error("文件名不合法")
        part_size = min(4 * 1024 * 1024, app.config["MAX_CONTENT_LENGTH"])
        occurred_at = str(body.get("takenAt") or now_iso())
        date = occurred_at[:10] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", occurred_at[:10]) else now_iso()[:10]
        person = safe_segment(body.get("person"), "unknown")
        device = safe_segment(body.get("device"), "unknown-device")
        trip_id = str(body["tripId"])
        client_id = str(body["clientId"])
        source_type = str(body.get("sourceType") or "phone")
        purpose = str(body.get("purpose") or "trip")
        if source_type not in {"phone", "camera"}:
            return error("sourceType 只能是 phone 或 camera")
        if purpose not in {"trip", "comment", "post-cover"}:
            return error("上传用途不合法")
        if purpose in {"comment", "post-cover"} and str(body["mimeType"]).lower() not in {
            "image/jpeg", "image/png", "image/webp", "image/gif",
        }:
            # SVG 和 HTML 即使放进 img 通常不会执行，但被直接打开时可能回到主站源，公开配图只收栅格格式。
            return error("公开配图只支持 JPEG、PNG、WebP 或 GIF")
        upload_id = new_id("media")
        rel_path = (
            f"trips/{safe_segment(trip_id, 'trip')}/{date}/{person}/{device}/{safe_segment(original_filename, 'upload.bin')}"
            if purpose == "trip"
            else f"users/{safe_segment(current_user_id(), 'user')}/{purpose}/{upload_id}/{safe_segment(original_filename, 'upload.bin')}"
        )
        with connect() as connection:
            member = membership(connection, trip_id)
            if purpose == "trip" and not member:
                return error("旅行不存在", 404)
            if purpose == "trip" and not can_write(member["role"]):
                return error("只读成员不能上传媒体", 403)
            existing = connection.execute("SELECT * FROM media_assets WHERE client_id = ?", (client_id,)).fetchone()
            if existing:
                if existing["trip_id"] != trip_id:
                    return error("clientId 已被其他旅行使用", 409)
                return jsonify(media_payload(existing, current_user_id()))
            if not ensure_trip(connection, trip_id):
                return error("旅行不存在", 404)
            day = find_day(connection, trip_id, occurred_at)
            connection.execute(
                """INSERT INTO media_assets(
                     id, client_id, trip_id, day_id, owner_id, source_device, source_type, original_filename,
                     original_path, taken_at, latitude, longitude, location_name, checksum, mime_type,
                     file_size, is_raw, sensitive, upload_part_size)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    upload_id, client_id, trip_id, day["id"] if day else None,
                    current_user_id(),
                    str(body.get("device") or "unknown-device"), source_type,
                    original_filename, rel_path, occurred_at, body.get("latitude"), body.get("longitude"),
                    body.get("locationName"), checksum, str(body["mimeType"]), file_size,
                    int(bool(body.get("isRaw"))), int(bool(body.get("sensitive"))), part_size,
                ),
            )
            row = connection.execute("SELECT * FROM media_assets WHERE id = ?", (upload_id,)).fetchone()
            return jsonify(media_payload(row, current_user_id())), 201

    @app.put("/api/uploads/<upload_id>/part/<int:part_number>")
    def upload_part(upload_id: str, part_number: int):
        with connect() as connection:
            row = connection.execute("SELECT * FROM media_assets WHERE id = ?", (upload_id,)).fetchone()
            if not row:
                return error("上传任务不存在", 404)
            member = membership(connection, row["trip_id"])
            owns_upload = row["owner_id"] == current_user_id()
            if not owns_upload and not member:
                return error("上传任务不存在", 404)
            if not owns_upload and not can_write(member["role"]):
                return error("只读成员不能上传媒体", 403)
            if row["status"] == "verified":
                return jsonify(media_payload(row, current_user_id()))
            part_count = max(1, math.ceil(row["file_size"] / row["upload_part_size"]))
            if part_number >= part_count:
                return error("分片编号越界")
            size, digest = storage.write_part(upload_id, part_number, request.stream)
            expected_digest = request.headers.get("X-Part-Sha256", "").lower()
            if expected_digest and digest != expected_digest:
                storage.delete_part(upload_id, part_number)
                return error("分片 sha256 校验失败", 422)
            expected_size = row["upload_part_size"] if part_number < part_count - 1 else row["file_size"] - row["upload_part_size"] * (part_count - 1)
            if size != expected_size:
                storage.delete_part(upload_id, part_number)
                return error(f"分片大小不符，预期 {expected_size}，实际 {size}", 422)
            parts = sorted(set(json.loads(row["upload_parts_json"])) | {part_number})
            connection.execute("UPDATE media_assets SET upload_parts_json = ? WHERE id = ?", (json.dumps(parts), upload_id))
            return jsonify({"uploadId": upload_id, "part": part_number, "size": size, "sha256": digest, "receivedParts": parts})

    @app.post("/api/uploads/complete")
    def complete_upload():
        upload_id = str(json_body().get("uploadId") or "")
        with connect() as connection:
            row = connection.execute("SELECT * FROM media_assets WHERE id = ?", (upload_id,)).fetchone()
            if not row:
                return error("上传任务不存在", 404)
            member = membership(connection, row["trip_id"])
            owns_upload = row["owner_id"] == current_user_id()
            if not owns_upload and not member:
                return error("上传任务不存在", 404)
            if not owns_upload and not can_write(member["role"]):
                return error("只读成员不能上传媒体", 403)
            if row["status"] == "verified":
                return jsonify(media_payload(row, current_user_id()))
            part_count = max(1, math.ceil(row["file_size"] / row["upload_part_size"]))
            received = set(json.loads(row["upload_parts_json"]))
            missing = sorted(set(range(part_count)) - received)
            if missing:
                return error(f"仍缺少分片：{missing}", 409)
            target_path = row["original_path"]
            target_existed = storage.exists(target_path)
            if target_existed:
                # 同名同内容＝重复上传，直接认已存在的那份（去重）；
                # 同名不同内容＝相机换卡后文件名重头计数这类情况，
                # 改存到带哈希后缀的新路径，绝不覆盖已校验的原件。
                existing_size, existing_digest = storage.checksum(target_path)
                if existing_digest != row["checksum"]:
                    stem, dot, suffix = target_path.rpartition(".")
                    if not dot:
                        stem, suffix = target_path, ""
                    target_path = f"{stem}-{row['checksum'][:8]}{dot}{suffix}"
                    target_existed = storage.exists(target_path)
            try:
                if target_existed:
                    size, digest = storage.checksum(target_path)
                else:
                    size, digest = storage.assemble_parts(upload_id, part_count, target_path)
            except (FileNotFoundError, FileExistsError, ValueError) as exc:
                return error(str(exc), 409)
            if size != row["file_size"] or digest != row["checksum"]:
                # 走到这里说明传上来的内容本身就和声明的 sha256 对不上，是坏包。
                if not target_existed:
                    storage.delete(target_path)
                connection.execute("UPDATE media_assets SET status = 'failed' WHERE id = ?", (upload_id,))
                return error("整文件 sha256 校验失败", 422)
            connection.execute(
                "UPDATE media_assets SET status = 'verified', uploaded_at = ?, original_path = ? WHERE id = ?",
                (now_iso(), target_path, upload_id),
            )
            storage.cleanup_parts(upload_id)
            verified = connection.execute("SELECT * FROM media_assets WHERE id = ?", (upload_id,)).fetchone()
            return jsonify(media_payload(verified, current_user_id()))

    @app.post("/api/trips/<trip_id>/captures")
    def create_capture(trip_id: str):
        body = json_body()
        client_id = str(body.get("clientId") or "")
        kind = str(body.get("kind") or "")
        if not client_id or kind not in CAPTURE_KINDS:
            return error("clientId 缺失或 kind 不合法")
        occurred_at = str(body.get("occurredAt") or now_iso())
        capture_id = new_id("capture")
        expense_values = None
        if kind == "expense" and isinstance(body.get("expense"), dict):
            expense = body["expense"]
            try:
                amount = float(expense["originalAmount"])
                rate = float(expense["exchangeRate"])
            except (KeyError, TypeError, ValueError):
                return error("开销必须包含有效的 originalAmount 和 exchangeRate")
            if amount <= 0 or rate <= 0:
                return error("原币金额和录入汇率必须大于 0")
            split_method = str(expense.get("splitMethod") or "equal")
            payment_method = expense.get("paymentMethod")
            if split_method not in SPLIT_METHODS or (payment_method and payment_method not in PAYMENT_METHODS):
                return error("分摊方式或支付方式不合法")
            expense_values = (expense, amount, rate)
        with connect() as connection:
            existing = connection.execute("SELECT * FROM captures WHERE client_id = ?", (client_id,)).fetchone()
            if existing:
                if existing["trip_id"] != trip_id:
                    return error("clientId 已被其他旅行使用", 409)
                return jsonify(capture_payload(connection, existing, current_user_id()))
            if not ensure_trip(connection, trip_id):
                return error("旅行不存在", 404)
            day = find_day(connection, trip_id, occurred_at)
            metadata = body.get("metadata") if isinstance(body.get("metadata"), dict) else {}
            connection.execute(
                """INSERT INTO captures(id, client_id, trip_id, day_id, kind, occurred_at, latitude,
                     longitude, location_name, text_content, metadata_json, sensitive, status, created_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?)""",
                (capture_id, client_id, trip_id, day["id"] if day else None, kind, occurred_at,
                 body.get("latitude"), body.get("longitude"), body.get("locationName"), body.get("text"),
                 json.dumps(metadata, ensure_ascii=False), int(bool(body.get("sensitive"))), current_user_id()),
            )
            media_ids = body.get("mediaIds") if isinstance(body.get("mediaIds"), list) else []
            for media_id in media_ids:
                connection.execute(
                    "UPDATE media_assets SET capture_id = ? WHERE id = ? AND trip_id = ? AND status = 'verified' AND capture_id IS NULL",
                    (capture_id, str(media_id), trip_id),
                )
            if expense_values:
                expense, amount, rate = expense_values
                connection.execute(
                    """INSERT INTO expenses(id, client_id, capture_id, trip_id, day_id, occurred_at, title,
                         category, original_amount, original_currency, exchange_rate, base_amount_cny,
                         split_method, payment_method, note, status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft')""",
                    (new_id("expense"), client_id, capture_id, trip_id, day["id"] if day else None,
                     occurred_at, str(expense.get("title") or "未命名开销"), expense.get("category"), amount,
                     str(expense.get("originalCurrency") or "CNY").upper(), rate, round(amount * rate, 2),
                     split_method, payment_method, expense.get("note")),
                )
            row = connection.execute("SELECT * FROM captures WHERE id = ?", (capture_id,)).fetchone()
            return jsonify(capture_payload(connection, row, current_user_id())), 201

    @app.patch("/api/expenses/<expense_id>")
    def update_expense(expense_id: str):
        body = json_body()
        client_id = str(body.get("clientId") or "")
        if not client_id:
            return error("修改开销必须提供 clientId 幂等键")
        with connect() as connection:
            existing_change = connection.execute(
                """SELECT erh.expense_id, e.trip_id FROM expense_rate_history erh
                   JOIN expenses e ON e.id = erh.expense_id WHERE erh.client_id = ?""",
                (client_id,),
            ).fetchone()
            if existing_change:
                existing_member = membership(connection, existing_change["trip_id"])
                if not existing_member:
                    return error("开销不存在", 404)
                if not can_write(existing_member["role"]):
                    return error("只读成员不能修改开销", 403)
                row = connection.execute("SELECT * FROM expenses WHERE id = ?", (existing_change["expense_id"],)).fetchone()
                return jsonify(dict(row))
            row = connection.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
            if not row:
                return error("开销不存在", 404)
            member = membership(connection, row["trip_id"])
            if not member:
                return error("开销不存在", 404)
            if not can_write(member["role"]):
                return error("只读成员不能修改开销", 403)
            if "exchangeRate" in body:
                try:
                    new_rate = float(body["exchangeRate"])
                except (TypeError, ValueError):
                    return error("exchangeRate 必须是数字")
                if new_rate <= 0:
                    return error("exchangeRate 必须大于 0")
                new_base = round(row["original_amount"] * new_rate, 2)
                connection.execute(
                    """INSERT INTO expense_rate_history(id, client_id, expense_id, old_rate, new_rate,
                         old_base_amount_cny, new_base_amount_cny, changed_by)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (new_id("rate"), client_id, expense_id, row["exchange_rate"], new_rate,
                     row["base_amount_cny"], new_base, current_user_id()),
                )
                connection.execute(
                    "UPDATE expenses SET exchange_rate = ?, base_amount_cny = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (new_rate, new_base, expense_id),
                )
            if "actualAmountCny" in body:
                try:
                    actual_amount = float(body["actualAmountCny"])
                except (TypeError, ValueError):
                    return error("actualAmountCny 必须是数字")
                connection.execute(
                    "UPDATE expenses SET actual_amount_cny = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (actual_amount, expense_id),
                )
            updated = connection.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
            return jsonify(dict(updated))

    @app.get("/api/trips/<trip_id>/inbox")
    def inbox(trip_id: str):
        clauses = ["trip_id = ?"]
        values: list[object] = [trip_id]
        if request.args.get("date"):
            clauses.append("substr(occurred_at, 1, 10) = ?")
            values.append(request.args["date"])
        if request.args.get("kind") in CAPTURE_KINDS:
            clauses.append("kind = ?")
            values.append(request.args["kind"])
        if request.args.get("status") in ("draft", "confirmed"):
            clauses.append("status = ?")
            values.append(request.args["status"])
        with connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM captures WHERE {' AND '.join(clauses)} ORDER BY occurred_at DESC LIMIT 200",
                values,
            ).fetchall()
            return jsonify({"items": [capture_payload(connection, row, current_user_id()) for row in rows]})

    @app.post("/api/trips/<trip_id>/expenses")
    def create_expense(trip_id: str):
        body = json_body()
        client_id = str(body.get("clientId") or "")
        try:
            amount = float(body["originalAmount"])
            rate = float(body["exchangeRate"])
        except (KeyError, TypeError, ValueError):
            return error("clientId、originalAmount 和 exchangeRate 为必填项")
        if not client_id or amount <= 0 or rate <= 0 or not body.get("originalCurrency"):
            return error("幂等键、原币金额、币种和录入汇率不合法")
        split_method = str(body.get("splitMethod") or "equal")
        payment_method = body.get("paymentMethod")
        if split_method not in SPLIT_METHODS or (payment_method and payment_method not in PAYMENT_METHODS):
            return error("分摊方式或支付方式不合法")
        occurred_at = str(body.get("occurredAt") or now_iso())
        with connect() as connection:
            existing = connection.execute("SELECT * FROM expenses WHERE client_id = ?", (client_id,)).fetchone()
            if existing:
                if existing["trip_id"] != trip_id:
                    return error("clientId 已被其他旅行使用", 409)
                return jsonify(dict(existing))
            if not ensure_trip(connection, trip_id):
                return error("旅行不存在", 404)
            used_client = connection.execute("SELECT kind FROM captures WHERE client_id = ?", (client_id,)).fetchone()
            if used_client:
                return error("clientId 已被其他类型记录使用", 409)
            day = find_day(connection, trip_id, occurred_at)
            capture_id = new_id("capture")
            expense_id = new_id("expense")
            connection.execute(
                """INSERT INTO captures(id, client_id, trip_id, day_id, kind, occurred_at, text_content,
                     metadata_json, status) VALUES (?, ?, ?, ?, 'expense', ?, ?, '{}', 'draft')""",
                (capture_id, client_id, trip_id, day["id"] if day else None, occurred_at, body.get("title")),
            )
            connection.execute(
                """INSERT INTO expenses(id, client_id, capture_id, trip_id, day_id, occurred_at, title,
                     category, original_amount, original_currency, exchange_rate, base_amount_cny, payer_id,
                     split_method, payment_method, receipt_media_id, note, status, created_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?)""",
                (expense_id, client_id, capture_id, trip_id, day["id"] if day else None, occurred_at,
                 str(body.get("title") or "未命名开销"), body.get("category"), amount,
                 str(body["originalCurrency"]).upper(), rate, round(amount * rate, 2), body.get("payerId"),
                 split_method, payment_method,
                 body.get("receiptMediaId"), body.get("note"), current_user_id()),
            )
            created = connection.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
            return jsonify(dict(created)), 201

    @app.get("/api/trips/<trip_id>/actual")
    def actual(trip_id: str):
        with connect() as connection:
            if not ensure_trip(connection, trip_id):
                return error("旅行不存在", 404)
            day_rows = connection.execute("SELECT id, day_number FROM days WHERE trip_id = ? ORDER BY day_number", (trip_id,)).fetchall()
            result = []
            for day in day_rows:
                events = connection.execute(
                    "SELECT occurred_at, time_text, content FROM actual_events WHERE day_id = ? AND status = 'confirmed' ORDER BY occurred_at",
                    (day["id"],),
                ).fetchall()
                expenses = connection.execute(
                    """SELECT id, title, original_amount, original_currency, exchange_rate,
                              COALESCE(actual_amount_cny, base_amount_cny) AS amount_cny
                       FROM expenses WHERE day_id = ? AND status = 'confirmed' ORDER BY occurred_at""",
                    (day["id"],),
                ).fetchall()
                journal = connection.execute(
                    "SELECT content FROM journal_entries WHERE day_id = ? AND status = 'confirmed' ORDER BY updated_at DESC LIMIT 1",
                    (day["id"],),
                ).fetchone()
                if events or expenses or journal:
                    result.append({
                        "dayNumber": day["day_number"],
                        "actualTimeline": [
                            {"order": index + 1, "time": event["time_text"] or event["occurred_at"][11:16], "text": event["content"]}
                            for index, event in enumerate(events)
                        ],
                        "actualExpenses": [dict(expense) for expense in expenses],
                        "journal": journal["content"] if journal else None,
                    })
            return jsonify({"tripId": trip_id, "days": result})

    @app.delete("/api/trips/<trip_id>")
    def delete_trip(trip_id: str):
        if g.trip_membership["role"] != "owner":
            return error("仅旅行所有者可删除旅行", 403)
        with connect() as connection:
            deleted = connection.execute("DELETE FROM trips WHERE id = ?", (trip_id,)).rowcount
        if not deleted:
            return error("旅行不存在", 404)
        # 攻略 JSON 是唯一数据源的镜像，删除业务记录时绝不连带擦除源文件。
        return jsonify({"ok": True})

    @app.get("/api/media")
    def media_download():
        rel_path = request.args.get("path", "")
        filename = request.args.get("filename", "")
        disposition = request.args.get("disposition", "attachment")
        signature = request.args.get("signature", "")
        signed_user_id = request.args.get("user_id", "")
        try:
            expires = int(request.args.get("expires", "0"))
        except ValueError:
            return error("签名参数不合法", 403)
        if signed_user_id != current_user_id() or disposition not in ("inline", "attachment") or not storage.verify_signature(
            rel_path, expires, disposition, filename, signed_user_id, signature,
        ):
            return error("媒体链接无效或已过期", 403)
        location, value = storage.resolve(rel_path)
        if location != "local" or not value:
            return error("媒体不存在", 404)
        with connect() as connection:
            asset = connection.execute("SELECT trip_id FROM media_assets WHERE original_path = ?", (rel_path,)).fetchone()
            if not asset or not membership(connection, asset["trip_id"]):
                return error("媒体不存在", 404)
        return send_file(value, as_attachment=disposition == "attachment", download_name=filename or None)

    @app.get("/api/trips/<trip_id>/members")
    def list_members(trip_id: str):
        if g.trip_membership["role"] != "owner":
            return error("仅旅行所有者可管理成员", 403)
        with connect() as connection:
            rows = connection.execute(
                """SELECT tm.id, tm.user_id, u.email, u.display_name, tm.role, tm.family,
                          tm.nickname, COALESCE(tm.color, u.color) AS color, tm.joined_at
                   FROM trip_members tm JOIN users u ON u.id = tm.user_id
                   WHERE tm.trip_id = ? ORDER BY tm.joined_at, tm.id""",
                (trip_id,),
            ).fetchall()
        return jsonify({"items": [dict(row) for row in rows]})

    @app.get("/ugc/<post_id>")
    def ugc_post(post_id: str):
        if not getattr(g, "is_ugc_origin", False):
            return error("页面不存在", 404)
        with connect() as connection:
            row = connection.execute(
                """SELECT m.original_path FROM posts p JOIN media_assets m ON m.id = p.html_asset_id
                   WHERE p.id = ? AND p.kind = 'html' AND p.status = 'published'
                     AND m.status = 'verified' AND m.mime_type = 'text/html'""",
                (post_id,),
            ).fetchone()
        if not row:
            return error("页面不存在", 404)
        location, value = storage.resolve(row["original_path"])
        if location != "local" or not value:
            return error("页面不存在", 404)
        response = send_file(value, mimetype="text/html")
        response.headers["Content-Type"] = "text/html; charset=utf-8"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; "
            "script-src 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net https://unpkg.com; "
            "style-src 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com https://fonts.googleapis.com; "
            "img-src * data: blob:; font-src https://fonts.gstatic.com data:; "
            "connect-src 'none'; form-action 'none'; "
            "frame-ancestors https://travel.curiosityktcat.cn; base-uri 'none';"
        )
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.patch("/api/trips/<trip_id>/members/<user_id>")
    def update_member(trip_id: str, user_id: str):
        if g.trip_membership["role"] != "owner":
            return error("仅旅行所有者可管理成员", 403)
        body = json_body()
        updates: dict[str, object] = {}
        if "role" in body:
            if body["role"] not in {"owner", "member", "viewer"}:
                return error("role 不合法")
            updates["role"] = body["role"]
        if "family" in body:
            if body["family"] not in {"A", "B", None}:
                return error("family 不合法")
            updates["family"] = body["family"]
        for key in ("nickname", "color"):
            if key in body:
                value = str(body[key] or "").strip()
                if len(value) > 80:
                    return error(f"{key} 过长")
                updates[key] = value or None
        if not updates:
            return error("没有可修改字段")
        with connect() as connection:
            target = connection.execute(
                "SELECT role FROM trip_members WHERE trip_id = ? AND user_id = ?", (trip_id, user_id),
            ).fetchone()
            if not target:
                return error("成员不存在", 404)
            if target["role"] == "owner" and updates.get("role") not in (None, "owner"):
                owner_count = connection.execute(
                    "SELECT COUNT(*) FROM trip_members WHERE trip_id = ? AND role = 'owner'", (trip_id,),
                ).fetchone()[0]
                if owner_count <= 1:
                    return error("旅行必须至少保留一名所有者", 409)
            assignments = ", ".join(f"{key} = ?" for key in updates)
            connection.execute(
                f"UPDATE trip_members SET {assignments} WHERE trip_id = ? AND user_id = ?",
                (*updates.values(), trip_id, user_id),
            )
        return jsonify({"ok": True})

    @app.get("/assets/<path:filename>")
    def assets(filename: str):
        return send_from_directory(DIST_DIR / "assets", filename)

    @app.get("/manifest.webmanifest")
    @app.get("/sw.js")
    def public_file():
        filename = request.path.lstrip("/")
        directory = DIST_DIR if (DIST_DIR / filename).is_file() else PUBLIC_DIR
        return send_from_directory(directory, filename)

    @app.get("/icons/<path:filename>")
    def icons(filename: str):
        directory = DIST_DIR / "icons" if (DIST_DIR / "icons" / filename).is_file() else PUBLIC_DIR / "icons"
        return send_from_directory(directory, filename)

    @app.get("/")
    @app.get("/login")
    @app.get("/register")
    @app.get("/verify-email")
    @app.get("/change-password")
    @app.get("/guide/<path:subpath>")
    @app.get("/journal/<path:subpath>")
    @app.get("/post/<path:subpath>")
    @app.get("/me")
    @app.get("/admin/moderation")
    @app.get("/trip/<path:subpath>")
    @app.get("/m")
    @app.get("/m/<path:subpath>")
    def spa(subpath: str = ""):
        index = DIST_DIR / "index.html"
        if not index.is_file():
            return error("前端尚未构建", 503)
        guide_match = re.fullmatch(r"/guide/([^/]+)", request.path)
        if guide_match:
            trip_id = guide_match.group(1)
            trip_dir = DATA_DIR / "trips" / safe_segment(trip_id, "invalid")
            with connect() as connection:
                visible = connection.execute(
                    "SELECT guide_public FROM trips WHERE id = ?", (trip_id,),
                ).fetchone()
            if not visible or not visible["guide_public"] or not trip_dir.is_dir():
                return error("攻略不存在", 404)
            payload = public_guide_payload(
                read_json(trip_dir / "trip.json"), read_json(trip_dir / "places.json"),
                read_json(trip_dir / "routes.json"), read_json(trip_dir / "budget.json"),
                read_json(trip_dir / "packing.json"), read_json(trip_dir / "sources.json"),
            )
            # curl 验收和禁用 JS 的浏览器也能读到景点名；注入内容仍来自同一个白名单序列化器。
            serialized = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
            html = index.read_text(encoding="utf-8").replace(
                "</head>", f'<script type="application/json" id="public-guide-data">{serialized}</script></head>',
            )
            response = Response(html, content_type="text/html; charset=utf-8")
            response.headers["Cache-Control"] = "no-store"
            return response
        response = send_file(index)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/<path:subpath>")
    def spa_fallback(subpath: str):
        if subpath.startswith("api/"):
            return error("接口不存在", 404)
        return spa(subpath)

    return app


app = create_app()
