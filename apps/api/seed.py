"""Maintenance-only, digest-pinned import of the original v1 catalogue."""

import csv
import hashlib
import io
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, Engine, Table, create_engine, text
from sqlalchemy.dialects.postgresql import insert

from .availability import schedule
from .commerce.policy import Restrictions, food_blocker
from .commerce.wire import Data
from .db.connection import psycopg_url
from .db.schema import descriptions, dishes, restaurants

SOURCES = {
    "restaurants.json": "4b5456c2fc5d90e8f641a93bf0ed376503597e3eab25f3b7b5b1142235eaed08",
    "restaurants.csv": "49dd90a100c5cab710b88e5e828d7276fa050f7d9f3ebf842f0caca1d6814dd8",
    "dishes.json": "c83e1dea36bc499cc46e5b01205694a7c3315d16720ab6caea08b3ed15b15c23",
    "dishes.csv": "ed8fe10bc0f576be5444e81fe093d5c9e68ee53c09640669550bb54640b92f95",
}


def field(k: str, v: str) -> Any:
    if k == "allergens":
        return v.split(";") if v else []
    if k in {"is_open", "jain_friendly"}:
        return {"True": True, "False": False}[v]
    if k in {"price", "price_band", "spice_level", "prep_minutes"}:
        return int(v)
    if k in {"lat", "lng", "rating"}:
        return float(v)
    return v


def load(folder: Path, kind: str, prefix: str, count: int, width: int) -> list[Data]:
    def read(name: str) -> str:
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != SOURCES[name]:
            raise ValueError("Source checksum differs")
        return data.decode("utf-8-sig")

    original: list[Data] = json.loads(read(kind + ".json"))
    companion = [
        {k: field(k, v) for k, v in row.items()}
        for row in csv.DictReader(io.StringIO(read(kind + ".csv"), newline=""))
    ]
    original.sort(key=lambda x: x["id"])
    if original != sorted(companion, key=lambda x: x["id"]):
        raise ValueError("Source formats disagree")
    if [r["id"] for r in original] != [f"{prefix}{i:0{width}}" for i in range(1, count + 1)]:
        raise ValueError("Invalid source IDs")
    return original


def upsert(db: Connection, table: Table, key: str, rows: list[Data]) -> None:
    stmt = insert(table)
    stmt = stmt.on_conflict_do_update(
        index_elements=[table.c[key]], set_={k: stmt.excluded[k] for k in rows[0] if k != key}
    )
    for start in range(0, len(rows), 300):
        db.execute(stmt, rows[start : start + 300])


def seed(engine: Engine, folder: Path) -> tuple[int, int]:
    vendors = load(folder, "restaurants", "R", 120, 3)
    items = load(folder, "dishes", "D", 3000, 4)
    if any(schedule(r["open_hours"]) is None for r in vendors):
        raise ValueError("Invalid restaurant schedule")
    if sorted(Counter(v["city"] for v in vendors).values()) != [20] * 6 or Counter(
        d["restaurant_id"] for d in items
    ) != {v["id"]: 25 for v in vendors}:
        raise ValueError("Invalid catalogue distribution")
    unrestricted = Restrictions("nonveg", [], 0, None)
    if any(
        food_blocker(d, unrestricted) or len(set(d["allergens"])) != len(d["allergens"])
        for d in items
    ):
        raise ValueError("Invalid labels")
    raw = [{"restaurant_id": r["id"], "raw": r.pop("description")} for r in vendors]
    for v in vendors:
        v["latitude"] = v.pop("lat")
        v["longitude"] = v.pop("lng")
    for d in items:
        d["price_paise"] = d.pop("price") * 100
    with engine.begin() as db:
        db.execute(text("select pg_advisory_xact_lock(20261221,1)"))
        upsert(db, restaurants, "id", vendors)
        upsert(db, descriptions, "restaurant_id", raw)
        upsert(db, dishes, "id", items)
    return len(vendors), len(items)


if __name__ == "__main__":
    try:
        engine = create_engine(
            psycopg_url(os.environ["MIGRATION_DATABASE_URL"]), hide_parameters=True
        )
        try:
            counts = seed(engine, Path(os.environ["CATALOGUE_DIR"]))
            print(f"Imported {counts[0]} restaurants and {counts[1]} dishes")
        finally:
            engine.dispose()
    except Exception:
        raise SystemExit(
            "Catalogue import failed. Check source, migrations and maintenance role."
        ) from None
