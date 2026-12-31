"""Static safety checks for the proposed Storage publication policy."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "docs/sql/PROPOSED_UHI_STORAGE_PUBLICATION_REVIEW_GATE.sql"


def test_public_storage_policy_requires_a_current_approved_registry_row() -> None:
    sql = POLICY.read_text(encoding="utf-8")
    for condition in (
        "registry.is_current IS TRUE",
        "registry.visibility = 'published'",
        "registry.lifecycle_status = 'available'",
        "registry.review_status = 'approved'",
        "registry.data_role = 'published'",
        "registry.published_at IS NOT NULL",
        "registry.object_path = storage.objects.name",
    ):
        assert condition in sql


def test_public_policy_preserves_api_listing_and_download_operations() -> None:
    sql = POLICY.read_text(encoding="utf-8")
    for operation in (
        "'storage.object.list'",
        "'storage.object.list_v2'",
        "'storage.object.get_authenticated'",
        "'object.get_authenticated_info'",
    ):
        assert operation in sql


def test_policy_is_proposal_only() -> None:
    sql = POLICY.read_text(encoding="utf-8")
    assert "PROPOSAL ONLY" in sql
    assert "Do not execute until the project owner approves" in sql
