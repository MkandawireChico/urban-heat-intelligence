# Phase 3 Prompt 7: GHSL cross-check evaluation

## Purpose

Evaluate the Global Human Settlement Layer (GHSL) as a secondary population and built-form cross-check for Blantyre. This prompt does not replace WorldPop 2024 or ESA WorldCover 2021 and does not authorize publication of new city-wide estimates.

## Official products assessed

### GHS-POP R2023A

- Provider: European Commission Joint Research Centre, Global Human Settlement Layer.
- Product identifier: `GHS_POP_GLOBE_R2023A`.
- DOI: `10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE`.
- Epochs: 1975 to 2030 in five-year intervals.
- Resolutions: 100 m and 1 km in World Mollweide; 3 and 30 arc-seconds in WGS84.
- Coordinate systems: ESRI:54009 and EPSG:4326.
- Count encoding: Float64; NoData -200. Confirm the selected layer's count/density variant before processing.
- Licence: CC BY 4.0.
- Official product page: https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php
- Public AWS registry: https://registry.opendata.aws/ghs-pop/
- Bucket: `s3://jrc-ghsl/ghs-pop`, region `eu-central-1`.

GHS-POP represents residential population per cell. Historical estimates through 2020 disaggregate CIESIN GPWv4.11 census or administrative-unit counts using GHSL built-up distribution, volume and residential classification. 2025 and 2030 are projections. The product is therefore a modelled comparison, not independent ground truth.

Recommended first comparison: E2020 at 100 m, after raster acquisition and grid validation. Compare spatial distribution and area aggregates with WorldPop 2024 only after documenting temporal mismatch, reprojection, resampling and AOI masking. Do not compare raw cell values across different grids.

### GHS-BUILT-S R2023A

- Provider: European Commission Joint Research Centre, Global Human Settlement Layer.
- Product identifier: `GHS_BUILT_S_GLOBE_R2023A`.
- DOI: `10.2905/9F06F36F-4B11-47EC-ABB0-4F8B7B1D72EA`.
- Epochs: 1975 to 2030 in five-year intervals for 100 m and 1 km products.
- Resolutions: 100 m and 1 km; 3 and 30 arc-seconds; 10 m for the 2018 anchor.
- Coordinate systems: ESRI:54009 and EPSG:4326.
- Units: square metres of built-up surface per cell.
- Encoding: UInt16 at 100 m, UInt32 at 1 km, Byte at 10 m in 2018. NoData values differ by resolution and must be read from the selected layer metadata.
- Licence: CC BY 4.0.
- Official product page: https://human-settlement.emergency.copernicus.eu/ghs_buS2023.php
- Public AWS registry: https://registry.opendata.aws/ghs-built-s/
- Bucket: `s3://jrc-ghsl/ghs-built-s`, region `eu-central-1`.

The 2018 10 m product is a Sentinel-2-supported anchor. The 100 m multitemporal estimates include spatial-temporal interpolation or extrapolation. E2020 at 100 m is a practical secondary built-form comparison with WorldCover 2021, but it is not a same-year observation.

Aggregate WorldCover class 50 to the GHSL grid and compare built-up area and spatial pattern. Do not equate WorldCover's categorical built-up class with GHSL's sub-pixel built-up surface area. Built-up surface is not imperviousness, building footprints, shade, heat exposure or a direct measure of urban heat.

## Reproducible evaluation

The workflow runs `scripts/evaluate_ghsl_cross_check.py`. It probes both official product pages, the public AWS registry entries and the public S3 bucket prefixes. It records HTTP status, response hashes, listing keys and pagination status in a JSON receipt.

The S3 listing is discovery evidence only. This prompt's evaluation does not download raster bytes, create a Blantyre clip, calculate zonal statistics or verify pixel-level metadata. A source object is not accepted merely because its key appears in a listing. The selected tile, exact layer identifier, CRS, transform, NoData, units, checksum and Blantyre coverage must be validated in a subsequent acquisition step before analytical use.

