"""Anonymous, self-reported post-visit feedback.

This is a pilot data-collection interface, not verified visits, a public review
service, or an evaluated recommendation model. Never expose stored visitor IDs.
"""
from contextlib import closing
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .db import connect, list_places
from . import feedback_postgres


class VenueFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Random browser-side UUID. Hashed per venue before storage.
    visitor_id: UUID
    visited: Literal[True]
    consent: Literal[True]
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
    if feedback_postgres.configured():
        return feedback_postgres.save(place_id, digest, feedback)
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM venue_feedback WHERE updated_at < datetime('now', '-90 days')")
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
    if feedback_postgres.configured():
        stats = feedback_postgres.summary(place_id)
        return {"place_id": place_id, **stats,
            "collection": "self_reported_post_visit_unverified",
            "ranking_uses_feedback": False,
            "note": "Voluntary anonymous pilot responses. Visits are not verified; one response per browser-generated identifier per venue, not per person."}
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM venue_feedback WHERE updated_at < datetime('now', '-90 days')")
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


class FeedbackWithdrawal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visitor_id: UUID

    @field_validator("visitor_id")
    @classmethod
    def require_v4(cls, value):
        if value.version != 4:
            raise ValueError("A random UUIDv4 visitor identifier is required.")
        return value


def delete_feedback(place_id: int, visitor_id: UUID):
    """Withdraw the feedback associated with one venue and browser identifier."""
    digest = _token_hash(place_id, visitor_id)
    if feedback_postgres.configured():
        return feedback_postgres.delete(place_id, digest)
    with closing(connect()) as conn, conn:
        result = conn.execute(
            "DELETE FROM venue_feedback WHERE place_id=? AND visitor_hash=?",
            (place_id, digest),
        )
        return {"deleted": bool(result.rowcount)}


def pilot_evaluation():
    """Privacy-preserving descriptive summary. Never call this accuracy."""
    if feedback_postgres.configured():
        data = feedback_postgres.evaluation()
        names = {p["id"]: p["name"] for p in list_places()}
        n = data["n"]
        return {
            "evaluation_type": "descriptive_self_reported_feedback_pilot",
            "observations": n,
            "rated_venues": data["venues"],
            "catalog_venues": len(names),
            "average_rating": data["rating_mean"],
            "positive_threshold": "self-reported rating >=4/5",
            "positive_feedback_fraction": round(data["positive_count"] / n, 4) if n else None,
            "comfort_observations": data["comfort_n"],
            "venue_results": [
                {
                    "place_id": r["place_id"],
                    "name": names.get(r["place_id"], "Unknown venue"),
                    "responses": r["n"],
                    "mean_suitability": r["rating_mean"],
                    "positive_fraction": round(r["positive_count"] / r["n"], 4),
                }
                for r in data["venue_results"]
            ],
            "recommendation_precision_at_k": None,
            "recommendation_accuracy": None,
            "user_satisfaction_prediction_trained": False,
            "limitations": [
                "Ratings are self-selected and visits are self-reported, not verified.",
                "Unique browsers do not imply unique people; the data may be manipulated.",
                "Feedback is not linked to a recorded recommendation exposure or preference snapshot.",
                "Consequently no unbiased recommendation precision, recall or accuracy can be calculated.",
                "No unobserved place should be assigned a fabricated rating.",
            ],
        }
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM venue_feedback WHERE updated_at < datetime('now', '-90 days')")
        overall = conn.execute(
            """
            SELECT COUNT(*) AS n, COUNT(DISTINCT place_id) AS venues,
                   ROUND(AVG(rating),3) AS rating_mean,
                   SUM(CASE WHEN rating>=4 THEN 1 ELSE 0 END) AS positive_count,
                   COUNT(comfort) AS comfort_n
            FROM venue_feedback
            """
        ).fetchone()
        coverage = conn.execute(
            "SELECT COUNT(*) AS total FROM places"
        ).fetchone()["total"]
        per_venue = conn.execute(
            """
            SELECT p.id AS place_id, p.name, COUNT(f.id) AS n,
                   ROUND(AVG(f.rating),3) AS rating_mean,
                   SUM(CASE WHEN f.rating>=4 THEN 1 ELSE 0 END) AS positive_count
            FROM places p LEFT JOIN venue_feedback f ON p.id=f.place_id
            GROUP BY p.id,p.name ORDER BY p.id
            """
        ).fetchall()
        n = int(overall["n"])
        return {
            "evaluation_type": "descriptive_self_reported_feedback_pilot",
            "observations": n,
            "rated_venues": int(overall["venues"]),
            "catalog_venues": int(coverage),
            "average_rating": overall["rating_mean"],
            "positive_threshold": "self-reported rating >=4/5",
            "positive_feedback_fraction": (
                round(int(overall["positive_count"]) / n, 4) if n else None
            ),
            "comfort_observations": int(overall["comfort_n"] or 0),
            "venue_results": [
                {
                    "place_id": int(row["place_id"]),
                    "name": row["name"],
                    "responses": int(row["n"]),
                    "mean_suitability": row["rating_mean"],
                    "positive_fraction": (
                        round(int(row["positive_count"]) / row["n"], 4)
                        if row["n"] else None
                    ),
                }
                for row in per_venue if row["n"] > 0
            ],
            "recommendation_precision_at_k": None,
            "recommendation_accuracy": None,
            "user_satisfaction_prediction_trained": False,
            "limitations": [
                "Ratings are self-selected and visits are self-reported, not verified.",
                "Unique browsers do not imply unique people; the data may be manipulated.",
                "Feedback is not linked to a recorded recommendation exposure or preference snapshot.",
                "Consequently no unbiased recommendation precision, recall or accuracy can be calculated.",
                "No unobserved place should be assigned a fabricated rating.",
            ],
        }
