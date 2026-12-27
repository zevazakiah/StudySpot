"""Model quality and endpoint checks for exploratory UNSUPERVISED learning."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import ROOT
from app.main import app
from app.ml import (
    FEATURE_NAMES, cluster_by_place, feature_values,
    model_for, similar_places, summary,
)


def places():
    return json.loads((ROOT / "data" / "places.json").read_text(encoding="utf-8"))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDYSPOT_DB", str(tmp_path / "ml-test.sqlite3"))
    with TestClient(app) as session:
        yield session


def test_unsupervised_model_is_fitted_and_honest():
    report = summary(places())
    assert report["learning_type"] == "unsupervised"
    assert report["method"] == "kmeans_segments_and_nearest_neighbors"
    assert report["model_fitted"] is True
    assert report["is_supervised_prediction"] is False
    assert report["training_venues"] == 60
    assert report["user_satisfaction_accuracy"] is None
    assert 2 <= report["chosen_k"] <= 6
    assert sum(cluster["count"] for cluster in report["clusters"]) == 60
    assert min(cluster["count"] for cluster in report["clusters"]) >= 3
    assert -1 <= report["silhouette_score_internal"] <= 1
    assert len(report["feature_names"]) == len(FEATURE_NAMES)


def test_same_data_yields_deterministic_segments():
    items = places()
    first = cluster_by_place(items)
    reversed_order = cluster_by_place(list(reversed(items)))
    assert first == reversed_order
    assert len(first) == 60
    assert set(first) == set(range(1, 61))


def test_trained_model_cache_invalidates_when_source_feature_changes():
    items = places()
    original = model_for(items)
    updated = [dict(row) for row in items]
    updated[0]["price_min"] += 5000
    assert model_for(updated) is not original
    assert model_for(items) is original


def test_input_features_do_not_invent_noise_or_user_labels():
    item = places()[0]
    assert len(feature_values(item)) == len(FEATURE_NAMES)
    assert "noise" not in FEATURE_NAMES
    assert "group_friendly" not in FEATURE_NAMES
    assert "satisfaction" not in " ".join(FEATURE_NAMES).lower()
    report = summary(places())
    assert report["missing_values_by_feature"]["reported_wifi_quality"] > 0


def test_similar_places_are_sorted_and_exclude_source():
    items = places()
    response = similar_places(items, items[0]["id"], limit=5)
    neighbors = response["similar"]
    assert len(neighbors) == 5
    assert items[0]["id"] not in {n["id"] for n in neighbors}
    assert len({n["id"] for n in neighbors}) == 5
    assert [n["feature_distance"] for n in neighbors] == sorted(
        n["feature_distance"] for n in neighbors
    )
    assert response["cluster_id"] in cluster_by_place(items).values()
    assert response["method"] == "fitted_nearest_neighbors_euclidean"


def test_unknown_place_not_found():
    with pytest.raises(KeyError):
        similar_places(places(), 99999)


def test_api_summary_endpoint(client):
    r = client.get("/api/ml/summary")
    assert r.status_code == 200
    report = r.json()
    assert report["training_venues"] == 60
    assert report["model_fitted"] is True
    assert report["user_satisfaction_accuracy"] is None


def test_api_similar_endpoint_validation(client):
    response = client.get("/api/ml/similar/1", params={"limit": 3})
    assert response.status_code == 200
    assert len(response.json()["similar"]) == 3
    assert client.get("/api/ml/similar/999999").status_code == 404
    for invalid in [0, 11, -1]:
        assert client.get("/api/ml/similar/1", params={"limit": invalid}).status_code == 422


def test_weighted_recommendation_baseline_is_not_claimed_as_ml_prediction(client):
    r = client.post("/api/recommendations", json={"budget": 50000, "radius": 5})
    assert r.status_code == 200
    result = r.json()
    assert result["ml_trained"] is False
    assert result["ml_discovery_available"] is True
    assert result["ml_discovery_method"] == "unsupervised_kmeans"
    segment_map = cluster_by_place(places())
    assert all(item["ml_cluster_id"] == segment_map[item["id"]] for item in result["places"])
    assert result["radius_verified"] == 0


def test_model_guard_rejects_tiny_catalog():
    with pytest.raises(ValueError, match="At least 8"):
        summary(places()[:5])
