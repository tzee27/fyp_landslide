# Dynamic World experiment review and cleanup audit

Date: 2026-11-29  
Scope: Dynamic World/GLC-FCS30D harmonisation and annual-composite sensitivity experiments only.

## Decision summary

The provisional research candidate remains the annual mode of confident monthly Dynamic World labels, using a top-class probability threshold of **0.60** and at least **2 valid months**. It is not approved for model retraining, automatic temporal susceptibility publication, or replacement of GLC-FCS30D.

The original 0.60/3-month baseline and the sensitivity alternatives are retained as comparison evidence. The current sensitivity program imports constants from `app/backend/landcover_harmonisation.py` and reads `outputs/landcover_harmonisation/point_comparison.csv`; neither is obsolete.

## Result consistency check

- The baseline harmonisation summary contains 278 landslide, 556 matched-background and 3,827 national-grid records. It records no held-out use.
- Under 0.60/2 months, national point coverage is 70.34% (2022), 73.63% (2023), 69.90% (2024) and 71.18% (2025), matching the rounded report values of 70.3%, 73.6%, 69.9% and 71.2%.
- Broad agreement for the same method is 84.86% for development landslides, 61.89% for matched backgrounds and 80.16% for the national grid (80.42% for primary comparable national rows), matching the report after rounding.
- The sensitivity summary contains 10 methods and 16,142 point-year rows per method. It records point sampling at the existing representative coordinate and no held-out use.
- The missingness tables and narrative agree that the three-valid-month rule is the main baseline rejection mechanism. Lowering the minimum to two months improves coverage without claiming that missing pixels or class ontology disagreements have been solved.
- Cropland/tree and shrub/tree disagreements remain material; agreement is product-to-product agreement, not ground-truth accuracy.

## Cleanup table

Sizes are the observed sizes before cleanup. “Referenced” means a direct code dependency, not merely a citation in this report.

| Exact path | Size | Purpose | Referenced | Reproducibility | Chapter 4 | Action | Reason |
|---|---:|---|---|---|---|---|---|
| `app/backend/landcover_harmonisation.py` | source | Baseline extraction, crosswalk and output generation | Yes, imported by sensitivity script | Required | Required | Keep | Active dependency and method definition. |
| `app/backend/dynamic_world_sensitivity.py` | source | Runs sensitivity methods and produces diagnostics | Entry-point script | Required | Required | Keep | Current experiment implementation. |
| `outputs/landcover_harmonisation/point_comparison.csv` | 900,787 B | Row-level baseline comparison used by sensitivity analysis | Yes, read directly | Required | Supporting evidence | Keep | Required input; expensive to regenerate from Earth Engine. |
| `outputs/landcover_harmonisation/crosswalk.csv` | 3,174 B | Explicit GLC-to-broad-class mapping | No direct runtime read | Required | Required | Keep | Documents the semantic definition. |
| `outputs/landcover_harmonisation/availability.csv` | 401 B | Source/product availability record | No | Required | Useful | Keep | Compact provenance evidence. |
| `outputs/landcover_harmonisation/summary.json` | 5,531 B | Machine-readable baseline summary | No | Required | Required | Keep | Authoritative compact baseline result. |
| `outputs/landcover_harmonisation/confusion_all.csv` and `confusion_primary_all.csv` | 615 B total | Overall confusion matrices | No | Useful | Required | Keep | Compact overall evidence. |
| `outputs/landcover_harmonisation/confusion_{population,state}.csv` and `confusion_primary_{population,state}.csv` | 38 small CSVs; 5,991 B total | Population/state baseline confusion matrices | No | Useful | Useful | Keep | Regenerable, but tiny and scientifically useful; deleting gains effectively no space. |
| `outputs/dynamic_world_sensitivity/point_method_results.csv` | 24,456,660 B | Row-level results for all 10 methods | Yes, read by audit modes | Required | Supporting evidence | Keep | Largest file, but authoritative and costly to regenerate. |
| `outputs/dynamic_world_sensitivity/coverage_by_method_population_year.csv` | 5,788 B | Coverage by method, population and year | No | Required | Required | Keep | Primary coverage table. |
| `outputs/dynamic_world_sensitivity/coverage_by_method_state_year.csv` | 41,742 B | State/year coverage diagnostics | No | Required | Required | Keep | Required to disclose geographic variation. |
| `outputs/dynamic_world_sensitivity/agreement_by_method.csv` | 2,501 B | Broad agreement comparison | No | Required | Required | Keep | Primary reliability comparison. |
| `outputs/dynamic_world_sensitivity/confusion_long.csv` | 28,285 B | Method/population confusion counts | No | Required | Required | Keep | Supports per-class disagreement analysis. |
| `outputs/dynamic_world_sensitivity/missing_reasons.csv` | 15,894 B | Classified and missing-reason counts | No | Required | Required | Keep | Supports the missing-coverage diagnosis. |
| `outputs/dynamic_world_sensitivity/unresolved_pixel_audit.csv` | 140,663 B | Row-level unresolved-pixel diagnostics | Produced/read by audit workflow | Required | Supporting evidence | Keep | Distinguishes masking/extraction issues from confidence rejection. |
| `outputs/dynamic_world_sensitivity/unresolved_pixel_summary.csv` | 389 B | Compact unresolved-pixel summary | No | Required | Useful | Keep | Small, clear diagnostic summary. |
| `outputs/dynamic_world_sensitivity/summary.json` | 1,567 B | Machine-readable experiment manifest | No | Required | Required | Keep | Records methods, totals, sampling and held-out exclusion. |
| `outputs/audits/dynamic_world_glc_harmonisation_2026-11-29.md` | report | Baseline method and findings | No | Required | Required | Keep | Scientific baseline documentation. |
| `outputs/audits/dynamic_world_coverage_sensitivity_2026-11-29.md` | report | Latest sensitivity method and findings | No | Required | Required | Keep | Current Chapter 4-ready report. |
| `outputs/audits/landcover_experiment_cleanup_2026-11-29.md` | report | Cleanup decisions and verification | No | Required | Useful | Keep | Records why evidence was retained or removed. |
| `app/backend/__pycache__/` | 363,828 B | Generated Python bytecode cache | No | Not required | No | Delete | Fully regenerable runtime cache; removed after validating its resolved workspace path. |
| `app/backend/national_data/network_scoring.log` | 234,232 B | Historical network-scoring execution log | No relation found to this experiment | Uncertain | Potential provenance | Keep pending approval | Not deleted because it may be non-regenerable execution evidence. |
| `app/backend/pilot_data/network_sampling.log` | 3,316 B | Historical pilot sampling log | No relation found to this experiment | Uncertain | Potential provenance | Keep pending approval | Not deleted because it may be non-regenerable execution evidence. |

