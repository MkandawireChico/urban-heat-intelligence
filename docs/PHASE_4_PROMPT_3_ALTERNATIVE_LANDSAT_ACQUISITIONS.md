# Phase 4, Prompt 3: alternative Landsat acquisition inventory

## Purpose

Determine whether the full Landsat 8/9 Collection 2 Level-2 catalogue contains additional L2SP acquisitions over the provisional Blantyre study extent beyond the five September-November 2025 baseline scenes. Preserve all candidate dates and WRS path/row identities for later native-pixel evaluation.

## Method

- Query Microsoft Planetary Computer STAC collection `landsat-c2-l2` for 2018-01-01 through 2026-12-31.
- Use the preserved Blantyre boundary bounds for catalogue discovery, then require exact scene-footprint intersection with the dissolved study geometry.
- Retain Landsat 8 and Landsat 9 L2SP items with an ST_B10 / lwir11 asset.
- Record scene cloud percentage without filtering it. Whole-scene cloud percentage is metadata, not study-area pixel QA.
- Record required QA asset availability, acquisition date, platform and WRS path/row.
- Compare the inventory with the five-scene September-November 2025 baseline.

## Important distinction

This prompt is a catalogue inventory, not a pixel-support audit. It does not download every candidate raster, run QA_PIXEL / QA_RADSAT / ST_QA masks, calculate temporal union or common support, or resample native masks onto the frozen 30 m EPSG:32736 grid. A scene listed as eligible is a candidate for native-pixel review only.

## Acceptance and publication

The frozen denominator is 262,633 study-area cells. The project-defined temporal-union screening threshold is 0.99%, or at least 2,601 unique post-QA valid cells. Prompt 3 does not relax this threshold. A catalogue inventory cannot establish whether the threshold passes. City-wide Landsat LST publication, seasonal comparisons, trends and composites remain on hold pending a separate pixel-level audit on the corrected grid.

## Scientific restrictions

- No interpolation or manufactured thermal observations.
- No substitution of brightness temperature or raw radiance for L2SP surface temperature.
- LST is not air temperature, indoor temperature, personal exposure or clinical risk.
- The 26 source planning polygons are not confirmed NSO wards and no crosswalk is implied.

## Reproducibility

The workflow tests the catalogue classification logic, then runs a live STAC inventory and uploads the JSON report as a workflow artifact. The report includes the complete returned catalogue metadata, eligible candidates, counts by year/month and WRS path/row, and a SHA-256 digest printed by the workflow.
