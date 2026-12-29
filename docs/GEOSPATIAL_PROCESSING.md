"""Initial satellite processing contract

This project begins with small, independently testable pixel transformations.
Raster reading, reprojection, spatial masking, compositing and export are
implemented as separate pipeline stages.
"""

## Landsat Collection 2 Level-2 surface temperature

For Landsat Collection 2 Level-2 surface-temperature bands, convert digital
numbers to Kelvin using:

`temperature_K = DN * 0.00341802 + 149.0`

Convert Kelvin to Celsius by subtracting 273.15. Collection 2 fill value is 0.
The implementation masks fill pixels and the following QA_PIXEL flags:
fill, dilated cloud, cirrus, cloud, cloud shadow and snow. For Landsat 8/9,
QA_RADSAT bit 11 is masked for terrain occlusion. Bit 9 is unused for Landsat
8/9; the dropped-pixel flag at bit 9 applies to Landsat 1-7. Do not mask every
non-zero QA_RADSAT value as a generic invalid-pixel flag.

The selected QA flags are conservative screening choices. Scene-level quality
control must also inspect ST_QA uncertainty, cloud distance, missing pixels,
scene metadata and acquisition conditions. Do not interpret masked pixels as
zero temperature.

Surface temperature is a satellite-derived land-surface property at the
satellite overpass time. It is not air temperature, indoor temperature,
personal heat exposure or a direct measure of health risk. Compare scenes
within suitable seasonal and acquisition windows. Avoid interpreting one
clear-sky overpass as a complete description of local heat conditions.

## Optical vegetation indicators

NDVI is calculated from pre-scaled surface reflectance:

`NDVI = (NIR - Red) / (NIR + Red)`

The helper in `heatadapt.landsat.ndvi` accepts reflectance values that have
already been scaled and quality-masked. It does not apply sensor scaling,
cloud masking or atmospheric correction. Those steps belong in the raster
ingestion pipeline.

NDVI is a vegetation greenness indicator. It does not measure shade access,
tree species, canopy height, water availability, maintenance capacity or
cooling caused by a proposed intervention.

## Per-area raster summaries

`heatadapt.zonal.summarise_raster_by_area` calculates per-polygon summaries
from a single-band indicator raster. It reprojects planning polygons to the
raster CRS, uses the raster cell-centre inclusion rule, excludes masked and
non-finite pixels, and reports:

- Number of raster pixels falling inside each polygon.
- Number and fraction of valid pixels.
- Mean, median, 90th percentile, minimum and maximum of valid pixel values.
- Raster CRS used for the calculation.

A polygon with no valid pixels receives null statistics rather than zeros.
The valid fraction is a coverage diagnostic, not a measure of data accuracy.
The function does not resample the raster, estimate missing values, weight
pixels by partial polygon overlap or convert pixel counts to area. For
geographic rasters, pixel areas vary with latitude; use a suitable projected
grid before area-based comparisons.

Example after installing the geo extra:

```python
import geopandas as gpd
from heatadapt.zonal import summarise_raster_by_area

wards = gpd.read_file("data/boundaries/processed/blantyre_wards_2018.geojson")
summary = summarise_raster_by_area(
    "data/processed/landsat_lst_celsius.tif",
    wards,
    id_field="source_id",
)
```

The processed 2018 ward GeoJSON uses `source_id` as the stable source identifier and `ward_name` as the display name. The geometry is provisional. The example is a processing template until suitable imagery has been downloaded and quality-checked.

## Planned raster pipeline

1. Search scene catalogues using a confirmed study geometry and time window.
2. Record product IDs, acquisition dates, processing levels, cloud cover and
   retrieval metadata.
3. Download only the required tiles and bands. Preserve source files unchanged.
4. Apply provider-specific fill values, scale factors and quality masks.
5. Reproject to a documented local projected CRS suitable for area calculations.
6. Align grids only after selecting and documenting a target resolution.
7. Clip to the approved boundary, retaining a boundary buffer during processing
   to avoid edge artefacts.
8. Derive per-scene indicators and multi-scene seasonal summaries.
9. Summarise valid raster pixels by ward or planning area and retain coverage
   diagnostics alongside every statistic.
10. Review maps and summary statistics before using any indicator in a decision
    model.

## STAC scene discovery

The optional STAC client searches a catalogue by collection, date interval and
approved study geometry. It returns item identifiers, acquisition metadata,
cloud-cover metadata and asset links. It does not download imagery or imply
that a scene is suitable for analysis.

The default endpoint is the Microsoft Planetary Computer STAC API at
https://planetarycomputer.microsoft.com/api/stac/v1. Use the `landsat-c2-l2`
collection for Landsat Collection 2 Level-2 data, including surface temperature
and surface reflectance assets. The client accepts another STAC endpoint and
collection IDs, so provider choice stays explicit.

Example after installing the geo extra:

```python
from heatadapt.stac import search_stac_scenes

scenes = search_stac_scenes(
    collection_ids=["landsat-c2-l2"],
    intersects=approved_boundary_geometry,
    datetime_range="2025-10-01/2025-11-01",
    max_cloud_cover=20,
    limit=100,
)
```

