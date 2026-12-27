import json

import pytest
from fastapi.testclient import TestClient

from app.db import ROOT, connect
from app.main import app
from app.recommend import Preferences, haversine, rank


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDYSPOT_DB", str(tmp_path / "test.sqlite3"))
    with TestClient(app) as session:
        yield session


def seed():
    return json.loads((ROOT / "data" / "places.json").read_text(encoding="utf-8"))


def test_seed_uses_latest_60_source_records(client):
    items = seed()
    result = client.get("/api/places").json()
    assert result["count"] == len(items) == 60
    assert {p["id"] for p in items} == set(range(1, 61))
    assert len({p["name"] for p in items}) == 60
    assert {p["id"]: p for p in result["places"]} == {p["id"]: p for p in items}


def test_sourced_location_provenance_and_campus_radius():
    items = seed()
    for p in items:
        assert p["campus_distance_km"] is not None
        assert 0 <= p["campus_distance_km"] <= 5
        assert -90 <= p["latitude"] <= 90
        assert -180 <= p["longitude"] <= 180
        assert p["raw_observations"]["coordinate_source"].startswith("Research sheet")
        assert p["maps_url"].startswith("https://")
        assert p["source_url"].startswith("https://")
        recalculated = haversine(-6.2019417, 106.78116849, p["latitude"], p["longitude"])
        assert abs(recalculated - p["campus_distance_km"]) < 0.015


def test_search(client):
    assert client.get("/api/places", params={"q": "TOMORO"}).json()["count"] == 2
    assert client.get("/api/places", params={"q": "Titik Koma"}).json()["count"] == 2
    assert client.get("/api/places", params={"q": "Starbucks"}).json()["count"] == 3
    assert client.get("/api/places", params={"q": "%' OR 1=1 --"}).json()["count"] == 0


def test_area_filter(client):
    expected = [p for p in seed() if p["area"] == "Tanjung Duren"]
    actual = client.get("/api/places", params={"area": "Tanjung Duren"}).json()
    assert actual["count"] == len(expected)
    assert {p["id"] for p in actual["places"]} == {p["id"] for p in expected}


def test_detail_and_unknown_not_converted_to_false(client):
    warjon = client.get("/api/places/1").json()
    assert warjon["name"].startswith("WARJON")
    assert (warjon["price_min"], warjon["price_max"]) == (15000, 30000)
    assert warjon["wifi"] is None
    assert warjon["raw_observations"]["wifi"] == "Lebih bagus binus"
    assert client.get("/api/places/2").json()["wifi"] == "Unavailable"
    assert client.get("/api/places/19").json()["price_min"] == 0
    assert client.get("/api/places/9999").status_code == 404


def test_static_assets_and_health(client):
    for url in (
        "/", "/assets/styles.css", "/assets/app.js",
        "/service-worker.js", "/manifest.webmanifest",
        "/assets/icons/icon-192.png",
    ):
        assert client.get(url).status_code == 200
    assert client.get("/manifest.webmanifest").json()["display"] == "standalone"
    assert client.get("/api/health").json()["version"] == "0.5.0"


def test_restart_preserves_local_database_edits(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDYSPOT_DB", str(tmp_path / "local.sqlite3"))
    with TestClient(app):
        with connect() as conn:
            conn.execute("UPDATE places SET name = ? WHERE id = ?", ("Custom local name", 1))
    with TestClient(app) as session:
        assert session.get("/api/places/1").json()["name"] == "Custom local name"


def test_recommendations_rank_all_60_with_campus_radius(client):
    r = client.post(
        "/api/recommendations",
        json={"budget": 50000, "radius": 5, "facilities": ["wifi", "outlets"],
              "mode": "any", "seating": "indoor"},
    ).json()
    assert r["count"] == 60
    assert r["ml_trained"] is False
    assert r["radius_checked"] == r["radius_reported_from_sheet"] == 60
    assert r["radius_verified"] == 0
    scores = [p["score"] for p in r["places"]]
    assert scores == sorted(scores, reverse=True)
    assert all(0 <= p["score"] <= p["coverage"] <= 100 for p in r["places"])
    assert all(p["distance_basis"] == "reported_from_campus" for p in r["places"])
    assert all(p["distance_km"] is not None for p in r["places"])


def test_radius_enforced_for_campus(client):
    result = client.post("/api/recommendations", json={"radius": 1}).json()
    expected = {p["id"] for p in seed() if p["campus_distance_km"] <= 1}
    assert {p["id"] for p in result["places"]} == expected
    assert 0 < result["count"] < 60


def test_facility_preference_changes_scores(client):
    wifi = client.post("/api/recommendations", json={"facilities": ["wifi"]}).json()
    power = client.post("/api/recommendations", json={"facilities": ["outlets"]}).json()
    w = {p["id"]: p for p in wifi["places"]}
    o = {p["id"]: p for p in power["places"]}
    assert w[1]["score"] != o[1]["score"]
    assert w[1]["coverage"] < o[1]["coverage"]


def test_budget_changes_recommendation_score(client):
    low = client.post("/api/recommendations", json={"budget": 0, "facilities": []}).json()
    high = client.post("/api/recommendations", json={"budget": 100000, "facilities": []}).json()
    l = {p["id"]: p for p in low["places"]}
    h = {p["id"]: p for p in high["places"]}
    assert l[1]["score"] < h[1]["score"]
    assert l[19]["score"] == h[19]["score"]


def test_study_mode_missing_evidence_is_disclosed(client):
    result = client.post(
        "/api/recommendations", json={"mode": "group", "facilities": ["wifi"]}
    ).json()
    assert result["count"] == 60
    assert any("not been independently observed" in message for message in result["warnings"])
    assert all(
        any(c["criterion"] == "Group study" and c["fit"] is None for c in p["criteria"])
        for p in result["places"]
    )


def test_validation_of_budget_radius_and_coordinate_pair(client):
    invalids = [
        {"budget": -1}, {"radius": 6}, {"facilities": ["invented"]},
        {"mode": "invented"}, {"origin_lat": 0},
        {"origin_lon": 0}, {"origin_lat": 91, "origin_lon": 0},
    ]
    for payload in invalids:
        assert client.post("/api/recommendations", json=payload).status_code == 422


def test_haversine_and_custom_origin_missingness():
    assert haversine(0, 0, 0, 0) == 0
    assert 111 < haversine(0, 0, 0, 1) < 112
    items = seed()
    near = {**items[0], "latitude": 0, "longitude": 0.01}
    far = {**items[1], "latitude": 0, "longitude": 1}
    unknown = {**items[2], "latitude": None, "longitude": None}
    ranked = rank([near, far, unknown], Preferences(origin_lat=0, origin_lon=0, radius=5))
    assert {p["id"] for p in ranked} == {1, 3}
    assert next(p for p in ranked if p["id"] == 1)["distance_basis"] == "calculated_from_reported_coordinates"
    assert next(p for p in ranked if p["id"] == 3)["distance_km"] is None
