"""Tests for the CSV validation CLI command."""

import json

from heatadapt.validation import main


def test_inspect_csv_command_reports_key_duplicates(tmp_path, capsys) -> None:
    path = tmp_path / "ward-data.csv"
    path.write_text("ward_id,population\n01,100\n01,120\n", encoding="utf-8")

    exit_code = main(
        [
            "inspect-csv",
            str(path),
            "--required-column",
            "ward_id",
            "--required-column",
            "population",
            "--key-column",
            "ward_id",
        ]
    )
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert output["valid_csv_structure"] is False
    assert output["duplicate_key_count"] == 1
    assert len(output["sha256"]) == 64


def test_inspect_csv_command_returns_nonzero_for_missing_required_column(tmp_path, capsys) -> None:
    path = tmp_path / "partial.csv"
    path.write_text("ward_id\n01\n", encoding="utf-8")

    exit_code = main(
        [
            "inspect-csv",
            str(path),
            "--required-column",
            "population",
        ]
    )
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

    exit_code = main(
        [
            "inspect-worldpop-raster",
            str(path),
            "--expected-total-population",
            "15",
            "--expected-bounds",
            "33.699",
            "-15.803",
            "33.704",
            "-15.799",
        ]
    )
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert output["valid_raster_structure"] is True
    assert output["decision_gate"] == "review_required"
    assert output["population_sum_people"] == 15.0
    assert output["overlaps_expected_bounds"] is True
    assert len(output["file_sha256"]) == 64


def test_inspect_worldpop_raster_command_returns_hold_for_all_nodata(tmp_path, capsys) -> None:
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


def test_summarise_worldpop_by_area_cli_writes_reproducible_report(tmp_path, capsys):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    raster = tmp_path / "population.tif"
    boundary = tmp_path / "wards.geojson"
    report_path = tmp_path / "reports" / "ward-population.json"
    with rasterio.open(
        raster,
        "w",
        driver="GTiff",
        width=2,
        height=1,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(33.7, -15.8, 0.001, 0.001),
        nodata=-99999.0,
    ) as dataset:
        dataset.write(np.array([[10.0, 0.0]], dtype="float32"), 1)
    boundary.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"ward_code": "A"},
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [
                                [
                                    [33.7, -15.801],
                                    [33.702, -15.801],
                                    [33.702, -15.8],
                                    [33.7, -15.8],
                                    [33.7, -15.801],
                                ]
                            ],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    exit_code = main(
        [
            "summarise-worldpop-by-area",
            str(raster),
            str(boundary),
            "--id-field",
            "ward_code",
            "--output",
            str(report_path),
        ]
    )
    printed = json.loads(capsys.readouterr().out)
    saved = json.loads(report_path.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert printed["record_type"] == "worldpop_population_by_area"
    assert saved["area_count"] == 1
    assert saved["areas"][0]["population_estimate_people"] == 10.0
    assert saved["areas"][0]["valid_pixels"] == 2
    assert saved["areas"][0]["zero_population_pixels"] == 1


def test_median_composite_cli_writes_median_and_observation_count(tmp_path, capsys):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    first = tmp_path / "scene-one.tif"
    second = tmp_path / "scene-two.tif"
    for path, values, scene_id in [
        (first, [[10.0, 20.0], [30.0, -9999.0]], "scene-one"),
        (second, [[20.0, 30.0], [40.0, -9999.0]], "scene-two"),
    ]:
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=2,
            height=2,
            count=1,
            dtype="float32",
            crs="EPSG:32636",
            transform=from_origin(600000, 8300000, 30, 30),
            nodata=-9999.0,
        ) as dataset:
            dataset.write(np.asarray(values, dtype="float32"), 1)
            dataset.update_tags(source_scene_id=scene_id)

    median = tmp_path / "median.tif"
    counts = tmp_path / "counts.tif"
    exit_code = main(
        [
            "median-composite",
            "--inputs",
            str(first),
            str(second),
            "--output",
            str(median),
            "--observation-count-output",
            str(counts),
        ]
    )
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert output["record_type"] == "landsat_median_composite"
    assert output["input_count"] == 2
    assert output["processing_mode"] == "native_block_windows"
    with rasterio.open(median) as dataset:
        assert dataset.read(1).tolist() == [[15.0, 25.0], [35.0, -9999.0]]
    with rasterio.open(counts) as dataset:
        assert dataset.read(1).tolist() == [[2, 2], [2, 0]]


