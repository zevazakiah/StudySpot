"""API and persistence tests for voluntary anonymous feedback."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.db import connect
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDYSPOT_DB", str(tmp_path / "feedback.sqlite3"))
    with TestClient(app) as session:
        yield session


def payload(visitor_id=None, **changes):
    result = {
        "visitor_id": str(visitor_id or uuid4()),
        "visited": True,
        "rating": 5,
        "comfort": 4,
        "study_mode": "individual",
        "wifi": "good",
        "noise": "quiet",
    }
    return {**result, **changes}


def test_empty_summary_does_not_invent_ratings(client):
    response = client.get("/api/places/1/feedback")
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 0
    assert data["average_rating"] is None
    assert data["average_comfort"] is None
    assert data["ranking_uses_feedback"] is False
    assert data["collection"] == "self_reported_post_visit_unverified"


def test_first_feedback_is_persisted_and_aggregated(client):
    visitor = uuid4()
    response = client.put("/api/places/1/feedback", json=payload(visitor))
    assert response.status_code == 200
    body = response.json()
    assert body["saved"] is True
    assert body["updated_previous"] is False
    summary = body["summary"]
    assert summary["count"] == 1
    assert summary["average_rating"] == 5
    assert summary["average_comfort"] == 4
    assert summary["study_mode_counts"] == {"individual": 1, "group": 0}
    assert summary["wifi_counts"]["good"] == 1
    assert summary["noise_counts"]["quiet"] == 1
    assert str(visitor) not in str(body)
    with connect() as conn:
        row = conn.execute("SELECT visitor_hash FROM venue_feedback").fetchone()
        assert len(row["visitor_hash"]) == 64
        assert str(visitor) not in row["visitor_hash"]


def test_same_browser_updates_instead_of_double_counting(client):
    visitor = uuid4()
    assert client.put("/api/places/1/feedback", json=payload(visitor)).status_code == 200
    updated = client.put(
        "/api/places/1/feedback",
        json=payload(visitor, rating=2, comfort=None, wifi="poor", noise="noisy", study_mode="group"),
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["updated_previous"] is True
    assert body["summary"]["count"] == 1
    assert body["summary"]["average_rating"] == 2
    assert body["summary"]["average_comfort"] is None
    assert body["summary"]["study_mode_counts"]["group"] == 1
    assert body["summary"]["wifi_counts"]["poor"] == 1


def test_different_browsers_and_venues_have_separate_aggregates(client):
    visitor1, visitor2 = uuid4(), uuid4()
    client.put("/api/places/1/feedback", json=payload(visitor1, rating=5))
    client.put("/api/places/1/feedback", json=payload(visitor2, rating=3, comfort=2))
    client.put("/api/places/2/feedback", json=payload(visitor1, rating=1))
    first = client.get("/api/places/1/feedback").json()
    second = client.get("/api/places/2/feedback").json()
    assert first["count"] == 2
    assert first["average_rating"] == 4.0
    assert first["average_comfort"] == 3.0
    assert second["count"] == 1
    assert second["average_rating"] == 1.0
    with connect() as conn:
        tokens = [x["visitor_hash"] for x in conn.execute("SELECT visitor_hash FROM venue_feedback")]
        assert len(tokens) == len(set(tokens)) == 3


@pytest.mark.parametrize("changes", [
    {"rating": 0},
    {"rating": 6},
    {"rating": 3.5},
    {"rating": "5"},
    {"visited": False},
    {"visited": "yes"},
    {"wifi": "excellent"},
    {"noise": "loud"},
    {"study_mode": "any"},
    {"comfort": 6},
    {"visitor_id": "not-a-uuid"},
    {"visitor_id": "00000000-0000-0000-0000-000000000000"},
])
def test_invalid_feedback_rejected(client, changes):
    response = client.put("/api/places/1/feedback", json=payload(**changes))
    assert response.status_code == 422
    assert client.get("/api/places/1/feedback").json()["count"] == 0


def test_disallow_unexpected_fields_and_missing_visited(client):
    wrong = payload(extra_text="personal identifying information")
    assert client.put("/api/places/1/feedback", json=wrong).status_code == 422
    missing = payload()
    del missing["visited"]
    assert client.put("/api/places/1/feedback", json=missing).status_code == 422


def test_unknown_place_and_integer_ids(client):
    assert client.get("/api/places/99999/feedback").status_code == 404
    assert client.put("/api/places/99999/feedback", json=payload()).status_code == 404
    assert client.get("/api/places/invalid/feedback").status_code == 422


def test_existing_database_feedback_survives_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDYSPOT_DB", str(tmp_path / "saved.sqlite3"))
    token = uuid4()
    with TestClient(app) as client:
        assert client.put("/api/places/1/feedback", json=payload(token)).status_code == 200
    with TestClient(app) as client:
        assert client.get("/api/places/1/feedback").json()["count"] == 1
        assert client.put("/api/places/1/feedback", json=payload(token, rating=3)).json()["summary"]["count"] == 1


def test_feedback_does_not_modify_places_catalog_or_recommender(client):
    before = client.get("/api/places/1").json()
    ranking_before = client.post("/api/recommendations", json={"budget": 50000}).json()
    assert client.put("/api/places/1/feedback", json=payload()).status_code == 200
    after = client.get("/api/places/1").json()
    ranking_after = client.post("/api/recommendations", json={"budget": 50000}).json()
    assert after == before
    assert [p["id"] for p in ranking_before["places"]] == [p["id"] for p in ranking_after["places"]]
    assert ranking_after["ml_trained"] is False
