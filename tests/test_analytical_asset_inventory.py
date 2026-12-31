"""Validate the analytical asset inventory and key provenance exceptions."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "data/analytical_asset_inventory.json"


def _inventory() -> dict:
    return json.loads(INVENTORY.read_text(encoding="utf-8"))


def test_repository_asset_inventory_counts_and_raster_exclusion() -> None:
    summary = _inventory()["summary"]
    assert summary["repository_tracked_file_count"] == 438
    assert summary["tracked_analytical_asset_file_count"] == 52
    assert summary["tracked_boundary_files"] == 8
    assert summary["tracked_processed_files"] == 42
    assert summary["tracked_raw_files"] == 0
    assert summary["tracked_public_data_files"] == 2
    assert summary["tracked_raster_binary_count"] == 0
    assert summary["tracked_raster_sidecar_count"] == 6


def test_deployment_bundle_paths_are_distinguished_from_git_assets() -> None:
    bundle = _inventory()["deployment_bundle"]
    assert len(bundle["runtime_paths_not_tracked_in_git"]) == 5
    assert len(bundle["raster_inputs_not_tracked_in_git"]) == 3
    assert len(bundle["generated_csvs"]) == 3
    assert bundle["archive"]["filename_digest_matches_documented_sha256"] is True
    assert bundle["archive"]["current_audit_byte_reverification"] is False


def test_november_sentinel2_scene_uses_expanded_cloud_search() -> None:
    products = _inventory()["source_assets"]["sentinel2"]["products"]
    nov28 = next(item for item in products if item["date"] == "2025-11-28")
    assert nov28["cloud_cover_percent"] > 20
    assert nov28["cloud_cover_percent"] <= nov28["expanded_search_max_cloud_cover_percent"]
    assert nov28["scene_present_in_expanded_search"] is True
    assert nov28["integrated_in_current_join"] is False


def test_landsat_thermal_support_is_recorded_as_held() -> None:
    audit = _inventory()["source_assets"]["landsat"]["thermal_support_audit"]
    assert audit["post_qa_union_pixels"] == 362
    assert audit["post_qa_common_pixels"] == 0
    assert audit["user_confirmed_spatial_coverage_target_percent"] == 0.99
    assert audit["publication_status"] == "held_insufficient_post_qa_coverage"


def test_worldcover_checksum_gap_is_explicit() -> None:
    wc = _inventory()["source_assets"]["worldcover"]
    assert wc["clipped_raster_sha256_in_sidecar"]
    assert wc["clipped_raster_sha256_in_sidecar"] == wc["clipped_raster_sha256_in_deployment_manifest"]
    assert wc["clipped_raster_sha256_in_source_provenance"] is None


def test_storage_contains_no_raster_binary_objects() -> None:
    summary = _inventory()["summary"]
    assert summary["storage_object_count"] == 22
    assert summary["storage_registry_count"] == 17
    assert summary["storage_tiff_objects"] == 0
