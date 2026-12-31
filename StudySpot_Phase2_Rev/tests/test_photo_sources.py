"""Regression checks for photo provenance and all-venue photo access.

These checks do not assert ownership or permission for third-party photos.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_all_60_have_maps_photo_fallback():
    venues = json.loads((ROOT / "data" / "places.json").read_text(encoding="utf-8"))
    assert len(venues) == 60
    assert len({venue["id"] for venue in venues}) == 60
    for venue in venues:
        assert str(venue.get("profile_url") or venue.get("maps_url") or "").startswith("https://")


def test_branch_photo_links_are_exact_and_never_cross_assigned():
    venues = {int(v["id"]): v["name"] for v in json.loads((ROOT / "data" / "places.json").read_text(encoding="utf-8"))}
    content = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    photos = content.split("const venuePhotos=Object.freeze({", 1)[1].split("const venuePhotoLinks=", 1)[0]
    links = content.split("const venuePhotoLinks=Object.freeze({", 1)[1].split("function mediaFor(", 1)[0]
    photo_ids = {int(v) for v in re.findall(r"^\s*(\d+):Object\.freeze\(", photos, re.MULTILINE)}
    link_ids = {int(v) for v in re.findall(r"^\s*(\d+):Object\.freeze\(", links, re.MULTILINE)}
    assert photo_ids == {1, 15, 19, 20, 37, 56}
    assert link_ids == set(venues) - {21}
    for segment, ids in ((photos, photo_ids), (links, link_ids)):
        for ident in ids:
            block = re.search(rf"^\s*{ident}:Object\.freeze\(\{{(.*?)\}}\)", segment, re.MULTILINE | re.DOTALL)
            assert block is not None
            # The JS checks both the ID and EXACT venue name before displaying it.
            assert venues[ident] in block.group(1)
    assert "mediaFor(place,venuePhotos)" in content
    assert "mediaFor(place,venuePhotoLinks)" in content


def test_static_preview_photo_mapping_is_identical():
    assert (ROOT / "web" / "app.js").read_text(encoding="utf-8") == (ROOT.parent / "docs" / "assets" / "app.js").read_text(encoding="utf-8")
