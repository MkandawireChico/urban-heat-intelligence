# Phase 2 Prompt 8: Scientific and analytical verification

Date: 2026-12-26
Branch: redesign/blue-interface-foundation
Reviewed source commit: 0ab0db8078603f4f1a426c4a2f38136de1ec381b

## Evidence boundary

This review combines repository source and documentation inspection with previously recorded local acquisition and integration results. The current Git tree does not contain the compiled 26-area integrated CSV/JSON, indicator profile outputs, boundary files, or raster assets. Their current bytes, checksums and per-area values could not be independently re-read from this branch during this prompt.

No geospatial processing, raster revalidation, indicator compilation, or scientific tests were executed. The analytical screening and Landsat safeguard workflows inspected are configured for workflow_dispatch only. No successful run evidence was available. This report distinguishes documented/local prior results from fresh branch verification.

## Geography and integrated data

- The analysis uses 26 provisional planning-area polygons from a 2018 World Bank boundary package.
- These polygons are not confirmed as current legal/planning areas and are not reconciled to the 23 NSO 2018 census wards.
- The integrated dataset was previously reported as 26 records and 113 fields, joined on stable ID_ identifiers. Its generated CSV/JSON are not present in the current Git tree.
- Do not label the 26 polygons as official wards or imply a verified crosswalk.

## Indicator registry and readiness

The repository registers 15 indicators: WorldPop 2024 population estimate and density; Sentinel-2 September and October 2025 mean NDVI; seven ESA WorldCover 2021 class fractions; and four OpenStreetMap context measures.

The readiness report in docs/INDICATOR_ANALYTICAL_READINESS.md records:
- 15 of 15 indicators as review_required.
- 0 approved comparisons.
- No composite vulnerability score, weights, area ranking, causal inference or intervention-effect estimate.
- WorldPop valid-pixel coverage below 95% in 13 areas.
- September NDVI coverage at or above 95% in 25 areas.
- October NDVI coverage at or above 95% in all 26 areas.
- WorldCover classified coverage of 100% in all 26 areas.
- OSM completeness and positional accuracy unverified.

Previously recorded local integration metrics specify WorldPop coverage from 53.16% to 100%, with a median of 95%. These figures were not recomputed in this repository review.

### Indicator interpretation

- WorldPop is a modelled 2024 population surface, not a census count. The estimate uses valid pixel support. Areas below the 95% coverage threshold require sensitivity analysis.
- September and October NDVI are single-scene vegetation greenness observations. Their different platform/acquisition conditions do not establish a defensible temporal-change pair. NDVI is not tree canopy, shade, cooling or heat exposure.
- WorldCover 2021 v200 is modelled land cover. Complete classified-pixel coverage does not establish local thematic accuracy.
- OSM is volunteered geographic information. Mapped feature density is not a complete infrastructure inventory or evidence of service access, quality or capacity.

## Landsat surface-temperature evidence

The five selected Landsat 8/9 Collection 2 Level-2 scenes were previously downloaded locally and passed asset checksum, L2SP MTL and within-scene raster alignment checks.

The recorded common pixel coverage across all five scenes is only 0.307% of the AOI pixels. Coverage in at least one scene is 0.341%. Only 806 of 262,646 AOI pixels were valid in every scene, and 896 were valid in at least one scene. This is inadequate for a representative citywide multi-scene surface-temperature product.

Pixel-level QA, ST_QA uncertainty screening, valid-pixel coverage assessment and reviewed LST outputs remain outstanding. Scene cloud percentage and successful asset download do not establish usable city coverage. Do not promote the five-scene set as a citywide heat map or use it for area ranking.

LST is a satellite-derived surface property at overpass time. It is not air temperature, indoor temperature, personal exposure, clinical heat risk or a heat-health outcome.

## ASTER GED

Previously recorded native-grid ASTER GED valid coverage was approximately 0.228% of the AOI. This is insufficient for citywide planning-area inference. No ASTER-derived area indicator should be presented as representative Blantyre coverage.

## Analytical safeguards in code

Source review confirms:
- The indicator readiness compiler keeps construct, spatial, temporal, denominator and evidence gaps separate.
- The comparison engine requires matching boundary checksum and area ID field, identical area membership, explicit construct and aggregation metadata, coverage thresholds, and profile-bound review approvals.
- Missing, suppressed, not-calculable and quality-hold values are not imputed as zero.
- Comparisons are pairwise and descriptive. No normalisation, composite score, ranking or causal claim is generated.
- The analytical screening API validates report structure, area IDs, provenance hashes and active boundary checksum before serving the report.
- The unified quality assessment is an evidence checklist. A declared pass does not independently inspect source files or automatically approve catalogue indicators.

The code-level tests exist, including tests for 15-indicator readiness, comparison blockers, profile checksum binding, API boundary mismatch, duplicate IDs and unified quality assessment. They have not been executed successfully in this phase.

## Documentation consistency issue

docs/GEOSPATIAL_PROCESSING.md still contains an older statement that the project does not yet claim to have downloaded or processed Blantyre imagery and population data. This conflicts with later acquisition records in docs/BLANTYRE_LANDSAT_2025_ACQUISITION.md, docs/WORLDPOP_2024_ACQUISITION.md, docs/BLANTYRE_SENTINEL2_ACQUISITION.md and docs/BLANTYRE_WORLDCOVER_2021_ACQUISITION.md.

The later acquisition documents should be treated as source-specific records. The older blanket statement should be revised in a documentation cleanup so it does not erase valid acquisition progress. This report does not edit the older document.

## Release-blocking scientific gaps

1. The 2018 26-polygon geography has no verified crosswalk to authoritative current planning areas or the 23 NSO wards.
2. The integrated dataset and derived profiles are not present in the current Git tree for reproducible branch-level checksum review.
3. All 15 registered indicators remain review_required; none are approved for screening comparisons.
4. WorldPop coverage requires sensitivity analysis and independent population validation.
5. Sentinel-2 NDVI temporal comparability has not been established.
6. WorldCover local accuracy has not been validated.
7. OSM completeness and positional accuracy remain unknown.
8. Landsat and ASTER GED valid support is insufficient for citywide inference.
9. Raster processing and scientific test suites have not produced a successful execution record in this phase.

## Outcome

Scientific and analytical source review completed. The current evidence supports a multi-source exploratory data platform with explicit quality gates, not a validated heat-risk model, official ward assessment, area ranking or intervention prioritisation system.

No scientific status was promoted. No source data, raster, profile, indicator, API output or boundary was modified. No merge or deployment was performed.
