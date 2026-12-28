from __future__ import annotations

import hashlib
import json

from fastapi.testclient import TestClient

from heatadapt import api


def _report(boundary_hash: str) -> dict:
    codes = ["10", "20", "30", "40", "50", "60", "70", "80", "90", "95", "100"]
    return {
        "record_type": "esa_worldcover_planning_area_summary",
        "schema_version": "1.0",
        "status": "review_required",
        "geographic_unit": "planning_area",
        "area_id_field": "area_id",
        "area_count": 1,
        "reference_year": 2021,
        "product_version": "v200",
        "class_legend": {code: f"class_{code}" for code in codes},
        "records": [
            {
                "area_id": "A1",
                "class_area_km2": {code: 0.01 for code in codes},
                "valid_classified_area_km2": 0.11,
                "class_fraction": {code: (1 / 11) for code in codes},
                "valid_pixel_count": 11,
                "nodata_pixel_count": 0,
                "unsupported_class_pixel_count": 0,
                "polygon_pixel_count": 11,
                "valid_pixel_fraction": 1.0,
                "status": "review_required",
            }
        ],
        "provenance": {
            "clipped_raster_sha256": "a" * 64,
            "clipped_report_sha256": "b" * 64,
            "planning_areas_sha256": "c" * 64,
            "planning_areas_metadata_sha256": "d" * 64,
            "boundary_sha256": boundary_hash,
            "boundary_metadata_sha256": "e" * 64,
        },
        "limitations": ["Historical modelled classification; local accuracy is unassessed."],
    }