Use an approved GeoJSON Polygon or MultiPolygon in WGS84 coordinates. Choose
the date interval to match the research question and season. Review scene
footprints, cloud cover, valid-pixel coverage, acquisition time and processing
metadata before selecting assets. Cloud cover is a scene-level screening field,
not a substitute for pixel-level QA.

The STAC client returns asset URLs as metadata only. Some providers protect
asset downloads or require signed URLs and authentication. Do not commit
credentials, tokens or downloaded source imagery to the repository.

## Known source rules

- Landsat Collection 2 surface temperature scale and offset: USGS documentation.
- Landsat QA_PIXEL and QA_RADSAT bit fields: USGS quality assessment documentation.
- Sentinel-2 Level-2A product discovery: Copernicus Data Space STAC API.
- WorldPop population grids: use the current product release and record its
  version, licence and estimation method. Do not mix beta/alpha releases without
  explicit version control.

The project does not yet claim to have downloaded, processed or validated
Blantyre satellite scenes, population rasters or live WorldPop ward estimates.
The WorldPop client is implemented and covered by mocked tests; live API
execution remains pending. The processed boundary files are available in the
boundary delivery package and are not yet committed as full-resolution vector
files in this repository.


## Multi-scene indicator composites

`heatadapt.composite.median_composite` creates a per-pixel median from two or
more already quality-masked, single-band GeoTIFFs. All inputs must have the
same dimensions, CRS and affine transform, and each must declare nodata.
The function writes two outputs:

- A float32 median raster, with pixels lacking valid observations marked nodata.
- A uint16 valid-observation count raster, showing how many input scenes
  contributed to each pixel.

The observation-count layer is essential context. A median based on one clear
observation is not equivalent in support to a median based on ten. Inspect
counts and spatial coverage before comparing areas.

The function does not harmonise different sensors, resample grids, choose
seasons, apply QA flags, or correct differences in acquisition time and
atmospheric conditions. Select comparable scenes and quality-mask them before
compositing. A multi-scene median is a temporal summary of the supplied
observations, not a daily maximum, heatwave statistic, air-temperature
estimate or measure of personal exposure.

Example:

```python
from heatadapt.composite import median_composite

median_composite(
    [
        "data/interim/scene_2025_10_03_lst.tif",
        "data/interim/scene_2025_10_19_lst.tif",
        "data/interim/scene_2025_11_04_lst.tif",
    ],
    "data/processed/seasonal_lst_median.tif",
    "data/processed/seasonal_lst_observation_count.tif",
)
```

Only combine scenes after verifying their seasonal relevance, sensor
compatibility, QA masks, spatial grid and acquisition metadata.


## WorldPop population queries

`heatadapt.worldpop.population_in_area` queries the WorldPop Global2 R2025A
API for a supplied WGS84 Polygon or MultiPolygon and year from 2015 through
2030. `heatadapt.worldpop.population_by_areas` submits a FeatureCollection of
up to 1,000 named, uniquely identified polygons to the batch endpoint. The batch
response returns each area's total, area, density, share of the submitted total
and rank. Requests use HTTPS and do not require an API key within the documented
public limits.

Example after installing the project:

```python
import geopandas as gpd
from heatadapt.worldpop import population_in_area

wards = gpd.read_file("data/boundaries/processed/blantyre_wards.geojson")
ward = wards.iloc[0]
estimate = population_in_area(
    ward.geometry.__geo_interface__,
    year=2025,
)
print(estimate.to_dict())
```

The `/population` and `/batch` endpoints return polygon aggregates. They do
not provide cell-level population values. Use the WorldPop `/raster` endpoint
or country GeoTIFF files when cell-level overlays and population-weighted pixel
analysis are required. Do not infer a ward-level population distribution from
an aggregate total.


For ward-level analysis, submit the 26 ward polygons in one batch request.
Use the preserved `source_id` as each feature ID and `ward_name` as the label:

```python
import geopandas as gpd
from heatadapt.worldpop import population_by_areas

wards = gpd.read_file("data/boundaries/processed/blantyre_wards_2018.geojson")
features = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "id": str(row.source_id),
            "properties": {"name": row.ward_name},
            "geometry": row.geometry.__geo_interface__,
        }
        for row in wards.itertuples()
    ],
}
batch = population_by_areas(features, year=2025)
print(batch.to_dict())
```

The returned ranks and shares describe only the submitted ward set and the
requested WorldPop year. They are modelled estimates, not census counts. The
client has automated tests using mocked API responses; live estimates for
Blantyre have not yet been retrieved. Keep the API response and query geometry
with the analysis outputs so the estimates remain auditable.

WorldPop Global2 R2025A provides annual estimates for 2015–2030 at roughly
100 m at the equator and is licensed CC BY 4.0. Values are modelled estimates,
not census enumerations. Record the release, year, query geometry, returned
area and source string. Check the current API catalogue and rate limits before
large batch requests. A returned population density is the API's aggregate
density for the supplied geometry; it is not a uniform within-polygon
distribution.

Source and citation:
https://api.worldpop.org/v3/documentation
https://hub.worldpop.org/doi/10.5258/SOTON/WP00839


## Reproducible data-intake commands

Install the project with its geospatial dependencies:

```bash
python -m pip install -e ".[dev,geo]"
```

