# Malaysia Landslide FYP - consolidated scientific and implementation status

Reviewed: 1 December 2026, Malaysia time. This current-status section supersedes the earlier running progress entries. Historical scientific comparison evidence is retained below and in its existing authoritative artifacts.

## Current research status

- Frozen corrected candidate: balanced linear-kernel SVC, C=1.0, threshold zero, 26 ordered numerical predictors, median imputation and fitted scaling, January 2022 OSM nearest-line distances. No model was fitted or selected again during this consolidation.
- Candidate SHA-256: `d4b2561b1357ab2d4a085736e8b25daf06ac9dbf4d0dc22e43a94746557aa3da`.
- Development: 1,287 observations (429 landslide, 858 background), original matched groups and three frozen geographic folds with minimum 5 km embargo. Static: unchanged 1,308 development observations / 19 predictors.
- All 27 protected file hashes captured before consolidation match afterward, including comparison CSVs, original modelling datasets, partition manifest, corrected development network sidecar, terrain/enhancement inputs, candidate metadata/support reference and all three model artifacts. Active static and legacy temporal reload parity passed.
- Corrected comparison unchanged: SVM ROC-AUC 0.796094 / AP 0.632624; LR 0.790104 / 0.627146; LightGBM 0.734290 / 0.608154; XGBoost 0.716416 / 0.577352; RF 0.695201 / 0.541146. SVM remains preferred on ranking metrics; LR has slightly higher recall, F1 and balanced accuracy. No claim of statistical superiority or best performance on every metric.

| Validated saved assessment | Supported | Severe OOD | Incomplete | Lower | Moderate | Higher | Not assessed |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2023-01-01 | 2857 | 384 | 586 | 1807 | 141 | 909 | 970 |
| 2026-11-22 | 2824 | 470 | 533 | 2172 | 114 | 538 | 1003 |
| 2026-11-24 | 2849 | 445 | 533 | 2196 | 107 | 546 | 978 |

Actual discovery of completed local coverage/tile provenance still resolves 24 November as latest; no newer local assessment exists. No new inference was run. The grid remains 3,827 cells and the operational publication gate remains 3,229 supported cells: shortfall 380. Frozen metadata's older national-status string is historical bootstrap evidence; Notebook 05 and runtime discovery use validated coverage for volatile current status. Immutable metadata was deliberately not rewritten, preserving private restore compatibility.

## Reserved testing and prepared one-time academic protocol

Identity/label/partition-only validation confirms 642 reserved observations: 214 landslide and 428 matched background. Membership SHA-256: `bd297c3ad8a00ff06c288fca2f9fc786df9a9a92550ad0c000233e97d0baa76a`. No held-out predictor distributions, corrections, scores or metrics were generated. Existing `heldout_model_comparison.csv` is historical benchmark evidence without corrected candidate provenance, and is not used as corrected final testing evidence.

The exact pinned archive `app/backend/pilot_data/malaysia-singapore-brunei-220101-free.shp.zip` was verified against its original receipt (360,854,570 bytes; SHA-256 `a17c9ace7bb2c0a5af50ec30ad7a8d4b5bcb9a3642164479c1684f19544f13a8`). Prepared correction reuses `pilot_environment.sample_network`, existing nearest-line geometry, EPSG:3857 distances and coordinate handling. It writes only `data/processed/features/temporal_network_2022_heldout.csv` after authorization, never extends or overwrites the frozen development sidecar. That held-out file has not been created.

The existing `validate_modis_replacement.py` now provides membership validation, authorization guard, deterministic correction and one-time frozen evaluation. Normal notebook execution calls `academic_evaluation(execute=False)`, which reports pending or loads provenance-verified saved results. The approved execution would score every complete reserved observation, including severe OOD, and separately report frozen supported-subset performance; incomplete records are not silently imputed or excluded without denominator/class counts. ROC-AUC, AP, accuracy, precision, recall, F1, balanced accuracy, specificity, confusion matrix and curve coordinates are prepared. Empty/single-class metrics are explicit nulls with reasons. Notebook 04 renders saved ROC/PR curves only when real approved results exist.

**Remaining scientific action:** explicitly approve protocol `frozen-26-svm-one-time-academic-holdout-v1`. Only then record the user's authorization, timestamp and frozen SHA in `outputs/model_evaluation/final_common_features_v1/academic_heldout_authorization.json`, and call `academic_evaluation(execute=True)` once. A lock prevents concurrent evaluations. Saved result provenance validates model, membership, network sidecar and training inputs. No authorization record or result has been created. No tuning follows the result. Academic evaluation does not waive operational acceptance, promote a model or regenerate maps.

