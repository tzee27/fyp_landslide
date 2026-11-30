# 26-feature temporal candidate: current-date inference gate

## Corrected January 2022 OSM result

Environmental workflow #14 attempt 2 on commit `e1d1bcf` logged `Published 30 verified artifacts`. The user-provided Policy Troubleshooter screenshots show the thumbnail permission changing from denied to granted on `fyplandslide` for the workflow service account. The screenshots establish the effective access change. The role binding itself was not independently inspected. Manual publication is verified by the run log. Scheduled execution still requires separate run evidence.

Dynamic World computes coverage as the area-weighted sum of valid class pixels divided by the area-weighted sum of all pixels in the rasterized administrative mask, on a 1 km projected EPSG:3857 grid. The logged 0.37955 means about 38% classified area under that composite and mask. Class shares normalize over valid pixels. This is not model support. The Dynamic World GeoTIFF writer sets CRS and transform. The daily visualization PNG writer omits both, with image placement handled separately by the map overlay. This identifies a likely warning source, while browser alignment has not been verified. The GAUL 2015 deprecation remains a migration item that requires boundary comparison.

The corrected artifact SHA-256 is `d4b2561b1357ab2d4a085736e8b25daf06ac9dbf4d0dc22e43a94746557aa3da`. The earlier sections below marked as pre-correction are comparison evidence. The combined modelling inputs are loaded for frozen partition verification. Held-out predictors and labels were not used for model selection or evaluation.

November complete-cell OOD counts below are ordered as outside development min/max, absolute standardized value above five, and either condition.

| Predictor | Outside range | Above five | Either |
|---|---:|---:|---:|
| Elevation | 2 | 1 | 3 |
| Slope | 0 | 1 | 1 |
| Plan curvature | 2 | 3 | 3 |
| TWI | 11 | 12 | 12 |
| Clay | 1 | 0 | 1 |
| Silt | 3 | 1 | 3 |
| Bulk density | 33 | 16 | 33 |
| Road distance | 27 | 142 | 143 |
| Waterway distance | 63 | 75 | 75 |
| NDVI | 19 | 5 | 19 |
| NDVI change | 4 | 15 | 15 |
| Forest loss | 1 | 22 | 22 |
| MERIT upstream area | 28 | 20 | 37 |
| MERIT HAND | 0 | 2 | 2 |
| Soil moisture | 3 | 3 | 6 |
| 7-day runoff | 2 | 144 | 144 |
| 30-day runoff | 0 | 69 | 69 |

Both aspect terms, profile curvature, sand and all five rainfall windows had zero flags. Of the 470 flagged complete cells, 373 had one flagged predictor, 76 had two and 21 had three. Corrected supported/OOD/incomplete totals are 1,630/344/262 for East Malaysia, 1,160/116/181 for Peninsular Malaysia and 34/10/90 unassigned.

Of 2,690 jointly supported cells, 2,175 stayed in the same category. Historical Higher cells moved to Lower in 279 cases and Moderate in 78. Historical Lower cells moved to Higher in 21 cases and Moderate in 17. Historical Moderate cells moved to Higher in 18 cases and Lower in 102.

Across all paired cells, the sum of the fitted coefficients times the standardized predictor changes matches the observed margin difference within 1e-9. Cell `static-10000-1000-18` moved Higher to Lower (+0.1332 to −1.6309). Its main changes in margin contribution were forest loss −1.2338, 7-day moisture −0.3561 and 30-day rainfall −0.1943. Cell `static-10000-1000-19` moved Higher to Moderate (+0.1548 to −0.0390), with moisture −0.2741, forest loss +0.2259 and NDVI change +0.1834. Cell `static-10000-1003-19` moved Higher to Moderate (+0.6176 to +0.0240), with 30-day rainfall −0.3020, moisture −0.2234 and 7-day rainfall −0.0464. These contributions explain the model score changes, not landslide causation.

For supervisor approval, freeze the corrected artifact and evaluate it once on the original 642 held-out records with January 2022 OSM extraction and no tuning. Report academic metrics separately from the masked research preview. Operational national publication remains subject to the original 3,229-supported-cell gate and deployment checks.