def test_median_composite_cli_accepts_minimum_observations(tmp_path, capsys):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    inputs = [tmp_path / "one.tif", tmp_path / "two.tif", tmp_path / "three.tif"]
    arrays = [
        [[10.0, 20.0], [30.0, -9999.0]],
        [[20.0, -9999.0], [40.0, -9999.0]],
        [[30.0, 40.0], [-9999.0, -9999.0]],
    ]
    for path, values in zip(inputs, arrays, strict=True):
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=2,
            height=2,
            count=1,
            dtype="float32",
            crs="EPSG:32636",
            transform=from_origin(600000, 8300000, 30, 30),
            nodata=-9999.0,
        ) as dataset:
            dataset.write(np.asarray(values, dtype="float32"), 1)

    median = tmp_path / "median.tif"
    counts = tmp_path / "counts.tif"
    exit_code = main(
        [
            "median-composite",
            "--inputs",
            *(str(path) for path in inputs),
            "--output",
            str(median),
            "--observation-count-output",
            str(counts),
            "--minimum-observations",
            "2",
        ]
    )
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert output["minimum_observations"] == 2
    assert output["valid_fraction"] == 0.75
    with rasterio.open(median) as dataset:
        assert dataset.read(1, masked=True).mask.tolist() == [
            [False, False],
            [False, True],
        ]
    with rasterio.open(counts) as dataset:
        assert dataset.read(1).tolist() == [[3, 2], [2, 0]]


def test_summarise_lst_by_area_cli_writes_report(tmp_path, capsys):
    import geopandas as gpd
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from shapely.geometry import box

    raster = tmp_path / "lst.tif"
    boundary = tmp_path / "wards.geojson"
    report = tmp_path / "lst-report.json"
    with rasterio.open(
        raster,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="float32",
        crs="EPSG:32636",
        transform=from_origin(0, 2, 1, 1),
        nodata=-9999.0,
    ) as dataset:
        dataset.write(np.asarray([[20, 22], [24, -9999]], dtype="float32"), 1)
        dataset.update_tags(
            1,
            units="degrees_Celsius",
            quantity="satellite_land_surface_temperature",
        )
    gpd.GeoDataFrame(
        {"ward_code": ["north", "south"]},
        geometry=[box(0, 1, 2, 2), box(0, 0, 2, 1)],
        crs="EPSG:32636",
    ).to_file(boundary, driver="GeoJSON")

    exit_code = main(
        [
            "summarise-lst-by-area",
            str(raster),
            str(boundary),
            "--id-field",
            "ward_code",
            "--output",
            str(report),
        ]
    )
    capsys.readouterr()
    result = json.loads(report.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert result["record_type"] == "landsat_lst_by_area"
    assert result["area_count"] == 2
    assert result["areas"][0]["median_celsius"] == 21.0
    assert result["areas"][1]["valid_fraction"] == 0.5


def test_inspect_boundary_partition_cli_reports_overlaps_and_study_area_gaps(tmp_path, capsys):
    def feature(code, coordinates):
        return {
            "type": "Feature",
            "properties": {"ward_code": code},
            "geometry": {"type": "Polygon", "coordinates": [coordinates]},
        }

    boundary = tmp_path / "wards.geojson"
    extent = tmp_path / "study-area.geojson"
    boundary.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    feature("A", [[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]),
                    feature("B", [[1, 0], [3, 0], [3, 2], [1, 2], [1, 0]]),
                ],
            }
        ),
        encoding="utf-8",
    )
    extent.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [feature("study", [[0, 0], [4, 0], [4, 2], [0, 2], [0, 0]])],
            }
        ),
        encoding="utf-8",
    )

    exit_code = main(
        [
            "inspect-boundary-partition",
            str(boundary),
            "--id-field",
            "ward_code",
            "--study-area",
            str(extent),
        ]
    )
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert output["record_type"] == "polygon_partition_diagnostics"
    assert output["overlap_pair_count"] == 1
    assert output["study_area_comparison"]["gap_area_m2"] > 0


def test_compile_data_quality_cli_writes_manifest_hash_and_review_gate(tmp_path, capsys):
    import hashlib

    from heatadapt.data_quality import REQUIRED_REPORT_CATEGORIES

    manifest = tmp_path / "quality-manifest.json"
    report_path = tmp_path / "reports" / "quality-report.json"
    checks = [
        {
            "check_id": f"check-{category}",
            "category": category,
            "status": "passed",
            "source_sha256": hashlib.sha256(category.encode()).hexdigest(),
            "summary": f"Reviewed {category} evidence.",
            "limitations": ["Source authority still requires independent confirmation."],
            "reviewed_by": "reviewer",
            "reviewed_at": "2026-11-23",
        }
        for category in REQUIRED_REPORT_CATEGORIES
    ]
    raw = json.dumps({"checks": checks}).encode()
    manifest.write_bytes(raw)

    exit_code = main(
        [
            "compile-data-quality",
            str(manifest),
            "--output",
            str(report_path),
        ]
    )
    printed = json.loads(capsys.readouterr().out)
    saved = json.loads(report_path.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert printed["overall_status"] == "ready_for_analysis"
    assert saved["manifest_sha256"] == json.loads(json.dumps(hashlib.sha256(raw).hexdigest()))
    assert saved["check_count"] == len(REQUIRED_REPORT_CATEGORIES)


def test_compile_data_quality_cli_holds_when_required_checks_are_missing(tmp_path, capsys):
    manifest = tmp_path / "incomplete.json"
    manifest.write_text('{"checks": []}', encoding="utf-8")

    exit_code = main(["compile-data-quality", str(manifest)])
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert output["overall_status"] == "hold"
