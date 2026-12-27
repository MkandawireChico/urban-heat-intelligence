from __future__ import annotations

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from heatadapt.composite import median_composite


def _write(path, values, *, transform=None, nodata=-9999.0):
    array = np.asarray(values, dtype="float32")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype="float32",
        crs="EPSG:32636",
        transform=transform or from_origin(0, 2, 1, 1),
        nodata=nodata,
    ) as dataset:
        dataset.write(array, 1)


def test_median_composite_preserves_valid_observation_counts(tmp_path):
    first = tmp_path / "first.tif"
    second = tmp_path / "second.tif"
    third = tmp_path / "third.tif"
    _write(first, [[10, 20], [30, -9999]])
    _write(second, [[20, -9999], [40, -9999]])
    _write(third, [[30, 40], [-9999, -9999]])
    median = tmp_path / "median.tif"
    counts = tmp_path / "counts.tif"

    summary = median_composite([first, second, third], median, counts)

    with rasterio.open(median) as dataset:
        values = dataset.read(1, masked=True)
        assert values[0, 0] == 20
        assert values[0, 1] == 30
        assert values[1, 0] == 35
        assert values.mask[1, 1]
        assert dataset.crs.to_string() == "EPSG:32636"
    with rasterio.open(counts) as dataset:
        assert dataset.read(1).tolist() == [[3, 2], [2, 0]]

    assert summary["input_count"] == 3
    assert summary["valid_pixels"] == 3
    assert summary["zero_observation_pixels"] == 1


def test_rejects_misaligned_input_grids(tmp_path):
    first = tmp_path / "first.tif"
    second = tmp_path / "second.tif"
    _write(first, [[1, 2], [3, 4]])
    _write(second, [[1, 2], [3, 4]], transform=from_origin(1, 2, 1, 1))

    with pytest.raises(ValueError, match="does not match"):
        median_composite([first, second], tmp_path / "median.tif", tmp_path / "count.tif")


def test_requires_explicit_nodata_metadata(tmp_path):
    first = tmp_path / "first.tif"
    second = tmp_path / "second.tif"
    _write(first, [[1, 2], [3, 4]], nodata=None)
    _write(second, [[1, 2], [3, 4]])

    with pytest.raises(ValueError, match="declare nodata"):
        median_composite([first, second], tmp_path / "median.tif", tmp_path / "count.tif")


def test_requires_two_input_scenes(tmp_path):
    source = tmp_path / "single.tif"
    _write(source, [[1, 2], [3, 4]])

    with pytest.raises(ValueError, match="At least two"):
        median_composite([source], tmp_path / "median.tif", tmp_path / "count.tif")


def test_composite_records_input_checksums_and_uses_windowed_processing(tmp_path):
    import hashlib
    import json

    first = tmp_path / "scene-one.tif"
    second = tmp_path / "scene-two.tif"
    _write(first, [[10, 20], [30, -9999]])
    _write(second, [[20, 30], [40, -9999]])
    with rasterio.open(first, "r+") as dataset:
        dataset.update_tags(acquired_at="2025-10-15T07:45:00Z", source_scene_id="scene-one")
    with rasterio.open(second, "r+") as dataset:
        dataset.update_tags(acquired_at="2025-10-31T07:45:00Z", source_scene_id="scene-two")

    median = tmp_path / "median.tif"
    counts = tmp_path / "counts.tif"
    summary = median_composite([first, second], median, counts)

    assert summary["processing_mode"] == "native_block_windows"
    assert (
        summary["input_provenance"][0]["sha256"] == hashlib.sha256(first.read_bytes()).hexdigest()
    )
    assert summary["input_provenance"][1]["source_scene_id"] == "scene-two"
    with rasterio.open(median) as dataset:
        assert dataset.tags(1)["processing_mode"] == "native_block_windows"
        provenance = json.loads(dataset.tags(1)["input_provenance_json"])
        assert provenance[0]["acquired_at"] == "2025-10-15T07:45:00Z"
        assert dataset.read(1).tolist() == [[15.0, 25.0], [35.0, -9999.0]]


def test_rejects_duplicate_input_paths(tmp_path):
    source = tmp_path / "same.tif"
    _write(source, [[1, 2], [3, 4]])

    with pytest.raises(ValueError, match="unique"):
        median_composite(
            [source, source],
            tmp_path / "median.tif",
            tmp_path / "count.tif",
        )


def test_minimum_observations_masks_pixels_below_threshold_but_keeps_counts(tmp_path):
    first = tmp_path / "first.tif"
    second = tmp_path / "second.tif"
    third = tmp_path / "third.tif"
    _write(first, [[10, 20], [30, -9999]])
    _write(second, [[20, -9999], [40, -9999]])
    _write(third, [[30, 40], [-9999, -9999]])
    median = tmp_path / "median.tif"
    counts = tmp_path / "counts.tif"

    summary = median_composite(
        [first, second, third],
        median,
        counts,
        minimum_observations=2,
    )

    with rasterio.open(median) as dataset:
        result = dataset.read(1, masked=True)
        assert result[0, 0] == 20
        assert result[0, 1] == 30
        assert not result.mask[1, 0]
        assert result.mask[1, 1]
        assert dataset.tags(1)["minimum_observations"] == "2"
    with rasterio.open(counts) as dataset:
        assert dataset.read(1).tolist() == [[3, 2], [2, 0]]
    assert summary["valid_pixels"] == 3
    assert summary["insufficient_observation_pixels"] == 1
    assert summary["valid_fraction"] == 0.75


def test_minimum_observations_must_be_within_input_count(tmp_path):
    first = tmp_path / "first.tif"
    second = tmp_path / "second.tif"
    _write(first, [[1]])
    _write(second, [[2]])

    with pytest.raises(ValueError, match="minimum_observations"):
        median_composite(
            [first, second],
            tmp_path / "median.tif",
            tmp_path / "count.tif",
            minimum_observations=3,
        )


def test_median_composite_preserves_measurement_semantics(tmp_path):
    first = tmp_path / "first-lst.tif"
    second = tmp_path / "second-lst.tif"
    _write(first, [[30, 31], [32, 33]])
    _write(second, [[31, 32], [33, 34]])
    for path in (first, second):
        with rasterio.open(path, "r+") as dataset:
            dataset.update_tags(
                1,
                units="degrees_Celsius",
                quantity="satellite_land_surface_temperature",
                source_product="Landsat Collection 2 Level-2",
            )
    median_composite(
        [first, second],
        tmp_path / "median.tif",
        tmp_path / "counts.tif",
    )
    with rasterio.open(tmp_path / "median.tif") as dataset:
        tags = dataset.tags(1)
        assert tags["units"] == "degrees_Celsius"
        assert tags["quantity"] == "satellite_land_surface_temperature"
        assert tags["source_product"] == "Landsat Collection 2 Level-2"