The research candidate now uses the pinned January 2022 Geofabrik archive for development and national road and waterway distances. The development loader validates 1,287 unique IDs and matching coordinates before replacing those two columns. Runoff and upstream-area definitions were retained. The corrected model was fitted on the frozen development partition at C=1.0 and passed all-development reload parity at 1e-12.

| Date | Complete | Supported | Severe OOD | Incomplete | Lower | Moderate | Higher |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2023-01-01 | 3241 | 2857 | 384 | 586 | 1807 | 141 | 909 |
| 2026-11-22 | 3294 | 2824 | 470 | 533 | 2172 | 114 | 538 |

The November correction increased support by 147 cells to 73.8%. The 3,229-cell publication gate remains failed. Earth Engine reported ERA5-Land through 21 November 2026 and IMERG through 29 November at 02:30 UTC. The common end-exclusive assessment date remains 22 November. Held-out evaluation and promotion remain blocked.

Date reviewed: 2026-11-30 (Malaysia time)

## Pre-correction record — frozen candidate

The preferred candidate is a balanced linear-kernel SVC with `C=1.0`, threshold `0.0`, no new hyperparameter search, and 1,287 development rows. Its ordered contract is:

1. `elevation_m`
2. `slope_deg`
3. `aspect_sin`
4. `aspect_cos`
5. `profile_curvature_m_inv`
6. `plan_curvature_m_inv`
7. `topographic_wetness_index`
8. `soil_clay_surface`
9. `soil_sand_surface`
10. `soil_silt_surface`
11. `soil_bdod_surface`
12. `road_distance_m`
13. `waterway_distance_m`
14. `ndvi_pre_event`
15. `ndvi_change_2y`
16. `forest_loss_5y_250m_pct`
17. `merit_upstream_area_km2`
18. `merit_hand_m`
19. `rain_1d_mm`
20. `rain_3d_mm`
21. `rain_7d_mm`
22. `rain_14d_mm`
23. `rain_30d_mm`
24. `soil_moisture_7d_m3m3`
25. `runoff_7d_mm`
26. `runoff_30d_mm`

The final candidate code and artifact have no GLC-FCS30D, MODIS, Dynamic World, or `landcover_pre_event_class` dependency. The old script filename is retained only because earlier audit evidence references it.

## 2023 extreme-margin investigation

The 2023 candidate scored 3,241 cells and retained 586 cells unscored. Margins ranged from -40.8795 to +53.9194. The 20 lowest and 20 highest cells were inspected without clipping or changing values.

- Very negative margins are dominated by road distance. Audited cells reached 26,076 m compared with a development maximum of 13,882 m.
- Very positive margins are dominated by MERIT upstream area. Audited cells reached 11,756.6 km2 compared with a development maximum of 632.0 km2.
- Waterway distance reached 19,184 m compared with a development maximum of 10,535 m.
- NDVI, soil, elevation and terrain fields retain their documented units and plausible physical ranges. No latitude/longitude swap, unit conversion, feature-order or saved-model reload mismatch was found.
- The evidence supports valid but severe national extrapolation more strongly than a simple coordinate or unit error. These margins are not probabilities.

The adopted policy is warning-only: a cell is flagged when any predictor is outside its development min/max or its maximum absolute standardized value exceeds 5. Missing/non-finite cells remain unscored. Valid extremes are neither clipped nor silently excluded.

## Pre-correction record — November 2026 assessment

The latest defensible assessment date tested is **2026-11-22**, with observation intervals ending exclusively at the start of that date. Earth Engine reported IMERG through 2026-11-28 03:30 UTC, but ERA5-Land daily data only through 2026-11-21. Therefore 2026-11-22 is the latest end-exclusive date for which all 7-day and 30-day ERA5 windows were complete at review time.

Completeness checks passed:

- IMERG: 48/48, 144/144, 336/336, 672/672 and 1,440/1,440 half-hourly observations for the 1, 3, 7, 14 and 30-day windows.
- ERA5-Land: 7/7 moisture days, 7/7 runoff days and 30/30 runoff days.
- Landsat annual NDVI: one complete 2025 composite and one complete 2023 comparison composite. NDVI is sampled at the trained 30 m point definition.
- Hansen 2025: loss years 2021-2025 relative to the tree-cover-2000 baseline, calculated inside the trained 250 m buffer definition.
- The meteorological values retain the established 10 km overview sampling; static predictors reuse the unchanged 3,827-cell reference grid.

