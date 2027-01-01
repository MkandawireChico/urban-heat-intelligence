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

The product is a Digital Surface Model. It includes buildings and vegetation. It is not a bare-earth Digital Terrain Model. The public GLO-30 collection has incomplete global tile release. Global coverage claims do not guarantee a public Malawi tile. The city bounding box spans four 1° tiles: S16/E034, S16/E035, S15/E034 and S15/E035. The workflow checks the public tile index and sends HEAD requests to all four GLO-30 and GLO-90 object paths. The four required GLO-30 tiles were downloaded and passed metadata validation. The Copernicus product specification identifies EGM2008 vertical datum (EPSG:3855) and metres. The raster files do not themselves expose a vertical CRS in their horizontal GeoTIFF CRS field. Exact city-polygon clipping, pixel-centre coverage, seam handling and terrain derivatives remain for the next processing stage. GLO-90 is the fallback if GLO-30 is unavailable. Do not substitute the MASDAP colour-relief layer for numerical elevation.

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

- Accept Copernicus DEM GLO-30 Public as a source after downloading and validating all four required Blantyre-area tiles.
- Retain ECOSTRESS V003 as a candidate. Ten CMR granule records were returned, but no ECOSTRESS source bytes were acquired and no pixel-level coverage was validated.
- Preserve WorldPop, WorldCover, Sentinel-2 and OSM as existing evidence sources.
- Keep Landsat city-wide LST, neighbourhood air temperature, personal exposure and clinical risk claims unauthorised.
- Prompt 10 must checksum and register every source actually accepted. Candidate sources without acquired and validated bytes must remain explicitly outside the accepted package.


## Verified acquisition and workflow results

The final GitHub Actions run completed successfully.

- Run: https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53092912113
- Tested commit: `0fde3c468ce569e3d9f8badeaf7ad40602d0eb8f`.
- Unit tests: 8 passed.
- Workflow steps: all completed successfully.
- Artifact: `phase3-prompt9-evidence-gap-review`, ID `18383400481`.
- Artifact size: 152,504,017 bytes.
- Artifact SHA256: `8472345b428aaa921711d7ed5e6c0d477d7359f7b62d632d9d24c0f0d9eacad7`.
- Artifact expires: 2027-04-01.
- Artifact was downloaded and inspected. Its local SHA256 matches the GitHub artifact digest.

### Copernicus DEM GLO-30 acquisition

The public tile index and all four GLO-30 object HEAD checks returned HTTP 200. The four GLO-90 fallback object checks also returned HTTP 200.

Four GLO-30 Cloud Optimized GeoTIFFs were downloaded. Each is 3,600 × 3,600 pixels, one Float32 band, EPSG:4326, with 12,960,000 valid raster pixels and no declared NoData value. Total source bytes: 152,611,416. Total raster pixels: 51,840,000.

| Tile | Bytes | SHA256 |
|---|---:|---|
| S16/E034 | 43,104,677 | `52e02aac261100a51e052a9e37b49dfdd00a1ac47caab85e2c76fc69a81c08ae` |
| S16/E035 | 35,967,629 | `639ad27dd4207d1137d323178afd9e10b1dc9535c19db41e68fadc0c836332ca` |
| S15/E034 | 37,132,945 | `cbc269218f8f92ea82104d9c1a0cc178a6355e2052b3ac23726e30daff4f5142` |
| S15/E035 | 36,406,165 | `0b44a841ce228f71a01756f6d3a8ecf7c9067baf37e5f934d2e0c0e15cc88f21` |

The four files and JSON acquisition receipt are stored in the GitHub Actions artifact. Prompt 10 must add these exact files and hashes to the durable source manifest, verify the artifact-to-source hashes, and complete city-boundary clipping and grid alignment. No city-wide terrain statistic is claimed in Prompt 9.

### ECOSTRESS discovery result

NASA CMR returned 10 granule records on the first page for the Blantyre bounding-box query. The sampled records include observations on 8, 15 and 19 December 2026. The total hit count was not available in the returned response headers. The CMR query bounding box extends beyond the official city polygon. No ECOSTRESS data files were downloaded because the returned LP DAAC data links use protected storage. ECOSTRESS remains unaccepted.

### Other evidence gaps

No validated building-height, canopy-height, local weather-station, heat-health or household-vulnerability source was added. WorldPop population counts are not a social vulnerability dataset. NDVI and WorldCover do not measure shade or canopy height. OSM building footprints do not provide complete building morphology.
