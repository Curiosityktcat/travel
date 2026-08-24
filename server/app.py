"""旅行采集 API。启动方式：``flask --app server.app run``。"""

from __future__ import annotations

import json
import math
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request, send_file

from . import storage
from .db import connect
from .init_db import init_database
from .worker import start_worker


SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SAFE_SEGMENT_PATTERN = re.compile(r"[^0-9A-Za-z._\-\u4e00-\u9fff]+")
CAPTURE_KINDS = {"voice", "photo", "text", "expense", "guide"}
SPLIT_METHODS = {"equal", "exact", "percentage", "shares"}
PAYMENT_METHODS = {"cash", "credit_card", "debit_card", "mobile_pay"}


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


def media_payload(row) -> dict:
    signed = ""
    if row["status"] == "verified" and row["original_path"]:
        signed = storage.signed_url(row["original_path"], row["original_filename"], inline=True)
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


def capture_payload(connection, row) -> dict:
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
        "media": [media_payload(media) for media in media_rows],
    }


def create_app() -> Flask:
    app = Flask(__name__)
    # 单个分片限制在 8MB，弱网失败只重传小片，也避开反代的大请求限制。
    app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("TRAVEL_MAX_PART_BYTES", str(8 * 1024 * 1024)))
    init_database()
    if os.environ.get("TRAVEL_DISABLE_WORKER") != "1":
        start_worker()

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True})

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
        if source_type not in {"phone", "camera"}:
            return error("sourceType 只能是 phone 或 camera")
        upload_id = new_id("media")
        rel_path = f"trips/{safe_segment(trip_id, 'trip')}/{date}/{person}/{device}/{safe_segment(original_filename, 'upload.bin')}"
        with connect() as connection:
            existing = connection.execute("SELECT * FROM media_assets WHERE client_id = ?", (client_id,)).fetchone()
            if existing:
                return jsonify(media_payload(existing))
            if not ensure_trip(connection, trip_id):
                return error("旅行不存在", 404)
            day = find_day(connection, trip_id, occurred_at)
            connection.execute(
                """INSERT INTO media_assets(
                     id, client_id, trip_id, day_id, source_device, source_type, original_filename,
                     original_path, taken_at, latitude, longitude, location_name, checksum, mime_type,
                     file_size, is_raw, sensitive, upload_part_size)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    upload_id, client_id, trip_id, day["id"] if day else None,
                    str(body.get("device") or "unknown-device"), source_type,
                    original_filename, rel_path, occurred_at, body.get("latitude"), body.get("longitude"),
                    body.get("locationName"), checksum, str(body["mimeType"]), file_size,
                    int(bool(body.get("isRaw"))), int(bool(body.get("sensitive"))), part_size,
                ),
            )
            row = connection.execute("SELECT * FROM media_assets WHERE id = ?", (upload_id,)).fetchone()
            return jsonify(media_payload(row)), 201

    @app.put("/api/uploads/<upload_id>/part/<int:part_number>")
    def upload_part(upload_id: str, part_number: int):
        with connect() as connection:
            row = connection.execute("SELECT * FROM media_assets WHERE id = ?", (upload_id,)).fetchone()
            if not row:
                return error("上传任务不存在", 404)
            if row["status"] == "verified":
                return jsonify(media_payload(row))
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
            if row["status"] == "verified":
                return jsonify(media_payload(row))
            part_count = max(1, math.ceil(row["file_size"] / row["upload_part_size"]))
            received = set(json.loads(row["upload_parts_json"]))
            missing = sorted(set(range(part_count)) - received)
            if missing:
                return error(f"仍缺少分片：{missing}", 409)
            target_existed = storage.exists(row["original_path"])
            try:
                if target_existed:
                    size, digest = storage.checksum(row["original_path"])
                else:
                    size, digest = storage.assemble_parts(upload_id, part_count, row["original_path"])
            except (FileNotFoundError, FileExistsError, ValueError) as exc:
                return error(str(exc), 409)
            if size != row["file_size"] or digest != row["checksum"]:
                # 同目录同名但内容不同只能报冲突，绝不能为新上传删除已经校验过的原件。
                if not target_existed:
                    storage.delete(row["original_path"])
                connection.execute("UPDATE media_assets SET status = 'failed' WHERE id = ?", (upload_id,))
                return error("目标已有不同文件，或整文件 sha256 校验失败", 409 if target_existed else 422)
            connection.execute(
                "UPDATE media_assets SET status = 'verified', uploaded_at = ? WHERE id = ?",
                (now_iso(), upload_id),
            )
            storage.cleanup_parts(upload_id)
            verified = connection.execute("SELECT * FROM media_assets WHERE id = ?", (upload_id,)).fetchone()
            return jsonify(media_payload(verified))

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
                return jsonify(capture_payload(connection, existing))
            if not ensure_trip(connection, trip_id):
                return error("旅行不存在", 404)
            day = find_day(connection, trip_id, occurred_at)
            metadata = body.get("metadata") if isinstance(body.get("metadata"), dict) else {}
            connection.execute(
                """INSERT INTO captures(id, client_id, trip_id, day_id, kind, occurred_at, latitude,
                     longitude, location_name, text_content, metadata_json, sensitive, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft')""",
                (capture_id, client_id, trip_id, day["id"] if day else None, kind, occurred_at,
                 body.get("latitude"), body.get("longitude"), body.get("locationName"), body.get("text"),
                 json.dumps(metadata, ensure_ascii=False), int(bool(body.get("sensitive")))),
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
            return jsonify(capture_payload(connection, row)), 201

    @app.patch("/api/expenses/<expense_id>")
    def update_expense(expense_id: str):
        body = json_body()
        client_id = str(body.get("clientId") or "")
        if not client_id:
            return error("修改开销必须提供 clientId 幂等键")
        with connect() as connection:
            existing_change = connection.execute("SELECT expense_id FROM expense_rate_history WHERE client_id = ?", (client_id,)).fetchone()
            if existing_change:
                row = connection.execute("SELECT * FROM expenses WHERE id = ?", (existing_change["expense_id"],)).fetchone()
                return jsonify(dict(row))
            row = connection.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
            if not row:
                return error("开销不存在", 404)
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
                     row["base_amount_cny"], new_base, body.get("changedBy")),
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
            return jsonify({"items": [capture_payload(connection, row) for row in rows]})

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
                 body.get("receiptMediaId"), body.get("note"), body.get("createdBy")),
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

    @app.get("/api/media")
    def media_download():
        rel_path = request.args.get("path", "")
        filename = request.args.get("filename", "")
        disposition = request.args.get("disposition", "attachment")
        signature = request.args.get("signature", "")
        try:
            expires = int(request.args.get("expires", "0"))
        except ValueError:
            return error("签名参数不合法", 403)
        if disposition not in ("inline", "attachment") or not storage.verify_signature(rel_path, expires, disposition, filename, signature):
            return error("媒体链接无效或已过期", 403)
        location, value = storage.resolve(rel_path)
        if location != "local" or not value:
            return error("媒体不存在", 404)
        return send_file(value, as_attachment=disposition == "attachment", download_name=filename or None)

    return app


app = create_app()
