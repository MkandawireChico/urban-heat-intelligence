# Blantyre provisional data acquisition

This workflow prepares the previously inspected World Bank 2018 Blantyre extent, downloads a WorldPop population raster and discovers Landsat Collection 2 Level-2 scenes. It is intended for reproducible pipeline development and provisional city-wide screening only.

## Scientific and geographic limits

The World Bank archive contains 26 ward polygons last updated in 2018. The city outline is derived by dissolving those polygons. The 26 polygons have not been reconciled with the 23 NSO 2018 census wards. The geometry is not confirmed as the current legal or planning boundary.

Do not join NSO ward population to these polygons. Do not label results as official ward estimates or publish policy-facing ward rankings. The city-wide outputs are provisional and must retain the boundary metadata sidecar.

WorldPop Global2 R2025A values are modelled people-per-cell estimates, not census counts. The 100 m grid does not imply 100 m observational accuracy. Landsat surface temperature is land-surface temperature, not air temperature, indoor temperature, personal exposure or clinical heat risk.

## Install

From the repository root in PowerShell:

```powershell
python -m pip install -e ".[geo,dev]"
```

## Run the acquisition

```powershell
.\scripts\run_blantyre_acquisition.ps1
```

Default parameters:
- WorldPop year: 2025
- WorldPop resolution: 100 m
- Landsat window: 1 September to 30 November 2025
- Maximum scene cloud cover: 20%
- Scene discovery limit: 100

The script downloads the World Bank archive from the source URL recorded in the catalogue, checks its SHA-256 against the repository's inspected archive checksum, validates the expected layer, dissolves the 26 polygons and converts the city geometry to EPSG:4326. It then calls the existing WorldPop and Landsat intake commands.

Use a supplied archive instead of downloading:

```powershell
.\scripts\run_blantyre_acquisition.ps1 -BoundaryArchive "C:\data\mwi_blantyrecity.zip"
```

Use a different date window or cloud threshold:

```powershell
.\scripts\run_blantyre_acquisition.ps1 -LandsatStart "2024-09-01" -LandsatEnd "2024-11-30" -MaximumSceneCloudCover 20
```

Existing outputs are protected from accidental overwrite. Use `-Force` only after reviewing the existing files.

## Outputs

- `data/raw/mwi_blantyrecity.zip`: source archive.
- `data/processed/blantyre_city_2018_provisional.geojson`: dissolved provisional city outline.
- `data/processed/blantyre_city_2018_provisional.geojson.json`: source, processing, boundary status and checksum metadata.
- `data/raw/worldpop_blantyre_2025_100m.tif`: clipped modelled population raster.
- `data/raw/worldpop_blantyre_2025_100m.tif.json`: request details, returned population/area summary and checksum.
- `data/raw/landsat_scene_discovery_2025-09-01_2025-11-30.json`: scene discovery metadata and asset links with query strings removed.\n- `data/processed/landsat_scene_selection_2025-09-01_2025-11-30.json`: selected and rejected scene candidates, selection criteria and source discovery checksum.

The script does not download Landsat imagery. Scene candidates must be reviewed for acquisition date, footprint, platform, processing level, pixel QA, valid-pixel coverage and seasonal comparability before downloading.

## Next processing gate

1. Inspect the WorldPop raster CRS, bounds, NoData, units, valid pixels and checksum.
2. Compare its reported total with a raster-derived sum. Preserve NoData and document differences.
3. Review Landsat scene footprints and required assets. Scene-level cloud cover does not replace pixel-level QA.
4. Select comparable scenes with a documented seasonal rationale.
5. Download only selected scenes and preserve source metadata and checksums.
6. Run analysis-readiness and ward-boundary reconciliation checks before producing any ward-level outputs.

All raw and processed outputs stay local. Do not commit raster imagery, source archives or restricted data to the public repository.
