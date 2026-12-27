"""Anonymous, self-reported post-visit feedback.

This is a pilot data-collection interface, not verified visits, a public review
service, or an evaluated recommendation model. Never expose stored visitor IDs.
"""
from contextlib import closing
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .db import connect


class VenueFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Random browser-side UUID. Hashed per venue before storage.
    visitor_id: UUID
    visited: Literal[True]
    rating: int = Field(ge=1, le=5, strict=True)
    comfort: int | None = Field(default=None, ge=1, le=5, strict=True)
    study_mode: Literal["individual", "group"]
    wifi: Literal["good", "fair", "poor", "not_used"]
    noise: Literal["quiet", "moderate", "noisy", "unsure"]

    @field_validator("visitor_id")
    @classmethod
    def require_v4(cls, value):
        if value.version != 4:
            raise ValueError("A random UUIDv4 visitor identifier is required.")
        return value


def _token_hash(place_id: int, visitor_id: UUID):
    return sha256(f"studyspot:venue:{place_id}:visitor:{visitor_id}".encode()).hexdigest()


def save_feedback(place_id: int, feedback: VenueFeedback):
    digest = _token_hash(place_id, feedback.visitor_id)
    with closing(connect()) as conn, conn:
        existing = conn.execute(
            "SELECT id FROM venue_feedback WHERE place_id=? AND visitor_hash=?",
            (place_id, digest),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO venue_feedback
            (place_id, visitor_hash, rating, comfort, study_mode, wifi, noise)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(place_id, visitor_hash) DO UPDATE SET
                rating=excluded.rating,
                comfort=excluded.comfort,
                study_mode=excluded.study_mode,
                wifi=excluded.wifi,
                noise=excluded.noise,
                updated_at=CURRENT_TIMESTAMP
            """,
            (place_id, digest, feedback.rating, feedback.comfort,
             feedback.study_mode, feedback.wifi, feedback.noise),
        )
    return {"saved": True, "updated_previous": existing is not None}


def get_feedback_summary(place_id: int):
    with closing(connect()) as conn, conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS feedback_count,
                   ROUND(AVG(rating), 2) AS mean_rating,
                   ROUND(AVG(comfort), 2) AS mean_comfort
            FROM venue_feedback WHERE place_id=?
            """,
            (place_id,),
        ).fetchone()
        stats = {
            "count": int(row["feedback_count"]),
            "average_rating": row["mean_rating"],
            "average_comfort": row["mean_comfort"],
        }
        for field, values in (
            ("study_mode", ("individual", "group")),
            ("wifi", ("good", "fair", "poor", "not_used")),
            ("noise", ("quiet", "moderate", "noisy", "unsure")),
        ):
            grouped = conn.execute(
                f"SELECT {field} AS category, COUNT(*) AS n "
                f"FROM venue_feedback WHERE place_id=? GROUP BY {field}",
                (place_id,),
            ).fetchall()
            found = {r["category"]: r["n"] for r in grouped}
            stats[field + "_counts"] = {choice: found.get(choice, 0) for choice in values}
        return {
            "place_id": place_id,
            **stats,
            "collection": "self_reported_post_visit_unverified",
            "ranking_uses_feedback": False,
            "note": "Voluntary anonymous pilot responses. Visits are not verified; "
                    "one response per browser-generated identifier per venue, not per person.",
        }
