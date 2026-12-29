"""Contract tests for future image/video detector integration.

No trained model is called; no synthetic observation is claimed as field data.
Temporary test SQLite file is isolated from the real StudySpot database.
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.occupancy import get_status, publish_observation


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDYSPOT_DB", str(tmp_path / "occupancy_test.sqlite3"))
    with TestClient(app) as session:
        yield session


def test_default_is_unavailable_not_fake_prediction(client):
    response = client.get("/api/places/1/occupancy")
    assert response.status_code == 200
    state = response.json()
    assert state["status"] == "not_available"
    assert state["model_connected"] is False
    assert state["empty_tables_estimate"] is None
    assert state["captured_at"] is None
    assert client.get("/api/places/9999/occupancy").status_code == 404


def test_future_local_inference_handoff_and_staleness(client):
    now = datetime.now(timezone.utc)
    publish_observation(
        1, captured_at=now, empty_tables=2, occupied_tables=4,
        uncertain_tables=1, confidence=0.78, model_version="test-model-only"
    )
    r = client.get("/api/places/1/occupancy").json()
    assert r["status"] == "estimate"
    assert (r["empty_tables_estimate"], r["occupied_tables_estimate"], r["uncertain_tables_estimate"]) == (2, 4, 1)
    assert r["model_version"] == "test-model-only"
    assert get_status(1, now=now + timedelta(minutes=7))["status"] == "stale"
    assert get_status(1, now=now + timedelta(minutes=7))["empty_tables_estimate"] is None


def test_validation_and_no_public_write_endpoint(client):
    now = datetime.now(timezone.utc)
    cases = [
        dict(empty_tables=-1, occupied_tables=1),
        dict(empty_tables=0, occupied_tables=0),
        dict(empty_tables=True, occupied_tables=1),
        dict(empty_tables=1, occupied_tables=1, confidence=float("nan")),
        dict(empty_tables=1, occupied_tables=1, confidence=1.5),
        dict(empty_tables=1, occupied_tables=1, captured_at=now + timedelta(hours=2)),
    ]
    for values in cases:
        kwargs=dict(captured_at=now, empty_tables=1, occupied_tables=1,
                    model_version="unit-test")
        kwargs.update(values)
        with pytest.raises(ValueError):
            publish_observation(1, **kwargs)
    with pytest.raises(ValueError):
        publish_observation(99999,captured_at=now, empty_tables=1,
                            occupied_tables=0, model_version="unit-test")
    assert client.post("/api/places/1/occupancy", json={}).status_code == 405


def test_older_result_cannot_replace_newer(client):
    now=datetime.now(timezone.utc)
    publish_observation(1,captured_at=now, empty_tables=1, occupied_tables=2,model_version="new")
    publish_observation(1,captured_at=now-timedelta(minutes=3),
                        empty_tables=9,occupied_tables=2,model_version="old")
    result=client.get("/api/places/1/occupancy").json()
    assert result["model_version"]=="new"
    assert result["empty_tables_estimate"]==1
