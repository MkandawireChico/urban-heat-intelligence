# Blantyre provisional data acquisition

This workflow prepares the previously inspected World Bank 2018 Blantyre extent, acquires district-wide residential-location data, downloads a WorldPop population raster, and discovers Landsat and Sentinel-2 scenes. It supports reproducible pipeline development and provisional city-wide screening only.

## Scientific and geographic limits

The World Bank archive contains 26 ward polygons last updated in 2018. The city outline is derived by dissolving those polygons. The 26 polygons have not been reconciled with the 23 NSO 2018 census wards. The geometry is not confirmed as the current legal or planning boundary.

Do not join NSO ward population to these polygons. Do not label results as official ward estimates or publish policy-facing ward rankings. The city-wide outputs are provisional and must retain the boundary metadata sidecar.

WorldPop Global2 R2025A values are modelled people-per-cell estimates, not census counts. The 100 m grid does not imply 100 m observational accuracy. Landsat surface temperature is land-surface temperature, not air temperature, indoor temperature, personal exposure or clinical heat risk.

## Install

From the repository root in PowerShell:

```powershell
python -m pip install -e ".[geo,dev]"
```

## Run the acquisition

```powershell
.\scripts\run_blantyre_acquisition.ps1
```

Default parameters:
- WorldPop year: 2025
- WorldPop resolution: 100 m
- Landsat window: 1 September to 30 November 2025
- Maximum scene cloud cover: 20%
- Scene discovery limit: 100

The script downloads the World Bank archive from the source URL recorded in the catalogue, checks its SHA-256 against the inspected archive checksum, validates the expected layer, dissolves the 26 polygons and converts the city geometry to EPSG:4326. It then acquires the published district-wide residential-location dataset, classifies points against the provisional city outline, downloads WorldPop and discovers Landsat and Sentinel-2 scenes. The original district-wide residential source remains unchanged.

Use a supplied archive instead of downloading:

```powershell
.\scripts\run_blantyre_acquisition.ps1 -BoundaryArchive "C:\data\mwi_blantyrecity.zip"
```

Use a different date window or cloud threshold:

```powershell
.\scripts\run_blantyre_acquisition.ps1 -LandsatStart "2024-09-01" -LandsatEnd "2024-11-30" -MaximumSceneCloudCover 20
```

Existing outputs are protected from accidental overwrite. Use `-Force` only after reviewing the existing files.

## Outputs

- `data/raw/mwi_blantyrecity.zip`: source archive.
- `data/processed/blantyre_city_2018_provisional.geojson`: dissolved provisional city outline.
- `data/processed/blantyre_city_2018_provisional.geojson.json`: source, processing, boundary status and checksum metadata.
- `data/processed/blantyre_city_2018_provisional_planning_areas.geojson`: all 26 original source polygons reprojected to WGS84, with source attributes preserved.
- `data/processed/blantyre_city_2018_provisional_planning_areas.geojson.json`: planning-area provenance, attribute-field inventory and output checksum.
- `data/raw/worldpop_blantyre_2025_100m.tif`: clipped modelled population raster.
- `data/raw/worldpop_blantyre_2025_100m.tif.json`: request details, returned population/area summary and checksum.
- `data/raw/landsat_scene_discovery_2025-09-01_2025-11-30.json`: Landsat scene discovery metadata and asset links with query strings removed.
- `data/raw/sentinel2_scene_discovery_2025-09-01_2025-11-30.json`: Sentinel-2 Level-2A scene metadata and candidate B04/B08 asset references.
- `data/raw/blantyre_residential_locations/`: original Zenodo CSV, GeoJSON and checksum/provenance manifest.
- `data/processed/residential_locations_boundary_review/`: all-point classification, provisional city-only point extract and geographic review report.
- `data/processed/landsat_scene_selection_2025-09-01_2025-11-30.json`: selected and rejected scene candidates, selection criteria and source discovery checksum.

The script does not download Landsat imagery. Scene candidates must be reviewed for acquisition date, footprint, platform, processing level, pixel QA, valid-pixel coverage and seasonal comparability before downloading.

