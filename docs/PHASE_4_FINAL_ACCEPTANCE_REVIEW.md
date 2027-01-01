# Phase 4 final acceptance review

## Purpose

This review evaluates the products rebuilt by Prompt 10 against their current evidence. It does not promote a product merely because processing completed. Machine-readable findings are stored in `data/reference/phase4_final_acceptance_review.json`.

Source package: workflow run [53194646915](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53194646915), artifact 18423362645. The rebuild verified 53 source files and 19 generated outputs.

## Findings

### WorldPop 2024

The 100 m EPSG:32736 product has 23,636 study cells. Source support exists in 21,583 cells (91.3141%); 2,053 cells remain missing. Eleven of 26 planning areas fall below the internal 95% support screen, and four fall below 80%. Ndirande South has the lowest support at 59.33%.

The observed-support sum is 977,811.15 modelled people. The full-support-only sum is 974,412.44. The partial-cell uniform-density adjustment gives 980,050.34 as a sensitivity result only. Do not present the sensitivity total as an observed count. Do not impute the missing cells. WorldPop R2025A v1 is an alpha modelled estimate, not a census.

### Sentinel-2 NDVI

The 4 September and 16 October 2025 scenes were visually reviewed at overview scale. The city-shaped footprint is visible, with spatial variation and scattered small NoData gaps. The median raster has a median NDVI of 0.1825 and a mean of 0.1979.

The exact pixel-centre study-boundary mask contains 2,363,842 pixels. The two-scene union has 2,363,013 valid pixels (99.9649%); the common intersection has 2,350,907 pixels (99.4528%). Per-scene AOI support is 99.4641% on 4 September and 99.9537% on 16 October. All 26 planning areas have at least 99.7333% union support; 25 of 26 have at least 95% common support. The planning-area union covers the study mask, with four overlapping pixels.

The earlier 63.14% value was a fraction of the rectangular raster window, not AOI coverage. The exact AOI audit now replaces that denominator. Two dates still do not establish a seasonal comparison, trend or annual baseline. NDVI is spectral greenness, not canopy, shade or measured cooling. Exact AOI audit workflow [53197340120](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53197340120), artifact 18424169930, SHA-256 `3832ed8824091148c9e2a6bfa85626828fba989e7a596870fba25858d64330c8`.

### ESA WorldCover 2021

The native 10 m classification has 2,869,795 classified pixels across 26 planning areas, with zero unsupported class codes. Class areas reconcile to approximately 236.289 km².

No independent local Blantyre reference sample or confusion matrix exists. Local thematic accuracy therefore remains unassessed. Full pixel coverage is not classification accuracy. Built-up class is not a building-footprint or building-condition inventory. Tree-cover class is not canopy height, shade access or cooling.

### OpenStreetMap

The 1 January 2027 snapshot contains 198,547 source features. Geometry checks report zero duplicate references, invalid or empty geometries, and features outside the study boundary. The 26 planning-area union covers the study boundary.

The focused node/way extract omits relations. No independent authoritative inventory was supplied to measure completeness. Forty-five mapped healthcare objects occur in the extract, while 15 planning areas have zero mapped healthcare objects. Those zeros do not establish absence of facilities on the ground. Preserve © OpenStreetMap contributors attribution and ODbL obligations.

### Cross-indicator lineage

The first Prompt 9 cross-indicator CSV was stale. It summed to 28,675 WorldPop grid cells, while the current verified rebuild uses 23,636. The refresh workflow downloaded the verified Prompt 10 rebuild and Prompt 9 artifact, replaced all 26 WorldPop planning-area fields, and regenerated the JSON, CSV and checksums.

The refreshed cross-indicator CSV now reconciles to 23,636 cells: 21,583 supported and 2,053 missing. Eleven planning areas remain below the internal 95% support screen. Refresh workflow [53196810481](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53196810481) passed and uploaded artifact 18424835943 (SHA-256 `d3a3feb3bba37e17ba2911cc8f99c09b02d5e7b52570e7c81a1d232c4c4a83a9`). The refreshed CSV SHA-256 is `6e2dbbce89b4598af6e1490674cc0c82bf3555ecc98921ac9d00a27432a9b744`; the JSON SHA-256 is `c5ccef0aabd21d4a38c62b8fac39c6afa9021e3b5b93a2ca3338aa7e0ac7555f`.

This resolves the WorldPop lineage discrepancy. It does not approve a combined priority score or ranking. The component products retain review-required status.

