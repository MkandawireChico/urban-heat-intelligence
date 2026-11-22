"""Tests for the CSV validation CLI command."""

import json

from heatadapt.validation import main


def test_inspect_csv_command_reports_key_duplicates(tmp_path, capsys) -> None:
    path = tmp_path / "ward-data.csv"
    path.write_text("ward_id,population\n01,100\n01,120\n", encoding="utf-8")

    exit_code = main([
        "inspect-csv",
        str(path),
        "--required-column",
        "ward_id",
        "--required-column",
        "population",
        "--key-column",
        "ward_id",
    ])
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert output["valid_csv_structure"] is False
    assert output["duplicate_key_count"] == 1
    assert len(output["sha256"]) == 64


def test_inspect_csv_command_returns_nonzero_for_missing_required_column(
    tmp_path, capsys
) -> None:
    path = tmp_path / "partial.csv"
    path.write_text("ward_id\n01\n", encoding="utf-8")

    exit_code = main([
        "inspect-csv",
        str(path),
        "--required-column",
        "population",
    ])
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert output["valid_csv_structure"] is False
    assert output["missing_required_columns"] == ["population"]


def test_inspect_worldpop_raster_command_reports_file_hash_and_review_gate(
    tmp_path, capsys
) -> None:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    path = tmp_path / "population.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
        nodata=-99999.0,
    ) as dataset:
        dataset.write(np.array([[10.0, 0.0], [5.0, -99999.0]], dtype="float32"), 1)

    exit_code = main([
        "inspect-worldpop-raster",
        str(path),
        "--expected-total-population",
        "15",
        "--expected-bounds",
        "33.699",
        "-15.803",
        "33.704",
        "-15.799",
    ])
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert output["valid_raster_structure"] is True
    assert output["decision_gate"] == "review_required"
    assert output["population_sum_people"] == 15.0
    assert output["overlaps_expected_bounds"] is True
    assert len(output["file_sha256"]) == 64


def test_inspect_worldpop_raster_command_returns_hold_for_all_nodata(
    tmp_path, capsys
) -> None:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    path = tmp_path / "empty-population.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=1,
        height=1,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
        nodata=-99999.0,
    ) as dataset:
        dataset.write(np.array([[-99999.0]], dtype="float32"), 1)

    exit_code = main(["inspect-worldpop-raster", str(path)])
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert output["valid_raster_structure"] is False
    assert output["decision_gate"] == "hold"
    assert output["valid_pixel_count"] == 0
