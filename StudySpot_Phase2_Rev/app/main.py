from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .db import initialize, list_places, get_place
from .recommend import Preferences, rank

WEB = Path(__file__).resolve().parents[1] / 'web'

@asynccontextmanager
async def lifespan(app):
    initialize()
    yield

app = FastAPI(title='StudySpot API', version='0.2.0', lifespan=lifespan)

@app.get('/api/health')
def health():
    return {'status':'ok','version':'0.2.0'}

@app.get('/api/places')
def places(q: str = Query('',max_length=100), area: str = Query('',max_length=50)):
    records = list_places(q.strip(),area.strip())
    return {'count':len(records),'places':records}

@app.post('/api/recommendations')
def recommendations(preferences: Preferences):
    ranked = rank(list_places(), preferences)
    return {'method':'weighted_content_based_baseline','count':len(ranked),'places':ranked,'ml_trained':False,'radius_verified':sum(p['distance_km'] is not None for p in ranked)}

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
