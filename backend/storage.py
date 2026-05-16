from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from config import settings

DB_PATH = Path(__file__).parent / settings.db_path

EXPECTED_COLUMNS: dict[str, str] = {
    "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
    "ts": "TEXT NOT NULL",
    "animal": "TEXT NOT NULL",
    "confidence": "REAL NOT NULL",
    "lat": "REAL",
    "lon": "REAL",
    "camera_lat": "REAL",
    "camera_lon": "REAL",
    "distance_m": "REAL",
    "bearing_deg": "REAL",
    "device_id": "TEXT NOT NULL",
    "image_path": "TEXT",
    "raw_label": "TEXT",
    "meta": "TEXT",
}


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _existing_columns(conn: sqlite3.Connection) -> set[str]:
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(events)")
    rows = cur.fetchall()
    return {str(r[1]) for r in rows}


def init_db() -> None:
    conn = _connect()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            animal TEXT NOT NULL,
            confidence REAL NOT NULL,
            lat REAL,
            lon REAL,
            camera_lat REAL,
            camera_lon REAL,
            distance_m REAL,
            bearing_deg REAL,
            device_id TEXT NOT NULL,
            image_path TEXT,
            raw_label TEXT,
            meta TEXT
        )
        """
    )

    cols = _existing_columns(conn)
    for col, col_type in EXPECTED_COLUMNS.items():
        if col not in cols:
            cur.execute(f"ALTER TABLE events ADD COLUMN {col} {col_type}")

    cur.execute("CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_events_animal ON events(animal)")
    conn.commit()
    conn.close()


def insert_event(row: dict[str, Any]) -> int:
    conn = _connect()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO events (
            ts, animal, confidence, lat, lon, camera_lat, camera_lon,
            distance_m, bearing_deg, device_id, image_path, raw_label, meta
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["ts"],
            row["animal"],
            row["confidence"],
            row.get("lat"),
            row.get("lon"),
            row.get("camera_lat"),
            row.get("camera_lon"),
            row.get("distance_m"),
            row.get("bearing_deg"),
            row["device_id"],
            row.get("image_path"),
            row.get("raw_label"),
            json.dumps(row.get("meta")) if row.get("meta") is not None else None,
        ),
    )
    conn.commit()
    event_id = int(cur.lastrowid)
    conn.close()
    return event_id


def list_events(limit: int = 100) -> list[dict[str, Any]]:
    conn = _connect()
    cur = conn.cursor()
    cur.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    for r in rows:
        if r.get("meta"):
            try:
                r["meta"] = json.loads(r["meta"])
            except Exception:
                pass
    return rows


def get_event(event_id: int) -> dict[str, Any] | None:
    conn = _connect()
    cur = conn.cursor()
    cur.execute("SELECT * FROM events WHERE id = ?", (event_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    out = dict(row)
    if out.get("meta"):
        try:
            out["meta"] = json.loads(out["meta"])
        except Exception:
            pass
    return out


def update_event_meta(event_id: int, meta: dict[str, Any]) -> bool:
    conn = _connect()
    cur = conn.cursor()
    cur.execute("UPDATE events SET meta = ? WHERE id = ?", (json.dumps(meta), event_id))
    conn.commit()
    changed = cur.rowcount > 0
    conn.close()
    return changed


def summary() -> dict[str, Any]:
    conn = _connect()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS c FROM events")
    total = int(cur.fetchone()["c"])

    cur.execute(
        """
        SELECT animal, COUNT(*) AS c
        FROM events
        GROUP BY animal
        ORDER BY c DESC
        LIMIT 10
        """
    )
    by_animal = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"total_events": total, "by_animal": by_animal}



