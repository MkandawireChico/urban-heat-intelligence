# Phase 3, Prompt 2: Landsat thermal source investigation

Review date: 31 December 2026  
Working branch: `phase3/prompt-2-landsat-thermal-investigation`

## Decision

<emphasis>Hold Landsat Collection 2 Level-2 surface temperature as a city-wide Blantyre analytical input.</emphasis>

The full eligible-scene audit confirms that the previous coverage failure is not caused by selecting only five scenes or by a broken download path. The source catalogue contains many scenes, but their QA-valid thermal support is extremely sparse and changes between dates. Do not publish a city-wide thermal surface, seasonal comparison or trend from these products.

## Source and acquisition method

- Authoritative data provider: U.S. Geological Survey (USGS).
- Dataset: Landsat 8/9 Collection 2 Level-2 Surface Temperature, L2SP.
- Dataset DOI: `10.5066/P9OGBGM6`.
- Public-domain U.S. Government data.
- Date window: 2018-01-01 through 2026-12-31.
- Maximum scene-level cloud metadata filter: 80%.
- Catalogue search: Microsoft Planetary Computer STAC mirror, collection `landsat-c2-l2`.
- Native COG distribution: Microsoft Planetary Computer signed asset URLs.
- USGS remains the authoritative source lineage and dataset citation. Planetary Computer is the byte-range distribution mirror used for reproducible native-pixel inspection.

The catalogue query returned 482 records in the Blantyre bounding box. Filtering to Landsat 8/9 L2SP items with a thermal asset, scene cloud cover at or below 80%, and scene geometry intersecting the preserved Blantyre boundary produced 279 eligible scenes:
- WRS-2 path/row 167/071: 278 scenes.
- WRS-2 path/row 168/071: 1 scene.

All 279 eligible scenes were inspected. The workflow reported zero inspection failures. This is a complete audit of the eligible inventory returned by the selected catalogue, time window and cloud threshold, not a claim about every Landsat product ever acquired.

## Native-pixel method

For each scene, the workflow reads native `ST_B10`, `QA_PIXEL`, `QA_RADSAT`, `ST_QA`, `ST_EMIS` and `ST_EMSD` windows. It rasterizes the preserved Blantyre boundary on the scene grid using pixel-centre inclusion.

QA exclusions:
- `QA_PIXEL` bits 0-5: fill, dilated cloud, cirrus, cloud, cloud shadow and snow.
- `QA_RADSAT` bit 9: Band 10 saturation.
- `ST_QA` fill value -9999 is excluded. Zero is retained as a valid uncertainty value.

The workflow checks that the thermal and QA rasters share dimensions, CRS and geotransform. It also compares the `ST_B10` valid-data mask against `ST_EMIS`.

Surface temperature conversion follows USGS scaling:
`ST Kelvin = DN × 0.00341802 + 149.0`.

Scene-level cloud percentage is not a measure of Blantyre AOI pixel coverage. No interpolation or resampling is used to create missing thermal observations.

## Full audit findings

| Measure | Result |
|---|---:|
| Catalogue records in AOI bounding box | 482 |
| Eligible L2SP scenes | 279 |
| Scenes inspected | 279 |
| Inspection failures | 0 |
| Scenes with any QA-valid thermal pixels | 236 |
| Scenes with zero QA-valid thermal pixels | 43 |
| Median QA-valid pixels per scene | 632 |
| Maximum QA-valid pixels in one scene | 1,375 |
| Median per-scene AOI QA-valid coverage | 0.241% |
| Maximum per-scene AOI QA-valid coverage | 0.524% |

For the 278 scenes on path/row 167/071:
- The union of QA-valid pixels across all dates contains 7,475 unique native-grid pixels, or 2.846% of the AOI pixel window.
- The intersection of QA-valid pixels across all 278 dates is zero.
- The native grid is consistent within this path/row, so the temporal union and intersection are directly comparable.

