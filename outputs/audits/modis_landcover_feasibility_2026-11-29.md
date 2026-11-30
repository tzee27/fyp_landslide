# MODIS land-cover feasibility and three-product comparison

Date: 2026-11-29 (Malaysia time)  
Scope: non-held-out development observations and the existing 3,827-cell national grid. No model was retrained and no susceptibility output was published.

## Decision

`MODIS/061/MCD12Q1` is useful as an independent annual comparison product and as a coverage bridge, but the present results do **not** justify replacing the trained GLC-FCS30D feature or retraining the 27-feature temporal Linear SVM. MODIS achieved complete point coverage, but coverage alone did not resolve semantic and spatial disagreement. Dynamic World also remains unsuitable for national model revision under the predeclared criteria because its selected 0.60 confidence / 2-valid-month method classifies only about 70–74% of national points.

## Inputs and safeguards

- Preserved source points: `outputs/landcover_harmonisation/point_comparison.csv`.
- Uploaded Earth Engine asset: `projects/fyp-landslide-malaysia/assets/modis_feasibility_points_20261129` (4,661 features).
- MODIS source: [`MODIS/061/MCD12Q1`](https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MCD12Q1), annual 500 m Collection 6.1.
- Bands sampled for 2001–2025: `LC_Type1`, `LC_Prop2`, `LC_Prop1_Assessment`, `LC_Prop2_Assessment`, `LC_Prop3`, `LC_Prop3_Assessment`, `QC`, and `LW`.
- Earth Engine contained one 2025 image and no 2026 image when checked. A 2026 MODIS land-cover class was not fabricated.
- The corrected export used `unmask(-9999)` before `sampleRegions` so masked values remain explicit instead of silently dropping whole points. It returned all 4,661 rows. The first 4,546-row export was rejected because stacking 25 years caused masked pixels to remove records.
- Selected Dynamic World comparison: `monthly_t60_m2` only.
- The 642 held-out model observations were not accessed.

## Predeclared acceptance criteria

Essential: at least 85% national point coverage in every evaluated year; at least 70% state coverage where `n >= 20`; explicit missing/QC reporting; reproducibility; and no more than 25% cropland-to-tree or shrubland-to-tree disagreement. Desirable thresholds were 90% national coverage and 80% state coverage. Agreement is product consistency, not ground-truth accuracy.

## MODIS-only results

MODIS `LC_Type1` classified 100% of the retained point populations: 278 landslides, 556 matched backgrounds, and all 3,827 national cells in each year from 2022 through 2025. Mean `LC_Type1` assessment was approximately 90.9–93.9. Across all evaluated point-years, QC counts were: 15,703 classified land (`0`), 12 unclassified land (`1`), 168 classified water (`2`), 57 classified sea ice (`4`), 14 water labels changed to a secondary label (`5`), 29 backfilled labels (`8`), and 159 forest-type changes (`9`). These flags are retained rather than treated as missing.

Internal agreement between the primary IGBP `LC_Type1` grouping and non-ambiguous `LC_Prop2` grouping ranged from 57.0% for 2020 matched backgrounds to 73.1% for 2020 landslides; this confirms that the alternative MODIS classification schemes are not interchangeable.

GLC–MODIS broad agreement was 60.5% for 2020 landslides and 40.8% for 2020 matched backgrounds. On the national grid it was 59.4%, 59.7%, 60.0%, and 60.0% for 2022–2025. Low state-level agreement was geographically widespread; for example, 2022 values were 27.5% in Negeri Sembilan and 28.4% in Johor. The result is consistent with class-definition, 30 m versus 500 m scale, temporal-reference, mixed-pixel, and point-sampling effects, but this experiment does not establish a single causal explanation.

## Three-product results

Where the selected Dynamic World method produced a class, MODIS–Dynamic World agreement was 71.7–72.5% nationally from 2022–2025. Three-way GLC–MODIS–Dynamic World unanimity was only 63.1–63.6%. For development data, unanimity was 72.5% for 2020 landslides but 42.4% for 2020 matched backgrounds.

Dynamic World classified GLC cropland as trees at very high rates (86.7% of classified landslide cropland, 58.3% of background cropland, and 92.6% of national-grid cropland point-years). MODIS cropland-to-tree rates were lower for development data (10.0% and 11.6%) but 25.7% nationally, narrowly exceeding the essential limit. Dynamic World shrubland-to-tree rates were 94.1%, 97.5%, and 98.4%; MODIS rates were 35.7%, 14.2%, and 42.5%. The national and landslide shrubland results fail the criterion. Plantation/orchard structure, woody mosaics, spatial scale, and source ontology remain plausible explanations, not proven ground truth.

## Spatial extraction assessment

Sampling was retained at the existing representative point so the experiment remains comparable with the point-defined training feature. MODIS was sampled at its native 500 m scale. No 10 km cell majority class was substituted. A future area-majority or fractional-cover experiment would define a different predictor and must be evaluated separately before retraining.

## Recommendation

1. Retain GLC-FCS30D as the frozen feature definition for the existing trained model.
2. Retain MODIS as an annual diagnostic/bridge source, with `LC_Type1`, `LC_Prop2`, assessment and QC provenance exposed separately.
3. Do not use three-product voting: the products have different ontologies and resolutions, and none is ground truth.
4. Do not retrain or enable automatic temporal publication yet.
5. Before any controlled replacement-model experiment, investigate plantation/woody-agriculture ambiguity and test a separately named area-composition feature. Preserve the point-sampled feature as the baseline.

## Chapter 4 methodological summary

An independent MODIS MCD12Q1 Collection 6.1 experiment sampled annual IGBP and LCCS land-cover labels, assessment bands and QC at the preserved non-held-out development points and national prediction-grid coordinates. Masked values were exported explicitly to prevent listwise feature loss. MODIS provided complete point coverage, but broad agreement with GLC-FCS30D was approximately 59–60% nationally and three-product unanimity with the selected Dynamic World composite was approximately 63–64%. Cropland/tree and shrubland/tree ambiguity remained material. Consequently, MODIS was retained as a diagnostic annual product rather than adopted as a silent replacement for the trained land-cover feature.

## Reproducibility and limitations

The dependency-free analysis is `app/backend/modis_landcover_feasibility.mjs`. Aggregate outputs are `modis_feasibility_summary.csv`, `modis_feasibility_by_state.csv`, `modis_three_product_agreement.csv`, and `modis_feasibility_summary.json`. Python tests could not be run because the configured project interpreter is inaccessible; the Node analysis completed successfully and regenerated all four outputs. No frontend, model artifact, inventory, cloud workflow, or deployment configuration was changed.