### Landsat thermal QA

The fixed-scene selector initially rejected STAC records because the processing-level field was absent and the WRS row was returned as a zero-padded string. The selector now infers L2SP from the canonical scene ID and normalises WRS path/row values. Regression tests cover both cases.

All six shortlisted scenes downloaded and processed. The fixed-grid coverage audit reprojected the native masks to EPSG:32736, 30 m, across the frozen 262,633-cell study mask. Results:

- Raw ST_B10 union: 936 cells (0.356%).
- Post-QA temporal union: 838 cells (0.319%).
- Common-scene post-QA intersection: zero cells.
- Project screen: 2,601 cells (0.990%). Not met.
- Nine of 26 planning areas have any post-QA support; 17 have none.
- Per-scene post-QA support: 833 cells (19 Sep 2024), 828 (27 Sep 2024), 512 (6 Nov 2024), and zero for each of the three 2026 scenes under the 2 K uncertainty screen.

The workflow completed successfully: [53196712777](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53196712777). Artifact 18423808644 has SHA-256 `9a5e1aac661dd6a1c5dcb59b39eac327a4db0f7079e72208333b5092cbe91dd7`.

Native scene rasters do not share identical transforms. The support audit explicitly reprojects their valid masks to the frozen grid using nearest-neighbour resampling. The result is a support diagnostic, not a composite. The union screen fails and the common-scene intersection is zero. Keep the thermal product on hold.

### ASTER GED native export

The Earth Engine export script is ready at `scripts/earth_engine/export_aster_ged_blantyre.js`. Native Blantyre exports are not present in the verified source package. I cannot submit the export task from this repository workflow because the task requires an authenticated Earth Engine session under the configured Cloud project.

To complete the export:

1. Open the Earth Engine Code Editor and select Cloud project `urban-heat-intelligence-malawi`.
2. Open `scripts/earth_engine/export_aster_ged_blantyre.js` from the repository and run the script.
3. Review the printed native projection, native scale and joint-valid support count.
4. Start the Drive export task named `Blantyre_ASTER_GED_AG100_003_native_support`.
5. Download the exported GeoTIFF from Drive. Preserve the native CRS and transform.
6. Split the exported bands into three single-band rasters for `emissivity_band13`, `emissivity_band14` and `num_obs`. Keep the original multiband export and its SHA-256.
7. Run the local audit after corrected-grid Landsat scene masks are available:

```bash
python scripts/audit_aster_ged_emissivity_support.py \
  --boundary data/boundaries/processed/blantyre_city_2018.geojson \
  --ged-band13 /path/to/emissivity_band13.tif \
  --ged-band14 /path/to/emissivity_band14.tif \
  --ged-num-obs /path/to/num_obs.tif \
  --landsat-st-b10 /path/to/landsat_st_b10.tif \
  --landsat-st-emis /path/to/landsat_st_emis.tif \
  --output reports/phase4_aster_ged_native_audit.json
```

ASTER GED is historical emissivity from 2000–2008. It is ancillary support evidence, not contemporaneous surface temperature and not a gap-filling source.

## Acceptance decision

- Accepted products: 0.
- Review-required: WorldPop, the two Sentinel-2 NDVI scenes, WorldCover and OSM.
- Analytically held: Landsat surface temperature and ASTER GED native support pending export.
- Thermal publication: hold.
- Merge or deployment: not performed.

## Validation

Run:

```bash
python scripts/validate_phase4_final_acceptance_review.py
python -m pytest qa_tests/test_phase4_final_acceptance_review.py qa_tests/test_phase4_prompt3_pixel_qa.py qa_tests/test_phase4_prompt9_worldpop_lineage_refresh.py qa_tests/test_phase4_prompt6_ndvi_aoi_coverage.py -q
```

The validator enforces source support reconciliation, the NDVI denominator warning, local-accuracy and OSM-completeness limitations, the Prompt 9 lineage hold, and the thermal publication hold.


## Final validation

The final acceptance workflow [53197546774](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53197546774) completed successfully: 20 tests passed, zero failed. The workflow downloads the verified Prompt 10 and Prompt 9 artifacts, refreshes the WorldPop fields, calculates exact AOI NDVI support from the two scene masks, validates the acceptance register and uploads the resulting evidence. The Landsat fixed-grid audit is recorded separately in workflow [53196712777](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53196712777).
