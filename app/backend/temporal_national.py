"""Build a dated national feature table for the frozen 26-feature candidate.

This is the single historical/current national extraction path. It writes local
validation outputs only and never publishes or replaces the active model.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from contextlib import contextmanager
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
import joblib
import numpy as np
import pandas as pd

from export_susceptibility import CATEGORY, FEATURES, development_rows, digest

BACKEND = Path(__file__).resolve().parent
ROOT = BACKEND.parents[1]
STATIC_ROOT = BACKEND / "national_data"
TEMPORAL_ROOT = BACKEND / "temporal_data"
STATIC_REFERENCE = date(2023, 1, 1)
NODATA = -999999.0
CANDIDATE_FEATURES = [name for name in FEATURES["temporal"] if name != CATEGORY]
DATED = ["ndvi_pre_event", "ndvi_change_2y", "forest_loss_5y_250m_pct",
         "rain_1d_mm", "rain_3d_mm", "rain_7d_mm", "rain_14d_mm", "rain_30d_mm",
         "soil_moisture_7d_m3m3", "runoff_7d_mm", "runoff_30d_mm"]

class SourceIncomplete(ValueError):
    """Expected source latency; not a configuration or processing failure."""


def validate_timestamps(actual, cutoff_ms, step, label):
    if sorted(actual) != list(range(cutoff_ms - 30 * 86400000, cutoff_ms, step)):
        raise SourceIncomplete(f"{label} 30-day window has missing, duplicate, or misaligned timestamps")


@contextmanager
def refresh_lock():
    TEMPORAL_ROOT.mkdir(parents=True, exist_ok=True)
    path = TEMPORAL_ROOT / '.refresh.lock'
    # OS locks release on process exit, including crashes. The lock file may remain.
    with path.open('a+b') as stream:
        stream.seek(0)
        if not stream.read(1):
            stream.write(b'0'); stream.flush()
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def validate_assessment(directory, model_hash):
    """Reconcile every exported cell against its table and authoritative geometry."""
    coverage = json.loads((directory / 'coverage.json').read_text())
    static_directory, static_coverage, grid = static_cells(10000)
    table = pd.read_csv(directory / 'temporal_features.csv').set_index('cell_id')
    if len(table) != 3827 or not table.index.is_unique or set(table.index) != set(grid.cell_id):
        raise ValueError('Assessment table does not match the frozen grid')
    numeric=table[CANDIDATE_FEATURES].apply(pd.to_numeric,errors='coerce')
    complete=np.isfinite(numeric).all(axis=1)
    from validate_modis_replacement import CANDIDATE, verify
    verify()
    model, _ = load_candidate(CANDIDATE)
    if os.getenv('LANDSLIDE_SUPPORT_REFERENCE'):
        reference=json.loads(Path(os.environ['LANDSLIDE_SUPPORT_REFERENCE']).read_text())
    else:
        development=development_rows('temporal')[CANDIDATE_FEATURES]
        reference={'minimum':development.min().to_dict(),'maximum':development.max().to_dict()}
    severe=pd.Series(False,index=table.index)
    severe.loc[complete]=np.max(np.abs(model.named_steps['prep'].transform(numeric.loc[complete])),axis=1)>5
    for name in CANDIDATE_FEATURES:
        severe |= numeric[name].lt(reference['minimum'][name]) | numeric[name].gt(reference['maximum'][name])
    expected_status=np.where(~complete,'incomplete',np.where(severe,'severe_ood','supported'))
    if not np.array_equal(expected_status,table.support_status.to_numpy()):
        raise ValueError('Support labels differ from the frozen development policy')
    np.testing.assert_allclose(table.loc[complete,'score'],model.decision_function(numeric.loc[complete]),atol=1e-9,rtol=0)
    if (coverage['modelSha256'] != model_hash or coverage['modelVersion'] != model_hash[:12]
            or coverage['featureOrder'] != CANDIDATE_FEATURES
            or coverage['featureSignature'] != feature_signature()
            or coverage['publicationEnabled'] is not False):
        raise ValueError('Assessment model contract mismatch')
    expected_tiles = {t['id'] for t in static_coverage['tiles']}
    if len(coverage['tiles']) != len(expected_tiles) or {t['id'] for t in coverage['tiles'] if t['processed']} != expected_tiles:
        raise ValueError('Assessment tile inventory mismatch')
    seen, counts = set(), Counter()
    for tile in coverage['tiles']:
        tile_id = tile['id']
        data = json.loads((directory / tile_id / 'temporal_assessment.geojson').read_text())
        grid_path = static_directory / tile_id / 'static_grid.geojson'
        geometries = {f['id']: f['geometry'] for f in json.loads(grid_path.read_text())['features']}
        meta = data['assessment']
        if (meta['modelSha256'] != model_hash or meta['modelVersion'] != model_hash[:12]
                or meta['assessmentDate'] != coverage['assessmentDate']
                or meta['featureSignature'] != feature_signature() or meta['gridSha256'] != digest(grid_path)):
            raise ValueError('Assessment tile provenance mismatch')
        tile_counts = Counter()
        for feature in data['features']:
            cell_id, props = feature['id'], feature['properties']
            if cell_id in seen or feature['geometry'] != geometries.get(cell_id):
                raise ValueError('Duplicate cell or altered geometry')
            seen.add(cell_id)
            row = table.loc[cell_id]
            if props['cellId'] != cell_id or props['tileId'] != tile_id or row.tile_id != tile_id:
                raise ValueError('Cell identity mismatch')
            values = np.array([props['environment'][n] if props['environment'][n] is not None else np.nan for n in CANDIDATE_FEATURES])
            expected = row[CANDIDATE_FEATURES].to_numpy(dtype=float)
            expected[~np.isfinite(expected)] = np.nan
            np.testing.assert_allclose(values, expected, atol=1e-10, rtol=1e-12, equal_nan=True)
            status = props['supportStatus']
            if status not in {'supported','severe_ood','incomplete'} or status != row.support_status:
                raise ValueError('Cell support mismatch')
            if (status == 'incomplete') != (not np.isfinite(values).all()):
                raise ValueError('Completeness mismatch')
            if status == 'supported':
                score = props['score']
                if score is None or not np.isfinite(score) or not np.isclose(score, row.score, atol=1e-10, rtol=1e-12):
                    raise ValueError('Accepted score mismatch')
                if props['category'] != ('Lower' if score < -.1 else 'Higher' if score > .1 else 'Moderate'):
                    raise ValueError('Category mismatch')
            elif props['score'] is not None or props['category'] is not None:
                raise ValueError('Unsupported score exposed')
            tile_counts[status] += 1
        if len(data['features']) != len(geometries):
            raise ValueError('Missing tile cells')
        for status, field in [('supported','supportedCells'),('severe_ood','severeOODCells'),('incomplete','incompleteCells')]:
            if meta[field] != tile_counts[status]:
                raise ValueError('Tile count mismatch')
        if tile['scored'] != tile_counts['supported']:
            raise ValueError('Tile coverage count mismatch')
        counts.update(tile_counts)
    if seen != set(table.index):
        raise ValueError('Missing exported cells')
    expected_counts = {'plannedCells':3827, 'totalCells':3827, 'supportedCells':counts['supported'],
        'scoredCells':counts['supported'], 'severeOODCells':counts['severe_ood'],
        'incompleteCells':counts['incomplete'], 'completeCells':counts['supported']+counts['severe_ood'],
        'notAssessedCells':3827-counts['supported']}
    if any(coverage[k] != v for k,v in expected_counts.items()):
        raise ValueError('National count mismatch')
    return coverage

def atomic_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as stream:
        json.dump(payload, stream, separators=(",", ":"), allow_nan=False)
        temporary = Path(stream.name)
    temporary.replace(path)

def feature_signature():
    return hashlib.sha256("|".join(CANDIDATE_FEATURES).encode()).hexdigest()[:16]

def _annual_ndvi(collection, year):
    return collection.filterDate(f"{year}-01-01", f"{year + 1}-01-01").select("NDVI").mosaic()

def source_stack(reference, project):
    """Return dated point bands, forest-area bands, counts, and provenance."""
    import ee
    ee.Initialize(project=project)
    end = ee.Date(reference.isoformat())
    imerg = ee.ImageCollection("NASA/GPM_L3/IMERG_V07").select("precipitation")
    era5 = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR")
    cutoff_ms = int(datetime.combine(reference, datetime.min.time(), tzinfo=UTC).timestamp() * 1000)
    for collection, step, label in ((imerg, 1800000, "IMERG"), (era5, 86400000, "ERA5-Land")):
        start_ms = cutoff_ms - 30 * 86400000
        actual_slots = collection.filterDate(end.advance(-30, "day"), end).aggregate_array("system:time_start").getInfo()
        validate_timestamps(actual_slots, cutoff_ms, step, label)
    counts, bands = {}, []
    for days in (1, 3, 7, 14, 30):
        collection = imerg.filterDate(end.advance(-days, "day"), end)
        observed, expected = int(collection.size().getInfo()), days * 48
        counts[f"imerg_{days}d"] = {"observed": observed, "expected": expected}
        if observed != expected:
            raise SourceIncomplete(f"IMERG {days}-day window has {observed}/{expected} half-hourly observations")
        bands.append(collection.sum().multiply(0.5).rename(f"rain_{days}d_mm"))
    moisture = era5.filterDate(end.advance(-7, "day"), end).select("volumetric_soil_water_layer_1")
    observed = int(moisture.size().getInfo())
    counts["era5_moisture_7d"] = {"observed": observed, "expected": 7}
    if observed != 7:
        raise SourceIncomplete(f"ERA5 moisture window has {observed}/7 daily observations")
    bands.append(moisture.mean().rename("soil_moisture_7d_m3m3"))
    for days in (7, 30):
        collection = era5.filterDate(end.advance(-days, "day"), end).select("surface_runoff_sum")
        observed = int(collection.size().getInfo())
        counts[f"era5_runoff_{days}d"] = {"observed": observed, "expected": days}
        if observed != days:
            raise SourceIncomplete(f"ERA5 runoff {days}-day window has {observed}/{days} daily observations")
        bands.append(collection.sum().multiply(1000).rename(f"runoff_{days}d_mm"))

    ndvi = ee.ImageCollection("LANDSAT/COMPOSITES/C02/T1_L2_ANNUAL_NDVI")
    current_year, comparison_year = reference.year - 1, reference.year - 3
    for year in (current_year, comparison_year):
        count = int(ndvi.filterDate(f"{year}-01-01", f"{year + 1}-01-01").size().getInfo())
        counts[f"landsat_annual_ndvi_{year}"] = {"observed": count, "expected": 1}
        if count != 1:
            raise SourceIncomplete(f"Landsat annual NDVI {year} has {count}/1 complete composites")
    current = _annual_ndvi(ndvi, current_year)
    bands.extend([current.rename("ndvi_pre_event"),
                  current.subtract(_annual_ndvi(ndvi, comparison_year)).rename("ndvi_change_2y")])

    if reference.year > 2026:
        raise ValueError("Hansen 2025 does not support the required preceding-year forest-loss window")
    hansen = ee.Image("UMD/hansen/global_forest_change_2025_v1_13")
    baseline = hansen.select("treecover2000").gte(30)
    loss = baseline.And(hansen.select("lossyear").gte(reference.year - 2005)).And(
        hansen.select("lossyear").lte(reference.year - 2001))
    forest_areas = loss.multiply(ee.Image.pixelArea()).rename("lost_area").addBands(
        baseline.multiply(ee.Image.pixelArea()).rename("forest_area"))
    provenance = {
        "assessment_date": reference.isoformat(), "observation_end_exclusive": reference.isoformat(),
        "imerg_window_start": (reference - timedelta(days=30)).isoformat(),
        "era5_window_start": (reference - timedelta(days=30)).isoformat(),
        "ndvi_source_year": current_year, "ndvi_comparison_year": comparison_year,
        "forest_loss_years": [reference.year - 5, reference.year - 1],
        "sources": {"rainfall": "NASA/GPM_L3/IMERG_V07", "soil_moisture_runoff": "ECMWF/ERA5_LAND/DAILY_AGGR",
                    "ndvi": "LANDSAT/COMPOSITES/C02/T1_L2_ANNUAL_NDVI",
                    "forest_loss": "UMD/hansen/global_forest_change_2025_v1_13"},
    }
    vegetation = ee.Image.cat(bands[-2:]).unmask(NODATA)
    meteorology = ee.Image.cat(bands[:-2]).unmask(NODATA)
    return meteorology, vegetation, forest_areas, counts, provenance

def static_cells(resolution):
    directory = STATIC_ROOT / f"{STATIC_REFERENCE.isoformat()}-{resolution}"
    coverage = json.loads((directory / "coverage.json").read_text(encoding="utf-8"))
    if coverage["plannedCells"] != 3827:
        raise ValueError("Static reference grid does not contain the approved 3,827 cells")
    frames = []
    for tile in coverage["tiles"]:
        table = pd.read_csv(directory / tile["id"] / "static_features.csv", dtype={"cell_id": str})
        table["tile_id"] = tile["id"]
        frames.append(table)
    cells = pd.concat(frames, ignore_index=True)
    if len(cells) != 3827 or cells.cell_id.duplicated().any():
        raise ValueError("National static reference is incomplete or duplicated")
    return directory, coverage, cells

def extract_dated(cells, meteorology, vegetation, forest_areas, batch_size=300, annual=None):
    import ee
    rows = []
    for offset in range(0, len(cells), batch_size):
        batch = cells.iloc[offset:offset + batch_size]
        points = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([float(r.longitude), float(r.latitude)]),
                                                   {"cell_id": r.cell_id}) for r in batch.itertuples()])
        point_result = meteorology.reduceRegions(collection=points, reducer=ee.Reducer.first(), scale=11132, tileScale=4).getInfo()["features"]
        mapped = {item["properties"]["cell_id"]: {name: item["properties"].get(name) for name in DATED}
                  for item in point_result}
        if annual is not None:
            for cell_id in mapped:
                mapped[cell_id].update(annual.loc[cell_id].to_dict())
            rows.extend({"cell_id": cell_id, **values} for cell_id, values in mapped.items())
            continue
        vegetation_result = vegetation.sampleRegions(
            collection=points, properties=["cell_id"], scale=30, tileScale=4, geometries=False
        ).getInfo()["features"]
        for item in vegetation_result:
            props, cell_id = item["properties"], item["properties"]["cell_id"]
            mapped[cell_id]["ndvi_pre_event"] = props.get("ndvi_pre_event")
            mapped[cell_id]["ndvi_change_2y"] = props.get("ndvi_change_2y")
        buffers = points.map(lambda feature: ee.Feature(feature).buffer(250))
        forest_result = forest_areas.reduceRegions(collection=buffers, reducer=ee.Reducer.sum(), scale=30, tileScale=4).getInfo()["features"]
        for item in forest_result:
            props, cell_id = item["properties"], item["properties"]["cell_id"]
            denominator, numerator = props.get("forest_area"), props.get("lost_area")
            mapped[cell_id]["forest_loss_5y_250m_pct"] = (100 * float(numerator) / float(denominator)
                if denominator and numerator is not None else None)
        rows.extend({"cell_id": cell_id, **values} for cell_id, values in mapped.items())
    result = pd.DataFrame(rows)
    if len(result) != len(cells) or result.cell_id.duplicated().any() or set(result.cell_id) != set(cells.cell_id):
        raise ValueError("Earth Engine did not return one unique dated sample per national cell")
    for name in DATED:
        values = pd.to_numeric(result[name], errors="coerce")
        result[name] = values.where(np.isfinite(values) & values.ne(NODATA))
    return result

def load_candidate(path):
    metadata_path = path.with_name("metadata.json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata["features"] != CANDIDATE_FEATURES or metadata["C"] != 1.0 or metadata["threshold"] != 0.0:
        raise ValueError("Candidate metadata does not match the frozen 26-feature contract")
    if metadata["artifact_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError("Candidate artifact hash differs from its metadata")
    model = joblib.load(path)
    if list(model.feature_names_in_) != CANDIDATE_FEATURES:
        raise ValueError("Saved candidate feature order differs from the frozen contract")
    return model, metadata

def build(reference, project, resolution=10000, candidate_artifact=None, reuse_dated=None,
          output_directory=None, checked_sources=None, annual_directory=None):
    if candidate_artifact is None:
        raise ValueError("A validated 26-feature candidate artifact is required")
    model, metadata = load_candidate(Path(candidate_artifact))
    static_directory, static_coverage, cells = static_cells(resolution)
    if reuse_dated:
        prior_path = Path(reuse_dated)
        prior = pd.read_csv(prior_path, dtype={"cell_id": str})
        if len(prior) != 3827 or prior.cell_id.nunique() != 3827:
            raise ValueError("Reused dated table is not the complete frozen national grid")
        prior_coverage = json.loads((prior_path.parent / "coverage.json").read_text(encoding="utf-8"))
        if prior_coverage["assessmentDate"] != reference.isoformat():
            raise ValueError("Reused dated table has a different assessment date")
        dated = prior[["cell_id", *DATED]].copy()
        counts = prior_coverage["sourceCounts"]
        provenance = prior_coverage.get("sourceProvenance", {
            "assessment_date": reference.isoformat(),
            "observation_end_exclusive": reference.isoformat(),
            "imerg_window_start": (reference - timedelta(days=30)).isoformat(),
            "era5_window_start": (reference - timedelta(days=30)).isoformat(),
            "ndvi_source_year": reference.year - 1,
            "ndvi_comparison_year": reference.year - 3,
            "forest_loss_years": [reference.year - 5, reference.year - 1],
            "reuse_note": "provenance reconstructed from the validated dated feature definitions; values reused without extraction",
        })
    else:
        meteorology, vegetation, forest_areas, counts, provenance = checked_sources or source_stack(reference, project)
        annual = None
        if annual_directory is not None:
            prior = validate_assessment(annual_directory, metadata['artifact_sha256'])
            if date.fromisoformat(prior['assessmentDate']).year == reference.year:
                prior_provenance = prior['sourceProvenance']
                keys = ('ndvi_source_year','ndvi_comparison_year','forest_loss_years','sources')
                if all(prior_provenance.get(k) == provenance.get(k) for k in keys):
                    annual = pd.read_csv(annual_directory/'temporal_features.csv').set_index('cell_id')[DATED[:3]]
                    provenance['annualReusedFrom'] = prior['assessmentDate']
                    provenance['annualFeatureTableSha256'] = digest(annual_directory/'temporal_features.csv')
        dated = extract_dated(cells, meteorology, vegetation, forest_areas, annual=annual)
    combined = cells.drop(columns=DATED, errors="ignore").merge(dated, on="cell_id", validate="one_to_one", how="left")
    predictors = combined[CANDIDATE_FEATURES].apply(pd.to_numeric, errors="coerce")
    scorable = np.isfinite(predictors).all(axis=1)
    combined["score"] = np.nan
    combined.loc[scorable, "score"] = model.decision_function(predictors.loc[scorable])
    reloaded = joblib.load(candidate_artifact)
    np.testing.assert_allclose(combined.loc[scorable, "score"], reloaded.decision_function(predictors.loc[scorable]), atol=1e-12, rtol=0)
    if os.getenv('LANDSLIDE_SUPPORT_REFERENCE'):
        from validate_modis_replacement import verify
        verify()
        support = json.loads(Path(os.environ['LANDSLIDE_SUPPORT_REFERENCE']).read_text())
        lower, upper = support['minimum'], support['maximum']
    else:
        training = development_rows("temporal")
        train_numeric = training[CANDIDATE_FEATURES].apply(pd.to_numeric, errors="coerce")
        lower, upper = train_numeric.min().to_dict(), train_numeric.max().to_dict()
    outside = {name: int(((predictors[name] < lower[name]) |
                          (predictors[name] > upper[name])).sum()) for name in CANDIDATE_FEATURES}
    transformed = model.named_steps["prep"].transform(predictors.loc[scorable])
    ood = pd.Series(False, index=combined.index)
    ood.loc[scorable] = (np.max(np.abs(transformed), axis=1) > 5)
    for name in CANDIDATE_FEATURES:
        ood |= (predictors[name] < lower[name]) | (predictors[name] > upper[name])
    ood &= scorable
    combined["ood_warning"] = ood
    combined["support_status"] = np.where(~scorable, "incomplete", np.where(ood, "severe_ood", "supported"))
    output = output_directory or TEMPORAL_ROOT / f"{reference.isoformat()}-{resolution}"
    for tile in static_coverage["tiles"]:
        tile_id = tile["id"]
        grid_path = static_directory / tile_id / "static_grid.geojson"
        grid = json.loads(grid_path.read_text(encoding="utf-8"))
        selected = combined.loc[combined.tile_id.eq(tile_id)].set_index("cell_id")
        features = []
        for cell in grid["features"]:
            row = selected.loc[cell["id"]]
            environment = {name: (None if not np.isfinite(row[name]) else float(row[name])) for name in CANDIDATE_FEATURES}
            score = float(row.score) if row.support_status == "supported" else None
            features.append({**cell, "properties": {"cellId": cell["id"], "tileId": tile_id, "score": score,
                "category": None if score is None else ("Lower" if score < -0.1 else "Higher" if score > 0.1 else "Moderate"),
                "supportStatus": row.support_status,
                "oodWarning": bool(row.ood_warning), "missing": [k for k, v in environment.items() if v is None],
                "environment": environment}})
        supported = sum(f["properties"]["supportStatus"] == "supported" for f in features)
        severe = sum(f["properties"]["supportStatus"] == "severe_ood" for f in features)
        atomic_json(output / tile_id / "temporal_assessment.geojson", {"type": "FeatureCollection", "features": features,
            "assessment": {"assessmentDate": reference.isoformat(), "branch": "temporal_candidate",
                "model": "Balanced linear SVM", "modelVersion": metadata["artifact_sha256"][:12],
                "modelSha256": metadata["artifact_sha256"], "selectedC": 1.0, "threshold": 0.0,
                "scoreType": "decision_function margin, not a probability", "featureSignature": feature_signature(),
                "gridSha256": digest(grid_path), "scoredCells": supported, "supportedCells": supported,
                "completeCells": supported + severe, "severeOODCells": severe,
                "incompleteCells": len(features) - supported - severe, "notAssessedCells": len(features) - supported,
                "totalCells": len(features)}})
    scored = int(scorable.sum())
    coverage = {"assessmentDate": reference.isoformat(), "branch": "temporal_candidate", "publicationEnabled": False,
        "cellMetres": resolution, "plannedCells": len(combined), "totalCells": len(combined),
        "completeCells": scored, "scoredCells": scored - int(ood.sum()),
        "unscoredCells": len(combined)-scored + int(ood.sum()), "oodWarningCells": int(ood.sum()),
        "severeOODCells": int(ood.sum()), "incompleteCells": len(combined)-scored,
        "notAssessedCells": len(combined)-scored + int(ood.sum()),
        "supportedCells": int((scorable & ~ood).sum()),
        "modelVersion": metadata["artifact_sha256"][:12], "modelSha256": metadata["artifact_sha256"],
        "selectedC": 1.0, "threshold": 0.0, "featureSignature": feature_signature(),
        "featureOrder": CANDIDATE_FEATURES, "observedCellsByFeature": dict(Counter({n: int(combined[n].notna().sum()) for n in CANDIDATE_FEATURES})),
        "sourceCounts": counts, "sourceProvenance": provenance,
        "staticReferenceDate": STATIC_REFERENCE.isoformat(), "landCoverProduct": None,
        "qualityStatus": "local candidate validation; not published", "outsideDevelopmentRangeByFeature": outside,
        "scoreQuantiles": np.quantile(combined.loc[scorable, "score"], [0, .01, .5, .99, 1]).tolist(),
        "reloadParityTolerance": 1e-12,
        "tiles": [{"id": t["id"], "bounds": t["bounds"], "processed": True,
                   "scored": int((combined.tile_id.eq(t["id"]) & combined.support_status.eq("supported")).sum())}
                  for t in static_coverage["tiles"]]}
    atomic_json(output / "coverage.json", coverage)
    combined.to_csv(output / "temporal_features.csv", index=False)
    print(json.dumps({"assessmentDate": reference.isoformat(), "cells": len(combined), "scored": scored,
                      "oodWarnings": int(ood.sum()), "sourceCounts": counts}, indent=2))
    return coverage


def refresh_latest(project, candidate_artifact):
    status_path = TEMPORAL_ROOT/'refresh.json'
    with refresh_lock():
        started = datetime.now(UTC).isoformat()
        try:
            previous_status=json.loads(status_path.read_text())
        except (OSError,ValueError):
            previous_status={}
        retained={k:previous_status[k] for k in ('lastSuccessfulGeneration','assessmentDate','modelVersion') if k in previous_status}
        atomic_json(status_path, {**retained,'state':'processing','attemptedAt':started})
        try:
            result = _refresh_latest(project, candidate_artifact)
        except Exception as error:
            message = str(error)
            state = 'configuration-blocked' if any(k in message.lower() for k in ('permission','credential','unauthorized','forbidden')) else 'failed'
            atomic_json(status_path, {**retained,'state':state,'attemptedAt':started,'error':type(error).__name__+': '+message[:250]})
            raise
        atomic_json(status_path, {'state':'completed' if result.get('completedAt','') >= started else 'no-change',
            'attemptedAt':started,'finishedAt':datetime.now(UTC).isoformat(),
            'assessmentDate':result['assessmentDate'],'modelVersion':result['modelVersion'],
            'lastSuccessfulGeneration':result.get('completedAt')})
        return result


def _refresh_latest(project, candidate_artifact):
    """Build a newer compatible date in private local storage using the frozen candidate."""
    import ee
    from national_api import locate
    from validate_modis_replacement import CANDIDATE, verify

    if candidate_artifact.resolve() != CANDIDATE.resolve():
        raise ValueError("Automatic inference requires the authoritative candidate path.")
    verify()
    previous_directory, previous = locate(10000, preview=True, _internal=True)
    baseline = date.fromisoformat(previous["assessmentDate"])
    ee.Initialize(project=project)
    cutoffs = []
    for asset, interval in (("NASA/GPM_L3/IMERG_V07", 1800), ("ECMWF/ERA5_LAND/DAILY_AGGR", 86400)):
        stamp = ee.ImageCollection(asset).aggregate_max("system:time_start").getInfo()
        if stamp is None:
            raise ValueError(f"No source timestamps available for {asset}")
        print(f"Latest {asset} observation: {datetime.fromtimestamp(stamp / 1000, UTC).isoformat()}")
        cutoffs.append((datetime.fromtimestamp(stamp / 1000, UTC) + timedelta(seconds=interval)).date())
    horizon = min(*cutoffs, datetime.now(UTC).date(), date(2026, 12, 31))
    for offset in range(max(0, (horizon - baseline).days)):
        reference = horizon - timedelta(days=offset)
        try:
            sources = source_stack(reference, project)
        except SourceIncomplete as exc:
            print(f"Skipping {reference}: {exc}")
            continue
        target = TEMPORAL_ROOT / f"{reference.isoformat()}-10000"
        if target.exists():
            raise FileExistsError(f"Review the existing assessment directory: {target}")
        with TemporaryDirectory(prefix=".staging-", dir=TEMPORAL_ROOT) as tmp:
            stage = Path(tmp) / target.name
            coverage = build(reference, project, candidate_artifact=candidate_artifact,
                             output_directory=stage, checked_sources=sources, annual_directory=previous_directory)
            validate_assessment(stage, coverage['modelSha256'])
            coverage["completedAt"] = datetime.now(UTC).isoformat()
            atomic_json(stage / "coverage.json", coverage)
            stage.rename(target)
        print(f"Completed local research assessment {reference}")
        return coverage
    print(f"No newer compatible assessment; keeping {baseline}")
    return previous


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--assessment-date", type=date.fromisoformat)
    mode.add_argument("--latest", action="store_true")
    parser.add_argument("--ee-project", required=True)
    parser.add_argument("--candidate-artifact", type=Path, required=True)
    parser.add_argument("--reuse-dated", type=Path)
    args = parser.parse_args()
    if args.latest:
        if args.reuse_dated:
            parser.error("--latest discovers its own dated inputs")
        refresh_latest(args.ee_project, args.candidate_artifact)
    else:
        build(args.assessment_date, args.ee_project, candidate_artifact=args.candidate_artifact,
              reuse_dated=args.reuse_dated)
