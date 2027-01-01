# Phase 4 Prompt 8: complete land-cover and OSM processing

## Objective

Produce auditable WorldCover class-area summaries and dated OpenStreetMap (OSM) spatial summaries for the 26 provisional Blantyre planning areas. This is a non-thermal workflow and proceeds independently of the thermal evidence publication hold.

## Geography

- Study boundary: provisional World Bank-derived 2018 Blantyre geometry.
- Planning areas: 26 polygons, identifier field `ID_`.
- These polygons are planning units, not confirmed legal wards.
- The separate NSO 2018 reference has 23 wards. No approved crosswalk exists.
- OSM area measurements use EPSG:32736.

## WorldCover source and method

- Product: ESA WorldCover 2021 v200.
- Native resolution: 10 m.
- DOI: https://doi.org/10.5281/zenodo.7254221
- Licence: CC BY 4.0.
- Attribution: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.
- Categorical class codes are retained. The source is not bilinearly or cubically resampled.
- Class area uses WGS84 geodesic pixel area by raster row.
- Planning-area inclusion follows the raster pixel-centre rule.
- NoData is excluded from class fractions. NoData is never converted to a class.
- Each planning-area class fraction uses valid classified area as its denominator.
- The aggregate class-area table is the sum of the 26 planning-area summaries. Planning polygons are checked for unique IDs, valid codes, class-area reconciliation and class fractions summing to one.

The builder creates:
- `worldcover_class_area_totals.csv`: class code, class label, area, share of valid classified area and reference year.
- `worldcover_planning_area_class_summary.csv`: class area and class fraction for every planning area.
- Original clipped raster, raster report, source tile, discovery and acquisition manifests.

## Local validation and interpretation

The available local evidence does not include a Blantyre reference sample, confusion matrix or field validation. The validation status is therefore `not_available_no_local_reference_sample_or_confusion_matrix`.

A valid classified-pixel coverage rate is not thematic accuracy. Global product validation is not substituted for local validation. WorldCover 2021 is historical, not a current survey. Built-up class is not a building footprint, occupancy or building-condition measurement. Tree-cover class is not canopy height, shade access or measured cooling. No heat exposure, health-risk or intervention-suitability claim is derived from class proportions.

## OpenStreetMap source and method

- Provider: OpenStreetMap contributors.
- Original acquisition: HTTPS Overpass API, 16 spatial batches.
- Pinned snapshot used by this workflow: Overpass base timestamp 2026-12-26T06:32:34Z; retrieval timestamp 2026-12-26T06:38:15.397752+00:00.
- The original uncompressed payload SHA-256 is `43a942438268325c9b43c8551186dc4a1d9293cc21260b5ff463a96f33a4a9f5`; the compressed payload SHA-256 is `dcde81000c030a06bb4a8e68a7c1ab28091e4f7dc26283b3827e3f297a1515cd`.
- A fresh Overpass request during Prompt 8 returned HTTP 429. The workflow therefore installs the previously verified snapshot from the checksum-pinned project data bundle. It does not repeatedly retry or silently substitute a different extract.
- Preserve the original Overpass `osm_base_timestamp` and retrieval timestamp in the metadata sidecar.
- Attribution: © OpenStreetMap contributors.
- Licence: Open Database License (ODbL).
- Acquisition queries tagged nodes and ways, then clips returned geometries to the provisional study boundary.
- The snapshot is retained with the artifact, together with its sidecar and SHA-256 checksum.
- Building footprints are clipped and measured within planning areas.
- Roads are measured as mapped highway line length within planning areas.
- Building counts and road lengths are normalised by projected planning-area km².
- Amenities are counted by OSM amenity tag.
- Healthcare facilities are counted from healthcare tags and selected healthcare amenity values. A dual-tagged object is counted once in the healthcare total.
- Land-use and natural polygon areas are reported by tag value. Overlapping polygons are not dissolved and these areas are not mutually exclusive.

The OSM output includes JSON and CSV planning-area tables with building counts/density, building footprint area/fraction, mapped road-way count, road length/density, amenity counts by type, healthcare facility counts by type, and land-use/natural polygon area summaries.

## OSM completeness and legal limitations

The query does not request relations. Relation-only multipolygons are absent. The extract is a focused tagged node/way snapshot, not a complete OSM database. The source is volunteered geographic information. Mapping completeness, positional quality and update frequency vary by feature type and location. Zero mapped features do not establish absence on the ground.

OSM counts do not establish facility capacity, opening status, service quality, deduplicated real-world facility counts, road quality, walkability or accessibility. OSM land-use/natural polygons can overlap and are not a substitute for the ESA classification. Retain attribution and review ODbL database-rights and share-alike obligations before redistribution.

## Reproducible execution

Run `.github/workflows/phase4-prompt8-landcover-osm.yml`.

The workflow:
1. Runs Prompt 8 validation tests and existing OSM indicator tests.
2. Reacquires and verifies ESA WorldCover 2021 v200.
3. Installs and checksum-verifies the dated OSM snapshot from the project data bundle, then verifies feature geometry, timestamp and ODbL metadata.
4. Compiles planning-area OSM indicators.
5. Builds WorldCover aggregate and per-area CSV tables.
6. Writes a machine-readable cross-source validation report.
7. Uploads the source snapshot, rasters, reports, CSVs and checksums as one 90-day artifact.

The workflow does not deploy the application or merge branches.

## Acceptance checks

- WorldCover source tile checksum matches the known source.
- Every WorldCover class code belongs to the official legend.
- Per-area class areas reconcile with valid classified area.
- Per-area class fractions sum to one.
- No unsupported class codes are present.
- Local accuracy evidence is explicitly reported as unavailable.
- OSM snapshot and retrieval timestamps are present.
- OSM attribution and ODbL declarations are present.
- OSM planning-area summary contains 26 records.
- Building density, road density and healthcare metrics are present.
- Relation omission and mapping-completeness limitations are explicit.
- Source payloads and generated outputs are retained with SHA-256 provenance.

## Status

The branch is isolated as `phase4/prompt-8-land-cover-osm`. The processing workflow must complete and its artifact must be checked before this prompt is marked verified. Product status remains review-required even after successful processing because local land-cover accuracy and OSM completeness are not established.