def _stamp(report, boundary):
    metadata_path = boundary.with_suffix(boundary.suffix + ".json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    registration = metadata.get("processing") or metadata.get("planning_areas") or {}
    registration["output_sha256"] = boundary_hash
    if "processing" in metadata:
        metadata["processing"] = registration
    else:
        metadata["planning_areas"] = registration
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    metadata_hash = hashlib.sha256(metadata_path.read_bytes()).hexdigest()
    report["provenance"]["planning_areas_sha256"] = boundary_hash
    report["provenance"]["planning_areas_metadata_sha256"] = metadata_hash
    report["provenance"]["boundary_metadata_sha256"] = metadata_hash


def _client(monkeypatch, tmp_path, report):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("active boundary", encoding="utf-8")
    boundary_metadata = boundary.with_suffix(boundary.suffix + ".json")
    boundary_metadata.write_text(
        json.dumps(
            {
                "planning_areas": {"output_sha256": "c" * 64},
            }
        ),
        encoding="utf-8",
    )
    report["provenance"]["boundary_metadata_sha256"] = hashlib.sha256(
        boundary_metadata.read_bytes()
    ).hexdigest()
    summary = tmp_path / "worldcover.json"
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_planning_areas_path", lambda: boundary)
    monkeypatch.setattr(api, "get_study_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_worldcover_indicators_path", lambda: summary)
    _stamp(report, api.get_planning_areas_path())
    summary.write_text(json.dumps(report), encoding="utf-8")
    return TestClient(api.app), hashlib.sha256(boundary.read_bytes()).hexdigest(), summary


def test_worldcover_endpoint_returns_checked_class_fractions(monkeypatch, tmp_path):
    client, digest, report_path = _client(monkeypatch, tmp_path, _report("0" * 64))
    report = _report(digest)
    _stamp(report, api.get_planning_areas_path())
    report_path.write_text(json.dumps(report), encoding="utf-8")

    response = client.get("/api/v1/worldcover-indicators")

    assert response.status_code == 200
    assert response.json()["records"][0]["class_fraction"]["10"] > 0


def test_worldcover_endpoint_rejects_stale_boundary(monkeypatch, tmp_path):
    client, _, _ = _client(monkeypatch, tmp_path, _report("f" * 64))

    assert client.get("/api/v1/worldcover-indicators").status_code == 409


def test_worldcover_endpoint_rejects_invalid_class_fraction(monkeypatch, tmp_path):
    report = _report("0" * 64)
    report["records"][0]["class_fraction"]["50"] = 1.5
    client, digest, report_path = _client(monkeypatch, tmp_path, report)
    report["provenance"]["boundary_sha256"] = digest
    _stamp(report, api.get_planning_areas_path())
    report_path.write_text(json.dumps(report), encoding="utf-8")

    assert client.get("/api/v1/worldcover-indicators").status_code == 422


def test_worldcover_endpoint_holds_when_summary_missing(monkeypatch, tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("active boundary", encoding="utf-8")
    monkeypatch.setattr(api, "get_boundary_path", lambda: boundary)
    monkeypatch.setattr(api, "get_worldcover_indicators_path", lambda: tmp_path / "missing.json")

    assert TestClient(api.app).get("/api/v1/worldcover-indicators").status_code == 503


def test_worldcover_csv_exports_all_classes_and_guards_formula_ids(monkeypatch, tmp_path):
    report = _report("0" * 64)
    report["records"][0]["area_id"] = '=HYPERLINK("https://example.org")'
    client, digest, report_path = _client(monkeypatch, tmp_path, report)
    report["provenance"]["boundary_sha256"] = digest
    _stamp(report, api.get_planning_areas_path())
    report_path.write_text(json.dumps(report), encoding="utf-8")

    response = client.get("/api/v1/worldcover-indicators.csv")

    assert response.status_code == 200
    assert response.headers["x-data-attribution"].startswith(
        "Copyright ESA WorldCover project 2021"
    )
    assert "CC BY 4.0" in response.headers["x-data-licence"]
    assert response.text.count("\n") == 12
    assert "'=HYPERLINK" in response.text


def test_worldcover_endpoint_rejects_stale_boundary_metadata(monkeypatch, tmp_path):
    client, _, summary = _client(monkeypatch, tmp_path, _report("0" * 64))
    report = json.loads(summary.read_text(encoding="utf-8"))
    report["provenance"]["boundary_metadata_sha256"] = "f" * 64
    summary.write_text(json.dumps(report), encoding="utf-8")

    assert client.get("/api/v1/worldcover-indicators").status_code == 409


def test_worldcover_endpoint_rejects_unregistered_planning_area_version(monkeypatch, tmp_path):
    report = _report("0" * 64)
    client, digest, summary = _client(monkeypatch, tmp_path, report)
    report["provenance"]["boundary_sha256"] = digest
    _stamp(report, api.get_planning_areas_path())
    report["provenance"]["planning_areas_sha256"] = "f" * 64
    summary.write_text(json.dumps(report), encoding="utf-8")

    assert client.get("/api/v1/worldcover-indicators").status_code == 409


def test_worldcover_endpoint_holds_without_registered_planning_areas(monkeypatch, tmp_path):
    report = _report("0" * 64)
    client, digest, summary = _client(monkeypatch, tmp_path, report)
    boundary = api.get_boundary_path()
    boundary.with_suffix(boundary.suffix + ".json").write_text(json.dumps({}), encoding="utf-8")
    report["provenance"]["boundary_sha256"] = digest
    metadata_hash = hashlib.sha256(
        boundary.with_suffix(boundary.suffix + ".json").read_bytes()
    ).hexdigest()
    report["provenance"]["boundary_metadata_sha256"] = metadata_hash
    report["provenance"]["planning_areas_metadata_sha256"] = metadata_hash
    summary.write_text(json.dumps(report), encoding="utf-8")

    assert client.get("/api/v1/worldcover-indicators").status_code == 503


def test_worldcover_endpoint_rejects_non_object_boundary_metadata(monkeypatch, tmp_path):
    report = _report("0" * 64)
    client, digest, summary = _client(monkeypatch, tmp_path, report)
    boundary = api.get_boundary_path()
    metadata_path = boundary.with_suffix(boundary.suffix + ".json")
    metadata_path.write_text("[]", encoding="utf-8")
    report["provenance"]["boundary_sha256"] = digest
    metadata_hash = hashlib.sha256(metadata_path.read_bytes()).hexdigest()
    report["provenance"]["boundary_metadata_sha256"] = metadata_hash
    report["provenance"]["planning_areas_metadata_sha256"] = metadata_hash
    summary.write_text(json.dumps(report), encoding="utf-8")

    assert client.get("/api/v1/worldcover-indicators").status_code == 422
