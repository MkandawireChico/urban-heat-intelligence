# Delivery readiness and integration plan

Updated: 20 December 2026

This document separates code implementation from verified project outputs. Features described as implemented below are present on draft delivery branches. They have not yet been merged into the primary working branch or run against live Blantyre source data.

## Implemented delivery components

### Data acquisition and provenance
- Checksum-verified preparation of the World Bank 2018 Blantyre city extent.
- Dissolved provisional city outline with a source and processing metadata sidecar.
- WorldPop Global2 R2025A acquisition at 100 m using the existing data-intake command.
- Landsat Collection 2 Level-2 STAC discovery.
- Explicit Landsat 8/9, L2SP, date, month and scene-cloud selection report.
- Correct mapping of Planetary Computer STAC asset key `qa` to the local ST_QA filename `st_qa.tif`.

### Landsat processing
- Windowed ST_B10 conversion to Celsius.
- QA_PIXEL masking for fill, dilated cloud, cirrus, cloud, cloud shadow and snow.
- QA_RADSAT bit 11 terrain-occlusion masking for Landsat 8/9. Bit 9 is unused for these platforms.
- Configurable ST_QA uncertainty threshold.
- Exact input-grid checks, source asset checksum verification and scene provenance tags.
- Scene quality gate for valid-pixel support, source metadata, raster checksums and exact grid compatibility.
- Explicit manual-review confirmation before median composite creation.
- Per-pixel median and valid-observation-count outputs.

### City-wide screening
- Projected 100 m analysis grid with a documented 200 m extent buffer.
- WorldPop sum alignment and Landsat LST average aggregation.
- Valid LST support fraction and population support fraction thresholds.
- One city-wide population-weighted satellite LST screening statistic.
- PDF and CSV report export with source checksums and limitations.

### Application review
- Browser-local Landsat discovery, selection and quality-report viewer.
- Browser-local city-wide screening report viewer on Heat & Exposure and Population pages.
- Local JSON report files are not uploaded by these viewers.

### Operational checks
- Read-only API and frontend smoke-test script.
- Optional database connectivity check.
- Focused CI workflows for the new processing modules.

## Scientific and geographic controls

- The World Bank 2018 extent remains provisional. The 26 source polygons are not reconciled with the 23 NSO 2018 census wards.
- No ward-level joins, ward rankings or official city boundary claims are made.
- WorldPop is modelled population, not census counts.
- Landsat values are satellite land-surface temperature, not air temperature, indoor temperature, personal exposure or clinical heat risk.
- A scene-quality pass identifies candidates for manual review. It does not approve analytical use.
- A composite is not automatically a seasonal climatology.
- Population-weighted LST is a spatial screening statistic, not an intervention cooling effect or causal estimate.
- No policy-facing results are published until source, spatial and analytical review is complete.

## Integration run still required

Do not mark the project complete until the following run has been performed and reviewed:

1. Merge the delivery pull requests in dependency order.
2. Install the project with geospatial and development extras.
3. Run the existing full test suite and the new focused tests.
4. Run formatting, lint and type checks. The known Ruff and mypy backlog is currently deferred, not declared clean.
5. Execute the Blantyre boundary, WorldPop and Landsat discovery workflow.
6. Review the selected Landsat scenes before downloading imagery.
7. Download, process and quality-check selected scenes.
8. Review and approve the scene set before building a median composite.
9. Align WorldPop and LST, calculate the city-wide screening result and review support thresholds.
10. Generate and inspect PDF and CSV exports.
11. Run frontend build/typecheck, API smoke tests and end-to-end workflow checks.
12. Verify the deployed application and confirm no provisional result is presented as an official or validated outcome.

## Current evidence status

- No new live WorldPop raster acquisition is claimed.
- No new Landsat imagery download or LST processing is claimed.
- No validated city-wide population-weighted LST result is claimed.
- New focused tests are authored but have not yet been run in the agreed integration phase.
- Existing baseline test evidence predates the new delivery components and must not be used as proof that these new components pass.
- Production smoke checks and database checks are not a substitute for end-to-end analytical validation.

## Release gate

The project is ready for demonstration only when the application, data pipeline, provenance records, report exports and operational checks work together on the reviewed source data. A successful build alone is not sufficient.
