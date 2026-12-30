# StudySpot — Phase 7: optional hosted feedback storage

BINUS AI AoL development build. This is a research-based recommendation prototype, not a trained or evaluated ML model. The group must review, test, and honestly document AI-assisted work.

## Run on Windows (Python 3.11+)

From the StudySpot_Phase2_Rev folder:

    py -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000/ . API docs: http://127.0.0.1:8000/docs .

## Data and provenance

- Source: https://docs.google.com/spreadsheets/d/1-EmgYhfDBJaNs2vZmNzU4DCf2h1IoJA93qxipbplK_s/edit#gid=2135822469
- Exact tab: buat disini, rows 2–61. 60 distinct candidate venues as of the research snapshot dated 21 December 2026.
- Includes Maps URLs, reported costs, Wi-Fi, power outlets, seating, other raw observations, and straight-line distances in column AA.
- The AA cell notes contain sourced map coordinates. These were transcribed into latitude/longitude. Recalculated Haversine distances from BINUS Anggrek (-6.2019417, 106.78116849) differ from rounded AA values by at most 0.005 km.
- Coordinates and attributes are source-reported, NOT independently surveyed. Distance is straight-line, not walking/driving distance, opening status, or real-time crowd occupancy.
- Null means unknown, not confirmed unavailable. Noise and group-study suitability are not known for the current catalog and must not be invented.
- Source crowd summaries are retained for research tracing but are not presented as real-time occupancy or automatically imported Google Popular Times charts.
- JSON is a dated snapshot, NOT a live Google Sheets synchronization.

## Data persistence

- New default SQLite file: data/studyspot_v3.sqlite3. Previous v2 database is left untouched.
- Existing v3 records are not overwritten when the application restarts. Database is initially seeded only when empty.
- The STUDYSPOT_DB environment variable can override the database path. Do not point this new schema at an old v2 database without migration.

## Ranking algorithm

- Deterministic, explainable weighted content-based baseline, NOT trained ML.
- Active weights: budget 25, distance from selected origin 20, selected facilities 30 shared evenly, study-mode and seating 25 shared when selected; inactive groups are omitted.
- Match percentage = 100 × sum(active weight × known criterion fit) / sum(active weights).
- Evidence coverage = 100 × sum(active weights with known values) / sum(active weights).
- Unknown data yields zero match points but is disclosed separately via lower evidence coverage; unknown is not assumed to mean absent.
- Campus radius filters use research-sheet straight-line distance; API consumers supplying a custom coordinate pair use Haversine with the source-reported venue coordinates.
- API explicitly exposes radius_checked, radius_verified=0 (not independently field-verified), radius_reported_from_sheet, ml_trained=false and warnings.
- Choosing group or individual study is not supported by measured noise/group suitability; warnings disclose this limitation and corresponding criteria are unknown.

## Tests

    .venv\Scripts\python.exe -m pip install -r requirements-dev.txt
    .venv\Scripts\python.exe -m pytest -q
    node --check web/app.js
    node --check ..\docs\assets\app.js
    node --check ..\docs\assets\local-data.js

The new test suite covers 60 data records, source-distance consistency, area/search, preference sensitivity, radius, fallback behavior, error handling and restart persistence. GitHub Actions runs tests when the PR is opened. Browser smoke tests and device compatibility still require real-environment testing.

## Phase 4: unsupervised Machine Learning (experimental)

The Python/FastAPI application now fits scikit-learn K-Means on the 60 venue feature vectors (reported price midpoint, sourced campus distance, Wi-Fi, outlets, cooling, and seating). Missing observations use median imputation plus missingness indicators; features are standardized. Noise and group suitability are not invented or used. K is selected among 2–6 using **internal silhouette**, requiring at least three venues per cluster. Fitting is seeded with random_state=42 and automatically re-evaluates if the input feature snapshot changes.

The fitted nearest-neighbor model returns venues similar to an existing location based on this feature representation. These are **unsupervised, descriptive similarities**, not learned predictions of satisfaction or occupancy. Reported silhouette is not accuracy or external validation. No labels are available; proper predictive ranking requires volunteer feedback or another defensible ground-truth source and evaluation protocol.

- GET /api/ml/summary — feature missingness, chosen K, group statistics, internal silhouette and limitations.
- GET /api/ml/similar/{place_id}?limit=5 — similar venues and feature-space distances.
- POST /api/recommendations — remains deterministic weighted ranking, but includes cluster IDs and explicitly preserves ml_trained=false for the scoring model.
- The local FastAPI browser now displays an ML summary and similar-venue suggestions from these APIs. The separate static GitHub Pages preview does **not** run scikit-learn or expose these endpoints.
- Evaluation tests cover training determinism, cluster sizes, missingness, model invalidation on data changes, neighbor ordering, and API responses.

