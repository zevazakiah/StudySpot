# StudySpot

A mobile-friendly study-space discovery prototype for the BINUS Artificial Intelligence AoL project. The **existing project is in [StudySpot_Phase2_Rev](StudySpot_Phase2_Rev/)**; this repository is not a second or replacement application.

## Quick start on Windows (VS Code)

1. Download/clone the repository, then open the repository folder in VS Code.
2. Double-click `run-studyspot.bat` **or** open a VS Code terminal and run `run-studyspot.bat` from the repository root.
3. After Uvicorn starts, open **http://127.0.0.1:8000/** in your browser. API documentation is at **http://127.0.0.1:8000/docs**.
4. Stop the server with Ctrl+C.

The launcher creates a local Python virtual environment under `StudySpot_Phase2_Rev/.venv` if needed and installs the existing requirements there. Python 3.11+ is recommended. You can also follow the manual commands in the [Phase 2 README](StudySpot_Phase2_Rev/README.md).

## What is implemented

- The Phase 2 FastAPI + SQLite application and responsive interface, including search, filters, venue details, List/Map mode, and explainable weighted ranking.
- A **60-place research snapshot** from the group's spreadsheet. Coordinates, facility attributes and distances are source-reported; they have not been independently field-verified.
- **Experimental unsupervised ML discovery** (K-Means groups and similar places). It does **not** train a personalized satisfaction model, estimate live occupancy, or establish recommendation accuracy.
- Optional voluntary, consent-based post-visit feedback with withdrawal and retention controls.
- Automated backend and data-parity checks in GitHub Actions.

## Data and privacy

- Local mode uses **SQLite**, no new database server or Render account required.
- The application currently uses `StudySpot_Phase2_Rev/data/studyspot_v3.sqlite3` by default; older v2 files are not migrated or replaced. The SQLite file is generated locally and excluded from version control.
- Do **not** commit personal feedback, a live SQLite database, credentials or environment secrets.
- Do not claim the catalog's prices, distances, amenities, popularity or place status are live verified data.
- External hosting is optional. This repository includes legacy Render/Vercel deployment configuration, but **uploading source to GitHub does not activate hosting**.

## GitHub Pages vs full app

The [`docs/`](docs/) directory contains a **static browser preview**, which does not run FastAPI, SQLite, volunteer feedback persistence, or the Python ML API. To test the full functionality, run the Python app locally or provide backend hosting later.

## Development

```powershell
cd StudySpot_Phase2_Rev
py -m pip install -r requirements-dev.txt
py -m pytest -q
```

See [StudySpot_Phase2_Rev/README.md](StudySpot_Phase2_Rev/README.md) for exact API behavior, data provenance, evaluation limitations, and known work remaining. The software remains a development build: browser/device acceptance testing and the final AoL report are not complete. Group members must review and verify AI-assisted contributions according to their course's academic-integrity rules.
