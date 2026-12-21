# WorldPop Malawi 2024 population raster acquisition

## Selected product

- Provider: WorldPop, University of Southampton.
- Product: Malawi constrained population counts, 2024.
- Release/version: Global2 R2025A v1 (alpha).
- Resolution: 3 arc-seconds, approximately 100 m at the equator.
- CRS: EPSG:4326.
- Units: estimated people per grid cell.
- DOI: 10.5258/SOTON/WP00839.
- Licence: CC BY 4.0.
- Catalogue record: https://hub.worldpop.org/geodata/summary?id=74254
- Direct GeoTIFF: https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2024/MWI/v1/100m/constrained/mwi_pop_2024_CN_100m_R2025A_v1.tif

The WorldPop catalogue lists the file at approximately 27.73 MB. The R2025A product is explicitly marked alpha. Preserve the release/version in every derivative and report.

## Acquisition status

Source metadata and the direct 100 m download path were verified against the WorldPop Hub on 21 December 2026. The binary download did not complete in the current execution environment because DNS resolution for data.worldpop.org failed. Therefore:

- The GeoTIFF is not present in this repository.
- No file checksum or raster statistics are claimed.
- The dataset status is source-verified, download-pending.
- Do not describe the raster as acquired or validated yet.

## Local acquisition

From the repository root, install the geospatial dependencies and run:

```powershell
python -m pip install -e ".[geo]"
python scripts/acquire_worldpop_malawi_2024.py
```

The script writes the source GeoTIFF and JSON sidecar to `data/raw/worldpop/`. It does not commit the binary file to Git. The sidecar records the retrieval timestamp, file size, SHA-256, source citation, release, CRS, dimensions, bounds, pixel size, NoData value, data type and basic value checks.

The script checks:
- TIFF signature and readable raster structure.
- One population band.
- EPSG:4326.
- 3 arc-second grid spacing.
- Full coverage of the provisional World Bank Blantyre bounding box.
- Non-empty, non-negative unmasked population values.

A passing script run establishes file integrity and technical coverage only. It does not validate population accuracy or boundary authority.

## Blantyre boundary limitation

The coverage check uses the provisional World Bank 2018 Blantyre extent, whose 26 polygons have passed structural geometry checks. That extent is not confirmed as the current legal or planning boundary. It is not reconciled with the 23 NSO 2018 census wards. The raster must not be joined to census ward totals or reported as ward-level population until an authoritative boundary and reviewed crosswalk are available.

## Interpretation and citation

WorldPop cells are modelled estimates, not census counts, household registers or real-time population. Do not treat fine-scale differences as exact. Check the release statement and uncertainty documentation before policy-facing interpretation.

Recommended citation:

Bondarenko, M., Priyatikanto, R., Tejedor-Garavito, N., Zhang, W., McKeen, T., Cunningham, A., Woods, T., Hilton, J., Cihan, D., Nosatiuk, B., Brinkhoff, T., Tatem, A., & Sorichetta, A. (2025). *Constrained estimates of 2015–2030 total number of people per grid square at a resolution of 3 arc-seconds (approximately 100 m), R2025A version v1*. WorldPop, University of Southampton. https://doi.org/10.5258/SOTON/WP00839

Licence: https://creativecommons.org/licenses/by/4.0/


## Browser-assisted acquisition fallback

The WorldPop Hub record was re-opened on 21 December 2026. It confirms the 2024 constrained population-count GeoTIFF, 3-arc-second grid, WGS84, R2025A v1 alpha status, DOI 10.5258/SOTON/WP00839, CC BY 4.0 and a listed file size of 27.73 MB. The Hub's download link resolves to the direct GeoTIFF URL above. The web retrieval environment could not fetch the binary from data.worldpop.org, so no raster checksum or raster statistics are available yet.

If direct download from the command line fails but the Hub works in a browser:

1. Open https://hub.worldpop.org/geodata/summary?id=74254.
2. Select "Download Entire Dataset / 27.73 MB" and save the GeoTIFF without renaming its source filename.
3. From the repository root, run:

```powershell
python scripts/acquire_worldpop_malawi_2024.py --input-file "C:\\path\\to\\mwi_pop_2024_CN_100m_R2025A_v1.tif"
```

The script now supports both direct HTTP acquisition and local-file validation. It streams direct downloads with up to three attempts, validates raster blocks without loading the full Malawi raster into memory, checks the TIFF signature, band count, CRS, 3-arc-second grid, provisional Blantyre bounding-box coverage and non-negative valid population values, then writes the file and a SHA-256 metadata sidecar to the selected output path. A local-file run records the acquisition method as manual Hub download followed by local validation.

A successful local validation is still required before changing the dataset status from download-pending. Do not commit the full raster to Git. Preserve the GeoTIFF and JSON sidecar in the local data directory and provide the sidecar or validation output for provenance review.

Source record: https://hub.worldpop.org/geodata/summary?id=74254
