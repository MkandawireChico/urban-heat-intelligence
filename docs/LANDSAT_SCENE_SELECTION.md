# Landsat scene selection

The scene selector turns a saved STAC discovery file into a reviewable candidate set. It applies explicit metadata rules. It does not rank scenes by observed temperature or claim that selected scenes are suitable without pixel-level review.

## Default selection

The default criteria match the Blantyre acquisition window:
- 1 September to 30 November 2025, inclusive.
- Landsat 8 and Landsat 9.
- Collection 2 Level-2 processing level L2SP.
- Scene cloud cover no higher than 20%.
- September, October and November acquisition months.
- At least two selected scenes required for the comparison gate.

Run:

```powershell
heatadapt-select-landsat-scenes --discovery data/raw/landsat_scene_discovery_2025-09-01_2025-11-30.json --output data/processed/landsat_scene_selection_2025.json
```

The command writes a JSON report with selected scene records, rejected scene IDs and reasons, the criteria, source discovery checksum and selection status.

Exit codes:
- 0: the selected candidate set meets the minimum scene count.
- 2: a report was written, but fewer than the required number of scenes met the metadata rules.
- 1: input or processing failed.

## Review before download

Review selected scene dates, footprints, platform, processing level, cloud percentage, required STAC assets and their metadata. The selected scene records preserve unsigned asset URLs. The downloader signs URLs only when fetching each asset.

The Planetary Computer STAC key `qa` is the ST_QA uncertainty raster and is saved locally as `st_qa.tif`. Required processing assets are `lwir11`, `qa_pixel`, `qa_radsat` and `qa`.

## Interpretation limits

- Scene-level cloud cover does not establish cloud-free pixels over Blantyre.
- Metadata selection does not replace QA_PIXEL, QA_RADSAT or ST_QA screening.
- The selector does not harmonise sensors or acquisition conditions.
- The minimum scene count is a workflow gate, not evidence of a reliable trend.
- Review seasonal comparability and valid-pixel coverage before compositing or temporal analysis.