Final local candidate output:

- planned cells: 3,827
- scored cells: 3,294
- unscored cells: 533
- OOD-warning cells: 741 (19.4% of all cells)
- score quantiles (minimum, 1%, median, 99%, maximum): -43.6537, -23.4445, -1.7700, 1.9501, 52.3205
- saved-model reload parity: absolute tolerance `1e-12`
- automatic publication: disabled

## Pre-correction record — gate decision

The dated extraction, provenance, completeness, minimum scored-cell and reproducibility gates pass. The national extrapolation safeguard does **not** pass cleanly: 741 cells are flagged and the extreme-margin pattern persists. This is a scientific deployment concern, not a reason to modify the frozen acceptance criteria after seeing results.

Consequently:

- the 642 held-out observations were not accessed;
- no final held-out metric was calculated;
- the 26-feature artifact remains a candidate;
- the active 27-feature model was not replaced;
- the active model hash remains `82bc589f8c025ffa25139649de880a4624689cc57ba8c31006478ccdf925e056`;
- no notebook was updated to describe the candidate as final;
- the dashboard, static assessment, Cloudflare, GitHub Actions, Google authentication and publication workflow were not changed.

## Pre-correction record — acceptance review

The bounded final review froze the existing development-evidence rule before any held-out access:

- a complete cell is **sufficiently supported** only when every predictor is within the frozen development minimum/maximum and the largest absolute standardized predictor value is no greater than 5;
- a complete cell outside either boundary is **insufficiently supported for final national publication**;
- its raw margin may be retained for reproducibility and diagnosis, but it must not be presented as an accepted susceptibility result;
- missing/non-finite cells remain unscored;
- neither environmental values nor margins are clipped.

This uses the already documented thresholds and does not select a new rule from held-out performance.

Applying the frozen rule gave:

| Assessment | Complete/scored | Outside development range | Any predictor >5 SD | Any severe OOD | Sufficiently supported |
|---|---:|---:|---:|---:|---:|
| 2023-01-01 | 3,241 | 283 | 493 | 542 | 2,699 |
| 2026-11-22 | 3,294 | 293 | 565 | 617 | 2,677 |

For November 2026, 72 cells exceed 10 standard deviations on at least one predictor. The strongest feature-level findings are waterway distance (208 cells above 5 SD), road distance (202), runoff over 7 days (144), runoff over 30 days (69), and upstream area (20). Upstream area reaches 446 SD and materially dominates some margins.

The existing warning-only policy is therefore rejected for final acceptance. Treating these cells merely as warnings would retain 3,294 scores but would not resolve whether those margins are scientifically supported. Treating them according to the frozen support rule leaves 2,677 November cells, below the predeclared minimum of 3,229.

**Final Stage 1 decision: NO-GO.** The national-support gate fails. Consequently the held-out partition remains unused, the active model remains unchanged, notebooks and FYP documentation are not rewritten to call this candidate final, and experiment cleanup/promotion is not performed.

Resolving this blocker would require a separately justified development-only modelling decision, such as reconsidering the strongly skewed upstream-area representation or narrowing the formal spatial domain. It cannot be resolved by inspecting held-out performance, weakening the OOD rule after observing national predictions, or clipping values.

## Adopted development direction and bounded coverage investigation

The authoritative temporal training contract was subsequently changed to the adopted 26 numerical predictors. Original datasets retain land cover, and the legacy 27-feature active artifact remains recoverable until promotion. The matched groups, targets, frozen folds, 5 km embargo, balanced Linear SVM and fixed `C=1.0` were preserved.

The 533 incomplete November cells were audited from the existing table without repeating Earth Engine extraction:

- ERA5-Land soil moisture and both runoff fields: 371 cells each, with shared land-mask gaps;
- profile and plan curvature: 133 cells each;
- SoilGrids bulk density: 97 cells; clay, sand and silt: 93 each;
- MERIT TWI and upstream area: 81 cells each;
- NDVI change: 34; forest loss: 23; NDVI: 20;
- waterway distance: 14; HAND: 9; road distance: 8.

