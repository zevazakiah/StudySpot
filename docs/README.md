# StudySpot — GitHub Pages static preview

This browser preview mirrors the Phase 3 research catalog and its deterministic weighted content-based scoring. It is not a trained ML recommender and does not deploy Python/SQLite.

- Dataset: 60 candidate venues from research sheet tab buat disini, rows 2–61, snapshot 21 December 2026.
- Campus radius uses sourced Haversine km from BINUS Anggrek, not walking/driving route distance. Coordinate notes were checked for numerical agreement, but were not field-verified.
- Venue features and hours may be outdated. Noise and group suitability are unknown; mode selection is disclosed as unsupported by evidence.
- Static JavaScript and FastAPI ranking formulas are deliberately kept aligned. Both require separate verification after editing.
- Map preview is address search and may be blocked; original Google Maps links remain available.
- Data is not a live spreadsheet sync and does not include authorized real-time crowd data.
