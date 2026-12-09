"""Read-only dashboard API for the curated research inventory."""

import asyncio
import os
import csv
from contextlib import asynccontextmanager, suppress
import hashlib
import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from fastapi.responses import Response, JSONResponse
from model_evaluation import read_model_evaluation, read_model_comparison, read_paired_static_comparison, academic_status
from incident_updates import read_updates, router as incident_updates_router, enrichment_schedule, collection_snapshot
from national_api import router as national_api_router
from related_news import refresh_periodically, router as related_news_router
from collect_landslides import schedule_recent_collection
from environmental_ranges import router as range_router, schedule
from environmental_analytics import router as environmental_router

@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(refresh_periodically())
    cloud_task = None
    if os.getenv("CLOUD_REFRESH_URL"):
        from cloud_publication import follow_publications
        cloud_task = asyncio.create_task(follow_publications())
    environmental_task = asyncio.create_task(schedule())
    enrichment_task = asyncio.create_task(enrichment_schedule())
    incident_task = (asyncio.create_task(schedule_recent_collection())
                     if os.getenv('LANDSLIDE_LOCAL_INCIDENT_REFRESH') == '1' else None)
    try:
        yield
    finally:
        if incident_task is not None:
            incident_task.cancel()
            with suppress(asyncio.CancelledError):
                await incident_task
        enrichment_task.cancel()
        with suppress(asyncio.CancelledError):
            await enrichment_task
        if cloud_task is not None:
            cloud_task.cancel()
            with suppress(asyncio.CancelledError):
                await cloud_task
        environmental_task.cancel()
        with suppress(asyncio.CancelledError):
            await environmental_task
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Malaysia Landslide Dashboard", lifespan=lifespan)
app.include_router(incident_updates_router)
app.include_router(national_api_router)
app.include_router(related_news_router)
app.include_router(environmental_router)
app.include_router(range_router)


class ImpactRequest(BaseModel):
    incident_ids: list[str] = Field(min_length=1, max_length=20)


@app.get('/api/model-impact')
def model_impact_status():
    from model_evaluation import impact_status
    return impact_status()


@app.post('/api/model-impact')
def model_impact_compare(body: ImpactRequest, request: Request):
    from incident_updates import authorize_reviewer
    from model_evaluation import request_impact
    authorize_reviewer(request)
    try:
        return request_impact(body.incident_ids)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get('/api/environmental-maps/{filename}')
def environmental_map_file(filename: str, v: str | None = None):
    """Serve current restored public display rasters, independently of frontend builds."""
    from environmental_analytics import DISPLAY_LOCK
    with DISPLAY_LOCK:
        return read_environmental_map_file(filename,v)


def read_environmental_map_file(filename, v):
    folder=Path(__file__).resolve().parents[1]/'frontend/public/data'
    registry_path=folder/'environmental-map-dates.json'
    if not registry_path.exists():raise HTTPException(404,'No validated environmental rasters')
    registry=json.loads(registry_path.read_text())
    if filename=='environmental-map-dates.json':
        # Add content versions for older validated releases without rewriting their evidence.
        for factor,days in registry.items():
            for day,meta in days.items():
                paths={part:folder/f'{factor}-{day}-{part}.png' for part in ('west','east')}
                if not all(p.exists() for p in paths.values()):raise HTTPException(503,'Incomplete raster release')
                hashes={part:hashlib.sha256(p.read_bytes()).hexdigest() for part,p in paths.items()}
                if meta.get('imageSha256',hashes)!=hashes:raise HTTPException(503,'Raster release is being synchronized')
                meta['version']=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
        return JSONResponse(registry,headers={'Cache-Control':'no-store'})
    match=re.fullmatch(r'(rainfall|moisture|runoff)-(\d{4}-\d{2}-\d{2})-(west|east)\.png',filename)
    if not match:raise HTTPException(404,'Not a public environmental artifact')
    factor,day,part=match.groups()
    if day not in registry.get(factor,{}):raise HTTPException(404,'Unpublished raster date')
    path=folder/filename
    if not path.exists():raise HTTPException(404,'Missing raster')
    meta=registry[factor][day]
    if meta.get('imageSha256',{}).get(part) not in (None,hashlib.sha256(path.read_bytes()).hexdigest()):
        raise HTTPException(503,'Raster release is being synchronized')
    if v:
        hashes={part:hashlib.sha256((folder/f'{factor}-{day}-{part}.png').read_bytes()).hexdigest() for part in ('west','east')}
        version=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
        if v!=version:raise HTTPException(409,'Raster version changed')
    return Response(path.read_bytes(),media_type='image/png',headers={'Cache-Control':'public, max-age=31536000, immutable' if v else 'no-cache'})
