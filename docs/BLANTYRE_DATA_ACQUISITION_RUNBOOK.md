# Blantyre Data Acquisition Runbook

## Purpose

This runbook describes the reproducible path from an approved boundary file to WorldPop population data and Landsat Collection 2 Level-2 scene discovery. It uses the existing command-line tools. It does not approve a boundary or define scientific study periods on behalf of the analyst.

## Current stop condition

Do not start ward-level acquisition until the study boundary has passed the boundary decision gate in [the boundary decision note](BLANTYRE_BOUNDARY_DECISION.md).

The preferred source is the current Blantyre City Council planning GIS layer, accompanied by its effective date, ward IDs, CRS, metadata, licence and written confirmation of its administrative purpose. The request in [the GIS request template](BLANTYRE_GIS_DATA_REQUEST_TEMPLATE.md) has not been sent.

The NSO 2018 table has 23 census wards. MEC boundary-review material separately describes 27 proposed electoral wards. Neither count should be used to infer the number of features in a newly received Council layer. Verify the actual file and authority metadata.

## 1. Prepare the Python environment

From the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[geo,dev]"
```

If PowerShell blocks activation, use the environment's interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[geo,dev]"
```

## 2. Preserve and inspect the source boundary

Keep the original source file unchanged under a controlled raw-data directory. Record provider, dataset title, receipt date, licence, effective date, CRS, source scale and SHA-256 checksum.

List layers in a vector archive:

```powershell
heatadapt-prepare-boundary .\data\raw\bcc_boundary.zip --list-layers
```

Convert only the explicitly confirmed city boundary layer:

```powershell
heatadapt-prepare-boundary .\data\raw\bcc_boundary.zip --layer "<confirmed-city-boundary-layer>" --output .\data\processed\blantyre_city_boundary.geojson
```

For a separate ward layer, select its exact source layer and convert it separately. Do not dissolve wards or treat electoral wards as planning wards unless the authority confirms the intended geography.

Inspect the GeoJSON structure:

```powershell
heatadapt-validate inspect-geojson .\data\processed\blantyre_city_wards.geojson --id-field "<stable-ward-id-field>" --name-field "<official-ward-name-field>"
```

Inspect polygon overlaps and compare against the independently supplied city extent:

```powershell
heatadapt-validate inspect-boundary-partition .\data\processed\blantyre_city_wards.geojson --id-field "<stable-ward-id-field>" --study-area .\data\processed\blantyre_city_boundary.geojson --output .\reports\boundary_partition.json
```

A structural pass does not establish legal authority, positional accuracy or fitness for planning. Resolve duplicate IDs, invalid geometry, overlaps, gaps, extent differences and ward-name discrepancies. Obtain independent GIS review before proceeding.

## 3. Acquire a WorldPop population raster

Choose and record a reference year and resolution before the request. WorldPop values are modelled people-per-cell estimates, not census counts. A 100 m grid does not imply 100 m observational accuracy.

Download a city-clipped raster only from the approved single-feature city boundary:

```powershell
heatadapt-data-intake worldpop-raster --boundary .\data\processed\blantyre_city_boundary.geojson --year 2025 --resolution 100m --output .\data\raw\worldpop_blantyre_2025_100m.tif
```

The command writes a JSON sidecar with request metadata, boundary checksum, response summary and raster checksum. Keep both files together.

Inspect the raster:

```powershell
heatadapt-validate inspect-worldpop-raster .\data\raw\worldpop_blantyre_2025_100m.tif
```

Review CRS, extent, dimensions, NoData, valid pixels, units, checksum and the returned population total. Compare the API total with the raster sum and document any discrepancy. Do not convert NoData to zero.

## 4. Discover Landsat scenes

Select the study season and year range with the research supervisor or GIS reviewer. The example below is a command pattern, not an approved Blantyre study window:

```powershell
heatadapt-data-intake landsat --boundary .\data\processed\blantyre_city_boundary.geojson --start 2025-10-01 --end 2025-11-30 --max-cloud 20 --limit 100 --output .\data\raw\landsat_scene_discovery_2025.json
```

Review scene dates, footprints, platform, processing level, scene cloud cover, asset availability and valid-pixel support. Scene cloud cover is not a substitute for pixel-level QA. Do not select a scene from cloud percentage alone.

The command records scene discovery metadata. It does not download imagery.

## 5. Download selected Landsat assets

After an analyst reviews and selects an exact scene ID from the discovery JSON:

```powershell
heatadapt-download-landsat --scenes .\data\raw\landsat_scene_discovery_2025.json --scene-id "<exact-stac-item-id>" --output-dir .\data\raw\landsat
```

The default download includes the surface-temperature band and QA assets. The downloader signs Planetary Computer URLs at request time and excludes signed query strings from saved metadata. Retain the scene metadata JSON with the downloaded TIFF files.

## 6. Processing and release checks

Before deriving an analytical dataset:

1. Confirm the boundary and raster sources have compatible spatial coverage and documented CRS.
2. Review the WorldPop source year, model version, units, NoData and population conservation checks.
3. Apply Landsat Collection 2 scale factors and pixel QA masks using the project's processing tools.
4. Record acquisition dates, scene IDs, valid observation counts and pixel support.
5. Choose and justify a projected analysis CRS and grid resolution. Do not assume the source raster grid is suitable for area calculations.
6. Run the unified analysis-readiness assessment before ward summaries.
7. Keep population exposure, satellite land-surface temperature, social vulnerability and adaptive capacity as separate indicators.
8. Do not report a composite risk score, ward ranking, personal heat exposure, air temperature, intervention cooling effect or health outcome without separate evidence and validation.

## 7. Record the acquisition

For each source and derived asset, preserve:

- Provider, title, URL or DOI, version and licence.
- Date acquired and reference period.
- Original filename, byte size and SHA-256 checksum.
- CRS, geometry or raster dimensions, resolution and units.
- NoData and QA interpretation.
- Processing command, software version and output checksum.
- Reviewer, review date, decision and rationale.

Keep raw inputs immutable. Store processed and derived products separately. Never commit restricted source data or private Council correspondence to the public repository.

## Completion status

This runbook documents the acquisition procedure. It does not mean Council boundaries, WorldPop rasters or Landsat scenes have been acquired or approved. No real Blantyre ward-level heat or population result is claimed.