The one eligible path/row 168/071 scene contains 684 QA-valid pixels, or 0.260% of the AOI pixel window. Its native grid is treated separately. A whole-city union across the two path/rows is not reported because the native grids differ and a geospatial union/reprojection step has not been validated.

Across all 279 scenes, the `ST_B10` and `ST_EMIS` valid-data masks matched exactly in the AOI windows. No `ST_EMSD` valid pixels were found under the documented valid-value rule. The median of per-scene median `ST_QA` uncertainty values was 4.06 K; the median of per-scene 90th-percentile uncertainty values was 5.90 K. These uncertainty summaries do not resolve the missing spatial support.

## Likely source limitation

USGS documents that Landsat Collection 2 surface-temperature products have missing data where ASTER Global Emissivity Dataset (GED) inputs are unavailable. The separate ASTER GED native-grid check for Blantyre found only approximately 0.228% valid coverage. This is consistent with the sparse Landsat `ST_B10` and `ST_EMIS` footprints.

The evidence points to missing emissivity support as a major source limitation, rather than an error in the five-scene selection or a simple cloud-mask problem. This is a strong, evidence-consistent explanation, not proof that every missing pixel has one cause. The full scene inventory and per-scene diagnostics are retained for future investigation.

## Phase 2 baseline reconciliation

The original five September-November 2025 scenes remain:
- `LC09_L2SP_167071_20250914_02_T1`
- `LC08_L2SP_167071_20250922_02_T1`
- `LC09_L2SP_167071_20251016_02_T1`
- `LC08_L2SP_167071_20251024_02_T1`
- `LC09_L2SP_167071_20251101_02_T1`

Their previously recorded post-QA union coverage was 0.137817% of the frozen analysis grid, with zero common post-QA pixels. The wider 279-scene audit does not justify relaxing the Phase 2 publication hold.

## Analytical restrictions

- Do not publish city-wide Landsat surface-temperature maps or derived city-wide spatial summaries from the current inputs.
- Do not compare seasons or trends where temporal common support is absent.
- Do not interpolate or resample to manufacture missing observations.
- Do not substitute top-of-atmosphere brightness temperature or raw thermal radiance for Level-2 surface temperature without a separately designed and validated method.
- Do not describe land-surface temperature as air temperature, indoor temperature, personal exposure or clinical heat risk.
- Do not treat scenario outputs as measured outcomes.

A future thermal workstream needs to evaluate a source with spatially complete, defensible coverage or redesign the estimand around the limited observed footprint. Any alternate source must pass its own acquisition, QA, uncertainty, spatial-support and temporal-comparability gates.

## Reproducibility

Repository deliverables:
- `scripts/investigate_landsat_thermal_sources.py`: STAC inventory and native-pixel inspection.
- `qa_tests/test_phase3_prompt2_landsat.py`: deterministic tests.
- `.github/workflows/phase3-prompt2-landsat-investigation.yml`: hosted acquisition and QA workflow.
- `data/reference/phase3_prompt2_landsat_investigation.json`: decision and provenance register.
- Workflow artifact: full eligible-scene inventory and native-pixel diagnostics.

Final full-audit workflow:
- Run ID: `53014313875`.
- Run result: success.
- Artifact ID: `18350488465`.
- Artifact SHA-256: `sha256:4a801cdbd4d73df904e7f6f95e04ad82984a77fbf38f94fea07e732225d0fa2d`.
- Artifact size: 123,132 bytes.
- Retention expiry: 2027-03-31.
- Branch commit used by the run: `d12e43b511ddcdc61cf56fdf627f28b7be679c10`.

USGS specifies the Level-2 surface-temperature scale and documents ASTER GED-related data gaps. Cite the Landsat 8-9 Collection 2 Level-2 dataset DOI `10.5066/P9OGBGM6`. Landsat imagery and products are public-domain U.S. Government works.
