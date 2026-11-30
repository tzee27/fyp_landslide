# Dynamic World land-cover disagreement investigation

Date: 2026-11-29  
Method: Dynamic World top-class confidence ≥0.60, at least two valid months, annual mode of confident monthly labels (`monthly_t60_m2`).

## Scope and safeguards

This analysis reused `point_comparison.csv`, `point_method_results.csv`, the existing crosswalk, coverage tables and reports. No Earth Engine extraction was repeated. The 642 held-out observations were not accessed. No model, source dataset, cloud workflow or publication setting was changed.

National sensitivity rows append the year to `sample_key`, whereas baseline coordinate rows do not. Coordinates and original GLC codes were therefore joined using the stable composite key `(population, sample_id)`. The join recovered all 16,142 selected-method point-years. Counts for the national grid across 2022–2025 are point-year counts; the 2022 state table is used where a single-year geographic comparison is required.

## Main result

The disagreement is too large to treat the current broad crosswalk as a validated temporal feature definition. Among classified national point-years, Dynamic World labelled:

- 929 of 1,003 GLC cropland point-years as trees (92.6%);
- 1,106 of 1,124 GLC shrubland point-years as trees (98.4%); and
- 7,857 of 7,881 non-mangrove GLC tree-cover point-years as trees (99.7%).

The simultaneous near-perfect tree agreement and very high cropland/tree and shrub/tree disagreement show that the problem is concentrated at the semantic boundary between woody vegetation categories. Overall agreement alone hides this because tree cover dominates many national-grid locations.

![Tree-label rates by source population](../dynamic_world_sensitivity/landcover_disagreement_rates.svg)

## Cropland classified as trees

There are 977 cropland→tree point-years across all populations. Original GLC codes are informative:

| GLC class | Count | Share of cropland→tree |
|---|---:|---:|
| 12 — tree/shrub-cover orchard cropland | 714 | 73.1% |
| 10 — rainfed cropland | 154 | 15.8% |
| 11 — herbaceous-cover cropland | 105 | 10.7% |
| 20 — irrigated cropland | 4 | 0.4% |

The dominance of orchard cropland supports a definition/ontology explanation: an annual optical classifier can reasonably respond to woody canopy while GLC-FCS30D retains agricultural land use. It does not prove that every location is an orchard or plantation, and the remaining rainfed/herbaceous cases show that orchard semantics do not explain the full disagreement.

Rates among classified cropland differ by source population: 86.7% for landslides (13/15), 58.3% for matched backgrounds (35/60), and 92.6% for the national grid (929/1,003). These denominators differ substantially, so the difference must not be interpreted as a causal landslide relationship.

National-grid cropland→tree counts persist from 2022 through 2025 (218, 250, 222 and 239 point-years). Because the GLC layer is a fixed reference while Dynamic World changes annually, this persistence is compatible with a systematic semantic difference. It cannot distinguish real land-cover change from source-definition differences.

## Shrubland classified as trees

There are 1,199 shrubland→tree point-years. Of these, 1,191 (99.3%) are GLC class 120 shrubland and eight are class 121 evergreen shrubland. Rates among classified shrubland are 94.1% for landslides, 97.5% for backgrounds and 98.4% for the national grid.

This widespread result is consistent with different canopy-height, crown-density or woody-vegetation boundaries, but the current tables contain no field observations or structural vegetation measurements. It is therefore not evidence that Dynamic World or GLC is individually correct. A forced shrub→tree conversion would erase the trained feature's original meaning.

## Geographic pattern

Raw counts are largest in Sarawak, Pahang and Sabah because those states contain many more relevant grid cells. Rates based on the 2022 classified denominator show the issue is geographically widespread rather than confined to those states. Cropland→tree rates are at least 90% in Johor, Kedah, Kelantan, Melaka, Negeri Sembilan, Pahang, Perak, Sabah, Sarawak and Terengganu; shrub→tree is 100% in most states with usable shrub observations. Very small state denominators, such as Melaka or Selangor, should not be used to rank states.

The selected rows have similar observation support: classified cropland, shrubland and non-mangrove tree rows average 3.51, 3.88 and 3.93 valid months respectively. Mean raw observations are 7.58, 7.62 and 6.85. These summaries do not support cloud/seasonal observation scarcity as the sole explanation, although they cannot rule out seasonal label bias.

The analysis uses a 10 m point sample at each existing representative coordinate. It does not test sub-pixel displacement, neighbourhood majority or boundary sensitivity. Resolution and registration differences between 10 m Dynamic World, 30 m GLC-FCS30D and a representative point for a 10 km prediction cell remain plausible explanations, but require a separately declared sampling experiment.

## Wetlands and mangroves

