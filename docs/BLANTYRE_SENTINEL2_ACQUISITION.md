# Blantyre Sentinel-2 Level-2A acquisition

## Purpose

Acquire Sentinel-2 Level-2A surface-reflectance inputs for vegetation indicators in the Blantyre study area. The initial comparison window matches the Landsat screening period: 1 September to 30 November 2025.

Sentinel-2 is an optical vegetation and land-cover source. It does not measure land-surface temperature or air temperature.

## Source and access

- Data provider: Copernicus Sentinel-2.
- Catalogue and asset access: Microsoft Planetary Computer STAC.
- STAC endpoint: https://planetarycomputer.microsoft.com/api/stac/v1
- Collection: `sentinel-2-l2a`.
- Collection description: atmospherically corrected Level-2A surface reflectance.
- Required assets: `B04` (red), `B08` (near infrared), and `SCL` (scene classification).
- NDVI: calculate from B08 and B04 after applying the SCL quality mask.
- Spatial resolution: B04 and B08 are 10 m; SCL is delivered at 20 m and must be aligned using a documented resampling method.
- Attribution: Copernicus Sentinel data. Review the applicable Copernicus data terms before redistribution.

The Copernicus Data Space STAC API is a separate access route. The committed repository workflow uses Planetary Computer because its download implementation signs Planetary Computer asset URLs. Do not replace the endpoint with the Copernicus Data Space endpoint unless the download/signing implementation is also changed and reviewed.

## Current acquisition status

Verified Sentinel-2 inputs and derived NDVI products are available locally:

| Scene | Acquisition | Local NDVI raster | Planning-area summary |
|---|---|---|---|
| `S2C_MSIL2A_20250904T073631_R092_T36LYH_20250904T124917` | 2025-09-04T07:36:31.025Z | `data/processed/sentinel2/ndvi_20250904.tif` | `data/processed/sentinel2/ndvi_20250904_planning_areas.json` and CSV |
| `S2A_MSIL2A_20251016T075451_R092_T36LYH_20251016T103126` | 2025-10-16T07:54:51.024Z | `data/processed/sentinel2/ndvi_20251016.tif` | `data/processed/sentinel2/ndvi_20251016_planning_areas.json` and CSV |

Per-scene metadata and processing reports record source-asset and output checksums. The NDVI rasters are EPSG:32736 at 10 m. All 26 planning areas contain valid pixels; the valid-pixel fraction ranges from 0.93189766 to 1.0 for the September scene and 0.99706954 to 1.0 for October. The area summaries and CSVs remain `review_required`; their reported spatial lineage uses the provisional 2018 boundary and planning-area set. These local products do not establish current authoritative administrative geography or local analytical validity.

## Prepare the boundary

Extract the verified user-supplied boundary package into the repository so the following files exist:

- `data/boundaries/processed/blantyre_city_2018.geojson`
- `data/boundaries/processed/blantyre_city_2018.geojson.json`

The GeoJSON must contain one dissolved city polygon. Its JSON sidecar must retain the expected provisional status and matching SHA-256 checksum. The 2018 World Bank boundary is provisional. It is not confirmed as the current legal or planning boundary and is not reconciled with the 23 NSO 2018 census wards.

## Discover candidate scenes

Install the geospatial dependencies:

```powershell
python -m pip install -e ".[geo]"
```

Run discovery:

```powershell
python scripts/discover_sentinel2_scenes.py --boundary data/boundaries/processed/blantyre_city_2018.geojson --start 2025-09-01 --end 2025-11-30 --maximum-cloud-cover 20 --limit 100 --output data/raw/sentinel2_scene_discovery_2025-09-01_2025-11-30.json
```

The script searches the dissolved provisional city geometry, records scene metadata and asset references, and checks whether B04, B08 and SCL are present. The 20% threshold applies to scene-level cloud metadata only. It does not certify cloud-free coverage over Blantyre.

Review the discovery JSON before selecting scenes. Check:
- acquisition date and platform;
- intersection with the study polygon;
- cloud percentage and scene footprint;
- B04, B08 and SCL asset availability;
- duplicate or overlapping acquisitions;
- seasonal coverage and observation gaps.

Do not select scenes solely by the lowest scene cloud percentage.

## Download one reviewed scene

Use an actual `item_id` from the discovery JSON. Do not invent or copy an ID from another region.

```powershell
heatadapt-download-sentinel2 --scenes data/raw/sentinel2_scene_discovery_2025-09-01_2025-11-30.json --scene-id ACTUAL_ITEM_ID --output-dir data/raw/sentinel2
```

The downloader retrieves B04, B08 and SCL, validates TIFF signatures, and writes per-asset SHA-256 values and scene metadata. It uses Planetary Computer URL signing. A successful download is not a pixel-quality assessment.

## Calculate NDVI

After reviewing the downloaded scene metadata and files:

```powershell
heatadapt-process-sentinel2-ndvi --scene-dir data/raw/sentinel2/ACTUAL_ITEM_ID --output data/processed/sentinel2/ACTUAL_ITEM_ID_ndvi.tif
```

The processing step applies the configured SCL exclusions, aligns inputs, calculates NDVI, and writes a JSON report. Review valid-pixel fraction, masked-pixel fraction, input checksums, output bounds, CRS and pixel size. Do not accept a scene with inadequate valid coverage.

## Interpretation limits

- NDVI indicates relative green vegetation response. It is not a direct tree-canopy inventory.
- NDVI does not measure shade availability, tree survival, vegetation condition at ground level, water access or cooling benefit.
- Scene-level cloud cover does not replace pixel-level cloud, cirrus and shadow masking.
- Sentinel-2 reflectance is not a temperature measurement.
- SCL classes and resampling choices affect valid-pixel coverage and must be retained in provenance.
- Do not publish ward-level results until the provisional boundary is reconciled with authoritative current administrative or planning geography.

## Official documentation

- Copernicus Data Space STAC API: https://documentation.dataspace.copernicus.eu/APIs/STAC.html
- Sentinel-2 Level-2A collection: https://stac.dataspace.copernicus.eu/v1/collections/sentinel-2-l2a
- Microsoft Planetary Computer Sentinel-2 L2A collection: https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a

Copernicus documents Sentinel-2 Level-2A as atmospherically corrected surface reflectance with a Scene Classification Layer. The Copernicus STAC service uses the current `/v1/` endpoint; its legacy endpoint was deprecated in November 2025. The repository workflow is configured separately for Planetary Computer access.
