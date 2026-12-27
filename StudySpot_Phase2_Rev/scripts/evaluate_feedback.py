"""Generate a factual pilot feedback report from the *local* SQLite database.

Never create synthetic responses or present pilot descriptives as prediction
accuracy. This report stays local; choose explicitly whether to share it.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import ROOT, initialize
from app.feedback import pilot_evaluation

REPORT = ROOT / "reports" / "feedback_pilot_evaluation.json"


def evaluate():
    initialize()
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        **pilot_evaluation(),
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "observations": report["observations"],
        "rated_venues": report["rated_venues"],
        "average_rating": report["average_rating"],
        "positive_feedback_fraction": report["positive_feedback_fraction"],
        "recommendation_accuracy": None,
        "report": str(REPORT),
    }, ensure_ascii=False))
    return report


if __name__ == "__main__":
    evaluate()
