# Prompt 1: Existing project and data register audit

Audit date: 31 December 2026  
Repository: `MkandawireChico/urban-heat-intelligence`  
Audit baseline: `b119fbd709635a9b1179d88e88d9e4fe39f36801`  
Supabase project: `project_curious`, region `eu-west-1`  
Scope: existing catalogue, provenance, deployment manifest, indicator registry, dataset registry and private Storage object inventory.

## Purpose

This is the initial evidence-backed inventory for Phase 1. It records what the repository and connected Supabase project contain at the audit baseline. It does not approve scientific sources, certify file contents, or change production records.

## 1. Source catalogue

- `data/catalogue.json`: 11 source records.
- `data/catalogue_current.json`: 11 source records.
- Both files contain the same 11 dataset identifiers, but they are separate files with different content and roles.
- The FastAPI application reads `data/catalogue_current.json`.
- The deployment manifest currently pins `data/catalogue.json`, not `data/catalogue_current.json`.
- The API conditionally adds a twelfth source, Sentinel-3 SLSTR, from `web/public/data/sentinel3_slstr_lst_2025_planning_areas.json` when that artifact passes its structural checks.

The apparent 11-versus-12 source discrepancy is therefore explainable at the catalogue layer: 11 static catalogue entries plus one separately loaded Sentinel-3 entry. This does not resolve provenance identity or deployment-manifest consistency.

The 11 static catalogue IDs are:
1. `landsat-collection-2-level-2`
2. `sentinel-2-level-2a`
3. `worldpop-population`
4. `ghsl`
5. `openstreetmap-malawi`
6. `malawi-administrative-boundaries`
7. `era5-land`
8. `malawi-salb-administrative-units`
9. `world-bank-malawi-city-extents`
10. `esa-worldcover-2021`
11. `masdap-malawi-spatial-data-platform`

## 2. Source provenance

- `data/source_provenance.json`: 9 records.
- `data/source_provenance_current.json`: 9 records.
- The current file's nine `dataset_id` values have zero exact matches against the 11 static catalogue IDs.
- The deployment manifest pins `data/source_provenance.json`.
- The API reads `data/source_provenance_current.json`.

The API provenance implementation joins records by exact `dataset_id`. It skips records whose IDs are absent from the catalogue when those records contain fields outside the API's provenance-event schema. The nine current provenance records contain richer source-acquisition fields and use distinct identifiers. Consequently, the current nine-record source file is not a nine-record API lineage join. The code conditionally synthesises a separate Sentinel-3 provenance entry from the Sentinel-3 artifact.

This is a substantive data-contract issue, not merely a count discrepancy. Prompt 2 must establish canonical source identity and an explicit mapping between catalogue sources, acquisition records and separately discovered source products. No source identity should be guessed from provider names or filenames.

## 3. Deployment data manifest

File: `data/deployment_data_manifest.json`

Current declared contents:
- 40 checksum-pinned runtime files.
- 6 processing inputs.
- 8 JSON status fields explicitly constrained to `review_required`.
- 3 generated CSV definitions.
- One OSM uncompressed-content checksum.

The manifest pins the legacy catalogue and provenance filenames. The application reads the corresponding `*_current.json` files. Neither current file is listed in `runtime_files`. This creates a mismatch between the application's runtime inputs and the manifest's declared runtime bundle.

The six processing inputs cover two Sentinel-2 NDVI rasters and their reports, plus the WorldCover raster and its report. The manifest is not a complete inventory of every original source archive or local-only processing input. For example, the WorldPop raw raster is documented as locally acquired and not committed to Git.

A manifest entry records an expected checksum. It does not, by itself, prove the corresponding file is present in Supabase Storage or that the stored bytes match.

## 4. Indicator registry and analytical products

- `indicator_manifest.json`: 15 indicator definitions.
- `indicator_profile.json`: 15 indicator definitions represented across 26 planning-area records.
- `indicator_review_manifest.json`: 15 review records.
- `indicator_review_report.json`: 15 review-required, 0 approved for screening, 0 rejected.
- `analytical_readiness.json`: 26 planning areas and 15 indicators; 0 approved comparisons.
- `registry_execution_report.json`: reports a completed registry-generation operation, not scientific approval.

The 15 indicators are:
- 2 Sentinel-2 NDVI indicators.
- 4 OpenStreetMap indicators.
- 7 ESA WorldCover class-fraction indicators.
- 2 WorldPop population indicators.

The count of 15 indicators is not expected to equal the 17 Supabase dataset-registry artifacts. These are different entity types: indicator definitions describe analytical measures; dataset-registry rows describe stored files and report artifacts.