INVENTORY = (
    Path(__file__).resolve().parents[2]
    / "data/processed/inventory/event_candidates.csv"
)
REQUIRED_COLUMNS = {
    "event_candidate_id", "source_record_uid", "source", "event_date",
    "date_precision", "original_date_value", "state_raw", "district_raw", "location_raw",
    "latitude_candidate", "longitude_candidate", "malaysia_polygon_status",
    "coordinate_usable_for_preliminary_spatial_review", "curation_status",
    "coordinate_status", "is_verified_unique_event", "model_use_status",
}
PILOT_GRID = Path(__file__).resolve().with_name("pilot_data") / "static_grid.geojson"


def pilot_cell_count():
    try:
        grid = json.loads(PILOT_GRID.read_text(encoding="utf-8"))
        if grid["type"] == "FeatureCollection" and isinstance(grid["features"], list):
            return len(grid["features"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def pilot_feature_coverage(cell_count):
    try:
        coverage = json.loads(PILOT_GRID.with_name("static_feature_coverage.json").read_text(encoding="utf-8"))
        if (isinstance(cell_count, int) and coverage["cells"] == cell_count
                and coverage["grid_sha256"] == hashlib.sha256(PILOT_GRID.read_bytes()).hexdigest()):
            complete = coverage["complete_cells"]
            if isinstance(complete, int) and 0 <= complete <= cell_count:
                return {"completeCells": complete}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def inventory_record(row):
    if any(row[column] is None for column in REQUIRED_COLUMNS):
        raise ValueError("Incomplete inventory row")
    coordinates = None
    if (
        row["coordinate_usable_for_preliminary_spatial_review"] == "True"
        and row["malaysia_polygon_status"] == "inside_or_on_boundary"
    ):
        try:
            lng = float(row["longitude_candidate"])
            lat = float(row["latitude_candidate"])
            if -180 <= lng <= 180 and -90 <= lat <= 90:
                coordinates = [lng, lat]
        except (ValueError, TypeError):
            pass

    return {
        "id": row["event_candidate_id"],
        "title": row["location_raw"] or row["district_raw"] or row["event_candidate_id"],
        "locality": row["location_raw"] or "Unknown locality",
        "state": row["state_raw"] or "Unknown state",
        "district": row["district_raw"] or "Unknown district",
        "reportedAt": None,
        "occurredAt": row["event_date"] or None,
        "kind": "historical",
        "precision": "Candidate point" if coordinates else "No displayable candidate point",
        "coordinates": coordinates,
        "locator": coordinates,
        "description": "Historical landslide inventory candidate.",
        "impacts": "Unavailable in the curated inventory",
        "evidence": [],
        "demo": False,
        "inventory": {
            "source": row["source"],
            "sourceRecordId": row["source_record_uid"],
            "datePrecision": row["date_precision"],
            "originalDateValue": row["original_date_value"] or None,
            "curationStatus": row["curation_status"],
            "coordinateStatus": row["coordinate_status"],
            "verifiedUniqueEvent": row["is_verified_unique_event"] == "True",
            "modelUseStatus": row["model_use_status"],
        },
    }


@app.get("/health")
def health():
    return {"status": "ok", "incidentApi": True,
            "researchPreviewAccess": os.getenv('LANDSLIDE_RESEARCH_PREVIEW') == '1',
            "incidentEnrichmentConfigured": bool(os.getenv('EARTH_ENGINE_PROJECT'))}


@app.get("/api/static-assessment")
def static_assessment():
    try:
        assessment = json.loads(PILOT_GRID.with_name("static_assessment.geojson").read_text(encoding="utf-8"))
        metadata = assessment["assessment"]
        for filename, field in (("static_grid.geojson", "gridSha256"), ("static_features.csv", "featureTableSha256")):
            if hashlib.sha256(PILOT_GRID.with_name(filename).read_bytes()).hexdigest() != metadata[field]:
                raise ValueError("Assessment inputs changed.")
        model = PILOT_GRID.parent.parent / "model_data/static_linear_svm.joblib"
        if hashlib.sha256(model.read_bytes()).hexdigest() != metadata["modelSha256"]:
            raise ValueError("Assessment model changed.")
        return assessment
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(404, "No current static pilot assessment is available.") from error


@app.get("/api/incidents")
def incident_records():
    from environmental_analytics import OUTPUT as observations_path
    from national_api import ROOT as national_root, MODEL as static_model, TEMPORAL_ROOT
    try:
        with INVENTORY.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, strict=True)
            if not REQUIRED_COLUMNS.issubset(reader.fieldnames or []):
                raise ValueError("Missing inventory columns")
            incidents = [inventory_record(row) for row in reader]
        ids = {incident["id"] for incident in incidents}
        if not incidents or None in ids or "" in ids or len(ids) != len(incidents):
            raise ValueError("Missing or duplicate inventory IDs")
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        raise HTTPException(503, "Curated inventory is unavailable.") from error

    pending_updates, new_inventory, collection_updated_at = read_updates()
    snapshot = collection_snapshot()
    return {
        "incidents": incidents + new_inventory,
        "featureAvailability": {
            "staticSusceptibility": static_model.is_file() and (national_root/'2023-01-01-10000/coverage.json').is_file(),
            "temporalResearch": any(TEMPORAL_ROOT.glob('????-??-??-10000/coverage.json')),
            "researchPreviewAccess": os.getenv('LANDSLIDE_RESEARCH_PREVIEW')=='1',
            "incidentEnrichmentConfigured": bool(os.getenv('EARTH_ENGINE_PROJECT')),
            "environmentalObservations": observations_path.is_file(),
            "incidentCollection": bool(snapshot.get('updated_at') or snapshot.get('articles')),
        },
        "collectionSummary": {**snapshot.get('counts',{}),
            'historicalCandidates':len(incidents),'pendingReview':len(pending_updates),
            'approvedIncidents':len(new_inventory),
            'backfill':snapshot.get('backfill'),
            'lastSuccessfulRefresh':snapshot.get('last_successful_refresh'),
            'range':snapshot.get('collection_range'),
            'completeEnrichment':sum(r.get('enrichment',{}).get('status')=='complete' for r in new_inventory),
            'partialOrFailedEnrichment':sum(r.get('enrichment',{}).get('status') in {'partial','failed','source unavailable'} for r in new_inventory)},
        "pendingUpdates": pending_updates,
        "collectionUpdatedAt": collection_updated_at,
    }


@app.get("/api/dashboard")
def dashboard():
    pilot_cells = pilot_cell_count()
    from datetime import datetime, UTC
    from incident_updates import COLLECTION, DATABASE
    from environmental_analytics import OUTPUT, MAP_OUTPUT
    sources=[]
    for name,purpose,path in (
        ('Curated landslide inventory','Original historical candidates from JMG, COOLR and GFLD',INVENTORY),
        ('Collected incident evidence','Stored publisher reports; approval remains separate',COLLECTION),
        ('Incident review records','Approved additions and retained review history',DATABASE),
        ('Environmental observations','Cached weather observations; observation dates are shown in Environmental Analytics',OUTPUT),
        ('Environmental reference samples','Fixed reference-point measurements; source periods differ from export time',MAP_OUTPUT),
    ):
        available=path.is_file()
        sources.append({'name':name,'purpose':purpose,'status':'Available' if available else 'Not configured',
                        'updatedAt':datetime.fromtimestamp(path.stat().st_mtime,UTC).isoformat() if available else None,'url':None})
    return {
        **incident_records(),
        "pilotGridCellCount": pilot_cells,
        "pilotFeatureCoverage": pilot_feature_coverage(pilot_cells),
        "modelEvaluation": read_model_evaluation(),
        "modelComparison": read_model_comparison(),
        "pairedStaticComparison": read_paired_static_comparison(),
        "academicEvaluation": academic_status(),
        "sources": sources,
    }
