"""Application review records, separate from the curated research inventory."""

import json
import logging
import os
import hmac
import sqlite3
from contextlib import closing
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, HttpUrl

router = APIRouter()
DATABASE = Path(__file__).resolve().with_name("incident_reviews.sqlite3")
COLLECTION = Path(__file__).resolve().parent / "collector_data/collection.json"
SOURCE_IMAGES = {
    "bernama:2637660": {
        "url": "https://web14.bernama.com/storage/photos/3e26e9ca14c33f8aae7d2f605e63f9e66b01ae898868f",
        "credit": "File photo · JKR Gua Musang via Bernama",
    },
    "bernama:2636736": {
        "url": "https://web14.bernama.com/storage/photos/01f4bad80303bc18efa45f64b45f87bd6afecb61d89bb",
        "credit": "Photo · JBPM via Bernama",
    },
}
LEADS = {
    "lead-ft185-2026-11-21": {
        "title": "Landslide reported on FT185 Jalan Lojing–Gua Musang",
        "state": "Kelantan",
        "district": "Gua Musang",
        "locality": "Section 84.15 near Yayasan Albarakah",
        "reportedAt": "2026-11-21",
        "occurredAt": "2026-11-21",
        "description": (
            "Bernama reported a landslide citing JKR. Earlier reporting describes a "
            "landslide at the same road section in October. Review whether the November "
            "report represents a distinct occurrence before adding it to the notebook."
        ),
        "impacts": "Lane closure towards Cameron Highlands",
        "evidence": [
            {"publisher": "Bernama", "title": "FT185 lane closure on 21 November",
             "url": "https://web26.bernama.com/en/general/news.php?id=2637660",
             "classification": "Reported occurrence"},
            {"publisher": "Bernama", "title": "Earlier landslide at the same road section",
             "url": "https://bernama.com/bm/wilayah/news.php?id=2623906",
             "classification": "Retrospective article"},
        ],
    }
}


class Review(BaseModel):
    occurrence_date: date
    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)
    location_evidence: HttpUrl
    review_notes: str = Field(min_length=1, max_length=2000)
    distinct_occurrence_reviewed: bool