Missingness overlaps strongly: 264 cells lack exactly three predictors, primarily the three ERA5-Land fields. The most affected tiles include `114_5`, `100_2`, `100_3`, `113_8`, `114_6`, `106_2` and `107_3`, consistent with coastal/boundary and source-mask limitations. No coordinate inconsistency or failed national batch was found. Zero substitution, arbitrary imputation and neighbouring-pixel fabrication were rejected.

Development-only skewness supported a predeclared `log1p` test for upstream area, road distance, waterway distance and 7/30-day runoff. The transformation preserved feature count and ordering semantics, but failed its declared predictive gate:

| Candidate | ROC-AUC | PR-AUC | F1 | Balanced accuracy | ROC-AUC SD |
|---|---:|---:|---:|---:|---:|
| Original 26-feature SVM | 0.791930 | 0.629864 | 0.633080 | 0.713869 | 0.089632 |
| `log1p` 26-feature SVM | 0.773021 | 0.604903 | 0.611715 | 0.696387 | 0.076621 |

The PR-AUC decrease was 0.024961, exceeding the predeclared maximum decrease of 0.02. The transformed model was therefore rejected and was not evaluated on held-out data. The original untransformed 26-feature candidate remains the preferred development artifact.

Both assessments were regenerated from their validated dated tables, without Earth Engine re-extraction: 3,241/3,827 complete cells for 2023 and 3,294/3,827 for 2026. The severe-support limitation remains; promotion and automatic publication remain disabled.

## Pre-correction record — supported-domain assessment

The 22 November 2026 grid was joined to the existing FAO GAUL 2015 level-1 boundaries without modifying coordinates. GAUL left 134 small/coastal cells unassigned; those labels were retained as `Unassigned` rather than fabricated.

| Region | Supported | Severe OOD | Incomplete |
|---|---:|---:|---:|
| Peninsular Malaysia | 1,130 | 146 | 181 |
| East Malaysia | 1,516 | 458 | 262 |
| GAUL-unassigned | 31 | 13 | 90 |

The largest state burdens are Sarawak (929 supported, 317 severe OOD, 126 incomplete), Sabah (586, 141, 132), Pahang (290, 52, 36), Johor (150, 22, 53) and Perak (181, 25, 19). Full state counts are stored in `support_coverage_by_state_2026-11-22.csv`.

Grid connectivity confirms that the supported domain is not a single nationwide surface:

- supported: 28 connected components; largest component 1,418 cells (53.0%); 11 singletons;
- severe OOD: 183 components; largest 110 cells (17.8%); 115 singletons;
- incomplete: 158 components; largest 51 cells (9.6%); 94 singletons.

The gaps are therefore geographically fragmented, particularly across East Malaysia and coastal/boundary locations. A selectively displayed research map is defensible only when severe-OOD and incomplete cells are visibly masked and the result is not described as complete national publication.

## Final missing-data recovery decision

No recovery was applied because the available alternatives change feature definitions or fabricate values:

- ERA5-Land gaps follow the product land mask. Nearest-land or polygon-average substitution would change the trained point-sampling definition.
- 107 curvature gaps are explicitly `FLAT_BELOW_0.5_DEG`; the established quadratic implementation returns undefined curvature below this slope because its curvature equations are unstable as the gradient approaches zero. Assigning zero would change the definition. A further 26 cells lack a valid 5x5 SRTM window.
- Same-source soil diagnostics exist for only 9 texture cells and 11 bulk-density cells, and they come from a diagnostic extraction path rather than the accepted predictor source contract.
- MERIT gaps are source-mask limitations. Nearest-pixel filling would change point-based hydrological representation.

These cells remain unscored.

## Pre-correction record — research and deployment scope

- **A — recommended for the FYP research presentation:** retain the nationwide research objective, but display predictions only for the 2,677 supported cells and explicitly mask 617 severe-OOD and 533 incomplete cells. This is scientifically transparent but does **not** pass the original nationwide publication gate.
- **B — possible only with supervisor approval:** formally narrow the validated prediction domain. This could support a different research claim, but it does not satisfy the existing nationwide acceptance criterion and requires the methodology and evaluation scope to be frozen before held-out access.
- **C — required for the active deployment now:** retain the original 27-feature active model until additional independent labelled observations or an approved restricted domain resolves support. This preserves the current deployment gate and rollback position.

