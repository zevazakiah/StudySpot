"""Read-only live smoke check; never posts fake participant feedback.

Usage: python scripts/smoke_deployed.py https://your-real-host.example
"""
import json
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen


def get(base, path):
    request = Request(base + path, headers={"User-Agent": "StudySpot-read-only-smoke/1.0"})
    with urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"{path}: HTTP {response.status}")
        return json.load(response)


def main():
    if len(sys.argv) != 2 or not sys.argv[1].startswith("https://"):
        raise SystemExit("Usage: python scripts/smoke_deployed.py https://your-real-host.example")
    base = sys.argv[1].rstrip("/")
    health = get(base, "/api/health")
    readiness = get(base, "/api/ready")
    locations = get(base, "/api/places")
    ml = get(base, "/api/ml/summary")
    feedback = get(base, "/api/places/1/feedback")
    assert health["status"] == "ok"
    assert readiness["ready"] is True
    assert readiness["feedback_storage"] == "postgresql", "Not using durable feedback storage"
    assert locations["count"] == 60
    assert ml["training_venues"] == 60
    assert isinstance(feedback["count"], int)
    assert "visitor_id" not in feedback and "visitor_hash" not in feedback
    print(json.dumps({
        "health": health["status"],
        "feedback_storage": readiness["feedback_storage"],
        "venues": locations["count"],
        "ml_clusters": ml["chosen_k"],
        "feedback_responses_place_1": feedback["count"],
        "no_test_feedback_written": True,
    }, indent=2))


if __name__ == "__main__":
    main()
