# Phase 4, Prompt 2: ASTER GED emissivity support investigation

Review date: 1 January 2027  
Working branch: `phase4/prompt-2-aster-ged-emissivity-investigation`

## Question

Does the limited native ASTER Global Emissivity Dataset (GED) support over Blantyre explain the spatial gaps in Landsat Collection 2 Level-2 Surface Temperature, or is the relationship only consistent with an upstream data limitation?

## Existing evidence

The prior Earth Engine native-grid check used `NASA/ASTER_GED/AG100_003`. The reported native transform was approximately 0.001 degrees, with a nominal scale near 111.3 m at the equator. The recorded Blantyre coverage checks were:

- Initial valid coverage: 0.2198%.
- Native-grid band and observation validity check: 0.2283%.
- Band 13 stored values ranged from 960 to 985 in valid pixels.
- Band 14 stored values ranged from 963 to 983 in valid pixels.
- `num_obs` ranged from 0 to 1.

The official Earth Engine catalogue describes AG100 V003 as a 111.32 m product derived from clear-sky ASTER observations collected from 2000 through 2008. Emissivity bands 13 and 14 are stored as integer values with a 0.001 scale factor; `num_obs` records the number of observations per pixel. These product characteristics matter: ASTER GED is a historical ancillary emissivity dataset, not a contemporaneous surface-temperature image.\n\nThese Blantyre values are retained as prior diagnostic evidence. The underlying native raster exports and their checksums are not present in the current repository. Therefore this prompt does not claim a fresh independent reproduction of the 0.2283% statistic.

The full Landsat audit inspected 279 eligible L2SP scenes. `ST_B10` and `ST_EMIS` masks matched exactly in every audited AOI window. `ST_EMSD` had no valid pixels under the recorded validity rule. This pattern is consistent with missing emissivity support in the Landsat surface-temperature processing chain. It does not prove ASTER GED is the sole cause of each missing Landsat pixel.

## Method implemented\n\nThe Earth Engine export script `scripts/earth_engine/export_aster_ged_blantyre.js` selects the official Band 13, Band 14, standard-deviation and observation-count bands. It prints the native projection and valid-support diagnostics, then exports the original native projection without forcing a 30 m resample. The exported image carries a joint-valid flag and a NoData sentinel. The exported GeoTIFFs should be checksum-recorded before running the local audit.

`scripts/audit_aster_ged_emissivity_support.py` accepts the native ASTER GED Band 13, Band 14 and `num_obs` rasters, a Landsat `ST_B10` raster, the corresponding `ST_EMIS` raster and the preserved study boundary.

The audit:

1. Validates CRS and exact native-grid alignment across the three ASTER GED bands.
2. Builds a pixel-centre mask from the study boundary on the native ASTER grid.
3. Counts native cells with valid Band 13, Band 14 and positive `num_obs`.
4. Retains source dimensions, affine transform, bounds, NoData, valid-pixel count and SHA-256 for every input.
5. Validates Landsat `ST_B10` and `ST_EMIS` masks and refuses to continue if they differ.
6. Projects the ASTER GED joint-valid mask to the Landsat grid using nearest-neighbour solely for a footprint comparison.
7. Reports ASTER-only support, Landsat-only support, overlap and fractions in both directions.
8. Labels the result diagnostic-only. The projected mask does not create higher-resolution emissivity information.

The audit requires valid source masks and stored values greater than zero for both emissivity bands, plus positive `num_obs`. It also requires exact grid alignment between Landsat `ST_B10` and `ST_EMIS`. It does not infer valid support from a colour stretch or from a scene-level statistic.

## Current conclusion

ASTER GED support is extremely sparse in the previously inspected Blantyre native-grid check. The exact Landsat `ST_B10` and `ST_EMIS` mask agreement provides independent evidence of an emissivity-related missing-data pathway. Together, these findings make ASTER GED a plausible major upstream limitation.

The causal link remains unproven until the same-version native GED rasters are re-exported, checksummed and spatially compared with the Landsat emissivity and temperature masks across representative scenes and path/rows. The audit script is ready for those source rasters, but no source binaries are fabricated or represented as reacquired in this prompt.

## Decision

- Keep Landsat city-wide surface temperature on hold.
- Do not substitute ASTER GED emissivity values into Landsat processing.
- Do not fill missing Landsat thermal pixels.
- Do not claim ASTER GED is the exclusive cause of missing Landsat surface temperature.
- Carry ASTER GED forward as a documented likely source limitation.
- Require native raster checksums and multi-scene overlap diagnostics before upgrading causal confidence.

## Scientific limits

ASTER GED is a long-term emissivity ancillary product, not a contemporaneous observation of surface temperature. Its spatial support and temporal construction differ from Landsat scenes. A nearest-neighbour projection to a Landsat grid is a footprint comparison, not a measurement at Landsat resolution.

Landsat land-surface temperature is not air temperature, indoor temperature, personal exposure or clinical heat risk. No city-wide thermal composite, seasonal comparison or trend is approved.

## Reproducibility

- Earth Engine native export: `scripts/earth_engine/export_aster_ged_blantyre.js`\n- Audit: `scripts/audit_aster_ged_emissivity_support.py`
- Tests: `qa_tests/test_phase4_prompt2_aster_ged.py` (synthetic native-grid and cross-grid checks).
- Workflow: `.github/workflows/phase4-prompt2-aster-ged-audit.yml`
- Machine-readable decision: `data/reference/phase4_prompt2_aster_ged_emissivity.json`

The workflow run `53098965964` completed successfully. Nine tests passed with two non-failing warnings. The workflow validates the synthetic raster comparison and the corrected Prompt 1 grid definition. A real Blantyre data audit is only emitted when all six raster/boundary inputs are supplied from verified source exports. The Earth Engine export task has not yet been run, so native ASTER GED support has not been independently remeasured in this prompt.
\n## Dataset reference\n\nGoogle Earth Engine Data Catalog, AG100: ASTER Global Emissivity Dataset 100-meter V003, dataset ID `NASA/ASTER_GED/AG100_003`, DOI `10.5067/COMMUNITY/ASTER_GED/AG100.003`. The catalogue reports 111.32 m pixel size, emissivity scale 0.001 and source period 2000-2008.\n\n## Verification run\n\n- Workflow run: [53098965964](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53098965964).\n- Result: success.\n- Tests: 9 passed, 2 warnings.\n- Branch commit tested: `b78b833134d0be7829068b826ce145d33dcffe93`.\n