## Next processing gate

1. Inspect the WorldPop raster CRS, bounds, NoData, units, valid pixels and checksum.
2. Compare its reported total with a raster-derived sum. Preserve NoData and document differences.
3. Review Landsat scene footprints and required assets. Scene-level cloud cover does not replace pixel-level QA.
4. Select comparable scenes with a documented seasonal rationale.
5. Download only selected scenes and preserve source metadata and checksums.
6. Run analysis-readiness and ward-boundary reconciliation checks before producing any ward-level outputs.

All raw and processed outputs stay local. Do not commit raster imagery, source archives or restricted data to the public repository.


## Published Blantyre residential-location dataset

The integrated acquisition workflow retrieves the published 2025 Blantyre district residential-location dataset from Zenodo record 15487740. It downloads the publisher-provided CSV and GeoJSON, verifies the declared file sizes and checksums, validates GeoJSON Point geometries and WGS84 coordinate ranges, checks CSV structure, and reconciles the CSV row count with the GeoJSON feature count.

Run from the repository root:

```powershell
python -m pip install -e ".[geo,dev]"
heatadapt-acquire-residential-locations
```

Or call the script directly:

```powershell
python scripts/acquire_blantyre_residential_locations.py --output-dir data/raw/blantyre_residential_locations
```

The default output directory is `data/raw/blantyre_residential_locations`. The acquisition writes the original CSV, original GeoJSON and a JSON provenance manifest. Existing outputs are protected unless `--force` is supplied. The manifest records the DOI, publisher checksums, locally calculated SHA-256 digests, retrieval time, source-reported licence and geographic scope.

The source describes 764 geolocated residential areas across Blantyre District, not Blantyre City alone. The points identify landmarks within residential areas. They are not settlement polygons, population counts or heat observations. The publication reports GPS precision below five metres and validation with Blantyre District Health Office; this remains source-reported validation. This acquisition performs structural checks only. It does not independently verify positional accuracy, filter points to the city boundary, or establish completeness.

