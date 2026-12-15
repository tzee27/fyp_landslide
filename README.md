# CERUN

**A semi-dynamic landslide susceptibility decision-support dashboard for Malaysia**

CERUN is an Asia Pacific University final-year research project. It brings together a curated landslide inventory, environmental observations, dated susceptibility maps and model evaluation. It covers Peninsular Malaysia, Sabah and Sarawak. The maps support research and regional susceptibility screening.

![CERUN Explorer showing the saved temporal research assessment for 24 November 2026](outputs/documentation/explorer/temporal-2026-11-24.png)

*Saved temporal assessment for 24 November 2026. The running Explorer discovers the latest available date from installed assessment exports.*

## Dashboard features

| Page | What you can do |
| --- | --- |
| **Overview** | Check inventory counts, approved additions, research status and related landslide news. |
| **Susceptibility Explorer** | Switch between latest and historical research assessments, inspect grid cells and incident locations, and toggle environmental overlays. |
| **Environmental Analytics** | Explore rainfall, soil moisture and runoff by geography and date, examine static reference distributions, and check data availability and refresh status. |
| **Incident Monitor** | Search the historical inventory, inspect source evidence, review new reports, view enrichment results and compare the model impact of eligible additions. |
| **Data & Methodology** | Browse the data catalogue and research workflow, compare development models, and inspect independent test metrics and curves. |

## Research workflow

1. **Curate the inventory.** Combine original and archived JMG records with NASA COOLR and GFLD records. Standardise dates and coordinates, retain source provenance and flag possible duplicates. The original curated inventory contains 713 candidates.
2. **Match landslides with background observations.** Pair each eligible landslide with two background locations. Sample environmental inputs consistently and use pre-occurrence windows for the time-varying predictors.
3. **Compare five algorithms.** Evaluate Logistic Regression, Random Forest, XGBoost, Linear SVM and LightGBM on the same 1,287 development observations and three geographic folds, with a 5 km exclusion distance from validation locations. The temporal configuration adds five rainfall windows, one soil moisture measure and two runoff measures to the 18-predictor static baseline.
4. **Evaluate the frozen temporal model.** Use the independent set of 642 reserved observations to evaluate the 26-predictor Linear SVM. Report results for complete observations and the subset within the model's development support limits.
5. **Generate dated susceptibility assessments.** Apply the frozen model to the national 10 km grid. Show Lower, Moderate and Higher relative susceptibility from the SVM decision margin. Mark cells with incomplete predictors or severe out-of-distribution conditions as **Not assessed**.

### Data sources

| Role | Sources |
| --- | --- |
| Historical landslide records | JMG original and archived inventories, NASA COOLR and the Global Fatal Landslide Database (GFLD) |
| Terrain and drainage | SRTM and MERIT Hydro-derived measurements |
| Soil and vegetation | Products documented in the extraction notebook, including OpenLandMap, Landsat and Hansen forest-change inputs where applicable |
| Road and waterway proximity | Pinned January 2022 OpenStreetMap network data for the corrected temporal feature set |
| Time-varying observations | NASA GPM IMERG V07 precipitation and ERA5-Land soil moisture and runoff |
| Recent incident leads | Agency and news reports, with source links and review in Incident Monitor |

See the [feature engineering notebook](notebooks/02_Environmental_Feature_Engineering.ipynb) and [environmental refresh notes](app/deploy/ENVIRONMENTAL_REFRESH.md) for source periods, units and processing details. Refer to the original providers for data reuse terms.

### Independent evaluation

| Test population | Observations | ROC-AUC | Average precision | F1 | Balanced accuracy | Share of reserved set |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All complete | 550 | 0.7970 | 0.6347 | 0.6184 | 0.7147 | 85.67% |
| Supported subset | 529 | 0.8018 | 0.6644 | 0.6259 | 0.7192 | 82.40% |

Of the 642 reserved observations, 92 had incomplete inputs and were unscored. The 550 complete observations include 21 with severe out-of-distribution conditions. See the [saved evaluation](outputs/model_evaluation/final_common_features_v1/academic_heldout_evaluation.json) and [ROC and precision–recall curves](outputs/model_evaluation/final_common_features_v1/academic_heldout_curves.png).

The saved national assessment pictured above supported 2,849 of 3,827 grid cells. Operational publication requires at least 3,229 supported cells. See the [scientific audit](outputs/audits/temporal_26_feature_current_inference_2026-11-30.md) for the validation protocol, the independent evaluation and the national coverage checks.

### Incident review and model impact

New reports enter **Updates to review**. Reviewers check occurrence date, location, source evidence and potential duplication. Approved additions appear in the Report Notebook alongside the original historical candidates. A verified day-level date, confirmed coordinates and documented uncertainty of at most 100 m are among the requirements for environmental enrichment.

**Model Impact Analysis** measures the development-score changes after adding eligible incidents and their matched background observations to temporary fits. It uses the original development validation folds and applies geographic separation checks. The result table reports original and expanded scores, with differences in percentage points.

**Reload data** retrieves the currently stored incident records. The incident collector checks source feeds on its own schedule.

## System architecture

| Component | Implementation |
| --- | --- |
| Web dashboard | React, TypeScript, Vite, MapLibre GL JS and Recharts |
| Local API | FastAPI running on Uvicorn |
| Research and geospatial processing | Python, Jupyter, pandas, scikit-learn, joblib, Earth Engine and geospatial Python libraries |
| Local data | CSV, JSON and GeoJSON research artifacts, map exports and SQLite review records |
| Scheduled environmental processing | A Cloudflare Worker dispatches a GitHub Actions job on Ubuntu. FastAPI can synchronise validated publications. |