Accordingly, the preferred 26-feature model remains a development candidate, the held-out observations remain unused, and automatic temporal publication remains disabled.

## Consolidated implementation verification — 30 November 2026

This section supersedes the earlier implementation-status statements above. Earlier modelling experiments remain historical evidence and were not repeated. No held-out evaluation, candidate refitting, active-model replacement or public research publication was performed.

### Notebook implementation and execution

The existing notebooks were edited directly; numbering and filenames were preserved. The affected read-only cells were executed as Python cell source in the existing backend environment, with actual stdout saved into notebook outputs. This was direct cell execution, not a full Jupyter-kernel Run All; IPython/nbclient are not installed. All four notebook JSON documents and every code cell passed syntax validation.

| Notebook | Existing sections updated | Executed code cells (zero-based) | Result |
|---|---|---|---|
| 02 Environmental Feature Engineering | Section 6, Section 8, handover and final contract check | 49 | 1,287 corrected development observations; required January 2022 OSM sidecar and exact 26-feature contract verified |
| 03 Background Sampling | Section 8 authoritative read-only handover | 20 | Corrected loader used; IDs, coordinates, labels and 1:2 groups preserved; no dataset overwrite or background regeneration |
| 04 Model Training | Section 5.4 frozen SVM; historical comparison labels; retraining default disabled | 19 | Saved candidate loaded; reference-score parity within 1e-12; corrected saved development metrics displayed |
| 05 Model Export and Susceptibility Inference | Sections 1–6 | 2, 4, 6, 8, 10, 12 | Actual dated national assessments, source provenance, support/category counts, transitions, API discovery and publication gate displayed |

Notebook 05 was executed again after genuine live generation of the 24 November assessment. Historical extraction, background generation, algorithm comparisons and held-out evaluation cells were deliberately not executed. The changed legacy training-helper flag was syntax-validated, not used to run legacy training. Historical/source cells remain available for reproducibility; they are not an instruction to repeat those experiments.

### Model and national inference

Frozen candidate: `outputs/model_evaluation/modis_replacement_candidate/temporal_linear_svm_candidate.joblib`.

Verified SHA-256: `d4b2561b1357ab2d4a085736e8b25daf06ac9dbf4d0dc22e43a94746557aa3da`.

Ordered features remain the 26 names in `metadata.json`, with signature `27cd72f449717b59`, balanced linear SVC, C=1.0 and threshold 0. Corrected development evidence remains ROC-AUC 0.796094 (SD 0.074329), average precision 0.632624, precision 0.572802, recall 0.757576, F1 0.647217 and balanced accuracy 0.729021. These are saved geographic development-validation metrics, not new CV runs or held-out results.

Active static artifact verified at `dfe580544f6cc1f1b401673db03d6607c355ec6eaaceadc02a871909f17f4868` (19 features). Active legacy temporal artifact verified at `82bc589f8c025ffa25139649de880a4624689cc57ba8c31006478ccdf925e056` (27 features).

The initial live check returned no change at 22 November. A later live check found IMERG through **29 November 2026 02:30 UTC** and ERA5-Land daily through **23 November 2026 00:00 UTC**. The latter permitted the end-exclusive **24 November 2026** assessment. It was genuinely extracted, scored, fully validated in staging and installed at `app/backend/temporal_data/2026-11-24-10000`. Completion was **30 November 2026 07:59:02 UTC / 15:59:02 MYT**. Annual NDVI and forest-loss values were reused from 22 November with recorded source-table hash and matching annual provenance. A subsequent real `--latest` run returned successful no-change at 24 November.

| Date | Complete | Supported | Severe OOD | Incomplete | Lower | Moderate | Higher | Not assessed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2023-01-01 | 3,241 | 2,857 | 384 | 586 | 1,807 | 141 | 909 | 970 |
| 2026-11-22 | 3,294 | 2,824 | 470 | 533 | 2,172 | 114 | 538 | 1,003 |
| 2026-11-24 | 3,294 | 2,849 | 445 | 533 | 2,196 | 107 | 546 | 978 |

Latest support is **74.4447%**. The frozen 3,229-supported-cell gate still fails, now by **380 cells**. Earlier metadata documenting the November 22 gate is retained as dated evidence. The annual compatibility cap remains 31 December 2026.

