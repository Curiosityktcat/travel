"""用 SQLite 实现小规模站点所需的固定窗口限流。"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone


def _window_start(now: datetime, seconds: int) -> str:
    timestamp = int(now.timestamp())
    return datetime.fromtimestamp(timestamp - timestamp % seconds, timezone.utc).isoformat(timespec="seconds")


def consume(connection, action: str, subject: str, limit: int, window_seconds: int) -> bool:
    """原子占用一次额度；返回 False 表示当前窗口已经用尽。"""
    now = datetime.now(timezone.utc)
    window = _window_start(now, window_seconds)
    # subject 可能是邮箱或 IP；摘要足以区分限流主体，数据库泄露时也少暴露一份标识。
    subject_hash = hashlib.sha256(subject.encode("utf-8")).hexdigest()
    row_id = hashlib.sha256(f"{action}:{subject_hash}:{window}".encode("utf-8")).hexdigest()
    connection.execute(
        """INSERT INTO rate_limits(id, action, subject, window_start, count)
           VALUES (?, ?, ?, ?, 1)
           ON CONFLICT(action, subject, window_start) DO UPDATE SET count = count + 1""",
        (row_id, action, subject_hash, window),
    )
    count = connection.execute("SELECT count FROM rate_limits WHERE id = ?", (row_id,)).fetchone()[0]
    # 顺手清理两天前的窗口，避免一个无需 Redis 的方案变成无限增长的日志表。
    connection.execute(
        "DELETE FROM rate_limits WHERE window_start < ?",
        ((now - timedelta(days=2)).isoformat(timespec="seconds"),),
    )
    return count <= limit