Extract the supplied Blantyre boundary package into `data/boundaries/`. The
package should provide the 26-ward file and the dissolved city-outline file
under `data/boundaries/processed/`.

Retrieve 2025 WorldPop modelled population aggregates for all 26 wards:

```bash
heatadapt-data-intake worldpop \
  --boundary data/boundaries/processed/blantyre_wards_2018.geojson \
  --year 2025 \
  --output data/processed/worldpop_blantyre_wards_2025.json
```

Discover Landsat Collection 2 Level-2 scenes intersecting the dissolved
Blantyre city outline. The following is an initial dry-season to early
rainy-season screening window, not a claim that any scene is suitable:

```bash
heatadapt-data-intake landsat \
  --boundary data/boundaries/processed/blantyre_city_2018.geojson \
  --start 2025-09-01 \
  --end 2025-11-30 \
  --max-cloud 20 \
  --output data/interim/landsat_blantyre_2025_scenes.json
```

The command records the boundary file SHA-256, retrieval timestamp, request
parameters and returned records. Existing output files are protected from
accidental replacement. Pass `--force` only when intentionally replacing an
earlier result. Asset query strings are removed from the saved STAC metadata
to avoid persisting temporary access tokens.

The WorldPop output contains polygon-level modelled aggregates. The Landsat
command performs discovery only. It does not download or process imagery.
Inspect scene dates, footprints, cloud cover, asset availability and pixel QA
before selecting scenes for the temperature and vegetation pipelines. Do not
treat scene-level cloud cover as pixel-level quality control.

Both commands require network access from the machine running them. Keep the
original boundary files and generated JSON outputs with the analysis record.


### Download a gridded population surface

Ward aggregates are useful for comparisons between administrative areas. A
gridded population surface is needed for pixel-based population overlays and
for calculating population-weighted screening indicators. WorldPop v3 provides
a clipped GeoTIFF for a supplied polygon through its `/raster` endpoint.

Download the 2025 100 m population raster for the dissolved Blantyre outline:

```bash
heatadapt-data-intake worldpop-raster \
  --boundary data/boundaries/processed/blantyre_city_2018.geojson \
  --year 2025 \
  --resolution 100m \
  --output data/processed/worldpop_blantyre_2025_100m.tif
```

The command also writes a JSON provenance sidecar beside the GeoTIFF. It
records the request, retrieval timestamp, source endpoint, response summary
headers, file size and SHA-256 checksum. Existing outputs are protected unless
`--force` is supplied.

WorldPop documents this raster as Float32 people per cell in EPSG:4326.
Documented nodata is -99999 outside the requested area and where no data is
available; zero means no modelled residents. Preserve this distinction in
downstream processing. Do not convert nodata to zero. The downloaded file
should be inspected with Rasterio before analysis, including CRS, transform,
dimensions, dtype, nodata, mask and the sum of valid cell values. Compare the
valid-cell sum with the API's `X-Total-Population` header and the ward batch
aggregate, allowing for documented rounding and boundary rasterisation.

The WorldPop surface is modelled population, not a census enumeration or a
measurement of daytime presence. The provisional 2018 boundary also limits
the geographic interpretation. Do not infer individual-level exposure from
the raster.


After downloading, inspect the raster before using it in analysis:

```python
from heatadapt.raster import inspect_worldpop_population_raster

report = inspect_worldpop_population_raster(
    "data/processed/worldpop_blantyre_2025_100m.tif",
    expected_total_population=None,
)
print(report)
```

Set `expected_total_population` to the API's `X-Total-Population` response
header when comparing the valid-cell sum with the API summary. Keep the
reported difference in the analysis record. Do not silently adjust cell values
to force a match.



### Download selected Landsat scene assets

After reviewing the discovery JSON, download assets for one exact scene ID.
The optional `geo` dependencies include the Planetary Computer SDK, which
requests short-lived SAS signatures for the public asset URLs. The command
downloads the surface-temperature band and both quality bands:

```bash
heatadapt-download-landsat \
  --scenes data/interim/landsat_blantyre_2025_scenes.json \
  --scene-id YOUR_EXACT_SCENE_ID \
  --output-dir data/raw/landsat
```

Replace the example scene ID with an exact ID in your discovery output. The
default asset keys are `lwir11`, `qa_pixel` and `qa_radsat`. Files are
written to a scene-specific directory with a `scene_metadata.json` sidecar.
The sidecar records the acquisition metadata, unsigned source asset URLs,
file sizes, content types and SHA-256 checksums. Temporary SAS query tokens
are never persisted.

Do not download every scene automatically. First compare acquisition dates,
scene footprints, cloud cover and asset availability. Select a small set of
temporally comparable scenes with adequate spatial coverage. Apply pixel-level
QA before deriving surface temperature, then inspect valid-pixel coverage and
observation counts before compositing.

The downloaded `lwir11` band is a Level-2 surface-temperature product input.
Use the existing Landsat scaling and QA functions. Do not interpret the output
as near-surface air temperature or direct human heat exposure. The asset
downloader verifies TIFF signatures and records checksums; raster readability,
grid alignment and QA completeness still require downstream validation.


### Aggregate the WorldPop surface by ward

Once a raster and a boundary file have passed independent source and geometry
review, calculate ward-level sums with:

