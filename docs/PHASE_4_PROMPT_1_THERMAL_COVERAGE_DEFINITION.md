# Phase 4, Prompt 1: thermal coverage definition and grid reconciliation

Review date: 1 January 2027  
Working branch: `phase4/prompt-1-thermal-coverage-freeze`

## Purpose

Freeze a reproducible project screening rule for the spatial union of QA-valid Landsat surface-temperature observations. Rebuild the study grid from the checksum-pinned Blantyre study boundary before accepting the denominator.

## Grid definition

The thermal coverage grid is separate from the Phase 2 100 m analysis grid.

- Target CRS: EPSG:32736 (WGS 84 / UTM zone 36S). Blantyre lies south of the equator; EPSG:32636 is the northern-hemisphere CRS and is not valid for this study grid.
- Nominal cell size: 30 m.
- Grid origin: (0, 0).
- Grid alignment: north-up, outward snapped to the declared origin and resolution by `create_analysis_grid`.
- Study mask: pixel centre inside the dissolved Blantyre study boundary, with `all_touched=false`.
- Reproduced denominator: 262,633 inside-mask cells.
- The full rectangular grid includes cells outside the study boundary. Those cells do not enter the denominator.

The 100 m Phase 2 screening grid has 23,636 inside-mask cells and is not the thermal coverage denominator.

## Acceptance threshold

The project-defined target is 0.990% temporal-union coverage. This is an explicit project screening requirement. It is not a published scientific standard.

The corrected EPSG:32736 grid contains 262,633 inside-mask cells:

`ceil(262,633 × 0.00990) = 2,601`

The union passes this numerical screen when at least 2,601 distinct cells contain one or more post-QA valid LST observations. Count each cell once in the temporal union, regardless of the number of dates with valid observations.

This threshold does not establish persistent coverage, spatial representativeness, seasonal comparability, a valid city-wide composite or suitability for health-risk inference.

## Reconciliation of the denominator

The legacy thermal coverage audit used EPSG:32636, the northern-hemisphere UTM CRS, for Blantyre. Its recorded fraction of 0.001378170839884721 corresponds to 362 cells on the 262,667-cell legacy grid. That numerator and fraction are not carried forward as if they were measured on the corrected EPSG:32736 grid.

The corrected workflow rebuilds the 30 m grid from the preserved World Bank-derived dissolved 26-polygon boundary in EPSG:32736, using a pixel-centre mask (`all_touched=false`). The reproduced denominator is 262,633. The earlier counts 262,646 and 262,667 are retained as superseded legacy values. The 262,667 count arose from the earlier EPSG:32636 diagnostic grid. The previous 262,646 note has no independently verified lineage and is also superseded. The output records the boundary checksum, grid transform, dimensions, mask rule and grid checksum.

## Required supporting diagnostics

Report these separately from the acceptance measure:

1. Common-scene intersection across all dates.
2. Per-scene valid support.
3. Temporal-union support within each of the 26 provisional planning areas.
4. The number of areas with zero support and the distribution of area-level coverage.
5. Source-grid, reprojection and QA lineage.

Do not join the 26 planning areas to the separate 23 NSO census wards. No crosswalk is approved.

## Scientific restrictions

- No interpolation to fill missing thermal observations.
- No city-wide thermal composite, seasonal comparison or trend follows from passing the union threshold alone.
- Landsat land-surface temperature is not air temperature, indoor temperature, personal exposure or clinical heat risk.
- The 26 source polygons are provisional planning areas, not confirmed legal wards.
- A temporal union shows coverage on at least one date. It does not show simultaneous or persistent coverage.

## Reproducibility

- Script: `scripts/freeze_phase4_thermal_coverage_definition.py`.
- Tests: `qa_tests/test_phase4_prompt1_thermal_coverage.py`.
- Workflow: `.github/workflows/phase4-prompt1-thermal-coverage-freeze.yml`.
- Output: `phase4_prompt1_thermal_coverage_definition.json` and the rebuilt grid GeoTIFF.
- Successful workflow run: `53098805622` (8 focused tests passed; grid build and artifact upload succeeded).\n- Artifact: `phase4-prompt1-thermal-coverage-definition`, ID `18384568830`, SHA-256 `c9b3e87e320a6d021b42dfd2d6a565b8a8494113d118fd1ea24f6becd2fd88ba`.\n- Grid SHA-256: `a6eb58c03ebfa931a3bdc7e051002b526e6d9c64a6f52a6c6b0ffbcd99de2774`.\n- Boundary SHA-256: `b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73`.\n- Corrected grid: 580 × 718 cells, bounds 710370, 8241930, 727770, 8263470 metres.\n\nThe denominator is now reproduced. The old 0.137817% union fraction still belongs to the legacy EPSG:32636 grid. Recompute the five-scene QA masks on EPSG:32736 before reporting a corrected-grid union fraction.
