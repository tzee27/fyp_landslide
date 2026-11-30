# MODIS temporal replacement validation gate — 29 November 2026

## Decision

The final active selection remains the existing 27-feature GLC-FCS30D temporal Linear SVM. The MODIS model failed the predeclared stability requirement. A bounded 26-feature, land-cover-free model passed the development-only performance and stability criteria, but it was not promoted because a complete, dated November 2026 national predictor export is not yet available and its 2023 national score maximum increased to 53.92. The held-out partition was therefore not spent. The active model, static susceptibility assessment, backend loading path and cloud publication workflow remain unchanged.

## Predeclared replacement criteria

Before testing the land-cover-free alternative, the replacement gate was frozen in `acceptance_criteria.json`. Relative to the controlled GLC-FCS30D Linear SVM, a candidate could lose no more than 0.02 mean ROC-AUC, 0.02 mean PR-AUC, 0.03 mean F1 or 0.03 mean balanced accuracy; no fold could lose more than 0.05 ROC-AUC; ROC-AUC standard deviation could increase by no more than 0.02; all three folds and the 5 km embargo had to remain valid; historical national coverage had to be at least 3,229/3,827; reload parity had to pass at `1e-12`; and dated source provenance had to be available. Temporal availability was permitted to break a tie only after every required gate passed. These are pragmatic replacement criteria, not a statistical non-inferiority claim.

## Exact-year development extraction

- Earth Engine input asset: `projects/fyp-landslide-malaysia/assets/modis_temporal_development_minimal_20261129`.
- Input asset fields were limited to `sample_id`, `longitude`, `latitude` and `required_modis_year`.
- Earth Engine export task: `LMWT6YECOM7423ZDKEJDAY6V`; phase `Completed`; runtime 6 seconds; one attempt.
- Source collection: `MODIS/061/MCD12Q1`; nominal resolution 500 m.
- 1,287 of 1,287 unique development sample IDs were returned. No IDs were added or removed.
- Every `source_year` equals its `required_modis_year`; required years span 2003–2021. No newer year was substituted.
- `LC_Type1` and `LC_Prop2` classifications are present for all rows. Assessment metadata are masked for one `LC_Prop1_Assessment` row and 38 `LC_Prop2_Assessment` rows.
- QC codes are 0 for 1,243 rows, 4 for 1 row, 8 for 6 rows and 9 for 37 rows. Returned rows therefore must not be described as uniformly reliable.
- The 420 `Unassigned` state rows were retained without coordinate changes. They comprise 118 COOLR rows, 22 GFLD rows and 280 matched-background rows; their coordinates remain within the broad Malaysian longitude/latitude envelope. State labels require a separate validated administrative-boundary join and were not fabricated.

The historical row distribution is: 2003 (6), 2005 (6), 2006 (15), 2007 (21), 2008 (18), 2009 (27), 2010 (54), 2011 (21), 2012 (42), 2013 (81), 2014 (51), 2015 (30), 2016 (66), 2017 (15), 2020 (813), and 2021 (21).

## Selected experimental definition

`LC_Type1` was selected for the controlled experiment as the annual IGBP point class for each sample's required previous year. It has complete classifications, only one masked assessment value, and retains more vegetation structure than `LC_Prop2`. The assessment and QC bands remain audit metadata and are not predictors. This is a new 500 m feature definition; it is not semantically or spatially identical to the previous 30 m GLC-FCS30D class.

## Development-only geographic validation

All comparisons used the unchanged 1,287-row development partition, matched groups, three frozen grouped geographic folds, 5 km embargo, 26 other predictors, balanced class weights and fixed `C=1.0`. No hyperparameter search was run. No held-out feature rows or outcomes were used.

| Land-cover definition | Model | ROC-AUC mean ± SD | PR-AUC mean ± SD | Precision | Recall | F1 | Balanced accuracy |
|---|---|---:|---:|---:|---:|---:|---:|
| GLC-FCS30D | Linear SVM | 0.7810 ± 0.0791 | 0.6228 ± 0.1302 | 0.5556 | 0.7692 | 0.6402 | 0.7220 |
| MODIS IGBP `LC_Type1` | Linear SVM | 0.7877 ± 0.1047 | 0.6220 ± 0.1513 | 0.5677 | 0.7809 | 0.6475 | 0.7255 |
| GLC-FCS30D | Logistic Regression | 0.7748 ± 0.0751 | 0.6206 ± 0.1265 | 0.5887 | 0.6061 | 0.5769 | 0.6841 |
| MODIS IGBP `LC_Type1` | Logistic Regression | 0.7811 ± 0.0977 | 0.6221 ± 0.1482 | 0.5976 | 0.5967 | 0.5728 | 0.6824 |
| No land cover (26 features) | Linear SVM | 0.7919 ± 0.0896 | 0.6299 ± 0.1394 | 0.5609 | 0.7529 | 0.6331 | 0.7139 |
| No land cover (26 features) | Logistic Regression | 0.7872 ± 0.0874 | 0.6257 ± 0.1409 | 0.6020 | 0.6014 | 0.5783 | 0.6853 |

The MODIS Linear SVM ROC-AUC difference is +0.0067 and the PR-AUC difference is −0.0008. These are small development differences, not evidence of improvement. MODIS fold ROC-AUC ranges from 0.6806 to 0.8898 and its standard deviation is worse than the controlled GLC comparison. Fold 3 is lower with MODIS (0.6806 versus 0.7004).

