# Phase 1 Prompt 8: Dataset registry metadata normalization

Audit date: 31 December 2026
Supabase project: `vkpurosmomfwuegsjfsz`
Schema/table: `uhi.dataset_registry`

## 1. Live schema and current gaps

The table uses nullable text fields for provider, product, source URL, licence, attribution and CRS; nullable date fields for temporal start/end; and a nullable timezone-aware timestamp for acquired_at. Geographic scope is required.

All 17 current registry rows have null values for provider, source URL, licence, attribution, CRS, temporal start, temporal end and acquired_at. Product name and description are also null. Every row currently uses the broad geographic label `Blantyre, Malawi`.

The existing operational state is:

| Field | Current count |
|---|---:|
| Current registry rows | 17 |
| Review required | 17 |
| Published visibility | 4 |
| Private visibility | 13 |
| Lifecycle available | 4 |
| Lifecycle acquired | 13 |
| Data role published | 4 |
| Data role processed | 13 |

The four boundary objects are visible under `published/` but remain `review_required`. Metadata normalization must not change their visibility or imply scientific approval.

## 2. Standard geography label

Proposed geographic scope for all 17 artifacts:

`Blantyre, Malawi; provisional World Bank 2018 26-polygon geography; not confirmed NSO census wards`

This distinguishes the study-area context from a legally authoritative or census-aligned ward system.

## 3. Field rules

- Keep `acquired_at` separate from `created_at`, `updated_at` and `published_at`. The latter fields record Storage intake or publication transitions.
- Populate CRS only when the stored artifact itself contains spatial coordinates. The planning-area CSV and JSON summaries are tabular records without embedded geometry. Record their source raster CRS in metadata instead.
- Do not assign a single licence to integrated products derived from WorldPop, Sentinel-2, WorldCover and OSM. Preserve each component licence and complete compatibility and attribution review.
- Do not infer source acquisition dates from Storage upload timestamps.
- Keep unknown values null.
- Preserve all current review, visibility, lifecycle and data-role states.

## 4. Candidate metadata by source

### Boundary artifacts

The boundary QA report supports World Bank Data Catalog as provider, the Malawi City Extents catalogue URL, CC BY 4.0, source attribution, EPSG:4326 for GeoJSON geometry, and a 2018 reference epoch. It also records source archive and delivery-package checksums.

The canonical source identity map still lacks a matching World Bank acquisition event. Link this source evidence into the provenance register before treating the structured metadata as final. Keep exact temporal start/end and acquired_at null until the source's temporal extent and acquisition timestamp are documented. Sidecar JSON files should not receive a geometry CRS value.

### OpenStreetMap summaries

The two OSM area-summary artifacts have a dated source snapshot: replication timestamp 2026-12-26T06:32:34Z and retrieval timestamp 2026-12-26T06:38:15.397752Z. Candidate provider, source URL, ODbL 1.0 licence and © OpenStreetMap contributors attribution are supported by the source provenance record.

The CSV and JSON are tabular summaries. Keep the structured CRS field null and record the source geometry CRS and provisional boundary reference in metadata.

### Sentinel-2 summaries

Four single-scene summaries have exact scene IDs, acquisition timestamps, cloud cover, valid-pixel fractions and B04/B08/SCL checksums in their processing sidecars. Candidate provider and source URL are documented. Retain the Copernicus Sentinel data terms and confirm the exact attribution notice before redistribution.

Each summary has a single acquisition date. The underlying scene CRS is EPSG:32736, but the stored area-summary JSON is tabular, so the structured CRS field should remain null. Record the scene CRS in metadata.

The 2025-11-28 scene comes from the expanded November search with an 80% cloud threshold. Keep its 29.646868% cloud cover and review-required state visible. It is not part of the current integrated join.

### WorldCover summary

Candidate provider, source URL, CC BY 4.0 licence, attribution, reference year 2021 and product version v200 are documented. The stored summary is tabular, so keep CRS null and record source raster CRS EPSG:4326 in metadata. Local thematic accuracy remains unassessed.

The clipped-raster SHA-256 was missing from the current source provenance record despite matching values in the processing sidecar and deployment manifest. This staged change corrects the provenance field to `fd3695cf9c3d799dd8174f6e4c7baef4577186baed6eeed286e7f705498d8f66`.

### WorldPop summary

Candidate provider, source URL, CC BY 4.0 licence, attribution, 2024 reference year, R2025A v1 release and source-raster checksum are recorded. The source raster was retrieved on 2026-12-23 at 13:32:21.864956 UTC. The 26-area summary is tabular, so keep CRS null and record source raster CRS EPSG:4326 in metadata.

The release is alpha. Preserve this status and the modelled-estimate-not-census limitation.

### Integrated artifacts

Five integrated reports and tables depend on four source families: WorldPop, Sentinel-2, WorldCover and OSM. Do not populate a single provider, source URL, licence, attribution, CRS or temporal interval. Add the component source IDs, URLs, licence terms, source epochs, provisional geography and processing lineage to metadata. Complete a multi-source licence and attribution review before any public redistribution decision.

## 5. Staged changes and boundaries

- Added `data/registry_metadata_normalization_plan.json` with 17 candidate records.
- Corrected the WorldCover clipped-raster checksum in `data/source_provenance_current.json`.
- Added tests for candidate completeness and checksum alignment.
- No Supabase registry rows were updated.
- No review status, lifecycle status, visibility or data-role values were changed.
- No policies or Storage objects were changed.
- Tests were added but not run in this audit session.

## Outcome

The registry has a clear candidate metadata plan for all 17 current artifacts. Source-specific values are separated from uncertain fields, and multi-source licensing is not flattened into a false single licence. The WorldCover checksum discrepancy is corrected in the staged current provenance record. Boundary lineage still needs a canonical acquisition event before final acceptance.
