"""从人员 JSON 幂等创建账号，并加入指定旅行。"""

from __future__ import annotations

import argparse
import json
import secrets
import string
import uuid
from pathlib import Path

from werkzeug.security import generate_password_hash

from .db import connect
from .init_db import init_database


TRIP_ID = "2026-egypt"
ROLES = {"owner", "member", "viewer"}
FAMILIES = {"A", "B", None}
PASSWORD_ALPHABET = string.ascii_letters + string.digits


def initial_password() -> str:
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(12))


def read_people(path: Path) -> list[dict]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list):
        raise ValueError("人员清单必须是 JSON 数组")
    return value


def create_people(path: Path) -> None:
    people = read_people(path)
    init_database()
    with connect() as connection:
        if not connection.execute("SELECT 1 FROM trips WHERE id = ?", (TRIP_ID,)).fetchone():
            raise ValueError(f"旅行 {TRIP_ID} 不存在，请先运行 seed_from_json")
        for index, person in enumerate(people, start=1):
            if not isinstance(person, dict):
                raise ValueError(f"第 {index} 项必须是对象")
            email = str(person.get("email") or "").strip().lower()
            display_name = str(person.get("display_name") or "").strip()
            role = person.get("role")
            family = person.get("family")
            color = str(person.get("color") or "").strip() or None
            if not email or "@" not in email or not display_name or role not in ROLES or family not in FAMILIES:
                raise ValueError(f"第 {index} 项的 email、display_name、role 或 family 不合法")
            if connection.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                print(f"{email}：已存在，跳过")
                continue
            password = initial_password()
            user_id = f"user_{uuid.uuid4().hex}"
            connection.execute(
                """INSERT INTO users(id, email, password_hash, display_name, color, must_change_password,
                     status, email_verified) VALUES (?, ?, ?, ?, ?, 1, 'active', 1)""",
                (user_id, email, generate_password_hash(password), display_name, color),
            )
            connection.execute(
                """INSERT INTO trip_members(id, trip_id, user_id, role, family, nickname, color)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (f"member_{uuid.uuid4().hex}", TRIP_ID, user_id, role, family, display_name, color),
            )
            # 初始密码只出现于本次标准输出，不写日志文件或人员清单。
            print(f"{email}：已创建，初始密码 {password}")


def main() -> None:
    parser = argparse.ArgumentParser(description="创建旅行成员账号")
    parser.add_argument("people_json", type=Path, help="人员 JSON 文件")
    args = parser.parse_args()
    create_people(args.people_json.expanduser().resolve())


if __name__ == "__main__":
    main()
