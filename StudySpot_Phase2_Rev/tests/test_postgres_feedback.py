"""Actual PostgreSQL end-to-end test for the optional Render feedback store.

Run with STUDYSPOT_TEST_POSTGRES_URL pointing to a disposable test database.
Never run against the live pilot database; test rows are actively deleted.
"""
import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.feedback import pilot_evaluation


@pytest.fixture
def client(tmp_path, monkeypatch):
    url = os.getenv("STUDYSPOT_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("No disposable Postgres test database configured")
    monkeypatch.setenv("STUDYSPOT_FEEDBACK_DATABASE_URL", url)
    monkeypatch.setenv("STUDYSPOT_DB", str(tmp_path / "places.sqlite3"))
    with TestClient(app) as session:
        with psycopg.connect(url) as pg:
            pg.execute("DELETE FROM venue_feedback")
        yield session
        with psycopg.connect(url) as pg:
            pg.execute("DELETE FROM venue_feedback")


def payload(identity, *, rating=5):
    return {
        "visitor_id": str(identity),
        "visited": True,
        "consent": True,
        "rating": rating,
        "comfort": 4,
        "study_mode": "individual",
        "wifi": "good",
        "noise": "quiet",
    }


def test_postgres_feedback_persists_across_sqlite_catalog_rebuild(client, tmp_path, monkeypatch):
    identity = uuid4()
    r = client.put("/api/places/1/feedback", json=payload(identity))
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["count"] == 1
    assert client.get("/api/ready").json()["feedback_storage"] == "postgresql"
    assert client.get("/api/places/1/feedback").json()["average_rating"] == 5.0

    # This simulates ephemeral free-web filesystem reset, leaving PG unchanged.
    monkeypatch.setenv("STUDYSPOT_DB", str(tmp_path / "new-catalog.sqlite3"))
    from app.db import initialize
    initialize()
    assert client.get("/api/places/1").status_code == 200
    assert client.get("/api/places/1/feedback").json()["count"] == 1
    assert pilot_evaluation()["observations"] == 1

    updated = client.put("/api/places/1/feedback", json=payload(identity, rating=3))
    assert updated.status_code == 200
    assert updated.json()["updated_previous"] is True
    assert updated.json()["summary"]["count"] == 1
    assert updated.json()["summary"]["average_rating"] == 3.0
    deleted = client.request("DELETE", "/api/places/1/feedback", json={"visitor_id": str(identity)})
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get("/api/places/1/feedback").json()["count"] == 0


def test_postgres_validation_retention_and_accuracy_remain_honest(client):
    identity = uuid4()
    missing_consent = payload(identity)
    del missing_consent["consent"]
    assert client.put("/api/places/2/feedback", json=missing_consent).status_code == 422
    assert client.put("/api/places/2/feedback", json=payload(identity)).status_code == 200
    url = os.environ["STUDYSPOT_TEST_POSTGRES_URL"]
    with psycopg.connect(url) as pg:
        pg.execute(
            "UPDATE venue_feedback SET updated_at = CURRENT_TIMESTAMP - INTERVAL '91 days'"
        )
    assert client.get("/api/places/2/feedback").json()["count"] == 0
    report = pilot_evaluation()
    assert report["observations"] == 0
    assert report["average_rating"] is None
    assert report["recommendation_accuracy"] is None
