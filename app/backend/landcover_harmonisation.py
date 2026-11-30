"""Independent GLC-FCS30D / Dynamic World harmonisation experiment.

This script never edits model datasets, notebooks, fitted artifacts, or cloud
publications. Crosswalk development uses development rows only.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import Point, shape

from export_susceptibility import EVALUATION, dataset_path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "outputs/landcover_harmonisation"
STATES = ROOT / "data/dashboard/environmental/gaul-2015-states.geojson"
STATIC_GRID = Path(__file__).resolve().with_name("national_data") / "2023-01-01-10000"
DW_NAMES = ["water", "trees", "grass", "flooded_vegetation", "crops",
            "shrub_and_scrub", "built", "bare", "snow_and_ice"]
DW_COMMON = {
    0: "water", 1: "tree_cover", 2: "grassland", 3: "flooded_wetland",
    4: "cropland", 5: "shrub_scrub", 6: "built", 7: "bare", 8: "snow_ice",
}
GLC_NAMES = {
    10: "Rainfed cropland", 11: "Herbaceous-cover cropland", 12: "Tree/shrub-cover orchard cropland",
    20: "Irrigated cropland", 51: "Open evergreen broadleaved forest",
    52: "Closed evergreen broadleaved forest", 61: "Open deciduous broadleaved forest",
    62: "Closed deciduous broadleaved forest", 71: "Open evergreen needle-leaved forest",
    72: "Closed evergreen needle-leaved forest", 81: "Open deciduous needle-leaved forest",
    82: "Closed deciduous needle-leaved forest", 91: "Open mixed-leaf forest",
    92: "Closed mixed-leaf forest", 120: "Shrubland", 121: "Evergreen shrubland",
    122: "Deciduous shrubland", 130: "Grassland", 140: "Lichens and mosses",
    150: "Sparse vegetation", 152: "Sparse shrubland", 153: "Sparse herbaceous",
    181: "Swamp", 182: "Marsh", 183: "Flooded flat", 184: "Saline",
    185: "Mangrove", 186: "Salt marsh", 187: "Tidal flat", 190: "Impervious surfaces",
    200: "Bare areas", 201: "Consolidated bare areas", 202: "Unconsolidated bare areas",
    210: "Water body", 220: "Permanent ice and snow",
}


def glc_crosswalk(code):
    code = int(code)
    if code in {10, 11, 12, 20}: return "cropland", True, "broad-only; crop subtype is lost"
    if code in {51, 52, 61, 62, 71, 72, 81, 82, 91, 92}: return "tree_cover", True, "broad-only; forest structure is lost"
    if code in {120, 121, 122}: return "shrub_scrub", True, "broad-only"
    if code == 130: return "grassland", True, "broad-only"
    if code in {181, 182, 183, 184, 186, 187}: return "flooded_wetland", False, "ambiguous with water, bare and flooded vegetation in Dynamic World"
    if code == 185: return "tree_cover", False, "mangrove may appear as trees or flooded vegetation"
    if code == 190: return "built", True, "broad-only"
    if code in {200, 201, 202}: return "bare", True, "broad-only; substrate detail is lost"
    if code == 210: return "water", True, "GLC annual permanent water differs from Dynamic World annual modal water"
    if code == 220: return "snow_ice", True, "broad-only"
    return "other_unmapped", False, "no unambiguous Dynamic World counterpart"


def crosswalk_table():
    rows = []
    for code, name in GLC_NAMES.items():
        group, comparable, note = glc_crosswalk(code)
        rows.append({"glc_code": code, "glc_name": name, "harmonised_group": group,
                     "primary_agreement_eligible": comparable, "note": note,
                     "exact_original_code_conversion": False})
    return pd.DataFrame(rows)


def state_lookup(rows):
    document = json.loads(STATES.read_text(encoding="utf-8"))
    polygons = [(feature["properties"]["name"], shape(feature["geometry"])) for feature in document["features"]]
    return [next((name for name, polygon in polygons if polygon.covers(Point(lon, lat))), "Unassigned")
            for lon, lat in zip(rows.longitude, rows.latitude, strict=True)]


def annual_dynamic_world(year):
    import ee

    source = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterDate(f"{year}-01-01", f"{year + 1}-01-01")
    monthly = []
    for month in range(1, 13):
        start = ee.Date.fromYMD(year, month, 1)
        collection = source.filterDate(start, start.advance(1, "month"))
        top = collection.select(DW_NAMES).map(
            lambda image: image.reduce(ee.Reducer.max()).rename("top_probability")
        )
        labels = source.filterDate(start, start.advance(1, "month")).map(
            lambda image: image.select("label").updateMask(
                image.select(DW_NAMES).reduce(ee.Reducer.max()).gte(0.6)
            )
        )
        monthly.append(labels.mode().rename("label").addBands(top.mean().rename("confidence")))
    stack = ee.ImageCollection.fromImages(monthly)
    valid = stack.select("label").count().rename("valid_months")
    label = stack.select("label").mode().updateMask(valid.gte(3)).rename("dw_label")
    confidence = stack.select("confidence").mean().updateMask(valid.gte(3)).rename("dw_confidence")
    return label.addBands([confidence, valid])


def sample_year(frame, year, image, batch_size=400):
    import ee

    records = []
    for offset in range(0, len(frame), batch_size):
        batch = frame.iloc[offset:offset + batch_size]
        collection = ee.FeatureCollection([
            ee.Feature(ee.Geometry.Point([float(row.longitude), float(row.latitude)]), {"sample_key": row.sample_key})
            for row in batch.itertuples()
        ])
        features = image.reduceRegions(collection=collection, reducer=ee.Reducer.first(), scale=10,
                                       tileScale=4).getInfo()["features"]
        for feature in features:
            props = feature["properties"]
            records.append({"sample_key": props["sample_key"], "dw_year": year,
                            "dw_label": props.get("dw_label"), "dw_confidence": props.get("dw_confidence"),
                            "dw_valid_months": props.get("valid_months")})
    result = pd.DataFrame(records)
    if len(result) != len(frame) or result.sample_key.duplicated().any():
        raise ValueError(f"Dynamic World {year} did not return one row per requested point")
    return result


def development_points():
    raw = pd.read_csv(dataset_path("temporal"), low_memory=False)
    partition = pd.read_csv(EVALUATION / "spatial_partition_manifest.csv", dtype={"spatial_block_id": str})
    partition = partition.query("branch == 'temporal'")[["sample_id", "matched_event_id", "partition"]]
    frame = raw.merge(partition, on=["sample_id", "matched_event_id"], validate="one_to_one")
    frame = frame.loc[frame.partition.eq("train")].copy()
    # reference_year is populated on controls only in this legacy table; the
    # reviewed ISO reference_date is the common case/control temporal anchor.
    frame["dw_year"] = pd.to_datetime(frame.reference_date, errors="coerce").dt.year - 1
    frame = frame.loc[frame.dw_year.isin([2020, 2021, 2022])].copy()
    frame["dw_year"] = frame.dw_year.astype(int)
    frame["sample_key"] = "development:" + frame.sample_id.astype(str)
    frame["population"] = np.where(frame.target.eq(1), "landslide", "matched_background")
    return frame[["sample_key", "sample_id", "population", "longitude", "latitude", "dw_year",
                  "landcover_pre_event_class"]]


def national_points():
    frames = []
    coverage = json.loads((STATIC_GRID / "coverage.json").read_text(encoding="utf-8"))
    for tile in coverage["tiles"]:
        table = pd.read_csv(STATIC_GRID / tile["id"] / "static_features.csv")
        frames.append(table[["cell_id", "longitude", "latitude", "landcover_pre_event_class"]])
    frame = pd.concat(frames, ignore_index=True)
    frame["sample_key"] = "national:" + frame.cell_id.astype(str)
    frame["sample_id"] = frame.cell_id
    frame["population"] = "national_grid"
    frame["dw_year"] = 2022
    return frame[["sample_key", "sample_id", "population", "longitude", "latitude", "dw_year",
                  "landcover_pre_event_class"]]


def metrics(frame):
    valid = frame.loc[frame.glc_group.ne("other_unmapped") & frame.dw_group.notna()].copy()
    primary = valid.loc[valid.primary_agreement_eligible].copy()
    labels = sorted(set(valid.glc_group) | set(valid.dw_group))
    confusion = pd.crosstab(valid.glc_group, valid.dw_group, dropna=False).reindex(index=labels, columns=labels, fill_value=0)
    primary_confusion = pd.crosstab(primary.glc_group, primary.dw_group, dropna=False).reindex(
        index=labels, columns=labels, fill_value=0)
    summary = {
        "rows": len(frame), "classified_both": len(valid), "primary_comparable": len(primary),
        "overall_broad_agreement": float((valid.glc_group == valid.dw_group).mean()) if len(valid) else None,
        "primary_broad_agreement": float((primary.glc_group == primary.dw_group).mean()) if len(primary) else None,
        "missing_or_uncertain_dynamic_world": int(frame.dw_group.isna().sum()),
    }
    return summary, confusion, primary_confusion


def run(project):
    import ee

    ee.Initialize(project=project)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    crosswalk_table().to_csv(OUTPUT / "crosswalk.csv", index=False)
    frame = pd.concat([development_points(), national_points()], ignore_index=True)
    sampled = []
    for year, group in frame.groupby("dw_year", sort=True):
        sampled.append(sample_year(group, int(year), annual_dynamic_world(int(year))))
    frame = frame.merge(pd.concat(sampled), on=["sample_key", "dw_year"], validate="one_to_one", how="left")
    mapped = frame.landcover_pre_event_class.map(lambda value: glc_crosswalk(value) if pd.notna(value) else ("other_unmapped", False, "missing"))
    frame[["glc_group", "primary_agreement_eligible", "crosswalk_note"]] = pd.DataFrame(mapped.tolist(), index=frame.index)
    frame["dw_group"] = pd.to_numeric(frame.dw_label, errors="coerce").map(DW_COMMON)
    frame["state"] = state_lookup(frame)
    frame.to_csv(OUTPUT / "point_comparison.csv", index=False)
    summaries = {}
    for name, group in [("all", frame), *frame.groupby("population"), *frame.groupby("state")]:
        summary, confusion, primary = metrics(group)
        key = str(name).replace(" ", "_").replace("/", "_")
        summaries[key] = summary
        confusion.to_csv(OUTPUT / f"confusion_{key}.csv")
        primary.to_csv(OUTPUT / f"confusion_primary_{key}.csv")
    availability = frame.groupby(["population", "dw_year"]).agg(
        rows=("sample_key", "size"), classified=("dw_group", "count"),
        median_confidence=("dw_confidence", "median"), median_valid_months=("dw_valid_months", "median")
    ).reset_index()
    availability["coverage"] = availability.classified / availability.rows
    availability.to_csv(OUTPUT / "availability.csv", index=False)
    (OUTPUT / "summary.json").write_text(json.dumps({"method": {
        "dataset": "GOOGLE/DYNAMICWORLD/V1", "resolution_metres": 10,
        "top1_probability_threshold": 0.6, "minimum_valid_months": 3,
        "annual_rule": "mode of monthly confident top-1 labels",
        "heldout_used": False,
    }, "groups": summaries}, indent=2), encoding="utf-8")
    print(json.dumps({"rows": len(frame), "availability": availability.to_dict("records"),
                      "overall": summaries["all"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ee-project", required=True)
    run(parser.parse_args().ee_project)
