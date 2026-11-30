"""Audit Dynamic World missingness and annual-composite sensitivity.

This is an independent experiment. It never edits inventories, model inputs,
folds, trained artifacts, dashboard publications, or cloud configuration.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from landcover_harmonisation import (
    DW_COMMON, DW_NAMES, OUTPUT as BASELINE_OUTPUT, annual_dynamic_world,
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "outputs/dynamic_world_sensitivity"
THRESHOLDS = (0.4, 0.5, 0.6)
MIN_MONTHS = (1, 2, 3)


def diagnostic_image(year):
    import ee

    source = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterDate(f"{year}-01-01", f"{year + 1}-01-01")
    raw_count = source.select("label").count().rename("raw_observations")
    bands = [raw_count]
    for threshold in THRESHOLDS:
        tag = str(int(threshold * 100))
        monthly = []
        confident_count = source.map(lambda image: image.select("label").updateMask(
            image.select(DW_NAMES).reduce(ee.Reducer.max()).gte(threshold)
        )).count().rename(f"confident_observations_t{tag}")
        bands.append(confident_count)
        for month in range(1, 13):
            start = ee.Date.fromYMD(year, month, 1)
            labels = source.filterDate(start, start.advance(1, "month")).map(
                lambda image: image.select("label").updateMask(
                    image.select(DW_NAMES).reduce(ee.Reducer.max()).gte(threshold)
                )
            )
            monthly.append(labels.mode().rename("label"))
        stack = ee.ImageCollection.fromImages(monthly)
        valid_months = stack.count().rename(f"valid_months_t{tag}")
        mode = stack.mode()
        bands.append(valid_months)
        for minimum in MIN_MONTHS:
            bands.append(mode.updateMask(valid_months.gte(minimum)).rename(f"label_t{tag}_m{minimum}"))
    probabilities = source.select(DW_NAMES).mean()
    probability_array = probabilities.toArray()
    probability_label = probability_array.arrayArgmax().arrayGet([0]).rename("label_probability_mean")
    probability_confidence = probabilities.reduce(ee.Reducer.max()).rename("confidence_probability_mean")
    bands.extend([probability_label.updateMask(raw_count.gt(0)),
                  probability_confidence.updateMask(raw_count.gt(0))])
    return ee.Image.cat(bands)


def populations():
    baseline = pd.read_csv(BASELINE_OUTPUT / "point_comparison.csv", low_memory=False)
    development = baseline.loc[baseline.population.ne("national_grid")].copy()
    national = baseline.loc[baseline.population.eq("national_grid")].copy()
    frames = [development]
    for year in (2022, 2023, 2024, 2025):
        copy = national.copy()
        copy["dw_year"] = year
        copy["sample_key"] = copy.sample_id.map(lambda value: f"national:{value}:{year}")
        if year != 2022:
            copy["dw_label"] = np.nan
            copy["dw_group"] = np.nan
        frames.append(copy)
    result = pd.concat(frames, ignore_index=True)
    if result.sample_key.duplicated().any():
        raise ValueError("Sensitivity sample keys are not unique")
    return result


def sample_year(frame, year, image, batch_size=350):
    import ee

    records = []
    for offset in range(0, len(frame), batch_size):
        batch = frame.iloc[offset:offset + batch_size]
        collection = ee.FeatureCollection([
            ee.Feature(ee.Geometry.Point([float(row.longitude), float(row.latitude)]), {"sample_key": row.sample_key})
            for row in batch.itertuples()
        ])
        features = image.reduceRegions(collection=collection, reducer=ee.Reducer.first(),
                                       scale=10, tileScale=4).getInfo()["features"]
        records.extend({"sample_key": item["properties"]["sample_key"], **{
            key: value for key, value in item["properties"].items() if key != "sample_key"
        }} for item in features)
    result = pd.DataFrame(records)
    if len(result) != len(frame) or result.sample_key.duplicated().any():
        raise ValueError(f"Diagnostic extraction failed for {year}")
    return result


def scene_count_image(year):
    import ee

    source = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterDate(f"{year}-01-01", f"{year + 1}-01-01")
    return source.map(lambda image: ee.Image.constant(1).rename("qualifying_scenes").clip(image.geometry())).count()


def audit_unresolved_gaps(project):
    import ee

    ee.Initialize(project=project)
    results = pd.read_csv(OUTPUT / "point_method_results.csv", low_memory=False)
    unresolved = results.loc[results.raw_observations.isna(), ["sample_key", "dw_year"]].drop_duplicates()
    frame = populations().merge(unresolved, on=["sample_key", "dw_year"], validate="one_to_one", how="inner")
    rows = []
    for year, group in frame.groupby("dw_year", sort=True):
        sampled = sample_year(group, int(year), scene_count_image(int(year)))
        if "qualifying_scenes" not in sampled and "first" in sampled:
            sampled = sampled.rename(columns={"first": "qualifying_scenes"})
        rows.append(group.merge(sampled, on="sample_key", validate="one_to_one"))
    gaps = pd.concat(rows, ignore_index=True)
    scenes = pd.to_numeric(gaps.qualifying_scenes, errors="coerce").fillna(0)
    gaps["diagnosis"] = np.where(scenes.gt(0), "qualifying_scenes_but_pixel_masked",
                                  "no_qualifying_scene_intersection")
    gaps.to_csv(OUTPUT / "unresolved_pixel_audit.csv", index=False)
    summary = gaps.groupby(["population", "dw_year", "diagnosis"]).size().rename("count").reset_index()
    summary.to_csv(OUTPUT / "unresolved_pixel_summary.csv", index=False)
    print(summary.to_string(index=False))


def method_columns():
    for threshold in THRESHOLDS:
        tag = str(int(threshold * 100))
        for minimum in MIN_MONTHS:
            yield f"monthly_t{tag}_m{minimum}", f"label_t{tag}_m{minimum}", threshold, minimum
    yield "probability_mean", "label_probability_mean", None, None


def diagnose(row, threshold, minimum, label):
    if pd.notna(label): return "classified"
    if pd.isna(row.raw_observations): return "qualifying_scenes_but_pixel_masked"
    if row.raw_observations == 0: return "no_dynamic_world_observations"
    if threshold is None: return "probability_composite_missing"
    tag = str(int(threshold * 100))
    confident = row[f"confident_observations_t{tag}"]
    months = row[f"valid_months_t{tag}"]
    if pd.isna(confident) or confident == 0 or pd.isna(months) or months == 0:
        return "all_observations_below_confidence"
    if months < minimum: return "insufficient_valid_months"
    return "masked_or_processing_missing"


def reclassify_existing_missingness():
    results = pd.read_csv(OUTPUT / "point_method_results.csv", low_memory=False)
    for index, row in results.iterrows():
        label = row.dw_label_method
        if pd.notna(label): reason = "classified"
        elif pd.isna(row.raw_observations): reason = "qualifying_scenes_but_pixel_masked"
        elif row.method == "probability_mean": reason = "probability_composite_missing"
        else:
            minimum = int(row.method.rsplit("m", 1)[1])
            months = row.valid_months
            reason = "all_observations_below_confidence" if pd.isna(months) or months == 0 else (
                "insufficient_valid_months" if months < minimum else "masked_or_processing_missing")
        results.at[index, "missing_reason"] = reason
    results.to_csv(OUTPUT / "point_method_results.csv", index=False)
    missing = results.groupby(["method", "population", "dw_year", "missing_reason"], dropna=False).size().rename(
        "count").reset_index()
    missing.to_csv(OUTPUT / "missing_reasons.csv", index=False)
    print(missing.to_string(index=False))


def run(project):
    import ee

    ee.Initialize(project=project)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    frame = populations()
    samples = []
    for year, group in frame.groupby("dw_year", sort=True):
        samples.append(sample_year(group, int(year), diagnostic_image(int(year))))
    frame = frame.merge(pd.concat(samples), on="sample_key", validate="one_to_one", how="left")
    long = []
    for method, column, threshold, minimum in method_columns():
        part = frame[["sample_key", "sample_id", "population", "state", "dw_year", "glc_group",
                      "primary_agreement_eligible", "raw_observations"]].copy()
        part["method"] = method
        part["dw_label_method"] = pd.to_numeric(frame[column], errors="coerce")
        part["dw_group_method"] = part.dw_label_method.map(DW_COMMON)
        part["missing_reason"] = [diagnose(row, threshold, minimum, label) for (_, row), label in zip(
            frame.iterrows(), part.dw_label_method, strict=True)]
        if threshold is None:
            part["confidence"] = frame.confidence_probability_mean
            part["valid_months"] = np.nan
        else:
            tag = str(int(threshold * 100))
            part["confidence"] = np.nan
            part["valid_months"] = frame[f"valid_months_t{tag}"]
        long.append(part)
    results = pd.concat(long, ignore_index=True)
    results.to_csv(OUTPUT / "point_method_results.csv", index=False)
    coverage = results.groupby(["method", "population", "dw_year"], dropna=False).agg(
        denominator=("sample_key", "size"), classified=("dw_group_method", "count"),
        median_raw_observations=("raw_observations", "median"),
        median_valid_months=("valid_months", "median"), median_confidence=("confidence", "median")
    ).reset_index()
    coverage["point_coverage"] = coverage.classified / coverage.denominator
    coverage.to_csv(OUTPUT / "coverage_by_method_population_year.csv", index=False)
    state = results.groupby(["method", "state", "dw_year"], dropna=False).agg(
        denominator=("sample_key", "size"), classified=("dw_group_method", "count")
    ).reset_index()
    state["point_coverage"] = state.classified / state.denominator
    state.to_csv(OUTPUT / "coverage_by_method_state_year.csv", index=False)
    missing = results.groupby(["method", "population", "dw_year", "missing_reason"], dropna=False).size().rename(
        "count").reset_index()
    missing.to_csv(OUTPUT / "missing_reasons.csv", index=False)
    overlap = results.loc[results.dw_year.le(2022) & results.glc_group.notna() & results.dw_group_method.notna()].copy()
    agreement = overlap.groupby(["method", "population"]).apply(
        lambda group: pd.Series({"rows": len(group), "broad_agreement": (group.glc_group == group.dw_group_method).mean(),
                                 "primary_rows": int(group.primary_agreement_eligible.sum()),
                                 "primary_agreement": (group.loc[group.primary_agreement_eligible, "glc_group"] ==
                                                       group.loc[group.primary_agreement_eligible, "dw_group_method"]).mean()}),
        include_groups=False).reset_index()
    agreement.to_csv(OUTPUT / "agreement_by_method.csv", index=False)
    confusion = overlap.groupby(["method", "population", "glc_group", "dw_group_method"]).size().rename("count").reset_index()
    confusion.to_csv(OUTPUT / "confusion_long.csv", index=False)
    method_summary = coverage.groupby("method").agg(
        total=("denominator", "sum"), classified=("classified", "sum")
    )
    method_summary["coverage"] = method_summary.classified / method_summary.total
    summary = {
        "method_count": len(list(method_columns())), "rows_per_method": len(frame),
        "heldout_used": False, "sampling": "10 m point sample at the existing representative coordinate",
        "methods": method_summary.reset_index().to_dict("records"),
    }
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ee-project", required=True)
    parser.add_argument("--audit-gaps-only", action="store_true")
    parser.add_argument("--reclassify-existing", action="store_true")
    args = parser.parse_args()
    if args.reclassify_existing:
        reclassify_existing_missingness()
    elif args.audit_gaps_only:
        audit_unresolved_gaps(args.ee_project)
    else:
        run(args.ee_project)