The indicator manifest references 15 source CSV files. The deployment manifest includes these source CSVs among its runtime files. The Supabase registry does not register each of the 15 indicator source CSVs as an individual dataset artifact. Prompt 4 must define the explicit relationship between indicator definitions, source CSVs, integrated outputs and stored artifacts.

## 5. Live Supabase Storage and dataset registry

Read-only inspection of the connected `project_curious` database found:

- Private bucket: `uhi-datasets`.
- Bucket file-size limit: 47,185,920 bytes (45 MiB).
- Actual Storage objects: 22.
- Total object bytes reported by Storage metadata: 14,867,350.
- Dataset-registry rows: 17.
- Registry object paths with an exact Storage object match: 17.
- Storage objects without a registry row: 5.
- Registry rows without a matching Storage object: 0.
- Registry lifecycle states: 13 `acquired`, 4 `available`.
- Registry review states: all 17 `review_required`.
- Registry visibility: 13 private and 4 published.

The five unregistered Storage objects are:
1. One deployment ZIP at `deployment/uhi-deployment-data-a2268cb20946b1911342d6e5f6d04bf5626bb781194cb3ac90d87cbaa1bdcd27.zip`.
2. Four incoming boundary objects whose checksum-prefixed content has a corresponding published boundary object already registered.

The four incoming boundary objects are duplicate-location copies of registered published boundary assets. They are not missing registry rows for unique content, but their duplicate intake locations require an explicit disposition in Prompt 5. Do not delete them until the intended retention and audit policy is established.

The deployment ZIP is present in Storage but has no dataset-registry row. Its internal contents and checksum relationship to the deployment manifest have not yet been verified.

### Registry metadata completeness

Across all 17 registry rows, the following columns are null:
- provider name: 17.
- source URL: 17.
- licence: 17.
- attribution: 17.
- CRS: 17.
- temporal start: 17.
- temporal end: 17.
- acquisition timestamp: 17.

All 17 rows have a checksum, byte size and media type. All have a non-empty metadata JSON object, but the structured source fields above are not populated.

These null values are not evidence that the underlying source metadata does not exist. They show that the Storage registry has not yet been reconciled with the catalogue, provenance records and artifact-specific metadata. Processed reports and derivative files also need an appropriate distinction between source-provider metadata and processing-lineage metadata.

## 6. Important interpretation rules

- Catalogue status is not proof of acquisition.
- A local raw file is not a Supabase object unless the Storage inventory confirms its presence.
- A registered Storage object is not scientifically approved.
- Published visibility is not scientific approval. Four boundary assets are visible under the published prefix while all four remain review-required.
- An indicator definition is not a stored dataset file.
- A completed registry-generation process is not an approved analytical result.
- Checksums recorded in a manifest or registry are expected values until compared with the actual bytes.
- Provisional planning areas must not be described as confirmed census wards.

## 7. Work carried into subsequent prompts

| Prompt | Required resolution |
|---|---|
| 2 | Canonical source IDs, explicit source mapping, static versus dynamic Sentinel-3 treatment, and source-count definitions. |
| 3 | Provenance schema and API join, nine raw records, recorded-source counts and source lineage. |
| 4 | 15 indicator definitions, their 15 source CSVs, 26-area profile, 17 stored artifacts and complete mapping. |
| 5 | 22-object Storage inventory, four duplicate incoming boundary copies, deployment ZIP and registry consistency. |
| 6 | Compare actual stored bytes against registry and manifest checksums; inspect ZIP contents and record verification evidence. |
| 7 | Complete original raster and derived-product inventory, including local-only files and omitted processing inputs. |
| 8 | Populate or explicitly classify source and artifact metadata without inventing values. |
| 9 | Align active documentation and deployment bundle declarations with the final canonical register. |
| 10 | Re-run independent reconciliation and accept the authoritative register only when all defined checks pass. |

## 8. Audit conclusion

The project has substantial catalogue, provenance, indicator, deployment-manifest and Storage infrastructure. The current records are not yet one consistent register.

The most consequential findings are:
1. The API reads current catalogue and provenance files while the deployment manifest pins legacy filenames.
2. None of the nine current provenance IDs exactly matches a static catalogue ID.
3. The 15 indicator definitions and 17 Storage registry artifacts represent different kinds of records and require an explicit mapping, not forced count equality.
4. Supabase contains 22 objects, of which 17 have registry rows and 5 do not.
5. All 17 registry rows lack structured provider, source URL, licence, attribution, CRS and temporal/acquisition metadata.
6. Checksums have been recorded but have not yet been independently verified against all stored bytes.

No production records, Storage objects, database rows or deployment settings were changed during this audit.
