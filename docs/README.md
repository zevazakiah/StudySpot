# StudySpot — GitHub Pages static preview

This browser preview mirrors the Phase 3 research catalog and its deterministic weighted content-based scoring. It is not a trained ML recommender and does not deploy Python/SQLite.

- Dataset: 60 candidate venues from research sheet tab buat disini, rows 2–61, snapshot 21 December 2026.
- Campus radius uses sourced Haversine km from BINUS Anggrek, not walking/driving route distance. Coordinate notes were checked for numerical agreement, but were not field-verified.
- Venue features and hours may be outdated. Noise and group suitability are unknown; mode selection is disclosed as unsupported by evidence.
- Static JavaScript and FastAPI ranking formulas are deliberately kept aligned. Both require separate verification after editing.
- Map preview is address search and may be blocked; original Google Maps links remain available.
- Data is not a live spreadsheet sync and does not include authorized real-time crowd data.

**Phase 4 difference:** The FastAPI application now offers fitted K-Means venue segments and nearest-neighbor discovery via /api/ml routes. GitHub Pages is a static weighted-ranker preview and does not run Python/scikit-learn or expose these ML endpoints. Use the FastAPI app for the experimental ML demo.

**Feedback pilot:** `Rate this place` is available only in the FastAPI app. The static GitHub Pages preview cannot write to a shared SQLite database and must not display a fake submission form.

After editing `StudySpot_Phase2_Rev/web/`, run `python scripts/sync_preview.py` from `StudySpot_Phase2_Rev` to regenerate the static HTML, JavaScript, and CSS. The preview-sync test checks these generated files.
