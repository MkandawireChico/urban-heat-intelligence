# Blantyre ESA WorldCover 2021 v200 acquisition and validation

## Dataset selection

- Provider: European Space Agency WorldCover consortium.
- Product: ESA WorldCover 10 m 2021 v200.
- Reference year: 2021.
- Resolution: nominal 10 m.
- CRS: EPSG:4326.
- DOI: https://doi.org/10.5281/zenodo.7254221
- Official access and attribution: https://esa-worldcover.org/en/data-access
- Repository STAC catalogue: Microsoft Planetary Computer, collection `esa-worldcover`.
- Licence: CC BY 4.0.

ESA publishes WorldCover 2020 v100 and 2021 v200. These versions use different algorithms. Do not interpret differences between the two maps as land-cover change without accounting for the algorithm change. This project uses 2021 v200 only. The official product page documents 10 m COG delivery, the class legend, validation reports and download routes. <https://esa-worldcover.org/en/data-access>

## Existing repository workflow

The following implementation already exists:

- `src/heatadapt/worldcover.py`: STAC tile discovery and expected tile asset references.
- `src/heatadapt/worldcover_processing.py`: tile download, checksum manifest, mosaic, clipping and class-area summaries.
- `heatadapt-discover-worldcover`: installed discovery command.
- `heatadapt-download-worldcover`: tile downloader.
- `heatadapt-clip-worldcover`: mosaic and boundary clipping.
- `heatadapt-compile-worldcover`: geodesic area summaries.

The local source tile, verified download manifest, clipped raster and processing report are present. The tile SHA-256 matches the download manifest, and the clipped raster checksum matches its report. This confirms local input integrity, not local classification accuracy.

## Boundary prerequisite

Extract the verified boundary package into the repository. Required files:

- `data/boundaries/processed/blantyre_city_2018.geojson`
- `data/boundaries/processed/blantyre_city_2018.geojson.json`

The GeoJSON must be one dissolved city polygon. The sidecar must declare the expected provisional status and contain a matching output checksum.

The boundary is derived from a 2018 World Bank package with 26 polygons. It is not a confirmed current legal or planning boundary. It is not reconciled with the 23 NSO 2018 census wards. Do not label derived summaries as official ward statistics.

## Install dependencies

From the repository root:

```powershell
python -m pip install -e ".[geo]"
```

## Step 1: discover intersecting tiles

```powershell
heatadapt-discover-worldcover --boundary data/boundaries/processed/blantyre_city_2018.geojson --year 2021 --limit 100 --output data/raw/worldcover/worldcover_2021_tile_discovery.json
```

The command checks the boundary sidecar and checksum, queries the Planetary Computer STAC collection, and records candidate tile metadata. It does not download the raster.

Review:
- returned tile count and tile IDs;
- tile footprints and bounds against the provisional city geometry;
- product version and reference year;
- asset host and expected COG paths;
- missing or duplicate tile records.

If discovery returns no tiles or unexpected item IDs, stop. Do not hand-construct tile names or substitute a different product.

## Step 2: download discovered tiles

```powershell
heatadapt-download-worldcover --discovery data/raw/worldcover/worldcover_2021_tile_discovery.json --output-dir data/raw/worldcover/tiles
```

The downloader checks the official ESA HTTPS host, expected 2021 v200 asset path, TIFF signature, single-band categorical structure, EPSG:4326, and class codes. It writes a manifest with file sizes and SHA-256 checksums.

A successful HTTP response alone is not sufficient. The local manifest and raster checks must pass.

## Step 3: mosaic and clip

```powershell
heatadapt-clip-worldcover --manifest data/raw/worldcover/tiles/worldcover_download_manifest.json --boundary data/boundaries/processed/blantyre_city_2018.geojson --output data/processed/worldcover/blantyre_worldcover_2021_v200.tif
```

The clipping step verifies each tile checksum and confirms the manifest was generated for the same boundary checksum. It mosaics compatible tiles and clips the categorical map to the provisional city polygon. The output report records the clipped raster checksum, tile checksums, boundary checksum, product version and limitations.

