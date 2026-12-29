from __future__ import annotations

import hashlib
import json

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from heatadapt.landsat_processing import process_landsat_surface_temperature


def _write_asset(path, values, *, transform=None):
    array = np.asarray(values, dtype="uint16")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype="uint16",
        crs="EPSG:32736",
        transform=transform or from_origin(500000, 8240000, 30, 30),
        nodata=0 if path.name == "lwir11.tif" else None,
    ) as dataset:
        dataset.write(array, 1)


def _write_scene_metadata(scene):
    assets = {
        "lwir11": "lwir11.tif",
        "qa_pixel": "qa_pixel.tif",
        "qa_radsat": "qa_radsat.tif",
        "qa": "st_qa.tif",
    }
    records = {}
    for key, filename in assets.items():
        path = scene / filename
        records[key] = {
            "file": filename,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    (scene / "scene_metadata.json").write_text(
        json.dumps(
            {
                "record_type": "landsat_scene_asset_download",
                "scene": {
                    "item_id": scene.name,
                    "acquired_at": "2025-10-15T07:40:00Z",
                    "platform": "landsat-8",
                    "cloud_cover_percent": 8.2,
                    "processing_level": "L2SP",
                },
                "assets": records,
            }
        ),
        encoding="utf-8",
    )


def _scene(tmp_path):
    scene = tmp_path / "scene"
    scene.mkdir()
    _write_asset(scene / "lwir11.tif", [[44947, 44947], [44947, 44947]])
    _write_asset(scene / "qa_pixel.tif", [[0, 1 << 3], [0, 0]])
    _write_asset(scene / "qa_radsat.tif", [[0, 0], [1 << 11, 0]])
    _write_asset(scene / "st_qa.tif", [[100, 100], [100, 300]])
    _write_scene_metadata(scene)
    return scene


def test_processing_converts_temperature_and_masks_pixel_qa(tmp_path):
    scene = _scene(tmp_path)
    output = tmp_path / "lst.tif"

    metadata = process_landsat_surface_temperature(scene, output)

    with rasterio.open(output) as dataset:
        values = dataset.read(1, masked=True)
        assert values[0, 0] == pytest.approx(29.4797, abs=0.001)
        assert np.ma.getmaskarray(values).tolist() == [[False, True], [True, True]]
        assert dataset.tags(1)["units"] == "degrees_Celsius"
        assert dataset.tags(1)["quantity"] == "satellite_land_surface_temperature"

    assert metadata["output"]["valid_pixels"] == 1
    assert metadata["output"]["total_pixels"] == 4
    assert metadata["output"]["valid_pixel_fraction"] == pytest.approx(0.25)
    assert metadata["output"]["minimum_celsius"] == pytest.approx(29.4797, abs=0.001)
    assert metadata["output"]["maximum_celsius"] == pytest.approx(29.4797, abs=0.001)
    assert metadata["quality_control"]["qa_radsat_excluded_bits"] == [11]
    assert metadata["quality_control"]["qa_radsat_bit_11_meaning"] == "terrain_occlusion"
    assert len(metadata["output"]["sha256"]) == 64


def test_processing_does_not_treat_landsat_8_9_bit_9_as_dropped_pixel(tmp_path):
    scene = _scene(tmp_path)
    _write_asset(scene / "qa_radsat.tif", [[1 << 9, 1 << 9], [1 << 9, 1 << 9]])
    _write_scene_metadata(scene)
    output = tmp_path / "lst-bit-9.tif"

    metadata = process_landsat_surface_temperature(scene, output)

    assert metadata["output"]["valid_pixels"] == 2
    assert metadata["quality_control"]["qa_radsat_excluded_bits"] == [11]


def test_processing_rejects_mismatched_qa_grid(tmp_path):
    scene = _scene(tmp_path)
    _write_asset(
        scene / "qa_radsat.tif",
        [[0, 0], [0, 0]],
        transform=from_origin(500030, 8240000, 30, 30),
    )
    _write_scene_metadata(scene)

    with pytest.raises(ValueError, match="qa_radsat grid"):
        process_landsat_surface_temperature(scene, tmp_path / "lst.tif")


def test_processing_requires_all_four_quality_assets(tmp_path):
    scene = tmp_path / "scene"
    scene.mkdir()
    _write_asset(scene / "lwir11.tif", [[44947]])

    with pytest.raises(FileNotFoundError, match="qa_pixel.tif"):
        process_landsat_surface_temperature(scene, tmp_path / "lst.tif")


def test_processing_refuses_to_overwrite_output(tmp_path):
    scene = _scene(tmp_path)
    output = tmp_path / "lst.tif"
    output.write_bytes(b"existing output")

    with pytest.raises(FileExistsError, match="already exists"):
        process_landsat_surface_temperature(scene, output)


def test_processing_records_input_checksums(tmp_path):
    scene = _scene(tmp_path)
    output = tmp_path / "lst.tif"
    metadata = process_landsat_surface_temperature(scene, output)
    for name, filename in (
        ("surface_temperature", "lwir11.tif"),
        ("qa_pixel", "qa_pixel.tif"),
        ("qa_radsat", "qa_radsat.tif"),
        ("st_qa", "st_qa.tif"),
    ):
        expected = hashlib.sha256((scene / filename).read_bytes()).hexdigest()
        assert metadata["inputs"][name]["sha256"] == expected
    sidecar = json.loads((tmp_path / "lst.tif.json").read_text(encoding="utf-8"))
    assert sidecar["record_type"] == "landsat_surface_temperature_processing"


def test_processing_rejects_non_positive_uncertainty_threshold(tmp_path):
    scene = _scene(tmp_path)
    with pytest.raises(ValueError, match="positive"):
        process_landsat_surface_temperature(
            scene,
            tmp_path / "lst.tif",
            maximum_uncertainty_kelvin=0,
        )


def test_processing_rejects_asset_bytes_not_matching_download_manifest(tmp_path):
    scene = _scene(tmp_path)
    _write_asset(scene / "qa_pixel.tif", [[0, 0], [0, 0]])

    with pytest.raises(ValueError, match="does not verify downloaded asset qa_pixel.tif"):
        process_landsat_surface_temperature(scene, tmp_path / "lst.tif")


def test_processing_requires_scene_metadata(tmp_path):
    scene = _scene(tmp_path)
    (scene / "scene_metadata.json").unlink()

    with pytest.raises(FileNotFoundError, match="scene_metadata.json is required"):
        process_landsat_surface_temperature(scene, tmp_path / "lst.tif")
