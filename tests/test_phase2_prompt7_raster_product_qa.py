import json
from pathlib import Path

from scripts.audit_phase2_raster_products import build_report


def fixture_data():
    # Keep this audit suite independent of raster binaries and external services.
    inventory = {
        "audit_date": "2026-12-31",
        "summary": {
            "tracked_raster_binary_count": 0,
            "tracked_raster_sidecar_count": 1,
            "storage_tiff_objects": 0,
        },
        "tracked_assets": [],
        "source_assets": {
            "worldpop": {
                "dataset_id": "worldpop-2024",
                "file_name": "population.tif",
                "raster_validation_status": "passed_local_validation",
                "tracked_in_git": False,
                "storage_raster_present": False,
                "review_status": "review_required",
            },
            "landsat": {
                "dataset_id": "landsat-2025",
                "scene_count": 5,
                "scene_ids": ["a", "b", "c", "d", "e"],
                "central_provenance_individual_asset_hashes_for_all_scenes": False,
                "grid_alignment_status": "transforms differ",
                "thermal_support_audit": {
                    "post_qa_union_coverage_fraction": 0.001378,
                    "post_qa_common_pixels": 0,
                    "publication_status": "held",
                },
            },
            "sentinel2": {
                "dataset_id": "sentinel-2",
                "products": [
                    {"date": "2025-09-04", "valid_pixel_fraction": 0.49, "review_status": "review_required"},
                ],
            },
            "worldcover": {
                "dataset_id": "worldcover-2021",
                "raster_tracked_in_git": False,
                "raster_present_in_storage": False,
                "clipped_raster_sha256_in_sidecar": "abc",
                "clipped_raster_sha256_in_source_provenance": None,
                "clipped_raster_sha256_in_deployment_manifest": "abc",
                "local_accuracy_assessment": "not_performed",
            },
        },
    }
    freeze = {
        "record_type": "phase2_prompt6_analysis_geography_grid_freeze",
        "grid": {
            "crs": "EPSG:32736",
            "resolution_m": 100,
            "width": 175,
            "height": 216,
            "bounds": {"west": 710300, "south": 8241900, "east": 727800, "north": 8263500},
            "mask_inside_cells": 23636,
        },
    }
    return inventory, freeze


def test_report_holds_thermal_publication_on_low_coverage_and_zero_common_support(tmp_path):
    inventory, freeze = fixture_data()
    report = build_report(inventory, freeze, tmp_path)
    topics = {item["topic"] for item in report["findings"]}
    assert report["status"] == "blocked_pending_raster_binary_reacquisition_and_review"
    assert "Landsat thermal coverage" in topics
    assert "Landsat temporal common support" in topics
    assert report["products"]["landsat"]["thermal_support"]["post_qa_common_pixels"] == 0


def test_metadata_does_not_claim_pixel_inspection_or_binary_availability(tmp_path):
    inventory, freeze = fixture_data()
    report = build_report(inventory, freeze, tmp_path)
    assert report["repository_evidence"]["pixel_level_inspection_performed"] is False
    assert report["products"]["worldpop"]["status"] == "metadata_only_binary_unavailable"
    assert report["products"]["sentinel2"]["pixel_level_independent_inspection"] is False


def test_worldcover_checksum_mismatch_and_local_accuracy_are_flagged(tmp_path):
    inventory, freeze = fixture_data()
    report = build_report(inventory, freeze, tmp_path)
    topics = {item["topic"] for item in report["findings"]}
    assert "WorldCover checksum reconciliation" in topics
    assert "WorldCover local accuracy" in topics


def test_grid_contract_rejects_unexpected_crs():
    inventory, freeze = fixture_data()
    freeze["grid"]["crs"] = "EPSG:4326"
    try:
        build_report(inventory, freeze, Path("."))
    except ValueError as exc:
        assert "CRS/resolution mismatch" in str(exc)
    else:
        raise AssertionError("Expected frozen-grid contract rejection")
