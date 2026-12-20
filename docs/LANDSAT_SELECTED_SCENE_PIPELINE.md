# Selected Landsat processing pipeline

Use this command only after reviewing the Landsat scene-selection JSON report. It downloads the selected scenes, verifies their asset manifests, processes ST_B10 into Celsius LST, applies QA masks and runs the scene-quality gate.

## Run

```powershell
heatadapt-run-landsat-pipeline --selection data/processed/landsat_scene_selection_2025-09-01_2025-11-30.json --scene-root data/raw/landsat --output-dir data/processed/landsat_lst --quality-output data/processed/landsat_scene_quality_2025.json --run-output data/processed/landsat_pipeline_run_2025.json --minimum-valid-pixel-fraction 0.60
```

The valid-pixel threshold is required. Set a threshold supported by the study design and document the rationale. The default ST_QA uncertainty threshold is 2 K; override with `--maximum-uncertainty-kelvin` when the study protocol requires a different threshold.

## Workflow

1. Refuse selection reports that did not meet their minimum-scene gate.
2. Validate unique scene IDs and asset maps.
3. Download required STAC assets for each selected scene.
4. Verify each downloaded asset against its scene metadata manifest.
5. Process the surface-temperature band and apply QA_PIXEL, QA_RADSAT terrain-occlusion and ST_QA masks.
6. Preserve acquisition, platform, scene ID and checksums in the processed output.
7. Run the scene-quality gate on successfully processed scenes.
8. Write a run report with per-scene successes and failures.

A failed scene does not silently disappear. The run report records the failure. The quality gate runs only when enough scenes were processed.

## Outputs

- Downloaded scene directories under `data/raw/landsat`.
- QA-masked Celsius LST rasters under `data/processed/landsat_lst`.
- Per-scene processing sidecars.
- Scene-quality assessment JSON.
- Pipeline run report JSON.

Raw and processed raster files stay local and are not committed to Git.

## Exit codes

- 0: the quality gate identifies enough candidates for manual review.
- 2: the run report was written, but the quality gate is on hold.
- 1: selection validation or pipeline setup failed.

## Interpretation limits

A passing run is not approval for analysis. Review each scene's acquisition date, source metadata, valid-pixel fraction, cloud conditions, uncertainty threshold and grid compatibility. A common grid does not prove seasonal comparability. No composite, trend, ward ranking, measured cooling effect, personal heat exposure or health-risk estimate is produced by this command.
