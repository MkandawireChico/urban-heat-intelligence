from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "freeze_blantyre_analysis_grid.py"
SPEC = importlib.util.spec_from_file_location("prompt6_grid_freeze", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_grid_freeze_policy_is_explicit():
    assert MODULE.TARGET_CRS == "EPSG:32736"
    assert MODULE.RESOLUTION_M == 100.0
    assert MODULE.EXPECTED_FEATURES == 26
    assert MODULE.EXPECTED_ID_FIELD == "CODE"


def test_boundary_hashes_are_pinned():
    assert len(MODULE.EXPECTED_BOUNDARY_SHA256) == 64
    assert len(MODULE.EXPECTED_SIDECAR_SHA256) == 64


def test_source_crs_and_grid_policy_are_not_geographic():
    assert MODULE.TARGET_CRS != "EPSG:4326"
    assert MODULE.RESOLUTION_M > 0


def test_freeze_rejects_unexpected_boundary(tmp_path):
    boundary = tmp_path / "empty.geojson"
    boundary.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    sidecar = tmp_path / "empty.json"
    sidecar.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        MODULE.freeze(tmp_path / "out", boundary, sidecar)
