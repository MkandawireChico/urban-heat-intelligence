# Phase 4 Prompt 7: complete population processing

## Objective

Prepare the verified WorldPop Malawi 2024 constrained population-count raster for use on the frozen Blantyre analytical grid. Produce transparent support, missingness, conservation diagnostics and provisional planning-area summaries.

## Frozen analytical geography

Population processing uses the Phase 2 common analytical grid, not the separate Phase 4 30 m thermal-coverage grid.

- CRS: EPSG:32736 (WGS 84 / UTM zone 36S).
- Resolution: 100 m.
- Dimensions: 175 × 216.
- Transform: [100, 0, 710300, 0, -100, 8263500].
- Study mask: cell centre inside the dissolved union of 26 provisional World Bank planning areas; all_touched=false.
- Expected inside-mask cells: 23,636.
- Boundary checksum: 16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291.
- Frozen grid record: data/reference/phase2_prompt6_analysis_geography_grid_freeze.json.

The 100 m grid avoids presenting the approximately 100 m WorldPop source as 10 m or 30 m information. The Phase 4 30 m EPSG:32736 thermal coverage grid has a different purpose and denominator.

## Source

WorldPop, Malawi constrained population counts for 2024, 3 arc-second, R2025A v1 alpha release.

- DOI: 10.5258/SOTON/WP00839.
- Licence: CC BY 4.0.
- Expected source SHA-256: 44a4f8a9ead22000bcfdf0df81861194cffe55757a02c1ebc5289f572bc06b88.
- Units: people per native source pixel.
- Source NoData: -99999.
- Interpretation: modelled population estimates, not census observations, enumerated residents or real-time population.

The workflow reacquires the official source and checks its checksum before processing.

## Processing method

The builder reprojects source population counts to the 100 m target grid with GDAL Rasterio Resampling.sum. This uses overlap-weighted summation of contributing source-cell counts. Bilinear and cubic interpolation are prohibited for population counts.

A second warp uses average resampling on a binary source-validity layer to estimate the valid-source fraction supporting each target cell. The products distinguish:

- Supported cells: valid source support greater than zero.
- Full-support cells: valid-source fraction at least 0.999.
- Partial-support cells: positive support below 0.999.
- Missing cells: no valid source support.

No population is invented for fully missing cells. A separate partial-cell sensitivity divides partial-cell counts by their valid-source fraction. This assumes uniform population density within each partially supported target cell. The sensitivity is not the primary estimate and does not fill fully missing cells.

## Conservation and boundary diagnostics

The report compares:
1. The source-grid population sum where source pixel centres fall inside the dissolved study boundary.
2. The aligned target-grid sum where target pixel centres fall inside the same boundary.

These masks use different cell sizes and grids. The difference therefore includes boundary discretisation and reprojection effects. It is a transparent diagnostic, not a pure algorithmic conservation error or a pass/fail equality test.

The planning-area summaries are generated independently from the 26 source polygons using the same target-grid cell-centre rule. The report checks for overlapping and unassigned study-grid cells. The planning-area totals should reconcile with the study-grid total when the polygons form a non-overlapping complete partition.

## Outputs

The workflow artifact contains:

- Aligned 100 m population-count GeoTIFF.
- Valid-source-fraction GeoTIFF.
- Valid-support mask GeoTIFF.
- CSV summaries for the 26 provisional planning areas.
- Machine-readable processing and missingness report.
- Original WorldPop source raster and its acquisition/checksum receipt.

## Scientific and governance limits

- WorldPop R2025A v1 is an alpha release.
- The 26 World Bank polygons are provisional planning areas, not confirmed legal wards.
- The separate NSO 2018 reference has 23 wards. No approved crosswalk exists. No NSO population join is performed.
- Do not describe the output as census counts or actual enumerated residents.
- Population totals do not establish heat exposure, vulnerability, health risk or intervention suitability.
- The 100 m grid does not imply 100 m positional or thematic accuracy.
- The output remains review_required pending inspection of the live processing report and raster artifact.

## Execution

Run .github/workflows/phase4-prompt7-population-processing.yml.

The workflow runs deterministic remapping tests, reacquires and checksum-verifies WorldPop, creates aligned products and uploads the full source and QA package. No application deployment or branch merge is performed by this workflow.
