"""公开区权限回归：重点防止新增 API 忘记进入统一登录闸门。"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path


temporary = tempfile.TemporaryDirectory(prefix="travel-public-")
os.environ["TRAVEL_DB_PATH"] = str(Path(temporary.name) / "travel.db")
os.environ["TRAVEL_MEDIA_ROOT"] = str(Path(temporary.name) / "media")
os.environ["SECRET_KEY"] = "public-acceptance-only"
os.environ["TRAVEL_DISABLE_WORKER"] = "1"
os.environ["TRAVEL_COOKIE_SECURE"] = "0"
os.environ["TRAVEL_CAPTCHA_ON"] = "0"

from server.app import app  # noqa: E402  环境变量必须先于 Flask 模块设置。
from server.init_db import init_database  # noqa: E402
from server.seed_from_json import DATA_ROOT, seed_trip  # noqa: E402


init_database()
for trip_file in DATA_ROOT.glob("*/trip.json"):
    seed_trip(trip_file.parent)
client = app.test_client()
public_api_exact = {"/api/auth/login", "/api/auth/logout", "/api/auth/register", "/api/auth/verify-email"}


def concrete_path(rule: str) -> str:
    values = {
        "trip_id": "2026-egypt", "upload_id": "missing", "part_number": "0",
        "expense_id": "missing", "comment_id": "missing", "post_id": "missing",
        "user_id": "missing", "journal_id": "missing",
    }
    return re.sub(r"<(?:[^:>]+:)?([^>]+)>", lambda match: values.get(match.group(1), "missing"), rule)


failures: list[str] = []
checked = 0
for rule in app.url_map.iter_rules():
    path = str(rule)
    if not path.startswith("/api/") or path.startswith("/api/public/") or path in public_api_exact:
        continue
    method = next((name for name in sorted(rule.methods) if name not in {"HEAD", "OPTIONS"}), "GET")
    response = client.open(concrete_path(path), method=method)
    checked += 1
    if response.status_code == 200:
        failures.append(f"{method} {path}")

print(f"未登录 API 闸门断言：检查 {checked} 条非公开规则")
if failures:
    print("以下规则错误返回 200：")
    for failure in failures:
        print(f"  - {failure}")
    raise SystemExit(1)
print("未登录访问无一返回 200，断言通过。")
