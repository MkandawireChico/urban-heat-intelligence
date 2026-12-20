from __future__ import annotations

import pytest

from heatadapt.sentinel2_download import download_sentinel2_scene_assets


def test_sentinel2_downloader_requires_all_analysis_assets(tmp_path):
    with pytest.raises(ValueError, match="B04, B08, SCL"):
        download_sentinel2_scene_assets(
            {"item_id": "S1", "assets": {"B04": "https://example.org/red.tif"}},
            tmp_path,
        )


def test_sentinel2_downloader_rejects_non_https_asset_before_signing(tmp_path):
    scene = {
        "item_id": "S1",
        "assets": {
            "B04": "http://example.org/red.tif",
            "B08": "https://example.org/nir.tif",
            "SCL": "https://example.org/scl.tif",
        },
    }
    with pytest.raises(ValueError, match="HTTPS"):
        download_sentinel2_scene_assets(scene, tmp_path)


def test_sentinel2_downloader_rejects_unsafe_scene_directory(tmp_path):
    scene = {
        "item_id": "../escape",
        "assets": {
            "B04": "https://example.org/red.tif",
            "B08": "https://example.org/nir.tif",
            "SCL": "https://example.org/scl.tif",
        },
    }
    with pytest.raises(ValueError, match="safe directory"):
        download_sentinel2_scene_assets(scene, tmp_path)
