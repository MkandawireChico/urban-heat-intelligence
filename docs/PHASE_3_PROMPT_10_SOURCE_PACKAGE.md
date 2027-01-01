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

The successful package build is GitHub Actions run 53095662865 on commit 0d4ddd1d3dc4cf0a0df9e8671bbcfc2e522e2aa1.

- Workflow conclusion: success.
- All package acquisition and verification steps completed.
- Five accepted source groups were assembled.
- Four Sentinel-2 scenes were retained with their B04, B08 and SCL assets and NDVI products.
- Four Copernicus DEM GLO-30 tiles were retained.
- The new OSM snapshot contains 198,547 valid features. Its base timestamp is 2027-01-01T05:41:48Z.
- Package manifest records 53 source files and 1,888,377,137 source bytes.
- Package ZIP size: 1,692,381,292 bytes.
- Package ZIP SHA-256: 238b28fd82b78b377899224ad252c6e29feefe638f557033bf9accd74927324c.
- GitHub Actions artifact ID: 18384552674.
- GitHub artifact ZIP size: 1,692,557,367 bytes.
- GitHub artifact ZIP digest: ddc79c47ed836c0888744d118f7f52596ea79718b5a1f61f6861fb8b16f4fb33.
- Artifact expiry: 2027-04-01T05:39:05Z.

The GitHub Actions job log confirms the package ZIP checksum and successful artifact upload. The connector download attempt failed, so an independent post-download inspection is not claimed. A separate verification workflow and script have been added to download the exact completed artifact, test ZIP integrity, compare the package checksum, and verify every source file against the embedded manifest and SHA256SUMS. That independent workflow must complete successfully before post-download integrity is marked verified.

The package is not committed as large binary files. The archive remains available through the GitHub Actions artifact until its expiry. No merge or deployment has occurred.
