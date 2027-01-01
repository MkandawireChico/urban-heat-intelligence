# Phase 4, Prompt 3: alternative Landsat acquisitions and pixel-level QA

## Catalogue inventory

Microsoft Planetary Computer STAC collection `landsat-c2-l2` was queried for 2018-01-01 through 2026-12-31. The inventory retains Landsat 8/9 L2SP scenes whose footprints intersect the provisional Blantyre study extent. Scene cloud percentage is retained as metadata and is not treated as pixel QA.

The successful catalogue run identified 309 eligible L2SP scenes, including 304 nonbaseline acquisitions. WRS path/row 167/071 accounts for 308 scenes; one scene belongs to 168/071. All 309 eligible records exposed the required QA asset metadata.

## Pixel-level QA shortlist

A fixed six-scene shortlist is evaluated from the same WRS path/row and September-November seasonal window:

| Acquisition | Scene ID | Scene cloud metadata |
|---|---|---:|
| 2024-09-19 | LC08_L2SP_167071_20240919_02_T1 | 0.03% |
| 2024-09-27 | LC09_L2SP_167071_20240927_02_T1 | 0.06% |
| 2024-11-06 | LC08_L2SP_167071_20241106_02_T1 | 0.54% |
| 2026-09-01 | LC09_L2SP_167071_20260901_02_T1 | 1.27% |
| 2026-10-19 | LC09_L2SP_167071_20261019_02_T1 | 0.99% |
| 2026-11-28 | LC08_L2SP_167071_20261128_02_T1 | 1.11% |

The shortlist is a processing-efficiency choice, not a scientific acceptance decision. Cloud metadata does not replace QA_PIXEL, QA_RADSAT or ST_QA. The workflow downloads ST_B10 and all three QA assets plus MTL metadata, applies the existing QA policy and 2 K ST_QA uncertainty screen, then measures valid support on the fixed grid.

## Fixed-grid evaluation

- CRS: EPSG:32736 (WGS 84 / UTM zone 36S).
- Resolution: 30 m.
- Study-area denominator: 262,633 cells.
- Project-defined temporal-union screen: 0.99%, requiring at least 2,601 unique post-QA valid cells.
- Reported separately: each scene's support, temporal union, common-scene intersection and support within each of the 26 provisional planning areas.
- The workflow fails closed if the reconstructed study-area denominator differs from 262,633.

The 30 m delivery grid is an analytical alignment grid. It does not imply independent 30 m thermal measurement detail.

## Decision rules

A temporal-union screen pass is not approval of a composite, seasonal comparison, trend or city-wide representativeness. The workflow always leaves `composite_approved=false` and `publication_status=hold`. A separate scientific review must assess spatial distribution, temporal comparability, per-area support and whether the intended analysis is defensible.

No interpolation or manufactured thermal observations are permitted. Landsat LST is not air temperature, indoor temperature, personal exposure or clinical heat risk. The 26 planning polygons remain provisional and are not crosswalked to the 23 NSO census wards.

## Reproducibility

The GitHub Actions workflow runs focused tests, provisions checksum-pinned boundary data, rebuilds the frozen grid, retrieves the fixed STAC items, downloads and processes the six scenes, runs the pixel-level QA audit, and uploads reports, source metadata and support rasters. Signed asset query strings are not written into the selection file or provenance metadata.
