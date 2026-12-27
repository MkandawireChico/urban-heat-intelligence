from __future__ import annotations

import csv
import hashlib
import json

import geopandas as gpd
import pytest
from shapely.geometry import box

from heatadapt.indicator_profile import (
    IndicatorIntegrationError,
    compile_indicator_profile,
    write_indicator_profile,
)


def _write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["ward_code", "value", "status", "coverage"])
        writer.writeheader()
        writer.writerows(rows)


def _manifest(tmp_path):
    boundary = tmp_path / "wards.geojson"
    gpd.GeoDataFrame(
        {"ward_code": ["W1", "W2"], "geometry": [box(0, 0, 1, 1), box(1, 0, 2, 1)]},
        crs="EPSG:32736",
    ).to_file(boundary, driver="GeoJSON")
    heat = tmp_path / "lst.csv"
    vulnerability = tmp_path / "vulnerability.csv"
    _write_csv(
        heat,
        [
            {"ward_code": "W1", "value": "32.4", "status": "observed", "coverage": "0.9"},
            {"ward_code": "W2", "value": "", "status": "missing", "coverage": "0.2"},
        ],
    )
    _write_csv(
        vulnerability,
        [
            {"ward_code": "W1", "value": "0.7", "status": "observed", "coverage": "1"},
            {"ward_code": "W2", "value": "0.4", "status": "observed", "coverage": "0.8"},
        ],
    )
    manifest = {
        "schema_version": "1.0",
        "geography": "Illustrative planning area",
        "boundary_version": "wards-v1",
        "boundary_sha256": hashlib.sha256(boundary.read_bytes()).hexdigest(),
        "indicators": [
            {
                "indicator_id": "lst_mean",
                "domain": "heat_hazard",
                "name": "Mean satellite LST",
                "unit": "degrees_Celsius",
                "higher_value_means": "not_interpretable",
                "source_id": "landsat-test",
                "source_version": "collection-2",
                "source_file": heat.name,
                "source_sha256": hashlib.sha256(heat.read_bytes()).hexdigest(),
                "id_field": "ward_code",
                "value_field": "value",
                "status_field": "status",
                "coverage_field": "coverage",
                "reference_period": "2024-06_to_2024-08",
                "spatial_method": "cell-centre zonal mean",
                "boundary_version": "wards-v1",
                "limitations": ["Synthetic test values only"],
            },
            {
                "indicator_id": "vulnerability",
                "domain": "social_vulnerability",
                "name": "Illustrative vulnerability proportion",
                "unit": "proportion",
                "higher_value_means": "higher",
                "source_id": "survey-test",
                "source_version": "v1",
                "source_file": vulnerability.name,
                "source_sha256": hashlib.sha256(vulnerability.read_bytes()).hexdigest(),
                "id_field": "ward_code",
                "value_field": "value",
                "status_field": "status",
                "coverage_field": "coverage",
                "reference_period": "2023",
                "spatial_method": "ward-level tabulation",
                "boundary_version": "wards-v1",
                "limitations": ["Synthetic test values only"],
            },
        ],
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest))
    return manifest_path, boundary, manifest


def test_integrates_separate_domains_without_composite_score(tmp_path):
    manifest, boundary, _ = _manifest(tmp_path)
    profile = compile_indicator_profile(manifest, boundary, id_field="ward_code")
    assert profile["indicator_count"] == 2
    assert profile["composite_score"] is None
    assert profile["composite_score_status"] == "not_calculated_by_design"
    assert profile["records"][0]["lst_mean"] == pytest.approx(32.4)
    assert profile["records"][0]["vulnerability"] == pytest.approx(0.7)
    assert profile["records"][1]["lst_mean"] is None
    assert profile["records"][1]["indicator_statuses"]["lst_mean"] == "missing"
    assert profile["domain_summary"]["heat_hazard"]["missing"] == 1
    assert profile["domain_summary"]["social_vulnerability"]["observed"] == 2


def test_rejects_stale_source_checksum(tmp_path):
    manifest_path, boundary, manifest = _manifest(tmp_path)
    manifest["indicators"][0]["source_sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(IndicatorIntegrationError, match="checksum mismatch"):
        compile_indicator_profile(manifest_path, boundary, id_field="ward_code")


def test_rejects_mixed_boundary_versions(tmp_path):
    manifest_path, boundary, manifest = _manifest(tmp_path)
    manifest["indicators"][0]["boundary_version"] = "another-boundary"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(IndicatorIntegrationError, match="boundary version"):
        compile_indicator_profile(manifest_path, boundary, id_field="ward_code")


def test_rejects_duplicate_or_unknown_area_ids(tmp_path):
    manifest_path, boundary, manifest = _manifest(tmp_path)
    source = tmp_path / "lst.csv"
    _write_csv(
        source,
        [
            {"ward_code": "UNKNOWN", "value": "30", "status": "observed", "coverage": "1"},
        ],
    )
    manifest["indicators"][0]["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(IndicatorIntegrationError, match="absent from the boundary"):
        compile_indicator_profile(manifest_path, boundary, id_field="ward_code")


def test_rejects_observed_blank_and_nonfinite_values(tmp_path):
    manifest_path, boundary, manifest = _manifest(tmp_path)
    source = tmp_path / "lst.csv"
    _write_csv(
        source,
        [
            {"ward_code": "W1", "value": "", "status": "observed", "coverage": "1"},
        ],
    )
    manifest["indicators"][0]["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(IndicatorIntegrationError, match="value is blank"):
        compile_indicator_profile(manifest_path, boundary, id_field="ward_code")


def test_writer_keeps_missing_values_blank_and_protects_outputs(tmp_path):
    manifest, boundary, _ = _manifest(tmp_path)
    profile = compile_indicator_profile(manifest, boundary, id_field="ward_code")
    json_path, csv_path = tmp_path / "profile.json", tmp_path / "profile.csv"
    write_indicator_profile(profile, json_path, csv_path)
    data = json.loads(json_path.read_text())
    assert data["records"][1]["lst_mean"] is None
    with csv_path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows[1]["lst_mean"] == ""
    with pytest.raises(FileExistsError):
        write_indicator_profile(profile, json_path, csv_path)


def test_rejects_value_present_for_non_observed_status(tmp_path):
    manifest_path, boundary, manifest = _manifest(tmp_path)
    source = tmp_path / "lst.csv"
    _write_csv(
        source,
        [
            {"ward_code": "W1", "value": "30", "status": "missing", "coverage": "1"},
        ],
    )
    manifest["indicators"][0]["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(IndicatorIntegrationError, match="numeric value.*status"):
        compile_indicator_profile(manifest_path, boundary, id_field="ward_code")


def test_rejects_boundary_checksum_mismatch(tmp_path):
    manifest_path, boundary, manifest = _manifest(tmp_path)
    manifest["boundary_sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(IndicatorIntegrationError, match="Boundary checksum"):
        compile_indicator_profile(manifest_path, boundary, id_field="ward_code")


def test_rejects_invalid_coverage_fraction(tmp_path):
    manifest_path, boundary, manifest = _manifest(tmp_path)
    source = tmp_path / "lst.csv"
    _write_csv(
        source,
        [
            {"ward_code": "W1", "value": "30", "status": "observed", "coverage": "1.2"},
        ],
    )
    manifest["indicators"][0]["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(IndicatorIntegrationError, match="coverage must be between"):
        compile_indicator_profile(manifest_path, boundary, id_field="ward_code")
