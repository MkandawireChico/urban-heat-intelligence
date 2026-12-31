#!/usr/bin/env python3
"""Audit raster provenance and readiness against the frozen Blantyre grid.

The output is a readiness decision, not a substitute for pixel-level QA.

This audit deliberately separates metadata evidence from pixel-level inspection.
It never promotes a sidecar or summary table into proof that a GeoTIFF is present.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def build_report(inventory: dict[str, Any], freeze: dict[str, Any], root: Path) -> dict[str, Any]:
    summary = inventory.get("summary", {})
    assets = inventory.get("source_assets", {})
    findings: list[dict[str, str]] = []
    products: dict[str, Any] = {}

    if freeze.get("record_type") != "phase2_prompt6_analysis_geography_grid_freeze":
        raise ValueError("Unexpected frozen-grid record type")
    grid = freeze.get("grid", {})
    if grid.get("crs") != "EPSG:32736" or grid.get("resolution_m") != 100:
        raise ValueError("Frozen grid CRS/resolution mismatch")

    for name in ("worldpop", "landsat", "sentinel2", "worldcover"):
        source = assets.get(name, {})
        products[name] = {
            "dataset_id": source.get("dataset_id"),
            "tracked_source_rasters_in_git": source.get("tracked_in_git", source.get("raster_tracked_in_git", False)),
            "raster_present_in_storage": source.get("storage_raster_present", source.get("raster_present_in_storage", False)),
            "pixel_level_independent_inspection": False,
            "status": "metadata_only_binary_unavailable",
        }

    worldpop = assets.get("worldpop", {})
    products["worldpop"].update({
        "file_name": worldpop.get("file_name"),
        "release": worldpop.get("release"),
        "release_status": worldpop.get("release_status"),
        "raster_validation_status_recorded": worldpop.get("raster_validation_status"),
        "review_status": worldpop.get("review_status"),
    })
    if worldpop.get("raster_validation_status") == "passed_local_validation" and not worldpop.get("storage_raster_present"):
        findings.append({"severity": "high", "topic": "WorldPop binary availability", "detail": "WorldPop is recorded as locally validated, but the raster is not tracked in Git or present in registered storage. Reacquire the exact checksummed source before grid harmonisation."})

    landsat = assets.get("landsat", {})
    thermal = landsat.get("thermal_support_audit", {})
    products["landsat"].update({
        "scene_count": landsat.get("scene_count"),
        "scene_ids": landsat.get("scene_ids", []),
        "grid_alignment_status": landsat.get("grid_alignment_status"),
        "thermal_support": thermal,
        "citywide_thermal_publication_status": thermal.get("publication_status", "not_recorded"),
    })
    if thermal.get("post_qa_union_coverage_fraction", 1) < 0.0099:
        findings.append({"severity": "critical", "topic": "Landsat thermal coverage", "detail": f"Post-QA union coverage is {thermal.get('post_qa_union_coverage_fraction', 0):.6%}, below the recorded 0.99% target. City-wide thermal interpretation and publication stay on hold."})
    if thermal.get("post_qa_common_pixels", 1) == 0:
        findings.append({"severity": "critical", "topic": "Landsat temporal common support", "detail": "The five-scene post-QA common valid-pixel intersection is zero. A city-wide seasonal comparison or trend is unsupported."})
    if landsat.get("central_provenance_individual_asset_hashes_for_all_scenes") is False:
        findings.append({"severity": "high", "topic": "Landsat scene provenance", "detail": "Central provenance does not contain individual asset hashes for all five scenes. Preserve per-scene input hashes and scene metadata before regenerating products."})

    sentinel = assets.get("sentinel2", {})
    sentinel_products = sentinel.get("products", [])
    products["sentinel2"].update({
        "product_count": len(sentinel_products),
        "products": [
            {
                "date": item.get("date"),
                "scene_id": item.get("scene_id"),
                "cloud_cover_percent": item.get("cloud_cover_percent"),
                "valid_pixel_fraction": item.get("valid_pixel_fraction"),
                "output_sha256": item.get("output_sha256"),
                "integrated_in_current_join": item.get("integrated_in_current_join"),
                "review_status": item.get("review_status"),
            } for item in sentinel_products
        ],
    })
    for item in sentinel_products:
        if item.get("review_status") != "approved":
            findings.append({"severity": "medium", "topic": f"Sentinel-2 NDVI {item.get('date')}", "detail": "Metadata reports review_required. Pixel values, geographic support, SCL artefacts and suitability for cross-date comparison have not been independently approved."})
        if item.get("date") == "2025-11-28" and (item.get("cloud_cover_percent") or 0) > 20:
            findings.append({"severity": "medium", "topic": "Expanded-search Sentinel-2 scene", "detail": "The 2025-11-28 scene exceeds the standard 20% cloud threshold and must remain excluded from routine comparisons until separately reviewed."})

    worldcover = assets.get("worldcover", {})
    products["worldcover"].update({
        "reference_year": worldcover.get("reference_year"),
        "product_version": worldcover.get("product_version"),
        "resolution_meters": worldcover.get("resolution_meters"),
        "local_accuracy_assessment": worldcover.get("local_accuracy_assessment"),
        "summary_valid_classified_pixel_coverage_fraction": worldcover.get("summary_valid_classified_pixel_coverage_fraction"),
        "clipped_raster_sha256_in_sidecar": worldcover.get("clipped_raster_sha256_in_sidecar"),
        "clipped_raster_sha256_in_source_provenance": worldcover.get("clipped_raster_sha256_in_source_provenance"),
        "clipped_raster_sha256_in_deployment_manifest": worldcover.get("clipped_raster_sha256_in_deployment_manifest"),
        "review_status": worldcover.get("summary_review_status"),
    })
    if worldcover.get("clipped_raster_sha256_in_source_provenance") != worldcover.get("clipped_raster_sha256_in_sidecar"):
        findings.append({"severity": "high", "topic": "WorldCover checksum reconciliation", "detail": "The clipped raster checksum is absent or inconsistent in source provenance. Reconcile provenance before approving the derived raster."})
    if worldcover.get("local_accuracy_assessment") != "passed":
        findings.append({"severity": "medium", "topic": "WorldCover local accuracy", "detail": "No local reference sample or confusion matrix is recorded. Global validation does not establish local Blantyre classification accuracy."})

    sidecars = [item for item in inventory.get("tracked_assets", []) if item.get("role") == "raster_processing_sidecar"]
    missing_sidecars = [item["path"] for item in sidecars if not (root / item["path"]).is_file()]
    binary_count = summary.get("tracked_raster_binary_count", 0)
    storage_tiffs = summary.get("storage_tiff_objects", 0)
    findings.append({
        "severity": "critical",
        "topic": "Raster binary inspection unavailable",
        "detail": f"Repository inventory records {binary_count} tracked raster binaries and {storage_tiffs} registered storage TIFFs. No binary pixels, native transforms, CRS, NoData masks or frozen-grid alignment were independently inspected in this audit."
    })

    return {
        "schema_version": "1.0.0",
        "record_type": "phase2_prompt7_raster_product_qa",
        "status": "blocked_pending_raster_binary_reacquisition_and_review",
        "review_date": inventory.get("audit_date"),
        "baseline": {
            "grid_record_type": freeze.get("record_type"),
            "crs": grid.get("crs"),
            "resolution_m": grid.get("resolution_m"),
            "width": grid.get("width"),
            "height": grid.get("height"),
            "bounds": grid.get("bounds"),
            "mask_inside_cells": grid.get("mask_inside_cells"),
        },
        "repository_evidence": {
            "tracked_raster_binary_count": binary_count,
            "tracked_raster_sidecar_count": summary.get("tracked_raster_sidecar_count"),
            "registered_storage_tiff_count": storage_tiffs,
            "sidecar_count": len(sidecars),
            "missing_tracked_sidecars": missing_sidecars,
            "pixel_level_inspection_performed": False,
        },
        "products": products,
        "findings": findings,
        "processing_decisions": {
            "do_not_resample_or_publish_until_binary_reacquired": True,
            "do_not_assume_sidecar_valid_pixel_fraction_is_study_area_coverage": True,
            "population_counts": "conservative area-weighted remapping; preserve totals over common valid support",
            "continuous_lst_ndvi": "valid-pixel-aware aggregation; preserve NoData and valid fractions",
            "categorical_worldcover": "class area fractions or documented majority; never bilinear class codes",
            "qa_flags": "nearest-neighbour or conservative logical aggregation appropriate to flag semantics",
            "grid_alignment": "verify CRS, affine transform, dimensions, bounds and mask coverage against frozen EPSG:32736 100 m template before producing any target-grid raster",
        },
        "limitations": [
            "This report audits repository metadata and provenance records, not the pixel content of unavailable GeoTIFF binaries.",
            "Source-level valid-pixel fractions are not equivalent to coverage inside the frozen Blantyre mask.",
            "The WorldPop R2025A v1 release is recorded as alpha and still requires source-level review.",
            "Landsat LST is not air, indoor, personal or clinical heat risk.",
            "The 26 analysis polygons remain provisional planning areas; the separate 23 NSO wards are not crosswalked.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, default=Path("data/analytical_asset_inventory.json"))
    parser.add_argument("--grid-freeze", type=Path, default=Path("data/reference/phase2_prompt6_analysis_geography_grid_freeze.json"))
    parser.add_argument("--output", type=Path, default=Path("data/reference/phase2_prompt7_raster_product_qa.json"))
    args = parser.parse_args()
    report = build_report(load_json(args.inventory), load_json(args.grid_freeze), Path.cwd())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Raster QA status: {report['status']}")
    print(f"Products assessed: {len(report['products'])}; findings: {len(report['findings'])}")
    print(f"Report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