## Environmental overlay diagnosis and correction

Initial local `public/data` and `dist/data` registries both contained only 18 November; stale production files were a vulnerability but were not the sole observed cause. Cached eligible observations already supported rainfall through 28 November and daily moisture/runoff through 23 November. The existing public cloud publication also contained those rasters, while the local FastAPI process had no CLOUD_REFRESH_URL configured. Thus local raster restoration was missing, and the old one-shot registry hook could remain stale. Explorer additionally reused the last enabled layer's metadata across different factors.

| Display factor | Previous local raster | Verified latest restored raster |
|---|---|---|
| Rainfall - GPM IMERG V07 | 2026-11-18 | 2026-11-28 |
| Surface moisture - ERA5-Land daily | 2026-11-18 | 2026-11-23 |
| Surface runoff - ERA5-Land daily | 2026-11-18 | 2026-11-23 |

The already published public release was restored using the existing digest-verified path; no new raster computation or workflow dispatch was needed. The local launcher now defaults to the existing public cloud follower URL, with explicit environment override supported. FastAPI was restarted with that URL. Its existing follower subsequently discovered and installed a newer release automatically. Dynamic registry and PNG reads now use `/api/environmental-maps/` from the refreshed public directory, independent of the built dist/data copy. Versioned image requests reject stale versions with 409, avoiding falsely cached same-date replacements. Restricted research files are not permitted by this endpoint.

The existing exporter stages/validates both West/East images, commits the pair before its registry and rolls back on install failure. Validated national observations, exact source slots and coverage requirements remain. A fingerprint of observations, processing status and scale detects same-date revisions; unchanged valid content is reused. Each factor has independent updated/no-change/source-unavailable/stale/failed outcomes and bounded transient retries. Public restoration validates complete PNG pairs and hashes before any installation, with rollback and a shared reader/writer lock. Required model-input failure remains independent and blocks inference.

Explorer's per-factor source, date, units, colors, processing status and version now derive from that factor. Latest mode follows validated registry updates through the existing dashboard refresh cycle; explicit historical selections stay pinned and available dates populate the selector. New image sources stay hidden until the requested sources load; previous layers and displayed metadata survive failure. Unchanged URLs reuse image cache. The observation date is distinct from susceptibility date.

Observation-source behavior remains: rainfall always uses IMERG; only moisture/runoff expose latest eligible / daily / hourly-derived options. Latest selects the newer eligible regional cached date, with ties favoring daily. Hourly moisture averages 24 hours; runoff sums interval-ending observations from 01:00 through next midnight. Recent-day diagnostics use intervalEndDays for runoff, and the source timestamp query now includes the following midnight. No hourly-derived source enters the frozen model.

## Existing notebooks and actual execution

| Notebook | Modified existing sections | Actual kernel execution in this consolidation |
|---|---|---|
| 01 | Setup and Section 11 export guard; original methodology retained | Cells 1, 24; read-only hashes and existing inventory summary |
| 02 | Extraction/diagnostic switches disabled; explicit global regeneration guard through completed extraction cells; authoritative handover | Cells 2, 49; saved corrected inputs only |
| 03 | Sampling/extraction/export guard; Section 9 corrected development-only EDA | Cells 2, 20, 22; existing summary, coverage, distributions, static land-cover context and 26-predictor correlation paths refreshed |
| 04 | Removed unused search imports/grids; saved fold/mean/SD reconciliation; academic guard inside Section 6 | All 12 existing code cells: 2,4,6,8,10,11,13,15,17,19,21,23; result-loading mode, zero fits |
| 05 | Dynamic validated dates, separate susceptibility/support maps, state/regional coverage, transitions and standardized contributions, current status | All six existing code cells: 2,4,6,8,10,12; saved tiles only |

Execution used real Jupyter kernels through nbclient. No Run All claim is made for Notebooks 01-03; their unaffected earlier outputs remain historical saved evidence. Plotting dependencies matplotlib/geopandas were installed in the existing environment. Notebook JSON and Python syntax were checked. Two verification defects (state-name lookup and a frontend TypeScript union) were corrected; affected cells/build were rerun. Boundary-mismatched cells remain explicitly unassigned instead of being attributed arbitrarily to a state.

