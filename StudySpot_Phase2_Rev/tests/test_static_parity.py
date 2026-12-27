"""Check that the independently deployed static ranker agrees with the Python API.

Node is optional on local machines; GitHub Actions runs this test with Node present.
"""
import json
import shutil
import subprocess

import pytest

from app.db import ROOT
from app.recommend import Preferences, rank


NODE_SCRIPT = r"""
const fs = require('fs');
const vm = require('vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const venues = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const preferences = JSON.parse(process.argv[3]);
const context = {};
vm.runInNewContext(js + '\nglobalThis.__preview = StudySpotPreview;', context);
const results = context.__preview.rank(venues, preferences);
process.stdout.write(JSON.stringify(results.map(p => ({
  id: p.id, score: p.score, coverage: p.coverage,
  distance_km: p.distance_km, distance_basis: p.distance_basis
}))));
"""


@pytest.mark.parametrize(
    "prefs",
    [
        {"budget": 50000, "radius": 5, "mode": "any",
         "seating": "any", "facilities": ["wifi", "outlets"]},
        {"budget": 0, "radius": 1, "mode": "group",
         "seating": "outdoor", "facilities": ["ac"]},
        {"budget": 75000, "radius": 3, "mode": "individual",
         "seating": "indoor", "facilities": ["wifi"]},
        {"budget": 25000, "radius": 2, "mode": "any",
         "seating": "any", "facilities": []},
    ],
)
def test_frontend_backend_ranking_agree(prefs):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js unavailable; required in CI")
    data_path = ROOT / "data" / "places.json"
    static_js = ROOT.parent / "docs" / "assets" / "local-data.js"
    data = json.loads(data_path.read_text(encoding="utf-8"))
    python_results = rank(data, Preferences(**prefs))
    proc = subprocess.run(
        [node, "-e", NODE_SCRIPT, str(static_js), str(data_path), json.dumps(prefs)],
        capture_output=True, text=True, check=True, timeout=20,
    )
    browser_results = json.loads(proc.stdout)
    assert [p["id"] for p in browser_results] == [p["id"] for p in python_results]
    for js, py in zip(browser_results, python_results):
        assert js["distance_basis"] == py["distance_basis"]
        assert js["distance_km"] == py["distance_km"]
        assert js["score"] == pytest.approx(py["score"], abs=0.01)
        assert js["coverage"] == pytest.approx(py["coverage"], abs=0.01)
