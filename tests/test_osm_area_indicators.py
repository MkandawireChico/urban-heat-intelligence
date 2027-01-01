from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from heatadapt import osm_area_indicators


def _write_json(path: Path, document: dict[str, object]) -> Path:
    path.write_text(json.dumps(document, sort_keys=True), encoding="utf-8")
    return path


def _fixture(root: Path) -> tuple[Path, Path, Path, Path, Path]:
    pytest.importorskip("geopandas")
    osm_path = root / "osm.geojson"
    osm_document = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "way/101",
                "properties": {
                    "osm_reference": "way/101",
                    "tags": {"building": "yes"},
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [34.92, -15.75],
                            [34.99, -15.75],
                            [34.99, -15.70],
                            [34.92, -15.70],
                            [34.92, -15.75],
                        ]
                    ],
                },
            },
            {
                "type": "Feature",
                "id": "way/106",
                "properties": {
                    "osm_reference": "way/106",
                    "tags": {"landuse": "grass"},
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [34.91, -15.78],
                            [34.95, -15.78],
                            [34.95, -15.76],
                            [34.91, -15.76],
                            [34.91, -15.78],
                        ]
                    ],
                },
            },
            {
                "type": "Feature",
                "id": "way/107",
                "properties": {
                    "osm_reference": "way/107",
                    "tags": {"natural": "wood"},
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [35.02, -15.78],
                            [35.06, -15.78],
                            [35.06, -15.76],
                            [35.02, -15.76],
                            [35.02, -15.78],
                        ]
                    ],
                },
            },
            {
                "type": "Feature",
                "id": "way/102",
                "properties": {
                    "osm_reference": "way/102",
                    "tags": {"highway": "residential"},
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[34.90, -15.65], [35.10, -15.65]],
                },
            },
            {
                "type": "Feature",
                "id": "way/105",
                "properties": {
                    "osm_reference": "way/105",
                    "tags": {"building": "no"},
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [35.02, -15.75],
                            [35.04, -15.75],
                            [35.04, -15.73],
                            [35.02, -15.73],
                            [35.02, -15.75],
                        ]
                    ],
                },
            },
            {
                "type": "Feature",
                "id": "node/103",
                "properties": {
                    "osm_reference": "node/103",
                    "tags": {"amenity": "school"},
                },
                "geometry": {"type": "Point", "coordinates": [34.96, -15.72]},
            },
            {
                "type": "Feature",
                "id": "node/108",
                "properties": {
                    "osm_reference": "node/108",
                    "tags": {"amenity": "library"},
                },
                "geometry": {"type": "Point", "coordinates": [35.0, -15.72]},
            },
            {
                "type": "Feature",
                "id": "node/104",
                "properties": {
                    "osm_reference": "node/104",
                    "tags": {"amenity": "clinic"},
                },
                "geometry": {"type": "Point", "coordinates": [35.08, -15.72]},
            },
        ],
    }
    _write_json(osm_path, osm_document)
    study_boundary = root / "study_boundary.geojson"
    _write_json(
        study_boundary,
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [34.90, -15.80],
                                [35.10, -15.80],
                                [35.10, -15.60],
                                [34.90, -15.60],
                                [34.90, -15.80],
                            ]
                        ],
                    },
                }
            ],
        },
    )
    osm_sidecar = _write_json(
        root / "osm.geojson.json",
        {
            "record_type": "openstreetmap_context_extract",
            "status": ("downloaded_spatially_clipped_pending_source_and_completeness_review"),
            "retrieved_at_utc": "2026-12-19T12:00:00+00:00",
            "source": {
                "licence": "Open Database License (ODbL)",
                "attribution": "© OpenStreetMap contributors",
                "osm_base_timestamp": "2026-12-19T11:55:00Z",
                "boundary_sha256": hashlib.sha256(study_boundary.read_bytes()).hexdigest(),
            },
            "results": {
                "output_sha256": hashlib.sha256(osm_path.read_bytes()).hexdigest(),
            },
        },
    )

    areas_path = root / "areas.geojson"
    areas_document = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"AREA_ID": "A"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [34.90, -15.80],
                            [35.00, -15.80],
                            [35.00, -15.60],
                            [34.90, -15.60],
                            [34.90, -15.80],
                        ]
                    ],
                },
            },
            {
                "type": "Feature",
                "properties": {"AREA_ID": "B"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [35.00, -15.80],
                            [35.10, -15.80],
                            [35.10, -15.60],
                            [35.00, -15.60],
                            [35.00, -15.80],
                        ]
                    ],
                },
            },
        ],
    }
    _write_json(areas_path, areas_document)
    areas_sidecar = _write_json(
        root / "areas.geojson.json",
        {
            "record_type": "provisional_planning_area_boundary_preparation",
            "status": "provisional_for_pipeline_development_and_initial_city_wide_screening",
            "processing": {
                "feature_count": 2,
                "output_sha256": hashlib.sha256(areas_path.read_bytes()).hexdigest(),
            },
        },
    )
    return osm_path, osm_sidecar, areas_path, areas_sidecar, study_boundary


