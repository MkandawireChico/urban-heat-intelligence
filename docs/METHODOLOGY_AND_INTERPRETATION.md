# Methodology and Interpretation Reference

## Purpose

This document records the spatial, temporal and measurement assumptions behind the current Blantyre analytical screening release. It is the technical reference for interpreting the integrated dataset and application. The portfolio case study presents the implemented work and its contribution; detailed source qualifications and interpretation rules belong here.

## 1. Study geography

The current analytical workspace uses 26 polygons from the World Bank Malawi City Extents dataset for Blantyre. The source archive is dated 24 February 2018 and is distributed under CC BY 4.0. The archive contains one polygon layer with 26 ward polygons. The city outline in the project is derived by dissolving those polygons.

The 26 source polygons have not been established as equivalent to the 23 NSO 2018 census wards. The project therefore uses the 26-area geography as a consistent study framework for data integration and spatial summaries. It does not assign NSO ward identities to those polygons.

Geometry validation checks structure, unique source identifiers, empty geometries and positive-area overlaps. These checks establish processing integrity. They do not independently establish legal boundary authority, positional accuracy, completeness or current planning status.

Reference files and workflow:
- `docs/GEOJSON_BOUNDARY_WORKFLOW.md`
- `docs/DATA_CATALOGUE.md`, Blantyre boundary decision
- `data/boundaries/processed/blantyre_city_2018.geojson`
- `data/boundaries/processed/blantyre_wards_2018.geojson`

## 2. Population evidence

The project uses WorldPop Global2 R2025A 2024 population counts at approximately 100 m resolution. The product is a modelled gridded population surface. Planning-area totals are spatial aggregates of the surface, not census enumerations or counts of people observed at a particular time of day.

The integrated planning-area estimates total approximately 977,271. Valid-pixel coverage varies by area; 13 of the 26 areas fall below the 95% coverage threshold used in the readiness report. Population density uses the EPSG:32736 planning-area area denominator. Missing raster support is retained as missing and is not converted to zero.

Source:
- DOI: https://doi.org/10.5258/SOTON/WP00839
- `docs/INDICATOR_ANALYTICAL_READINESS.md`
- `docs/GEOSPATIAL_PROCESSING.md`

## 3. Satellite vegetation evidence

Sentinel-2 Level-2A observations provide surface-reflectance inputs for NDVI summaries. NDVI is calculated from near-infrared and red reflectance:

`NDVI = (NIR - Red) / (NIR + Red)`

The current integrated release uses two separate single-scene observations: 4 September 2025 and 16 October 2025. September valid-pixel coverage is 99.46% citywide, with 25 of 26 areas meeting the 95% coverage threshold. October coverage is 99.95%, with all 26 areas meeting the threshold. Two additional planning-area NDVI summary artifacts dated 2 November and 28 November 2025 are registered in the private dataset registry, but they are not included in the current integrated join and remain review_required.

These are separate observation snapshots. They are not treated as a validated seasonal trend. NDVI represents spectral vegetation greenness. It is not a direct measurement of tree canopy, shade access, evapotranspiration, air temperature, indoor temperature or personal heat exposure. An association between greenness and another spatial variable does not establish intervention cooling causality.

## 4. Land-cover evidence

ESA WorldCover 2021 provides the land-cover classes used for planning-area summaries. Approximately 236.29 km² of classified area is represented across the 26 study areas, with 100% valid classified-pixel coverage in the current zonal output.

Coverage describes the presence of classified pixels in the processed study geometry. It does not measure local thematic accuracy. The classification is used to describe mapped land-cover composition, not as locally verified ground truth.

## 5. OpenStreetMap context

The project acquired a clipped Malawi OpenStreetMap extract on 26 December 2026 and processed 198,545 features for the study area. The dated extract has a 12,422,806-byte gzip payload and expands to 204,374,202 bytes. The 26-area indicator reports describe mapped buildings, roads, amenities and related urban context. The optional interactive overlay contains 13,761 simplified road, amenity and healthcare features and omits 184,150 individual building footprints to control response size. Area-level building indicators remain available. The overlay is 3,404,424 bytes in the remote real-data audit.

OpenStreetMap is volunteered geographic information. Feature coverage, tagging practices, positional accuracy and update history vary across locations and feature types. A feature count or density therefore describes the mapped dataset, not a complete inventory of real-world infrastructure. The extract and indicators remain review_required.

## 6. Thermal evidence

