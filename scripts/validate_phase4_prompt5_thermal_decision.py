#!/usr/bin/env python3
"""Validate the fail-closed Phase 4 Prompt 5 thermal evidence decision."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def validate(record: dict) -> list[str]:
    errors: list[str] = []
    if record.get("record_type") != "phase4_prompt5_thermal_evidence_decision":
        errors.append("Unexpected record_type")
    if record.get("decision_status") != "not_accepted_pending_verified_fixed_grid_pixel_qa":
        errors.append("Decision must remain not accepted until fixed-grid pixel QA is verified")
    if record.get("publication_status") != "hold":
        errors.append("Publication status must remain hold")
    basis = record.get("frozen_acceptance_basis", {})
    if basis.get("grid_crs") != "EPSG:32736":
        errors.append("Frozen grid CRS must be EPSG:32736")
    if basis.get("study_area_cells") != 262633:
        errors.append("Frozen denominator must be 262633 cells")
    if basis.get("minimum_unique_post_qa_valid_cells") != 2601:
        errors.append("Temporal-union threshold must be 2601 cells")
    if basis.get("temporal_union_target_fraction") != 0.0099:
        errors.append("Temporal-union target must be 0.0099")
    landsat = record.get("evidence_assessment", {}).get("landsat_8_9_collection_2_level_2", {})
    if landsat.get("corrected_grid_post_qa_union_cells") is not None:
        errors.append("Corrected-grid Landsat union is unverified and must remain null")
    if landsat.get("acceptance_threshold_met") is not None:
        errors.append("Landsat threshold result must remain unknown pending pixel QA")
    decision = record.get("decision", {})
    for key in (
        "citywide_thermal_product_accepted",
        "landsat_composite_approved",
        "seasonal_comparison_approved",
        "trend_analysis_approved",
        "alternative_source_approved_as_landsat_replacement",
        "interpolation_or_gap_filling_permitted",
    ):
        if decision.get(key) is not False:
            errors.append(f"{key} must be false")
    for product in ("ecostress_l2t_lste_v002", "modis_mod11a1_v061", "viirs_vnp21a1d_v002"):
        assessment = record.get("evidence_assessment", {}).get(product, {})
        if assessment.get("pixel_level_qa_complete") is not False:
            errors.append(f"{product} must not claim completed pixel QA")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, default=Path(
        "data/reference/phase4_prompt5_thermal_evidence_decision.json"
    ))
    args = parser.parse_args()
    record = json.loads(args.record.read_text(encoding="utf-8"))
    errors = validate(record)
    if errors:
        raise SystemExit("\n".join(errors))
    print(json.dumps({
        "status": "valid_fail_closed_decision",
        "decision_status": record["decision_status"],
        "publication_status": record["publication_status"],
        "grid_crs": record["frozen_acceptance_basis"]["grid_crs"],
        "study_area_cells": record["frozen_acceptance_basis"]["study_area_cells"],
        "minimum_union_cells": record["frozen_acceptance_basis"]["minimum_unique_post_qa_valid_cells"]
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
