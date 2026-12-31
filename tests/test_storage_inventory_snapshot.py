"""Validate the captured Supabase Storage inventory snapshot."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data/storage_inventory_snapshot.json"


def _snapshot() -> dict:
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_storage_inventory_counts_and_capacity_reconcile() -> None:
    snapshot = _snapshot()
    summary = snapshot["summary"]
    objects = snapshot["objects"]

    assert summary["bucket_count"] == 1
    assert summary["object_count"] == 22
    assert summary["registry_row_count"] == 17
    assert summary["matched_registry_objects"] == 17
    assert summary["objects_without_registry"] == 5
    assert summary["registry_rows_without_object"] == 0
    assert sum(item["size_bytes"] for item in objects) == summary["total_object_bytes"]
    assert summary["total_object_bytes"] == 14_867_350
    assert summary["bucket_file_size_limit_bytes"] == 47_185_920
    assert summary["capacity_utilization_percent"] == 31.51
    assert len({item["name"] for item in objects}) == 22


def test_all_registry_paths_match_storage_objects() -> None:
    snapshot = _snapshot()
    objects = snapshot["objects"]
    registered = [item for item in objects if item["registry_match"]]

    assert len(registered) == 17
    assert all(item["dataset_key"] for item in registered)
    assert all(item["registry_checksum_sha256"] for item in registered)
    assert all(item["registry_size_bytes"] == item["size_bytes"] for item in registered)


def test_five_unregistered_objects_are_explicitly_identified() -> None:
    snapshot = _snapshot()
    unregistered = snapshot["unregistered_objects"]

    assert len(unregistered) == 5
    assert sum(path.startswith("incoming/boundaries/") for path in unregistered) == 4
    assert sum(path.startswith("deployment/") for path in unregistered) == 1
    assert not any(path.startswith("published/") for path in unregistered)


def test_boundary_incoming_copies_match_published_size_and_etag_metadata() -> None:
    snapshot = _snapshot()
    objects = {item["name"]: item for item in snapshot["objects"]}
    pairs = [
        (
            "incoming/boundaries/16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291-blantyre_wards_2018.geojson",
            "published/boundaries/16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291-blantyre_wards_2018.geojson",
        ),
        (
            "incoming/boundaries/3149fc817bc7360d034689cf2235ede954f7fec2bd3f3f0cbdd0d9c3d2e29810-blantyre_city_2018.geojson.json",
            "published/boundaries/3149fc817bc7360d034689cf2235ede954f7fec2bd3f3f0cbdd0d9c3d2e29810-blantyre_city_2018.geojson.json",
        ),
        (
            "incoming/boundaries/a7fa790a07948e40739d68e4de6b56664b51407de1e0bc7508de8db36996bc23-blantyre_wards_2018.geojson.json",
            "published/boundaries/a7fa790a07948e40739d68e4de6b56664b51407de1e0bc7508de8db36996bc23-blantyre_wards_2018.geojson.json",
        ),
        (
            "incoming/boundaries/b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73-blantyre_city_2018.geojson",
            "published/boundaries/b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73-blantyre_city_2018.geojson",
        ),
    ]

    for incoming, published in pairs:
        assert objects[incoming]["size_bytes"] == objects[published]["size_bytes"]
        assert objects[incoming]["etag"] == objects[published]["etag"]


def test_storage_bucket_and_access_policies_are_captured_without_overstatement() -> None:
    snapshot = _snapshot()
    bucket = snapshot["bucket"]
    policies = snapshot["storage_policies"]
    names = {policy["name"] for policy in policies}

    assert bucket["public"] is False
    assert bucket["versioning_status"] == "DISABLED"
    assert snapshot["summary"]["archived_objects"] == 0
    assert snapshot["summary"]["versioned_objects"] == 0
    assert snapshot["summary"]["delete_markers"] == 0
    assert {table["name"] for table in snapshot["rls_tables"]} == {"buckets", "objects"}
    assert all(table["rls_enabled"] for table in snapshot["rls_tables"])
    assert "UHI published spatial layers are readable" in names
    assert "UHI platform admins read dataset objects" in names
    assert any(policy["roles"] == ["anon", "authenticated"] and policy["command"] == "SELECT" and "published/" in policy["using"] for policy in policies)


def test_storage_hash_verification_is_not_claimed_from_etags() -> None:
    snapshot = _snapshot()

    assert any("SHA-256" in item for item in snapshot["limitations"])
    assert all(item["registry_checksum_sha256"] is None for item in snapshot["objects"] if not item["registry_match"])
    assert all(item["etag"] for item in snapshot["objects"])
