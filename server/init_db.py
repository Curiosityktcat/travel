"""创建旅行数据库结构，可用 ``python3 -m server.init_db`` 重复执行。"""

from pathlib import Path

from .db import connect, database_path


def _columns(connection, table: str) -> set[str]:
    return {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}


def _migrate_expense_split_method(connection) -> None:
    table_sql = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'expenses'",
    ).fetchone()["sql"]
    if "'family'" in table_sql:
        return
    # SQLite 不能修改 CHECK；用同结构新表替换，才能让既有库接受“两家平分”且保留全部账目。
    connection.executescript("""
        PRAGMA foreign_keys = OFF;
        BEGIN;
        CREATE TABLE expenses_with_family (
          id TEXT PRIMARY KEY,
          client_id TEXT NOT NULL UNIQUE,
          capture_id TEXT UNIQUE REFERENCES captures(id) ON DELETE SET NULL,
          trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
          day_id TEXT REFERENCES days(id) ON DELETE SET NULL,
          occurred_at TEXT NOT NULL,
          title TEXT NOT NULL,
          category TEXT,
          place_id TEXT REFERENCES places(id) ON DELETE SET NULL,
          original_amount REAL NOT NULL,
          original_currency TEXT NOT NULL,
          exchange_rate REAL NOT NULL,
          base_amount_cny REAL NOT NULL,
          actual_amount_cny REAL,
          payer_id TEXT REFERENCES users(id) ON DELETE SET NULL,
          split_method TEXT NOT NULL DEFAULT 'equal' CHECK (split_method IN ('equal', 'family', 'exact', 'percentage', 'shares')),
          payment_method TEXT CHECK (payment_method IN ('cash', 'credit_card', 'debit_card', 'mobile_pay')),
          receipt_media_id TEXT REFERENCES media_assets(id) ON DELETE SET NULL,
          note TEXT,
          status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed')),
          created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        INSERT INTO expenses_with_family SELECT * FROM expenses;
        DROP TABLE expenses;
        ALTER TABLE expenses_with_family RENAME TO expenses;
        COMMIT;
        PRAGMA foreign_keys = ON;
    """)


def _migrate_existing_tables(connection) -> None:
    """旧库已存在时 CREATE TABLE 不会补列，因此只做可重复的加列迁移以保留实拍数据。"""
    user_columns = _columns(connection, "users")
    user_additions = {
        "email": "TEXT",
        "password_hash": "TEXT",
        "color": "TEXT",
        "must_change_password": "INTEGER NOT NULL DEFAULT 1 CHECK (must_change_password IN (0, 1))",
        "status": "TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled'))",
        "last_login_at": "TEXT",
        # 旧的四个成员账号是人工创建并已在使用，迁移时视为已验证；新注册账号由接口显式写 0。
        "email_verified": "INTEGER NOT NULL DEFAULT 1 CHECK (email_verified IN (0, 1))",
    }
    for name, definition in user_additions.items():
        if name not in user_columns:
            connection.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")

    member_columns = _columns(connection, "trip_members")
    member_additions = {
        "id": "TEXT",
        "family": "TEXT CHECK (family IN ('A', 'B') OR family IS NULL)",
        "nickname": "TEXT",
        "color": "TEXT",
        "joined_at": "TEXT",
    }
    for name, definition in member_additions.items():
        if name not in member_columns:
            connection.execute(f"ALTER TABLE trip_members ADD COLUMN {name} {definition}")
    # 旧行补稳定标识，避免成员管理接口依赖 SQLite 隐式 rowid。
    connection.execute("UPDATE trip_members SET id = lower(hex(randomblob(16))) WHERE id IS NULL")
    connection.execute("UPDATE trip_members SET joined_at = CURRENT_TIMESTAMP WHERE joined_at IS NULL")
    connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email) WHERE email IS NOT NULL")
    connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_trip_members_id ON trip_members(id) WHERE id IS NOT NULL")

    trip_columns = _columns(connection, "trips")
    trip_additions = {
        "guide_public": "INTEGER NOT NULL DEFAULT 1 CHECK (guide_public IN (0, 1))",
        "itinerary_public": "INTEGER NOT NULL DEFAULT 0 CHECK (itinerary_public IN (0, 1))",
    }
    for name, definition in trip_additions.items():
        if name not in trip_columns:
            connection.execute(f"ALTER TABLE trips ADD COLUMN {name} {definition}")

    journal_columns = _columns(connection, "journal_entries")
    if "visibility" not in journal_columns:
        connection.execute(
            "ALTER TABLE journal_entries ADD COLUMN visibility TEXT NOT NULL DEFAULT 'private' "
            "CHECK (visibility IN ('public', 'members', 'private'))",
        )
    _migrate_expense_split_method(connection)


def init_database() -> None:
    schema = (Path(__file__).resolve().parent / "schema.sql").read_text(encoding="utf-8")
    with connect() as connection:
        connection.executescript(schema)
        _migrate_existing_tables(connection)


def main() -> None:
    init_database()
    print(f"数据库结构已就绪：{database_path()}")


if __name__ == "__main__":
    main()
