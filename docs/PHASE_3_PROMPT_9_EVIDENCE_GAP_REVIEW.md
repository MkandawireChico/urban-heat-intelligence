# Phase 3 Prompt 9: remaining evidence gap review

## Purpose

Review the remaining evidence gaps after Prompts 1–8. Evaluate only sources with a distinct analytical purpose. A catalogue record or successful download is not sufficient for source acceptance.

## Baseline evidence

- Population: WorldPop 2024 constrained population counts, 100 m. This supports population distribution, not age, health, income, disability or household vulnerability.
- Thermal: Landsat 8/9 Collection 2 Level-2 ST has inadequate valid-pixel coverage for city-wide analysis. Prompt 2 found a 2.846% union of QA-valid pixels for WRS path/row 167/071 across 278 scenes and no pixels valid in every scene.
- Vegetation: WorldCover 2021 and Sentinel-2 NDVI are available. Two Sentinel-2 dates have strong city AOI coverage; November scenes have poor coverage. These sources do not measure canopy height, shade or street-tree condition.
- Built environment: OSM building footprints and roads are available, but building-height, roof-material and street-canyon completeness are unknown.
- Land cover: WorldCover 2021 is a categorical reference. No local accuracy assessment exists.
- Meteorology: ERA5-Land is a regional candidate only. No Blantyre values or station validation have been completed.
- Health vulnerability: No approved heat-health, age-specific or household exposure dataset is available.
- Terrain: No accepted elevation raster or terrain derivatives are present in the project source inventory.

## Evidence-gap decisions

| Domain | Existing evidence | Remaining gap | Decision |
|---|---|---|---|
| Population distribution | WorldPop 2024 | Age and socio-economic vulnerability | Do not infer vulnerability from counts; seek public, governed census indicators |
| Vegetation | WorldCover, Sentinel-2 NDVI, OSM | Canopy height, shade, street trees | No new source accepted without validated canopy or local inventory |
| Urban form | OSM footprints and roads | Building height, roof materials, canyon geometry | No building-height source verified |
| Terrain | None | Elevation, slope and aspect | Copernicus DEM GLO-30 is a justified candidate; exact Malawi tile must be checked |
| Meteorology | ERA5-Land candidate | Local station observations | Keep ERA5-Land regional only; seek station metadata and reuse terms |
| Thermal | Sparse Landsat ST | Consistent city-wide LST observations | Investigate ECOSTRESS V003 as opportunistic snapshots, not a time series substitute |
| Health vulnerability | Population counts and OSM healthcare points | Health outcomes and population vulnerability | No risk scoring until suitable, governed data are found |

## Candidate 1: Copernicus DEM GLO-30 Public

- Provider: Copernicus / DLR / Airbus, distributed through the public AWS bucket maintained by Sinergise.
- Product: Copernicus DEM GLO-30 Public.
- DOI: https://doi.org/10.5270/ESA-c5d3d65
- Resolution: 1 arc-second, approximately 30 m.
- Format: Cloud Optimized GeoTIFF.
- Public bucket: `s3://copernicus-dem-30m`.
- Licence: Free public use under the Copernicus DEM GLO-30 Public licence. Preserve the required attribution and conditions.
- Official product page: https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM
- AWS registry: https://registry.opendata.aws/copernicus-dem/

The product is a Digital Surface Model. It includes buildings and vegetation. It is not a bare-earth Digital Terrain Model. The public GLO-30 collection has incomplete global tile release. Global coverage claims do not guarantee a public Malawi tile. The city bounding box spans four 1° tiles: S16/E034, S16/E035, S15/E034 and S15/E035. The workflow checks the public tile index and sends HEAD requests to all four GLO-30 and GLO-90 object paths. The exact source layers, vertical datum and edge coverage still require review before acquisition. GLO-90 is the fallback if GLO-30 is unavailable. Do not substitute the MASDAP colour-relief layer for numerical elevation.

Terrain is a distinct, justified evidence gap. Elevation and slope provide physical context. They do not directly measure urban heat, shade or personal exposure.

## Candidate 2: NASA ECOSTRESS tiled LST&E V003

- Product: ECO_L2T_LSTE Version 3.
- DOI: https://doi.org/10.5067/ECOSTRESS/ECO_L2T_LSTE.003
- Spatial resolution: 70 m.
- Format: Cloud Optimized GeoTIFF, separate COG variables.
- Provider: NASA/JPL ECOSTRESS; LP DAAC distribution.
- Catalogue: https://data.nasa.gov/dataset/ecostress-tiled-land-surface-temperature-and-emissivity-instantaneous-l2-global-70-m-v003
- NASA CMR discovery query uses Blantyre bounding box 34.80,-16.00,35.20,-15.50 and collection ECO_L2T_LSTE version 003.

ECOSTRESS is a justified thermal candidate because Landsat ST does not provide adequate city-wide valid coverage. The product is instantaneous LST and emissivity, not air temperature or personal exposure. Actual orbital sampling, cloud and quality masks, ISS field-of-view obstruction, and historical acquisition gaps affect suitability. Catalogue granules are only a discovery result. Every granule requires exact AOI intersection, QC review, valid-pixel coverage and observation-time analysis.

## Sources not added

- GHSL population and built-up products remain secondary candidates. No Blantyre raster was acquired in Prompt 7. Existing WorldPop and WorldCover already provide primary population and land-cover evidence.
- ERA5-Land remains a regional meteorological candidate. No time series was downloaded in Prompt 8.
- MASDAP candidates remain unaccepted because the reviewed records lacked specified licences and/or sufficient provenance, and runner access failed.
- No local canopy-height, building-height, station-observation, heat-health or household-vulnerability dataset was verified.

## Workflow and reproducibility

The workflow runs `scripts/review_evidence_gaps.py`, executes unit tests and probes official Copernicus, AWS, NASA catalogue and NASA CMR endpoints. It checks the Copernicus GLO-30 tile index and HEAD status for four required GLO-30 and four fallback GLO-90 tile objects. The JSON artifact records HTTP status, final URL, response size and SHA256. For the NASA CMR response, it records total hits and a limited sample of granule identifiers and metadata.

A CMR bounding-box hit is not proof of valid pixels inside the city boundary. No DEM or ECOSTRESS raster is downloaded in this prompt. No terrain derivatives, thermal statistics, local station comparison or vulnerability model is produced.

## Decision

- No new source is accepted in Prompt 9.
- Retain Copernicus DEM GLO-30 and ECOSTRESS V003 as candidates pending exact tile/granule and pixel-level validation.
- Preserve WorldPop, WorldCover, Sentinel-2 and OSM as existing evidence sources.
- Keep Landsat city-wide LST, neighbourhood air temperature, personal exposure and clinical risk claims unauthorised.
- Prompt 10 must checksum and register every source actually accepted. Candidate sources without acquired and validated bytes must remain explicitly outside the accepted package.
