#!/usr/bin/env python3
"""Verify Phase 4 evidence and assemble a reproducible delivery package."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

STATUS_FILES = {
    1: "data/reference/phase4_prompt1_thermal_coverage_definition.json",
    2: "data/reference/phase4_prompt2_aster_ged_emissivity.json",
    3: "data/reference/phase4_prompt3_alternative_landsat.json",
    4: "data/reference/phase4_prompt4_alternative_thermal_sources.json",
    5: "data/reference/phase4_prompt5_thermal_evidence_decision.json",
    6: "data/reference/phase4_prompt6_spatial_products_status.json",
    7: "data/reference/phase4_prompt7_population_processing_status.json",
    8: "data/reference/phase4_prompt8_landcover_osm_status.json",
    9: "data/reference/phase4_prompt9_spatial_cross_indicator_qa_status.json",
}
PROCESSING_SCRIPTS = [
    "scripts/freeze_phase4_thermal_coverage_definition.py",
    "scripts/audit_aster_ged_emissivity_support.py",
    "scripts/audit_alternative_landsat_acquisitions.py",
    "scripts/audit_phase4_prompt4_thermal_sources.py",
    "scripts/validate_phase4_prompt5_thermal_decision.py",
    "scripts/build_phase4_prompt6_vegetation_products.py",
    "scripts/build_phase4_prompt7_population_products.py",
    "scripts/build_phase4_prompt8_landcover_osm_products.py",
    "scripts/build_phase4_prompt9_spatial_cross_indicator_qa.py",
]
BOUNDARY_SHA256 = "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"
OSM_TIMESTAMP = "2027-01-01T05:41:48Z"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return value


def get_artifact(status: dict[str, Any]) -> dict[str, Any] | None:
    artifact = status.get("artifact")
    if isinstance(artifact, dict) and artifact.get("id"):
        return {
            "id": artifact.get("id"),
            "name": artifact.get("name"),
            "sha256": artifact.get("sha256"),
            "size_bytes": artifact.get("size_bytes"),
            "expires_at": artifact.get("expires_at") or artifact.get("expires"),
            "independently_downloaded_and_verified": artifact.get(
                "independently_downloaded_and_verified", False
            ),
        }
    workflow = status.get("workflow")
    if isinstance(workflow, dict) and workflow.get("artifact_id"):
        return {
            "id": workflow.get("artifact_id"),
            "name": workflow.get("artifact_name"),
            "sha256": workflow.get("artifact_sha256"),
            "size_bytes": None,
            "expires_at": None,
            "independently_downloaded_and_verified": False,
        }
    if status.get("artifact_id"):
        return {
            "id": status.get("artifact_id"),
            "name": status.get("artifact_name"),
            "sha256": status.get("artifact_sha256"),
            "size_bytes": status.get("artifact_size_bytes"),
            "expires_at": status.get("artifact_expires_at"),
            "independently_downloaded_and_verified": False,
        }
    return None


def classify_products(s: dict[int, dict[str, Any]]) -> list[dict[str, str]]:
    return [
        {"product": "Landsat 8/9 surface-temperature evidence", "classification": "analytically_held",
         "status": s[5].get("decision_status", "unknown"),
         "reason": "Corrected-grid post-QA temporal union, common-scene support and per-area support are not verified. The 0.990% screen is not established."},
        {"product": "ASTER GED emissivity", "classification": "analytically_held",
         "status": s[2].get("status", "unknown"),
         "reason": "Historical emissivity is not contemporaneous LST; native Blantyre export and audit remain pending."},
        {"product": "Alternative Landsat inventory", "classification": "analytically_held",
         "status": s[3].get("status", "unknown"),
         "reason": "Catalogue inventory does not establish corrected-grid pixel QA or analytical acceptance."},
        {"product": "Alternative thermal-source catalogue", "classification": "analytically_held",
         "status": s[4].get("status", "unknown"),
         "reason": "ECOSTRESS, MODIS, VIIRS and Sentinel-3 candidates lack native raster QA, measured support and representativeness assessment."},
        {"product": "Sentinel-2 NDVI scene products", "classification": "review_required",
         "status": "review_required_two_scene_within_window_summary",
         "reason": "Two checksum-verified Blantyre NDVI scenes (2025-09-04 and 2025-10-16) now produce a within-window median, observation-count raster and scene masks. The outputs remain review-required; two dates do not establish seasonal conditions, and the reported 63.14% union is a rectangular raster-window fraction, not city-boundary coverage."},
        {"product": "WorldPop 2024 aligned population", "classification": "review_required",
         "status": s[7].get("status", "unknown"),
         "reason": "Processing completed, but source is an alpha modelled estimate; 2,053 of 23,636 cells lack counts and 13 areas fall below the descriptive 95% support screen."},
        {"product": "ESA WorldCover 2021", "classification": "review_required",
         "status": s[8].get("status", "unknown"),
         "reason": "Class-area processing completed, but no local Blantyre reference sample or confusion matrix establishes local thematic accuracy."},
        {"product": "OpenStreetMap planning-area indicators", "classification": "review_required",
         "status": "refreshed_2027_01_01_completeness_unknown",
         "reason": "The 1 January 2027 snapshot was revalidated and reaggregated for 26 areas. Completeness and positional quality remain unknown; relation-only multipolygons are omitted."},
        {"product": "Integrated spatial cross-indicator QA", "classification": "review_required",
         "status": s[9].get("status", "unknown"),
         "reason": "Spatial identity and support checks passed, but source dates differ, coverage is uneven and source fitness is not equivalent to temporal comparability."},
    ]


def build_assessment(root: Path) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, str]]]:
    statuses: dict[int, dict[str, Any]] = {}
    status_files = []
    for prompt, relative in STATUS_FILES.items():
        path = root / relative
        if not path.is_file():
            raise FileNotFoundError(f"Missing Phase 4 status file: {relative}")
        payload = read_json(path)
        statuses[prompt] = payload
        status_files.append({"path": relative, "sha256": sha256_file(path), "bytes": path.stat().st_size})

    p1, p5, p6, p7, p8, p9 = (statuses[i] for i in (1, 5, 6, 7, 8, 9))
    pipeline_status_path = root / "data/reference/phase4_prompt10_reproducible_pipeline_status.json"
    if not pipeline_status_path.is_file():
        raise FileNotFoundError("Missing Prompt 10 pipeline status and source-package rebuild receipt")
    pipeline_status = read_json(pipeline_status_path)
    source_rebuild = pipeline_status.get("source_package_rebuild")
    if (
        pipeline_status.get("available_source_products_rebuilt") is not True
        or not isinstance(source_rebuild, dict)
        or source_rebuild.get("workflow_result") != "success"
        or source_rebuild.get("source_files_verified") != 53
        or source_rebuild.get("output_files_verified") != 19
        or source_rebuild.get("artifact_independently_downloaded_and_verified") is not True
    ):
        raise ValueError("Verified available-source product rebuild provenance is required")
    if p1.get("expected_study_area_cells") != 262633:
        raise ValueError("Thermal grid denominator must remain 262,633 cells")
    if p1.get("grid", {}).get("crs") != "EPSG:32736":
        raise ValueError("Thermal grid CRS must remain EPSG:32736")
    if p1.get("grid", {}).get("boundary_sha256") != BOUNDARY_SHA256:
        raise ValueError("Frozen thermal boundary checksum mismatch")
    if p5.get("decision_status") != "not_accepted_pending_verified_fixed_grid_pixel_qa" or p5.get("publication_status") != "hold":
        raise ValueError("Thermal hold changed; explicit evidence review is required")
    vegetation = p6.get("vegetation", {})
    real_products = vegetation.get("real_scene_products")
    if vegetation.get("real_scene_products_generated") is not True or not isinstance(real_products, dict):
        raise ValueError("Prompt 6 real-scene NDVI products and provenance are required")
    if (
        real_products.get("workflow_run_id") != 53193117339
        or real_products.get("artifact_id") != 18422382926
        or real_products.get("source_asset_checksums_verified") is not True
        or real_products.get("ndvi_processing_summaries_verified") is not True
        or real_products.get("planning_area_lineage_verified") is not True
        or real_products.get("scene_dates") != ["2025-09-04", "2025-10-16"]
    ):
        raise ValueError("Prompt 6 real-scene NDVI provenance does not match the verified run")
    if p7.get("results", {}).get("planning_area_count") != 26 or p8.get("planning_area_count") != 26:
        raise ValueError("Population and land-cover summaries must cover 26 planning areas")
    if p9.get("geography", {}).get("planning_area_count") != 26:
        raise ValueError("Prompt 9 must reconcile 26 planning areas")
    freshness = p9.get("source_freshness", {})
    if freshness.get("osm_area_summary_snapshot") != OSM_TIMESTAMP:
        raise ValueError("Prompt 9 OSM summary must use the verified 1 January 2027 snapshot")
    if freshness.get("area_summary_matches_latest_archived_snapshot") is not True:
        raise ValueError("Prompt 9 OSM freshness reconciliation is incomplete")
    if p9.get("osm_refresh_verification", {}).get("status") != "passed":
        raise ValueError("Prompt 9 OSM source verification has not passed")
    if p9.get("governance", {}).get("nso_23_ward_crosswalk_approved") is not False:
        raise ValueError("No NSO ward crosswalk approval is recorded")
    if p9.get("governance", {}).get("composite_score_or_ranking_created") is not False:
        raise ValueError("A composite score or ranking must not be generated")

    scripts = []
    for relative in PROCESSING_SCRIPTS:
        path = root / relative
        scripts.append({"path": relative, "sha256": sha256_file(path)} if path.is_file()
                       else {"path": relative, "status": "not_present_on_prompt10_branch"})

    artifacts = []
    for prompt, payload in statuses.items():
        artifact = get_artifact(payload)
        workflow = payload.get("workflow", {})
        if not isinstance(workflow, dict):
            workflow = {}
        if artifact or workflow.get("run_id") or payload.get("workflow_run_id"):
            artifacts.append({
                "prompt": prompt,
                "workflow_run_id": workflow.get("run_id") or payload.get("workflow_run_id"),
                "workflow_result": workflow.get("result"),
                "artifact": artifact,
            })

    products = classify_products(statuses)
    counts = {key: sum(item["classification"] == key for item in products)
              for key in ("accepted", "review_required", "analytically_held")}
    manifest = {
        "schema_version": "1.0.0",
        "record_type": "phase4_prompt10_reproducible_pipeline_manifest",
        "study_area": "Blantyre City, Malawi",
        "execution_mode": "verified_source_package_product_rebuild_plus_repository_evidence_reconciliation",
        "scope": "Rebuild available WorldPop, WorldCover, OSM and Sentinel-2 products from the checksum-verified 53-file source package, then reconcile Phase 4 source records, stage lineage, frozen geography, artifact references and product decisions.",
        "source_package_rebuild": {
            "workflow_run_id": source_rebuild["workflow_run_id"],
            "artifact_id": source_rebuild["artifact_id"],
            "artifact_sha256": source_rebuild["artifact_sha256"],
            "source_file_count": source_rebuild["source_files_verified"],
            "output_file_count": source_rebuild["output_files_verified"],
            "source_package_archive_sha256": source_rebuild["source_package_archive_sha256"],
            "thermal_products_rebuilt": False,
        },
        "source_status_files": status_files,
        "processing_script_inventory": scripts,
        "stage_statuses": [
            {"prompt": i, "stage": name, "status": statuses[i].get("status") or statuses[i].get("decision_status") or statuses[i].get("publication_status")}
            for i, name in [
                (1, "thermal coverage grid freeze"), (2, "ASTER GED emissivity audit"),
                (3, "alternative Landsat inventory"), (4, "alternative thermal inventory"),
                (5, "thermal evidence decision"), (6, "thermal and vegetation products"),
                (7, "WorldPop aligned processing"), (8, "WorldCover and OSM processing"),
                (9, "spatial cross-indicator QA"),
            ]
        ],
        "artifact_registry": artifacts,
        "frozen_geography": {
            "planning_area_count": 26,
            "planning_area_boundary_sha256": p9["geography"]["planning_area_boundary_sha256"],
            "dissolved_boundary_sha256": BOUNDARY_SHA256,
            "thermal_grid": {"crs": "EPSG:32736", "resolution_m": 30, "cells": 262633, "union_threshold_fraction": 0.0099, "minimum_valid_cells": 2601},
            "population_grid": {"crs": "EPSG:32736", "resolution_m": 100, "width": 175, "height": 216, "cells": 23636},
            "cell_level_join_permitted": False,
            "nso_ward_crosswalk_approved": False,
        },
        "product_register": products,
        "classification_counts": counts,
        "reproducibility_limits": [
            "Available WorldPop, WorldCover, OSM and Sentinel-2 products were rebuilt from the checksum-verified source package and real-scene NDVI artifact.",
            "The source package was acquired in a separate source-package workflow; this rebuild verifies and processes its 53 source files rather than repeating every provider acquisition.",
            "Landsat and ASTER GED thermal products remain analytically held and were not rebuilt; corrected-grid pixel QA and native ASTER GED export are still outstanding.",
            "Prompt 6 generated two real Sentinel-2 NDVI scene products; they remain review-required and are not a seasonal comparison or citywide publication approval.",
            "No citywide thermal product is accepted. No thermal interpolation, seasonal comparison, trend or composite score is generated.",
        ],
    }
    report = {
        "schema_version": "1.0.0",
        "record_type": "phase4_prompt10_delivery_assessment",
        "status": "completed_with_review_required_and_analytically_held_products",
        "pipeline_execution": {
            "mode": "verified_source_package_product_rebuild_plus_repository_evidence_reconciliation",
            "status": "passed",
            "phase4_status_records_verified": len(statuses),
            "planning_area_count": 26,
            "osm_snapshot": OSM_TIMESTAMP,
            "available_source_products_rebuilt": True,
            "source_package_rebuild_run_id": source_rebuild["workflow_run_id"],
            "source_package_rebuild_artifact_id": source_rebuild["artifact_id"],
            "source_package_files_verified": source_rebuild["source_files_verified"],
            "rebuilt_output_files_verified": source_rebuild["output_files_verified"],
            "thermal_products_rebuilt": False,
            "thermal_publication_status": "hold",
        },
        "product_classification_counts": counts,
        "delivery_decision": "Available WorldPop, WorldCover, OSM and Sentinel-2 products have been rebuilt from the verified source package. Thermal products remain analytically held, and all available products retain review-required status; the package is not ready for unrestricted analytical publication.",
        "accepted_products": [],
        "review_required_products": [p["product"] for p in products if p["classification"] == "review_required"],
        "analytically_held_products": [p["product"] for p in products if p["classification"] == "analytically_held"],
        "outstanding_requirements": [
            "Complete corrected-grid Landsat pixel QA and assess the 2,601-cell temporal-union screen.",
            "Acquire and audit native ASTER GED export if emissivity context is still needed; do not treat it as contemporaneous LST.",
            "Complete visual review and assess the two-scene NDVI products before any publication; do not describe the within-window summary as a seasonal baseline or trend.",
            "Review WorldPop missingness and alpha-model limitations before analytical use.",
            "Obtain local WorldCover reference samples or a confusion matrix before making local accuracy claims.",
            "Document OSM relation omissions, completeness and positional uncertainty; preserve ODbL attribution.",
            "Keep 26 provisional planning areas separate from the 23 NSO wards until an approved crosswalk exists.",
            "Do not publish heat-risk scores, vulnerability rankings, intervention rankings or citywide thermal claims.",
        ],
        "merge_or_deployment_performed": False,
    }
    return manifest, report, products


def write_outputs(output_dir: Path, manifest: dict[str, Any], report: dict[str, Any], products: list[dict[str, str]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "phase4_prompt10_pipeline_manifest.json": json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        "phase4_prompt10_delivery_assessment.json": json.dumps(report, indent=2, sort_keys=True) + "\n",
    }
    for name, content in paths.items():
        (output_dir / name).write_text(content, encoding="utf-8")
    csv_path = output_dir / "phase4_prompt10_product_register.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["product", "classification", "status", "reason"])
        writer.writeheader()
        writer.writerows(products)
    checksums = {name: sha256_file(output_dir / name) for name in (*paths, csv_path.name)}
    (output_dir / "phase4_prompt10_output_checksums.json").write_text(
        json.dumps(checksums, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/phase4_prompt10"))
    args = parser.parse_args()
    root = args.repo_root.resolve()
    output_dir = args.output_dir if args.output_dir.is_absolute() else root / args.output_dir
    manifest, report, products = build_assessment(root)
    write_outputs(output_dir, manifest, report, products)
    print(json.dumps({
        "status": report["status"],
        "phase4_status_records_verified": report["pipeline_execution"]["phase4_status_records_verified"],
        "classification_counts": report["product_classification_counts"],
        "output_dir": str(output_dir),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
