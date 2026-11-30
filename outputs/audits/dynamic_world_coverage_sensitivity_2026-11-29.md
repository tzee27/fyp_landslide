# Dynamic World annual-composite coverage sensitivity

## Purpose and safeguards

This experiment audited missing classifications and compared ten annual-composite rules without changing inventories, model data, geographic folds, trained artifacts, cloud automation, or dashboard publications. The same 278 development landslides, 556 development backgrounds and 3,827 national grid points were retained. The 642 held-out observations were not accessed.

## Sampling consistency

The trained GLC feature is a raster point sample at each sample longitude/latitude. The 10 km national polygon is represented by its existing representative coordinate; it is not classified by area majority. Dynamic World was sampled at 10 m at that same coordinate, so the experiment preserves the original feature definition. A 10 km area-majority class would be a different feature and was not tested or substituted.

## Missing-coverage diagnosis

The baseline was probability threshold 0.60 plus at least three valid months. For the 2022 national grid its 1,922 unclassified cells comprised:

- 1,354 with one or two confident months: rejected by the three-month rule.
- 393 with observations but no top class reaching 0.60.
- 175 where qualifying scenes intersected but the Dynamic World pixel remained masked.
- 0 without a qualifying Dynamic World scene intersection.

For 2025 the corresponding baseline counts were 1,377 insufficient-month, 330 below-confidence and 135 masked-pixel cells. Low baseline coverage therefore does not mean that Sentinel-2 never observed the location. The dominant cause is the minimum-month rule, followed by confidence rejection.

## Methods

Nine monthly-label methods combined top-class probability thresholds 0.40, 0.50 and 0.60 with minimum valid-month requirements of one, two or three. Each month was represented by the mode of image labels satisfying its threshold; the annual class was the mode of valid monthly labels.

The tenth method averaged the nine Dynamic World probability bands over the year and selected the class with the highest mean probability. It maximises temporal evidence but does not preserve a per-image confidence gate.

## National point coverage

| Method | 2022 | 2023 | 2024 | 2025 |
|---|---:|---:|---:|---:|
| 0.60 / 3 months (baseline) | 49.8% | 58.4% | 53.4% | 51.9% |
| 0.60 / 2 months | 70.3% | 73.6% | 69.9% | 71.2% |
| 0.50 / 2 months | 74.6% | 78.1% | 74.3% | 75.4% |
| 0.40 / 2 months | 78.8% | 82.2% | 78.7% | 79.4% |
| 0.60 / 1 month | 85.2% | 86.2% | 86.4% | 87.8% |
| Mean probability | 95.4% | 96.4% | 96.2% | 96.5% |

These are point-coverage rates at 3,827 representative coordinates, not valid raster-area percentages. Earlier display-raster coverage values use a different 1 km area denominator and must not be compared as if they were the same statistic.

## Development coverage and agreement

| Method | Landslide coverage | Background coverage | Landslide agreement | Background agreement | National agreement |
|---|---:|---:|---:|---:|---:|
| 0.60 / 3 months | 58.3% | 45.4% | 85.5% | 62.5% | 81.6% |
| 0.60 / 2 months | 77.9% | 62.7% | 84.9% | 61.9% | 80.4% |
| 0.50 / 2 months | 83.8% | 73.6% | 80.8% | 58.9% | 78.0% |
| Mean probability | 93.0% | 96.3% | 74.9% | 55.4% | 74.4% |

Agreement is broad GLC/Dynamic World agreement, not ground-truth accuracy. Relaxing the confidence rule or using mean probabilities increases coverage while systematically reducing agreement.

## Class consistency

For national-grid overlap rows:

| Method | GLC cropland → DW trees | GLC shrub → DW trees | GLC trees → DW trees |
|---|---:|---:|---:|
| 0.60 / 3 months | 145 | 177 | 1,472 |
| 0.60 / 2 months | 218 | 270 | 2,058 |
| 0.50 / 2 months | 255 | 296 | 2,108 |
| Mean probability | 355 | 355 | 2,538 |

The additional coverage does not resolve ontology disagreement. It exposes more cropland and shrub cells classified as trees. Wetland/mangrove relationships remain ambiguous and excluded from primary-agreement interpretation.

## Geographic coverage

Under the recommended experimental 0.60/two-month rule, national point coverage remained geographically uneven. Examples across 2022–2025 include Johor at roughly 49–54%, Sabah at 52–71%, Melaka at 44–67%, Sarawak at 69–82%, Pahang at 75–79%, and Kuala Lumpur at 100% on a very small denominator. Coverage must therefore be reported by state rather than only nationally.

## Recommendation

For any further harmonisation research, retain threshold 0.60 and reduce the valid-month requirement from three to two. This is the best observed balance:

- It gains approximately 20 percentage points of national coverage.
- Broad national agreement falls by only about 1.2 percentage points.
- Landslide and background agreement fall by less than one percentage point.
- It preserves the stronger 0.60 per-image confidence criterion.

Do not select the mean-probability method merely for its 95–96% coverage. Its national agreement is about seven percentage points below baseline, development agreement declines more strongly, and cropland/tree and shrub/tree disagreements increase.

Even the recommended method leaves about 26–30% of national points unclassified and retains major semantic disagreement. Dynamic World should therefore remain an experimental harmonised input, not yet an operational replacement for GLC-FCS30D. Model retraining is not justified until the broad crosswalk, missing-cell policy and acceptance thresholds are predeclared. A separate comparison with MODIS MCD12Q1 annual land cover may be useful because it supplies annual classifications and quality layers through 2024, but its 500 m resolution and different ontology would create another feature definition requiring independent validation. ESA WorldCover is 10 m but only supplies a 2021 reference and does not solve annual updating.

## Chapter 4 summary

A sensitivity experiment separated Dynamic World scene availability, pixel masking, confidence rejection and minimum-month requirements at fixed landslide, background and national-grid coordinates. Ten annual-composite methods were compared. The original 0.60 probability and three-month rule rejected many locations primarily because only one or two confident months were available. Retaining the 0.60 confidence threshold while requiring two months increased national point coverage from approximately 50–58% to 70–74%, with only a small reduction in broad product agreement. More permissive thresholds and annual mean-probability classification increased coverage further but amplified disagreement, particularly the classification of GLC cropland and shrubland as Dynamic World tree cover. The two-month, 0.60 method is recommended only for continued controlled research; no model retraining or operational publication was enabled.
