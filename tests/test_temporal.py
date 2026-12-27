from __future__ import annotations

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from heatadapt.temporal import compare_lst_periods


def _write(path, values, *, quantity="satellite_land_surface_temperature"):
    array = np.asarray(values)
    nodata = 0 if np.issubdtype(array.dtype, np.unsignedinteger) else -9999
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype=array.dtype,
        crs="EPSG:32736",
        transform=from_origin(0, 200, 100, 100),
        nodata=nodata,
    ) as ds:
        ds.write(array, 1)
        ds.update_tags(1, units="degrees_Celsius", quantity=quantity)


def _inputs(tmp_path):
    paths = [
        tmp_path / name for name in ("base.tif", "base_count.tif", "comp.tif", "comp_count.tif")
    ]
    _write(paths[0], [[30.0, 31.0], [32.0, -9999.0]])
    _write(paths[1], np.array([[3, 3], [1, 0]], dtype="uint16"))
    _write(paths[2], [[32.0, 30.0], [33.0, 34.0]])
    _write(paths[3], np.array([[3, 2], [3, 3]], dtype="uint16"))
    return paths


def _run(paths, tmp_path):
    return compare_lst_periods(
        *paths,
        tmp_path / "delta.tif",
        baseline_start="2020-06-01",
        baseline_end="2020-08-31",
        comparison_start="2024-06-01",
        comparison_end="2024-08-31",
        minimum_observations=2,
    )


def test_period_comparison_uses_comparison_minus_baseline_and_joint_support(tmp_path):
    paths = _inputs(tmp_path)
    result = _run(paths, tmp_path)
    with rasterio.open(tmp_path / "delta.tif") as ds:
        values = ds.read(1, masked=True)
        assert values[0, 0] == 2
        assert values[0, 1] == -1
        assert values.mask[1, 0]
        assert values.mask[1, 1]
        assert ds.tags(1)["direction"] == "comparison_minus_baseline"
    assert result["valid_comparison_pixels"] == 2
    assert result["baseline_only_support_pixels"] == 0
    assert result["comparison_only_support_pixels"] == 2
    assert result["status"] == "review_required"


def test_rejects_different_calendar_months(tmp_path):
    paths = _inputs(tmp_path)
    with pytest.raises(ValueError, match="same calendar months"):
        compare_lst_periods(
            *paths,
            tmp_path / "delta.tif",
            baseline_start="2020-01-01",
            baseline_end="2020-03-31",
            comparison_start="2024-06-01",
            comparison_end="2024-08-31",
            minimum_observations=1,
        )


def test_rejects_grid_mismatch(tmp_path):
    paths = _inputs(tmp_path)
    _write(paths[3], np.array([[2]], dtype="uint16"))
    with pytest.raises(ValueError, match="exact grid"):
        _run(paths, tmp_path)


def test_rejects_non_lst_input_tags(tmp_path):
    paths = _inputs(tmp_path)
    _write(paths[2], [[1.0, 2.0], [3.0, 4.0]], quantity="air_temperature")
    with pytest.raises(ValueError, match="tagged as Celsius"):
        _run(paths, tmp_path)


def test_rejects_overlapping_periods(tmp_path):
    paths = _inputs(tmp_path)
    with pytest.raises(ValueError, match="must not overlap"):
        compare_lst_periods(
            *paths,
            tmp_path / "delta.tif",
            baseline_start="2020-06-01",
            baseline_end="2024-08-31",
            comparison_start="2024-06-01",
            comparison_end="2024-08-31",
            minimum_observations=1,
        )


def test_refuses_to_overwrite_existing_delta_without_force(tmp_path):
    paths = _inputs(tmp_path)
    output = tmp_path / "delta.tif"
    output.write_text("preserve existing output")
    with pytest.raises(FileExistsError, match="overwrite"):
        compare_lst_periods(
            *paths,
            output,
            baseline_start="2020-06-01",
            baseline_end="2020-08-31",
            comparison_start="2024-06-01",
            comparison_end="2024-08-31",
            minimum_observations=2,
        )
    assert output.read_text() == "preserve existing output"