Current generated maps: `outputs/model_evaluation/modis_replacement_candidate/national_susceptibility_map.png` and `national_support_map.png`; coverage: `support_coverage_by_state.csv`. Actual rendered susceptibility was visually inspected. The historical dated support figure/table remain reproducibility evidence. Existing Notebook 03 figure/CSV paths were overwritten with corrected development-only data; no new experiment directory was created. Historical-to-latest stored margin changes match coefficient-times-standardized-feature changes within 1e-9; contributions describe model arithmetic, not causality.

## Dashboard, verification and deployment

The existing model-evaluation consumer now supplies all five algorithms for both static and corrected temporal branches, with ROC-AUC SD, AP and classification metrics. Independent academic testing is explicitly pending; historical results are not substituted. Six original dashboard tests plus environmental, incident and seven consolidation tests passed: 20 total. Tests cover authorization-before-predictor-read, synthetic undefined metrics, second-file rollback, same-date revisions/no-change reuse, permanent-failure preservation, invalid cloud pair rollback, content-version rejection and interval-ending diagnostics. Candidate/static/legacy reload checks and protected hashes passed. Final production build passed with the existing bundle-size advisory; no unrelated bundling redesign was made.

Actual HTTP checks returned 200 for health, dashboard, live registry, both regional PNGs for all three latest factors, and latest research coverage (24 November / 2,849 supported). Browser UI in the authorized existing Chrome window confirmed latest rainfall (28 November), latest moisture (23 November), explicit historical runoff (18 November), and all ten comparison rows plus pending academic status. One real comparison screenshot is `outputs/documentation/explorer/model-comparison-current.png`; it precedes a subsequent punctuation-only correction. Earlier real static/historical/latest map and outage screenshots remain in that directory. The final native browser pipe became unavailable, so latest-runoff UI, source-selector interaction, new-release arrival during an open tab, and a fresh Incident Monitor/static/historical/latest full UI sweep were not all reverified in this consolidation. API/regression checks cover their applicable data paths; no browser result is fabricated.

Local implementation is complete; public cloud data was consumed, not republished. No Worker redeployment, secrets, IAM changes, paid infrastructure or private upload occurred. Deploy the reviewed application/workflow changes through the normal process, route `/api/environmental-maps/` to FastAPI, and set CLOUD_REFRESH_URL for manually launched services. `app/deploy/CLOUD_REFRESH.md` documents these changes and the unchanged private research prerequisites. Private research deployment/credentials remain an external dependency; no claim of newly deployed hosted safeguards is made.

## Cleanup and retained historical evidence

No duplicate notebook was found; Notebook 06 is a distinct environmental data-preparation notebook and was retained. No installed dependency directory was cleaned. Candidate metadata, original samples/held-out split, correction sidecar, historical ZIP, support reference, static grids, all dated assessments, annual caches, incident evidence and cloud configuration remain.

The four tracked experimental scripts `app/backend/dynamic_world_sensitivity.py`, `landcover_harmonisation.py`, `modis_landcover_feasibility.mjs`, `prepare_modis_replacement_points.mjs`, and tracked directories `outputs/dynamic_world_sensitivity/`, `outputs/landcover_harmonisation/` were retained: the scripts reference one another and their outputs document rejected source experiments. Exact deletion proposal is those six paths only after the supervisor confirms that the retained audit summaries are sufficient and the source-level reproducibility evidence is no longer required. None was deleted automatically.

Historical interpretation retained: land-cover replacement/harmonisation and log1p alternatives were investigated previously and were not adopted. Categorical land cover remains excluded only from the corrected temporal model; it remains relevant to static modelling, screening and visualization. No experiment was repeated during consolidation. Original 27-feature comparison evidence remains in `historical_27_feature_results.zip`, which the exporter still reads for legacy feature-contract provenance.

Last observed automatic public synchronization: `2026-11-30T18:00:00.000Z`, published `2026-11-30T18:03:05.645Z`.

## Preserved final comparison evidence

The following numerical evidence is unchanged from the completed bounded comparison; it was loaded and reconciled, not recomputed by training.

### Existing configurations reused

Seed 2026 throughout. Logistic Regression: balanced weights, max_iter=3500, scaled numerical inputs, C by folds 1/2/3 = 1.0/0.03/1.0. Random Forest: 250 trees, balanced_subsample, n_jobs=2, min_samples_leaf=10 throughout, max_depth=8/8/5. XGBoost: 200 trees, hist, logloss, scale_pos_weight=2, n_jobs=2; fold (depth, learning rate, min_child_weight) = (2,0.07,5), (2,0.03,15), (3,0.03,15). Linear SVM: linear kernel, balanced weights, scaled numerical inputs, C=1.0 for all folds. LightGBM: binary GBDT, 150 trees, learning_rate=0.05, max_bin=127, balanced weights, subsample=colsample_bytree=1, n_jobs=2; depth=3 and leaves=7 throughout, (min_child_samples, reg_lambda)=(30,5),(30,5),(15,1). Other estimator defaults are recorded by the pinned execution versions below.

