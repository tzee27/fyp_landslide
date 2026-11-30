# Temporal Linear SVM controlled historical deployment experiment

## Deployment decision

The deployment candidate is a balanced linear-kernel SVC using the ordered 27-feature common contract. `C=1.0` is an explicit provisional deployment decision because two of the three Notebook 04 geographic folds selected 1.0. It is not claimed to be an independently established optimum. No new hyperparameter search was run.

The fitted pipeline uses only the frozen 1,287-row development partition. All 642 held-out rows remain excluded. The complete preprocessing and estimator pipeline is stored locally as `app/backend/model_data/temporal_linear_svm.joblib`; its SHA-256 is `82bc589f8c025ffa25139649de880a4624689cc57ba8c31006478ccdf925e056`. Reloaded reference decision scores matched at absolute tolerance `1e-12`.

## Exact feature order

1. elevation_m
2. slope_deg
3. aspect_sin
4. aspect_cos
5. profile_curvature_m_inv
6. plan_curvature_m_inv
7. topographic_wetness_index
8. soil_clay_surface
9. soil_sand_surface
10. soil_silt_surface
11. soil_bdod_surface
12. road_distance_m
13. waterway_distance_m
14. landcover_pre_event_class
15. ndvi_pre_event
16. ndvi_change_2y
17. forest_loss_5y_250m_pct
18. merit_upstream_area_km2
19. merit_hand_m
20. rain_1d_mm
21. rain_3d_mm
22. rain_7d_mm
23. rain_14d_mm
24. rain_30d_mm
25. soil_moisture_7d_m3m3
26. runoff_7d_mm
27. runoff_30d_mm

The decision threshold is zero. Negative and non-negative margins are stored as Lower and Higher respectively. “Moderate” remains a descriptive UI band around zero, not a trained third class. Margins are not probabilities.

## Historical assessment result

The experiment used the unchanged 10 km national grid dated 2023-01-01:

- Planned cells: 3,827
- Unique sampling coordinates: 3,827
- Scored cells: 3,229
- Unscored cells: 598
- Lower: 2,362
- Higher: 867
- Model version: `82bc589f8c02`
- Feature signature: `5929b73f1198e934`
- Observation window: 2022-12-02 inclusive through 2023-01-01 exclusive

All IMERG windows contained exactly 48 half-hourly images per UTC day: 48, 144, 336, 672 and 1,440 observations. ERA5-Land contained 7 daily moisture images, 7 daily runoff images and 30 daily runoff images. No future observation was included. IMERG rates were multiplied by 0.5 hours; ERA5 runoff metres were multiplied by 1,000 to millimetres.

Spatial extraction sampled each national cell coordinate in Earth Engine. Dynamic fields retained thousands of distinct values; regional averages were not broadcast to cells. Recomputing all supported scores from the reloaded pipeline reproduced stored scores exactly at `1e-12` tolerance.

Unscored cells are retained with missing-reason fields. The largest dynamic gap was 371 cells without ERA5 moisture/runoff coverage. Twenty-six cells had a valid GLC code unseen by the development encoder and were deliberately not scored. Static terrain, soil, vegetation and network gaps account for the remaining unsupported combinations.

## Extrapolation caveat

This is a controlled historical experiment, not yet an operational publication. National score extremes exceeded the development distribution:

- Development margins: −24.6463 to 4.5882; median −0.2400
- National margins: −41.2526 to 38.1253; median −1.1662

Most upper quantiles were similar (development p99 2.8601; national p99 2.7370), but isolated cells extrapolate strongly. The snapshot records per-feature counts outside development ranges. Large upstream-area and network-distance values are important contributors to review before public interpretation.

## Land-cover feasibility

Notebook 02 defines `landcover_pre_event_class` as GLC-FCS30D for year `assessment year − 1` and returns no value outside 2000–2022. Therefore:

- The 2022 layer is exactly compatible with the 2023-01-01 historical assessment.
- Reusing 2022 as “pre-event” land cover for 2024–2026 changes the trained feature definition.
- A fixed 2022 layer could only be presented as a baseline/reference covariate after an explicit methodological change and validation; it must not be labelled current or pre-assessment land cover.
- Dynamic World codes cannot be substituted because their class ontology differs.

A November 2026 temporal publication remains blocked until a newer GLC-compatible classification is obtained and mapped without changing the model contract, or the model is deliberately redeveloped and revalidated with a new land-cover definition. This experiment does neither.

## Cloud and dashboard status

No temporal artifacts were uploaded to Cloudflare, no D1 schema or publication was changed, and automatic temporal inference remains disabled. The existing 2023 static assessment remains the dashboard default and is unchanged. Local experimental files are stored separately under `app/backend/temporal_data/2023-01-01-10000` and are excluded from Git.

## Chapter 4 summary

A provisional deployment pipeline was fitted for the 27-feature temporal Linear SVM using the frozen development partition and an explicitly approved fixed `C=1.0`. The historical validation assembled temporal predictors at all 3,827 existing national grid coordinates from complete IMERG and ERA5-Land windows preceding 1 January 2023. Static/reference predictors were reused from the matching 2023 national grid. Strict completeness, categorical support and missing-value checks permitted scores for 3,229 cells; unsupported cells remained unscored. Reloaded-model inference reproduced all stored margins exactly. The experiment demonstrates technical temporal inference while retaining important spatial-extrapolation and land-cover limitations. It is not yet enabled for unattended current assessment publication.
