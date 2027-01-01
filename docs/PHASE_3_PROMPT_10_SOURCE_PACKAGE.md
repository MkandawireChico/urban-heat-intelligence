# Phase 3 Prompt 10: Blantyre source package and checksum verification

## Purpose

Assemble the accepted Phase 3 source inputs into one reproducible package. Reacquire source assets where the prior artifacts did not contain the original files. Validate source bytes, raster structures, spatial lineage, licence and attribution records. Preserve the distinctions between accepted sources, held products and candidates.

This workflow does not deploy the application or merge branches.

## Package scope

The package contains five accepted source groups:

1. WorldPop 2024 Malawi constrained population-count raster (R2025A v1, alpha).
2. Four Copernicus Sentinel-2 L2A scenes, including B04, B08 and SCL source assets, plus reproducible NDVI products and Blantyre AOI clips.
3. ESA WorldCover 2021 v200 source tile, Blantyre clip and 26-planning-area summary.
4. A newly acquired OpenStreetMap contextual extract, clipped to the provisional Blantyre boundary, with snapshot timestamp, sidecar and ODbL attribution.
5. Four Copernicus DEM GLO-30 tiles covering the Blantyre boundary extent.

The package also includes the provisional World Bank boundary, its metadata sidecar, the 26 planning polygons, provenance receipts from Prompts 1–9, and a per-file SHA-256 manifest.

## Acquisition and verification

- WorldPop is reacquired from the WorldPop STAC item. The source SHA-256 is pinned to 44a4f8a9ead22000bcfdf0df81861194cffe55757a02c1ebc5289f572bc06b88. Raster CRS, dimensions, band count, data type, resolution and valid population values are checked.
- Sentinel-2 scenes are resolved by exact item IDs. B04, B08 and SCL assets are downloaded and their SHA-256 values compared with Prompt 3. NDVI is recomputed using the existing reflectance scaling and SCL mask. Full-scene statistics, Blantyre AOI valid-pixel fractions and 26-area lineage are rechecked. Raw source assets are retained in the package. The earlier container-level TIFF hash differences are not misrepresented as byte-identical output reproduction.
- WorldCover is reacquired from the ESA public bucket. The source tile checksum is pinned to 10c42fbe66adeed913f2649ad0414e1f70382df46df616c5b7f89b98e5bca819. The clipped raster and planning-area summary are rebuilt using the existing native-grid method.
- OSM is reacquired in 16 Overpass batches. The package records the returned OSM base timestamp. Every feature is checked for unique node/way identity, valid non-empty geometry, intersection with the provisional boundary, category counts and attribution. The live snapshot is a new acquisition; its checksum is generated from the acquired bytes and recorded in the package manifest. It is not claimed to reproduce the earlier Prompt 5 snapshot hash.
- Copernicus DEM GLO-30 tiles are downloaded from the public object store. Each tile must match its Prompt 9 SHA-256 and pass CRS, dimensions, band, data-type and valid-pixel checks.

The workflow creates a ZIP package, a machine-readable manifest, a SHA256SUMS file and a concise acquisition receipt. The ZIP and receipt are uploaded as a GitHub Actions artifact with 90-day retention. The manifest and source URLs remain in the repository for future reacquisition.

## Accepted source licences and attribution

- WorldPop: CC BY 4.0. Cite WorldPop and DOI 10.5258/SOTON/WP00839. The R2025A v1 release is alpha.
- Sentinel-2: Copernicus Sentinel data terms. Retain “Contains modified Copernicus Sentinel data 2025”. Confirm redistribution terms before publishing source imagery outside the project.
- WorldCover: CC BY 4.0. Retain “© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium”. DOI 10.5281/zenodo.7254221.
- OSM: Open Database License (ODbL). Retain “© OpenStreetMap contributors”. Review database-rights and share-alike obligations before redistribution.
- Copernicus DEM GLO-30: Copernicus DEM GLO-30 Public licence. Retain “© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.” DOI 10.5270/ESA-c5d3d65.
- Boundary: World Bank Malawi City Extents 2018, CC BY 4.0. The boundary remains provisional.

## Explicit exclusions and scientific limits

- Landsat 8/9 Level-2 surface temperature remains held. Sparse QA-valid coverage does not support a city-wide LST product.
- ECOSTRESS remains a candidate. No authenticated raster download or pixel-level validation was completed.
- GHSL remains a candidate. No Blantyre raster was acquired.
- ERA5-Land remains a regional context candidate. No Blantyre time series or station validation was completed.
- MASDAP candidates remain unaccepted due licence, provenance or access gaps.
- No building-height, canopy-height, household vulnerability, heat-health or local station dataset is accepted.
- The Copernicus DEM is a DSM, not a bare-earth DTM. This prompt does not produce city-polygon clipping, analysis-grid alignment, slope/aspect derivatives or terrain-based heat claims.
- The 26 World Bank polygons are provisional planning areas. They are not confirmed legal wards and are not crosswalked to the separate 23 NSO 2018 wards.
- Population counts, NDVI, land cover, OSM context and elevation do not independently establish heat exposure, health risk, intervention suitability or cooling outcomes.
- Landsat LST is not air temperature, indoor temperature, personal exposure or clinical risk.

## Reproduction

Run the GitHub Actions workflow at .github/workflows/phase3-prompt10-source-package.yml.

The workflow runs deterministic QA tests, reacquires the accepted sources, assembles the package and uploads phase3-prompt10-blantyre-source-package.

The package is not committed as large binary files to Git. The acquisition receipts, source identifiers, licence records, pinned hashes and package manifest are committed as text. The uploaded ZIP is a convenience archive with a finite 90-day retention period; long-term reproducibility depends on the source URLs and pinned source checksums recorded in the manifest.


## Execution status at 2027-01-01

The first GitHub Actions run (ID 53095279551) installed dependencies successfully and ran the QA suite. Twenty-eight tests passed and one new Prompt 10 test failed because its assertion expected the literal word "citywide" inside the manifest-building function. The package logic itself was not reached. The assertion was corrected in commit c382a4c55746d40b0aa120ec7b346c2c478857a5. The branch has not produced a subsequent successful workflow run, so no final package archive or package-level checksum receipt is claimed.

The source inventory and known checksums are consolidated in data/reference/phase3_prompt10_source_package_manifest.json. The current provenance registry was reconciled through Prompt 9 in data/source_provenance_current.json.

Outstanding acceptance gates:

- Run the corrected workflow and require all tests and source acquisition steps to pass.
- Reacquire the OSM source because the Prompt 5 verification artifact did not include its raw GeoJSON payload.
- Verify that the final package contains the Sentinel-2 source assets as well as the NDVI outputs.
- Inspect the final ZIP, verify its SHA-256 against the GitHub artifact, and commit the resulting package receipt.

Until these gates pass, Prompt 10 is implementation-complete but package-verification-pending. No merge or deployment has occurred.