Inference now uses an OS-backed single-writer lock, typed source-incompleteness errors, structured refresh status, finite JSON values and full pre-install validation. Validation reconciles all grid IDs, geometries, tile inventories, model hashes, feature order, table/export values, counts, frozen support decisions, model scores and unsupported masking. Nine Python tests passed, covering valid/missing/duplicate/misaligned timestamps, concurrent writers, staging success, rejected staging, previous-state preservation, corrupted/missing tiles, exposed unsupported scores, annual reuse, optional-cover rollback, incident persistence and migration. Synthetic future-date fixtures were temporary and removed; they were not authoritative assessments.

### Environmental scheduling and restricted research storage

Live Cloudflare evidence showed successful `python_dispatch` and `python` jobs for **2026-11-30T06:00:00.000Z**, one attempt each. [GitHub run 15](https://github.com/tzee27/fyp_landslide/actions/runs/46363364764) succeeded after the Cloudflare dispatch at 06:00:40 UTC. Publication completed at 06:02:16 UTC; all **30** public environmental artifacts were downloaded and SHA-256 verified. This is scheduled environmental-refresh evidence beyond manual run 14.

The existing workflow now contains opt-in private restore, frozen-model preflight, `--latest` inference and private publication steps. It preserves WIF and the existing scheduler/concurrency group. Required frozen inputs are restored from persistent private state, not assumed to survive on a previous runner. A new minimal `development_support.json` contains only the 1,287-development-row min/max bounds and frozen provenance, avoiding transfer of held-out predictor tables. Its SHA-256 is pinned in the workflow: `f80ca7cc901e0eb6984b9d32c99c2e3c3078f260461b182fc398ae60bc8639f4`.

Authenticated `/research/*` routes and separate D1 tables prevent private manifests and blobs from being read through public environmental endpoints. Compressed streams are chunked at 850,000 bytes; content-addressed storage retains dated history without duplicate objects. The isolated Python round trip passed for 356 files / 359 unique chunks using in-memory transport, with no external writes. Eight Worker tests passed, including unauthorised access, public/private blob separation, publication conflict and scheduler ownership/retry handling.

Measured gzip level-6 assessment totals: 2023-01-01 **3,681,630 bytes** (largest file 882,103); 2026-11-22 **3,691,319 bytes** (886,373); 2026-11-24 **3,685,366 bytes** (884,100). No paid service or R2 binding was enabled.

Dynamic World failure rolls back only its own generated files, preserves previous source dates and reports stale/failed component status. Independent environmental work can continue; required temporal failures still prevent assessment completion. Publication requests retry transient transport/server/rate-limit errors with bounded delays; scheduler attempts are capped and configuration-blocked failures stop repeat dispatch until explicitly retried after repair. The daily PNG writer now supplies its actual EPSG:3857 CRS and transform; actual browser overlay alignment remains unverified.

**Not deployed or live-tested:** the new private research Worker routes/tables, initial private seed and hosted research inference steps. `RESEARCH_TOKEN` is absent from the local environment. Exact setup is documented in `app/deploy/CLOUD_REFRESH.md`: apply additive tables, deploy reviewed Worker code, provision the dedicated Worker/GitHub/backend secret, seed verified private state, then enable `ENABLE_RESEARCH_REFRESH` and observe a scheduled research run. Public environmental success does not prove that these new steps ran.

### Dashboard and incident workflow

Explorer uses the existing DataProvider refresh cycle for assessment discovery. Tile loads are pinned to date/model version and committed only when the entire requested batch succeeds; the previous map survives failures. Cell requests carry the same model version, with backend 409 rejection of mismatches. Refresh state and separate environmental versus susceptibility timing are displayed; unsupported counts and model version accompany the dated research map.

The frontend production build passed. The actual local backend and frontend were started. HTTP runtime checks passed for static (3,466 scored), historical temporal, November 22 and latest November 24 coverage; supported/severe-OOD/incomplete cell details; masking; model-version mismatch rejection; and preview disabled by default.

**Browser interaction, screenshots, colour/legend appearance, map navigation and actual overlay alignment are not verified.** The browser access host was unavailable. Automatic approval review rejected inspecting the existing Chrome “Documentation Review” window because it could reveal unrelated private content. Permission to use that window was requested; no screenshot was fabricated or substituted.

Reviews now persist their original lead snapshot, approval timestamp, evidence, provenance and duplicate-review flag in the existing SQLite database. Legacy rows migrate additively and remain visible even if their source lead disappears; unavailable historical timestamps/evidence are explicitly left unavailable. Tests passed for retained approvals, duplicate-ID rejection, valid Malaysia coordinates, outside-boundary rejection and legacy migration. Actual approved records were not modified by tests.

The existing cloud-following loop now ingests unapproved cloud leads into the same review database, retaining source IDs and provenance. Similar-locality/date records are flagged as possible overlaps without automatic occurrence merging. Remote review requires a configured reviewer credential; local default review is loopback-only. Actual cloud-to-local ingestion awaits a configured running follower; isolated ingestion passed.

Read-only incident matching finds the national cell and latest eligible pre-occurrence research assessment, preserving support status, category, accepted margin, model/date and an Explorer link. It conservatively compares completion time against the start of the occurrence day in Malaysia time. An isolated check matched an existing supported cell to November 24 and correctly labelled a November 25 incident retrospective/availability-unknown because the assessment was generated on November 30. No score, frozen sample or model is changed by incident approval.

### Changed files, cleanup and remaining restrictions

Implementation edits in this continuation:

- `.github/workflows/environment-refresh.yml`
- `notebooks/02_Environmental_Feature_Engineering.ipynb`, `03_Background_Sampling.ipynb`, `04_Model_Training.ipynb`, `05_Model_Export_and_Susceptibility_Inference.ipynb`
- `app/backend/temporal_national.py`, `validate_modis_replacement.py`, `national_api.py`, `cloud_publication.py`, `export_daily_map.py`, `incident_updates.py`, `test_incident_updates.py`
- `app/backend/test_temporal_national.py` — minimal new regression file needed for the previously untested staging/timestamp/annual-reuse branches
- `app/frontend/src/hooks/useNationalAssessment.ts`, `src/pages/Explorer.tsx`, `src/components/CloudRefresh.tsx`
- `app/deploy/collector/schema.sql`, `src/artifacts.js`, `src/schedule.js`, `test/schedule.test.js`, and `app/deploy/CLOUD_REFRESH.md`
- `outputs/model_evaluation/modis_replacement_candidate/development_support.json` — minimal frozen development-only cloud dependency
- This existing audit; genuine new dated assessment directory and structured `app/backend/temporal_data/refresh.json`.

The running application's normal environmental refresh also updated existing observation/source-availability and Dynamic World cache files. Pre-existing uncommitted work was preserved. No commit, push or deployment was performed.

Removed obsolete behaviour: Notebook 05's static-pilot publish calls were replaced by read-only national temporal verification; Notebook 03's final temporal handover no longer reuses stale integrated OSM values; failed tile batches no longer replace a complete map; approved inventory no longer depends on the current collection snapshot; CloudRefresh no longer owns a duplicate polling timer.

Deleted the task-only `.notebook_update.py` (9,917 bytes), generated `app/backend/__pycache__` (298,100 bytes), and the failed-test-only `C:\Users\User\AppData\Local\Temp\tmpa98azq5_` directory (20,480 bytes), recovering **328,497 bytes** at cleanup. Python caches can regenerate during subsequent runtime checks. Temporary inference fixtures and private-restore staging were managed by temporary directories and removed. Required original datasets, OSM sidecar, frozen partitions, candidate, active models, historical assessments and scientific comparison evidence remain.

No dependency-uncertain research artifact was deleted. Exact candidates for a separate deletion review are `app/backend/dynamic_world_sensitivity.py`, `landcover_harmonisation.py`, `modis_landcover_feasibility.mjs`, `prepare_modis_replacement_points.mjs`, `outputs/dynamic_world_sensitivity/` and `outputs/landcover_harmonisation/`. These pre-existing experiments may still underpin retained audits; deleting them automatically would exceed the verified-disposable scope.

Final held-out evaluation still requires explicit authorisation. The publication gate remains failed. Active-model promotion and operational publication remain disabled. New research generation is demonstrated locally; private hosted execution and real browser acceptance remain the principal external verification requirements.
