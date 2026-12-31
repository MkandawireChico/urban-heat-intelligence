# Phase 3, Prompt 4: ESA WorldCover processing and attribution verification

## Objective

Reacquire the ESA WorldCover 2021 v200 source tile covering Blantyre, verify the original source bytes, preserve the native categorical 10 m grid, clip to the frozen World Bank 2018-derived city boundary, and independently regenerate geodesic class-area summaries for the 26 provisional planning polygons.

## Source identity and reuse

- Product: ESA WorldCover 2021 v200.
- Provider: European Space Agency WorldCover project and consortium.
- Product DOI: https://doi.org/10.5281/zenodo.7254221
- Official tile distribution: https://esa-worldcover.org/en/data-access
- Licence: Creative Commons Attribution 4.0 International (CC BY 4.0).
- Attribution: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.
- Nominal pixel size: 10 m.
- Native map grid: EPSG:4326, categorical single-band map.
- Product class codes: 10 tree cover; 20 shrubland; 30 grassland; 40 cropland; 50 built-up; 60 bare or sparse vegetation; 70 snow and ice; 80 permanent water bodies; 90 herbaceous wetland; 95 mangroves; 100 moss and lichen.

The source map is classified data. Class values are labels, not continuous measurements. Do not apply bilinear or cubic interpolation. This workflow preserves the native 10 m raster and does not resample it.

## Processing and spatial summaries

1. Discover the ESA 2021 v200 tile through the existing WorldCover STAC client.
2. Download the official ESA S3 map COG over HTTPS.
3. Verify the source tile CRS, one-band structure, raster dimensions and class-code domain.
4. Record source file size and SHA-256 in the download manifest.
5. Verify the manifest checksum before mosaicking and clipping.
6. Clip to the frozen dissolved World Bank 2018 Blantyre geometry. Preserve source class labels and NoData.
7. Recompute the 26 planning-area summaries from the clipped raster.
8. Calculate class area using WGS84 geodesic pixel areas, and class fractions using valid classified area as the denominator.
9. Check every area for raster support and unsupported class codes.
10. Retain source, clipped-raster, boundary and planning-area checksums in the verification report.

The zonal inclusion rule uses pixel centres (all_touched=False). NoData is excluded from class fractions and is never converted to a class. The summary is not a local accuracy assessment.

## Interpretation controls

- A 100% valid classified-pixel fraction means raster coverage only. It does not mean 100% thematic accuracy.
- Global validation accuracy reported by ESA is not a Blantyre-specific accuracy estimate.
- No local reference sample, confusion matrix or field validation has been completed.
- Class 50 built-up does not identify individual buildings, building condition, occupancy, informal settlement status or imperviousness.
- Class 10 tree cover does not measure canopy height, tree health, shade access, evapotranspiration or cooling.
- WorldCover 2021 is not a current 2026 land-cover survey.
- The 26 World Bank polygons remain provisional planning areas, not confirmed legal wards and not the separate 23 NSO 2018 wards.
- Class fractions do not establish intervention suitability, population exposure or heat risk.

## Reproducibility

- scripts/verify_worldcover_processing.py performs reacquisition, source hashing, clipping, zonal summary compilation and structural QA.
- qa_tests/test_phase3_prompt4_worldcover.py covers the published class domain and categorical raster assumptions.
- .github/workflows/phase3-prompt4-worldcover-processing-verification.yml runs hosted verification and retains source receipts and outputs as a workflow artifact.
- data/reference/phase3_prompt4_worldcover_processing_verification.json is the machine-readable verification receipt, updated after the hosted run is inspected.

Do not treat the prompt as complete until the hosted workflow has passed and its artifact has been inspected. No merge or deployment is part of this prompt.