### Reproducible evaluation artifact

After installing the development dependencies, run `python scripts/evaluate_ml.py` from the `StudySpot_Phase2_Rev` directory. This writes `reports/unsupervised_evaluation.json` with the K selected by silhouette, raw feature coverage, feature preprocessing, per-cluster group sizes and internal score. GitHub Actions runs the same script and uploads the JSON as the `studyspot-ml-evaluation` artifact. Generated report contents are excluded from Git so they cannot silently replace the source dataset.

This is **internal unsupervised cluster validation only**. There are no labeled suitability targets or independently measured personalization metrics. Do not report accuracy, precision or recall as if they were measured.

## Phase 5 — voluntary post-visit rating pilot

The FastAPI app now includes a "Rate this place" form within every venue detail. It collects a **1–5 overall suitability rating**, optional comfort score (1–5), study mode (alone/group), Wi-Fi experience, noise level, and explicit confirmation that the respondent personally visited. The confirmation is **self-reported, not independently verified**.

- GET /api/places/{id}/feedback — aggregated rating count, average suitability/comfort and counts by category; never returns individual identifiers.
- PUT /api/places/{id}/feedback — validated, anonymous pilot rating; repeating a submission from the same browser updates its previous venue response rather than inflating counts.
- The browser generates a random UUIDv4 stored in its local storage. The backend saves **only a per-venue SHA-256 hash of that ID**; it does not ask for a name, email, precise user location, or open-text review. This is pseudonymous, not a guarantee of perfect anonymity.
- Data are saved in the same SQLite database in a new venue_feedback table and persist across server restarts. Adding the table is compatible with existing v3 database files.
- The endpoint is **unauthenticated and not abuse-proof**. A respondent can clear their browser identifier or automate requests; counts are not guaranteed unique people. A best-effort in-memory throttle limits writes to 5/min per browser identifier and 90/hour per source peer, without saving IP addresses. This is not distributed bot prevention or reliable individual identification. Public deployment still needs an edge rate limiter, abuse monitoring and consent-policy review.
- A rating is not a measured fact about all visitors, and does not overwrite the catalog's research-source observations. Feedback is **not yet used to train a personalized recommendation model** or alter weighted scores.
- GitHub Pages is a static UI and cannot persist shared feedback into the SQLite database. To test and collect pilot feedback use the local FastAPI instance or deploy the backend with persistent storage.
- Do not represent sample feedback, synthetic ratings or internal tests as genuine student reviews.

## Phase 6 — consent, withdrawal, local pilot evaluation

- A required **research-use consent** checkbox is shown before rating submission, separately from the self-reported visit confirmation. The API refuses submissions without both.
- Responses have a **90-day retention limit after their most recent update**, enforced on startup, on submission and on summary/evaluation reads. The browser can withdraw its current rating using **Withdraw my feedback**; the server deletes that venue/browser response.
- A browser can copy a direct invitation URL such as `https://your-deployed-host/?place=19`. Opening it reveals that venue's details and feedback form. On `localhost` this link is *not publicly accessible*. No production URL or server is configured here.
- The browser ID is a pseudonymous UUID, not a login or proof of one unique human. Clearing browser storage loses the ability to withdraw by that identifier. Operational web-server access logs, if configured, may still include visitor IPs.
- Only visitors who have actually visited a venue should rate it; participation is optional. Do not seed pilot rows with dummy data or pass automated tests off as field study results.
- Generate a **factual, local evaluation report** using `python scripts/evaluate_feedback.py` from `StudySpot_Phase2_Rev` after gathering authentic ratings. Output is stored at `reports/feedback_pilot_evaluation.json` (gitignored), containing observed response count, venue coverage, mean suitability, self-reported positive fraction (rating >= 4), and per-venue descriptive results.
- **If no one has submitted feedback, counts are 0 and measured averages are null.** No fake accuracy, precision@k, or learner evaluation is produced. Feedback is not associated with the exact user preference snapshot and exposure position, so recommendation-ranking accuracy cannot yet be scientifically estimated.
- The report should be reviewed for selection bias, duplicate-browser limitations, uneven responses across venues, and tiny sample sizes. **Do not claim independent respondents or causal improvements** from anonymous browser submissions.
- GitHub Pages is an unchanged static preview; it has no server-side SQLite storage. Pilot invitations require the FastAPI app hosted on a reachable server with durable SQLite storage, HTTPS and proper operational privacy controls.
- The system does **not** automatically message or recruit volunteers; real study participation must be obtained through voluntary outreach by the research team. Do not upload the private SQLite database to a public repository.

