"""Serve only current, published assessment tiles and on-demand cell details."""

import hashlib
import json
import os
import re
from pathlib import Path
from functools import lru_cache

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/national-static")
BACKEND = Path(__file__).resolve().parent
ROOT = BACKEND / "national_data"
TEMPORAL_ROOT = BACKEND / "temporal_data"
MODEL = BACKEND / "model_data/static_linear_svm.joblib"
TILE_ID = re.compile(r"\d+_\d+")


@lru_cache(maxsize=1024)
def verified_research_tile(path, stamp, size, grid_path, grid_stamp, grid_size, day, model_hash):
    """Reuse provenance validation only while both immutable files are unchanged."""
    item = json.loads(Path(path).read_text(encoding='utf-8'))['assessment']
    if (item['assessmentDate'] != day or item['modelSha256'] != model_hash
            or item['gridSha256'] != hashlib.sha256(Path(grid_path).read_bytes()).hexdigest()):
        raise ValueError('Mismatched tile')
    return True


def locate(resolution, preview=False, assessment=None, *, _internal=False):
    if preview:
        if resolution != 10000 or (not _internal and os.getenv("LANDSLIDE_RESEARCH_PREVIEW") != "1"):
            raise HTTPException(404, "Research preview disabled.")
        try:
            candidate = BACKEND.parents[1] / "outputs/model_evaluation/modis_replacement_candidate"
            metadata = json.loads((candidate / "metadata.json").read_text(encoding="utf-8"))
            model_hash = hashlib.sha256((candidate / "temporal_linear_svm_candidate.joblib").read_bytes()).hexdigest()
            if model_hash != metadata["artifact_sha256"] or len(metadata["features"]) != 26:
                raise ValueError("Invalid candidate")
        except (OSError, ValueError, KeyError) as error:
            raise HTTPException(404, "Research coverage unavailable.") from error
        grid = ROOT / "2023-01-01-10000"
        expected = {t["id"] for t in json.loads((grid / "coverage.json").read_text())["tiles"]}
        windows = {**{f"imerg_{d}d": d * 48 for d in (1, 3, 7, 14, 30)},
                   "era5_moisture_7d": 7, "era5_runoff_7d": 7, "era5_runoff_30d": 30}
        for directory in sorted((BACKEND / "temporal_data").glob("????-??-??-10000"), reverse=True):
            day = directory.name[:10]
            if assessment and day != assessment:
                continue
            try:
                coverage = json.loads((directory / "coverage.json").read_text(encoding="utf-8"))
                if (coverage["publicationEnabled"] is not False or coverage["branch"] != "temporal_candidate"
                        or coverage["assessmentDate"] != day or coverage["modelSha256"] != model_hash
                        or coverage["featureOrder"] != metadata["features"] or coverage["plannedCells"] != 3827
                        or {t["id"] for t in coverage["tiles"] if t["processed"]} != expected
                        or any(coverage["sourceCounts"].get(k) != {"observed": v, "expected": v} for k,v in windows.items())):
                    continue
                for tile in expected:
                    path=directory/tile/'temporal_assessment.geojson'
                    grid_path=grid/tile/'static_grid.geojson'
                    stat, grid_stat=path.stat(),grid_path.stat()
                    verified_research_tile(str(path),stat.st_mtime_ns,stat.st_size,
                        str(grid_path),grid_stat.st_mtime_ns,grid_stat.st_size,day,model_hash)
                return directory, {**coverage, "scoredCells": coverage["supportedCells"]}
            except (OSError, ValueError, KeyError, TypeError):
                continue
        raise HTTPException(404, "No eligible research assessment.")
    if resolution not in {500, 10000}:
        raise HTTPException(404, "Assessment resolution unavailable.")
    directory = ROOT / f"2023-01-01-{resolution}"
    try:
        coverage = json.loads((directory / "coverage.json").read_text(encoding="utf-8"))
        if not MODEL.is_file() or coverage["modelVersion"] != hashlib.sha256(MODEL.read_bytes()).hexdigest()[:12]:
            raise ValueError("Stale assessment")
        return directory, coverage
    except (OSError, ValueError, KeyError) as error:
        raise HTTPException(404, "National assessment coverage unavailable.") from error


