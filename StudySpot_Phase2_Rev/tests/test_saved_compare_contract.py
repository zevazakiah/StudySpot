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
