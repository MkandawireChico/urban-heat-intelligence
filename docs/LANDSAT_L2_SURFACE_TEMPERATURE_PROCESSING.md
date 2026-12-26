# Landsat Level-2 surface-temperature processing

The processor converts one downloaded Landsat Collection 2 Level-2 surface-temperature asset into a Celsius GeoTIFF. It applies pixel-level quality masks and writes a provenance sidecar.

## Inputs

The scene directory must contain the four raster assets and the `scene_metadata.json` manifest written by the project downloader. The processor verifies each downloaded file against the manifest's SHA-256 checksum before processing.\n\nThe scene directory must contain:
- `lwir11.tif`: Planetary Computer STAC surface-temperature asset corresponding to Landsat ST_B10.
- `qa_pixel.tif`: pixel quality flags.
- `qa_radsat.tif`: radiometric saturation flags.
- `st_qa.tif`: surface-temperature uncertainty.

All four rasters must have one band and exactly matching CRS, dimensions and affine transform. The processor refuses to resample or align them implicitly.

## Processing

- Converts ST_B10 digital numbers using Kelvin = DN × 0.00341802 + 149.
- Converts Kelvin to degrees Celsius.
- Masks fill, dilated cloud, cirrus, cloud, cloud shadow and snow using QA_PIXEL bits 0 through 5.
- Masks dropped pixels using QA_RADSAT bit 9 and terrain-occluded pixels using bit 11. Neither flag represents Band 10 saturation.
- Masks pixels where ST_QA × 0.01 K exceeds the configured uncertainty threshold.
- Preserves the source raster grid and writes NoData as -9999.
- Processes raster blocks to limit memory use.
- Records source and output SHA-256 checksums, valid-pixel coverage and mask counts.

The default ST_QA uncertainty threshold is 2 K. This is an explicit screening parameter, not a universal accuracy guarantee. Review the threshold for the study design before interpreting outputs.

## Run

After downloading one scene's required assets:

```powershell
heatadapt-process-landsat --scene-dir "data/raw/landsat/SCENE_ITEM_ID" --output "data/processed/SCENE_ITEM_ID_lst_celsius.tif"
```

Override the uncertainty threshold:

```powershell
heatadapt-process-landsat --scene-dir "data/raw/landsat/SCENE_ITEM_ID" --output "data/processed/SCENE_ITEM_ID_lst_celsius.tif" --maximum-uncertainty-kelvin 1.5
```

Existing outputs are protected. Use `--force` only after reviewing the existing output and sidecar.

## Output

The GeoTIFF contains one float32 band with tags identifying degrees Celsius and satellite land-surface temperature. The JSON sidecar records the source scene ID, acquisition timestamp, platform, scene cloud percentage, scene-manifest checksum, input asset checksums, processing parameters, mask counts, valid-pixel fraction and output checksum. The GeoTIFF tags retain the acquisition timestamp and source scene ID for downstream composite provenance.

## Interpretation limits

- Landsat LST is not outdoor air temperature, indoor temperature, personal heat exposure or clinical heat risk.
- Scene cloud percentage is not a substitute for pixel-level QA.
- Valid-pixel coverage does not establish seasonal comparability or analytical fitness.
- The ST_QA threshold is an operator-selected screening rule.
- A processed scene is not a validated city-wide or ward-level result.
- Keep raw scenes and derived rasters local. Do not commit them to the public repository.

Review acquisition date, scene footprint, valid-pixel fraction, uncertainty threshold and seasonal comparability before temporal analysis or population-weighted screening.

## QA_RADSAT bit interpretation

For Landsat 8/9 Collection 2, QA_RADSAT bit 9 flags dropped pixels and bit 11 flags terrain occlusion. These are not Band 10 saturation flags. The processor excludes both flags. See the [USGS Landsat Collection 2 Quality Assessment Bands](https://www.usgs.gov/landsat-missions/landsat-collection-2-quality-assessment-bands).