def load_tile(resolution, tile, preview=False, assessment=None):
    directory, coverage = locate(resolution, preview, assessment)
    if not TILE_ID.fullmatch(tile) or not any(item["id"] == tile and item["processed"] for item in coverage["tiles"]):
        raise HTTPException(404, "Assessment tile not processed.")
    root = directory / tile
    try:
        filename = "temporal_assessment.geojson" if preview else "static_assessment.geojson"
        data = json.loads((root / filename).read_text(encoding="utf-8"))
        meta = data["assessment"]
        if preview:
            if meta["assessmentDate"] != coverage["assessmentDate"] or meta["modelSha256"] != coverage["modelSha256"]:
                raise ValueError("Stale research assessment")
            return data
        if (meta["assessmentDate"] != coverage["assessmentDate"]
                or meta["modelVersion"] != coverage["modelVersion"]
                or meta["gridSha256"] != hashlib.sha256((root / "static_grid.geojson").read_bytes()).hexdigest()
                or meta["featureTableSha256"] != hashlib.sha256((root / "static_features.csv").read_bytes()).hexdigest()):
            raise ValueError("Stale assessment")
        return data
    except (OSError, ValueError, KeyError) as error:
        raise HTTPException(404, "Current assessment tile unavailable.") from error


@router.get("/research-assessments")
def research_assessments():
    # Discovery uses the same server-side permission and frozen-contract checks as tiles.
    latest=locate(10000,preview=True)[1]
    dates=[]
    for folder in sorted((BACKEND/'temporal_data').glob('????-??-??-10000'),reverse=True):
        try:
            coverage=locate(10000,preview=True,assessment=folder.name[:10])[1]
            dates.append(coverage['assessmentDate'])
        except HTTPException:
            continue
    return {'dates':dates,'latest':latest['assessmentDate']}


@router.get("/{resolution}/coverage")
def get_coverage(resolution: int, preview: bool = False, assessment: str | None = None):
    coverage = locate(resolution, preview, assessment)[1]
    if preview:
        path=BACKEND/'temporal_data/refresh.json'
        try:
            coverage={**coverage,'refresh':json.loads(path.read_text())}
        except (OSError, ValueError):
            coverage={**coverage,'refresh':{'state':'not-recorded'}}
        if not coverage['refresh'].get('lastSuccessfulGeneration'):
            latest=locate(10000,preview=True)[1]
            coverage['refresh']['lastSuccessfulGeneration']=latest.get('completedAt')
    return coverage


@router.get("/{resolution}/tiles/{tile}")
def get_tile(resolution: int, tile: str, preview: bool = False, assessment: str | None = None, model_version: str | None = None):
    result = load_tile(resolution, tile, preview, assessment)
    if model_version and result['assessment']['modelVersion'] != model_version:
        raise HTTPException(409, 'Assessment model version changed.')
    for feature in result["features"]:
        props = feature["properties"]
        feature["properties"] = {key: props[key] for key in ("cellId", "score", "category")}
        feature["properties"]["tileId"] = tile
    return result


@router.get("/{resolution}/tiles/{tile}/cells/{cell}")
def get_cell(resolution: int, tile: str, cell: str, preview: bool = False, assessment: str | None = None, model_version: str | None = None):
    result = load_tile(resolution, tile, preview, assessment)
    if model_version and result['assessment']['modelVersion'] != model_version:
        raise HTTPException(409, 'Assessment model version changed.')
    feature = next((item for item in result["features"] if item["id"] == cell), None)
    if feature is None:
        raise HTTPException(404, "Cell absent from this assessment tile.")
    return feature
