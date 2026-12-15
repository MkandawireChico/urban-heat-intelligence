# Blantyre public-data acquisition decision

## Decision and analytical scope

The World Bank 2018 Blantyre city extent is accepted as a provisional study mask for city-wide screening only. It is the dissolved union of 26 source polygons and is not confirmed as a current legally authoritative boundary.

The 26 source polygons are not reconciled to the 23 NSO 2018 census wards. Do not join NSO ward population to the source polygons, publish ward-level population-weighted LST, or describe the 26 polygons as current administrative wards.

No Blantyre City Council data request is required for this public-data workflow.

## WorldPop population surface

Use WorldPop Global2 R2025A, constrained population counts, 2025 reference year, 100 m resolution, clipped to the single dissolved city geometry.

- Provider: WorldPop, University of Southampton.
- Dataset: Estimates of 2015–2030 total number of people per grid square, R2025A v1.
- DOI: https://doi.org/10.5258/SOTON/WP00839
- Dataset page: https://hub.worldpop.org/geodata/summary?id=74255
- Licence: CC BY 4.0.
- API documentation: https://api.worldpop.org/v3/documentation
- Raster endpoint: POST https://api.worldpop.org/v3/raster
- Request body: GeoJSON Polygon or MultiPolygon in EPSG:4326, year 2025, resolution 100m, layer population.
- Output: Float32 GeoTIFF in EPSG:4326, people per cell. The API documents -99999 as NoData and 0 as a cell with no modelled residents.

The API returns a GeoTIFF of modelled people per cell. The response headers include the total population and area. Retain the raster and JSON sidecar with the boundary checksum, request parameters, retrieval timestamp, response metadata and raster SHA-256.

WorldPop R2025A is an alpha release and may change. The 100 m grid is a modelled spatial allocation, not 100 m observational accuracy. It is not a census count or a direct measure of heat exposure. Do not convert NoData (-99999) to zero.

Use the city-clipped raster for city-wide distribution and coverage summaries. Do not use the raster to manufacture population totals for the 26 polygons as a substitute for the unreconciled NSO wards.

## Landsat surface-temperature discovery

Use Landsat Collection 2 Level-2 Surface Temperature, collection `landsat-c2-l2`, through the Microsoft Planetary Computer STAC endpoint configured in the project.

Primary candidate season: 1 September to 31 October for each year 2022–2026. This is a late dry-season screening window. Search each year separately so acquisition counts and missing years remain visible. Start with a scene cloud-cover filter of 20 percent, then review the actual footprint, dates, platform, processing level, assets and pixel-level QA. Scene cloud cover does not measure valid pixels within the city boundary.

Prefer Landsat 8 and Landsat 9 scenes with the same Collection 2 Level-2 processing. Record platform and acquisition date. Keep both platforms only after checking comparability; otherwise report platform-specific results or restrict the comparison to one platform. Do not silently pool scenes with different sensor characteristics.

For each candidate scene, preserve:
- STAC item ID, collection, acquisition timestamp and platform.
- Scene cloud-cover metadata, footprint, EPSG code and processing level.
- Availability of `lwir11`, `qa_pixel`, `qa_radsat` and the surface-temperature uncertainty asset `qa`.
- Selected/rejected decision and reason.
- Downloaded asset checksums and source URLs without temporary signed query strings.

For Landsat Collection 2 Level-2 surface temperature, convert the stored digital number to Kelvin using:

`ST_K = DN * 0.00341802 + 149.0`

Convert Kelvin to Celsius only for presentation: `ST_C = ST_K - 273.15`. Apply fill-value handling and pixel QA before any summary. Review the surface-temperature uncertainty band and document the selected threshold. Surface temperature is not near-surface air temperature, indoor temperature, personal exposure or a health outcome.

USGS references:
- https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature
- https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products
- https://doi.org/10.5066/P9OGBGM6

Planetary Computer reference:
- https://planetarycomputer.microsoft.com/docs/quickstarts/reading-stac-r/

## Processing order

1. Extract `processed/blantyre_city_2018.geojson` from the uploaded `blantyre_boundary_package.zip` into `data/processed/blantyre_city_2018.geojson`; use this single-feature GeoJSON as the study mask and retain its source checksum.
2. Acquire the WorldPop 2025 100 m clipped GeoTIFF and sidecar.
3. Discover Landsat scenes separately for each September–October period from 2022 to 2026.
4. Review candidate scene metadata and pixel-QA asset availability before selecting scenes.
5. Download only selected scenes and preserve source metadata and checksums.
6. Apply Collection 2 scale factors, fill-value handling, QA masks and uncertainty review.
7. Create a documented projected analysis grid. Aggregate population by sum and LST by valid-pixel mean; keep a valid-observation support fraction.
8. Run the existing analysis-readiness assessment before calculating any population-weighted LST.
9. Publish city-wide screening results with temporal coverage, missingness, uncertainty and source-vintage caveats.

## Current acquisition status

- World Bank boundary archive: received and structurally inspected. The supplied package contains the single dissolved city geometry at `processed/blantyre_city_2018.geojson`.
- WorldPop 2025 100 m raster: source and API method identified; raster not yet acquired.
- Landsat candidate scenes: collection, endpoint and candidate season identified; discovery queries have not yet completed.
- Landsat imagery: not downloaded or processed.
- Heat/population analytical results: none are claimed.

The ChatGPT execution environment used for this work does not have outbound access to the WorldPop API or Planetary Computer STAC service. The repository now includes a Windows PowerShell acquisition runner for a network-enabled project environment. It extracts the supplied boundary, checks its checksum, requests the population raster, and writes separate Landsat discovery records for 2022–2026. It does not automatically select or download Landsat scenes.

## Reproducible acquisition on Windows

From the repository root, install the geospatial extra:

```powershell
python -m pip install -e ".[geo]"
```

Run the acquisition script with the ZIP package supplied in this conversation:

```powershell
.\scripts\acquire_blantyre_public_data.ps1 -BoundaryPackage "C:\path\to\blantyre_boundary_package.zip" -RepositoryRoot .
```

The script writes:
- `data/processed/blantyre_city_2018.geojson`
- `data/raw/worldpop_blantyre_2025_100m.tif`
- `data/raw/worldpop_blantyre_2025_100m.tif.json`
- `data/raw/landsat_scene_discovery_2022.json` through `landsat_scene_discovery_2026.json`

It stops if an existing boundary differs from the supplied package or if any acquisition command fails. It does not overwrite existing outputs unless `-Force` is supplied. Review the five Landsat discovery files before selecting any scene for download.
