# Phase 3, Prompt 1: WorldPop 2024 source verification

Review date: 31 December 2026  
Working branch: `phase3/prompt-1-worldpop-verification`

## Analytical purpose

Use the 2024 constrained population-count raster as population context for Blantyre urban heat exposure screening and as an input to population-weighted summaries only after the source bytes and spatial alignment pass verification. Values represent estimated people per source grid cell, not population density per square kilometre.

## Source identity

- Provider: WorldPop, University of Southampton.
- Product: Malawi constrained population counts, 2024, 3 arc-second (nominally 100 m at the equator), R2025A v1.
- File: `mwi_pop_2024_CN_100m_R2025A_v1.tif`.
- DOI: [10.5258/SOTON/WP00839](https://doi.org/10.5258/SOTON/WP00839).
- Licence: CC BY 4.0. Retain attribution and licence notice with every redistributed copy.
- STAC item: `https://api.stac.worldpop.org/collections/MWI/items/mwi_pop_2024_CN_100m_R2025A_v1`.
- Expected SHA-256 inherited from Phase 2: `44a4f8a9ead22000bcfdf0df81861194cffe55757a02c1ebc5289f572bc06b88`.

WorldPop describes the R2025A v1 release as alpha. Preserve this release qualification in project metadata and downstream reporting.

## Acquisition and verification

Run `scripts/acquire_worldpop_2024.py` in the Phase 3 Prompt 1 workflow. The script resolves the downloadable GeoTIFF from the STAC item, downloads the source bytes, computes SHA-256, and inspects the raster using Rasterio.

Acceptance requires:
1. STAC item and HTTPS GeoTIFF asset resolve successfully.
2. Downloaded file hash exactly matches the Phase 2 expected hash.
3. Single-band raster is readable, uses EPSG:4326 and a 3 arc-second grid.
4. Valid cells exist and contain no negative population counts.
5. Full raster metadata, source URL, file size, hash and summary statistics are written to the acquisition JSON.
6. Source raster and report are retained together as a workflow artifact.

A checksum mismatch is a hard failure. Do not silently replace the expected hash. Investigate release/version changes, asset identity and prior file provenance first.

## Analytical controls

- Keep the source raster in its native grid for preservation.
- Do not bilinearly interpolate population counts.
- For the frozen EPSG:32736 100 m analysis grid, use conservative area-weighted remapping and verify conservation of total population over the shared valid footprint.
- Preserve NoData and report valid coverage.
- Do not join NSO 23-ward population totals to the 26 World Bank provisional planning areas.
- Do not interpret the source as an official census count or as a measure of individual heat exposure.

## Current delivery status

The source binary is not committed to Git. The workflow artifact is the acquisition handover. Until the workflow passes and the artifact is retained, the product remains pending binary verification. The prior hash is a verification target, not proof that the file is currently present.

## References

- [WorldPop dataset record](https://hub.worldpop.org/geodata/summary?id=74255)
- [WorldPop licence FAQ](https://www.worldpop.org/faq/)
- [WorldPop STAC item](https://stac.worldpop.org/collections/MWI/items/mwi_pop_2024_CN_100m_R2025A_v1)
- DOI: [10.5258/SOTON/WP00839](https://doi.org/10.5258/SOTON/WP00839)
