# Phase 3, Prompt 3: Sentinel-2 source and NDVI verification

Review date: 31 December 2026  
Working branch: `phase3/prompt-3-sentinel2-ndvi-verification`

## Objective

Reacquire the four Sentinel-2 Level-2A source scenes previously used for Blantyre NDVI, verify B04/B08/SCL source bytes against the recorded SHA-256 values, reproduce the NDVI processing outputs, and independently review valid support inside the study boundary and 26 provisional planning areas.

## Source and processing contract

- Provider: Copernicus Sentinel-2.
- Collection: `sentinel-2-l2a`.
- Catalogue and asset distribution: Microsoft Planetary Computer STAC/COG.
- Required assets: B04 red reflectance, B08 near-infrared reflectance, SCL scene classification.
- B04/B08: native 10 m.
- SCL: native 20 m, aligned to the B04/B08 grid by nearest-neighbour resampling.
- NDVI: `(B08 - B04) / (B08 + B04)`.
- SCL excluded classes: 0, 1, 2, 3, 7, 8, 9, 10, 11.
- Retain valid NoData and never coerce missing pixels to zero.
- Attribution: Contains modified Copernicus Sentinel data 2025. Copernicus Sentinel data terms apply; check redistribution terms before publishing source imagery.

The boundary is the dissolved World Bank 2018 Blantyre geometry. Its checksum is `b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73`. It is provisional, not a confirmed current legal or planning boundary. Its 26 source polygons are not the separate 23 NSO 2018 wards.

## Previously recorded scenes

| Date | Platform | Scene cloud | Full-scene valid NDVI fraction | Existing status |
|---|---|---:|---:|---|
| 2025-09-04 | Sentinel-2C | 0.00% | 49.12% | Candidate |
| 2025-10-16 | Sentinel-2A | 0.008% | 50.01% | Candidate |
| 2025-11-02 | Sentinel-2A | 2.79% | 77.22% | Hold: incomplete city support |
| 2025-11-28 | Sentinel-2B | 29.65% | 29.69% | Hold: expanded high-cloud search |

The full-scene valid fraction is calculated over the whole source raster. It is not a Blantyre AOI coverage measure.

## Existing planning-area support findings

The four previous planning-area summaries contain 26 unique polygons each. Their valid-pixel fractions expose major differences that full-scene statistics hide:

| Date | Minimum area valid fraction | Median | Areas with zero valid pixels | Areas below 50% |
|---|---:|---:|---:|---:|
| 2025-09-04 | 93.19% | 99.83% | 0 | 0 |
| 2025-10-16 | 99.71% | 100% | 0 | 0 |
| 2025-11-02 | 0% | 0% | 18 | 22 |
| 2025-11-28 | 0% | 18.56% | 2 | 24 |

The 2025-11-02 raster has 77.22% valid pixels across its full tile, yet 18 of 26 Blantyre planning areas have no valid NDVI pixels. This is a decisive warning against using scene-wide validity as a proxy for study-area coverage. The 2025-11-28 scene has 29.65% scene cloud and poor valid support across most planning areas.

September and October are the only current candidates with high valid support across all 26 provisional planning areas. Two dates do not establish a seasonal baseline or trend. Their dates are separated by 42 days and may represent different crop, moisture, atmospheric and phenological conditions.

## Reacquisition and verification workflow

`scripts/verify_sentinel2_ndvi_sources.py`:
1. Checks the exact frozen boundary checksum and its provisional metadata.
2. Resolves the four exact recorded item IDs from the Sentinel-2 L2A STAC collection.
3. Reacquires B04, B08 and SCL through the existing Planetary Computer-aware downloader.
4. Calculates SHA-256 for every downloaded source asset and compares each value with the prior per-scene source record.
5. Re-runs the existing NDVI processing implementation and compares each full-scene output checksum with the recorded output checksum.
6. Computes valid NDVI fraction and NDVI statistics inside the dissolved Blantyre boundary using pixel-centre inclusion.
7. Checks the four 26-area summary files for 26 unique planning-area IDs and verifies their NDVI raster, city-boundary and planning-area geometry checksum lineage.
8. Writes AOI-window GeoTIFFs and a machine-readable audit report to the workflow artifact.

The full source inputs and full-tile intermediate rasters are held in temporary workflow storage. The artifact contains the compact verification report and Blantyre-window outputs, not the large original scene tiles.

## Acceptance and decision rules

- All 12 source assets must be downloaded and match the previously recorded SHA-256 values.
- All four full-scene NDVI outputs must reproduce the recorded SHA-256 values.
- The city boundary and planning-area summary lineage must reconcile.
- AOI valid coverage must be reported separately from full-scene validity.
- The November 2 and November 28 scenes remain excluded from routine comparisons unless their spatial-support and visual QA findings are resolved.
- Visual review of cloud, haze, shadow, tile edges and artefacts is still required before policy-facing use.
- No 26-area rankings are approved. The planning areas are provisional and not confirmed wards.
- No city-wide heat or temperature inference is permitted from NDVI.

## Reproducibility files

- `scripts/verify_sentinel2_ndvi_sources.py`
- `qa_tests/test_phase3_prompt3_sentinel2.py`
- `.github/workflows/phase3-prompt3-sentinel2-verification.yml`
- `data/reference/phase3_prompt3_sentinel2_ndvi_verification.json`

Workflow status and artifact details are appended after the hosted verification completes.