Source: [Zenodo record 15487740](https://zenodo.org/records/15487740), DOI 10.5281/zenodo.15487740, CC BY 4.0. Cite the associated publication when reusing the dataset: [Scientific Data (2025)](https://www.nature.com/articles/s41597-025-05605-5).

Do not publish city-only settlement counts until a reviewed city boundary is available and the spatial filter has been independently checked. Preserve the full district dataset as the untouched source.


## Residential-location geographic review

The integrated PowerShell workflow runs `heatadapt-review-residential-geography` after the residential dataset and provisional boundary have both been prepared.

The review requires:
- The acquisition manifest and original source GeoJSON.
- The source GeoJSON SHA-256 to match the acquisition manifest.
- The boundary metadata status to remain the documented provisional status.
- The source layer to remain `MWI_BlantyreCity` with 26 input polygons and one dissolved output feature.
- The boundary GeoJSON SHA-256 to match its metadata sidecar.
- Both datasets to use the declared WGS84 coordinate reference system.

Each point is classified using polygon coverage. Points on the boundary edge count as inside. The workflow writes:
- `blantyre_residential_locations_boundary_review.geojson`: all source points with an added inside/outside classification.
- `blantyre_residential_locations_inside_provisional_city.geojson`: points inside the provisional outline.
- `blantyre_residential_locations_boundary_review.json`: source and boundary hashes, counts, method and interpretation limits.

The inside-only file is a provisional spatial extract, not an authoritative city settlement register. No ward assignment, population allocation, heat-risk classification or policy ranking is performed. The 2018 boundary has not been confirmed as the current legal or planning boundary. Preserve the original district-wide files unchanged. Use `-Force` only when intentionally replacing previous outputs.


## MASDAP catalogue discovery

MASDAP catalogue discovery is available as a separate metadata-only command. It searches the public GeoNode catalogue API and follows same-host pagination.

Install the project package, then run:

```powershell
heatadapt-discover-masdap --query "Blantyre" --output data/raw/masdap_blantyre_catalogue.json
```

Equivalent script:

```powershell
python scripts/discover_masdap_catalogue.py --query "Blantyre"
```

The output records dataset identifiers, titles, abstracts, categories, owners, dates, keywords, licence labels, bounding-box metadata and catalogue resource links where supplied. It labels every record as catalogue metadata only. Pagination links are restricted to the MASDAP HTTPS host. The command does not fetch the linked datasets, validate their CRS or coverage, confirm licence terms, or promote any source to verified. If the portal changes its API response schema, discovery stops with an explicit error rather than treating an unrecognised response as an empty catalogue.

## Sentinel-2 Level-2A scene discovery

The integrated Blantyre acquisition workflow now searches the `sentinel-2-l2a` STAC collection over the same boundary and date window used for Landsat discovery. The default scene-level cloud-cover threshold matches the Landsat setting. Sentinel-2 discovery can also run independently:

```powershell
heatadapt-discover-sentinel2 --boundary data/processed/blantyre_city_2018_provisional.geojson --start 2025-09-01 --end 2025-11-30 --maximum-cloud-cover 20 --output data/raw/sentinel2_scene_discovery.json
```

Equivalent script:

```powershell
python scripts/discover_sentinel2_scenes.py --boundary data/processed/blantyre_city_2018_provisional.geojson --start 2025-09-01 --end 2025-11-30 --output data/raw/sentinel2_scene_discovery.json
```

The command requires the matching boundary sidecar, checks the sidecar status and SHA-256, and confirms the expected 26-polygon World Bank source layer and one dissolved WGS84 feature. It records acquisition time, platform, cloud cover, projection, ground sample distance, asset names and red/NIR B04/B08 availability for candidate NDVI processing. Asset URL query strings are removed from saved metadata. No imagery is downloaded and no NDVI values are calculated.

Sentinel-2 surface reflectance supports vegetation and land-cover context. It does not provide land-surface temperature. Scene cloud metadata is not pixel QA. Before deriving vegetation indicators, inspect SCL cloud/shadow classes, nodata, reflectance scaling, valid-pixel coverage, resampling and spatial alignment. Do not combine Sentinel-2 indicators with Landsat LST until their grids, periods and aggregation methods are documented.



## OpenStreetMap contextual geography

OpenStreetMap is available as a separate acquisition step. Keeping this command separate prevents a temporary Overpass outage or rate limit from blocking boundary, population or satellite-data acquisition.

Install the project geo extra, then run:

```powershell
heatadapt-acquire-osm-context --boundary data/processed/blantyre_city_2018_provisional.geojson --output data/raw/blantyre_osm_context.geojson
```

Equivalent script:

```powershell
python scripts/acquire_blantyre_osm_context.py --boundary data/processed/blantyre_city_2018_provisional.geojson
```

The command queries tagged building footprints, roads, amenities, land use and natural features through the Overpass API. The request uses a 0.01-degree padded boundary bounding box to limit the server query and reduce omissions near the study edge. Returned node and way geometries are then intersected with the exact boundary locally. Long ways with no vertices in the padded query box might still be absent. The output contains the clipped GeoJSON and a JSON provenance sidecar with the OSM base timestamp, boundary checksum, feature counts, retrieval time and source attribution.

The command requires the matching boundary metadata sidecar. It checks the documented provisional status, the inspected World Bank source layer, the 26 source polygons, the single dissolved EPSG:4326 output and the boundary SHA-256 before querying Overpass.

OpenStreetMap is volunteered geographic information. The extract is not a complete or authoritative inventory of buildings, roads, public services or land cover. The query does not include relation-only geometries. Missing features do not prove absence on the ground. Do not interpret mapped amenities as evidence of service quality, capacity or accessibility. Building and road density are contextual indicators, not population counts or heat exposure measurements.

Attribution must be retained: © OpenStreetMap contributors. OpenStreetMap data is distributed under the Open Database License (ODbL). Review attribution and share-alike obligations before redistributing derived databases. The snapshot is time-specific; record its OSM base timestamp when comparing future extracts.

The output status is `downloaded_spatially_clipped_pending_source_and_completeness_review`. It is not promoted to verified. No live Overpass request or data download has been run during implementation.



## Compile OpenStreetMap indicators by planning area

After acquiring the OSM extract, compile descriptive building, road, amenity, land-use and natural-feature summaries. This is a separate step from acquisition and requires the exact provisional city boundary used to clip the OSM extract.

Install the geospatial dependencies:

```powershell
python -m pip install -e ".[geo,dev]"
```

Run from the repository root. Replace the example paths with the files created during the acquisition and boundary-review steps:

```powershell
heatadapt-compile-osm-area-indicators `
  --osm-geojson data/raw/blantyre_osm_context.geojson `
  --osm-metadata data/raw/blantyre_osm_context.geojson.json `
  --planning-areas data/processed/blantyre_city_2018_provisional_planning_areas.geojson `
  --planning-areas-metadata data/processed/blantyre_city_2018_provisional_planning_areas.geojson.json `
  --osm-study-boundary data/processed/blantyre_city_2018_provisional.geojson `
  --id-field REPLACE_WITH_VALIDATED_UNIQUE_FIELD `
  --json-output data/processed/blantyre_osm_area_indicators.json `
  --csv-output data/processed/blantyre_osm_area_indicators.csv
```

Equivalent script:

```powershell
python scripts/compile_blantyre_osm_area_indicators.py --help
```

The compiler verifies the OSM extract checksum, ODbL licence and attribution, planning-area sidecar checksum, and the SHA-256 of the exact city boundary used for OSM acquisition. The acquisition workflow now preserves the 26 source polygons as `blantyre_city_2018_provisional_planning_areas.geojson`; use this file as the planning-area input after inspecting its preserved attributes and selecting a non-empty, unique identifier field. Do not assume a field is a confirmed NSO ward code. It rejects planning-area polygons extending outside that boundary and rejects material overlaps between planning-area polygons. The report records the fraction of the study boundary covered by the supplied planning areas. OSM tags are parsed from the source GeoJSON directly so nested tag objects are preserved.

The report contains:
- Planning-area polygon area in square kilometres, calculated in local UTM zone 36S (EPSG:32736).
- Unique mapped OSM object count and count per square kilometre, counting each object once even when multiple tags are present.
- Unique mapped OSM object count and count per square kilometre, counting each object once even when multiple tags are present.
- Mapped building count, count per square kilometre, clipped footprint area and footprint share.
- Mapped road-way count, clipped road length and road length per square kilometre.
- Mapped amenity count, count per square kilometre and counts by amenity type.
- Mapped land-use and natural polygon areas by tag value, including area shares. Overlapping source polygons are not dissolved and are not mutually exclusive land-cover classes.
- An explicit unknown OSM completeness status. A mapped zero is not interpreted as physical absence.
- Input checksums, OSM base timestamp, retrieval time, source attribution, licence and method descriptions.

Building footprints and road segments are clipped to each planning area before measurement. A feature crossing a planning-area boundary can contribute to more than one area. Amenity features are assigned only when their representative point lies strictly inside one planning area. Points exactly on polygon boundaries are excluded to avoid double assignment. The CSV includes nested amenity counts as JSON text and protects text fields against spreadsheet formula injection.

Every record and the overall report are labelled `review_required`. A zero mapped count does not prove physical absence. Building counts do not measure occupancy or population. Road length does not measure road quality or accessibility. Amenity counts are mapped OSM features, not deduplicated facilities. One real-world place might appear as multiple OSM objects. Counts do not measure service capacity, opening status, quality or travel time. Land-use and natural polygons do not measure vegetation canopy, tree shade, ecological condition or ground cover. The indicators are not heat-risk, health, equity, priority or intervention-effect estimates. Do not publish rankings from these values.

The output is a research context layer only. Review source completeness, positional accuracy, category definitions, polygon topology and boundary suitability before use. No live OSM download, indicator compilation, tests or deployment have been run during implementation.



## Sentinel-2 vegetation greenness processing

Sentinel-2 Level-2A discovery is followed by a separate, explicit asset download and NDVI processing step. The acquisition command records scene metadata only; it does not download imagery.

1. Review `data/raw/sentinel2_scene_discovery_2025-09-01_2025-11-30.json` and select a scene with B04 and B08 assets.
2. Download the exact scene:
   ```powershell
   heatadapt-download-sentinel2 --scenes data/raw/sentinel2_scene_discovery_2025-09-01_2025-11-30.json --scene-id "EXACT_STAC_ITEM_ID" --output-dir data/raw/sentinel2
   ```
3. Process red, near-infrared and scene-classification assets:
   ```powershell
   heatadapt-process-sentinel2-ndvi --scene-dir "data/raw/sentinel2/EXACT_STAC_ITEM_ID" --output data/processed/ndvi_EXACT_STAC_ITEM_ID.tif --minimum-valid-pixel-fraction 0.50
   ```
4. Compile planning-area summaries after reviewing the scene and its output:
   ```powershell
   heatadapt-compile-sentinel2-ndvi --ndvi data/processed/ndvi_EXACT_STAC_ITEM_ID.tif --ndvi-report data/processed/ndvi_EXACT_STAC_ITEM_ID.tif.json --planning-areas data/processed/blantyre_city_2018_provisional_planning_areas.geojson --boundary data/processed/blantyre_city_2018_provisional.geojson --area-id-field "ID_" --output data/processed/sentinel2_planning_area_ndvi_summary.json
   ```

The downloader saves B04 (red), B08 (near infrared) and SCL (Scene Classification Layer) with checksums. The processor scales surface-reflectance digital numbers by 10,000, resamples SCL to the B04/B08 grid using nearest-neighbour, excludes SCL classes 0, 1, 2, 3, 7, 8, 9, 10 and 11, and calculates `(B08 - B04) / (B08 + B04)`. Missing and masked pixels remain NoData. The output records valid-pixel support, range, asset hashes and scene metadata.

The planning-area compiler calculates mean, median, 10th percentile and 90th percentile NDVI using pixel-centre inclusion. It reports valid-pixel count and support fraction. It verifies raster and report hashes, boundary metadata and the planning-area lineage. Planning areas remain provisional, not confirmed NSO wards. Use the actual validated identifier field from the source metadata; do not assume `ID_` is correct without inspection.

NDVI is a spectral greenness indicator. It is not tree-canopy cover, species, biomass, shade, cooling, land-surface temperature, air temperature or personal heat exposure. A single scene is not a seasonal vegetation baseline. Scene-level cloud percentage is not a substitute for pixel-level visual review. Every output remains review-required.

## ESA WorldCover land-cover source

The integrated acquisition workflow discovers ESA WorldCover tiles for reference year 2021 through the Microsoft Planetary Computer STAC collection `esa-worldcover`. It resolves each STAC tile identifier to the corresponding official, unsigned ESA public AWS COG URL. Raster bytes are downloaded from `esa-worldcover.s3.eu-central-1.amazonaws.com`, not from a third-party mirror. The command writes tile metadata only:

```powershell
heatadapt-discover-worldcover --boundary data/processed/blantyre_city_2018_provisional.geojson --year 2021 --output data/raw/esa_worldcover_2021_tile_discovery.json
```

ESA WorldCover 2021 v200 provides an 11-class global land-cover map at 10 m nominal resolution. The classes include tree cover, shrubland, grassland, cropland, built-up, bare or sparse vegetation, snow and ice, permanent water, herbaceous wetland, mangroves, and moss and lichen. The product combines Sentinel-1 and Sentinel-2 inputs. Licence: CC BY 4.0. Attribution required: `© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium`. DOI: [10.5281/zenodo.7254221](https://doi.org/10.5281/zenodo.7254221).

WorldCover is a 2021 reference product, not a 2026 land-cover observation. Its reported global validation accuracy does not establish local Blantyre accuracy. The 2020 v100 and 2021 v200 maps use different algorithm versions, so direct change detection between them needs explicit version-effect treatment. The current command discovers intersecting tile metadata; local tile acquisition, clipping, class-area summaries, map publication and local accuracy review are still pending. Class 50 built-up is not a building inventory, occupancy measure or informal-settlement label.

Source documentation: [ESA WorldCover data access](https://esa-worldcover.org/en/data-access). The source describes 10 m COG delivery, CC BY 4.0 licensing, class definitions and product limitations.


## ESA WorldCover tile download, clipping and planning-area summaries

The acquisition workflow now continues beyond STAC discovery:

1. `heatadapt-discover-worldcover` writes the intersecting 2021 v200 map asset records.
2. `heatadapt-download-worldcover` downloads each original map COG over HTTPS, enforces a per-tile byte limit, checks the raster structure and class codes in bounded windows, and writes SHA-256 receipts.
3. `heatadapt-clip-worldcover` verifies every downloaded tile hash and the discovery boundary version, mosaics tiles with bounded disk-backed processing, and clips the categorical raster to the provisional city boundary.
4. `heatadapt-compile-worldcover` intersects the clipped raster with each planning polygon and calculates class area in km² and class fractions. It uses geodesic pixel-area weighting for the native WGS84 grid. Fractions use valid classified area as the denominator. Missing and unclassified pixels are not assigned to a class.

Example commands:

```powershell
heatadapt-download-worldcover --discovery data/raw/esa_worldcover_2021_tile_discovery.json --output-dir data/raw/esa_worldcover_2021_tiles

heatadapt-clip-worldcover --manifest data/raw/esa_worldcover_2021_tiles/worldcover_download_manifest.json --boundary data/processed/blantyre_city_2018_provisional.geojson --output data/processed/esa_worldcover_2021_blantyre_clip.tif

heatadapt-compile-worldcover --raster data/processed/esa_worldcover_2021_blantyre_clip.tif --raster-report data/processed/esa_worldcover_2021_blantyre_clip.tif.json --planning-areas data/processed/blantyre_city_2018_provisional_planning_areas.geojson --boundary data/processed/blantyre_city_2018_provisional.geojson --area-id-field ID_ --output data/processed/worldcover_planning_area_summary.json
```

The acquisition PowerShell workflow runs the same steps. Set `-WorldCoverAreaIdField` to the actual stable identifier field in the source planning-area GeoJSON. The default is `ID_`; confirm this field against the source before running the full workflow.

Tile files use the official ESA naming convention `ESA_WorldCover_10m_2021_v200_<TILE>_Map.tif`. The tile code is reconciled between the STAC item identifier and the URL before any request. Downloads require HTTPS and the official ESA S3 hostname, reject query-string credentials and off-host redirects, enforce a configurable byte ceiling and bounded timeout, validate the one-band EPSG:4326 categorical grid and all observed class codes, and record a local SHA-256 receipt. The downloader does not require Planetary Computer signing because the ESA AWS bucket is public. Source: [ESA WorldCover Product User Manual, tile naming and AWS access](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PUM_V2.0.pdf).

The mosaic step validates the manifest edition, provisional boundary checksum, safe tile filenames, tile checksums, CRS, band count, data type and compatible north-up grid before disk-backed mosaicking. The compiler records pixel counts, unclassified support and valid-pixel fractions alongside class areas. It verifies that class areas reconcile to valid classified area and that fractions reconcile to one. The API repeats these integrity checks and compares both the boundary GeoJSON and its metadata sidecar to the published report. The CSV export expands each planning area into one row per class, retains attribution and licence headers, and escapes spreadsheet formula-like area identifiers.

The API endpoint `GET /api/v1/worldcover-indicators` serves the class-area summary only after validating the product edition, all 11 legend codes, unique area identifiers, class-area values, class fractions, source hashes and active boundary checksum. Set `HEATADAPT_WORLDCOVER_INDICATORS_PATH` to override the default report path `data/processed/worldcover_planning_area_summary.json`. Missing reports return 503, stale boundary versions return 409 and malformed reports return 422.

The map exposes separate layers for all 11 WorldCover classes. Values are class shares of valid classified area. They are not current land-cover observations, tree-canopy measurements, building inventories, shade, temperature or cooling estimates. WorldCover 2021 v200 local accuracy has not been assessed in Blantyre. Do not describe the provisional planning polygons as NSO wards.
