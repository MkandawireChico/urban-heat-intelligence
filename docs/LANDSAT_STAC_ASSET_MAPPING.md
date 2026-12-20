# Planetary Computer Landsat asset-key mapping

The `landsat-c2-l2` STAC collection exposes the Landsat Collection 2 Level-2 surface-temperature uncertainty band through the STAC asset key `qa`. The downloaded raster is the ST_QA product. The downloader stores it locally as `st_qa.tif` so the processing command uses a stable descriptive filename.

The other required asset keys are `lwir11` for ST_B10, `qa_pixel` for pixel QA and `qa_radsat` for saturation QA.

Default download:

```powershell
heatadapt-download-landsat --scenes data/raw/landsat_scene_discovery_2025-09-01_2025-11-30.json --scene-id SCENE_ITEM_ID --output-dir data/raw/landsat
```

The downloader records the original STAC asset key and source URL without signed query tokens. It records the local filename and SHA-256 checksum. The processing command reads the resulting `lwir11.tif`, `qa_pixel.tif`, `qa_radsat.tif` and `st_qa.tif` files.

Do not pass `st_qa` as a Planetary Computer asset key unless the selected STAC item explicitly exposes such a key. Use the actual key returned in the discovery JSON.
