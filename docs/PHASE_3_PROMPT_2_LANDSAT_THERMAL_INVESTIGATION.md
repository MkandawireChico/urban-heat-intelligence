# Phase 3, Prompt 2: Landsat thermal source investigation

Review date: 31 December 2026  
Working branch: `phase3/prompt-2-landsat-thermal-investigation`

## Purpose

Determine whether globally available Landsat Collection 2 Level-2 surface-temperature scenes provide sufficient native, QA-valid coverage over the preserved Blantyre study boundary. Investigate whether the Phase 2 coverage failure reflects scene selection, source footprint, product availability, ASTER GED/emissivity support, cloud/QA masking, or processing/alignment errors.

## Existing evidence

Phase 2 selected five Landsat 8/9 L2SP scenes in September-November 2025, all WRS-2 path/row 167/071:

- LC09_L2SP_167071_20250914_02_T1
- LC08_L2SP_167071_20250922_02_T1
- LC09_L2SP_167071_20251016_02_T1
- LC08_L2SP_167071_20251024_02_T1
- LC09_L2SP_167071_20251101_02_T1

Their recorded post-QA union coverage is 0.137817% of the frozen analysis grid; common post-QA support across all five is zero. The coverage target is 0.99%. These results remain a publication hold.

## Catalogue investigation

The workflow queries the USGS LandsatLook STAC API, collection `landsat-c2l2-st` (the dedicated surface-temperature collection, not the separate `landsat-c2l2-sr` surface-reflectance collection), for intersecting Landsat 8/9 items from 2018-01-01 through 2026-12-31. It retains L2SP products with scene cloud cover at or below 80%, intersects the actual preserved Blantyre city polygon, and records item IDs, dates, platforms, WRS path/row, cloud cover and required asset links.

The inventory includes all eligible catalogue results returned for the AOI bounding box. For pixel-level source inspection, up to two lowest-cloud scenes per calendar month are sampled, capped at 48. This stratification avoids selecting only a handful of globally clearest dates. It is a diagnostic sample, not a claim that every available scene was inspected.

## Native-pixel diagnostic

For each sampled scene, the script reads the ST_B10, QA_PIXEL, QA_RADSAT and ST_QA assets using native COG windows. The AOI mask is rasterized on the native scene grid with pixel-centre inclusion. The report records native grid metadata, AOI pixel count, raw ST valid pixels, QA-valid pixels and valid fractions.

The initial conservative QA exclusion removes QA_PIXEL bits 0-5 (fill, dilated cloud, cirrus, cloud, cloud shadow and snow) and Landsat 8/9 QA_RADSAT bit 9 (Band 10 saturation). ST_QA fill value -9999 is excluded; zero is retained as a valid uncertainty value; uncertainty values are retained for later threshold sensitivity analysis. Water is not excluded at this stage because water exclusion is an analytical choice to document separately, not an automatic cloud-quality rule.

ST_B10 is converted from digital number to Kelvin using USGS scaling: DN × 0.00341802 + 149.0. Preserve native source values and metadata. Do not interpret this surface temperature as air temperature or personal exposure.

## Interpretation controls

- Scene cloud percentage is a whole-scene metadata statistic, not Blantyre AOI coverage.
- Native scene footprints must intersect the AOI; do not infer coverage from WRS path/row labels alone.
- ST_B10 missingness must be diagnosed separately from cloud QA. A zero-valid result can reflect missing ST retrievals, including emissivity/ASTER GED support, rather than cloud.
- Never interpolate or resample to manufacture missing thermal observations.
- Do not substitute TOA brightness temperature or raw thermal radiance for the Collection 2 Level-2 surface-temperature product. Any alternate thermal observable requires a separate method, uncertainty statement and publication gate.
- No city-wide thermal map, seasonal comparison, trend or public heat-risk interpretation is approved until the AOI coverage and temporal common-support requirements are met.

## USGS product handling

USGS specifies the Collection 2 Level-2 ST scale as DN × 0.00341802 + 149.0 K. The product package includes QA_PIXEL, QA_RADSAT and ST_QA. Cite the Landsat 8-9 Collection 2 Level-2 dataset DOI 10.5066/P9OGBGM6. Landsat products are public domain US Government data; retain the recommended dataset citation.

## Deliverables

- `scripts/investigate_landsat_thermal_sources.py`: STAC inventory and native AOI pixel inspection.
- `qa_tests/test_phase3_prompt2_landsat.py`: deterministic tests.
- `.github/workflows/phase3-prompt2-landsat-investigation.yml`: reproducible acquisition and QA run.
- `data/reference/phase3_prompt2_landsat_investigation.json`: committed outcome register.
- Workflow artifact: full scene inventory, asset URLs and pixel inspection report.

## Acceptance

Prompt 2 is accepted only when the workflow records a complete STAC inventory, native source asset inspection and an explicit decision about whether L2SP supports Blantyre analysis. If no sufficient coverage is found, retain a documented hold and identify what additional thermal evidence or alternative method is needed. A failed acquisition must not be represented as a completed data package.
