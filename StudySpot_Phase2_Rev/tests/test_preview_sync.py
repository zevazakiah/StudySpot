from scripts.sync_preview import buildPreview


def test_static_preview_matches_web():
    for target, content in buildPreview().items():
        assert target.read_text(encoding="utf-8") == content, f"Run scripts/sync_preview.py: {target.name}"
