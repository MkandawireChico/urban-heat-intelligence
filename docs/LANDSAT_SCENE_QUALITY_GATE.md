# Landsat scene quality gate

Run this gate after downloading and processing each selected scene. It verifies output checksums, input provenance, scene metadata, raster tags, valid-pixel coverage and exact grid compatibility before any median composite is built.

## Run

Supply one processing sidecar per scene. Set the minimum valid-pixel fraction explicitly. The threshold is a project screening choice, not a universal Landsat standard.

```powershell
heatadapt-assess-landsat-scenes --metadata data/processed/scene_a_lst_celsius.tif.json data/processed/scene_b_lst_celsius.tif.json --minimum-valid-pixel-fraction 0.60 --output data/processed/landsat_scene_quality_2025.json
```

The report checks:
- Source scene ID uniqueness.
- Acquisition timestamp, Landsat 8/9 platform and L2SP processing level.
- Scene cloud percentage.
- Output file existence and SHA-256 checksum.
- Input asset checksum records.
- Celsius LST units and quantity tags.
- Raster scene ID and acquisition timestamp tags.
- Operator-selected valid-pixel fraction threshold.
- Exact CRS, dimensions and affine transform agreement across candidate scenes.

## Status and exit codes

- Exit 0: at least the required number of scenes passed metadata, checksum, coverage and grid checks. They are candidates for manual review, not approved data.
- Exit 2: a report was written, but the eligible scene count is too low or scene grids differ.
- Exit 1: input or report processing failed.

If scene grids differ, align scenes through the documented spatial workflow before compositing. Do not force them onto a common grid without recording the resampling and support rules.

## Interpretation limits

- Valid-pixel coverage is not spatial representativeness.
- Scene cloud percentage does not replace pixel QA.
- Matching grids do not establish seasonal or sensor comparability.
- A passing gate does not approve source authority or analytical fitness.
- The report does not estimate personal exposure, health risk or intervention effects.
