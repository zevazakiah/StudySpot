"""Generate a reproducible, inspectable UNSUPERVISED evaluation artifact.

Run from StudySpot_Phase2_Rev: python scripts/evaluate_ml.py
"""
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

# Support direct `python scripts/evaluate_ml.py` without installing the app as a package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import ROOT
from app.ml import summary

SOURCE = ROOT / "data" / "places.json"
REPORT = ROOT / "reports" / "unsupervised_evaluation.json"


def evaluate():
    records = json.loads(SOURCE.read_text(encoding="utf-8"))
    result = summary(records)
    payload = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_source": "Research sheet: buat disini, rows 2-61; snapshot 21 December 2026",
        "dataset_snapshot": "StudySpot_Phase2_Rev/data/places.json",
        "evaluation_type": "internal_unsupervised_cluster_quality",
        "parameters": {
            "k_candidates": list(range(2, 7)),
            "random_state": 42,
            "kmeans_n_init": 20,
            "imputation": "median_with_missingness_indicators",
            "scaling": "standard",
            "minimum_cluster_size": 3,
            "nearest_neighbors_metric": "euclidean",
        },
        **result,
        "interpretation": (
            "Silhouette indicates in-sample separation of inferred venue groups. "
            "It is not the accuracy or usefulness of personalized study recommendations."
        ),
        "external_ground_truth_evaluation": None,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "venues": payload["training_venues"],
        "k": payload["chosen_k"],
        "silhouette": payload["silhouette_score_internal"],
        "cluster_sizes": [g["count"] for g in payload["clusters"]],
        "report": str(REPORT),
        "user_satisfaction_accuracy": None,
    }, sort_keys=True))
    return payload


if __name__ == "__main__":
    evaluate()