## Decisions

- Retain GHS-POP E2020 100 m as a candidate for secondary population-distribution sensitivity analysis.
- Retain GHS-BUILT-S E2020 100 m as a candidate for secondary built-form comparison.
- Do not add either product to the accepted source package yet.
- Do not replace WorldPop 2024 or WorldCover 2021.
- Do not publish new city-wide population or built-up estimates from this evaluation.

## Known limitations

- GHS-POP shares GPWv4.11 population totals and GHSL built-up inputs. Its estimates are not independent ground truth.
- WorldPop 2024 and GHS-POP E2020 have different temporal reference years and population modelling lineage.
- GHS-BUILT-S E2020 is not the same epoch as WorldCover 2021. Its 2018 10 m anchor is a separate observed epoch.
- Product resolution, grid alignment and units differ. Reprojection and aggregation choices affect comparison results.
- World Bank planning areas remain provisional analytical zones, not legally confirmed wards.
- No local reference sample or Blantyre-specific accuracy assessment is provided by the global products.

## Sources and citation

- JRC GHS-POP R2023A: https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php
- JRC GHS-BUILT-S R2023A: https://human-settlement.emergency.copernicus.eu/ghs_buS2023.php
- GHSL Data Package 2023: https://human-settlement.emergency.copernicus.eu/documents/GHSL_Data_Package_2023.pdf
- AWS Registry, GHS-POP: https://registry.opendata.aws/ghs-pop/
- AWS Registry, GHS-BUILT-S: https://registry.opendata.aws/ghs-built-s/

Suggested attribution: `© European Union, Copernicus, European Commission Joint Research Centre (JRC), Global Human Settlement Layer (GHSL); CC BY 4.0`. Include the relevant product citation and access date when a raster is acquired.


## Workflow verification results

The final GitHub Actions run completed successfully.

- Run: https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53034590817
- Tested commit: `91e8a5badc8aeb506ada28139d9168ce15b01353`
- Unit tests: 5 passed.
- Artifact: `phase3-prompt7-ghsl-cross-check`, ID `18356904717`.
- Artifact ZIP SHA256: `05b93eea614a1be8f936e57bf8ef1cc967a1531cc45f08042bc00d83a86a4449`.
- Artifact ZIP size: 3,643 bytes.
- Artifact expires: 2027-03-31.

The workflow's direct probes returned HTTP 200 for both product URLs, both AWS registry pages and both public S3 bucket listings. The product-page responses redirected to the European Commission temporary service-unavailability page. The product pages therefore were not treated as live metadata evidence in the workflow, despite the HTTP 200 status. The AWS registry pages explicitly confirmed CC BY 4.0.

The public bucket listings returned 48 GHS-POP objects and 49 GHS-BUILT-S objects, with no truncated listing. The E2020 100 m global objects were identified:

| Product | Exact object | Global object size |
|---|---|---:|
| GHS-POP E2020 100 m | `GHS_POP_E2020_GLOBE_R2023A_54009_100_V1_0.tif` | 5,588,564,329 bytes |
| GHS-BUILT-S E2020 100 m | `GHS_BUILT_S_E2020_GLOBE_R2023A_54009_100_V1_0.tif` | 2,056,653,521 bytes |

The corresponding global 3 arc-second objects are 12,047,498,632 bytes for GHS-POP and 3,260,298,708 bytes for GHS-BUILT-S. The S3 listing exposed global raster objects, not a Blantyre-specific object. The 100 m global objects total more than 7.6 GB. The workflow therefore recorded exact object identifiers and sizes but did not download multi-gigabyte global rasters into a validation job. The S3 ETags are recorded as object metadata only; they are not represented as SHA256 checksums.

This establishes that the public object stores are reachable and that the E2020 products exist. It does not establish pixel-level validity, local coverage, raster metadata or a Blantyre population/built-up estimate. The official JRC product pages were temporarily unavailable during the run. Raster acquisition, clipping, checksum verification and analytical comparison remain open.
