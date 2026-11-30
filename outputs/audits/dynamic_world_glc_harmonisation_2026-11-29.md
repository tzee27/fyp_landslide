# Dynamic World / GLC-FCS30D harmonisation investigation

## Scope and safeguards

This investigation did not edit Notebooks 01–05, modelling datasets, fitted models, held-out observations, cloud configuration, or deployed maps. Crosswalk analysis used only the 1,287-row development partition; the 642 held-out rows were never loaded into the experiment. Dynamic World was also sampled independently at the 3,827-cell national grid for spatial coverage assessment.

Official sources: Google Dynamic World V1 Earth Engine catalogue and tutorials; the GLC_FCS30D 1985–2022 user guide and Earth System Science Data paper.

## Product comparison

| Property | GLC-FCS30D | Dynamic World V1 |
|---|---|---|
| Sensor/method | Landsat dense time series and continuous change detection | Sentinel-2 image-level machine-learning predictions |
| Nominal resolution | 30 m | 10 m |
| Time coverage | 1985–2022; annual after 2000 | 2015-06-27 onward |
| Legend | 35 fine categories | 9 broad categories |
| Temporal meaning | Annual land-cover product | One prediction per qualifying Sentinel-2 acquisition; annual composites are user-derived |
| Quality information | Product validation and fill codes | Nine per-class probabilities; top-1 probability can be thresholded |

Dynamic World labels are water, trees, grass, flooded vegetation, crops, shrub/scrub, built, bare, and snow/ice. They are not GLC codes.

## Original model feature

`landcover_pre_event_class` is the GLC-FCS30D band for `assessment/reference year − 1`. It is converted to a string and one-hot encoded inside the fitted preprocessing pipeline. The temporal modelling table contains 12 codes: 10, 11, 12, 20, 52, 62, 120, 121, 181, 185, 190, and 210.

The exact original code cannot be reconstructed from a Dynamic World class. Examples:

- Dynamic World `trees` cannot identify GLC forest openness, leaf type, mangrove, or orchard.
- Dynamic World `crops` cannot identify rainfed, irrigated, herbaceous, or orchard cropland.
- Dynamic World `flooded_vegetation` cannot distinguish swamp, marsh, mangrove, salt marsh, or tidal classes.

Therefore every row in `crosswalk.csv` marks exact original-code conversion as false.

## Proposed broad crosswalk

| Dynamic World | Harmonised group | Eligible GLC families | Limitation |
|---|---|---|---|
| water | water | 210 | GLC annual permanent water and DW annual modal water differ |
| trees | tree_cover | 51–92 | Forest structure and leaf type are lost |
| grass | grassland | 130 | Product definitions still differ |
| flooded vegetation | flooded_wetland | 181–187 | Saline, tidal and woody wetland relations are ambiguous |
| crops | cropland | 10, 11, 12, 20 | Crop subtype and orchard structure are lost |
| shrub/scrub | shrub_scrub | 120–122 | Shrub subtype is lost |
| built | built | 190 | Broad-only relationship |
| bare | bare | 200–202 | Substrate detail is lost |
| snow/ice | snow_ice | 220 | Not material to Malaysia |

GLC lichens/mosses and sparse vegetation classes remain `other_unmapped`. Mangrove (185) and wetland classes are excluded from primary agreement because they can legitimately appear as different Dynamic World classes.

## Annual-composite experiment

The experiment used `GOOGLE/DYNAMICWORLD/V1` at 10 m. Each image was retained only where its maximum class probability was at least 0.60. Monthly confident labels were reduced by mode; the annual label was the mode of monthly labels and required at least three valid months. This is an experimental composite, not an official annual Dynamic World product.

Overlap observations:

- Development: 278 landslide cases and 556 matched backgrounds, using 2020 or 2021 imagery preceding their 2021/2022 reference dates.
- National grid: 3,827 cells using 2022 imagery, matching the 2023 assessment.
- Development records before 2016: 342/1,287; Dynamic World cannot provide their pre-event feature without post-event leakage.

