# Phase 1 Prompt 15: Authoritative dataset metadata review

Audit date: 31 December 2026
Supabase project: `vkpurosmomfwuegsjfsz`
Schema/table: `uhi.dataset_registry`
Working branch: `phase1/prompt-14-original-raster-reproducibility`

## Decision

**METADATA CANDIDATES VERIFIED; LIVE REGISTRY NORMALIZATION NOT APPLIED.**

The live registry contains 17 current rows. All 17 lack descriptions, provider names, product names, source URLs, licences, attribution, CRS, temporal start/end and source acquisition timestamps. All 17 remain `review_required`.

The candidate plan has been reconciled against the live schema, current source provenance, processing sidecars and official source terms. The revised plan and field-by-field review are committed. No live registry values were changed.

## Live registry snapshot

A read-only query against `uhi.dataset_registry` confirmed:

| Field | Missing values |
|---|---:|
| description | 17/17 |
| provider_name | 17/17 |
| product_name | 17/17 |
| source_url | 17/17 |
| licence | 17/17 |
| attribution | 17/17 |
| crs | 17/17 |
| temporal_start | 17/17 |
| temporal_end | 17/17 |
| acquired_at | 17/17 |

Current state:
- 17 current records.
- 17 review_required.
- 4 published and available boundary artifacts.
- 13 private and acquired processed artifacts.
- All 17 have `is_current = true`.
- All records currently use the generic geographic scope `Blantyre, Malawi`.

The existing title field contains the source filename. The proposed product_name and description fields provide a human-readable label and explanation without replacing the original object path or checksum identity.

## Official source terms checked

### World Bank Malawi City Extents

The official catalogue describes the Malawi City Extents dataset as polygon shapefiles for Blantyre, Lilongwe, Mzuzu and Zomba, including wards. The Blantyre package is dated 24 February 2018. The catalogue specifies CC BY 4.0.

Source: https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents

This confirms source lineage and licence. It does not establish current legal boundary authority, current planning status or equivalence to NSO census wards. The two GeoJSON geometry records are eligible for EPSG:4326. Their sidecars are not spatial geometry and should keep top-level CRS null.

### WorldPop 2024 R2025A v1

The official WorldPop record confirms the 2024 Malawi constrained population-count product, 3 arc-second resolution, WGS84, DOI 10.5258/SOTON/WP00839, R2025A v1 and alpha status. WorldPop specifies CC BY 4.0.

Source: https://hub.worldpop.org/geodata/summary?id=74254

Use the official WorldPop provider, catalogue URL, attribution and 2024 reference period for the single-source planning-area summary. The source retrieval timestamp is recorded as 2026-12-23T13:32:21.864956Z. Keep EPSG:4326 in source-raster metadata, not the tabular summary's top-level CRS field.

### Copernicus Sentinel-2

The European Commission's Sentinel Data Legal Notice grants free, full and open access subject to the notice. For adapted or modified data distributed publicly, the required source notice is:

`Contains modified Copernicus Sentinel data 2025`

Source: https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice

The revised plan no longer treats Sentinel data as though it carried a generic CC BY licence. It records the Copernicus Sentinel Data Legal Notice and the exact modified-data attribution. Microsoft Planetary Computer is recorded as the access platform, not the original data provider.

Each of the four single-scene summaries has a documented acquisition date and timestamp. Keep top-level CRS null because the summary is tabular. Record the source raster CRS EPSG:32736 in additional metadata.

### ESA WorldCover 2021 v200

ESA's official data-access page confirms the WorldCover 2021 v200 product, CC BY 4.0 and the attribution text:

`© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium`

Source: https://esa-worldcover.org/en/data-access

The summary's reference period is 2021. Do not infer a source acquisition timestamp from the annual product year or Storage timestamps. Keep EPSG:4326 in source-raster metadata rather than the tabular summary's CRS field.

### OpenStreetMap

The OpenStreetMap Foundation confirms ODbL 1.0 and requires attribution for public use. Its attribution guidelines accept `© OpenStreetMap contributors` and recommend a link to copyright/licence information.

Sources:
- https://osmfoundation.org/wiki/Licence/Attribution_Guidelines
- https://osmfoundation.org/wiki/Licence/Licence_and_Legal_FAQ

The revised plan includes the attribution link and identifies Geofabrik as the extract distributor. The ODbL licence is recorded as the source licence. Share-alike and derivative-database compatibility still require review before redistribution. The extract timestamp is 2026-12-26, with retrieval at 2026-12-26T06:38:15.397752Z.

## Field decisions

### Safe source-specific candidates

- Four boundary records: World Bank provider, catalogue URL, CC BY 4.0 and attribution. Only the two GeoJSON geometry records receive top-level EPSG:4326.
- Four Sentinel-2 summaries: Copernicus Sentinel-2 provider, Planetary Computer catalogue URL, legal-notice terms, modified-data attribution, acquisition date and scene timestamp.
- One WorldCover summary: ESA WorldCover provider, official data-access URL, CC BY 4.0, attribution and 2021 reference period.
- One WorldPop summary: WorldPop provider, official catalogue URL, CC BY 4.0, citation attribution, 2024 reference period and recorded source retrieval timestamp.
- Two OSM summaries: OpenStreetMap contributors, Geofabrik source page, ODbL 1.0, attribution link, 2026-12-26 snapshot and retrieval timestamps.

### Fields that must remain null

- Five multi-source integrated outputs do not have one provider, one source URL, one licence, one attribution, one CRS or one acquisition timestamp. Keep these structured fields null. Preserve source IDs, source periods and component licences in JSON metadata.
- Boundary temporal start/end and acquired_at remain null. The source's 2018 reference year is recorded separately. The archive verification date is not the original source acquisition time.
- CRS remains null for sidecars and tabular JSON/CSV summaries. Record source raster CRS in metadata.
- WorldCover acquired_at remains null because the verified source evidence supplies a reference year, not a precise acquisition timestamp.

### Geographic scope

Replace the generic scope only with the explicit provisional label:

`Blantyre, Malawi; provisional World Bank 2018 26-polygon geography; not confirmed NSO census wards`

Do not label the 26 polygons as confirmed wards.

## Governance safeguards

The four boundary records are currently published and available while still marked review_required. This is an access-governance concern already documented in the Phase 1 acceptance report.

This metadata prompt does not change visibility, lifecycle status, data role, review status or current-version state. Do not treat metadata completion as scientific approval or publication approval.

## Change control

- Supabase checks were read-only.
- No registry rows were updated.
- No Storage objects, bucket settings or policies changed.
- No review status or visibility state changed.
- No manual deployment or production promotion was triggered. Vercel Git integration automatically created preview builds for commits on the working branch; see Prompt 16.
- The connected branch was not updated.
- No tests were run.

## Result

The candidate plan now uses verified source-specific licence and attribution language, separates data providers from access platforms and distinguishes source observation time from Storage timestamps. The 17-row review is recorded in `data/registry_metadata_authoritative_review.json`.

**The live registry remains incomplete.** Applying the reviewed metadata requires a separately approved database write. The next step is to review and authorize the exact 17-row update set, then verify the resulting rows and confirm all review and access states remain unchanged.