Environmental refresh and susceptibility generation run independently. When a newer predictor window is incomplete, the Explorer can continue serving the last successful assessment. See the [cloud refresh guide](app/deploy/CLOUD_REFRESH.md) for publication, private research synchronisation and hosted setup.

## Run locally

The documented development environment uses **Python 3.12**, **Node.js 22** with npm, and **Git LFS**. Run these commands from the repository root after cloning, using PowerShell on Windows.

~~~powershell
git lfs install
git lfs pull

Set-Location app/backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-pilot.txt -r requirements-model.txt

Set-Location ../frontend
npm.cmd ci
npm.cmd run dev -- --port 5173 --strictPort
~~~

Open the dashboard at **http://127.0.0.1:5173**. The development launcher starts or reuses FastAPI on **port 8100**, and Vite proxies API requests to it. FastAPI exposes interactive documentation at **http://127.0.0.1:8100/docs**.

### Local data and settings

| Setting or asset | Purpose |
| --- | --- |
| `app/backend/.venv` | Python environment used by the development launcher |
| Git LFS | Downloads tracked large files such as inventory CSVs and geospatial inputs |
| `app/backend/national_data/` and `app/backend/temporal_data/` | National grid and assessment exports used by the research Explorer. A fresh checkout needs the corresponding runtime assets to display those maps. |
| `VITE_DATA_MODE` | API data is the default. Set `demo` to use synthetic fixtures. |
| `LANDSLIDE_RESEARCH_PREVIEW` | Enables research assessment endpoints. The loopback launcher defaults to `1`. |
| `EARTH_ENGINE_PROJECT` | Earth Engine project for live retrieval and enrichment, used with server-side credentials |
| `CLOUD_REFRESH_URL` | Cloud publication endpoint followed by the backend. The local launcher has a default. |
| `LANDSLIDE_LOCAL_INCIDENT_REFRESH` | Set `0` to disable the local scheduled collection job. |
| `INCIDENT_REVIEW_TOKEN` | Server-side credential for authorised remote incident review and model-impact requests |

Check **http://127.0.0.1:8100/health** if the dashboard reports an unavailable API. If a data file starts with `version https://git-lfs.github.com/spec/v1`, complete the LFS download. Run `npm.cmd run dev:frontend` from `app/frontend` when the matching backend is already running. The [cloud refresh guide](app/deploy/CLOUD_REFRESH.md) describes the additional controls required for a hosted research instance.

### Build and API checks

From `app/frontend`, run `npm.cmd run build` to type-check and build the dashboard into `dist/`. For deployment, configure the frontend to reach FastAPI through the same-origin reverse proxy or the `VITE_API_BASE_URL` setting. The local development proxy is configured in [vite.config.ts](app/frontend/vite.config.ts).

| Endpoint | Response |
| --- | --- |
| `GET /health` | API health and local feature configuration |
| `GET /api/dashboard` | Inventory, data sources and saved research metrics |
| `GET /api/incidents` | Stored inventory, pending reviews and collection summary |
| `GET /api/environmental-analytics/catalog` | Sources, regions and observation availability |
| `GET /api/national-static/research-assessments` | Discovered assessment dates when research access is enabled |
| `GET /api/model-impact` | Eligibility and the latest completed comparison |

## Notebooks

| Notebook | Purpose |
| --- | --- |
| [01 Inventory preprocessing](notebooks/01_Inventory_Preprocessing.ipynb) | Curate historical records and audit locations, dates and duplicates. |
| [02 Environmental feature engineering](notebooks/02_Environmental_Feature_Engineering.ipynb) | Sample environmental predictors and track availability and provenance. |
| [03 Background sampling](notebooks/03_Background_Sampling.ipynb) | Build matched groups and inspect saved modelling inputs. |
| [04 Model training](notebooks/04_Model_Training.ipynb) | Review paired development comparisons and the independent held-out evaluation. |
| [05 Model export and inference](notebooks/05_Model_Export_and_Susceptibility_Inference.ipynb) | Verify the frozen model and inspect dated national research exports. |
| [06 Environmental analytics preparation](notebooks/06_Dashboard_Environmental_Analytics_Data_Preparation.ipynb) | Prepare and validate observation series, reference data and dashboard maps. |
| [07 Model evaluation figures](notebooks/07_Model_Evaluation_Figures.ipynb) | Reproduce the report figures from saved results. |

The notebooks contain saved outputs and configuration switches for optional extraction, fitting and exporting. Check each setup cell before reproducing a processing step.

## Repository layout

~~~text
app/
  backend/          FastAPI, processing, inference and incident review
  frontend/         React dashboard and local development launcher
  deploy/           Cloudflare Worker and deployment documentation
notebooks/          Active research and reporting notebooks
data/               Source, processed and dashboard data
outputs/            Research results, figures and audit records
config/             Project configuration
.github/workflows/  Hosted environmental refresh
~~~

## Verification and limitations

- The [scientific audit](outputs/audits/temporal_26_feature_current_inference_2026-11-30.md) records model validation, test coverage, research maps and integration checks.
- The [cloud refresh guide](app/deploy/CLOUD_REFRESH.md) records environmental publication verification and the configuration required for hosted research inference.
- Inventory coverage, location uncertainty, source delays and missing predictor windows limit assessments. The SVM margins express relative susceptibility and support regional screening.
