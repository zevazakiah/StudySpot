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


def test_service_worker_shell_matches_versioned_html_assets():
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for folder in (root / 'web', root.parent / 'docs'):
        html = (folder / 'index.html').read_text(encoding='utf8')
        worker = (folder / 'service-worker.js').read_text(encoding='utf8')
        for asset in ('app.js', 'styles.css'):
            refs = re.findall(r'["\']([^\s"\']*/' + re.escape(asset) + r'\?v=[^\s"\']+)["\']', html)
            assert len(refs) == 1, (folder, asset, refs)
            assert repr(refs[0]) in worker, f'Service worker has stale {asset}: {folder}'