def test_osm_area_indicators_calculate_building_road_and_amenity_metrics(
    tmp_path: Path,
) -> None:
    osm, osm_meta, areas, area_meta, study_boundary = _fixture(tmp_path)
    report = osm_area_indicators.compile_osm_area_indicators(
        osm, osm_meta, areas, area_meta, study_boundary, id_field="AREA_ID"
    )
    records = {record["AREA_ID"]: record for record in report["records"]}

    assert report["record_type"] == "planning_area_osm_context_indicators"
    assert report["overall_status"] == "review_required"
    assert report["method"]["area_measurement_crs"] == "EPSG:32736"
    assert report["planning_area_coverage_status"] == ("complete_within_osm_study_boundary")
    assert report["planning_area_coverage_fraction"] == pytest.approx(1.0)
    assert records["A"]["mapped_osm_feature_count"] > 0
    assert records["A"]["mapped_osm_feature_count_per_km2"] > 0
    assert records["A"]["mapped_building_count"] == 1
    assert records["A"]["mapped_amenity_counts_by_type"] == {"school": 1}
    assert records["B"]["mapped_amenity_counts_by_type"] == {"clinic": 1}
    assert records["A"]["mapped_healthcare_facility_count"] == 0
    assert records["B"]["mapped_healthcare_facility_count"] == 1
    assert records["B"]["mapped_healthcare_counts_by_type"] == {"clinic": 1}
    assert records["A"]["osm_completeness_status"] == ("unknown_volunteered_geographic_information")
    assert records["A"]["mapped_landuse_polygon_area_m2_by_type"]["grass"] > 0
    assert records["B"]["mapped_natural_polygon_area_m2_by_type"]["wood"] > 0
    assert records["B"]["mapped_building_count"] == 0
    assert records["A"]["mapped_road_length_km"] > 0
    assert records["B"]["mapped_road_length_km"] > 0
    assert records["A"]["mapped_building_footprint_percent"] > 0
    assert all(record["record_status"] == "review_required" for record in records.values())


def test_osm_area_indicators_reject_osm_checksum_mismatch(tmp_path: Path) -> None:
    osm, osm_meta, areas, area_meta, study_boundary = _fixture(tmp_path)
    metadata = json.loads(osm_meta.read_text(encoding="utf-8"))
    metadata["results"]["output_sha256"] = "0" * 64
    osm_meta.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(ValueError, match="OSM GeoJSON checksum"):
        osm_area_indicators.compile_osm_area_indicators(
            osm, osm_meta, areas, area_meta, study_boundary, id_field="AREA_ID"
        )


def test_osm_area_indicators_reject_duplicate_area_identifiers(tmp_path: Path) -> None:
    osm, osm_meta, areas, area_meta, study_boundary = _fixture(tmp_path)
    document = json.loads(areas.read_text(encoding="utf-8"))
    document["features"][1]["properties"]["AREA_ID"] = "A"
    _write_json(areas, document)
    metadata = json.loads(area_meta.read_text(encoding="utf-8"))
    metadata["processing"]["output_sha256"] = hashlib.sha256(areas.read_bytes()).hexdigest()
    area_meta.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(ValueError, match="unique"):
        osm_area_indicators.compile_osm_area_indicators(
            osm, osm_meta, areas, area_meta, study_boundary, id_field="AREA_ID"
        )


def test_osm_area_indicators_require_area_boundary_checksum(tmp_path: Path) -> None:
    osm, osm_meta, areas, area_meta, study_boundary = _fixture(tmp_path)
    metadata = json.loads(area_meta.read_text(encoding="utf-8"))
    metadata["processing"].pop("output_sha256")
    area_meta.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(ValueError, match="checksum"):
        osm_area_indicators.compile_osm_area_indicators(
            osm, osm_meta, areas, area_meta, study_boundary, id_field="AREA_ID"
        )