No `.tmp`, `.temp`, `.bak`, or `.partial` files were found outside the virtual environment. No experiment CSV was classified as an unambiguous duplicate. No archive was created because the baseline remains an active dependency and all current sensitivity outputs form one coherent evidence set.

## Storage and organisation

- Retained scientific experiment output: 25,609,988 bytes (approximately 24.42 MiB) across the two experiment directories.
- Removed: 363,828 bytes (approximately 0.347 MiB) from `app/backend/__pycache__/`.
- Archived: none.
- Existing structure retained to avoid breaking paths:
  - `outputs/landcover_harmonisation/` — baseline inputs, crosswalk, summaries and confusion matrices.
  - `outputs/dynamic_world_sensitivity/` — multi-method row results and aggregate diagnostics.
  - `outputs/audits/` — methodological and cleanup reports.

Moving these files to a new `outputs/landcover_analysis/` hierarchy would provide little benefit now and would require path migrations. The proposed hierarchy should instead be considered when a new experiment family is introduced.

## Future experiment rule

Each land-cover experiment should update a concise manifest containing objective, version/date, input snapshot, parameters, main results, selected candidate and limitations. Disposable Earth Engine chunks and local intermediate files should be created in a temporary directory and removed only after the final row-level result and manifest are validated. A superseded result should be archived only after its comparison evidence and reproducibility inputs are preserved.

## Scientific next step

Before retraining, predeclare acceptance criteria for national and state coverage, class agreement and unresolved pixels, then investigate the cropland/tree and shrub/tree disagreements spatially. Compare the provisional method with an independently defined annual product only as a separate feature-definition experiment. Do not treat higher coverage alone as evidence of a better land-cover input.

## Verification record

- Every essential baseline and sensitivity output listed above remained present after cleanup.
- Direct dependency inspection confirmed that `dynamic_world_sensitivity.py` imports the harmonisation module and reads `point_comparison.csv`.
- No changes were detected under `.github/` or `app/deploy/`.
- No changes were detected under the checked model and source-data paths.
- The cleanup changed no frontend or backend source file; it removed only generated bytecode and added this audit report.
- Python execution could not be repeated in this sandbox because the project virtual environment points to an inaccessible user-level Python 3.14 installation and the Windows launcher reports no accessible installed interpreter. This is an environment-access limitation, not a failed code test. The earlier completed backend regression run for this experiment passed 15 tests; a fresh rerun remains recommended when the configured interpreter is accessible.