The four comparator configurations reuse original training-only inner-fold selections separately for each outer fold. There is no corrected inner-search score: temporal inner_roc_auc is intentionally empty, not copied from historical results. SVM was rerun only to obtain all required metrics consistently; its fold ROC-AUC matches the frozen candidate evidence within 1e-6.

Execution versions: Python 3.14.2, scikit-learn 1.9.1, XGBoost 3.4.1, LightGBM 4.7.0. Missing XGBoost/LightGBM and notebook execution dependencies were installed in the existing backend environment. Historical runtime versions are not established by these archived CSVs, so before/after differences cannot be attributed solely to features.

### Corrected temporal means and ROC-AUC SD

All values are unweighted means across three geographic folds; SD uses ddof=1. AP is sklearn average_precision_score, not trapezoidal PR area. Existing pr_auc CSV column names remain for dependency compatibility. Classification thresholds are margin 0 for SVM and probability 0.5 for the other classifiers.

| algorithm | roc_auc_mean | roc_auc_sd | pr_auc_mean | accuracy_mean | precision_mean | recall_mean | f1_mean | balanced_accuracy_mean | train_validation_auc_gap_mean |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LinearSVM | 0.796094 | 0.074329 | 0.632624 | 0.719503 | 0.572802 | 0.757576 | 0.647217 | 0.729021 | 0.081094 |
| LogisticRegression | 0.790104 | 0.080062 | 0.627146 | 0.720280 | 0.567626 | 0.771562 | 0.650536 | 0.733100 | 0.081861 |
| LightGBM | 0.734290 | 0.055233 | 0.608154 | 0.689200 | 0.529247 | 0.610723 | 0.565268 | 0.669580 | 0.252944 |
| XGBoost | 0.716416 | 0.065643 | 0.577352 | 0.662782 | 0.493466 | 0.606061 | 0.543340 | 0.648601 | 0.254917 |
| RandomForest | 0.695201 | 0.076833 | 0.541146 | 0.689977 | 0.540666 | 0.482517 | 0.508410 | 0.638112 | 0.290148 |

### Actual fold-level metrics

| algorithm | outer_fold | roc_auc | pr_auc | accuracy | precision | recall | f1 | balanced_accuracy | train_roc_auc | train_validation_auc_gap |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LinearSVM | 1 | 0.786664 | 0.596864 | 0.680653 | 0.512931 | 0.832168 | 0.634667 | 0.718531 | 0.891684 | 0.105019 |
| LinearSVM | 2 | 0.874688 | 0.764081 | 0.815851 | 0.710526 | 0.755245 | 0.732203 | 0.800699 | 0.823252 | -0.051436 |
| LinearSVM | 3 | 0.726930 | 0.536927 | 0.662005 | 0.494949 | 0.685315 | 0.574780 | 0.667832 | 0.916629 | 0.189698 |
| LogisticRegression | 1 | 0.795638 | 0.611448 | 0.694639 | 0.525862 | 0.853147 | 0.650667 | 0.734266 | 0.893701 | 0.098063 |
| LogisticRegression | 2 | 0.867255 | 0.755339 | 0.808858 | 0.687117 | 0.783217 | 0.732026 | 0.802448 | 0.807393 | -0.059862 |
| LogisticRegression | 3 | 0.707418 | 0.514651 | 0.657343 | 0.489899 | 0.678322 | 0.568915 | 0.662587 | 0.914800 | 0.207381 |
| LightGBM | 1 | 0.775368 | 0.593415 | 0.689977 | 0.526042 | 0.706294 | 0.602985 | 0.694056 | 0.989647 | 0.214279 |
| LightGBM | 2 | 0.671500 | 0.624098 | 0.652681 | 0.480000 | 0.503497 | 0.491468 | 0.615385 | 0.973580 | 0.302080 |
| LightGBM | 3 | 0.756003 | 0.606949 | 0.724942 | 0.581699 | 0.622378 | 0.601351 | 0.699301 | 0.998476 | 0.242473 |
| XGBoost | 1 | 0.766712 | 0.593069 | 0.699301 | 0.536458 | 0.720280 | 0.614925 | 0.704545 | 0.993141 | 0.226428 |
| XGBoost | 2 | 0.642159 | 0.581105 | 0.601399 | 0.416667 | 0.489510 | 0.450161 | 0.573427 | 0.937168 | 0.295009 |
| XGBoost | 3 | 0.740379 | 0.557881 | 0.687646 | 0.527273 | 0.608392 | 0.564935 | 0.667832 | 0.983692 | 0.243313 |
| RandomForest | 1 | 0.761626 | 0.564612 | 0.696970 | 0.545455 | 0.545455 | 0.545455 | 0.659091 | 0.990773 | 0.229146 |
| RandomForest | 2 | 0.611057 | 0.483308 | 0.668998 | 0.503817 | 0.461538 | 0.481752 | 0.617133 | 0.977411 | 0.366354 |
| RandomForest | 3 | 0.712920 | 0.575516 | 0.703963 | 0.572727 | 0.440559 | 0.498024 | 0.638112 | 0.987864 | 0.274944 |