## Step 4: compile planning-area class proportions

Run only after the planning-area GeoJSON and its lineage sidecar are available:

```powershell
heatadapt-compile-worldcover --raster data/processed/worldcover/blantyre_worldcover_2021_v200.tif --raster-report data/processed/worldcover/blantyre_worldcover_2021_v200.json --planning-areas PATH_TO_REVIEWED_PLANNING_AREAS.geojson --boundary data/boundaries/processed/blantyre_city_2018.geojson --output data/processed/worldcover/planning_area_land_cover_2021.json --area-id-field AREA_ID
```

Replace `PATH_TO_REVIEWED_PLANNING_AREAS.geojson` and `AREA_ID` with the actual reviewed file and identifier field. Do not run this command with guessed filenames or fields.

The summary calculates geodesic area by class and class fractions using valid classified area as the denominator. NoData and unsupported class values remain excluded. The output is marked `review_required`.

## Class codes

| Code | Class |
|---:|---|
| 10 | Tree cover |
| 20 | Shrubland |
| 30 | Grassland |
| 40 | Cropland |
| 50 | Built-up |
| 60 | Bare or sparse vegetation |
| 70 | Snow and ice |
| 80 | Permanent water bodies |
| 90 | Herbaceous wetland |
| 95 | Mangroves |
| 100 | Moss and lichen |

## Quality and interpretation review

ESA reports a global overall accuracy of 76.7% ±0.5% for WorldCover 2021 v200. The reported Africa estimate is 76.5% ±1.3%. These are broad validation estimates, not local Blantyre accuracy results. <https://worldcover2021.esa.int/data/docs/WorldCover_PVR_V2.0.pdf>

Before using class proportions in decisions, review:
- tile coverage and edge completeness;
- raster CRS, transform, dimensions, resolution and NoData;
- observed class codes against the official legend;
- clipped raster checksum and boundary lineage;
- valid classified pixel fraction for every planning area;
- local reference imagery or field samples for key classes;
- classification uncertainty, especially where built-up, bare soil, shrubland and grassland are difficult to distinguish.

Do not interpret class 10 as a verified street-tree inventory. Do not treat built-up class 50 as building condition, occupancy, informal-settlement status or population. WorldCover does not measure shade access, tree health, water availability, air temperature, land-surface temperature or cooling benefit.

## Current local acquisition and processing status

- Source tile: `data/raw/worldcover/ESA_WorldCover_10m_2021_v200_S18E033.tif`
- Download manifest: `data/raw/worldcover/worldcover_download_manifest.json`; the source tile checksum matches its manifest.
- Clipped raster and report: `data/processed/worldcover/worldcover_2021_blantyre.tif` and `data/processed/worldcover/worldcover_2021_blantyre.tif.json`; the raster checksum matches the report.
- Planning-area summaries: `data/processed/worldcover/worldcover_2021_planning_areas.json` and CSV.
- Area coverage: 26 provisional planning areas; each has valid classified pixel fraction 1.0, zero NoData pixels and zero unsupported-class pixels.
- Status: all area summaries remain `review_required`.

The source is ESA WorldCover 2021 v200 item `ESA_WorldCover_10m_2021_v200_S18E033`. The boundaries remain provisional and the summary is not a locally validated land-cover inventory. Coverage and checksum success do not establish local classification accuracy or suitability for unqualified analytical use.

## Citation and attribution

Zanaga, D., Van De Kerchove, R., Daems, D., De Keersmaecker, W., Brockmann, C., Kirches, G., Wevers, J., Cartus, O., Santoro, M., Fritz, S., Lesiv, M., Herold, M., Tsendbazar, N. E., Xu, P., Ramoino, F., & Arino, O. (2022). *ESA WorldCover 10 m 2021 v200*. Zenodo. https://doi.org/10.5281/zenodo.7254221

Map attribution: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.
