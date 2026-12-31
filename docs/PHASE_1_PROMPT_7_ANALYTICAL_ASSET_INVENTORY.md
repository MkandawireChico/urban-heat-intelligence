# Phase 1 Prompt 7: Original raster and analytical asset inventory

Audit date: 31 December 2026
Repository commit: `9149666b4cae53d49acc5101ef8f58e4e909e473`
Study area: provisional Blantyre 2018 geography

## 1. Inventory scope

The recursive Git tree contains 438 tracked files. Fifty-two are analytical assets under `data/boundaries/`, `data/processed/` and `web/public/data/`.

| Asset class | Tracked files |
|---|---:|
| Boundary source, geometry and QA | 8 |
| Processed data, summaries, sidecars and discovery records | 42 |
| Public API data | 2 |
| Raw source files | 0 |
| Raster binaries | 0 |
| Raster processing sidecars | 6 |

The absence of raw and processed raster binaries from Git matches project policy. The repository retains compact summaries, metadata, checksums, processing reports and boundary geometry. The live Storage inventory contains 22 objects, including 17 registered products. None is a TIFF or GeoTIFF.

## 2. Original source assets

### WorldPop 2024

The WorldPop R2025A v1 2024 constrained raster is 29,076,731 bytes. Its recorded SHA-256 is `44a4f8a9ead22000bcfdf0df81861194cffe55757a02c1ebc5289f572bc06b88`. Local validation passed for a 3,895 × 9,314 Float32 raster in EPSG:4326. The release is alpha. The source raster is not in Git or Storage. Its 26-area summary is registered and remains review required.

This is a modelled population estimate, not a census. The aggregation uses provisional polygons and has no NSO ward crosswalk or census validation.

### Landsat 8/9 Collection 2 Level-2

Five L2SP scenes were selected and locally downloaded. Acquisition records report successful checksum, MTL, dimensions, CRS and bounds validation for all five. Original scene assets are outside Git and the current Storage object inventory.

The central provenance record stores detailed per-asset checksums for the 14 September scene. Individual hashes for the other four scenes remain in local `scene_metadata.json` files, not the central provenance record or Git tree.

The five-scene thermal support audit reports 946 raw ST_B10 support cells (0.3602%), 362 post-QA union cells (0.1378%), and zero common post-QA pixels. The 0.99% coverage target is not met. Source transforms differ and require an explicit alignment method. Keep citywide thermal interpretation and publication on hold.

The tracked 14 September LST sidecar records output SHA-256 `9a7c7fcefbccc93424f798a9e1606c48f4cc079debefa1f4d9108a36700946ee` and a 8.9856% valid-pixel fraction on its processing grid. The output raster itself is not tracked or stored individually. This single-scene fraction does not override the five-scene coverage failure.

### Sentinel-2 L2A

Four NDVI processing sidecars and four 26-area summary JSONs are tracked or registered. B04, B08 and SCL source-band checksums are recorded in the sidecars. Raw source bands and derived NDVI TIFFs are not in Git or the current Storage object inventory.

| Scene date | Scene cloud | Valid-pixel fraction | Current integrated join |
|---|---:|---:|---|
| 2025-09-04 | 0.00% | 49.12% | Yes |
| 2025-10-16 | 0.008% | 50.01% | Yes |
| 2025-11-02 | 2.79% | 77.22% | No |
| 2025-11-28 | 29.65% | 29.69% | No |

The standard discovery search uses a 20% cloud limit. The 28 November scene appears in a separate expanded November search with an 80% limit, explaining its higher cloud value. The scene remains review required and is excluded from the current integrated join.

NDVI measures spectral vegetation greenness. It is not canopy cover, shade, air temperature, personal exposure or measured cooling. Valid-pixel fraction does not establish geographic representativeness.

### ESA WorldCover 2021

WorldCover v200 is a 10 m product for reference year 2021. The source tile is `ESA_WorldCover_10m_2021_v200_S18E033`, SHA-256 `10c42fbe66adeed913f2649ad0414e1f70382df46df616c5b7f89b98e5bca819`.

The clipped raster SHA-256 in its processing sidecar and deployment manifest is `fd3695cf9c3d799dd8174f6e4c7baef4577186baed6eeed286e7f705498d8f66`. The source provenance record currently stores `clipped_raster_sha256: null`. Reconcile this field. The clipped raster is not in Git or Storage. Its 26-area summary reports 100% valid classified-pixel coverage and remains review required.

Full valid-pixel support is not local thematic accuracy. No Blantyre reference sample, confusion matrix or field validation is recorded.

### OpenStreetMap

The dated OSM gzip extract is 12,422,806 bytes, SHA-256 `dcde81000c030a06bb4a8e68a7c1ab28091e4f7dc26283b3827e3f297a1515cd`. The uncompressed GeoJSON is 204,374,202 bytes, SHA-256 `43a942438268325c9b43c8551186dc4a1d9293cc21260b5ff463a96f33a4a9f5`. It contains 198,545 features. The raw extract is excluded from Git; deployment documentation states the verified bundle contains the extract and sidecar. ODbL attribution and share-alike obligations apply. Four OSM per-indicator CSVs have blank values across all 26 planning areas, so completeness is unknown.

## 3. Boundary evidence

The boundary QA report records the World Bank Data Catalog's Malawi City Extents dataset, CC BY 4.0, source archive SHA-256 `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`, and delivery-package SHA-256 `696718b3a8cd996aade0207bb3a8c446e340c51f22ed65e9c7ea51948cd7bedb`.

The package check reports 26 valid ward geometries, EPSG:32736 source geometry, EPSG:4326 processed GeoJSON, matching source IDs and a ward union equal to the city outline. This establishes package integrity and internal structure, not legal authority or equivalence to NSO census wards.

Prompt 9 added `world-bank-malawi-city-extents-blantyre-2018` to the current provenance register and identity map, using the source archive checksum and package inspection evidence recorded here. This closes the source-link gap. Legal authority, positional accuracy and equivalence to NSO census wards remain unverified.

## 4. Deployment bundle relationship

The deployment manifest lists 40 runtime files, 6 processing inputs and 3 generated CSVs. Five runtime paths are absent from Git: the three generated CSVs and two raw OSM files. The three CSVs are regenerated during bundle build. The OSM extract and sidecar are included in the documented deployment bundle. Three processing-input TIFFs are not in Git; their sidecars are tracked.

The deployment ZIP is 12,499,813 bytes. Its object-name digest matches the documented SHA-256 `a2268cb20946b1911342d6e5f6d04bf5626bb781194cb3ac90d87cbaa1bdcd27`. Prior independent download verification is recorded for 28 December 2026. This audit did not download the ZIP again.

This separates Git from the immutable deployment bundle. Keep the archive hash and local source-raster inputs tied to each deployment release.

## 5. Priority reconciliation items

1. Add the World Bank boundary acquisition to the canonical source provenance register, linking source archive and package verification evidence.
2. Populate the WorldCover clipped-raster checksum in `source_provenance_current.json` from its sidecar and manifest.
3. Preserve individual Landsat input checksums for all five scenes in a repository-accessible manifest or immutable artifact.
4. Keep Landsat citywide thermal use held until spatial support and grid alignment pass.
5. Preserve the 28 November Sentinel-2 expanded-search context and keep the scene outside the current integrated join until reviewed.
6. Keep the 26 planning areas labelled provisional. Do not describe them as confirmed census wards.

## Acceptance boundary

Repository and documentation inspection only. No raster binaries were downloaded. No Supabase objects, registry rows, policies or bucket settings were changed. No source metadata was promoted to approved. No deployment or connected branch update was performed. Tests were added but not run.
