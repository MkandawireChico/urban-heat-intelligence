from __future__ import annotations

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from heatadapt.lst_alignment import aggregate_landsat_lst_to_grid


def _write_lst(path, values, *, transform=None, crs="EPSG:32736", nodata=-9999.0):
    array = np.asarray(values, dtype="float32")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype="float32",
        crs=crs,
        transform=transform or from_origin(788000, 8253000, 30, 30),
        nodata=nodata,
    ) as dataset:
        dataset.write(array, 1)
        dataset.update_tags(
            acquired_at="2025-09-14T08:30:00Z",
            source_scene_id="LC08_TEST_SCENE",
        )
        dataset.update_tags(
            1,
            units="degrees_Celsius",
            quantity="satellite_land_surface_temperature",
        )


def _write_grid(path, *, width=2, height=2, pixel_size=60, crs="EPSG:32736"):
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=1,
        dtype="uint8",
        crs=crs,
        transform=from_origin(788000, 8253000, pixel_size, pixel_size),
    ) as dataset:
        dataset.write(np.zeros((height, width), dtype="uint8"), 1)


def test_aggregates_lst_and_reports_valid_source_support(tmp_path):
    source = tmp_path / "lst.tif"
    target = tmp_path / "analysis_grid.tif"
    output = tmp_path / "lst_aggregated.tif"
    values = np.array(
        [[-9999, 22, 30, 32], [24, 26, 34, 36], [40, 42, 50, 52], [44, 46, 54, 56]],
        dtype="float32",
    )
    _write_lst(source, values)
    _write_grid(target)

    report = aggregate_landsat_lst_to_grid(source, target, output)

    assert report["method"].startswith("GDAL average")
    assert report["target_valid_pixels"] == 4
    assert report["target_cells_with_any_valid_support"] == 4
    with rasterio.open(output) as aggregated:
        result = aggregated.read(1)
        assert result[0, 0] == pytest.approx(24.0)
        assert result[0, 1] == pytest.approx(33.0)
        assert result[1, 0] == pytest.approx(43.0)
        assert result[1, 1] == pytest.approx(53.0)
        assert aggregated.tags(1)["aggregation"] == "average"
        assert aggregated.tags()["source_scene_id"] == "LC08_TEST_SCENE"
    coverage_path = tmp_path / "lst_aggregated_valid_fraction.tif"
    with rasterio.open(coverage_path) as coverage:
        assert coverage.read(1)[0, 0] == pytest.approx(0.75)
        assert coverage.read(1)[1, 1] == pytest.approx(1.0)
        assert coverage.tags(1)["units"] == "fraction"
    sidecar = tmp_path / "lst_aggregated.tif.json"
    assert sidecar.exists()


def test_operator_threshold_masks_cells_below_valid_support(tmp_path):
    source = tmp_path / "lst.tif"
    target = tmp_path / "analysis_grid.tif"
    output = tmp_path / "lst_aggregated.tif"
    values = np.full((4, 4), 30.0, dtype="float32")
    values[0, 0] = -9999
    _write_lst(source, values)
    _write_grid(target)

    report = aggregate_landsat_lst_to_grid(source, target, output, minimum_valid_fraction=0.8)

    assert report["target_cells_with_any_valid_support"] == 4
    assert report["target_valid_pixels"] == 3
    with rasterio.open(output) as aggregated:
        assert aggregated.read(1)[0, 0] == -9999
        assert aggregated.read_masks(1)[0, 0] == 0
        assert aggregated.read(1)[0, 1] == pytest.approx(30.0)


def test_rejects_target_grid_finer_than_landsat_source(tmp_path):
    source = tmp_path / "lst.tif"
    target = tmp_path / "fine_grid.tif"
    _write_lst(source, np.full((4, 4), 30.0))
    _write_grid(target, width=8, height=8, pixel_size=15)

    with pytest.raises(ValueError, match="finer than the Landsat source"):
        aggregate_landsat_lst_to_grid(source, target, tmp_path / "out.tif")


def test_rejects_target_grid_outside_source_footprint(tmp_path):
    source = tmp_path / "lst.tif"
    target = tmp_path / "outside_grid.tif"
    _write_lst(source, np.full((4, 4), 30.0))
    with rasterio.open(
        target,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="uint8",
        crs="EPSG:32736",
        transform=from_origin(788120, 8253000, 60, 60),
    ) as dataset:
        dataset.write(np.zeros((2, 2), dtype="uint8"), 1)

    with pytest.raises(ValueError, match="extends beyond"):
        aggregate_landsat_lst_to_grid(source, target, tmp_path / "out.tif")


def test_rejects_non_celsius_or_non_lst_source(tmp_path):
    source = tmp_path / "other.tif"
    target = tmp_path / "analysis_grid.tif"
    _write_lst(source, np.full((4, 4), 30.0))
    _write_grid(target)
    with rasterio.open(source, "r+") as dataset:
        dataset.update_tags(1, units="kelvin")

    with pytest.raises(ValueError, match="degrees_Celsius"):
        aggregate_landsat_lst_to_grid(source, target, tmp_path / "out.tif")


def test_rejects_invalid_coverage_threshold(tmp_path):
    with pytest.raises(ValueError, match="minimum_valid_fraction"):
        aggregate_landsat_lst_to_grid(
            tmp_path / "missing.tif",
            tmp_path / "missing_grid.tif",
            tmp_path / "out.tif",
            minimum_valid_fraction=0,
        )


def test_landsat_aggregation_cli_writes_outputs_and_report(tmp_path):
    source = tmp_path / "lst.tif"
    target = tmp_path / "analysis_grid.tif"
    output = tmp_path / "lst_aggregated.tif"
    _write_lst(source, np.full((4, 4), 31.0))
    _write_grid(target)

    from heatadapt.validation import main

    exit_code = main(
        [
            "aggregate-lst-to-grid",
            str(source),
            str(target),
            str(output),
            "--minimum-valid-fraction",
            "0.75",
        ]
    )

    assert exit_code == 0
    assert output.exists()
    assert (tmp_path / "lst_aggregated_valid_fraction.tif").exists()
    assert (tmp_path / "lst_aggregated.tif.json").exists()


def test_rejects_target_grid_finer_in_one_dimension_even_when_area_is_coarser(tmp_path):
    source = tmp_path / "lst.tif"
    target = tmp_path / "anisotropic_grid.tif"
    _write_lst(source, np.full((4, 4), 30.0))
    with rasterio.open(
        target,
        "w",
        driver="GTiff",
        width=4,
        height=1,
        count=1,
        dtype="uint8",
        crs="EPSG:32736",
        transform=from_origin(788000, 8253000, 15, 60),
    ) as dataset:
        dataset.write(np.zeros((1, 4), dtype="uint8"), 1)

    with pytest.raises(ValueError, match="finer than the Landsat source"):
        aggregate_landsat_lst_to_grid(source, target, tmp_path / "out.tif")


def test_holds_when_no_source_temperature_pixels_are_valid(tmp_path):
    source = tmp_path / "lst.tif"
    target = tmp_path / "analysis_grid.tif"
    _write_lst(source, np.full((4, 4), -9999.0))
    _write_grid(target)

    with pytest.raises(ValueError, match="no valid temperature pixels"):
        aggregate_landsat_lst_to_grid(source, target, tmp_path / "out.tif")
