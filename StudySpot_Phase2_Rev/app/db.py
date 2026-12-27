"""SQLite data access; NULL means unknown, never 'no facility'."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = """
CREATE TABLE IF NOT EXISTS places (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, area TEXT NOT NULL,
 address TEXT NOT NULL, maps_url TEXT NOT NULL,
 cooling TEXT, cleanliness TEXT, wifi TEXT, outlets TEXT, seating TEXT,
 price_min INTEGER CHECK(price_min >= 0), price_max INTEGER CHECK(price_max >= price_min),
 category TEXT, latitude REAL CHECK(latitude BETWEEN -90 AND 90),
 longitude REAL CHECK(longitude BETWEEN -180 AND 180), campus_distance_km REAL CHECK(campus_distance_km BETWEEN 0 AND 5), hours TEXT,
 noise TEXT, group_friendly INTEGER CHECK(group_friendly IN (0,1)),
 verification TEXT NOT NULL, source_note TEXT NOT NULL,
 source_note_original TEXT, public_contact TEXT, source_url TEXT, profile_url TEXT,
 source_row INTEGER, source_status TEXT, raw_observations TEXT, popularity_research_present INTEGER CHECK(popularity_research_present IN (0,1))
);
CREATE TABLE IF NOT EXISTS venue_feedback (
 id INTEGER PRIMARY KEY,
 place_id INTEGER NOT NULL REFERENCES places(id) ON DELETE CASCADE,
 visitor_hash TEXT NOT NULL,
 rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
 comfort INTEGER CHECK(comfort BETWEEN 1 AND 5),
 study_mode TEXT NOT NULL CHECK(study_mode IN ('individual', 'group')),
 wifi TEXT NOT NULL CHECK(wifi IN ('good','fair','poor','not_used')),
 noise TEXT NOT NULL CHECK(noise IN ('quiet','moderate','noisy','unsure')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE (place_id, visitor_hash)
);
CREATE INDEX IF NOT EXISTS idx_venue_feedback_place ON venue_feedback(place_id);
"""
FIELDS = ('id','name','area','address','maps_url','cooling','cleanliness','wifi','outlets','seating','price_min','price_max','category','latitude','longitude','campus_distance_km','hours','noise','group_friendly','verification','source_note','source_note_original','public_contact','source_url','profile_url','source_row','source_status','raw_observations','popularity_research_present')

def connect():
    path = Path(os.environ.get('STUDYSPOT_DB', str(ROOT/'data'/'studyspot_v3.sqlite3')))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn

def initialize():
    records = json.loads((ROOT/'data'/'places.json').read_text(encoding='utf-8'))
    with closing(connect()) as conn, conn:
        conn.executescript(SCHEMA)
        # Retain anonymous pilot feedback for at most 90 days after last update.
        conn.execute("DELETE FROM venue_feedback WHERE updated_at < datetime('now', '-90 days')")
        if not conn.execute('SELECT COUNT(*) FROM places').fetchone()[0]:
            conn.executemany(f"INSERT INTO places ({','.join(FIELDS)}) VALUES ({','.join('?' for _ in FIELDS)})", [tuple(json.dumps(r.get(k),ensure_ascii=False) if k=='raw_observations' else r.get(k) for k in FIELDS) for r in records])

def unpack(row):
    p = dict(row)
    p['raw_observations'] = json.loads(p['raw_observations'] or '{}')
    p['popularity_research_present'] = bool(p['popularity_research_present'])
    return p

def list_places(q='',area=''):
    # Parameters are bound to avoid SQL injection. Escape LIKE metacharacters.
    needle = '%' + q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_') + '%'
    with closing(connect()) as conn:
        return [unpack(row) for row in conn.execute("SELECT * FROM places WHERE (name LIKE ? ESCAPE '\\' OR address LIKE ? ESCAPE '\\' OR area LIKE ? ESCAPE '\\') AND (? = '' OR area = ?) ORDER BY name COLLATE NOCASE", (needle,needle,needle,area,area))]

def get_place(place_id):
    with closing(connect()) as conn:
        row = conn.execute('SELECT * FROM places WHERE id=?',(place_id,)).fetchone()
        return unpack(row) if row else None
