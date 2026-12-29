"""Privacy-minimal, model-agnostic table occupancy handoff.

NO AI model or camera is connected here. Only trusted local inference code should
call publish_observation; intentionally no public HTTP write endpoint exists.
Do not store frame bytes, faces, identifiers, or image URLs.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import math
import sqlite3

from .db import connect

FRESH_FOR = timedelta(minutes=5)
CREATE = """
CREATE TABLE IF NOT EXISTS occupancy_observations (
    place_id INTEGER PRIMARY KEY REFERENCES places(id) ON DELETE CASCADE,
    captured_at TEXT NOT NULL,
    model_version TEXT NOT NULL,
    empty_tables INTEGER NOT NULL CHECK(empty_tables >= 0),
    occupied_tables INTEGER NOT NULL CHECK(occupied_tables >= 0),
    uncertain_tables INTEGER NOT NULL CHECK(uncertain_tables >= 0),
    confidence REAL CHECK(confidence BETWEEN 0 AND 1),
    CHECK(empty_tables + occupied_tables + uncertain_tables > 0)
);
"""

def _utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("captured_at must be timezone-aware")
    return value.astimezone(timezone.utc)

def initialize():
    with closing(connect()) as conn, conn:
        conn.executescript(CREATE)

def publish_observation(place_id, *, captured_at, empty_tables, occupied_tables,
                        uncertain_tables=0, confidence=None, model_version):
    """Trusted Python-only adapter for a future evaluated inference pipeline.

    A detected empty TABLE is not proof that a SEAT is available.
    Publishing video frames over HTTP or exposing a remote write API is NOT part
    of this integration contract.
    """
    if type(place_id) is not int or place_id <= 0:
        raise ValueError("place_id must be a positive integer")
    counts = (empty_tables, occupied_tables, uncertain_tables)
    if any(type(n) is not int or n < 0 for n in counts) or sum(counts) == 0:
        raise ValueError("counts must be nonnegative integers with at least one detected table")
    if not isinstance(model_version, str) or not (1 <= len(model_version.strip()) <= 80):
        raise ValueError("model_version is required, maximum 80 characters")
    if confidence is not None and (isinstance(confidence, bool) or
                                   not isinstance(confidence, (float, int)) or
                                   not math.isfinite(confidence) or not 0 <= confidence <= 1):
        raise ValueError("confidence must be a finite number between 0 and 1")
    captured = _utc(captured_at)
    now = datetime.now(timezone.utc)
    if captured > now + timedelta(minutes=1) or captured < now - timedelta(days=1):
        raise ValueError("capture time outside accepted window")
    with closing(connect()) as conn, conn:
        if not conn.execute("SELECT 1 FROM places WHERE id=?", (place_id,)).fetchone():
            raise ValueError("unknown place ID")
        conn.execute("""
          INSERT INTO occupancy_observations
          (place_id,captured_at,model_version,empty_tables,occupied_tables,uncertain_tables,confidence)
          VALUES (?,?,?,?,?,?,?)
          ON CONFLICT(place_id) DO UPDATE SET
          captured_at=excluded.captured_at, model_version=excluded.model_version,
          empty_tables=excluded.empty_tables, occupied_tables=excluded.occupied_tables,
          uncertain_tables=excluded.uncertain_tables, confidence=excluded.confidence
          WHERE excluded.captured_at >= occupancy_observations.captured_at
        """, (place_id, captured.isoformat(), model_version.strip(), *counts, confidence))

def get_status(place_id, *, now=None):
    """Public-safe summary. Old results are stale, never represented as live."""
    moment = _utc(now) if now is not None else datetime.now(timezone.utc)
    with closing(connect()) as conn:
        try:
            row = conn.execute(
                "SELECT * FROM occupancy_observations WHERE place_id=?", (place_id,)
            ).fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" not in str(exc).lower():
                raise
            row = None
    baseline = {
        "place_id": place_id, "status": "not_available", "model_connected": False,
        "captured_at": None, "empty_tables_estimate": None,
        "occupied_tables_estimate": None, "uncertain_tables_estimate": None,
        "confidence": None, "model_version": None,
        "note": "No occupancy inference is connected. Table estimates are not seat availability."
    }
    if row is None:
        return baseline
    data = dict(row)
    captured = _utc(datetime.fromisoformat(data["captured_at"]))
    fresh = timedelta(0) <= moment - captured <= FRESH_FOR
    return {
        **baseline, "status": "estimate" if fresh else "stale",
        "model_connected": True, "captured_at": captured.isoformat(),
        "empty_tables_estimate": data["empty_tables"] if fresh else None,
        "occupied_tables_estimate": data["occupied_tables"] if fresh else None,
        "uncertain_tables_estimate": data["uncertain_tables"] if fresh else None,
        "confidence": data["confidence"] if fresh else None,
        "model_version": data["model_version"],
        "note": ("Experimental image-based table counts; not guaranteed seat availability."
                 if fresh else "Last table estimate is stale. No current occupancy claim.")
    }
