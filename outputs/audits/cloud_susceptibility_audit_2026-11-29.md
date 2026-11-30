# Cloud environmental refresh and susceptibility audit — 2026-11-29

## Finding

The 2026-11-29 cloud run successfully refreshed and published environmental analytics. It did **not** run susceptibility inference. The current Explorer serves a separately generated, validated static balanced linear SVM assessment dated 2023-01-01. Its date is a real assessment reference date, not a placeholder.

The cloud manifest contains `observations.json`, `source-availability.json`, annual Dynamic World metadata/rasters, environmental map metadata, and rainfall/moisture/runoff PNGs. It contains no trained model, per-cell model feature table, decision scores, susceptibility tiles, or assessment manifest. `cloud_publication.py` explicitly permits only those environmental artifacts.

A read-only remote D1 query confirmed two immutable publication rows, including the latest slot, and 42 stored compressed artifact blobs totalling 1,247,339 bytes. The latest `python_dispatch` and `python` rows were both successful. No prediction table or susceptibility artifact is present in the D1 schema.

## Pipeline-stage verification

| Stage | Status | Evidence |
|---|---|---|
| Cloud execution | Passed | Cloudflare `python_dispatch` and `python` jobs succeeded for `2026-11-29T00:00:00.000Z`; GitHub run 46219924657 succeeded. |
| Environmental retrieval | Passed with source latency | 23,088 cached regional observations; completeness rules retained. |
| Feature engineering for analytics | Passed | Regional/day rainfall, moisture and runoff aggregates and display maps were produced. |
| Feature engineering for model inference | Not implemented | No date-aligned per-cell table with the exact 27 temporal predictors was produced. |
| Temporal SVM inference | Not run by cloud | A later controlled local experiment created a provisional fixed-C artifact, but the workflow still does not call susceptibility scoring or publish its outputs. |
| Snapshot publication | Passed | Environmental publication timestamp `2026-11-29T03:22:51.586Z`. |
| Susceptibility frontend update | Not applicable | Explorer still reads `/api/national-static/...` from `national_data/2023-01-01-*`. |

## Environmental freshness and model contract

Spatial resolution is the native/nominal source resolution used by the project, not the 10 km Explorer display grid. “Published” refers to the 29 November environmental snapshot.

| Model input | Source | Type | Unit | Nominal resolution | Coverage/reference | Latest usable/current reference | Refreshed | Published | Model compatibility |
|---|---|---|---|---|---|---|---|---|---|
| elevation_m | SRTM GL1 | static | m | ~30 m | Malaysia land | static reference | no need | no | exact static contract |
| slope_deg | SRTM GL1 | static | degrees | ~30 m | Malaysia land | static reference | no need | no | exact static contract |
| aspect_sin | SRTM GL1 aspect | static | unitless | ~30 m | Malaysia land | static reference | no need | no | exact static contract |
| aspect_cos | SRTM GL1 aspect | static | unitless | ~30 m | Malaysia land | static reference | no need | no | exact static contract |
| profile_curvature_m_inv | local 5×5 SRTM derivative | static | m⁻¹ | 30 m window | supported cells | 2023 assessment inputs | no need | no | exact static contract |
| plan_curvature_m_inv | local 5×5 SRTM derivative | static | m⁻¹ | 30 m window | supported cells | 2023 assessment inputs | no need | no | exact static contract |
| topographic_wetness_index | MERIT Hydro elv/upa | static | unitless | ~90 m | supported cells | 2023 assessment inputs | no need | no | exact static contract |
| soil_clay_surface | SoilGrids 0–5 cm / reviewed OpenLandMap fallback | static | % | 250 m | supported cells | static reference | no need | no | exact static contract; provenance must be retained |
| soil_sand_surface | SoilGrids 0–5 cm / reviewed OpenLandMap fallback | static | % | 250 m | supported cells | static reference | no need | no | exact static contract |
| soil_silt_surface | SoilGrids / derived only when clay and sand valid | static | % | 250 m | supported cells | static reference | no need | no | exact static contract |
| soil_bdod_surface | SoilGrids / OpenLandMap fallback | static | g cm⁻³ | 250 m | supported cells | static reference | no need | no | exact static contract |
| road_distance_m | pinned Geofabrik OSM archive | reference | m | vector | Malaysia | 2022-01-01 archive | no | no | exact static contract; do not silently replace |
| waterway_distance_m | pinned Geofabrik OSM archive | reference | m | vector | Malaysia | 2022-01-01 archive | no | no | exact static contract |
| landcover_pre_event_class | GLC_FCS30D annual | annual | class code | 30 m | 2000–2022 | year preceding assessment | Dynamic World only | Dynamic World display only | GLC codes required; Dynamic World codes are incompatible |
| ndvi_pre_event | Landsat annual NDVI | annual | unitless | 30 m | annual composites | year preceding assessment | no | no | exact date-relative contract |
| ndvi_change_2y | Landsat annual NDVI | annual | unitless difference | 30 m | annual composites | Y−1 minus Y−3 | no | no | exact date-relative contract |
| forest_loss_5y_250m_pct | Hansen Global Forest Change | annual | % | 30 m in 250 m circle | loss through product year | five years preceding assessment | no | no | exact date-relative contract |
| merit_upstream_area_km2 | MERIT Hydro | static | km² | ~90 m | supported cells | static reference | no need | no | exact contract |
| merit_hand_m | MERIT Hydro | static | m | ~90 m | supported cells | static reference | no need | no | exact contract |
| rain_1d_mm | NASA GPM IMERG V07 | temporal | mm | ~0.1° | 1998–present | 2026-11-23 complete | yes | regional observations only | source compatible; per-cell window absent |
| rain_3d_mm | NASA GPM IMERG V07 | temporal | mm | ~0.1° | 1998–present | as-of 2026-11-23 | no model window | no | definition compatible; per-cell window absent |
| rain_7d_mm | NASA GPM IMERG V07 | temporal | mm | ~0.1° | 1998–present | as-of 2026-11-23 | no model window | no | definition compatible; per-cell window absent |
| rain_14d_mm | NASA GPM IMERG V07 | temporal | mm | ~0.1° | 1998–present | as-of 2026-11-23 | no model window | no | definition compatible; per-cell window absent |
| rain_30d_mm | NASA GPM IMERG V07 | temporal | mm | ~0.1° | 1998–present | as-of 2026-11-23 | no model window | no | definition compatible; per-cell window absent |
| soil_moisture_7d_m3m3 | ERA5-Land | temporal | m³/m³ | ~0.1° | 1950–present | 2026-11-20 daily; hourly complete through 2026-11-21 | yes | regional observations only | source compatible; 7-day per-cell window absent |
| runoff_7d_mm | ERA5-Land | temporal | mm | ~0.1° | 1950–present | 2026-11-20 daily; hourly complete through 2026-11-21 | yes | regional observations only | source compatible; per-cell window absent |
| runoff_30d_mm | ERA5-Land | temporal | mm | ~0.1° | 1950–present | 2026-11-20 daily; hourly complete through 2026-11-21 | no model window | no | source compatible; per-cell window absent |

