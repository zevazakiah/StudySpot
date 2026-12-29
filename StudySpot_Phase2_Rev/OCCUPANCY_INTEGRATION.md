# StudySpot — Future YOLO Occupancy Integration Contract

This is an **interface specification and disabled-by-default capability**, not a trained occupancy model. It extends the existing StudySpot Phase 2 FastAPI + SQLite application. The 60-place research catalog and existing ML discovery are preserved.

## Existing public read API

`GET /api/places/{place_id}/occupancy`

Without any connected model, returns:

```json
{
  "place_id": 1,
  "status": "not_available",
  "model_connected": false,
  "captured_at": null,
  "empty_tables_estimate": null,
  "occupied_tables_estimate": null,
  "uncertain_tables_estimate": null,
  "confidence": null,
  "model_version": null,
  "note": "No occupancy inference is connected. Table estimates are not seat availability."
}
```

These statuses are supported:

- `not_available`: no detector has ever reported this place, so all counts are null.
- `estimate`: the last capture is at most **5 minutes old**, with estimated **tables**, not seats.
- `stale`: the last capture is older than 5 minutes (or a clock anomaly); counts and confidence are **withheld**, never presented as live.
- Unknown place IDs return 404. Public HTTP writes are intentionally **not implemented**.

## Later, after your group trains and evaluates a model

The trusted local Python inference worker will call:

```python
from datetime import datetime, timezone
from app.occupancy import publish_observation

# Values below are a *usage illustration*, not real measured output.
publish_observation(
    place_id=1,
    captured_at=datetime.now(timezone.utc),
    empty_tables=2,
    occupied_tables=4,
    uncertain_tables=1,
    confidence=0.78,
    model_version="your-evaluated-model-id",
)
```

The function validates known venue ID, count types, count total, confidence,
model version and timezone-aware capture time. Older observations cannot replace
newer ones. The writer does not accept photographs or videos and does not store
person identities. The existing local SQLite database gains only a small
`occupancy_observations` table; **no new database server** is needed.

**The illustrative numbers above must never be inserted into the production
database or represented as actual measured availability.**

## The actual AI work not done yet

1. Get permission to collect/use original images or videos. Avoid face retention; document camera location and deletion policy.
2. Define annotation classes and rules: `empty_table`, `occupied_table`, `uncertain_table`, including items left unattended. An unoccupied table is not necessarily a reservable seat.
3. Split by **capture session / video / location**, not random frames from the same video (prevent leakage).
4. Train and evaluate YOLO using an independently held-out set. Report per-class precision, recall, and relevant detection metrics; do not invent scores.
5. Add a local worker that transforms *evaluated inference outputs* into three counts and calls `publish_observation`. Decide whether a camera is authorized and how frequently to sample.
6. Measure inference speed and failure conditions, test stale transitions, and validate on permitted devices.
7. For a remotely hosted version, design authenticated ingestion and user privacy controls **before** adding remote writes.

## Frontend behavior

The place-detail panel queries the endpoint and distinguishes no model,
fresh table estimates and stale readings. It makes no claim about camera
streaming, guaranteed seating, reservations or current Google Popular Times.

The static GitHub Pages preview has no Python backend, so this API exists in
the local FastAPI experience only.
