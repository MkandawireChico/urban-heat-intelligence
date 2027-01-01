#!/usr/bin/env python3
"""Validate the Phase 4 final acceptance review and preserve analytical holds."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def validate_review(report: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if report.get("record_type") != "phase4_final_acceptance_review":
        errors.append("Unexpected review record_type")

    population = report.get("population", {})
    grid = population.get("grid", {})
    if grid.get("study_mask_cells") != 23636:
        errors.append("WorldPop grid denominator differs from frozen 23,636 cells")
    if population.get("supported_cells", 0) + population.get("missing_cells", 0) != 23636:
        errors.append("WorldPop supported and missing cells do not reconcile")
    if population.get("status") != "review_required_nonuniform_spatial_support":
        errors.append("WorldPop must remain review-required")
    if population.get("zero_support_cells_imputed") is not False:
        errors.append("WorldPop missing cells must not be imputed")

    ndvi = report.get("sentinel2_ndvi", {})
    if ndvi.get("seasonal_comparison_approved") is not False:
        errors.append("Two-scene NDVI evidence must not approve seasonal comparison")
    if "rectangular raster window" not in ndvi.get("coverage_denominator_warning", ""):
        errors.append("NDVI coverage denominator warning is missing")
    exact_aoi = ndvi.get("exact_aoi_coverage", {})
    if exact_aoi.get("study_area_pixels") != 2363842:
        errors.append("NDVI exact AOI pixel denominator is missing or changed")
    if exact_aoi.get("union_valid_pixels") != 2363013:
        errors.append("NDVI exact AOI union support is missing or changed")
    if exact_aoi.get("common_valid_pixels") != 2350907:
        errors.append("NDVI exact AOI common support is missing or changed")
    if exact_aoi.get("planning_area_count") != 26:
        errors.append("NDVI exact AOI report must include all 26 planning areas")
    if exact_aoi.get("planning_areas_with_union_support_at_or_above_95_percent") != 26:
        errors.append("NDVI union support must be reported for all 26 planning areas")

    worldcover = report.get("worldcover", {})
    if worldcover.get("local_reference_sample_available") is not False:
        errors.append("WorldCover local accuracy status is unsupported")
    if worldcover.get("status") != "review_required_local_accuracy_not_assessed":
        errors.append("WorldCover must remain review-required")

    osm = report.get("openstreetmap", {})
    if osm.get("relations_included") is not False:
        errors.append("OSM relation omission must remain explicit")
    if osm.get("status") != "review_required_completeness_unknown":
        errors.append("OSM completeness must remain unknown")

    cross = report.get("cross_indicator_reconciliation", {})
    if cross.get("status") != "reconciled_current_worldpop_lineage":
        errors.append("Prompt 9 WorldPop lineage refresh is not recorded as reconciled")
    if cross.get("current_population_grid_cells") != 23636:
        errors.append("Current WorldPop grid denominator differs from 23,636 cells")
    if cross.get("refreshed_cross_indicator_csv_population_cells") != 23636:
        errors.append("Refreshed Prompt 9 CSV does not reconcile to the current grid")
    if cross.get("refreshed_supported_cells") != 21583 or cross.get("refreshed_missing_cells") != 2053:
        errors.append("Refreshed Prompt 9 supported/missing cell totals do not reconcile")
    if cross.get("combined_priority_or_ranking_approved") is not False:
        errors.append("Combined priority/ranking must remain unapproved")

    landsat = report.get("landsat", {})
    if landsat.get("publication_status") != "hold":
        errors.append("Landsat thermal publication hold was removed")
    if landsat.get("post_qa_union_valid_cells", 0) >= landsat.get("corrected_grid", {}).get("union_target_cells", 2601):
        errors.append("Landsat temporal-union threshold failure is not reflected")
    if landsat.get("post_qa_common_valid_cells") != 0:
        errors.append("Landsat common-scene intersection should remain zero")
    if landsat.get("temporal_union_screen_passed") is not False:
        errors.append("Landsat temporal-union screen must remain failed")
    if report.get("aster_ged", {}).get("native_grid_support_reproduced") is not False:
        errors.append("ASTER GED native support must not be claimed as reproduced")

    decision = report.get("overall_decision", {})
    if decision.get("accepted_products") != 0:
        errors.append("No product has passed all acceptance gates")
    if decision.get("thermal_publication_hold") is not True:
        errors.append("Thermal publication hold must remain active")
    if decision.get("merge_or_deployment_performed") is not False:
        errors.append("This review must not claim a merge or deployment")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/reference/phase4_final_acceptance_review.json"),
    )
    args = parser.parse_args()
    report = json.loads(args.input.read_text(encoding="utf-8"))
    errors = validate_review(report)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, indent=2))
        return 1
    print(json.dumps({
        "valid": True,
        "review_status": report.get("review_status"),
        "accepted_products": report["overall_decision"]["accepted_products"],
        "thermal_publication_hold": report["overall_decision"]["thermal_publication_hold"],
        "cross_indicator_status": report["cross_indicator_reconciliation"]["status"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