NASA IMERG catalogue metadata extended to 2026-11-28 03:30 UTC, but only 2026-11-23 satisfied the retained 48-half-hour completeness rule. ERA5 daily data extended through 2026-11-20. The hourly cache had 24 complete slots through 2026-11-21; 2026-11-22 was incomplete. Therefore a common temporal assessment date cannot be later than 2026-11-20 without defining and validating a deliberate hourly/daily ERA5 product policy.

## Model and classification

The deployed model is `static_linear_svm.joblib`, a balanced linear-kernel `SVC`, model SHA-256 prefix `dfe580544f6c`, selected C = 0.1. It uses 19 ordered predictors and a decision threshold of zero. The Explorer presentation adds a descriptive “Moderate” display band from −0.1 to +0.1; this is not a separate trained class and the underlying stored category is binary Lower/Higher. Scores are margins, not probabilities.

The repository defines an ordered 27-feature temporal branch. A subsequent controlled local experiment fitted its approved provisional artifact and validated a 2023 grid, documented separately in `temporal_svm_historical_experiment_2023-01-01.md`. It is not cloud-deployed. The cloud workflow still cannot safely infer a current map until it produces a complete per-cell feature grid with the same definitions, units, ordering, categorical encoding, preprocessing, and missing-data policy used during training. Regional dashboard aggregates cannot be broadcast into map cells.

## Temporal comparison

Not currently supported. Only one validated susceptibility assessment date is served. Cloudflare retains immutable environmental publications, but not dated susceptibility tile sets. Comparison becomes defensible only after two or more validated, same-grid susceptibility snapshots exist with a consistent model version and score definition.

## Chapter 4 summary

The deployed automation separates environmental monitoring from susceptibility inference. Every six hours, Cloudflare Cron initiates a duplicate-protected GitHub Actions job. GitHub obtains short-lived Google credentials through Workload Identity Federation, retrieves complete source observations from Earth Engine, applies source-specific quality checks, and publishes immutable compressed artifacts to Cloudflare D1-backed storage. The 29 November 2026 run published 23,088 environmental observations plus provenance and display maps. IMERG daily rainfall retained the requirement for 48 half-hourly granules, so incomplete days after 23 November were not presented as daily totals. ERA5-Land daily observations were usable through 20 November.

The operational susceptibility layer remains the separately validated 1 January 2023 national static assessment generated by the balanced linear SVM. The successful cloud publication did not execute that model or the later local temporal experiment, and its refresh output contains no temporal prediction artifacts. Preserving the static snapshot is therefore the scientifically correct dashboard fallback. The interface now states this distinction explicitly instead of implying that a newer environmental publication automatically updates susceptibility.
