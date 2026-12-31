"""Structural checks for the Prompt 3 database and provenance reconciliation."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_registry_snapshot_has_seventeen_unique_storage_artifacts() -> None:
    payload = json.loads(
        (ROOT / "data/provenance_registry_reconciliation.json").read_text(encoding="utf-8")
    )
    artifacts = payload["artifacts"]

    assert payload["registry_snapshot"]["row_count"] == 17
    assert len(artifacts) == 17
    assert len({item["dataset_key"] for item in artifacts}) == 17
    assert len({item["object_path"] for item in artifacts}) == 17
    assert all(item["review_status"] == "review_required" for item in artifacts)


def test_every_registry_artifact_has_explicit_lineage_disposition() -> None:
    payload = json.loads(
        (ROOT / "data/provenance_registry_reconciliation.json").read_text(encoding="utf-8")
    )
    dispositions = {item["lineage_status"] for item in payload["artifacts"]}

    assert dispositions == {
        "direct_source_family_link",
        "multi_source_dependency_link",
    }
    assert sum(item["lineage_status"] == "direct_source_family_link" for item in payload["artifacts"]) == 12
    assert sum(item["lineage_status"] == "multi_source_dependency_link" for item in payload["artifacts"]) == 5
    assert sum(item["lineage_status"] == "unresolved_source_origin" for item in payload["artifacts"]) == 0


def test_boundary_artifacts_link_to_verified_world_bank_source_evidence() -> None:
    payload = json.loads(
        (ROOT / "data/provenance_registry_reconciliation.json").read_text(encoding="utf-8")
    )
    boundaries = [item for item in payload["artifacts"] if item["artifact_role"].startswith("boundary_")]

    assert len(boundaries) == 4
    assert all(
        item["source_provenance_dataset_ids"] == ["world-bank-malawi-city-extents-blantyre-2018"]
        for item in boundaries
    )
    assert all(item["lineage_status"] == "direct_source_family_link" for item in boundaries)
    assert all("not_legal_authority" in item["lineage_confidence"] for item in boundaries)


def test_integrated_artifacts_keep_multi_source_links_provisional() -> None:
    payload = json.loads(
        (ROOT / "data/provenance_registry_reconciliation.json").read_text(encoding="utf-8")
    )
    integrated = [item for item in payload["artifacts"] if item["artifact_role"].startswith("multi_source_")]

    assert len(integrated) == 5
    assert all(len(item["source_provenance_dataset_ids"]) == 4 for item in integrated)
    assert all(
        item["lineage_confidence"] == "supported_by_indicator_manifest_but_exact_file_dependencies_require_artifact_content_review"
        for item in integrated
    )


def test_registry_metadata_gap_is_recorded_without_promoting_review_status() -> None:
    payload = json.loads(
        (ROOT / "data/provenance_registry_reconciliation.json").read_text(encoding="utf-8")
    )
    snapshot = payload["registry_snapshot"]

    assert snapshot["review_required"] == 17
    assert snapshot["structured_provider_missing"] == 17
    assert snapshot["structured_source_url_missing"] == 17
    assert snapshot["structured_licence_missing"] == 17
    assert snapshot["structured_acquired_at_missing"] == 17
    assert snapshot["structured_crs_missing"] == 17
    assert snapshot["structured_temporal_bounds_missing"] == 17


def test_all_direct_links_reference_existing_source_provenance_ids() -> None:
    identity = json.loads((ROOT / "data/source_identity_map.json").read_text(encoding="utf-8"))
    payload = json.loads(
        (ROOT / "data/provenance_registry_reconciliation.json").read_text(encoding="utf-8")
    )
    known = {item["provenance_dataset_id"] for item in identity["provenance_records"]}

    assert all(
        source_id in known
        for artifact in payload["artifacts"]
        for source_id in artifact["source_provenance_dataset_ids"]
    )