def test_osm_area_indicator_writer_preserves_nested_counts_and_formula_guards(
    tmp_path: Path,
) -> None:
    report = {
        "records": [
            {
                "AREA_ID": '=HYPERLINK("https://example.org")',
                "record_status": "review_required",
                "mapped_amenity_counts_by_type": {"school": 2, "clinic": 1},
            }
        ],
    }
    json_output = tmp_path / "report.json"
    csv_output = tmp_path / "report.csv"
    osm_area_indicators.write_osm_area_indicators(report, json_output, csv_output)

    with csv_output.open(newline="", encoding="utf-8") as stream:
        row = next(csv.DictReader(stream))
    assert row["AREA_ID"].startswith("'=")
    assert json.loads(row["mapped_amenity_counts_by_type"]) == {
        "school": 2,
        "clinic": 1,
    }


def test_osm_area_indicator_writer_protects_existing_outputs(tmp_path: Path) -> None:
    json_output = tmp_path / "report.json"
    csv_output = tmp_path / "report.csv"
    json_output.write_text("keep", encoding="utf-8")
    report = {"records": [{"AREA_ID": "A"}]}

    with pytest.raises(FileExistsError):
        osm_area_indicators.write_osm_area_indicators(report, json_output, csv_output)
    assert json_output.read_text(encoding="utf-8") == "keep"


def test_osm_area_indicators_reject_different_osm_study_boundary(
    tmp_path: Path,
) -> None:
    osm, osm_meta, areas, area_meta, study_boundary = _fixture(tmp_path)
    changed_boundary = tmp_path / "changed_boundary.geojson"
    changed_boundary.write_text(
        study_boundary.read_text(encoding="utf-8") + " ",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="study boundary checksum"):
        osm_area_indicators.compile_osm_area_indicators(
            osm, osm_meta, areas, area_meta, changed_boundary, id_field="AREA_ID"
        )


def test_osm_area_indicators_reject_area_outside_study_boundary(
    tmp_path: Path,
) -> None:
    osm, osm_meta, areas, area_meta, study_boundary = _fixture(tmp_path)
    document = json.loads(areas.read_text(encoding="utf-8"))
    document["features"][1]["geometry"]["coordinates"][0][1][0] = 35.2
    document["features"][1]["geometry"]["coordinates"][0][2][0] = 35.2
    _write_json(areas, document)
    metadata = json.loads(area_meta.read_text(encoding="utf-8"))
    metadata["processing"]["output_sha256"] = hashlib.sha256(areas.read_bytes()).hexdigest()
    area_meta.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(ValueError, match="extends beyond"):
        osm_area_indicators.compile_osm_area_indicators(
            osm, osm_meta, areas, area_meta, study_boundary, id_field="AREA_ID"
        )


def test_osm_area_indicators_reject_overlapping_planning_areas(
    tmp_path: Path,
) -> None:
    osm, osm_meta, areas, area_meta, study_boundary = _fixture(tmp_path)
    document = json.loads(areas.read_text(encoding="utf-8"))
    ring = document["features"][1]["geometry"]["coordinates"][0]
    ring[0][0] = 34.99
    ring[3][0] = 34.99
    ring[4] = list(ring[0])
    _write_json(areas, document)
    metadata = json.loads(area_meta.read_text(encoding="utf-8"))
    metadata["processing"]["output_sha256"] = hashlib.sha256(areas.read_bytes()).hexdigest()
    area_meta.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(ValueError, match="overlap"):
        osm_area_indicators.compile_osm_area_indicators(
            osm, osm_meta, areas, area_meta, study_boundary, id_field="AREA_ID"
        )


def test_osm_area_indicators_reject_wrong_planning_area_source_status(
    tmp_path: Path,
) -> None:
    osm, osm_meta, areas, area_meta, study_boundary = _fixture(tmp_path)
    metadata = json.loads(area_meta.read_text(encoding="utf-8"))
    metadata["status"] = "verified"
    area_meta.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(ValueError, match="expected provisional source geography"):
        osm_area_indicators.compile_osm_area_indicators(
            osm, osm_meta, areas, area_meta, study_boundary, id_field="AREA_ID"
        )


def test_osm_area_indicators_reject_sidecar_feature_count_mismatch(
    tmp_path: Path,
) -> None:
    osm, osm_meta, areas, area_meta, study_boundary = _fixture(tmp_path)
    metadata = json.loads(area_meta.read_text(encoding="utf-8"))
    metadata["processing"]["feature_count"] = 26
    area_meta.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(ValueError, match="feature count"):
        osm_area_indicators.compile_osm_area_indicators(
            osm, osm_meta, areas, area_meta, study_boundary, id_field="AREA_ID"
        )
