from __future__ import annotations

import hashlib
import json

import numpy as np
import rasterio
from rasterio.transform import from_origin

from heatadapt.sentinel2_processing import OUTPUT_NODATA, process_sentinel2_ndvi


def _write_band(path, values, *, dtype="uint16", transform=None):
    array = np.asarray(values, dtype=dtype)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=array.shape[0],
        width=array.shape[1],
        count=1,
        dtype=dtype,
        crs="EPSG:32736",
        transform=transform or from_origin(35, -15, 10, 10),
        nodata=0 if dtype != "uint8" else 0,
    ) as dataset:
        dataset.write(array, 1)


def _scene(tmp_path, *, red_offset=0.0, nir_offset=0.0):
    scene_dir = tmp_path / "scene-1"
    scene_dir.mkdir()
    _write_band(scene_dir / "red_b04.tif", [[2000, 2000], [2000, 2000]])
    _write_band(scene_dir / "nir_b08.tif", [[6000, 6000], [6000, 6000]])
    for filename, offset in (("red_b04.tif", red_offset), ("nir_b08.tif", nir_offset)):
        with rasterio.open(scene_dir / filename, "r+") as dataset:
            dataset.scales = (0.0001,)
            dataset.offsets = (offset,)
    _write_band(scene_dir / "scene_classification_scl.tif", [[4, 9], [6, 3]], dtype="uint8")
    assets = {}
    for key, filename in (
        ("B04", "red_b04.tif"),
        ("B08", "nir_b08.tif"),
        ("SCL", "scene_classification_scl.tif"),
    ):
        path = scene_dir / filename
        assets[key] = {"file": filename, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    metadata = {
        "record_type": "sentinel2_scene_asset_download",
        "scene": {"item_id": "scene-1", "acquired_at": "2025-10-01T00:00:00Z"},
        "assets": assets,
    }
    (scene_dir / "scene_metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    return scene_dir


def test_sentinel2_ndvi_uses_red_nir_and_masks_scl_cloud_shadow(tmp_path):
    scene = _scene(tmp_path)
    output = tmp_path / "ndvi.tif"

    report = process_sentinel2_ndvi(scene, output)

    with rasterio.open(output) as dataset:
        result = dataset.read(1)
        assert dataset.tags(1)["quantity"] == "sentinel2_ndvi"
    assert np.isclose(result[0, 0], 0.5)
    assert result[0, 1] == OUTPUT_NODATA
    assert result[1, 0] == 0.5
    assert result[1, 1] == OUTPUT_NODATA
    assert report["processing"]["valid_pixels"] == 2
    assert report["processing"]["valid_pixel_fraction"] == 0.5
    assert report["status"] == "review_required"


def test_sentinel2_ndvi_rejects_asset_checksum_mismatch(tmp_path):
    scene = _scene(tmp_path)
    with (scene / "red_b04.tif").open("ab") as stream:
        stream.write(b"tamper")

    try:
        process_sentinel2_ndvi(scene, tmp_path / "ndvi.tif")
    except ValueError as error:
        assert "does not verify" in str(error)
    else:
        raise AssertionError("Expected checksum mismatch to be rejected")


def test_sentinel2_ndvi_holds_when_valid_pixel_fraction_is_too_low(tmp_path):
    scene = _scene(tmp_path)

    try:
        process_sentinel2_ndvi(scene, tmp_path / "ndvi.tif", minimum_valid_pixel_fraction=0.75)
    except ValueError as error:
        assert "below required" in str(error)
    else:
        raise AssertionError("Expected valid-pixel support threshold to hold the scene")


def test_sentinel2_ndvi_protects_existing_output(tmp_path):
    scene = _scene(tmp_path)
    output = tmp_path / "ndvi.tif"
    output.write_bytes(b"existing")

    try:
        process_sentinel2_ndvi(scene, output)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Expected existing output to be protected")


def test_sentinel2_ndvi_applies_per_band_reflectance_offsets(tmp_path):
    scene = _scene(tmp_path, red_offset=-0.1, nir_offset=-0.1)
    output = tmp_path / "ndvi-offset.tif"

    report = process_sentinel2_ndvi(scene, output)

    with rasterio.open(output) as dataset:
        result = dataset.read(1)
    assert np.isclose(result[0, 0], (0.5 - 0.1) / (0.1 + 0.5))
    assert report["source"]["reflectance_metadata"]["B04"] == {"scale": 0.0001, "offset": -0.1}
    assert report["source"]["reflectance_metadata"]["B08"] == {"scale": 0.0001, "offset": -0.1}
