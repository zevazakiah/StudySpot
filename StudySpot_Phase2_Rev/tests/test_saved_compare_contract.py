"""Guardrails for non-AI saved/compare UX in the existing Phase 2 frontend.

These are static integration contract checks. They do not replace browser/device testing.
"""
from pathlib import Path
from html.parser import HTMLParser

WEB = Path(__file__).resolve().parents[1] / "web"


class IdParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id":
                self.ids.append(value)


def test_saved_compare_dom_contract():
    parser = IdParser()
    parser.feed((WEB / "index.html").read_text(encoding="utf-8"))
    for required in (
        "saved-toggle", "compare-count", "compare-open", "compare-clear",
        "compare-dialog", "compare-title", "compare-close", "compare-content",
    ):
        assert parser.ids.count(required) == 1, required
    assert len(parser.ids) == len(set(parser.ids)), "Duplicate HTML element IDs"


def test_no_server_side_favorites_or_unverified_ratings():
    source = (WEB / "app.js").read_text(encoding="utf-8")
    assert "studyspot-favorites-v1" in source
    assert "localStorage" in source
    assert "compareIds.size<3" in source
    assert "unknown(p.wifi)" in source
    assert "unknown(p.outlets)" in source
    assert "textContent" in source
    assert "Compare study spaces" in (WEB / "index.html").read_text(encoding="utf-8")


def test_available_chairs_uses_detected_counts_only():
    import shutil
    import subprocess
    import pytest

    source = (WEB / "app.js").read_text(encoding="utf-8")
    compare = source.split("function compareDialog(){", 1)[1].split("function ", 1)[0]
    assert "['Available chairs',p=>seatAvailability(p.id)]" in compare
    assert "['Source'," not in compare
    assert "useInCompare=venueConfirmed.checked" in source
    assert "if(useInCompare)" in source
    if not shutil.which("node"):
        pytest.skip("Node.js is required to execute seat-count helper checks")
    helpers = source.split("const venueSeatEstimates=", 1)[1].split("let savedOnly=", 1)[0]
    script = "const assert=require('node:assert/strict');\nconst venueSeatEstimates=" + helpers + """
      assert.equal(seatAvailability(1), 'Not measured');
      assert.equal(seatEstimate({status:'error',empty_seats_estimate:10,occupied_seats_estimate:20}), null);
      assert.equal(seatEstimate({status:'experimental_estimate',empty_seats_estimate:-1,occupied_seats_estimate:20}), null);
      assert.equal(seatEstimate({status:'experimental_estimate',empty_seats_estimate:'10',occupied_seats_estimate:20}), null);
      venueSeatEstimates.set(1,seatEstimate({status:'experimental_estimate',empty_seats_estimate:10,occupied_seats_estimate:20}));
      assert.equal(seatAvailability(1), '10/30 detected (estimate)');
      assert.equal(seatAvailability(2), 'Not measured');
      venueSeatEstimates.set(2,seatEstimate({status:'experimental_estimate',empty_seats_estimate:0,occupied_seats_estimate:30}));
      assert.equal(seatAvailability(2), '0/30 detected (estimate)');
      venueSeatEstimates.set(2,seatEstimate({status:'experimental_estimate',empty_seats_estimate:0,occupied_seats_estimate:0}));
      assert.equal(seatAvailability(2), 'No chairs detected');
    """
    subprocess.run(["node", "-e", script], check=True)