```bash
heatadapt-validate summarise-worldpop-by-area \
  data/processed/worldpop_blantyre_2025_100m.tif \
  data/boundaries/processed/blantyre_wards_2018.geojson \
  --id-field source_id \
  --metadata-sidecar data/processed/worldpop_blantyre_2025_100m.tif.json \
  --output reports/blantyre_ward_population_2025.json
```

The operation sums valid people-per-cell estimates whose cell centres fall
inside each polygon. It reports valid cells, NoData cells, valid fraction,
valid zero cells, raster and boundary checksums, product year and resolution.
A ward with no valid cells receives a null estimate. Do not replace null with
zero. The optional sidecar check prevents pairing a raster with a different
boundary file from the one used for acquisition.

This is a cell-centre zonal sum. It does not allocate partial cells, resolve
overlapping polygons, test boundary authority or correct positional errors.
Overlapping ward geometries can double-count population. Inspect boundary
topology and source lineage before interpreting totals. WorldPop values are
modelled estimates, not census counts. No Blantyre ward totals are published
until an approved boundary and validated raster are available.


## Landsat ST_QA uncertainty screening

The scene downloader includes the Collection 2 Level-2 `st_qa` asset. ST_QA
stores surface-temperature uncertainty in Kelvin and is scaled by 0.01 K per
stored unit. The current processor requires this asset and applies a default
maximum uncertainty threshold of 2.0 K. The threshold is configurable and is
a screening choice, not a universal accuracy guarantee.

Example:

```python
from heatadapt.landsat_processing import process_landsat_surface_temperature

metadata = process_landsat_surface_temperature(
    "scene_directory",
    "processed/scene_lst_celsius.tif",
    maximum_uncertainty_kelvin=2.0,
)
```

All four input rasters must share the exact dimensions, CRS and affine
transform. The processor applies the QA_PIXEL fill, dilated-cloud, cirrus,
cloud, cloud-shadow and snow flags. For Landsat 8/9, QA_RADSAT bit 11 masks
terrain occlusion; bit 9 is unused for these sensors. ST_QA values above the
configured uncertainty threshold are masked. The sidecar records the
threshold, source asset checksums and counts removed by each QA condition.

These checks do not replace scene-level inspection of acquisition date,
processing metadata, cloud distance, emissivity, atmospheric correction,
valid-pixel coverage or seasonal comparability.

Do not treat ST_QA as a direct measure of air-temperature accuracy or human
exposure. It describes uncertainty associated with the satellite surface
temperature product. The resulting layer is still land-surface temperature
at satellite overpass time.


The Landsat file processor reads and writes native raster blocks rather than
loading the complete scene and QA bands into memory. This bounds working memory
to the current source block for each input. The output preserves the source
grid, CRS and dimensions, and records `processing_mode=native_block_windows`
in its band metadata. Processing remains single-scene and does not reproject,
clip, harmonise acquisitions or create a multi-scene composite.


## Multi-scene median composites

The `median_composite` function accepts at least two already processed,
quality-masked, single-band rasters. Every input must have declared NoData
metadata and exactly matching dimensions, CRS and affine transform. The
function does not reproject, resample, harmonise sensors or select scenes.

Processing runs over the reference raster's native block windows. Each output
pixel receives the median of valid observations and a companion UInt16 raster
records the number of valid observations contributing to that pixel. Pixels
with no valid observations retain NoData in the median and zero in the count
raster. At most 65,535 input scenes are accepted to avoid count overflow.

Both outputs record the processing mode and input provenance. Provenance
includes each input filename, SHA-256 checksum, acquisition timestamp and
source scene ID when those tags are present. Missing acquisition metadata is
recorded as `not_recorded`, not inferred. The checksum identifies exact input
bytes, including metadata tags.

A median composite is not automatically a seasonal climatology. Select scenes
using a documented seasonal window, comparable acquisition conditions,
consistent processing levels and spatial coverage. Inspect the observation
count raster before interpreting spatial patterns. Uneven observation counts,
cloud masking, sensor differences and acquisition timing can affect the
composite. A median of satellite land-surface temperature observations is not
air temperature, human heat exposure or a measured intervention cooling effect.


Run the composite from the command line after reviewing and processing the
selected scenes:

```bash
heatadapt-validate median-composite \
  --inputs data/processed/scene-20251015-lst.tif data/processed/scene-20251031-lst.tif \
  --output data/processed/blantyre-lst-median.tif \
  --observation-count-output data/processed/blantyre-lst-observation-count.tif
```

The command prints a JSON summary with input checksums, scene identifiers,
valid output coverage and value range. Keep the JSON output with the analysis
record. Use a documented acquisition window and inspect per-pixel observation
counts before using the median surface in ward-level comparisons.


## Temporal and sensor comparability rules

STAC search narrows candidate scenes by collection, study-area geometry, date
range and cloud-cover property. The additional
`select_comparable_scenes` function applies an explicit, auditable selection
policy before downloading or compositing. Supply inclusive UTC calendar-date
bounds, a maximum scene cloud-cover percentage, the permitted platform list,
the required processing level and optional target calendar months.