Landsat Collection 2 Level-2 surface-temperature data and ASTER GED were assessed through a reproducible five-scene remote diagnostic. The selected scenes cover the study boundary at the STAC footprint level, but the valid thermal support is extremely limited. The 30 m delivered ST_B10 rasters contain 946 raw support cells across the five-scene union (0.360% of the 262,667-cell diagnostic grid). After quality masking, 362 cells remain (0.138%). No cell is valid across all five scenes. This is below the user-confirmed 0.990% spatial-coverage target. The target's denominator and aggregation rule still need formal documentation; the reported fractions use the diagnostic study grid.

The five-scene emissivity audit found that every valid ST_B10 pixel also has valid ST_EMIS and ST_EMSD support, with zero ST_B10 pixels lacking emissivity support. This supports missing or rejected ASTER GED emissivity as the mechanism associated with the missing thermal support in this selected scene set. The five source grids also have different transforms, so a multi-scene composite requires an explicit alignment method. Alignment cannot create missing thermal observations. These five scenes are held and are not approved for citywide or planning-area thermal analysis.

A separate Sentinel-3 SLSTR Level-2 LST product provides broad morning thermal context. Eleven daytime observations from 1 September to 29 October 2025 produced 1,402 quality-filtered pixel observations and summaries for all 26 provisional planning areas, with 7 to 11 valid scenes per area. Its nominal resolution is approximately 1 km. It is not a neighbourhood-scale 30 m dataset, a daily maximum heat product or a replacement for the held Landsat analysis. The results remain review_required. See [Sentinel-3 SLSTR screening](SENTINEL3_SLSTR_LST_SCREENING.md).

Land-surface temperature is a satellite-derived surface property at the time of overpass. It is distinct from near-surface air temperature, indoor temperature, personal heat exposure and clinical heat risk. Thermal analysis requires appropriate scene selection, pixel-level quality masking, spatial coverage assessment and validation against suitable reference observations.

## 7. Indicator registry and comparison rules

The analytical indicator registry contains 15 indicator profiles. Each profile records its definition, source, unit or denominator, spatial allocation, temporal reference and review status. All 15 profiles currently carry `review_required`. The separate Supabase dataset registry contains 17 acquired dataset and report artifacts; these counts describe different registry objects and must not be conflated.

The readiness process evaluates data quality, spatial allocation, temporal relevance, denominator integrity and evidence gaps separately. It does not combine these dimensions into an arbitrary numerical score.

No indicator pair is currently approved for comparative screening. No composite vulnerability score, heat-risk ranking or planning-area priority order is produced by this release. The comparison gate remains closed until the relevant indicators have evidence-based approval and construct and comparability requirements are documented.

See:
- `docs/INDICATOR_ANALYTICAL_READINESS.md`
- `docs/INDICATOR_REGISTRY_AND_REVIEW.md`
- `docs/SENTINEL3_SLSTR_LST_SCREENING.md`

## 8. Interpretation and decision use

The current outputs support exploratory spatial analysis, area-level evidence review and technical demonstration. They are not individual-level exposure estimates or clinical risk assessments. Area-level patterns are descriptive and do not establish causality or predict the cooling effect of an intervention.

Adaptation planning also requires locally grounded information about site conditions, land tenure, service access, implementation costs, maintenance, community priorities and institutional responsibilities. Those dimensions need appropriate local evidence and stakeholder review before intervention choices are assessed.

## 9. Evidence development priorities

The next research stage should:

1. Compare the 2018 study geography with current reference data held by the relevant national and local custodians, and document the spatial crosswalk where one is supported.
2. Assess population coverage and sensitivity against suitable independent population references.
3. Review Sentinel-2 observation comparability and extend the vegetation evidence series where suitable scenes are available.
4. Assess land-cover classes against appropriate local reference samples.
5. Evaluate OSM coverage and positional quality against independent urban feature inventories.
6. Develop a defensible thermal observation series with appropriate spatial coverage and reference validation.
7. Complete indicator construct, denominator, temporal and decision-relevance review before enabling comparisons.
8. Incorporate local planning knowledge, field observations and community priorities into adaptation feasibility assessment.

## 10. Related technical records

- `docs/DATA_CATALOGUE.md`
- `docs/GEOJSON_BOUNDARY_WORKFLOW.md`
- `docs/GEOSPATIAL_PROCESSING.md`
- `docs/INDICATOR_ANALYTICAL_READINESS.md`
- `docs/INDICATOR_REGISTRY_AND_REVIEW.md`
- `docs/DECISION_SUPPORT_APPLICATION.md`
- `docs/FINAL_DEMONSTRATION_AND_PORTFOLIO_READINESS.md`
