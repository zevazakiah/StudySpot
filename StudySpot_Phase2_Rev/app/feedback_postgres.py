"""Durable feedback backend for a Render Postgres pilot.

Venues remain source-backed in the local, re-seeded SQLite catalog. The hosted
PostgreSQL instance stores ONLY visitor feedback and is never seeded with fakes.
Use an explicit STUDYSPOT_FEEDBACK_DATABASE_URL. No connection strings are logged.
"""
import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

SCHEMA = """
CREATE TABLE IF NOT EXISTS venue_feedback (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    place_id INTEGER NOT NULL CHECK(place_id BETWEEN 1 AND 1000000),
    visitor_hash VARCHAR(64) NOT NULL,
    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    comfort INTEGER CHECK(comfort BETWEEN 1 AND 5),
    study_mode VARCHAR(16) NOT NULL CHECK(study_mode IN ('individual','group')),
    wifi VARCHAR(16) NOT NULL CHECK(wifi IN ('good','fair','poor','not_used')),
    noise VARCHAR(16) NOT NULL CHECK(noise IN ('quiet','moderate','noisy','unsure')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(place_id, visitor_hash)
);
CREATE INDEX IF NOT EXISTS idx_venue_feedback_place ON venue_feedback(place_id);
"""


def configured():
    return bool(os.getenv("STUDYSPOT_FEEDBACK_DATABASE_URL"))


@contextmanager
def db():
    url = os.environ["STUDYSPOT_FEEDBACK_DATABASE_URL"]
    with psycopg.connect(url, connect_timeout=8, row_factory=dict_row) as conn:
        yield conn


def expire(conn):
    conn.execute(
        "DELETE FROM venue_feedback "
        "WHERE updated_at < CURRENT_TIMESTAMP - INTERVAL '90 days'"
    )


def initialize():
    with db() as conn:
        conn.execute(SCHEMA)
        expire(conn)


def healthy():
    with db() as conn:
        return conn.execute("SELECT 1 AS ready").fetchone()["ready"] == 1


def save(place_id, digest, feedback):
    with db() as conn:
        expire(conn)
        existing = conn.execute(
            "SELECT 1 FROM venue_feedback WHERE place_id=%s AND visitor_hash=%s",
            (place_id, digest),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO venue_feedback
            (place_id,visitor_hash,rating,comfort,study_mode,wifi,noise)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT(place_id,visitor_hash) DO UPDATE SET
                rating=EXCLUDED.rating, comfort=EXCLUDED.comfort,
                study_mode=EXCLUDED.study_mode, wifi=EXCLUDED.wifi,
                noise=EXCLUDED.noise, updated_at=CURRENT_TIMESTAMP
            """,
            (place_id, digest, feedback.rating, feedback.comfort,
             feedback.study_mode, feedback.wifi, feedback.noise),
        )
        return {"saved": True, "updated_previous": existing is not None}


def delete(place_id, digest):
    with db() as conn:
        expire(conn)
        result = conn.execute(
            "DELETE FROM venue_feedback WHERE place_id=%s AND visitor_hash=%s",
            (place_id, digest),
        )
        return {"deleted": bool(result.rowcount)}


def summary(place_id):
    with db() as conn:
        expire(conn)
        aggregate = conn.execute(
            """
            SELECT COUNT(*) AS feedback_count,
                   ROUND(AVG(rating)::numeric,2) AS mean_rating,
                   ROUND(AVG(comfort)::numeric,2) AS mean_comfort
            FROM venue_feedback WHERE place_id=%s
            """,
            (place_id,),
        ).fetchone()
        stats = {
            "count": int(aggregate["feedback_count"]),
            "average_rating": (float(aggregate["mean_rating"]) if aggregate["mean_rating"] is not None else None),
            "average_comfort": (float(aggregate["mean_comfort"]) if aggregate["mean_comfort"] is not None else None),
        }
        # The field name comes ONLY from the hard-coded allowlist.
        for field, choices in (
            ("study_mode", ("individual", "group")),
            ("wifi", ("good", "fair", "poor", "not_used")),
            ("noise", ("quiet", "moderate", "noisy", "unsure")),
        ):
            found = {
                row["category"]: int(row["n"])
                for row in conn.execute(
                    f"SELECT {field} AS category, COUNT(*) AS n "
                    f"FROM venue_feedback WHERE place_id=%s GROUP BY {field}",
                    (place_id,),
                )
            }
            stats[field + "_counts"] = {c: found.get(c, 0) for c in choices}
        return stats


def evaluation():
    with db() as conn:
        expire(conn)
        overall = conn.execute(
            """
            SELECT COUNT(*) AS n, COUNT(DISTINCT place_id) AS venues,
                   ROUND(AVG(rating)::numeric,3) AS rating_mean,
                   SUM(CASE WHEN rating >= 4 THEN 1 ELSE 0 END) AS positive_count,
                   COUNT(comfort) AS comfort_n
            FROM venue_feedback
            """
        ).fetchone()
        venues = conn.execute(
            """
            SELECT place_id, COUNT(*) AS n,
                   ROUND(AVG(rating)::numeric,3) AS rating_mean,
                   SUM(CASE WHEN rating >= 4 THEN 1 ELSE 0 END) AS positive_count
            FROM venue_feedback GROUP BY place_id ORDER BY place_id
            """
        ).fetchall()
        return {
            "n": int(overall["n"]),
            "venues": int(overall["venues"]),
            "rating_mean": float(overall["rating_mean"]) if overall["rating_mean"] is not None else None,
            "positive_count": int(overall["positive_count"] or 0),
            "comfort_n": int(overall["comfort_n"]),
            "venue_results": [
                {
                    "place_id": int(r["place_id"]),
                    "n": int(r["n"]),
                    "rating_mean": float(r["rating_mean"]),
                    "positive_count": int(r["positive_count"]),
                }
                for r in venues
            ],
        }
