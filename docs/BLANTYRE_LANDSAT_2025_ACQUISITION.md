# Blantyre Landsat 8/9 Collection 2 Level-2 acquisition

## Search specification

- Provider: USGS Landsat Collection 2 Level-2, accessed through Microsoft Planetary Computer STAC.
- Collection: `landsat-c2-l2`.
- Satellites: Landsat 8 and Landsat 9.
- Acquisition window: 1 September 2025 to 30 November 2025 inclusive.
- Scene cloud cover: no more than 20%.
- Required processing level: `L2SP` (surface reflectance and surface temperature).
- Required raster assets for the UHI temperature pipeline: `lwir11`, `qa_pixel`, `qa_radsat`, `qa`. The STAC `qa` asset is ST_QA uncertainty and is stored locally as `st_qa.tif`. The downloader also retains `mtl.json` so the delivered product ID and processing metadata can be checked locally.
- USGS dataset DOI: https://doi.org/10.5066/P9OGBGM6
- USGS product documentation: https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products

## Study-area search geometry

The current repository contains the verified bounds of the provisional World Bank 2018 Blantyre extent:

`[34.963576, -15.891652, 35.125586, -15.697246]` in EPSG:4326.

The discovery script uses this bounding rectangle as its STAC `intersects` polygon. This is a deliberately transparent discovery envelope. It is not an exact city boundary and can return a scene whose footprint intersects only part of the rectangle. The source geometry remains provisional: 26 World Bank polygons have not been reconciled to the 23 NSO census wards or confirmed as the current legal/planning boundary.

## Run discovery

From the repository root:

```bash
python3 -m pip install -e ".[geo]"
python3 scripts/discover_blantyre_landsat_2025.py
```

The command writes:

`data/raw/landsat_scene_discovery_2025-09-01_2025-11-30.json`

The JSON stores every returned STAC scene record, asset URLs and metadata, the exact query settings, boundary reference, retrieval time and limitations. The script does not download imagery.

## Select and review candidate scenes

```bash
heatadapt-select-landsat-scenes --discovery data/raw/landsat_scene_discovery_2025-09-01_2025-11-30.json --output data/processed/landsat_scene_selection_2025.json --start-date 2025-09-01 --end-date 2025-11-30 --maximum-cloud-cover 20 --platforms landsat-8 landsat-9 --processing-level L2SP --target-months 9 10 11 --minimum-scenes 2
```

A scene is only a candidate if metadata confirms the platform, date, scene cloud percentage and L2SP processing level. Review the scene footprint and required assets before download. Scene-level cloud percentage is not a substitute for pixel QA within Blantyre.

## Download and process

For each reviewed candidate, use the existing downloader:

```bash
heatadapt-download-landsat --scenes data/raw/landsat_scene_discovery_2025-09-01_2025-11-30.json --scene-id SCENE_ITEM_ID --output-dir data/raw/landsat
```

Then use the existing Landsat processing workflow. It converts ST_B10 to Celsius with the Collection 2 scale and offset, applies QA_PIXEL masks and the QA_RADSAT dropped-pixel (bit 9) and terrain-occlusion (bit 11) flags, and screens ST_QA uncertainty. The processing sidecar records asset checksums and pixel support. Scene-level metadata alone is never sufficient for a composite.

## Quality and interpretation rules

1. Require L2SP, not L2SR. L2SR does not contain a usable surface-temperature retrieval.
2. Inspect the scene footprint against the actual study polygon when an authoritative geometry is obtained.
3. Inspect QA_PIXEL cloud, cirrus, dilated cloud, cloud-shadow, snow and fill flags.
4. Exclude QA_RADSAT dropped-pixel (bit 9) and terrain-occlusion (bit 11) flags. These are not Band 10 saturation flags.
5. Apply and document the ST_QA uncertainty threshold.
6. Report valid-pixel fraction over the study area, not only the scene-wide cloud percentage.
7. Compare acquisition dates and overpass conditions before compositing.
8. Keep Landsat 8 and 9 identity and acquisition metadata in every output.
9. Do not interpret LST as air temperature, indoor temperature, personal exposure or clinical heat risk.

