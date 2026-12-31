"""Protect the Phase 1 acceptance decision from accidental promotion."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data/phase_1_acceptance_snapshot.json"


def _snapshot() -> dict:
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_audit_deliverables_are_complete_but_formal_acceptance_is_blocked() -> None:
    snapshot = _snapshot()
    assert snapshot["status"]["audit_deliverables"] == "complete"
    assert snapshot["status"]["formal_data_acceptance"] == "blocked"
    assert snapshot["status"]["scientific_release"] == "not_accepted"


def test_all_registered_artifacts_remain_review_required() -> None:
    registry = _snapshot()["registry"]
    assert registry["current_rows"] == 17
    assert registry["review_required"] == 17
    assert registry["supabase_metadata_writes"] == 0


def test_storage_byte_verification_remains_pending() -> None:
    storage = _snapshot()["storage"]
    assert storage["registered_object_byte_checks_performed"] == 0
    assert storage["registered_object_byte_checks_pending"] == 17


def test_landsat_thermal_gate_remains_held() -> None:
    landsat = _snapshot()["scientific_gates"]["landsat"]
    assert landsat["post_qa_common_pixels"] == 0
    assert landsat["post_qa_union_coverage_fraction"] < landsat["target_coverage_fraction"]
    assert landsat["publication_status"] == "held_insufficient_post_qa_coverage"


def test_publication_governance_blocker_is_explicit() -> None:
    governance = _snapshot()["governance"]
    assert governance["published_boundary_objects"] == 4
    assert governance["published_boundary_objects_review_required"] == 4
    assert governance["public_read_policy_checks_published_prefix_not_registry_approval"] is True


def test_no_deployment_or_connected_branch_update_occurred() -> None:
    verification = _snapshot()["verification"]
    assert verification["render_deployment_performed"] is False
    assert verification["connected_branch_updated"] is False
    assert verification["tests_executed"] == 0