### Selection and historical comparison

Linear SVM remains the preferred frozen research model: it ranks first by mean ROC-AUC and AP and has a substantially smaller mean training-validation AUC gap than the tree ensembles. Its ROC-AUC advantage over LR is 0.005991 and AP advantage 0.005478. LR has slightly higher accuracy, recall, F1 and balanced accuracy. Three folds do not establish statistical superiority, and SVM does not dominate all metrics. LightGBM has lower ROC-AUC variability but lower mean discrimination. No model is promoted automatically.

| algorithm | roc_auc_mean_26 | pr_auc_mean_26 | roc_auc_mean_historical27 | pr_auc_mean_historical27 | roc_auc_delta |
| --- | --- | --- | --- | --- | --- |
| LinearSVM | 0.796094 | 0.632624 | 0.782206 | 0.614516 | 0.013888 |
| LogisticRegression | 0.790104 | 0.627146 | 0.777454 | 0.611572 | 0.012649 |
| LightGBM | 0.734290 | 0.608154 | 0.722195 | 0.585946 | 0.012095 |
| XGBoost | 0.716416 | 0.577352 | 0.708657 | 0.549981 | 0.007759 |
| RandomForest | 0.695201 | 0.541146 | 0.685771 | 0.504976 | 0.009430 |

The historical comparator used 27 temporal predictors, categorical land cover, superseded OSM distances, and prior nested selection. The corrected comparison removes land cover, replaces OSM distances and reuses fold-selected configurations without re-tuning. Historical SVM fold 2 used C=0.03; corrected SVM uses C=1.0 throughout. These are methodological differences, not a controlled one-variable ablation. Static historical nested results are displayed separately and cannot establish a paired static-versus-temporal feature effect.

### Unchanged static results

| algorithm | roc_auc_mean | roc_auc_sd | pr_auc_mean | accuracy_mean | precision_mean | recall_mean | f1_mean | balanced_accuracy_mean |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LogisticRegression | 0.776603 | 0.064106 | 0.618409 | 0.698803 | 0.533862 | 0.729066 | 0.611821 | 0.706369 |
| RandomForest | 0.675404 | 0.104386 | 0.512950 | 0.690285 | 0.527924 | 0.497056 | 0.497108 | 0.641978 |
| XGBoost | 0.713693 | 0.066309 | 0.541314 | 0.679510 | 0.510222 | 0.554558 | 0.527829 | 0.648272 |
| LinearSVM | 0.790056 | 0.056284 | 0.642515 | 0.701123 | 0.537954 | 0.742875 | 0.619580 | 0.711561 |
| LightGBM | 0.710220 | 0.057270 | 0.534278 | 0.665050 | 0.491673 | 0.570524 | 0.520031 | 0.641419 |

All static fold columns and summary values were checked against the original archived data (numerical tolerance 1e-14 for CSV float round-trip). Original CSV bytes are preserved in the archive. No static fitting or preprocessing change occurred.


## Actual disposable cleanup

- C:\landslide_fyp\.consolidate_notebooks.py: 12558 bytes removed.
- C:\landslide_fyp\.execute_consolidation.py: 1014 bytes removed.
- C:\landslide_fyp\.consolidation_state.json: 3915 bytes removed.
- C:\landslide_fyp\.cloud_overlay_check.json: 5178 bytes removed.
- C:\landslide_fyp\app\backend\__pycache__: 387033 bytes removed.

Total recovered: 409698 bytes. Python caches may regenerate during normal application use.
