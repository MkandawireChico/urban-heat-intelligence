from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.build_phase4_prompt10_reproducible_pipeline import (
    STATUS_FILES,
    build_assessment,
    write_outputs,
)

ROOT = Path(__file__).resolve().parents[1]


def test_repository_phase4_evidence_reconciles() -> None:
    manifest, report, products = build_assessment(ROOT)
    assert len(manifest["source_status_files"]) == 9
    assert report["pipeline_execution"]["phase4_status_records_verified"] == 9
    assert manifest["frozen_geography"]["planning_area_count"] == 26
    assert manifest["frozen_geography"]["thermal_grid"]["cells"] == 262633
    assert manifest["frozen_geography"]["population_grid"]["cells"] == 23636
    assert report["pipeline_execution"]["osm_snapshot"] == "2027-01-01T05:41:48Z"
    assert report["pipeline_execution"]["thermal_publication_status"] == "hold"
    assert len(products) == 9


def test_thermal_products_remain_held() -> None:
    _, report, products = build_assessment(ROOT)
    thermal = [p for p in products if "thermal" in p["product"].lower()]
    assert thermal
    assert all(p["classification"] == "analytically_held" for p in thermal)
    assert report["accepted_products"] == []


def test_distinct_grids_and_nso_governance_are_preserved() -> None:
    manifest, report, _ = build_assessment(ROOT)
    assert manifest["frozen_geography"]["cell_level_join_permitted"] is False
    assert manifest["frozen_geography"]["nso_ward_crosswalk_approved"] is False
    assert report["merge_or_deployment_performed"] is False


def test_osm_freshness_requires_verified_snapshot() -> None:
    manifest, report, _ = build_assessment(ROOT)
    assert manifest["stage_statuses"][8]["status"] == "review_required_temporal_support_and_source_fitness_are_not_equivalent"
    assert report["pipeline_execution"]["osm_snapshot"] == "2027-01-01T05:41:48Z"


def test_generated_outputs_have_verifiable_checksums(tmp_path: Path) -> None:
    manifest, report, products = build_assessment(ROOT)
    write_outputs(tmp_path, manifest, report, products)
    checksums = json.loads((tmp_path / "phase4_prompt10_output_checksums.json").read_text())
    assert len(checksums) == 3
    for name, expected in checksums.items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == expected


def test_missing_status_file_fails_closed(tmp_path: Path) -> None:
    for relative in STATUS_FILES.values():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}")
    (tmp_path / STATUS_FILES[9]).unlink()
    with pytest.raises(FileNotFoundError):
        build_assessment(tmp_path)


def test_real_scene_ndvi_products_are_provenance_verified() -> None:
    _, report, products = build_assessment(ROOT)
    ndvi = next(p for p in products if p["product"] == "Sentinel-2 NDVI scene products")
    status = json.loads((ROOT / STATUS_FILES[6]).read_text())
    provenance = status["vegetation"]["real_scene_products"]
    assert ndvi["classification"] == "review_required"
    assert provenance["source_asset_checksums_verified"] is True
    assert provenance["ndvi_processing_summaries_verified"] is True
    assert provenance["planning_area_lineage_verified"] is True
    assert provenance["scene_dates"] == ["2025-09-04", "2025-10-16"]
    assert provenance["artifact_sha256"] == "d4a9071874ef02d8c8bbb818f622635d9dca492f6388c0e93aabb4d4a30ee4c6"
    assert report["pipeline_execution"]["thermal_publication_status"] == "hold"


def test_available_source_package_rebuild_is_verified() -> None:
    manifest, report, _ = build_assessment(ROOT)
    rebuild = manifest["source_package_rebuild"]
    assert rebuild["workflow_run_id"] == 53194646915
    assert rebuild["artifact_id"] == 18423362645
    assert rebuild["source_file_count"] == 53
    assert rebuild["output_file_count"] == 19
    assert report["pipeline_execution"]["available_source_products_rebuilt"] is True
    assert report["pipeline_execution"]["thermal_products_rebuilt"] is False
    assert "Thermal products remain analytically held" in report["delivery_decision"]
