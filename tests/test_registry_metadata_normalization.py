"""Validate the staged dataset registry metadata normalization plan."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "data/registry_metadata_normalization_plan.json"


def _plan() -> dict:
    return json.loads(PLAN.read_text(encoding="utf-8"))


def test_metadata_plan_covers_all_current_registry_rows() -> None:
    plan = _plan()
    assert plan["live_registry_snapshot"]["current_rows"] == 17
    assert len(plan["records"]) == 17
    assert len({row["dataset_key"] for row in plan["records"]}) == 17
    assert all(row["decision_status"] == "candidate_only_not_applied" for row in plan["records"])


def test_geographic_scope_keeps_provisional_boundary_warning() -> None:
    plan = _plan()
    assert all("not confirmed NSO census wards" in row["geographic_scope_candidate"] for row in plan["records"])


def test_integrated_artifacts_do_not_receive_a_single_licence() -> None:
    plan = _plan()
    integrated = [row for row in plan["records"] if row["dataset_key"].startswith("integrated:")]
    assert len(integrated) == 5
    assert all(row["structured_field_candidates"]["licence"] is None for row in integrated)
    assert all(row["additional_metadata_candidates"]["licence_assessment"] == "multi_source_licence_and_attribution_review_required" for row in integrated)


def test_review_and_visibility_states_are_preserved() -> None:
    plan = _plan()
    assert plan["acceptance"]["live_registry_rows_modified"] == 0
    assert plan["acceptance"]["supabase_writes"] == 0
    assert plan["acceptance"]["review_status_changes"] == 0
    assert all(row["preserve_current"]["review_status"] == "review_required" for row in plan["records"])


def test_source_acquisition_times_are_not_storage_ingestion_times() -> None:
    plan = _plan()
    rules = " ".join(plan["normalization_rules"])
    assert "created_at" in rules
    assert "published_at" in rules
    assert "source acquisition" in rules