## Current status

Live STAC discovery was run locally on 2026-12-23. It returned five candidate scene records. The discovery JSON SHA-256 is `c44f71ce782940a621ca2b5dacb5ad714a322cf8b3924f061f08749e3a50e351`.

| Scene ID | Acquisition date (UTC) | Platform | Whole-scene cloud |
|---|---|---|---:|
| `LC09_L2SP_167071_20251101_02_T1` | 2025-11-01 | Landsat 9 | 1.52% |
| `LC08_L2SP_167071_20251024_02_T1` | 2025-10-24 | Landsat 8 | 0.08% |
| `LC09_L2SP_167071_20251016_02_T1` | 2025-10-16 | Landsat 9 | 0.09% |
| `LC08_L2SP_167071_20250922_02_T1` | 2025-09-22 | Landsat 8 | 0.10% |
| `LC09_L2SP_167071_20250914_02_T1` | 2025-09-14 | Landsat 9 | 0.71% |

All five records contain the required `lwir11`, `qa_pixel`, `qa_radsat`, `qa` and `mtl.json` assets. The downloader now saves and checksums the MTL JSON alongside the four TIFF assets. The STAC processing-level property was null, but each USGS product identifier contains the `L2SP` token. The selector uses this token as a fallback. Confirm L2SP from downloaded MTL metadata before processing.

### First-scene acquisition result (2026-12-23)

The user downloaded the first selected scene locally:

`LC09_L2SP_167071_20250914_02_T1`

The five expected assets are present: `lwir11.tif`, `qa_pixel.tif`, `qa_radsat.tif`, `st_qa.tif` and `mtl.json`. The user verified all five SHA-256 values against `scene_metadata.json`. MTL confirms processing level `L2SP`; product generation timestamp reported by the local validation was `2025-09-15T19:48:14Z`.

All four rasters share dimensions 7701 × 7811, CRS EPSG:32636 and matching bounds. The first thermal asset is 71,401,500 bytes with SHA-256 `be578788d3ebdad0b2a481a9473ab5457fe04613074321ead9ce369dd4576892`. Full per-asset hashes are retained in the local `scene_metadata.json`.

### Remaining-scene acquisition result (2026-12-23)

The user subsequently downloaded the other four selected scenes sequentially. On 2026-12-23, the user ran a local validation across all five scene directories. The corrected validator selected the L2 product section from the nested MTL JSON structure, which contains duplicate L1/L2 product metadata.

The reported validation passed for all five scenes:

- All five directories contain `lwir11.tif`, `qa_pixel.tif`, `qa_radsat.tif`, `st_qa.tif`, `mtl.json` and `scene_metadata.json`.
- Every downloaded asset SHA-256 checksum matches its corresponding local manifest.
- MTL confirms `PROCESSING_LEVEL=L2SP` for every scene.
- All four rasters within each scene share dimensions 7701 × 7811, CRS EPSG:32636 and matching bounds.

The local binary assets and per-asset manifests remain on the user's machine and are not committed to Git. Per-scene checksum values are retained in the local `scene_metadata.json` files.

Pixel-level QA_PIXEL cloud/cirrus/shadow/fill screening, QA_RADSAT screening, ST_QA uncertainty screening, exact scene-footprint intersection, valid-pixel fraction over the study polygon and LST outputs remain pending. The current search geometry is the provisional World Bank 2018 bounding box and does not establish exact study-area coverage.

All five scenes are now downloaded and have passed asset-integrity, MTL processing-level and within-scene raster-alignment validation. The complete validated Blantyre LST dataset is not yet ready.


### QA_RADSAT interpretation correction

The processor excludes Landsat 8/9 Collection 2 QA_RADSAT bit 9 (dropped pixel) and bit 11 (terrain occlusion). Neither flag represents Band 10 saturation. Other QA_RADSAT bits identify saturation in specific OLI reflective bands; those are not treated as thermal Band 10 saturation flags in this surface-temperature workflow. Reference: [USGS Landsat Collection 2 Quality Assessment Bands](https://www.usgs.gov/landsat-missions/landsat-collection-2-quality-assessment-bands).
