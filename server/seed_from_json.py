"""把攻略 JSON 幂等镜像到数据库；脚本绝不回写攻略文件。"""

from __future__ import annotations

import json
from pathlib import Path

from .db import connect
from .init_db import init_database


ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT / "src" / "data" / "trips"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def seed_trip(trip_dir: Path) -> tuple[int, int, int]:
    trip = read_json(trip_dir / "trip.json")
    days = read_json(trip_dir / "days.json")
    places = read_json(trip_dir / "places.json")
    trip_id = trip["id"]

    with connect() as connection:
        connection.execute(
            """INSERT INTO trips(id, title, start_date, end_date, travelers, status, source_updated_at)
               VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(id) DO UPDATE SET title=excluded.title, start_date=excluded.start_date,
                 end_date=excluded.end_date, travelers=excluded.travelers, status=excluded.status,
                 source_updated_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP""",
            (trip_id, trip["title"], trip["startDate"], trip["endDate"], trip["travelers"], trip["status"]),
        )
        for day in days:
            day_id = f"{trip_id}:day:{day['dayNumber']}"
            connection.execute(
                """INSERT INTO days(id, trip_id, day_number, date, city, title) VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET date=excluded.date, city=excluded.city, title=excluded.title""",
                (day_id, trip_id, day["dayNumber"], day["date"], day["city"], day["title"]),
            )
        for place in places:
            latitude, longitude = place["coordinates"]
            connection.execute(
                """INSERT INTO places(id, trip_id, source_key, name, latitude, longitude, introduction)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET name=excluded.name, latitude=excluded.latitude,
                     longitude=excluded.longitude, introduction=excluded.introduction""",
                (f"{trip_id}:place:{place['key']}", trip_id, place["key"], place["name"], latitude, longitude, place["introduction"]),
            )

        # 计划事件完全由 JSON 派生，重建比猜测逐行差异可靠，同时不会触碰任何实际记录。
        connection.execute("DELETE FROM planned_events WHERE trip_id = ?", (trip_id,))
        event_count = 0
        for day in days:
            day_id = f"{trip_id}:day:{day['dayNumber']}"
            for slot in day["plannedTimeline"]:
                event_count += 1
                connection.execute(
                    "INSERT INTO planned_events(id, trip_id, day_id, sort_order, time_text, content) VALUES (?, ?, ?, ?, ?, ?)",
                    (f"{day_id}:event:{slot['order']}", trip_id, day_id, slot["order"], slot["time"], slot["text"]),
                )
    return len(days), len(places), event_count


def main() -> None:
    init_database()
    totals = [0, 0, 0]
    trip_dirs = sorted(path.parent for path in DATA_ROOT.glob("*/trip.json"))
    for trip_dir in trip_dirs:
        result = seed_trip(trip_dir)
        totals = [left + right for left, right in zip(totals, result)]
    print(f"镜像完成：{len(trip_dirs)} 次旅行 / {totals[0]} 天 / {totals[1]} 景点 / {totals[2]} 个计划事件")


if __name__ == "__main__":
    main()