## Phase 7 — short-term Render deployment

**Free pilot hosting is deployment-ready but requires approval in Render.** The root-level `render.yaml` defines a free Singapore FastAPI web service and free Render Postgres. See [DEPLOYMENT.md](DEPLOYMENT.md) for exact steps, readiness tests, expiry and privacy limits.

- Use `STUDYSPOT_FEEDBACK_DATABASE_URL` to store **only voluntary user feedback** in PostgreSQL. The place catalog and source features remain reconstructible in local SQLite.
- The PostgreSQL feedback tables are initialized automatically on application startup; local SQLite remains the default if the variable is unset. Feedback never silently falls back to ephemeral SQLite when the PostgreSQL URL is present but unreachable.
- `GET /api/ready` checks both the catalog and configured feedback storage. It reports whether the backend is `sqlite` or `postgresql`.
- `python scripts/smoke_deployed.py https://ACTUAL-HOST` performs read-only checks without fabricating ratings.
- GitHub Actions uses a disposable PostgreSQL 16 service to test real persistence, update, withdrawal, expiration, and no-data evaluation. No live participant record is involved.
- **Render Free web storage is ephemeral; Render Free Postgres expires after 30 days and has no built-in backups.** This is not suitable for retaining valuable pilot responses beyond that window. Do not enable a paid service without reviewing costs.

## Not yet delivered

Personalized feedback-trained ranking, YOLO occupancy detection, independently observed noise/group suitability, real-time space availability, authenticated admin dashboard, accessibility/device acceptance testing, permanent production hosting, final group report and evaluation.

GitHub Pages in /docs is a separate static preview of the same research snapshot; it does not provide a deployed Python API or synced SQLite database.


## Pre-AI UI completion — saved venues and comparison

This Phase 2 browser now includes:

- **Saved places**: click `♡ Save` on a place card, then use `♡ Saved places` to view only saved venues. Saved IDs live in the current browser's `localStorage`, not in the server database. Clearing site data removes them, and they do not synchronize across devices.
- **Compare 2–3 places**: select venues using `＋ Compare`, then click `Compare selected`. The mobile-friendly comparison table shows reported price, distance, facilities, seating and opening hours with explicit `Not verified` placeholders. The comparison does not infer a winner or invent missing values.
- **Live filtering**: search text and area immediately narrow the currently shown dataset, including a previously generated recommendation list. Changing budget, facilities, study mode or radius still requires **Apply & find matches**.
- This update does not alter the 60-place data snapshot, SQL schema, Python ML discovery, or post-visit feedback APIs. The separate GitHub Pages static preview is unchanged.
- Automatic HTML integration checks guard required control IDs and interactions; complete keyboard, touch and real-device testing must still be performed before final submission.


## Pre-AI occupancy handoff (no model connected)

A read-only `GET /api/places/{place_id}/occupancy` endpoint and a clearly labeled
table-occupancy section now exist in venue details. Without an evaluated detector,
the status is `not_available` and all counts are null. If future trusted
local inference reports data, counts automatically become `stale` after
5 minutes and are hidden rather than claimed as live. Only table estimates
are supported; seats are not guaranteed. SQLite is reused; no camera, video
storage, or public prediction-write endpoint has been added.

See [OCCUPANCY_INTEGRATION.md](OCCUPANCY_INTEGRATION.md) for the exact
Python handoff function, API schema, model-evaluation requirements, permissions,
and privacy limitations. The GitHub Pages preview remains static and does
not expose this FastAPI feature.


## Optional existing pretrained AI (no training required)

The venue-detail screen now includes a manually triggered **photo / MP4 seat detection experiment** using public Roboflow model `occupancy-detection-rzo4o/1`, which recognizes *Empty Seat* and *Occupied Seat*. It requires an explicit user consent checkbox, optional `requirements-ai.txt` dependencies, and a server-side `ROBOFLOW_API_KEY` environment variable. No uploaded media or inference output is persisted in the StudySpot database.

**This is seat recognition, not live table-occupancy monitoring**. It is not connected to `/api/places/{id}/occupancy`, which remains an independent table-estimate interface. The app stays functional with the external provider disabled. Full instructions and model attribution are in [PRETRAINED_AI.md](PRETRAINED_AI.md).