def connect():
    connection = sqlite3.connect(DATABASE)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
    )
    connection.execute('CREATE TABLE IF NOT EXISTS cloud_leads (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    # Additive migration: legacy payloads remain readable and are never fabricated.
    columns = {row[1] for row in connection.execute("PRAGMA table_info(reviews)")}
    for column in ("lead_snapshot", "approved_at"):
        if column not in columns:
            connection.execute(f"ALTER TABLE reviews ADD COLUMN {column} TEXT")
    connection.commit()
    return connection


def article_identity(url):
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if host == "bernama.com" or host.endswith(".bernama.com"):
        values = parse_qs(parsed.query).get("id", [])
        if values:
            return "bernama:" + values[0]
    return url


def collection_snapshot():
    if not COLLECTION.is_file():
        return {"events": []}
    try:
        return json.loads(COLLECTION.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logging.getLogger(__name__).warning("Collector snapshot could not be read.")
        return {"events": []}


def sync_cloud_leads(payload):
    """Keep unapproved cloud evidence in the existing review database."""
    with closing(connect()) as connection, connection:
        for row in payload.get('records', []):
            if row.get('is_mock') or not row.get('id') or not row.get('url'):
                continue
            connection.execute('INSERT INTO cloud_leads VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                               ('cloud:'+row['id'], json.dumps(row)))


def available_leads(snapshot):
    leads = deepcopy(LEADS)
    if DATABASE.is_file():
        with closing(connect()) as connection:
            for record_id, payload in connection.execute('SELECT id,payload FROM cloud_leads'):
                row=json.loads(payload)
                leads[record_id]={'title':row['title'],'state':row.get('state') or 'Unknown state',
                    'district':'Unknown district','locality':row.get('locality') or 'Unknown locality',
                    'reportedAt':row.get('report_date'),'occurredAt':row.get('occurrence_date'),
                    'description':row.get('description') or '', 'impacts':'Unavailable',
                    'sourceProvenance':row, 'verificationStatus':'pending review',
                    'evidence':[{'publisher':row['source'],'title':row['title'],'url':row['url'],
                                 'classification':'Unverified cloud report'}]}
    known_urls = {article_identity(item["url"]): lead_id
                  for lead_id, lead in leads.items() for item in lead["evidence"]}
    for event in snapshot["events"]:
        evidence = [
            {"publisher": item["publisher"], "title": item["title"], "url": item["url"],
             "classification": "Reported occurrence", "image": item.get("image")} for item in event["evidence"]
        ]
        matching = next((known_urls[article_identity(item["url"])] for item in evidence
                         if article_identity(item["url"]) in known_urls), None)
        if matching:
            lead = leads[matching]
            leads[matching] = {**lead, "evidence": [*lead["evidence"], *(
                item for item in evidence if article_identity(item["url"]) not in known_urls
            )]}
            continue
        leads[event["id"]] = {
            "title": event["title"], "state": event["state"] or "Unknown state",
            "district": event["district"] or "Unknown district",
            "locality": event["locality"] or "Unknown locality",
            "reportedAt": event["publication_date"], "occurredAt": event["occurrence_date"],
            "description": event["description"], "impacts": "Road closure reported" if event["road_closure"] else "Unavailable",
            "verificationStatus": event["verification_status"],
            "evidence": evidence,
        }
        for item in evidence:
            known_urls[article_identity(item['url'])] = event['id']
    # Flag possible cross-source overlaps; never merge distinct occurrences automatically.
    items=list(leads.items())
    for index,(first_id,first) in enumerate(items):
        for second_id,second in items[index+1:]:
            locality=str(first.get('locality') or '').strip().casefold()
            if not locality or locality=='unknown locality' or locality!=str(second.get('locality') or '').strip().casefold(): continue
            a,b=first.get('occurredAt') or first.get('reportedAt'),second.get('occurredAt') or second.get('reportedAt')
            if not a or not b: continue
            try: near=abs((date.fromisoformat(a[:10])-date.fromisoformat(b[:10])).days)<=3
            except ValueError: continue
            if near:
                first.setdefault('possibleDuplicates',[]).append(second_id)
                second.setdefault('possibleDuplicates',[]).append(first_id)
    return leads


def read_updates():
    # Avoid creating a storage file on a read-only dashboard request.
    reviews = {}
    if DATABASE.is_file():
        with closing(connect()) as connection:
            reviews = {row[0]: row[1:] for row in connection.execute(
                "SELECT id, payload, lead_snapshot, approved_at FROM reviews")}
    pending, reviewed = [], []
    snapshot = collection_snapshot()
    leads = available_leads(snapshot)
    for record_id, (_, saved, _) in reviews.items():
        if saved:
            leads[record_id] = json.loads(saved)
        elif record_id not in leads:
            leads[record_id] = {"title": "Previously reviewed incident", "state": "Unknown state",
                "district": "Unknown district", "locality": "Unknown locality", "reportedAt": None,
                "description": "Original collection evidence is unavailable for this legacy review.",
                "evidence": [], "provenanceStatus": "legacy-source-unavailable"}
    for record_id, lead in leads.items():
        record = {
            **lead, "id": record_id, "demo": False, "kind": "news-lead",
            "precision": "Reported road section", "coordinates": None, "locator": None,
        }
        for evidence in lead["evidence"]:
            image = SOURCE_IMAGES.get(article_identity(evidence["url"])) or evidence.get("image")
            if image:
                record["sourceImage"] = {**image, "articleUrl": evidence["url"]}
                break
        if record_id not in reviews:
            pending.append(record)
            continue
        payload, saved, approved_at = reviews[record_id]
        review = Review.model_validate_json(payload)
        coordinates = [review.longitude, review.latitude]
        reviewed.append({
            **record, "kind": "new-inventory", "occurredAt": review.occurrence_date.isoformat(),
            "precision": "Reviewer-supplied point", "coordinates": coordinates, "locator": coordinates,
            "reviewNotes": review.review_notes,
            "approvedAt": approved_at,
            "distinctOccurrenceReviewed": review.distinct_occurrence_reviewed,
            "evidence": [*lead["evidence"], {
                "publisher": "Review evidence", "title": "Occurrence and location evidence",
                "url": str(review.location_evidence), "classification": "Review evidence",
            }],
        })
    return pending, reviewed, snapshot.get("updated_at")


def match_assessment(record):
    """Read-only independent monitoring; date-only occurrences use midnight cutoff."""
    from shapely.geometry import Point, shape
    from temporal_national import TEMPORAL_ROOT
    from national_api import locate, load_tile
    if not record.get('coordinates') or not record.get('occurredAt'):
        return {'status':'ambiguous', 'reason':'Missing reviewed coordinate or occurrence date'}
    occurrence=date.fromisoformat(record['occurredAt'][:10])
    point=Point(*record['coordinates'])
    for folder in sorted(TEMPORAL_ROOT.glob('????-??-??-10000'),reverse=True):
        day=folder.name[:10]
        if date.fromisoformat(day)>=occurrence: continue
        try:
            _,coverage=locate(10000,preview=True,assessment=day)
        except HTTPException: continue
        hits=[]
        for tile in coverage['tiles']:
            west,south,east,north=tile['bounds']
            if not (west<=point.x<=east and south<=point.y<=north): continue
            hits.extend(f for f in load_tile(10000,tile['id'],True,day)['features'] if shape(f['geometry']).covers(point))
        if len(hits)!=1:
            return {'status':'ambiguous','reason':'Coordinate matches '+str(len(hits))+' national cells'}
        feature=hits[0]; props=feature['properties']; completed=coverage.get('completedAt')
        prospective=bool(completed and datetime.fromisoformat(completed).astimezone(timezone(timedelta(hours=8))).date()<occurrence)
        return {'status':props['supportStatus'],'assessmentDate':day,'modelVersion':coverage['modelVersion'],
                'cellId':feature['id'],'tileId':props['tileId'],'category':props['category'],
                'margin':props['score'] if props['supportStatus']=='supported' else None,
                'assessmentCompletedAt':completed,'monitoring':'prospective' if prospective else 'retrospective-or-availability-unknown',
                'explorerUrl':'/explorer?preview=temporal&assessment='+day,
                'datePrecision':'day; availability must precede occurrence day'}
    return {'status':'unmatched','reason':'No eligible pre-occurrence assessment'}


@router.get('/api/incident-updates/{record_id}/assessment')
def incident_assessment(record_id: str):
    import os
    if os.getenv('LANDSLIDE_RESEARCH_PREVIEW') != '1':
        raise HTTPException(404,'Research preview disabled.')
    record=next((r for r in read_updates()[1] if r['id']==record_id),None)
    if record is None: raise HTTPException(404,'Reviewed incident not found.')
    return match_assessment(record)


@router.post("/api/incident-updates/{record_id}/review")
def approve_review(record_id: str, review: Review, request: Request):
    token=os.getenv('INCIDENT_REVIEW_TOKEN')
    if token or request.client is None or request.client.host not in {'127.0.0.1','::1'}:
        if not token or not hmac.compare_digest(request.headers.get('Authorization',''), 'Bearer '+token):
            raise HTTPException(403,'Remote incident review requires authorised reviewer credentials.')
    lead = available_leads(collection_snapshot()).get(record_id)
    if lead is None:
        raise HTTPException(404, "Update report not found.")
    if (
        not review.distinct_occurrence_reviewed
        or not review.review_notes.strip()
        or (lead.get("reportedAt") and review.occurrence_date > date.fromisoformat(lead["reportedAt"][:10]))
    ):
        raise HTTPException(422, "Confirm the occurrence and duplicate review, and provide a valid date and notes.")
    from shapely.geometry import Point, shape

    boundary = Path(__file__).resolve().parents[2] / "data/raw/references/boundary/mys_admin0.geojson"
    try:
        features = json.loads(boundary.read_text(encoding="utf-8-sig"))["features"]
        if not features:
            raise ValueError("Boundary has no features")
        point = Point(review.longitude, review.latitude)
        in_malaysia = any(shape(feature["geometry"]).covers(point) for feature in features)
    except (OSError, ValueError, KeyError) as error:
        raise HTTPException(503, "Malaysia boundary validation is unavailable.") from error
    if not in_malaysia:
        raise HTTPException(422, "Reviewed coordinates must fall within the Malaysia study boundary.")
    try:
        with closing(connect()) as connection, connection:
            connection.execute(
                "INSERT INTO reviews (id, payload, lead_snapshot, approved_at) VALUES (?, ?, ?, ?)",
                (record_id, review.model_dump_json(), json.dumps(lead), datetime.now(UTC).isoformat())
            )
    except sqlite3.IntegrityError as error:
        raise HTTPException(409, "This update is already in the New inventory.") from error
    return {"id": record_id}