## Agreement and availability

| Population | Rows | Usable DW | Coverage | Broad agreement among usable rows |
|---|---:|---:|---:|---:|
| Landslides | 278 | 165 | 59.4% | 85.5% |
| Matched backgrounds | 556 | 253 | 45.5% | 62.5% |
| National grid | 3,827 | 1,905 DW classifications; 1,898 with both products | 49.8% | 81.6% |

Agreement is dominated by tree cover. On primary-comparable rows, GLC cropland was labelled Dynamic World trees in 182 cases and matched crops in only 2. GLC shrub/scrub was labelled trees in 243 cases. This is a material semantic mismatch, not random noise.

State-level broad agreement varied substantially among classified rows: approximately 38% in Melaka, 57% in Johor and Negeri Sembilan, 63% in Pahang, 73% in Kedah/Kelantan, and about 87–90% in Sabah/Sarawak. Small-state estimates with very few classified cells are not reliable. Agreement between two satellite products is not ground-truth accuracy.

Existing processed national Dynamic World maps also show strict valid-area coverage of only 38.9% in 2023, 36.6% in 2024, and 28.9% in 2025 under the current confidence/month rules. Consequently, the current method cannot consistently classify every prediction cell annually.

## Compatibility conclusion

The original 27-feature SVM cannot accept Dynamic World labels or harmonised labels unchanged. Its one-hot encoder was fitted to original GLC fine codes, and a broad group changes both semantics and encoded columns. Passing broad values would either be treated as unknown categories or create a different model input.

Retaining 27 predictors is feasible only in a **new controlled modelling experiment** where the single land-cover column is rebuilt using the common broad legend for every eligible historical sample and the preprocessing/model pipeline is refitted. This is model retraining even though the feature count remains 27.

Historical events before Dynamic World availability must continue to obtain their pre-event class from GLC-FCS30D and be converted to the common broad legend. No Dynamic World image may be used for them. The crosswalk must be frozen using development data only before any untouched held-out evaluation.

## Recommendation

Do not deploy direct conversion. The broad crosswalk is suitable for a limited exploratory comparison, but current missingness and cropland/shrub disagreement are too large for automatic national inference.

Recommended next experiment:

1. Freeze the documented broad crosswalk without inspecting the 642 held-out rows.
2. Convert historical GLC codes to broad groups for all training-era records.
3. Use Dynamic World only for post-2022 annual inference after applying the same broad ontology and quality status.
4. Retain missing/uncertain cells as unscored; do not impute a land-cover class from neighbouring cells.
5. Refit the 27-feature Linear SVM and Logistic Regression baseline on the unchanged development partition, matched groups, geographic folds and 5 km embargo.
6. Treat fold comparisons as exploratory and use the held-out set only once after the crosswalk and configuration are frozen.
7. Do not enable cloud publication unless annual national coverage and geographic consistency meet a predeclared acceptance rule.

## Cloud feasibility

The existing Earth Engine/GitHub workflow can generate annual Dynamic World composites, probabilities, valid-month counts, crosswalk outputs and quality metadata. Cloudflare scheduling does not need replacement. The scientific limitation is feature compatibility and coverage, not infrastructure. No new susceptibility publication was enabled by this experiment.

## Chapter 4 summary

An independent harmonisation experiment compared GLC-FCS30D pre-event classes with confidence-filtered annual Dynamic World classifications at development samples and national prediction cells. A broad common legend was defined without converting Dynamic World labels into unsupported fine GLC codes. Although broad agreement reached 79.7% overall, usable Dynamic World coverage was approximately half of sampled locations and agreement was strongly dominated by tree cover. Cropland and shrub classes showed systematic disagreement, while wetland and mangrove relationships remained ambiguous. The original SVM cannot consume the harmonised feature unchanged because its one-hot preprocessing was fitted to fine GLC codes. A separately validated model refit is therefore necessary before Dynamic World can support post-2022 susceptibility assessments.
