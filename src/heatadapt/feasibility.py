"""Evidence-led intervention feasibility and lifecycle-cost screening.

The assessment records site-specific evidence supplied by an analyst. It does not
infer local feasibility or estimate intervention benefits.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

CRITERIA = {
    "land_access",
    "water_supply",
    "maintenance_capacity",
    "delivery_responsibility",
    "infrastructure_safety",
    "community_acceptance",
    "environmental_suitability",
    "equity_safeguards",
}
VERDICTS = {"verified", "partial", "unverified", "failed", "not_applicable"}
COST_CATEGORIES = {
    "installation",
    "annual_maintenance",
    "water_and_operations",
    "staffing",
    "replacement",
    "land_and_access",
    "monitoring",
}


class FeasibilityAssessmentError(ValueError):
    """Raised when a feasibility assessment is incomplete or inconsistent."""


def assess_intervention_feasibility(manifest: dict[str, Any]) -> dict[str, Any]:
    """Assess a proposed site using explicit criteria and cost coverage."""
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "1.0":
        raise FeasibilityAssessmentError("Manifest schema_version must be 1.0")
    for field in ("assessment_id", "intervention_id", "site_id", "geography", "boundary_version"):
        if not isinstance(manifest.get(field), str) or not manifest[field].strip():
            raise FeasibilityAssessmentError(f"{field} must be non-empty text")
    years = manifest.get("lifecycle_years")
    if isinstance(years, bool) or not isinstance(years, int) or not 1 <= years <= 50:
        raise FeasibilityAssessmentError("lifecycle_years must be an integer from 1 to 50")
    cost_unit = manifest.get("cost_unit")
    if not isinstance(cost_unit, str) or not cost_unit.strip():
        raise FeasibilityAssessmentError("cost_unit must be explicit and consistent")

    raw_criteria = manifest.get("criteria")
    if not isinstance(raw_criteria, list):
        raise FeasibilityAssessmentError("criteria must be an array")
    by_id: dict[str, dict[str, Any]] = {}
    for item in raw_criteria:
        if not isinstance(item, dict):
            raise FeasibilityAssessmentError("Each criterion must be an object")
        criterion_id = item.get("criterion_id")
        if (
            not isinstance(criterion_id, str)
            or criterion_id not in CRITERIA
            or criterion_id in by_id
        ):
            raise FeasibilityAssessmentError(f"Unknown or duplicate criterion: {criterion_id!r}")
        verdict = item.get("verdict")
        if not isinstance(verdict, str) or verdict not in VERDICTS:
            raise FeasibilityAssessmentError(f"{criterion_id} has an invalid verdict")
        rationale = item.get("rationale")
        evidence_ref = item.get("evidence_reference")
        if not isinstance(rationale, str) or not rationale.strip():
            raise FeasibilityAssessmentError(f"{criterion_id} requires a rationale")
        if verdict in {"verified", "partial", "failed"} and (
            not isinstance(evidence_ref, str) or not evidence_ref.strip()
        ):
            raise FeasibilityAssessmentError(
                f"{criterion_id} requires an evidence reference for {verdict}"
            )
        if verdict == "not_applicable" and not rationale.strip():
            raise FeasibilityAssessmentError(
                f"{criterion_id} requires justification when not applicable"
            )
        by_id[criterion_id] = item

    missing_criteria = sorted(CRITERIA - set(by_id))
    failed = sorted(key for key, value in by_id.items() if value["verdict"] == "failed")
    incomplete = sorted(
        key
        for key in CRITERIA
        if key not in by_id or by_id[key]["verdict"] in {"partial", "unverified"}
    )
    if any(value["verdict"] == "not_applicable" for value in by_id.values()):
        incomplete.extend(
            key for key, value in by_id.items() if value["verdict"] == "not_applicable"
        )

    raw_costs = manifest.get("lifecycle_costs")
    if not isinstance(raw_costs, dict):
        raise FeasibilityAssessmentError("lifecycle_costs must be an object")
    unknown_costs = set(raw_costs) - COST_CATEGORIES
    if unknown_costs:
        raise FeasibilityAssessmentError(
            f"Unknown lifecycle cost categories: {sorted(unknown_costs)}"
        )
    costs: dict[str, float | None] = {}
    for category in sorted(COST_CATEGORIES):
        value = raw_costs.get(category)
        if value is None:
            costs[category] = None
            continue
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise FeasibilityAssessmentError(
                f"{category} must be a finite non-negative amount or null"
            )
        costs[category] = float(value)

    required_costs = (
        "installation",
        "annual_maintenance",
        "water_and_operations",
        "staffing",
        "replacement",
        "land_and_access",
        "monitoring",
    )
    missing_costs = [key for key in required_costs if costs[key] is None]
    known_total = (
        float(costs["installation"] or 0)
        + years * float(costs["annual_maintenance"] or 0)
        + float(costs["land_and_access"] or 0)
        + float(costs["replacement"] or 0)
        + years
        * sum(float(costs[key] or 0) for key in ("water_and_operations", "staffing", "monitoring"))
    )
    status = (
        "not_feasible"
        if failed
        else (
            "review_required"
            if missing_criteria or incomplete or missing_costs
            else "feasible_for_review"
        )
    )
    return {
        "record_type": "intervention_feasibility_assessment",
        "schema_version": "1.0",
        "assessment_id": manifest["assessment_id"],
        "intervention_id": manifest["intervention_id"],
        "site_id": manifest["site_id"],
        "geography": manifest["geography"],
        "boundary_version": manifest["boundary_version"],
        "status": status,
        "criteria": [
            {
                "criterion_id": key,
                "verdict": by_id[key]["verdict"] if key in by_id else "unverified",
                "rationale": by_id[key]["rationale"] if key in by_id else "No assessment supplied",
                "evidence_reference": by_id[key].get("evidence_reference")
                if key in by_id
                else None,
            }
            for key in sorted(CRITERIA)
        ],
        "missing_criteria": missing_criteria,
        "failed_criteria": failed,
        "incomplete_criteria": sorted(set(incomplete)),
        "cost_unit": cost_unit,
        "lifecycle_years": years,
        "lifecycle_costs": costs,
        "known_cost_subtotal": round(known_total, 6),
        "missing_cost_categories": missing_costs,
        "cost_total_status": "complete" if not missing_costs else "incomplete_known_subtotal_only",
        "limitations": [
            "All criteria and costs are analyst-supplied and require source verification.",
            "Feasible for review is not project approval, procurement authority or proof of delivery capacity.",
            "Known cost subtotal excludes categories recorded as unknown and is not a complete budget when any category is missing.",
            "Annual operating categories are multiplied by the selected lifecycle years; replacement is entered as a one-time lifecycle amount.",
            "No cooling, exposure, health or causal benefit is estimated.",
            "Not-applicable criteria require explicit rationale and prevent a fully cleared status.",
            "Land permission, water access, maintenance capacity and delivery responsibility require site-specific confirmation.",
        ],
    }


def assess_file(path: str | Path) -> dict[str, Any]:
    try:
        manifest = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FeasibilityAssessmentError(f"Cannot read feasibility manifest: {error}") from error
    return assess_intervention_feasibility(manifest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        result = assess_file(args.manifest)
        output = Path(args.output)
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, FeasibilityAssessmentError) as error:
        parser.exit(1, f"Feasibility assessment failed: {error}\n")
    print(
        json.dumps({"status": result["status"], "assessment_id": result["assessment_id"]}, indent=2)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
