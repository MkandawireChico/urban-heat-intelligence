# Phase 4 final acceptance review

## Purpose

This review evaluates the products rebuilt by Prompt 10 against their current evidence. It does not promote a product merely because processing completed. Machine-readable findings are stored in `data/reference/phase4_final_acceptance_review.json`.

Source package: workflow run [53194646915](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53194646915), artifact 18423362645. The rebuild verified 53 source files and 19 generated outputs.

## Findings

### WorldPop 2024

The 100 m EPSG:32736 product has 23,636 study cells. Source support exists in 21,583 cells (91.3141%); 2,053 cells remain missing. Eleven of 26 planning areas fall below the internal 95% support screen, and four fall below 80%. Ndirande South has the lowest support at 59.33%.

The observed-support sum is 977,811.15 modelled people. The full-support-only sum is 974,412.44. The partial-cell uniform-density adjustment gives 980,050.34 as a sensitivity result only. Do not present the sensitivity total as an observed count. Do not impute the missing cells. WorldPop R2025A v1 is an alpha modelled estimate, not a census.

### Sentinel-2 NDVI

The 4 September and 16 October 2025 scenes were visually reviewed at overview scale. The city-shaped footprint is visible, with spatial variation and scattered small NoData gaps. The median raster has a median NDVI of 0.1825 and a mean of 0.1979. Of 2,363,013 union-valid pixels, 2,350,907 have observations from both scenes.

The previously quoted 63.14% support is a fraction of the rectangular raster window, not the exact Blantyre boundary. Do not describe the value as AOI coverage. Recalculate support against the exact study-boundary mask before publishing coverage. Two dates do not establish a seasonal comparison, trend or annual baseline. NDVI is spectral greenness, not canopy, shade or measured cooling.

### ESA WorldCover 2021

The native 10 m classification has 2,869,795 classified pixels across 26 planning areas, with zero unsupported class codes. Class areas reconcile to approximately 236.289 km².

No independent local Blantyre reference sample or confusion matrix exists. Local thematic accuracy therefore remains unassessed. Full pixel coverage is not classification accuracy. Built-up class is not a building-footprint or building-condition inventory. Tree-cover class is not canopy height, shade access or cooling.

### OpenStreetMap

The 1 January 2027 snapshot contains 198,547 source features. Geometry checks report zero duplicate references, invalid or empty geometries, and features outside the study boundary. The 26 planning-area union covers the study boundary.

The focused node/way extract omits relations. No independent authoritative inventory was supplied to measure completeness. Forty-five mapped healthcare objects occur in the extract, while 15 planning areas have zero mapped healthcare objects. Those zeros do not establish absence of facilities on the ground. Preserve © OpenStreetMap contributors attribution and ODbL obligations.

### Cross-indicator lineage

A material discrepancy was found. The stored Prompt 9 cross-indicator CSV totals 28,675 WorldPop grid cells. The verified current WorldPop rebuild uses 23,636 cells. The older Prompt 9 population support totals do not reconcile with the current product. Rebuild Prompt 9 planning-area comparisons from the latest source-package outputs before using combined indicator analysis. Do not produce a combined priority score or ranking.

### Landsat thermal QA

The corrected-grid workflow reached the fixed-scene selection step but failed before downloading any scenes. The STAC response omitted the processing-level property even though the canonical item ID contains `_L2SP_`. The selection code now infers L2SP from that canonical ID and has a regression test. The fix has not yet passed a new end-to-end workflow run.

The frozen thermal grid remains EPSG:32736, 30 m, 262,633 study cells. The project-defined 0.990% temporal-union screen requires 2,601 unique post-QA cells. No corrected-grid union result is available. Keep the thermal product on hold.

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
python -m pytest qa_tests/test_phase4_final_acceptance_review.py qa_tests/test_phase4_prompt3_pixel_qa.py -q
```

The validator enforces source support reconciliation, the NDVI denominator warning, local-accuracy and OSM-completeness limitations, the Prompt 9 lineage hold, and the thermal publication hold.
