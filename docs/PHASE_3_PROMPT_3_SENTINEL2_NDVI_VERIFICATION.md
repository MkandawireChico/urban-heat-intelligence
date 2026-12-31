# Phase 3, Prompt 3: Sentinel-2 source and NDVI verification

Review date: 31 December 2026  
Working branch: `phase3/prompt-3-sentinel2-ndvi-verification`  
Status: Source assets verified; NDVI processing statistics reproduced; two dates retained as city-wide screening candidates; two dates held for incomplete spatial support.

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

## Reacquisition result

The hosted workflow resolved the four exact STAC item IDs and reacquired all 12 source assets:
- Four B04 red assets.
- Four B08 near-infrared assets.
- Four SCL classification assets.

All 12 downloaded asset SHA-256 values match their previously recorded per-scene hashes. The source files are unchanged.

All four scenes use the same 10 m EPSG:32736 raster grid:
- Full tile: 10,980 × 10,980 pixels.
- Pixel size: 10 m.
- Bounds: 699960, 8190220, 809760, 8300020.
- NDVI data type: Float32.
- NoData: -9999.
- Blantyre crop window: 1,740 × 2,151 pixels.

The workflow reran the existing NDVI processing implementation. The full-scene valid-pixel fractions and NDVI minimum/maximum values match the previous processing reports for all four scenes.

The new GeoTIFF byte-level SHA-256 values do not match the older output-file hashes. The old raster binaries were not available for a direct byte or pixel-array comparison. This means the new outputs are not claimed to be byte-for-byte identical to the earlier GeoTIFF files. The audit records new canonical row-major Float32 pixel-array hashes for future reproduction. The 26-area zonal summaries were recomputed from the new rasters and reconcile within a small edge-cell tolerance: no more than 10 pixels per planning area and no more than 0.00002885 absolute difference in NDVI statistics. The small differences are consistent with edge-cell rasterization differences; they are retained in the audit rather than hidden.

## Blantyre spatial coverage

Full-scene valid-pixel fraction is not a substitute for study-area coverage. The audit computes the valid fraction over pixel centres inside the dissolved city polygon.

| Date | Scene cloud | Blantyre valid pixels | Blantyre valid fraction | 26-area support | Decision |
|---|---:|---:|---:|---|---|
| 2025-09-04 | 0.00% | 2,351,173 / 2,363,841 | 99.464% | All 26 areas have valid pixels; minimum area fraction 93.19% | Candidate |
| 2025-10-16 | 0.008% | 2,362,747 / 2,363,841 | 99.954% | All 26 areas have valid pixels; minimum area fraction 99.71% | Candidate |
| 2025-11-02 | 2.79% | 564,563 / 2,363,841 | 23.883% | 18 areas have zero valid pixels; 22 below 50% | Hold |
| 2025-11-28 | 29.65% | 534,770 / 2,363,841 | 22.623% | 2 areas have zero valid pixels; 24 below 50% | Hold |

The 2025-11-02 full-scene valid fraction is 77.22%, but the valid pixels form a narrow eastern-side strip inside Blantyre. This scene is not city-wide evidence.

The 2025-11-28 scene has a fragmented valid footprint across the city. Its 29.65% scene cloud cover and low AOI support make the scene unsuitable for routine comparison.

## Visual inspection

The four Blantyre-window NDVI quicklooks were inspected:
- 2025-09-04: broad spatial coverage across the city, with small masked patches.
- 2025-10-16: broad spatial coverage across the city, with very high valid support.
- 2025-11-02: only a narrow eastern-side strip remains valid. The rest of the city is NoData.
- 2025-11-28: fragmented islands of valid pixels, with extensive masked areas.

The visual evidence agrees with the AOI coverage statistics. September and October are the only current city-wide screening candidates. November scenes must not be used to fill gaps or treated as city-wide observations.

## Reacquisition results and Blantyre AOI coverage

Hosted workflow run [53025015843](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53025015843) completed successfully on commit `ed4965694014a1f1dd3754e8cfd3e15dcb2b2d6f`. Three deterministic QA tests passed. The workflow reacquired all 12 B04/B08/SCL assets. Every asset SHA-256 matched its recorded value. All four NDVI full-scene valid fractions and minimum/maximum values matched the earlier processing records.

The independently calculated AOI coverage is:

| Date | Valid Blantyre pixel centres | Valid fraction | Planning areas with zero valid pixels | Planning areas below 50% valid |
|---|---:|---:|---:|---:|
| 2025-09-04 | 2,351,173 / 2,363,841 | 99.46% | 0 | 0 |
| 2025-10-16 | 2,362,747 / 2,363,841 | 99.95% | 0 | 0 |
| 2025-11-02 | 564,563 / 2,363,841 | 23.88% | 18 | 22 |
| 2025-11-28 | 534,770 / 2,363,841 | 22.62% | 2 | 24 |

AOI-window outputs share EPSG:32736, 10 m pixels, 1,740 × 2,151 dimensions and NoData -9999. The output window is a rectangular raster crop. The AOI validity fraction uses pixel centres inside the dissolved city geometry.

## Existing planning-area support findings

The original planning-area summaries contain 26 unique polygons per date. The original records show:

| Date | Minimum area valid fraction | Median | Areas with zero valid pixels | Areas below 50% |
|---|---:|---:|---:|---:|
| 2025-09-04 | 93.19% | 99.81% | 0 | 0 |
| 2025-10-16 | 99.71% | 100% | 0 | 0 |
| 2025-11-02 | 0% | 0% | 18 | 22 |
| 2025-11-28 | 0% | 16.47% | 2 | 24 |

The recomputed summaries retain 26 unique planning-area IDs and match the original statistics within the documented edge-cell tolerance. These are provisional planning areas, not confirmed current wards. No population join or policy-facing ward ranking is approved.

## Analytical decision

- Retain 2025-09-04 and 2025-10-16 as city-wide NDVI screening candidates.
- Exclude 2025-11-02 and 2025-11-28 from routine comparison because their valid spatial support is incomplete.
- Do not treat the two retained dates as a seasonal climatology or long-term trend. They are 42 days apart and represent two individual observations.
- Do not interpret NDVI as tree canopy, shade, cooling benefit, land-surface temperature, air temperature, personal exposure or clinical heat risk.
- Do not publish 26-area rankings as official ward results.
- Do not infer causal cooling or heat reduction from NDVI alone.
- City-wide NDVI publication and policy-facing conclusions remain unapproved pending a defined analytical design and broader temporal validation.

## Reproducibility and workflow evidence

Repository deliverables:
- `scripts/verify_sentinel2_ndvi_sources.py`
- `qa_tests/test_phase3_prompt3_sentinel2.py`
- `.github/workflows/phase3-prompt3-sentinel2-verification.yml`
- `data/reference/phase3_prompt3_sentinel2_ndvi_verification.json`

Final hosted run:
- Run ID: `53024394750`.
- Result: success.
- Tests: 4 passed.
- All 12 source asset hashes: matched.
- Four NDVI processing summaries: reproduced.
- Four 26-area zonal summaries: recomputed and reconciled within tolerance.
- Artifact ID: `18352659916`.
- Artifact SHA-256: `18965fe723291245b52a20b2a8806647611541001de13e1d860510b7e8a5f9ed`.
- Artifact size: 20,518,827 bytes.
- Retention expiry: 31 March 2027.
- Artifact includes the audit JSON and four Blantyre-window NDVI GeoTIFFs. Full original scene assets and full-tile intermediate rasters remain temporary workflow files and are not in this artifact.

No merge or deployment was performed.
