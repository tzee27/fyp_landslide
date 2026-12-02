"""Application review records, separate from the curated research inventory."""

import json
import logging
import os
import hmac
import sqlite3
import hashlib
import math
from contextlib import closing
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, urlunsplit, urlencode
from typing import Literal
from functools import lru_cache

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
             "url": "https://www.bernama.com/en/general/news.php?id=2637660",
             "originalUrl": "https://web26.bernama.com/en/general/news.php?id=2637660",
             "classification": "Reported occurrence"},
            {"publisher": "Bernama", "title": "Earlier landslide at the same road section",
             "url": "https://www.bernama.com/bm/wilayah/news.php?id=2623906",
             "originalUrl": "https://bernama.com/bm/wilayah/news.php?id=2623906",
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
    coordinate_precision: Literal['unconfirmed','confirmed_point','approximate_locality','ambiguous'] = 'unconfirmed'
    uncertainty_m: float | None = Field(default=None,ge=0)
    date_precision: Literal['day','month','year','unresolved'] = 'day'
    reviewed_state: str | None = None


def connect():
    connection = sqlite3.connect(DATABASE)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
    )
    connection.execute('CREATE TABLE IF NOT EXISTS cloud_leads (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    connection.execute('CREATE TABLE IF NOT EXISTS enrichment (id TEXT PRIMARY KEY, cache_key TEXT NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)')
    connection.execute('CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY,status TEXT NOT NULL,notes TEXT NOT NULL,updated_at TEXT NOT NULL)')
    connection.execute('CREATE TABLE IF NOT EXISTS review_history (sequence INTEGER PRIMARY KEY,id TEXT NOT NULL,payload TEXT NOT NULL,changed_at TEXT NOT NULL)')
    # Additive migration: legacy payloads remain readable and are never fabricated.
    columns = {row[1] for row in connection.execute("PRAGMA table_info(reviews)")}
    for column in ("lead_snapshot", "approved_at"):
        if column not in columns:
            connection.execute(f"ALTER TABLE reviews ADD COLUMN {column} TEXT")
    connection.commit()
    return connection


def clean_article_url(url):
    """Bernama article routes need only their numeric ID; keep provenance separately."""
    parsed=urlsplit(url)
    host=(parsed.hostname or '').lower()
    ids=parse_qs(parsed.query).get('id',[])
    if (parsed.scheme in {'http','https'} and not parsed.username and not parsed.password
            and (host=='bernama.com' or host.endswith('.bernama.com'))
            and parsed.path.endswith('/news.php') and len(ids)==1 and ids[0].isascii() and ids[0].isdigit()):
        return urlunsplit((parsed.scheme,'www.bernama.com',parsed.path,urlencode({'id':ids[0]}),''))
    return url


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
        from collect_landslides import exclusion_reason
        if exclusion_reason(event['title'],event.get('description','')): continue
        evidence = [
            {"publisher": item["publisher"], "title": item["title"], "url": item["url"],
             "originalUrl":item.get('original_url',item['url']),"urlStatus":item.get('url_status','unverified'),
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
            'datePrecision':event.get('date_precision') or ('day' if event.get('occurrence_date') else 'unresolved'),
            'sourceProvenance':event,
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
    for lead in leads.values():
        lead['historicalDuplicateCandidates']=historical_matches(lead)
    return leads


def historical_matches(lead):
    import csv
    from math import radians,sin,cos,asin,sqrt
    path=Path(__file__).resolve().parents[2]/'data/processed/inventory/event_candidates.csv'
    source=lead.get('sourceProvenance',{});day=lead.get('occurredAt')
    lon,lat=source.get('longitude'),source.get('latitude')
    found=[]
    for row in historical_rows(str(path),path.stat().st_mtime_ns):
            source_id=str(source.get('source_id') or '')
            same_id=bool(source_id and source.get('source')=='COOLR' and 'COOLR' in row['source'].upper()
                         and source_id in {row['source_identifier'],row['source_record_uid']})
            near=False
            if day and row['event_date']==day and lon is not None and lat is not None:
                try:
                    a,b=float(row['longitude_candidate']),float(row['latitude_candidate'])
                    dlat,dlon=radians(b-lat),radians(a-lon)
                    near=2*6371000*asin(min(1,sqrt(sin(dlat/2)**2+cos(radians(lat))*cos(radians(b))*sin(dlon/2)**2)))<=250
                except (ValueError,TypeError):pass
            if same_id or near:found.append({'id':row['event_candidate_id'],'reason':'Same source identifier' if same_id else 'Same occurrence date within 250 m; precision review required'})
    return found


@lru_cache(maxsize=2)
def historical_rows(path,stamp):
    import csv
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def read_updates():
    # Avoid creating a storage file on a read-only dashboard request.
    reviews = {}; decisions={}
    if DATABASE.is_file():
        with closing(connect()) as connection:
            reviews = {row[0]: row[1:] for row in connection.execute(
                "SELECT id, payload, lead_snapshot, approved_at FROM reviews")}
            decisions={row[0]:{'status':row[1],'notes':row[2],'updatedAt':row[3]} for row in connection.execute('SELECT * FROM decisions')}
    pending, reviewed = [], []
    snapshot = collection_snapshot()
    leads = available_leads(snapshot)
    resolutions=snapshot.get('url_resolutions',{})
    def display_evidence(lead):
        # Presentation overlay only: approved snapshots and source provenance stay untouched.
        lead=deepcopy(lead)
        for evidence in lead.get('evidence',[]):
            original=evidence.get('originalUrl') or evidence.get('url','')
            resolution=resolutions.get(article_identity(original),{})
            evidence['originalUrl']=original
            if resolution.get('url_status')=='verified' and resolution.get('display_url'):
                evidence['url']=resolution['display_url']
            evidence['url']=clean_article_url(evidence.get('url',''))
            evidence['urlStatus']=resolution.get('url_status',evidence.get('urlStatus','unverified'))
        return lead
    for record_id, (_, saved, _) in reviews.items():
        if saved:
            leads[record_id] = json.loads(saved)
        elif record_id not in leads:
            leads[record_id] = {"title": "Previously reviewed incident", "state": "Unknown state",
                "district": "Unknown district", "locality": "Unknown locality", "reportedAt": None,
                "description": "Original collection evidence is unavailable for this legacy review.",
                "evidence": [], "provenanceStatus": "legacy-source-unavailable"}
    for record_id, lead in leads.items():
        lead=display_evidence(lead)
        record = {
            **lead, "id": record_id, "demo": False, "kind": "news-lead",
            "precision": "Reported road section", "coordinates": None, "locator": None,
            "evidenceStatus": "pending review", "enrichment": {'status':'awaiting verified coordinates/date'},
        }
        for evidence in lead["evidence"]:
            image = SOURCE_IMAGES.get(article_identity(evidence["url"])) or evidence.get("image")
            if image:
                record["sourceImage"] = {**image, "articleUrl": evidence["url"]}
                break
        provenance=lead.get('sourceProvenance',{})
        lon,lat=provenance.get('longitude'),provenance.get('latitude')
        if isinstance(lon,(int,float)) and isinstance(lat,(int,float)) and valid_coordinate(lon,lat):
            record.update(locator=[lon,lat],precision='Source-reported location; unreviewed',coordinatePrecision='reported_point')
        if record_id in decisions:
            record.update(evidenceStatus=decisions[record_id]['status'],reviewNotes=decisions[record_id]['notes'])
        if record_id not in reviews:
            pending.append(record)
            continue
        payload, saved, approved_at = reviews[record_id]
        review = Review.model_validate_json(payload)
        coordinates = [review.longitude, review.latitude]
        reviewed.append({
            **record, "kind": "new-inventory", "occurredAt": review.occurrence_date.isoformat(),
            'state':review.reviewed_state or record['state'],
            "precision": "Reviewer-supplied point", "coordinates": coordinates, "locator": coordinates,
            "reviewNotes": review.review_notes,
            "approvedAt": approved_at,
            "distinctOccurrenceReviewed": review.distinct_occurrence_reviewed,
            "evidenceStatus": 'approved', 'coordinatePrecision':review.coordinate_precision,
            'uncertaintyMetres':review.uncertainty_m, 'datePrecision':review.date_precision,
            'enrichment':enrichment_status(record_id),
            "evidence": [*lead["evidence"], {
                "publisher": "Review evidence", "title": "Occurrence and location evidence",
                "url": str(review.location_evidence), "classification": "Review evidence",
            }],
        })
    for record in reviewed:
        record['assessmentAvailability']=assessment_availability(record)
        record['enrichment']['verificationRequirements']=enrichment_requirements(
            Review.model_validate_json(reviews[record['id']][0]),
            record['enrichment'].get('geography',{}))
    return pending, reviewed, snapshot.get("updated_at")


def assessment_availability(record):
    if os.getenv('LANDSLIDE_RESEARCH_PREVIEW') != '1':
        return {'available':False,'reason':'Saved assessment comparison requires research-preview access.'}
    if (record.get('evidenceStatus')!='approved' or not record.get('coordinates')
            or not record.get('occurredAt') or record.get('datePrecision')!='day'
            or record.get('coordinatePrecision')!='confirmed_point'):
        return {'available':False,'reason':'A verified occurrence day and confirmed point are required.'}
    from temporal_national import TEMPORAL_ROOT
    available=any(p.name[:10]<record['occurredAt'][:10] and (p/'coverage.json').is_file()
                  for p in TEMPORAL_ROOT.glob('????-??-??-10000'))
    return {'available':available,'reason':None if available else 'No saved pre-occurrence assessment is available.'}


def match_assessment(record):
    """Read-only independent monitoring; date-only occurrences use midnight cutoff."""
    from shapely.geometry import Point, shape
    from temporal_national import TEMPORAL_ROOT
    from national_api import locate, load_tile
    if not record.get('coordinates') or not record.get('occurredAt'):
        return {'status':'ambiguous', 'reason':'Missing reviewed coordinate or occurrence date'}
    occurrence=date.fromisoformat(record['occurredAt'][:10])
    point=Point(*record['coordinates'])
    if not valid_coordinate(*record['coordinates']):
        return {'status':'ambiguous','reason':'Coordinate outside Malaysia'}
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
        monitoring=assessment_timing(completed,coverage.get('publishedAt'),occurrence)
        return {'status':props['supportStatus'],'assessmentDate':day,'modelVersion':coverage['modelVersion'],
                'modelArtifactHash':coverage.get('modelArtifactSha256') or coverage.get('modelSha256'),
                'inputCutoff':coverage.get('sourceProvenance',{}).get('observation_end_exclusive') or day,
                'ageDays':(occurrence-date.fromisoformat(day)).days,
                'ageLimitation':'Older than seven days' if (occurrence-date.fromisoformat(day)).days>7 else None,
                'cellId':feature['id'],'tileId':props['tileId'],'category':props['category'],
                'margin':props['score'] if props['supportStatus']=='supported' else None,
                'assessmentCompletedAt':completed,'monitoring':monitoring,
                'explorerUrl':'/explorer?preview=temporal&assessment='+day,
                'datePrecision':'day; availability must precede occurrence day'}
    return {'status':'unmatched','reason':'No eligible pre-occurrence assessment'}


def assessment_timing(completed,published,occurrence):
    cutoff=datetime.combine(occurrence,datetime.min.time(),tzinfo=timezone(timedelta(hours=8)))
    def parsed(value):
        try:
            stamp=datetime.fromisoformat(value.replace('Z','+00:00'))
            return stamp if stamp.tzinfo else None
        except (ValueError,TypeError,AttributeError): return None
    generated,available=parsed(completed),parsed(published)
    if generated and generated>=cutoff: return 'retrospective reconstruction'
    if generated and available and generated<=available<cutoff: return 'prospective monitoring'
    return 'availability unknown'


def valid_coordinate(longitude,latitude):
    from shapely.geometry import Point
    boundary=Path(__file__).resolve().parents[2]/'data/raw/references/boundary/mys_admin0.geojson'
    if not all(math.isfinite(x) for x in (longitude,latitude)): return False
    return any(geom.covers(Point(longitude,latitude)) for geom in boundary_shapes(str(boundary),boundary.stat().st_mtime_ns))


@lru_cache(maxsize=2)
def boundary_shapes(path,stamp):
    from shapely.geometry import shape
    return [shape(f['geometry']) for f in json.loads(Path(path).read_text(encoding='utf-8-sig'))['features']]


@lru_cache(maxsize=2)
def state_shapes(path,stamp):
    from shapely.geometry import shape
    return [(f['properties']['name'],shape(f['geometry'])) for f in json.loads(Path(path).read_text())['features']]


def coordinate_geography(longitude,latitude,reported_state=None):
    from shapely.geometry import Point
    path=Path(__file__).resolve().parents[2]/'data/dashboard/environmental/gaul-2015-states.geojson'
    point=Point(longitude,latitude)
    states=[name for name,geometry in state_shapes(str(path),path.stat().st_mtime_ns) if geometry.covers(point)]
    def normalize(name):return (name or '').casefold().replace('pulau pinang','penang').replace('malacca','melaka').strip()
    agreement=('unresolved' if not reported_state or reported_state.startswith('Unknown') or len(states)!=1
               else 'match' if normalize(reported_state)==normalize(states[0]) else 'mismatch')
    return {'nationalBoundary':valid_coordinate(longitude,latitude),'states':states,'stateAgreement':agreement,
            'districtAgreement':'unavailable; no authoritative district boundary configured','boundarySource':'FAO GAUL 2015 level 1'}


def enrichment_status(record_id):
    if DATABASE.exists():
        with closing(connect()) as connection:
            row=connection.execute('SELECT status,payload FROM enrichment WHERE id=?',(record_id,)).fetchone()
        if row: return {**json.loads(row[1]),'status':row[0]}
    return {'status':'awaiting verified coordinates/date'}


def feature_contract():
    root=Path(__file__).resolve().parents[2]/'outputs/model_evaluation/modis_replacement_candidate'
    metadata=json.loads((root/'metadata.json').read_text())
    if metadata['artifact_sha256']!='d4b2561b1357ab2d4a085736e8b25daf06ac9dbf4d0dc22e43a94746557aa3da' or len(metadata['features'])!=26:
        raise ValueError('Frozen feature contract changed')
    support_path=root/'development_support.json'
    if hashlib.sha256(support_path.read_bytes()).hexdigest()!='f80ca7cc901e0eb6984b9d32c99c2e3c3078f260461b182fc398ae60bc8639f4':
        raise ValueError('Frozen support reference changed')
    return metadata,json.loads(support_path.read_text())


def enrichment_requirements(review, geography):
    requirements=[]
    if review.coordinate_precision!='confirmed_point':requirements.append('Confirm the exact occurrence coordinates; an approximate locality is not sufficient.')
    if review.date_precision!='day':requirements.append('Confirm the occurrence date to the exact day.')
    if not review.distinct_occurrence_reviewed:requirements.append('Confirm this is a distinct occurrence after checking for duplicates.')
    if review.uncertainty_m is None:requirements.append('Document the coordinate uncertainty radius in metres.')
    elif review.uncertainty_m>100:requirements.append('Coordinate uncertainty must be at most 100 metres.')
    if not geography.get('nationalBoundary'):requirements.append('The reviewed point must pass the Malaysia boundary check.')
    if geography.get('stateAgreement')=='mismatch':requirements.append('Correct the reviewed state or coordinates so they agree.')
    if len(geography.get('states',[]))>1:requirements.append('Resolve the ambiguous state boundary location.')
    return requirements


def queue_enrichment(record_id,review,connection):
    metadata,_=feature_contract()
    contract={'longitude':review.longitude,'latitude':review.latitude,'date':review.occurrence_date.isoformat(),
              'precision':review.coordinate_precision,'uncertainty':review.uncertainty_m,'datePrecision':review.date_precision,
              'features':metadata['features'],'model':metadata['artifact_sha256'],'reviewedState':review.reviewed_state,
              'distinctOccurrenceReviewed':review.distinct_occurrence_reviewed}
    snapshot=connection.execute('SELECT lead_snapshot FROM reviews WHERE id=?',(record_id,)).fetchone()
    reported_state=review.reviewed_state or (json.loads(snapshot[0]).get('state') if snapshot and snapshot[0] else None)
    geography=coordinate_geography(review.longitude,review.latitude,reported_state)
    key=hashlib.sha256(json.dumps(contract,sort_keys=True).encode()).hexdigest()
    requirements=enrichment_requirements(review,geography)
    eligible=not requirements
    status='queued' if eligible else 'awaiting verified coordinates/date'
    previous=connection.execute('SELECT cache_key,payload FROM enrichment WHERE id=?',(record_id,)).fetchone()
    if previous and previous[0]==key: return
    payload={'request':contract,'featureOrder':metadata['features'],'features':{},'compatibility':'insufficient coordinate or date precision',
             'geography':geography,'verificationRequirements':requirements,
             'futureResearchEligibility':False,'eligibilityReason':'Requires independent duplicate and geographic review under a future protocol'}
    if previous:
        old=json.loads(previous[1]); before=old.get('request',{})
        if all(before.get(k)==contract[k] for k in ('longitude','latitude','model','features')):
            from temporal_national import DATED
            payload['features']={n:value for n,value in old.get('features',{}).items() if n not in DATED}
    connection.execute('INSERT INTO enrichment VALUES (?,?,?,?,0,?) ON CONFLICT(id) DO UPDATE SET cache_key=excluded.cache_key,status=excluded.status,payload=excluded.payload,attempts=0,updated_at=excluded.updated_at',
        (record_id,key,status,json.dumps(payload),datetime.now(UTC).isoformat()))


def pre_event_reference(day):
    # Midnight MYT is 16:00 UTC on the previous day. Use the last whole UTC day
    # cutoff BEFORE that instant; no event-day or post-occurrence observations.
    return date.fromisoformat(day)-timedelta(days=1)


def extract_incident_environment(payload,project):
    """Reuse point adapters, preserving partial components; never invoke inference."""
    import numpy as np
    import pandas as pd
    from pilot_environment import sample_earth_engine,sample_network,ARCHIVE_NAME
    from sample_static_pilot import sample_derivatives
    from temporal_national import source_stack,extract_dated,DATED
    metadata,support=feature_contract(); request=payload['request']; names=metadata['features']
    reference=pre_event_reference(request['date'])
    row=pd.DataFrame([{'cell_id':'incident-point','longitude':request['longitude'],'latitude':request['latitude'],
                       **{name:payload.get('features',{}).get(name,{}).get('value',np.nan) for name in names}}])
    errors={}; missing_reasons={}; root=Path(__file__).resolve().parent
    def run(label,fields,fn):
        if all(pd.notna(row.at[0,n]) for n in fields): return
        existing={n:row.at[0,n] for n in names if pd.notna(row.at[0,n])}
        try: fn()
        except Exception as error:
            errors[label]=str(error)[:240]
            for name in fields:
                if pd.isna(row.at[0,name]):missing_reasons[name]=label+': '+errors[label]
        finally:
            for n,value in existing.items(): row.at[0,n]=value
    def network():
        archive=root/'pilot_data'/ARCHIVE_NAME
        with archive.open('rb') as stream: checksum=hashlib.file_digest(stream,'sha256').hexdigest()
        if checksum!='a17c9ace7bb2c0a5af50ec30ad7a8d4b5bcb9a3642164479c1684f19544f13a8': raise ValueError('Pinned OSM archive hash mismatch')
        for name in ('road_distance_m','waterway_distance_m'):
            if pd.isna(row.at[0,name]): sample_network(row,root/'pilot_data',name,archive=archive)
    run('network',['road_distance_m','waterway_distance_m'],network)
    run('local terrain',['profile_curvature_m_inv','plan_curvature_m_inv','topographic_wetness_index','merit_upstream_area_km2'],lambda:sample_derivatives(row))
    static=[n for n in names if n not in DATED and n not in {'road_distance_m','waterway_distance_m','profile_curvature_m_inv','plan_curvature_m_inv','topographic_wetness_index','merit_upstream_area_km2'}]
    run('earth engine static',static,lambda:sample_earth_engine(row,reference,project))
    def dated():
        meteorology,vegetation,forest,counts,provenance=source_stack(reference,project)
        result=extract_dated(row,meteorology,vegetation,forest,batch_size=1)
        for n in DATED: row.at[0,n]=result.at[0,n]
        payload['sourceProvenance']=provenance; payload['sourceCounts']=counts
    run('antecedent observations',DATED,dated)
    # Recovery uses the same 5 x 5 native-scale UTM adapter as the national path.
    def terrain_recovery():
        import ee
        from recover_terrain_features import sample_windows,CURVE,HYDRO
        ee.Initialize(project=project)
        zone=int((request['longitude']+180)//6)+1
        for image,scale,fields in [(ee.Image('USGS/SRTMGL1_003'),30,CURVE),(ee.Image('MERIT/Hydro/v1_0_1').select(['elv','upa']),90,HYDRO)]:
            if all(pd.notna(row.at[0,n]) for n in fields): continue
            for name,value in sample_windows(row,zone,image,scale,fields).get('incident-point',{}).items(): row.at[0,name]=value
    run('terrain recovery',['profile_curvature_m_inv','plan_curvature_m_inv','topographic_wetness_index','merit_upstream_area_km2'],terrain_recovery)
    at=datetime.now(UTC).isoformat(); features={}
    for name in names:
        value=row.at[0,name]; value=float(value) if pd.notna(value) and np.isfinite(value) else None
        provenance=feature_provenance(name,reference)
        features[name]=payload.get('features',{}).get(name) if payload.get('features',{}).get(name,{}).get('value') is not None else {'value':value,**provenance,'extractedAt':at,'availability':'available' if value is not None else 'missing',
                        'missingReason':None if value is not None else missing_reasons.get(name,'Source returned no valid sample at the reviewed point and reference period.')}
    missing=[n for n in names if features[n]['value'] is None]
    outside=[n for n in names if features[n]['value'] is not None and not support['minimum'][n]<=features[n]['value']<=support['maximum'][n]]
    payload.update(features=features,featureOrder=names,missingFeatures=missing,outOfRangeFeatures=outside,
                   compatibility='incomplete inputs' if missing else 'severe OOD' if outside else 'compatible 26-feature inputs',
                   completeness=(26-len(missing))/26,errors=errors,extractedAt=at,
                   observationEndExclusive=reference.isoformat()+'T00:00:00Z',
                   sampling='Incident point; not a 10 km grid-cell prediction',currentConditions=None)
    return payload


def feature_provenance(name,reference):
    source='USGS/SRTMGL1_003'; scale=30; unit='m'; period='February 2000'; method='Point sample'
    if name.startswith('soil_') and name!='soil_moisture_7d_m3m3': source='OpenLandMap v02 surface b0'; scale=250; unit='g/cm3' if 'bdod' in name else '%'; period='v02'
    elif name in {'road_distance_m','waterway_distance_m'}: source='Geofabrik Malaysia 2022-01-01'; scale=None; period='2022-01-01'; method='Nearest line in EPSG:3857'
    elif name.startswith('rain_'): source='NASA/GPM_L3/IMERG_V07';scale=11132;unit='mm';period='antecedent'
    elif name.startswith('runoff_') or name.startswith('soil_moisture_'): source='ECMWF/ERA5_LAND/DAILY_AGGR';scale=11132;unit='m3/m3' if name.startswith('soil_') else 'mm';period='antecedent'
    elif name.startswith('ndvi'):source='LANDSAT/COMPOSITES/C02/T1_L2_ANNUAL_NDVI';unit='index';period=f'{reference.year-1}; comparison {reference.year-3}'
    elif name.startswith('forest_loss'):source='UMD/hansen/global_forest_change_2025_v1_13';unit='%';period=f'{reference.year-5} through {reference.year-1}';method='250 m radius forest-area ratio'
    elif name.startswith('merit_') or name=='topographic_wetness_index':source='MERIT/Hydro/v1_0_1';scale=90;period='v1.0.1';unit='km2' if 'area' in name else 'index' if 'wetness' in name else 'm'
    if name.startswith('aspect_'):unit='unitless'
    if name=='slope_deg':unit='degrees'
    if 'curvature' in name:unit='1/m';method='5 x 5 UTM quadratic window'
    days=int(name.split('_')[1][:-1]) if name.startswith(('rain_','runoff_')) else 7 if name=='soil_moisture_7d_m3m3' else None
    return {'unit':unit,'source':source,'sourceVersion':period,'samplingScaleMetres':scale,'method':method,
            'window':{'start':(reference-timedelta(days=days)).isoformat()+'T00:00:00Z','endExclusive':reference.isoformat()+'T00:00:00Z'} if days else {'referencePeriod':period}}


def enrichment_step(project=None):
    # Missing configuration is not a source failure and must not consume retries.
    if not project or not DATABASE.exists(): return False
    now=datetime.now(UTC); stale=(now-timedelta(hours=2)).isoformat(); retry=(now-timedelta(hours=6)).isoformat()
    with closing(connect()) as connection,connection:
        connection.execute('BEGIN IMMEDIATE')
        for record_id,raw in connection.execute("SELECT id,payload FROM enrichment WHERE status='source unavailable'").fetchall():
            previous=json.loads(raw)
            if previous.get('lastError')=='EARTH_ENGINE_PROJECT is not configured for enrichment':
                previous.pop('lastError',None)
                connection.execute("UPDATE enrichment SET status='queued',attempts=0,payload=?,updated_at=? WHERE id=?",
                                   (json.dumps(previous),now.isoformat(),record_id))
        job=connection.execute("SELECT id,cache_key,payload,attempts FROM enrichment WHERE attempts<3 AND (status='queued' OR (status='extracting' AND updated_at<?) OR (status IN ('partial','failed','source unavailable') AND updated_at<?)) LIMIT 1",(stale,retry)).fetchone()
        if not job:return False
        record_id,key,raw,attempts=job
        connection.execute("UPDATE enrichment SET status='extracting',attempts=attempts+1,updated_at=? WHERE id=?",(now.isoformat(),record_id))
    payload=json.loads(raw)
    try:
        if not project: raise RuntimeError('EARTH_ENGINE_PROJECT is not configured for enrichment')
        payload=extract_incident_environment(payload,project)
        status='complete' if not payload['missingFeatures'] else 'partial'
    except Exception as error:
        payload['lastError']=str(error)[:300];status='source unavailable' if not project else 'failed'
    with closing(connect()) as connection,connection:
        connection.execute('UPDATE enrichment SET payload=?,status=?,updated_at=? WHERE id=? AND cache_key=?',
            (json.dumps(payload,allow_nan=False),status,datetime.now(UTC).isoformat(),record_id,key))
    return True


async def enrichment_schedule():
    import asyncio
    while True:
        try: await asyncio.to_thread(enrichment_step,os.getenv('EARTH_ENGINE_PROJECT'))
        except Exception: logging.getLogger(__name__).exception('Incident enrichment worker failed')
        await asyncio.sleep(60)


def export_private_incidents():
    """Logical SQLite snapshot for the existing authenticated, chunked storage."""
    from collect_landslides import write_atomic
    payload={'collection':collection_snapshot(),'reviews':[],'enrichment':[],'cloud_leads':[],'decisions':[],'review_history':[]}
    if DATABASE.exists():
        with closing(connect()) as connection,connection:
            connection.execute('BEGIN')
            for table in ('reviews','enrichment','cloud_leads','decisions','review_history'):
                cursor=connection.execute('SELECT * FROM '+table)
                fields=[column[0] for column in cursor.description]
                payload[table]=[dict(zip(fields,row)) for row in cursor]
    path=COLLECTION.with_name('incident_state.json');path.parent.mkdir(parents=True,exist_ok=True)
    write_atomic(path,lambda stream:json.dump(payload,stream,ensure_ascii=False))
    return path


def merge_private_incidents(payload):
    """Add remote records without replacing local reviewed evidence or coordinates."""
    from collect_landslides import write_atomic,candidates,FOREIGN
    if COLLECTION.with_name('collection.lock').exists(): raise ValueError('Incident collection active; defer synchronization')
    with closing(connect()) as connection,connection:
        for row in payload.get('reviews',[]):
            Review.model_validate_json(row['payload'])
            previous=connection.execute('SELECT payload FROM reviews WHERE id=?',(row['id'],)).fetchone()
            if previous and json.loads(previous[0])!=json.loads(row['payload']):
                raise ValueError('Conflicting reviewed incident requires manual reconciliation: '+row['id'])
            connection.execute('INSERT OR IGNORE INTO reviews(id,payload,lead_snapshot,approved_at) VALUES(?,?,?,?)',
                               tuple(row.get(k) for k in ('id','payload','lead_snapshot','approved_at')))
        for row in payload.get('enrichment',[]):
            connection.execute('INSERT INTO enrichment VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET cache_key=excluded.cache_key,status=excluded.status,payload=excluded.payload,attempts=excluded.attempts,updated_at=excluded.updated_at WHERE excluded.updated_at>enrichment.updated_at',
                               tuple(row[k] for k in ('id','cache_key','status','payload','attempts','updated_at')))
        for row in payload.get('cloud_leads',[]):
            connection.execute('INSERT OR IGNORE INTO cloud_leads VALUES(?,?)',(row['id'],row['payload']))
        for row in payload.get('decisions',[]):
            connection.execute('INSERT OR IGNORE INTO decisions VALUES(?,?,?,?)',tuple(row[k] for k in ('id','status','notes','updated_at')))
        for row in payload.get('review_history',[]):
            if not connection.execute('SELECT 1 FROM review_history WHERE id=? AND payload=? AND changed_at=?',(row['id'],row['payload'],row['changed_at'])).fetchone():
                connection.execute('INSERT INTO review_history(id,payload,changed_at) VALUES(?,?,?)',(row['id'],row['payload'],row['changed_at']))
    local=collection_snapshot();remote=payload.get('collection',{})
    merged={**remote,**local}
    for key in ('articles','queue','processed_urls','search_windows','article_failures'):
        merged[key]={**remote.get(key,{}),**local.get(key,{})}
    # Preserve stable event identities, including original local overrides.
    events={r['id']:r for r in remote.get('events',[])};events.update({r['id']:r for r in local.get('events',[])})
    merged['events']=list(events.values())
    COLLECTION.parent.mkdir(parents=True,exist_ok=True)
    write_atomic(COLLECTION,lambda stream:json.dump(merged,stream,ensure_ascii=False))


@router.get('/api/incident-updates/{record_id}/assessment')
def incident_assessment(record_id: str):
    import os
    if os.getenv('LANDSLIDE_RESEARCH_PREVIEW') != '1':
        raise HTTPException(404,'Research preview disabled.')
    record=next((r for r in read_updates()[1] if r['id']==record_id),None)
    if record is None: raise HTTPException(404,'Reviewed incident not found.')
    availability=assessment_availability(record)
    if not availability['available']:
        return {'status':'unavailable','reason':availability['reason']}
    return match_assessment(record)


@router.get('/api/incident-assessments')
def incident_assessments():
    if os.getenv('LANDSLIDE_RESEARCH_PREVIEW')!='1':raise HTTPException(404,'Research preview disabled.')
    return {r['id']:match_assessment(r) for r in read_updates()[1]}


def authorize_reviewer(request):
    token=os.getenv('INCIDENT_REVIEW_TOKEN')
    if token or request.client is None or request.client.host not in {'127.0.0.1','::1'}:
        if not token or not hmac.compare_digest(request.headers.get('Authorization',''),'Bearer '+token):
            raise HTTPException(403,'Remote incident review requires authorised reviewer credentials.')


class EvidenceDecision(BaseModel):
    status:Literal['pending review','partially verified','duplicate','rejected','insufficient location information']
    notes:str=Field(min_length=1,max_length=2000)


@router.post('/api/incident-updates/{record_id}/retry-enrichment')
def retry_enrichment(record_id:str,request:Request):
    authorize_reviewer(request)
    with closing(connect()) as connection,connection:
        row=connection.execute('SELECT status FROM enrichment WHERE id=?',(record_id,)).fetchone()
        if not row:raise HTTPException(404,'Enrichment record not found')
        if row[0] in {'complete','extracting','awaiting verified coordinates/date'}:
            raise HTTPException(409,'Review precision or wait for the active job; complete results are cached')
        connection.execute("UPDATE enrichment SET status='queued',attempts=0,updated_at=? WHERE id=?",(datetime.now(UTC).isoformat(),record_id))
    return {'id':record_id,'status':'queued'}


@router.post('/api/incident-updates/{record_id}/decision')
def decide_evidence(record_id:str,decision:EvidenceDecision,request:Request):
    authorize_reviewer(request)
    if record_id not in available_leads(collection_snapshot()):raise HTTPException(404,'Incident not found')
    with closing(connect()) as connection,connection:
        if connection.execute('SELECT 1 FROM reviews WHERE id=?',(record_id,)).fetchone():
            raise HTTPException(409,'Approved evidence is preserved; use a reviewed correction.')
        connection.execute('INSERT INTO decisions VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status,notes=excluded.notes,updated_at=excluded.updated_at',
            (record_id,decision.status,decision.notes,datetime.now(UTC).isoformat()))
    return {'id':record_id,'status':decision.status}


@router.post("/api/incident-updates/{record_id}/review")
@router.put("/api/incident-updates/{record_id}/review")
def approve_review(record_id: str, review: Review, request: Request):
    authorize_reviewer(request)
    lead = available_leads(collection_snapshot()).get(record_id)
    if request.method=='PUT':
        with closing(connect()) as connection:
            saved=connection.execute('SELECT lead_snapshot FROM reviews WHERE id=?',(record_id,)).fetchone()
        if not saved:raise HTTPException(404,'Approved incident not found')
        if saved[0]:lead=json.loads(saved[0])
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
            if request.method=='PUT':
                previous=connection.execute('SELECT payload FROM reviews WHERE id=?',(record_id,)).fetchone()
                if not previous:raise HTTPException(404,'Approved incident not found')
                connection.execute('INSERT INTO review_history(id,payload,changed_at) VALUES(?,?,?)',(record_id,previous[0],datetime.now(UTC).isoformat()))
                connection.execute('UPDATE reviews SET payload=? WHERE id=?',(review.model_dump_json(),record_id))
            else:
                connection.execute(
                    "INSERT INTO reviews (id, payload, lead_snapshot, approved_at) VALUES (?, ?, ?, ?)",
                    (record_id, review.model_dump_json(), json.dumps(lead), datetime.now(UTC).isoformat())
                )
            queue_enrichment(record_id,review,connection)
    except sqlite3.IntegrityError as error:
        raise HTTPException(409, "This update is already in the New inventory.") from error
    return {"id": record_id}


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='Process the existing durable incident enrichment queue')
    parser.add_argument('--enrich',action='store_true')
    parser.add_argument('--limit',type=int,default=5)
    args=parser.parse_args()
    if args.enrich:
        count=0
        for _ in range(max(0,min(args.limit,20))):
            if not enrichment_step(os.getenv('EARTH_ENGINE_PROJECT')):break
            count+=1
        print(json.dumps({'processedJobs':count,'approvedRecords':len(read_updates()[1])}))
