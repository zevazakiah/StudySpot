"""Pretrained model integration tests with synthetic PROVIDER RESPONSE only.

Never calls Roboflow and never treats predictions as real-world research findings.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app import pretrained


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDYSPOT_DB", str(tmp_path / "isolated.sqlite3"))
    monkeypatch.delenv("ROBOFLOW_API_KEY", raising=False)
    with TestClient(app) as session:
        yield session


def test_public_model_classes_parse_without_training():
    sample = {"predictions": [
        {"class": "Empty Seat", "confidence": 0.92},
        {"class": "Occupied Seat", "confidence": 0.83},
        {"class": "Occupied Seat", "confidence": 0.15},
        {"class": "unrelated", "confidence": 0.9},
    ]}
    value = pretrained.summarize(sample)
    assert value["empty_seats_estimate"] == 1
    assert value["occupied_seats_estimate"] == 1
    assert value["ignored_detections"] == 2
    assert value["mean_detection_confidence"] == pytest.approx(0.875, abs=0.001)


def test_explicit_consent_required(client):
    result = client.post("/api/ai/seat-analysis",
                         files={"file": ("test.jpg", b"not-real-image", "image/jpeg")})
    assert result.status_code == 403


def test_missing_api_key_is_graceful(client):
    result = client.post("/api/ai/seat-analysis",
                         data={"external_processing_consent": "true"},
                         files={"file": ("test.jpg", b"not-real-image", "image/jpeg")})
    assert result.status_code == 503
    assert "not configured" in result.json()["detail"].lower()


def test_upload_validation_and_dependency_isolation(client, monkeypatch):
    monkeypatch.setenv("ROBOFLOW_API_KEY", "test-placeholder-do-not-use")
    bad = client.post("/api/ai/seat-analysis",
                      data={"external_processing_consent": "true"},
                      files={"file": ("bad.txt", b"hello", "text/plain")})
    assert bad.status_code == 415
    oversize = client.post("/api/ai/seat-analysis",
                           data={"external_processing_consent": "true"},
                           files={"file": ("huge.jpg", b"x"*(pretrained.MAX_BYTES+1), "image/jpeg")})
    assert oversize.status_code == 413
    def fake_analyze(content, media_type):
        assert content == b"placeholder"
        assert media_type == "image/jpeg"
        return {"status": "experimental_estimate", "empty_seats_estimate": 1,
                "occupied_seats_estimate": 2, "sampled_frames": 1}
    monkeypatch.setattr(pretrained, "analyze", fake_analyze)
    result = client.post("/api/ai/seat-analysis",
                         data={"external_processing_consent": "true"},
                         files={"file": ("test.jpg", b"placeholder", "image/jpeg")})
    assert result.status_code == 200
    assert result.json()["empty_seats_estimate"] == 1


def test_frontend_has_clear_opt_in():
    from app.db import ROOT
    code = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "external_processing_consent" in code
    assert "Roboflow" in code
    assert "appendPretrainedAnalysis" in code
