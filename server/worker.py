"""持久任务轮询器；Phase 2A 只搭骨架，不提前执行转写或 AI。"""

from __future__ import annotations

import threading
import time

from .db import connect


_started = False
_lock = threading.Lock()


def _poll_forever() -> None:
    while True:
        # 当前阶段没有异步处理器，仍查询队列是为了验证数据库重启后任务不会丢。
        # B/C 阶段只需在这里按 kind 领取任务，不用更换队列基础设施。
        with connect() as connection:
            connection.execute("SELECT id FROM sync_jobs WHERE status = 'pending' AND available_at <= CURRENT_TIMESTAMP LIMIT 1").fetchone()
        time.sleep(2)


def start_worker() -> None:
    global _started
    with _lock:
        if _started:
            return
        thread = threading.Thread(target=_poll_forever, name="travel-sync-worker", daemon=True)
        thread.start()
        _started = True

