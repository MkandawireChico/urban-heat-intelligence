from __future__ import annotations

import json

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from heatadapt.trend import calculate_lst_trend


def _raster(path, values, *, count=False):
    array = np.asarray(values)
    nodata = 0 if count else -9999.0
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
    ) as dataset:
        dataset.write(array, 1)
        if not count:
            dataset.update_tags(
                1, units="degrees_Celsius", quantity="satellite_land_surface_temperature"
            )


def _manifest(tmp_path, *, missing=False):
    periods = []
    years = [2019, 2020, 2021, 2022]
    for index, year in enumerate(years):
        lst = tmp_path / f"lst-{year}.tif"
        count = tmp_path / f"count-{year}.tif"
        values = np.array([[30 + index, 31 - index], [32 + 2 * index, 35]], dtype="float32")
        if missing and index == 1:
            values[0, 0] = -9999
        _raster(lst, values)
        _raster(count, np.full((2, 2), 3, dtype="uint16"), count=True)
        periods.append(
            {
                "year": year,
                "start_date": f"{year}-06-01",
                "end_date": f"{year}-08-31",
                "lst_path": lst.name,
                "count_path": count.name,
            }
        )
    path = tmp_path / "trend-manifest.json"
    path.write_text(json.dumps({"periods": periods}))
    return path


def test_calculates_pixel_slopes_and_support_counts(tmp_path):
    manifest = _manifest(tmp_path)
    slope, years, r2 = (tmp_path / name for name in ("slope.tif", "years.tif", "r2.tif"))
    report = calculate_lst_trend(
        manifest,
        slope,
        years,
        r2,
        minimum_observations=2,
        minimum_years=3,
    )
    with rasterio.open(slope) as dataset:
        values = dataset.read(1, masked=True)
        assert values[0, 0] == pytest.approx(1.0)
        assert values[0, 1] == pytest.approx(-1.0)
        assert dataset.tags(1)["units"] == "degrees_Celsius_per_year"
    with rasterio.open(years) as dataset:
        assert dataset.read(1)[0, 0] == 4
    with rasterio.open(r2) as dataset:
        assert dataset.read(1)[0, 0] == pytest.approx(1.0)
    assert report["valid_trend_pixels"] == 4
    assert report["status"] == "review_required"


def test_pixel_needs_minimum_number_of_supported_years(tmp_path):
    manifest = _manifest(tmp_path, missing=True)
    # All annual composites have valid counts, but the LST NoData mask excludes one year.
    slope = tmp_path / "slope.tif"
    years = tmp_path / "years.tif"
    r2 = tmp_path / "r2.tif"
    report = calculate_lst_trend(
        manifest,
        slope,
        years,
        r2,
        minimum_observations=2,
        minimum_years=4,
    )
    with rasterio.open(years) as dataset:
        assert dataset.read(1)[0, 0] == 0
        assert dataset.read(1)[0, 1] == 4
    assert report["valid_trend_pixels"] == 3


def test_rejects_mismatched_calendar_months(tmp_path):
    manifest = _manifest(tmp_path)
    data = json.loads(manifest.read_text())
    data["periods"][1]["start_date"] = "2020-07-01"
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="same calendar months"):
        calculate_lst_trend(
            manifest,
            tmp_path / "slope.tif",
            tmp_path / "years.tif",
            tmp_path / "r2.tif",
            minimum_observations=1,
        )


def test_rejects_fewer_than_three_periods(tmp_path):
    manifest = _manifest(tmp_path)
    data = json.loads(manifest.read_text())
    data["periods"] = data["periods"][:2]
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="At least three"):
        calculate_lst_trend(
            manifest,
            tmp_path / "slope.tif",
            tmp_path / "years.tif",
            tmp_path / "r2.tif",
            minimum_observations=1,
        )


def test_rejects_stale_manifest_checksum(tmp_path):
    manifest = _manifest(tmp_path)
    data = json.loads(manifest.read_text())
    data["periods"][0]["lst_sha256"] = "0" * 64
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="checksum mismatch"):
        calculate_lst_trend(
            manifest,
            tmp_path / "slope.tif",
            tmp_path / "years.tif",
            tmp_path / "r2.tif",
            minimum_observations=1,
        )


def test_refuses_to_overwrite_outputs(tmp_path):
    manifest = _manifest(tmp_path)
    slope = tmp_path / "slope.tif"
    slope.write_text("preserve")
    with pytest.raises(FileExistsError):
        calculate_lst_trend(
            manifest,
            slope,
            tmp_path / "years.tif",
            tmp_path / "r2.tif",
            minimum_observations=1,
        )
    assert slope.read_text() == "preserve"
