import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import ROOT, connect
from app.recommend import Preferences, rank, haversine

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('STUDYSPOT_DB',str(tmp_path/'test.sqlite3'))
    with TestClient(app) as c:
        yield c

def test_seed(client):
    result=client.get('/api/places').json()
    seed=json.loads((ROOT/'data/places.json').read_text(encoding='utf-8'))
    assert result['count']==49==len(seed)
    actual={p['id']:p for p in result['places']}
    assert set(actual)==set(range(1,50))
    for p in seed:
        assert actual[p['id']]==p

def test_search(client):
    assert client.get('/api/places',params={'q':'TOMORO'}).json()['count']==1
    assert client.get('/api/places',params={'q':'Titik Koma'}).json()['count']==2
    assert client.get('/api/places',params={'q':'Starbucks'}).json()['count']==2
    assert client.get('/api/places',params={'q':"%' OR 1=1 --"}).json()['count']==0

def test_filter(client):
    result=client.get('/api/places',params={'area':'Tanjung Duren'}).json()
    assert result['count']==5
    assert all(p['area']=='Tanjung Duren' for p in result['places'])

def test_detail_and_unknown(client):
    p=client.get('/api/places/1').json()
    assert p['price_min']==25000 and p['price_max']==50000
    assert p['wifi'] is None
    assert p['raw_observations']['wifi']=='idk...'
    assert client.get('/api/places/3').json()['wifi'] is None
    assert client.get('/api/places/18').json()['price_min']==0
    assert client.get('/api/places/9999').status_code==404

def test_assets(client):
    for url in ['/','/assets/styles.css','/assets/app.js','/service-worker.js','/manifest.webmanifest','/assets/icons/icon-192.png']:
        assert client.get(url).status_code==200
    assert client.get('/manifest.webmanifest').json()['display']=='standalone'
    assert client.get('/api/health').json()['version']=='0.2.0'

def test_restart_preserves_data(tmp_path,monkeypatch):
    monkeypatch.setenv('STUDYSPOT_DB',str(tmp_path/'test.sqlite3'))
    with TestClient(app):
        conn=connect();conn.execute('UPDATE places SET name=? WHERE id=1',('Edited name',));conn.commit();conn.close()
    with TestClient(app) as c:
        assert c.get('/api/places/1').json()['name']=='Edited name'

def test_recommendations(client):
    r=client.post('/api/recommendations',json={'budget':50000,'radius':5,'facilities':['wifi','outlets'],'mode':'any','seating':'indoor'}).json()
    assert r['count']==49 and r['ml_trained'] is False and r['radius_verified']==0
    scores=[p['score'] for p in r['places']]
    assert scores==sorted(scores,reverse=True)
    assert all(0<=p['score']<=p['coverage']<=100 for p in r['places'])
    assert all(p['distance_km'] is None for p in r['places'])

def test_unknown_is_not_absence(client):
    r=client.post('/api/recommendations',json={'budget':50000,'radius':5,'facilities':['wifi']}).json()
    byid={p['id']:p for p in r['places']}
    c=next(c for c in byid[1]['criteria'] if c['criterion']=='Wi-Fi')
    assert c['fit'] is None
    assert byid[1]['coverage'] < 100

def test_preferences_validation(client):
    for p in [{'budget':-1},{'radius':6},{'facilities':['invented']},{'mode':'invented'}]:
        assert client.post('/api/recommendations',json=p).status_code==422

def test_budget_changes_rank(client):
    a=client.post('/api/recommendations',json={'budget':0,'facilities':[]}).json()
    byid={p['id']:p for p in a['places']}
    assert byid[18]['score']>byid[1]['score']
    assert byid[24]['score']>byid[1]['score']

def test_haversine_and_radius():
    assert haversine(0,0,0,0)==0
    assert 111<haversine(0,0,0,1)<112
    seed=json.loads((ROOT/'data/places.json').read_text(encoding='utf-8'))
    near={**seed[0],'latitude':0,'longitude':0.01}
    far={**seed[1],'latitude':0,'longitude':1}
    unknown=seed[2]
    results=rank([near,far,unknown],Preferences(origin_lat=0,origin_lon=0,radius=5))
    assert {p['id'] for p in results}=={1,3}
    assert next(p for p in results if p['id']==1)['distance_km']>1
