# StudySpot — Phase 2, UI revision 1 (v0.2.0)

Development build for BINUS COMP6065001 Artificial Intelligence AoL. Continue the group development and verify the code before using it in the final submission.

## Run on Windows

Extract the ZIP and open **StudySpot_Phase2_Rev** in VS Code. In a terminal:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Visit http://127.0.0.1:8000/. API docs: http://127.0.0.1:8000/docs. Stop with Ctrl+C. Python 3.11+ is recommended. No paid APIs are required for this phase.

## Source data

- Google spreadsheet: https://docs.google.com/spreadsheets/d/1-EmgYhfDBJaNs2vZmNzU4DCf2h1IoJA93qxipbplK_s/edit#gid=2135822469
- Exact source tab: `buat disini`, A2:Z50; snapshot 17 December 2026, WIB.
- 49 candidate records, 49 Maps links, 49 profile links, 49 comparison links. Starbucks and Titik Koma branches remain separate. The source sheet was read/exported only, not edited.
- `data/places.json` is a local seed, not a live sync. `data/studyspot_v2.sqlite3` is created on first run. Phase 1 uses a different database and is not overwritten.
- Raw reported facility/price values, original verification notes and row identifiers are kept for audit. English UI labels are normalized where meaningful; ambiguous or missing values remain null. The derived area/category is a browsing classification, not independently verified. Prices are reported ranges, not guaranteed menus. No independently verified coordinates, noise levels or group suitability are available; all 49 are candidates, not confirmed within 5 km.
- The source contains historical crowd observations for 39 locations. This build links to the Google profiles rather than copying hourly bars, derived peaks or visit durations into the app or training model. Official chart integration requires a separate permissions/API review. See https://developers.google.com/maps/documentation/places/web-service/policies and https://cloud.google.com/maps-platform/terms/maps-service-terms.

## Implemented in Phase 2

English preference form, anonymous local-device preference persistence, ranked recommendations, evidence coverage, per-criterion reasoning, updated database and dynamic area filters, venue/source links, existing detail UI, PWA shell and theme.

The recommendation baseline is a deterministic weighted rule system, **not a trained machine learning model**. Weight allocation: budget 25, distance 20, selected facilities 30 (shared equally), explicit study-mode/seating preferences 25 (shared equally). Inactive preference groups are omitted and weights renormalized. Unknown values earn no points and count as missing evidence, not verified unavailability.

Score = 100 × sum(weight × fit for known criteria) / total active weight.
Evidence coverage = 100 × sum(weights for known criteria) / total active weight.
Budget scores: 1 if full reported range fits, 0.5 if part fits, 0 if minimum exceeds budget. Wi-Fi, outlets and AC use the reported categorical values. Individual/group suitability needs actual observations. Distance uses Haversine only with independently verified coordinate inputs and a confirmed origin. Unknown-distance candidates remain visible; the app cannot enforce the requested radius yet. All weights and fit mappings are proposed design decisions for the group to review and adjust. No accuracy score or model-training result is fabricated.

## Tests

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

11 backend tests passed again after the UI revision; both JavaScript files passed `node --check`. The revised optional browser test covers filter submission, shared list/map results, venue selection, details, reset and responsive overflow. Chromium launched but navigation was blocked by the environment (`ERR_BLOCKED_BY_ADMINISTRATOR`), so the browser assertions and live Google Maps preview were not executed. Run `python -m tests.browser_smoke` in a local environment with Playwright and Chromium. Real browser layout, PWA installation, and device behavior still require verification.

## Remaining approved scope

Compare, favorites, directions refinement, community reports, authenticated admin dashboard, actual ML recommendation and evaluation, official Popular Times integration/best time when permitted, YOLO image and camera inference, AI evaluation dashboard, accessibility/device testing, deployment, and AoL documentation. Do not claim these are finished.

The AoL permits AI assistance up to 50% of the overall work process. The team must independently decide, implement/review, modify, evaluate, and honestly disclose AI-assisted work. This development scaffold is not a finished submission.

## Requested UI revision

- One Search & filters panel: search, area, budget, radius, study mode, seating, and facilities. Apply submits the entire form. Reset all clears the filters and returns to browsing the full catalog.
- List and Map views share the applied result set. Map view previews one selected branch at a time; the venue picker is not a second filter. The original Google Maps link remains available if the preview is blocked.
- Removed the user-facing "Why this recommendation?" section. The backend scoring logic is unchanged; the compact match score and data coverage remain visible on ranked list cards.
- The Google Maps iframe uses a best-effort, keyless address search preview; this is not the documented Maps Embed API. Google may block it or resolve a different listing. Check the original branch link in that case. The documented Maps Embed API requires a Google Cloud API key: https://developers.google.com/maps/documentation/embed/get-started. No paid service, API key, new database field, or copied Google coordinates are required for this revision.
- No coordinates were fabricated; no multi-pin map or verified distance calculation is claimed. No new feature outside this UI request was added.
- The seed file is byte-for-byte unchanged (49 places). If you already have Phase 2 installed, stop the server and copy only `index.html`, `app.js`, `styles.css`, and `service-worker.js` from the revised `web/` directory into the existing project's `web/` directory. Your virtual environment and database remain intact. Restart the server on your working port and refresh with Ctrl+F5.