The crosswalk already marks wetland/mangrove classes as ineligible for primary agreement, which remains appropriate. Across 608 wetland/mangrove point-years:

- GLC mangrove contributes 516 rows: 367 Dynamic World trees, 11 water, one bare and 137 unclassified;
- swamp contributes 68 rows: 58 trees and 10 unclassified;
- flooded flat contributes eight rows: four water and four unclassified;
- tidal flat contributes eight rows: seven water and one unclassified;
- all eight marsh rows are unclassified.

These outcomes demonstrate ambiguity among canopy, water and flooded-surface signals. They do not justify mapping mangrove to ordinary forest or forcing all wetlands into one Dynamic World class.

## Harmonisation recommendation

Keep the current mapping only as a diagnostic broad comparison. Do not use it yet to retrain or publish the 27-feature temporal SVM.

Recommended conceptual treatment:

1. Preserve `cropland`, `shrub_scrub` and `tree_cover` as distinct trained-model categories.
2. Add an analysis-only `woody_agriculture_or_plantation_ambiguous` flag when GLC orchard cropland and Dynamic World trees coincide. This is not a new model input and must not be back-inferred from a Dynamic World tree label alone.
3. Add an analysis-only `woody_vegetation_ambiguous` flag for shrub/tree conflicts until independent structural or land-use evidence exists.
4. Keep mangrove and flooded-wetland rows outside primary agreement and report their outcomes separately.
5. Do not collapse crop, shrub and forest into a single woody class unless a future model is explicitly retrained with that new feature definition.

## Predeclared suitability criteria

These criteria are fixed before examining another candidate product or sampling method.

### Essential

- **National point coverage:** at least 85% in every assessed year, using the same point denominator.
- **Geographic coverage:** at least 70% in every state having at least 20 eligible points; smaller denominators are disclosed but not thresholded.
- **Common-class agreement:** at least 70% agreement for each common primary class with at least 50 classified comparisons, plus a macro-average of at least 75%. Overall micro-agreement alone is insufficient.
- **Critical confusions:** cropland→tree and shrubland→tree each no more than 25% among classified rows in the corresponding GLC class, unless an independently validated crosswalk explicitly changes the feature definition.
- **Ambiguity:** mangrove, flooded wetland and unsupported classes remain separately flagged and excluded from primary agreement; their counts and outcomes must be published.
- **Missingness:** every unclassified point receives one of the existing auditable reasons; no class is imputed merely to meet coverage.
- **Reproducibility:** fixed source identifiers, dates, thresholds, minimum months, annual rule, sampling coordinates, crosswalk version and row denominators are retained.
- **Temporal consistency:** annual comparisons use the same spatial sampling and class definition; any source transition is versioned and assessed as a new feature definition.

### Desirable

- At least 90% national coverage and 80% state coverage.
- At least 80% per-class agreement for common primary classes.
- Fewer than 10% unclassified rows nationally, with no strong class- or state-dependent missingness.
- Independent visual or reference-data review of a preregistered stratified sample of the major disagreement types.

The thresholds are decision rules for product suitability, not accuracy claims. They must not be relaxed after seeing the next method merely to obtain a pass.

## Suitability decision

The 0.60/two-month method is useful for continued controlled investigation, but it is **not currently suitable for model retraining or national temporal susceptibility publication**. It fails the proposed national coverage criterion (approximately 70–74%, below 85%) and fails both critical-confusion criteria by a wide margin. Increasing coverage alone will not resolve the feature-definition inconsistency.

## Concise Chapter 4 summary

The provisional Dynamic World annual composite used the modal monthly class where top-class probability was at least 0.60 in two or more months. Existing point-level results were joined to GLC-FCS30D reference classes using stable population and sample identifiers, without using held-out model observations. Agreement was evaluated by population, state, year and original GLC class. Dynamic World labelled 92.6% of classified national GLC cropland and 98.4% of classified national GLC shrubland point-years as trees, while agreeing with 99.7% of non-mangrove GLC tree-cover point-years. Tree/shrub-cover orchard cropland accounted for 73.1% of cropland→tree conflicts, supporting an ontology-related explanation, although spatial sampling, temporal change and seasonal effects could not be excluded. Wetland and mangrove classes remained ambiguous and were excluded from primary agreement. Predeclared coverage, geographic, per-class, ambiguity, missingness, reproducibility and temporal-consistency criteria were established before testing another method. The current Dynamic World definition was retained for research diagnostics but rejected for immediate model retraining or operational publication.

## Files changed

Created:

- `outputs/dynamic_world_sensitivity/landcover_disagreement_summary.csv`
- `outputs/dynamic_world_sensitivity/landcover_disagreement_rates.svg`
- `outputs/audits/dynamic_world_landcover_disagreement_2026-11-29.md`

Modified: none.  
Deleted: none.
