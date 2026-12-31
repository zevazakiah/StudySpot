from scripts.sync_preview import buildPreview, buildPreviewPhotos


def test_static_preview_matches_web():
    for target, content in buildPreview().items():
        assert target.read_text(encoding="utf-8") == content, f"Run scripts/sync_preview.py: {target.name}"


def test_static_preview_photos_match_web():
    photos = buildPreviewPhotos()
    assert photos, 'Expected at least one cleared venue photo'
    for target, content in photos.items():
        assert target.read_bytes() == content, f'Run scripts/sync_preview.py: {target.name}'
    assert set(next(iter(photos)).parent.glob('*.webp')) == set(photos), 'Unexpected photo in public preview'
