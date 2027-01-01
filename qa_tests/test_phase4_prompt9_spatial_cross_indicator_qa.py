from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from scripts.build_phase4_prompt9_spatial_cross_indicator_qa import (
    compile_spatial_cross_indicator_qa,
    write_outputs,
)


ROOT = Path(__file__).resolve().parents[1]


def test_real_phase4_sources_join_on_all_26_planning_area_ids() -> None:
    result = compile_spatial_cross_indicator_qa(ROOT / "data")
    assert result["planning_area_count"] == 26
    assert result["join_validation"]["all_sources_have_same_26_IDs"] is True
    assert result["join_validation"]["boundary_hashes_verified"] is True
    assert result["grid_compatibility"]["cell_level_join_permitted"] is False
    assert result["thermal_evidence"]["accepted_citywide_thermal_layer_present"] is False
    assert len(result["areas"]) == 26


def test_support_summary_preserves_source_missingness() -> None:
    result = compile_spatial_cross_indicator_qa(ROOT / "data")
    population = result["source_support"]["worldpop_2024"]
    assert population["areas_below_95_percent"] == 13
    assert result["source_support"]["worldcover_2021"]["areas_at_or_above_95_percent"] == 26
    assert result["source_support"]["sentinel2_ndvi_20250904"]["areas_at_or_above_95_percent"] == 25
    assert result["source_support"]["sentinel2_ndvi_20251016"]["areas_at_or_above_95_percent"] == 26


def test_outputs_include_reproducible_json_csv_and_checksums(tmp_path: Path) -> None:
    result = compile_spatial_cross_indicator_qa(ROOT / "data")
    write_outputs(result, tmp_path)
    json_path = tmp_path / "phase4_prompt9_spatial_cross_indicator_qa.json"
    csv_path = tmp_path / "phase4_prompt9_planning_area_cross_indicator_qa.csv"
    manifest_path = tmp_path / "phase4_prompt9_output_checksums.json"
    assert json.loads(json_path.read_text())["planning_area_count"] == 26
    assert len(csv_path.read_text().splitlines()) == 27
    manifest = json.loads(manifest_path.read_text())
    assert len(manifest["json_sha256"]) == 64
    assert len(manifest["csv_sha256"]) == 64


def test_missing_planning_area_is_rejected(tmp_path: Path) -> None:
    data_copy = tmp_path / "data"
    shutil.copytree(ROOT / "data", data_copy)
    path = data_copy / "processed/worldcover/worldcover_2021_planning_areas.json"
    payload = json.loads(path.read_text())
    payload["records"] = payload.get("records", payload.get("areas"))[:-1]
    payload.pop("areas", None)
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="ID mismatch"):
        compile_spatial_cross_indicator_qa(data_copy)


def test_duplicate_planning_area_id_is_rejected(tmp_path: Path) -> None:
    data_copy = tmp_path / "data"
    shutil.copytree(ROOT / "data", data_copy)
    path = data_copy / "processed/worldpop_2024_planning_areas.json"
    payload = json.loads(path.read_text())
    payload["areas"].append(dict(payload["areas"][0]))
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="duplicate ID_"):
        compile_spatial_cross_indicator_qa(data_copy)


def test_refreshed_osm_snapshot_is_reaggregated_into_all_planning_areas() -> None:
    result = compile_spatial_cross_indicator_qa(ROOT / "data")
    freshness = result["source_freshness"]
    assert freshness["osm_area_summary_snapshot"] == "2027-01-01T05:41:48Z"
    assert freshness["latest_archived_osm_snapshot"]["base_timestamp"] == "2027-01-01T05:41:48Z"
    assert freshness["latest_archived_osm_snapshot"]["feature_count"] == 198547
    assert freshness["area_summary_matches_latest_archived_snapshot"] is True
    assert freshness["refresh_required_before_representing_osm_as_current"] is False
    assert freshness["osm_feature_count"] == 198547
    assert freshness["osm_payload_sha256"] == "a14258c827212d6a4fc75a09716d953e6f659473171ece26dc1c8e4cabe1d8e7"
    assert freshness["refreshed_area_summary_artifact"]["artifact_id"] == 18420947505