Scenes are rejected when acquisition time, cloud cover, platform or processing
level is missing. The selector also rejects invalid timestamps, scenes outside
the requested dates or months, clouds above the chosen limit, unapproved
platforms, processing-level mismatches and duplicate or missing scene IDs.
Selected scenes are sorted by acquisition timestamp and scene ID. The returned
selection record retains each rejection reason and all filter criteria.

The analyst must choose the date window and target months to match the
research question. A calendar-month filter does not establish equivalent
weather, antecedent rainfall, surface moisture, phenology or atmospheric
conditions. Platform and processing-level consistency alone do not perform
cross-scene radiometric or atmospheric harmonisation. Record the rationale for
the chosen dates, cloud threshold, platform and processing level.

## Minimum valid-observation coverage

The median-composite command accepts `--minimum-observations`, defaulting to
one. Pixels with fewer valid observations than this threshold are set to NoData
in the median output. The companion count raster preserves the actual number
of valid inputs at each pixel, including pixels below the threshold. The JSON
summary reports the accepted pixel fraction and the number of pixels failing
the threshold.

The threshold is an analysis parameter, not a universal quality standard.
Choose and document it before comparing areas. A high threshold improves
temporal support but reduces spatial coverage. Always inspect the count raster
and report the threshold alongside any composite-derived statistic.


## Ward-level Landsat surface-temperature summaries

The `summarise_landsat_temperature_by_area` function and `heatadapt-validate summarise-lst-by-area` command calculate per-area summaries from a processed, single-band Landsat Celsius LST raster. The input must carry the processing pipeline metadata tags `units=degrees_Celsius` and `quantity=satellite_land_surface_temperature`.

Processing uses a bounded raster window for each polygon. Polygons are reprojected to the raster CRS; raster pixels are not reprojected or resampled. Pixel inclusion follows the cell-centre rule. The report includes intersecting and valid pixel counts, valid fraction, mean, median, 10th and 90th percentiles, minimum, maximum, raster SHA-256 and optional boundary-file SHA-256. Areas outside the raster and areas with no valid pixels receive explicit statuses and null statistics.

Example:

```bash
heatadapt-validate summarise-lst-by-area \
  data/processed/blantyre-lst-median.tif \
  data/boundaries/blantyre-wards.geojson \
  --id-field ward_code \
  --output data/processed/ward-lst-summary.json
```

The valid fraction measures raster support inside each polygon. It is not population coverage, heat exposure or a measure of equity. Cloud and QA masks can create spatially uneven missingness. These summaries describe satellite land-surface temperature at acquisition times, not air temperature, indoor temperature, personal exposure, health outcomes or intervention cooling. Review acquisition dates, observation counts, source authority, spatial alignment and boundary fitness before comparing wards.


## Ward-level LST coverage screening

The `summarise-lst-by-area` command reports valid pixel coverage for each polygon. An analyst who has justified a project-specific screening rule can supply `--minimum-valid-fraction` between 0 and 1. Areas below the supplied threshold receive status `insufficient_coverage`; areas without valid pixels remain `no_valid_pixels`. No threshold is imposed by default.

The threshold is an operator-selected screening rule, not a universal scientific standard and not proof of representativeness. Reports retain the observed valid fraction and the selected threshold. Coverage is based on raster cell centres and does not represent population coverage. Cloud and QA masks can create spatially patterned missingness, so compare acquisition conditions and missingness patterns before comparing ward statistics.


## Boundary partition diagnostics

Run `heatadapt-validate inspect-boundary-partition` to measure positive-area overlaps between polygons. The command transforms geometries to EPSG:6933 before calculating areas, reports pairwise overlaps, the sum of feature areas and the union area.

Gap measurements require an independently supplied study-area extent:

```bash
heatadapt-validate inspect-boundary-partition \
  data/boundaries/wards.geojson \
  --id-field ward_code \
  --study-area data/boundaries/approved-study-area.geojson \
  --output reports/boundary-partition.json
```

The report measures gaps inside the supplied extent, coverage fraction and polygon area outside the extent. Without an extent, the command does not infer gaps from the ward layer itself. Shared edges are not overlaps. Small positive-area slivers are reported rather than silently removed.

This is a geometric diagnostic, not proof of legal authority, positional accuracy, completeness or administrative correctness. The extent must be independently sourced and documented. The EPSG:6933 planar area calculation is suitable for comparative diagnostics, not cadastral surveying.


## Raster and boundary compatibility assessment

Use the compatibility command before zonal summaries:

```bash
heatadapt-validate inspect-raster-boundary \
  data/processed/landsat_lst_celsius.tif \
  data/boundaries/approved_wards.geojson \
  --id-field ward_code \
  --output reports/raster-boundary-compatibility.json
```

The report records raster dimensions, CRS, bounds, affine transform, pixel
size, NoData declaration and north-up status. It compares each planning-area
polygon with the raster footprint and reports an equal-area coverage fraction.
The vector layer is reprojected in memory for comparison when CRSs differ.
Neither source file is modified.

For each polygon, the report also inspects band 1 inside a bounded raster
window. It records the number of cell centres inside the polygon, valid pixels,
NoData or non-finite pixels, valid-pixel fraction and a separate valid-data
status. The pixel inclusion rule is cell-centre inclusion
(`all_touched=False`). A polygon can therefore be fully inside the raster
footprint while having incomplete or no valid pixel data.

The alignment status is `aligned` only when CRSs match, all polygons fall
within the raster footprint and the raster grid is north-up. Partial footprint
coverage, a CRS mismatch or a rotated grid requires review. If no planning
area overlaps the raster, the command returns `hold` and a non-zero exit code.
Valid-data status is reported independently and does not silently change the
geometric alignment status.

Valid-pixel coverage is a support diagnostic, not a measure of accuracy,
representativeness, population coverage or equity. Cloud and QA masks can
create spatially patterned missingness. The top-level
`valid_data_assessment` is `complete` only when every area has valid pixels
for every selected cell centre, `review_required` when some valid data exists
but at least one area has incomplete or absent support, and `hold` when no
area has valid pixels. The command exits non-zero for a geometric hold or a
valid-data hold. The report inspects band 1 only and does not verify positional
accuracy, establish boundary authority or approve a dataset for analysis. A
fully aligned result is not a data-quality certification.

## Population-weighted satellite surface-temperature screening

The `summarise-population-weighted-lst` command calculates a per-area indicator by weighting each valid Landsat surface-temperature pixel by the modelled WorldPop people-per-cell value at the same pixel:

`sum(population_cell × LST_cell) / sum(population_cell)`

Both input rasters must already share exactly the same CRS, dimensions and affine transform. The population raster must be a single-band floating-point WorldPop-derived people-per-cell layer with declared NoData. Its JSON provenance sidecar is required and must match the prepared raster checksum and identify the population layer. The prepared population raster may use a projected CRS, but any prior reprojection or resampling must be documented separately. The LST raster must be a single-band floating-point Celsius raster produced by the project pipeline and tagged as satellite land-surface temperature. The command does not reproject, resample, interpolate or repair either raster. Prepare and document any alignment as a separate, reviewed processing step before running the indicator.

Example:

```bash
heatadapt-validate summarise-population-weighted-lst \
  data/processed/worldpop-aligned.tif \
  data/processed/landsat-lst-aligned.tif \
  data/boundaries/approved-wards.geojson \
  --id-field ward_code \
  --population-metadata-sidecar data/processed/worldpop-aligned.tif.json \
  --output reports/population-weighted-lst.json
```

The report distinguishes valid population support from jointly valid population-and-temperature support. It records valid population pixels, jointly valid pixels, valid modelled population, represented modelled population, the population support fraction, valid zero-population pixels and the population-weighted Celsius indicator. NoData and non-finite values are excluded. Valid zero-population cells remain valid but contribute zero weight. A zero denominator produces a null indicator, never zero degrees.

This is a population-weighted satellite surface-temperature screening indicator. It is not a measure of personal exposure, indoor temperature, air temperature, health risk or clinical outcome. WorldPop values are modelled estimates, not census counts. The population support fraction describes the share of valid modelled population represented by jointly valid raster cells; it does not establish measured population coverage. Cloud and QA masks can create spatially uneven missingness. Review acquisition dates, population reference year, boundary authority, alignment provenance and analytical fitness before comparing areas. Overlapping polygons can count the same raster cells more than once.

## Population raster alignment and conservation

The `align-population-raster` command prepares a WorldPop people-per-cell raster on an explicit projected analysis grid. Use a grid at the same or coarser spatial resolution than the WorldPop source, not the native 30 m Landsat grid. The target raster contributes its CRS, affine transform, width and height only. Its pixel values are not read as analytical inputs. Aggregate the Landsat LST raster separately to this same grid before calculating the population-weighted indicator.

Example:

```bash
heatadapt-validate align-population-raster \
  data/raw/worldpop_blantyre.tif \
  data/processed/analysis_grid_100m.tif \
  data/processed/worldpop_on_analysis_grid.tif \
  --population-metadata-sidecar data/raw/worldpop_blantyre.tif.json \
  --boundary data/boundaries/approved_study_area.geojson
```

The source must be a single-band floating-point EPSG:4326 WorldPop raster with a declared finite NoData value. The operation uses GDAL sum resampling for people-per-cell values. Sum resampling allocates source cell totals to destination cells according to spatial overlap. It is appropriate for an extensive per-cell count, unlike bilinear interpolation of cell totals. The command refuses to proceed unless the transformed source raster footprint fits fully inside the target grid. Expand the target grid first if it would clip any part of the population raster.

The output is float64 and carries a new JSON sidecar. The sidecar retains the original WorldPop request and boundary provenance, updates the output raster checksum, and records the source and target checksums, CRS, dimensions, resampling method and population-sum comparison. A relative sum difference above 0.00001 causes a hold and no final output is published. Existing outputs are not overwritten unless `--force` is explicitly supplied.

The target grid should be a documented projected CRS appropriate for the study area. The command calculates conservative maximum geodesic source-cell width and height and rejects a target grid that is finer in either dimension. This prevents sum resampling from duplicating source-cell totals during upsampling, including anisotropic grids. Select the target resolution and extent deliberately, then aggregate Landsat LST separately using an appropriate mean or other documented statistic. A finer target grid does not add demographic detail. Sum resampling does not validate the WorldPop model, source boundary authority, population reference year or temporal match to the satellite observations. Valid zero-population cells remain distinct from NoData.

After alignment, use the aligned raster and its generated sidecar with `summarise-population-weighted-lst`. The population-weighted result is a spatial screening indicator based on modelled people-per-cell values and satellite land-surface temperature. It is not personal exposure, air temperature, indoor temperature or a health-risk estimate. Review population and satellite dates, QA coverage, boundary provenance and grid choices before comparing areas.

## Landsat LST aggregation to the population analysis grid

Use `aggregate-lst-to-grid` after Landsat scenes have been converted to Celsius and quality-masked. The command aggregates the fine-resolution satellite surface-temperature raster onto the same projected analysis grid used for aligned population estimates.

Example:

```bash
heatadapt-validate aggregate-lst-to-grid \
  data/processed/landsat_lst_median.tif \
  data/processed/analysis_grid_100m.tif \
  data/processed/landsat_lst_analysis_grid.tif \
  --minimum-valid-fraction 0.8
```

The command requires the source LST and target grid to use the same projected CRS. Both grids must be north-up and unrotated. The target grid must be the same resolution or coarser than the Landsat source, and its full extent must fit within the source raster footprint. This operation does not reproject or extrapolate. Prepare a separate, documented reprojection step if the CRSs differ.

Temperature values use GDAL average resampling. A companion `*_valid_fraction.tif` records the fraction of source pixel support with valid LST in each target cell. The optional `--minimum-valid-fraction` threshold is selected by the analyst. Cells below the threshold are masked in the aggregated LST output, while their measured support fraction remains in the companion raster. With no threshold supplied, any target cell with valid source support is retained. If no target cell has valid support, the command holds. If an operator threshold excludes every target cell, the CLI returns a non-zero status and the report records zero accepted cells. This is not a universal cloud-coverage standard.

The JSON sidecar records source and target checksums, grid dimensions, pixel areas, source valid/invalid pixel counts, target support counts, selected threshold, output checksums and interpretation limits. Existing outputs are protected unless `--force` is explicitly supplied.

Average aggregation produces an area-support mean of satellite land-surface temperature. It is not population weighting. Use the aligned WorldPop raster and this aggregated LST raster together in `summarise-population-weighted-lst` only after reviewing the population alignment report, LST support fractions, temporal compatibility and boundary provenance. The weighted result is a modelled-population-weighted satellite surface-temperature screening indicator, not personal exposure, air temperature, indoor temperature or health risk.



## Temporal comparison

For two independently prepared season-matched period composites, use the dedicated `heatadapt-compare-lst-periods` command described in [the temporal comparison specification](TEMPORAL_COMPARISON.md). It requires the same calendar months, non-overlapping date windows, identical grids, Celsius satellite-LST measurement tags and observation-count rasters. The comparison-minus-baseline output includes only pixels meeting the analyst-selected minimum observation count in both periods. Same-month matching reduces seasonal mismatch but does not remove interannual weather variability or establish a trend or causal intervention effect.


## Blantyre Landsat Collection 2 surface-temperature data gap

A remote, checksum-pinned audit processed the five selected Landsat 8/9 Collection 2 Level-2 scenes for September to November 2025 against the Blantyre study boundary.

Measured on the 30 m diagnostic grid:
- Study boundary: 262,667 cells.
- STAC scene-footprint union: 262,667 cells (100% nominal footprint coverage).
- Raw ST_B10 support union: 946 cells (0.360%).
- Post-QA ST_B10 support union: 362 cells (0.138%).
- Post-QA common support across all five scenes: 0 cells.
- The five selected scenes processed without download or processing failures. Their successful processing does not establish adequate spatial support.

A source-band probe was completed for scene `LC09_L2SP_167071_20250914_02_T1`. Within the Blantyre boundary:
- ST_B10 valid pixels: 884 (0.3365% of study-area cells).
- ST_EMIS valid pixels: 884 (0.3365%).
- ST_EMSD valid pixels: 884 (0.3365%).
- ST_B10 and ST_EMIS overlap: 884 pixels (100%).
- ST_B10 pixels without emissivity support: 0.
- Emissivity pixels without ST_B10 support: 0.

The ST_B10, ST_EMIS and ST_EMSD rasters share the same source grid and the same valid-pixel mask inside the study area. This directly supports an emissivity-support explanation for the missing ST_B10 pixels in the probe scene.

USGS documents that Landsat Collection 2 surface-temperature retrieval uses ASTER GED emissivity and that missing or rejected ASTER GED emissivity values produce missing Landsat ST pixels. The ASTER GED mean-emissivity product is static, so choosing another acquisition date over the same area does not recover pixels where the required emissivity input is absent. See the [USGS explanation of Landsat Collection 2 ST gaps caused by missing ASTER GED](https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature-data-gaps-due-missing-aster-ged) and the [USGS Landsat Collection 2 Surface Temperature overview](https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature).

Decision for Blantyre:
- Do not publish the five-scene Landsat ST composite as a citywide or planning-area thermal surface.
- Do not lower cloud, uncertainty or valid-pixel thresholds to manufacture coverage.
- Do not assume a different date in the same Landsat path/row will solve the static emissivity gap.
- Retain the diagnostic outputs and source hashes for reproducibility.
- Use the available Sentinel-3 SLSTR LST observations only as broad thermal context. The current dataset contains 11 daytime observations at approximately 1 km nominal resolution, with 1,402 valid pixel observations across 26 provisional planning areas. The per-area summaries remain review-required and are not neighbourhood-scale 30 m measurements.
- Keep thermal evidence readiness held. Do not create a heat-risk score or intervention ranking from the current thermal data.

A subsequent remote diagnostic compared ST_B10, ST_EMIS and ST_EMSD support for all five selected scenes. For every scene, all Blantyre-intersecting valid ST_B10 pixels were also valid in ST_EMIS and ST_EMSD, and the diagnostic recorded zero ST_B10 pixels without emissivity support. The valid thermal and emissivity masks therefore coincide over the study-area grid for all five selected scenes. This strengthens the evidence that missing or rejected ASTER GED emissivity support is associated with the missing ST_B10 coverage in this selected set. It does not establish that emissivity is the only possible limitation for every Landsat product or future acquisition.

The five scenes also have non-identical source raster transforms. Their multi-scene composite remains held pending an explicit, documented alignment and resampling method. Alignment cannot create missing thermal observations or repair the emissivity gap.


## Blantyre WorldPop valid-pixel coverage and sensitivity

The current 2024 WorldPop R2025A 100 m planning-area summary contains 28,675 raster-cell centres across 26 provisional planning areas:
- 24,855 valid cells.
- 3,820 NoData cells (13.32%).
- 13 of 26 areas have less than 95% valid-pixel coverage.
- The lowest area coverage is 53.16%.

The reported population estimate sums valid WorldPop people-per-cell values and excludes NoData. It does not impute missing cells. Valid zero-population cells remain distinct from NoData.

A simple coverage-adjusted sensitivity calculation was also made for diagnostic purposes:

`coverage_adjusted = observed_valid_population / valid_pixel_fraction`

Across the 26 areas, the observed sum is approximately 977,271 people. The coverage-adjusted scenario is approximately 1,166,551 people, a 19.37% increase. This scenario assumes missing cells have the same average population density as valid cells. That assumption is unverified, so the adjusted figure is not a replacement population estimate, not a census estimate and not approved for ranking or weighting.

Decision:
- Keep the observed WorldPop estimates and their valid-pixel fractions visible together.
- Preserve NoData without imputation.
- Keep both WorldPop indicators review-required.
- Do not use population-weighted heat screening or priority ranking until the missingness pattern is spatially explained and the estimates are checked against census or another authoritative population source.


## OpenStreetMap context and interactive geometry

The pinned OSM source extract supports area-level indicators and provenance checks. It is not returned in full to the browser.

Audit of the deployment data bundle on 28 December 2026:
- Raw extract: 198,545 features.
- Compressed size: 12,422,806 bytes.
- Uncompressed size: 204,374,202 bytes.
- OSM base timestamp: 26 December 2026, 06:32:34 UTC.
- Category counts: 184,150 buildings, 13,524 highways, 236 amenities, 39 healthcare features, 212 land-use, 133 leisure, 91 natural and 343 waterway features. Category counts overlap when one feature carries multiple tags.

The API streams the raw gzip GeoJSON with ijson. It verifies the uncompressed SHA-256 against the acquisition sidecar and verifies the sidecar boundary hash against the active boundary. It does not load the 204 MB source document into one Python object.

The interactive response retains only road, amenity and healthcare geometries. It simplifies roads at 0.00008 degrees and amenity/healthcare geometries at 0.00002 degrees, then applies a 0.00001-degree coordinate precision grid. The compact response is cached after the first request.

Real-data CI verification:
- 13,761 returned map features.
- 3,404,424 response bytes, approximately 3.25 MiB.
- 13,524 highway, 236 amenity and 39 healthcare category memberships.
- Source checksum, sidecar checksum and boundary provenance checks passed.

Individual building polygons are not drawn. The source contains 184,150 building features, which would make a full browser geometry response unnecessarily large. Use the area-level OSM building footprint fraction and mapped building count per km² indicators instead. Road and amenity geometry is optional and loads only after a user selects an overlay. The default map does not request the geometry endpoint.

The map overlay is a review aid, not an authoritative road network or asset register. OSM completeness, positional accuracy and update frequency vary. The study boundary remains provisional. Preserve ODbL attribution and review share-alike obligations before redistributing derived databases.

## Runtime payload and memory audit (29 December 2026)

The remote real-data OSM audit processed the 204,374,202-byte uncompressed extract (198,545 source features) into a 3,404,424-byte interactive response containing 13,761 simplified road, amenity and healthcare features. The response omits 184,150 individual building polygons; area-level building indicators remain available. Extract and boundary checksums passed, and ODbL attribution was retained.

A separate GitHub Actions process-memory probe measured 94.36 MiB maximum RSS after importing the API module and 130.35 MiB peak RSS while building the real-data response, an incremental peak of 35.99 MiB. This is a clean Ubuntu runner measurement, not a measurement from the Render instance. Render recorded six 512 MiB OOM terminations on 28 December. The OSM change reduces payload and parsing risk, but Render runtime stability is not yet verified. Do not mark the memory gate closed until the candidate API is deployed with approval and survives a controlled Render smoke test.
