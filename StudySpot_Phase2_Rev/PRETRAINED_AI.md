# Using an EXISTING pretrained seat occupancy model (no training)

StudySpot Phase 2 supports an **optional experimental analysis of one uploaded image or MP4 video** using an existing public Roboflow model. This is separate from the local SQLite-based table occupancy publishing contract and the existing K-Means feature.

## Model and provenance

- Public model: [Occupancy Detection by Adithya Rathnayaka](https://universe.roboflow.com/adithya-rathnayaka-gvrvy/occupancy-detection-rzo4o)
- Roboflow model ID: `occupancy-detection-rzo4o/1`
- Label classes: **Empty Seat** and **Occupied Seat**, not `empty_table` / `occupied_table`.
- The external model page reports mAP@50 69.2%, precision 72.2%, recall 65.1% on its own evaluation; **these are not StudySpot accuracy or proof it works on BINUS venues**.
- This implementation performs **inference only**. There is no training job, fine-tuning, or dataset upload.
- Provider account terms, API key, rate limits, quotas and availability must be reviewed before use. The public dataset's CC BY 4.0 license is listed on its page, but hosted service access is governed separately.

## Enable the optional feature on Windows

From `StudySpot_Phase2_Rev`:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-ai.txt
$env:ROBOFLOW_API_KEY = "YOUR_OWN_KEY"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The key is an environment variable **on the FastAPI server**. Never paste the key into the website, JavaScript, public GitHub code, screenshots or an issue. The ordinary `run-studyspot.bat` launcher installs only the non-AI requirements; install `requirements-ai.txt` once and set the environment variable before using it. No new database server is needed.

Open a place in StudySpot, find **Try existing seat detection AI**, select an image or short MP4 under 16 MB, check the consent box, and choose Analyze.

## Privacy and transparency

- Uploads require an opt-in checkbox: media will be sent to **Roboflow**, a third-party processing service.
- The server resizes image frames and uses a temporary directory; source bytes and temporary frames are **not inserted into SQLite** and are removed after processing by the application's temporary-file lifecycle. External provider handling and retention are governed by its own policies. Do not upload identifiable people without necessary permissions.
- Supported types: JPEG, PNG, WebP and MP4; max size 16 MB; video max 2 minutes.
- Video processing sends up to 3 snapshots (20%, 50%, 80% of the video); returns the **median count across sampled frames**, never the sum of detections across frames.
- A detection threshold of 0.4 filters out very low confidence boxes. It is a preliminary implementation threshold, **not a validated confidence calibration**.
- No photo/video is saved as a venue occupancy history; the app never claims real-time occupancy or guaranteed available seats.
- An API key is required for actual remote inference. Without one, the site remains functional and displays a clear not-configured message.
- If the provider is unavailable, it returns an error state rather than fabricated output.

## Future optional improvements (not training)

- Test the model on a small set of permitted images from intended venues, manually review false positives and false negatives, and adjust whether results should be shown.
- For consent-based scheduled video inference, design separate authentication, upload constraints and storage policy. The existing interface is manual single-file analysis only.
- If the user already owns a valid **trained** local `.pt` model compatible with Empty/Occupied Seat classes, it may be integrated as another provider later, with licensing and accuracy checks.
- The pre-existing `GET /api/places/{id}/occupancy` API describes **tables**, not seats; these two outputs are deliberately **not connected or silently equated**.
