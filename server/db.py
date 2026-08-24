"""SQLite 连接与事务入口。"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path


SERVER_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = SERVER_DIR / "travel.db"


def database_path() -> Path:
    """允许测试和部署显式换库，避免误碰正式旅行数据。"""
    return Path(os.environ.get("TRAVEL_DB_PATH", DEFAULT_DB_PATH)).expanduser().resolve()


def connect() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection

