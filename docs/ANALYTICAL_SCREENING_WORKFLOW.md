# Analytical screening workflow

This guide describes the controlled path from acquired raster inputs to published planning-area indicators. The API serves a compiled report. It does not process satellite or population rasters during a request.

## Required inputs

The compiler accepts seven files:

1. Analysis grid GeoJSON or vector file.
2. Planning-area boundary file.
3. WorldPop population GeoTIFF.
4. WorldPop provenance sidecar JSON.
5. Reviewed Landsat surface-temperature GeoTIFF.
6. Landsat processing provenance sidecar JSON.
7. Landsat valid-pixel coverage raster.

All inputs must refer to the same study geography and compatible analysis grid. The compiler runs the existing analysis-readiness assessment before creating summaries. A readiness state of `hold` stops compilation.

## Compile the dataset

Install the project geospatial and API dependencies:

```bash
python -m pip install -e ".[geo,api]"
```

Run the compiler from the repository root. Replace each example path with the exact reviewed output path:

```bash
heatadapt-compile-planning-area-dataset \
  data/processed/blantyre_analysis_grid.geojson \
  data/boundaries/processed/blantyre_city_2018.geojson \
  data/processed/worldpop_blantyre_2025_100m.tif \
  data/processed/worldpop_blantyre_2025_100m.tif.json \
  data/processed/blantyre_lst_reviewed.tif \
  data/processed/blantyre_lst_reviewed.tif.json \
  data/processed/blantyre_lst_valid_coverage.tif \
  --id-field AREA_ID \
  --json-output data/processed/planning_area_analytical_screening.json \
  --csv-output data/processed/planning_area_analytical_screening.csv
```

The identifier field must exist in the boundary file and match unique area identifiers in every zonal and readiness output. The compiler refuses incomplete or inconsistent identifier sets. Existing outputs are protected. Use `--force` only when deliberately replacing a prior output after preserving the old version.

## Report contents

The JSON report includes:

- One record per supplied planning-area polygon.
- Modelled population estimate and population support fields.
- Mean, median and percentile Landsat surface-temperature summaries.
- Population-weighted surface temperature and represented population support.
- Per-indicator missingness and readiness status.
- SHA-256 hashes for the grid, boundary, population raster and sidecar, Landsat raster and sidecar, and valid-pixel coverage raster.
- The full readiness assessment and scientific limitations.

The report labels the geographic unit as `planning_area`. The 2018 source polygons are not treated as confirmed NSO census wards. Do not rename or reinterpret areas as wards until the boundary crosswalk is independently reconciled and approved.

## Publish to the API

Configure the API with the path to the compiled JSON report:

```bash
HEATADAPT_ANALYTICAL_SCREENING_PATH=/srv/uhi/data/planning_area_analytical_screening.json
HEATADAPT_BOUNDARY_GEOJSON=/srv/uhi/data/blantyre_city_2018.geojson
```

The report and matching boundary must be mounted on persistent storage. Keep the exact boundary file used for compilation. A new boundary file requires a new report compilation.

The API checks report structure, record count, unique identifiers, required SHA-256 fields and the active boundary checksum. It returns:

| Response | Meaning |
| --- | --- |
| 200 | Report passed API checks and matches the configured boundary. |
| 409 | Report boundary checksum differs from the active boundary. |
| 422 | Report structure or required provenance metadata is invalid. |
| 503 | Report or configured boundary file is unavailable. |

The JSON endpoint is `GET /api/v1/analytical-screening`. The CSV download is `GET /api/v1/analytical-screening.csv`. CSV empty cells represent missing values; use JSON when explicit null values are required.

## Frontend spatial integrity checks

The spatial map validates boundary metadata before drawing any geometry. An available boundary must contain a non-empty GeoJSON FeatureCollection, a feature count matching the collection, valid WGS84 bounds and Polygon or MultiPolygon rings with finite longitude/latitude coordinates. Rings must contain at least four positions and close on their starting coordinate. Invalid or incomplete geometry is withheld from the map.

The map joins analytical records to boundary features using the report's declared `area_id_field`. It does not fall back to a different property when the declared identifier is absent. Duplicate or missing report identifiers block indicator-layer publication in the browser rather than silently overwriting a map join.

The analytical workbench checks the report type, planning-area declaration, ward-equivalence safeguard, area count, unique identifiers, readiness structure and SHA-256 provenance fields before displaying the report. Both the map and indicator workspace provide a retry action for transient API or network failures.

These browser checks are defensive presentation controls. They do not replace the API's report validation, compiler checks, raster inspection, boundary reconciliation or analyst review. A structurally valid map is not evidence of authoritative geography or scientific approval.

## Interpretation gates

A successful API response is a technical publication check, not scientific approval.

Before using the indicators in planning:

- Confirm the source product, acquisition period, processing version and licensing.
- Inspect raster CRS, transform, resolution, bounds, NoData, valid-cell coverage and checksum.
- Review scene-level cloud, shadow, saturation and surface-temperature uncertainty.
- Check population raster units and distinguish valid zero-population cells from NoData.
- Review per-area valid coverage and population support.
- Reconcile planning-area boundaries with authoritative administrative records.
- Record analyst review and limitations before any policy-facing interpretation.

Population values are modelled estimates, not census counts. Landsat values are satellite land-surface temperature, not air temperature, indoor temperature, personal exposure or clinical heat risk. Population-weighted LST is a spatial screening indicator, not an individual exposure estimate. Map colours are relative to the values in the current report and are not risk classes or priority rankings.

Missing values remain missing. Do not convert NoData to zero or infer values for unsupported areas.

## Validation workflow execution

During the feature-development phase, repository CI workflows for API contracts, Python checks, web builds, Blantyre acquisition safeguards, Landsat processing and population screening are manual-only. Automatic pull-request and branch-push triggers are paused to prevent repeated failure emails while integrated validation is deferred. Each workflow remains available through GitHub Actions using `workflow_dispatch`. The team should run the relevant workflows together during the planned validation phase and review failures before release. This pause does not indicate that the code has passed validation.



## OpenStreetMap context publication (20 December 2026)

OSM context indicators are compiled into a separate `planning_area_osm_context_indicators` report. The API publishes this report independently through:

- `GET /api/v1/osm-area-indicators`
- `GET /api/v1/osm-area-indicators.csv`

The default report path is `data/processed/planning_area_osm_context_indicators.json`. Set `HEATADAPT_OSM_AREA_INDICATORS_PATH` to override it. The API compares the report's `osm_study_boundary_sha256` with the active boundary before serving either representation. Missing reports return 503, stale boundary versions return 409, and malformed reports return 422.

The Heat and Population workspaces include a separate OSM context panel. OSM values do not enter Landsat temperature or WorldPop population calculations. The panel displays mapped building footprint, mapped road length density and mapped amenity counts only. Every record remains `review_required`; OSM completeness remains `unknown_volunteered_geographic_information`.

The CSV export serialises dictionary-valued tag summaries as JSON text in their cells. The export includes the OSM attribution response header. The page also displays © OpenStreetMap contributors and the Open Database License (ODbL).

Publication does not establish OSM completeness, source authority, local service quality, building occupancy, road condition, accessibility, heat exposure or health risk. Zero mapped features must not be interpreted as zero real-world features. OSM context indicators are not included in the analytical screening report's boundary or population/LST readiness status. They remain a separate contextual evidence layer pending independent source and geographic review.

Automated API contract tests have been added for report availability, boundary mismatch, completeness-state enforcement and CSV attribution. Execution remains deferred until the integrated verification phase.


### OpenStreetMap geometry overlays

The spatial map also exposes an optional OSM overlay selector for mapped building footprints, roads and amenity points/ways. The map requests `GET /api/v1/osm-context-geometry`; the API reads the default `data/raw/blantyre_osm_context.geojson` and its adjacent `.geojson.json` acquisition sidecar. Set `HEATADAPT_OSM_CONTEXT_EXTRACT_PATH` to use a different extract location.

The API withholds the geometry when the extract or sidecar is missing (503), malformed or checksum-inconsistent (422), or associated with a different active boundary checksum (409). The frontend validates GeoJSON geometry types, finite WGS84 coordinates, OSM attribution and licence before drawing an overlay. Building polygons, road lines and amenity points/ways are drawn above the planning boundary. Overlay counts refer only to returned mapped features.

The map does not infer unmapped objects, service access, road quality, occupancy or heat risk. OSM feature absence is not evidence of real-world absence. The provisional 2018 World Bank boundary remains non-authoritative. The overlay is hidden until a locally acquired extract and matching sidecar exist. OSM geometry is not part of the Landsat/WorldPop analytical screening report.


## WorldCover pixel support and map interpretation

The WorldCover zonal compiler calculates each class share using geodesic pixel area, and now reports three separate support categories per planning polygon:

- `valid_pixel_count`: pixels assigned to a class in the ESA legend.
- `nodata_pixel_count`: masked or NoData pixels inside the polygon.
- `unsupported_class_pixel_count`: unmasked values not present in the published class legend.
- `polygon_pixel_count`: all pixel centres falling inside the polygon.

The API requires these counts to reconcile exactly. The valid-pixel fraction is calculated as valid pixels divided by all polygon pixels. Class fractions use valid classified area as their denominator, so missing pixels do not enter any class. The map's polygon tooltip displays valid classified pixel support alongside the selected class proportion.

The zonal calculation iterates only rows containing valid pixels. This avoids repeatedly scanning a full flattened pixel-index array for every raster row. This implementation change has not yet been benchmarked on a Blantyre-sized raster.

The CSV export includes the separate NoData and unsupported-class counts. The map now has a refresh control for boundary, satellite, land-cover and analytical layers, so an unavailable source can be retried even when another source is already loaded.

These additions improve support transparency. They do not establish local WorldCover accuracy or convert the 2021 classification into current land-cover evidence.


## Sentinel-2 reflectance scaling and NDVI provenance

The Sentinel-2 NDVI processor reads the per-band GDAL scale and offset metadata from the downloaded B04 and B08 rasters. It applies each band's metadata before calculating:

`NDVI = (B08_reflectance - B04_reflectance) / (B08_reflectance + B04_reflectance)`

The processor rejects non-finite metadata and non-positive scale factors. The NDVI processing report records the B04 and B08 scale/offset values and states the scaling method. This avoids assuming a fixed reflectance quantification value and preserves band-specific additive offsets when present in the source COG metadata.

SCL classes 0, 1, 2, 3, 7, 8, 9, 10 and 11 are excluded. The processor retains classes 4, 5 and 6. SCL is aligned to the B04/B08 grid with nearest-neighbour resampling. The output remains a single-scene vegetation-greenness index, not canopy cover, shade, cooling, land-cover classification or heat risk.

The reflectance metadata change has a contract test for non-zero per-band offsets. Tests have not been executed in this development phase.


The NDVI API validates the valid-pixel count against polygon support, checks the valid-pixel fraction, requires empty statistics for zero-valid-pixel records, and enforces ordered p10, median and p90 values. The CSV export at `GET /api/v1/vegetation-indicators.csv` preserves NDVI summary statistics, pixel support, scene ID, acquisition time and boundary checksum. The spatial map links to this export whenever a vegetation summary is published.

## WorldCover planning-area composition workbench

The Heat and Population workspaces include a separate land-cover composition table beneath the spatial map. It displays the 11 ESA WorldCover 2021 v200 classes as percentage shares of valid classified area, plus valid-pixel coverage, classified area, valid/total pixel support and review status. The table filters by planning-area identifier and links to the attributed long-form CSV export.

The frontend checks the report edition, complete class legend, unique planning-area identifiers, per-class value types and pixel-support reconciliation before rendering. The API additionally verifies the planning-area checksum against the checksum registered in the active boundary sidecar. A stale planning-area dataset is withheld with HTTP 409. The table is separate from Landsat LST and WorldPop indicators; WorldCover classes are not used as measured shade, cooling, building condition or heat-risk values.


## Sentinel-2 vegetation indicator workbench

The Heat and Population workspaces include a separate vegetation greenness table sourced from `GET /api/v1/vegetation-indicators`. The companion CSV endpoint is `GET /api/v1/vegetation-indicators.csv`.

The workbench displays mean, median, p10 and p90 NDVI, valid-pixel fraction, valid/total pixel counts, review status, scene identifier and acquisition timestamp. Users can filter planning-area identifiers and export the attributed NDVI summary. The browser validates the NDVI range, percentile order, pixel support reconciliation, unique area IDs, scene metadata and source checksums before display.

The API checks the NDVI report's boundary checksum, boundary metadata checksum and planning-area checksum against the active boundary sidecar. Reports tied to a different boundary or planning-area version are withheld with HTTP 409. A missing planning-area registration returns HTTP 503. Malformed boundary metadata returns HTTP 422.

NDVI is calculated from Sentinel-2 B08 and B04 reflectance after applying the source rasters' per-band GDAL scale and offset metadata. SCL classes 0, 1, 2, 3, 7, 8, 9, 10 and 11 are excluded. SCL is aligned to the reflectance grid with nearest-neighbour resampling. The zonal compiler uses pixel-centre inclusion and preserves missing values.

NDVI is spectral vegetation greenness. It is not canopy cover, species, biomass, shade, cooling, land-cover classification, surface temperature or personal heat exposure. A single scene is not a seasonal baseline. Local acquisition, raster inspection, scene review and integrated validation are still pending.


## Cross-indicator evidence alignment

The spatial workbench independently checks the publication state of the Landsat/WorldPop analytical screening report, ESA WorldCover summary, Sentinel-2 NDVI summary and OSM context summary. For each available report it validates the planning-area record identifiers and required provenance structure. It compares planning-area geometry checksums and exact identifier sets only among reports that expose a planning-area geometry checksum. The analytical screening schema currently exposes boundary lineage but no planning-area checksum, so the workbench assesses its availability separately and does not include it in the strict geometry-alignment declaration. If checksums or identifiers differ, cross-source matching is withheld. Missing reports remain unavailable and are not represented as zero.

The alignment result is not a statistical comparison. Surface temperature, modelled population, historical land-cover classification, spectral greenness and volunteered OSM features have different meanings, dates, resolutions and limitations. Matching planning-area IDs do not establish temporal compatibility, association, causation, cooling effects or health benefits. OSM feature absence does not establish real-world absence. All planning areas remain provisional and are not confirmed NSO census wards.
