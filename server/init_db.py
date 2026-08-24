"""创建旅行数据库结构，可用 ``python3 -m server.init_db`` 重复执行。"""

from pathlib import Path

from .db import connect, database_path


def init_database() -> None:
    schema = (Path(__file__).resolve().parent / "schema.sql").read_text(encoding="utf-8")
    with connect() as connection:
        connection.executescript(schema)


def main() -> None:
    init_database()
    print(f"数据库结构已就绪：{database_path()}")


if __name__ == "__main__":
    main()

