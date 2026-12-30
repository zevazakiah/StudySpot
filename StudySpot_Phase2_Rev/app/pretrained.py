"""Opt-in inference using an EXISTING publicly trained Roboflow seat model.

No training, no saved photos or videos, no live camera. Consent is mandatory
because the sample is sent to an external provider.
"""
import os
import statistics
import tempfile
from pathlib import Path

MODEL_ID = "occupancy-detection-rzo4o/1"
MAX_BYTES = 16 * 1024 * 1024
VALID_TYPES = {"image/jpeg", "image/png", "image/webp", "video/mp4"}
LABELS = {"empty seat": "empty", "occupied seat": "occupied"}


class ProviderUnavailable(Exception):
    pass


class InvalidMedia(Exception):
    pass


def enabled():
    return bool(os.getenv("ROBOFLOW_API_KEY", "").strip())


def infer_path(path: str, *, model_id: str = MODEL_ID):
    """Can be replaced with a fake provider in isolated tests."""
    from inference_sdk import InferenceHTTPClient
    client = InferenceHTTPClient(
        api_url="https://serverless.roboflow.com",
        api_key=os.environ["ROBOFLOW_API_KEY"],
    )
    return client.infer(path, model_id=model_id)


def summarize(prediction):
    if not isinstance(prediction, dict) or not isinstance(prediction.get("predictions"), list):
        raise ProviderUnavailable("The model returned an unsupported response")
    counts = {"empty": 0, "occupied": 0}
    confidences = []
    ignored = 0
    for item in prediction["predictions"]:
        if not isinstance(item, dict):
            continue
        category = LABELS.get(str(item.get("class", "")).strip().lower())
        confidence = item.get("confidence")
        if category is None or not isinstance(confidence, (float, int)) or not 0 <= confidence <= 1:
            ignored += 1
            continue
        # Ignore very weak detections, not a validated calibration threshold.
        if confidence < 0.4:
            ignored += 1
            continue
        counts[category] += 1
        confidences.append(float(confidence))
    return {
        "empty_seats_estimate": counts["empty"],
        "occupied_seats_estimate": counts["occupied"],
        "mean_detection_confidence": round(statistics.mean(confidences), 3) if confidences else None,
        "ignored_detections": ignored,
    }


def analyze_image(data: bytes):
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError as exc:
        raise ProviderUnavailable("Install requirements-ai.txt to enable image inference") from exc
    import io
    try:
        with Image.open(io.BytesIO(data)) as source:
            if source.width * source.height > 25_000_000:
                raise InvalidMedia("Image dimensions are too large")
            img = ImageOps.exif_transpose(source).convert("RGB")
            img.thumbnail((1600, 1600))
            with tempfile.TemporaryDirectory(prefix="studyspot-infer-") as folder:
                path = str(Path(folder) / "frame.jpg")
                img.save(path, "JPEG", quality=86)
                result = summarize(infer_path(path))
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        if isinstance(exc, (InvalidMedia, ProviderUnavailable)):
            raise
        raise InvalidMedia("Unable to decode image") from exc
    return [result]


def analyze_video(data: bytes):
    """Sample up to 3 separated frames; never add counts across frames."""
    try:
        import cv2
    except ImportError as exc:
        raise ProviderUnavailable("Install requirements-ai.txt to enable video inference") from exc
    with tempfile.TemporaryDirectory(prefix="studyspot-video-") as folder:
        source = Path(folder) / "upload.mp4"
        source.write_bytes(data)
        cap = cv2.VideoCapture(str(source))
        try:
            if not cap.isOpened():
                raise InvalidMedia("Unable to open video")
            frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = cap.get(cv2.CAP_PROP_FPS)
            if frames < 1 or fps <= 0 or frames / fps > 120:
                raise InvalidMedia("Video must have frames and be at most 2 minutes")
            chosen = sorted(set([int((frames-1)*p) for p in (0.2, 0.5, 0.8)]))
            results = []
            for index in chosen:
                cap.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, frame = cap.read()
                if not ok:
                    continue
                h, w = frame.shape[:2]
                if h * w > 25_000_000:
                    raise InvalidMedia("Video frame dimensions are too large")
                scale = min(1600/w, 1600/h, 1)
                if scale < 1:
                    frame = cv2.resize(frame, (max(1, int(w*scale)), max(1, int(h*scale))))
                path = str(Path(folder) / f"frame-{index}.jpg")
                if not cv2.imwrite(path, frame):
                    raise InvalidMedia("Could not extract video frame")
                results.append(summarize(infer_path(path)))
            if not results:
                raise InvalidMedia("Video contained no readable sample frames")
            return results
        finally:
            cap.release()


def analyze(data: bytes, media_type: str):
    if media_type not in VALID_TYPES or not data:
        raise InvalidMedia("Supported files: JPEG, PNG, WebP, or MP4")
    if len(data) > MAX_BYTES:
        raise InvalidMedia("File exceeds the 16 MB limit")
    if not enabled():
        raise ProviderUnavailable("Roboflow has not been configured on this server")
    sampled = analyze_video(data) if media_type == "video/mp4" else analyze_image(data)
    return {
        "model_id": MODEL_ID,
        "external_provider": "Roboflow",
        "media_type": media_type,
        "sampled_frames": len(sampled),
        "empty_seats_estimate": round(statistics.median(x["empty_seats_estimate"] for x in sampled)),
        "occupied_seats_estimate": round(statistics.median(x["occupied_seats_estimate"] for x in sampled)),
        "per_frame_estimates": sampled,
        "status": "experimental_estimate",
        "confidence_note": "Detection confidence is not a validated probability of actual seat availability.",
        "note": "Existing public model, not trained on StudySpot venues. Counts are detected seats, not tables or guaranteed free seats. Video returns the median snapshot, not a sum over frames. Do not use for live venue claims without independent validation.",
    }