The 26-feature alternative passed every predeclared development criterion. Its mean ROC-AUC and PR-AUC were slightly higher than the controlled baseline, while F1 and balanced accuracy were slightly lower but within the frozen tolerances. Paired fold ROC-AUC differences were +0.0001, +0.0267 and +0.0060. Its ROC-AUC standard deviation increased by 0.0105, within the allowed 0.02. These are exploratory development results and are not described as superiority or statistical non-inferiority.

## Controlled 1 January 2023 national inference

The isolated candidate pipeline was applied to the existing 3,827-cell grid using MODIS 2022 `LC_Type1` and the previously validated date-aligned rainfall, soil-moisture and runoff table.

- MODIS classifications: 3,827/3,827; non-zero MODIS QC: 101 cells.
- Numerically complete cells: 3,241.
- Supported categorical cells: 3,824; three barren-class cells use an IGBP category absent from development data.
- Scored cells: 3,241; unscored cells: 586.
- Reloaded pipeline scores reproduced at absolute tolerance `1e-12`.
- Score range: −41.0384 to 37.2777; median −1.1979. These extremes remain well outside ordinary development behaviour and require extrapolation warnings.

The 26-feature historical inference test scored 3,241 cells and eliminated unsupported land-cover categories. Reload parity passed at `1e-12`. Its score range was −40.8795 to 53.9194 with median −1.2171. The upper extreme is more pronounced than in the existing and MODIS candidates, so location-level extrapolation remains unresolved.

## November 2026 feasibility

The repository currently contains only the validated `app/backend/national_data/2023-01-01-10000` national static export. `temporal_national.py` deliberately rejects dates other than 1 January 2023. Although removing land cover resolves the annual classification limitation, the candidate still requires dated NDVI/NDVI-change/forest-loss inputs and complete IMERG and ERA5-Land windows. No provenance-checked November 2026 national table containing all 26 ordered predictors exists. A cloud refresh timestamp or source catalogue timestamp cannot substitute for those complete observations. November 2026 inference therefore remains unverified and no experimental scores were published.

## Replacement and held-out decision

The MODIS replacement gate failed because performance was not materially better, PR-AUC did not improve, geographic stability worsened, and the product changes the scientific feature definition. The land-cover-free candidate passed the bounded development gate but failed the complete replacement process because recent dated inference availability and extreme-margin safety are unresolved. The 642-row held-out partition was therefore not extracted, inspected or evaluated. Using it before the dated inference gate passes would spend the final evaluation partition without a deployable frozen method.

No active artifact was backed up or replaced because no replacement occurred. Automatic temporal publication remains disabled. The existing static susceptibility assessment remains unchanged.

## Files and reproducibility

Created or updated:

- `outputs/landcover_harmonisation/modis_temporal_development_exact_year_20261129.csv`
- `app/backend/validate_modis_replacement.py`
- `outputs/model_evaluation/modis_replacement_candidate/extraction_validation.json`
- `outputs/model_evaluation/modis_replacement_candidate/geographic_folds.csv`
- `outputs/model_evaluation/modis_replacement_candidate/summary.csv`
- `outputs/model_evaluation/modis_replacement_candidate/temporal_linear_svm_candidate.joblib`
- `outputs/model_evaluation/modis_replacement_candidate/metadata.json`
- `outputs/model_evaluation/modis_replacement_candidate/historical_national_2023-01-01.csv`
- `outputs/model_evaluation/modis_replacement_candidate/historical_national_2023-01-01.json`
- this audit report.

Deleted after dependency review: the regenerable isolated `temporal_linear_svm_candidate.joblib` and `app/backend/__pycache__`. The candidate hash and reference scores remain in metadata, and the validation script can reproduce it. No uncertain or non-regenerable experimental files were deleted. The uploaded minimal asset, local extraction, acceptance criteria, fold results, summaries and audit evidence are retained. No original datasets, inventories, matched backgrounds, partition manifests, active model artifacts, cloud files or dashboard files were changed.

## Notebook impact

No notebook was edited because no revised model completed the full replacement gate. If the land-cover-free candidate later passes dated November 2026 inference and the one-time held-out evaluation, the existing sections requiring replacement—not duplication—are Notebook 02 Sections 7–10 (remove land cover from the temporal modelling handover while preserving environmental analytics), Notebook 03 Sections 2, 7.2 and 8 (feature references only; preserve sampling), Notebook 04 Sections 3, 4, 5.1, 5.4 and 6 (26-feature schema and final comparison), and Notebook 05 Sections 1–4 (saved schema, coverage, inference and publication safeguards).

## Concise Chapter 4 statement

An exact-year MODIS MCD12Q1 experiment sampled annual 500 m IGBP classes for all 1,287 non-held-out development observations. A bounded comparison then evaluated the existing GLC-FCS30D model, MODIS replacement and a land-cover-free 26-feature model under identical frozen geographic folds, 5 km embargo, balanced weights and fixed `C=1.0`. MODIS failed the predeclared stability gate. The 26-feature alternative passed the development criteria with ROC-AUC 0.7919 and PR-AUC 0.6299 and scored 3,241 of 3,827 cells in a reproducible 1 January 2023 test. It was not promoted because a complete November 2026 national predictor export has not been validated and national margins reached 53.92. The existing active model was retained, the final held-out partition remained untouched and automatic temporal publication remained disabled.
