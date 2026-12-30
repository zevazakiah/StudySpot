from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query, Request, UploadFile, File, Form
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from .db import initialize, list_places, get_place
from .recommend import Preferences, rank
from .ml import summary as ml_summary, similar_places, cluster_by_place
from .feedback import VenueFeedback, FeedbackWithdrawal, save_feedback, get_feedback_summary, delete_feedback
from . import feedback_postgres
from .ratelimit import allow_feedback_request
from . import occupancy, pretrained

WEB = Path(__file__).resolve().parents[1] / 'web'

@asynccontextmanager
async def lifespan(app):
    initialize()
    occupancy.initialize()
    if feedback_postgres.configured():
        feedback_postgres.initialize()
    yield

app = FastAPI(title='StudySpot API', version='0.7.0', lifespan=lifespan)

@app.get('/api/health')
def health():
    return {'status':'ok','version':'0.7.0'}

@app.get('/api/ready')
def ready():
    # Unlike /api/health, check that required storage is actually usable.
    if feedback_postgres.configured():
        try:
            if not feedback_postgres.healthy():
                raise RuntimeError("Feedback storage unavailable")
        except Exception:
            raise HTTPException(status_code=503, detail="Feedback storage unavailable")
    if len(list_places()) == 0:
        raise HTTPException(status_code=503, detail="Places catalog unavailable")
    return {'ready': True, 'feedback_storage': 'postgresql' if feedback_postgres.configured() else 'sqlite'}

@app.get('/api/places')
def places(q: str = Query('',max_length=100), area: str = Query('',max_length=50)):
    records = list_places(q.strip(),area.strip())
    return {'count':len(records),'places':records}

@app.post('/api/recommendations')
def recommendations(preferences: Preferences):
    all_places = list_places()
    ranked = rank(all_places, preferences)
    sourced = sum(p['distance_basis'] is not None for p in ranked)
    segments = cluster_by_place(all_places)
    for place in ranked:
        place['ml_cluster_id'] = segments.get(place['id'])
    warnings = []
    if preferences.mode in ('individual','group'):
        warnings.append('Noise and group-study suitability have not been independently observed; study-mode ranking is limited.')
    warnings.append('Distance is straight-line based on research-sheet coordinates, not travel time or independently verified access.')
    return {
        'method':'weighted_content_based_baseline','count':len(ranked),'places':ranked,
        'ml_trained':False,'ml_discovery_available':True,'ml_discovery_method':'unsupervised_kmeans',
        'radius_checked':sourced,'radius_verified':0,
        'radius_reported_from_sheet':sum(p['distance_basis']=='reported_from_campus' for p in ranked),
        'warnings':warnings
    }

@app.get('/api/ml/summary')
def ml_segments():
    return ml_summary(list_places())

@app.get('/api/ml/similar/{place_id}')
def ml_similarity(place_id: int, limit: int = Query(5, ge=1, le=10)):
    all_places = list_places()
    if not any(p["id"] == place_id for p in all_places):
        raise HTTPException(status_code=404, detail='Place not found')
    return similar_places(all_places, place_id, limit)

@app.post('/api/ai/seat-analysis')
async def upload_seat_media(
    file: UploadFile = File(...),
    external_processing_consent: bool = Form(False),
):
    # Uploaded bytes are processed in memory / temporary files and never
    # inserted into the StudySpot venue database.
    if not external_processing_consent:
        raise HTTPException(status_code=403, detail="Explicit consent to external image processing is required")
    if not pretrained.enabled():
        raise HTTPException(status_code=503, detail="Pretrained model provider is not configured")
    if file.content_type not in pretrained.VALID_TYPES:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, WebP and MP4 are supported")
    try:
        content = await file.read(pretrained.MAX_BYTES + 1)
        if len(content) > pretrained.MAX_BYTES:
            raise HTTPException(status_code=413, detail="Upload exceeds 16 MB")
        try:
            return await run_in_threadpool(pretrained.analyze, content, file.content_type)
        except pretrained.InvalidMedia as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except pretrained.ProviderUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            # Avoid exposing third-party API keys, URLs, or private media in error logs/responses.
            raise HTTPException(status_code=502, detail="External inference failed; retry later") from exc
    finally:
        await file.close()


@app.get('/api/places/{place_id}/occupancy')
def occupancy_status(place_id: int):
    if get_place(place_id) is None:
        raise HTTPException(status_code=404, detail='Place not found')
    return occupancy.get_status(place_id)

@app.get('/api/places/{place_id}/feedback')
def feedback_summary(place_id: int):
    if get_place(place_id) is None:
        raise HTTPException(status_code=404, detail='Place not found')
    return get_feedback_summary(place_id)

@app.put('/api/places/{place_id}/feedback')
def submit_feedback(place_id: int, feedback: VenueFeedback, request: Request):
    if get_place(place_id) is None:
        raise HTTPException(status_code=404, detail='Place not found')
    peer = request.client.host if request.client else "unknown"
    if not allow_feedback_request(peer, str(feedback.visitor_id)):
        raise HTTPException(status_code=429, detail="Feedback rate limit reached. Try again later.", headers={"Retry-After":"60"})
    saved = save_feedback(place_id, feedback)
    return {**saved, 'summary': get_feedback_summary(place_id)}

@app.delete('/api/places/{place_id}/feedback')
def withdraw_feedback(place_id: int, withdrawal: FeedbackWithdrawal, request: Request):
    if get_place(place_id) is None:
        raise HTTPException(status_code=404, detail='Place not found')
    peer = request.client.host if request.client else "unknown"
    if not allow_feedback_request(peer, str(withdrawal.visitor_id)):
        raise HTTPException(status_code=429, detail="Feedback rate limit reached. Try again later.", headers={"Retry-After":"60"})
    deleted = delete_feedback(place_id, withdrawal.visitor_id)
    return {**deleted, 'summary': get_feedback_summary(place_id)}

@app.get('/api/places/{place_id}')
def place(place_id: int):
    result = get_place(place_id)
    if result is None:
        raise HTTPException(status_code=404,detail='Place not found')
    return result

@app.get('/service-worker.js',include_in_schema=False)
def worker():
    return FileResponse(WEB/'service-worker.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})

@app.get('/manifest.webmanifest',include_in_schema=False)
def manifest():
    return FileResponse(WEB/'manifest.webmanifest',media_type='application/manifest+json')

@app.get('/',include_in_schema=False)
def index():
    return FileResponse(WEB/'index.html')

app.mount('/assets',StaticFiles(directory=WEB),name='assets')
