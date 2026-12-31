from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts/audit_phase2_delivery_package.py"
SPEC = importlib.util.spec_from_file_location("prompt10_audit", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_committed_delivery_manifest_and_geometry_pass():
    result = MODULE.audit(Path(__file__).parents[1])
    assert result["status"] == "manifest_and_committed_geometry_verified_external_binary_delivery_incomplete"
    assert result["required_metadata_records_verified"] == 9
    assert len(result["geometry_files_verified"]) == 2
    assert result["source_archive_present"] is False


def test_geometry_checksum_drift_fails_closed(tmp_path):
    root = Path(__file__).parents[1]
    manifest = json.loads((root / MODULE.MANIFEST).read_text())
    target = tmp_path / manifest["geography"]["primary_layer"]["path"]
    target.parent.mkdir(parents=True)
    target.write_text('{"type":"FeatureCollection","features":[]}')
    manifest_path = tmp_path / MODULE.MANIFEST
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(json.dumps(manifest))
    for relative in [
        "data/boundaries/BOUNDARY_QA_REPORT.json",
        "data/boundaries/source_package_preservation.json",
        "data/boundaries/processed/blantyre_wards_2018.geojson.json",
        "data/boundaries/processed/blantyre_city_2018.geojson.json",
        "data/boundaries/NSO_2018_WARD_REFERENCE.json",
        "data/reference/phase2_prompt6_analysis_geography_grid_freeze.json",
        "data/reference/phase2_prompt7_raster_product_qa.json",
        "data/reference/phase2_prompt8_vector_product_qa.json",
        "data/reference/phase2_prompt9_final_boundary_metadata_register.json",
    ]:
        destination = tmp_path / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text((root / relative).read_text())
    city = manifest["geography"]["city_outline"]
    city_path = tmp_path / city["path"]
    city_path.parent.mkdir(parents=True, exist_ok=True)
    city_path.write_text((root / city["path"]).read_text())
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        MODULE.audit(tmp_path)


def test_manifest_keeps_population_and_landsat_publication_gated():
    manifest = MODULE.load_json(Path(__file__).parents[1], MODULE.MANIFEST)
    assert manifest["geography"]["nso_reference"]["population_join_approved"] is False
    assert manifest["raster_status"]["landsat"]["publication_allowed"] is False
    assert "not air temperature" in manifest["scientific_notice"]
