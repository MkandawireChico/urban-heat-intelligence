"""Evidence-gated comparison of indicators across area profiles.

Only explicit, defensible pairwise comparisons are emitted. No composite score,
normalisation, ranking, imputation or causal interpretation is performed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any


class IndicatorComparisonError(ValueError):
    """Raised for malformed or incompatible comparison requests."""


def _read_json(path: Path, label: str) -> tuple[dict[str, Any], bytes]:
    try:
        raw = path.read_bytes()
        value = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise IndicatorComparisonError(f"Cannot read {label}: {error}") from error
    if not isinstance(value, dict):
        raise IndicatorComparisonError(f"{label} must be a JSON object")
    return value, raw


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _indicator(profile: dict[str, Any], indicator_id: str) -> dict[str, Any]:
    indicators = profile.get("indicators")
    if not isinstance(indicators, list):
        raise IndicatorComparisonError("Profile has no indicator catalogue")
    matches = [
        item
        for item in indicators
        if isinstance(item, dict) and item.get("indicator_id") == indicator_id
    ]
    if len(matches) != 1:
        raise IndicatorComparisonError(
            f"Expected exactly one indicator {indicator_id!r} in profile"
        )
    return matches[0]


def _review_status(review: dict[str, Any], indicator_id: str) -> str:
    items = review.get("indicators")
    if not isinstance(items, list):
        raise IndicatorComparisonError("Review assessment has no indicator results")
    matches = [
        item
        for item in items
        if isinstance(item, dict) and item.get("indicator_id") == indicator_id
    ]
    if len(matches) != 1:
        return "review_required"
    return str(matches[0].get("status", "review_required"))


def _compatibility(
    left: dict[str, Any],
    right: dict[str, Any],
    intent: str,
) -> tuple[str, list[str], list[str]]:
    blockers: list[str] = []
    caveats: list[str] = []
    exact_fields = (
        "domain",
        "unit",
        "spatial_method",
        "boundary_version",
        "construct_id",
        "spatial_resolution",
        "temporal_granularity",
    )
    for field in exact_fields:
        if not left.get(field) or not right.get(field):
            blockers.append(f"{field} is required for comparison")
        elif left.get(field) != right.get(field):
            blockers.append(f"{field} differs")
    if intent == "same_period":
        if left.get("reference_period") != right.get("reference_period"):
            blockers.append("reference_period differs for same-period comparison")
    elif intent == "temporal_change":
        required = (
            "construct_id",
            "numerator_definition",
            "denominator_definition",
            "spatial_resolution",
            "aggregation_method",
        )
        for field in required:
            if not left.get(field) or not right.get(field):
                blockers.append(f"{field} is required for temporal-change comparison")
            elif left.get(field) != right.get(field):
                blockers.append(f"{field} differs")
        if left.get("reference_period") == right.get("reference_period"):
            blockers.append("temporal-change comparison requires distinct reference periods")
    else:
        raise IndicatorComparisonError("intent must be 'same_period' or 'temporal_change'")
    if left.get("source_id") != right.get("source_id"):
        caveats.append("Source identifiers differ; source-method equivalence needs review.")
    if left.get("source_version") != right.get("source_version"):
        caveats.append("Source versions differ; processing and calibration changes need review.")
    return ("not_comparable" if blockers else "comparable"), blockers, caveats


def compare_indicator_profiles(
    left_profile_path: str | Path,
    right_profile_path: str | Path,
    request_path: str | Path,
    left_review_path: str | Path,
    right_review_path: str | Path,
) -> dict[str, Any]:
    """Compare one declared indicator pair across two exact profile snapshots."""
    left_profile, left_raw = _read_json(Path(left_profile_path), "left profile")
    right_profile, right_raw = _read_json(Path(right_profile_path), "right profile")
    request, request_raw = _read_json(Path(request_path), "comparison request")
    left_review, _ = _read_json(Path(left_review_path), "left review assessment")
    right_review, _ = _read_json(Path(right_review_path), "right review assessment")
    for profile in (left_profile, right_profile):
        if profile.get("record_type") != "multi_source_heat_vulnerability_profile":
            raise IndicatorComparisonError("Unsupported profile record type")
    if (
        left_review.get("record_type") != "indicator_review_assessment"
        or right_review.get("record_type") != "indicator_review_assessment"
    ):
        raise IndicatorComparisonError("Review inputs must be indicator review assessment outputs")
    if left_review.get("profile_sha256") != _sha256(left_raw):
        raise IndicatorComparisonError("Left review assessment is not bound to the left profile")
    if right_review.get("profile_sha256") != _sha256(right_raw):
        raise IndicatorComparisonError("Right review assessment is not bound to the right profile")
    if request.get("schema_version") != "1.0":
        raise IndicatorComparisonError("Comparison request schema_version must be 1.0")
    comparisons = request.get("comparisons")
    if not isinstance(comparisons, list) or not comparisons:
        raise IndicatorComparisonError("Request requires at least one comparison")
    if left_profile.get("boundary", {}).get("sha256") != right_profile.get("boundary", {}).get(
        "sha256"
    ):
        raise IndicatorComparisonError("Profiles use different boundary files")
    if left_profile.get("boundary", {}).get("id_field") != right_profile.get("boundary", {}).get(
        "id_field"
    ):
        raise IndicatorComparisonError("Profiles use different area ID fields")
    left_records = left_profile.get("records")
    right_records = right_profile.get("records")
    if not isinstance(left_records, list) or not isinstance(right_records, list):
        raise IndicatorComparisonError("Profiles must contain area records")
    id_field = left_profile["boundary"]["id_field"]
    left_by_id = {str(row[id_field]): row for row in left_records}
    right_by_id = {str(row[id_field]): row for row in right_records}
    if len(left_by_id) != len(left_records) or len(right_by_id) != len(right_records):
        raise IndicatorComparisonError("Profile area IDs must be unique")
    if set(left_by_id) != set(right_by_id):
        raise IndicatorComparisonError("Profiles do not contain identical area ID sets")

    results = []
    seen: set[str] = set()
    for item in comparisons:
        if not isinstance(item, dict):
            raise IndicatorComparisonError("Each comparison must be an object")
        comparison_id = item.get("comparison_id")
        if not isinstance(comparison_id, str) or not comparison_id.strip() or comparison_id in seen:
            raise IndicatorComparisonError("comparison_id values must be non-empty and unique")
        seen.add(comparison_id)
        left_id, right_id = item.get("left_indicator_id"), item.get("right_indicator_id")
        if not isinstance(left_id, str) or not isinstance(right_id, str):
            raise IndicatorComparisonError("Each comparison requires left and right indicator IDs")
        intent = item.get("intent")
        if not isinstance(intent, str):
            raise IndicatorComparisonError("Each comparison requires a text intent")
        left = _indicator(left_profile, left_id)
        right = _indicator(right_profile, right_id)
        compatibility, blockers, caveats = _compatibility(left, right, intent)
        if _review_status(left_review, left_id) != "approved_for_screening":
            blockers.append("left indicator has not been approved for screening")
        if _review_status(right_review, right_id) != "approved_for_screening":
            blockers.append("right indicator has not been approved for screening")
        if blockers:
            compatibility = "not_comparable"
        minimum_coverage = item.get("minimum_coverage_fraction", 0.0)
        if isinstance(minimum_coverage, bool) or not isinstance(minimum_coverage, (int, float)):
            raise IndicatorComparisonError("minimum_coverage_fraction must be numeric")
        if not 0 <= minimum_coverage <= 1:
            raise IndicatorComparisonError("minimum_coverage_fraction must be between zero and one")
        area_results = []
        if compatibility == "comparable":
            for area_id in sorted(left_by_id):
                lvalue = left_by_id[area_id].get(left_id)
                rvalue = right_by_id[area_id].get(right_id)
                lstatus = left_by_id[area_id].get("indicator_statuses", {}).get(left_id, "missing")
                rstatus = (
                    right_by_id[area_id].get("indicator_statuses", {}).get(right_id, "missing")
                )
                lcoverage = left_by_id[area_id].get("indicator_coverage", {}).get(left_id)
                rcoverage = right_by_id[area_id].get("indicator_coverage", {}).get(right_id)
                coverage_ok = (
                    isinstance(lcoverage, (int, float))
                    and not isinstance(lcoverage, bool)
                    and isinstance(rcoverage, (int, float))
                    and not isinstance(rcoverage, bool)
                    and math.isfinite(lcoverage)
                    and math.isfinite(rcoverage)
                    and lcoverage >= minimum_coverage
                    and rcoverage >= minimum_coverage
                )
                valid_values = (
                    lstatus == "observed"
                    and rstatus == "observed"
                    and isinstance(lvalue, (int, float))
                    and not isinstance(lvalue, bool)
                    and math.isfinite(lvalue)
                    and isinstance(rvalue, (int, float))
                    and not isinstance(rvalue, bool)
                    and math.isfinite(rvalue)
                )
                if not coverage_ok or not valid_values:
                    status = "not_comparable_for_area"
                    delta = None
                else:
                    status = "compared"
                    delta = float(rvalue) - float(lvalue)
                area_results.append(
                    {
                        id_field: area_id,
                        "left_value": lvalue if valid_values else None,
                        "right_value": rvalue if valid_values else None,
                        "left_status": lstatus,
                        "right_status": rstatus,
                        "left_coverage_fraction": lcoverage,
                        "right_coverage_fraction": rcoverage,
                        "status": status,
                        "right_minus_left": delta,
                    }
                )
        compared_count = sum(row["status"] == "compared" for row in area_results)
        excluded_count = sum(row["status"] != "compared" for row in area_results)
        results.append(
            {
                "comparison_id": comparison_id,
                "intent": intent,
                "left_indicator_id": left_id,
                "right_indicator_id": right_id,
                "unit": left.get("unit") if compatibility == "comparable" else None,
                "compatibility": compatibility,
                "blockers": blockers,
                "caveats": caveats,
                "minimum_coverage_fraction": minimum_coverage,
                "compared_area_count": compared_count,
                "excluded_area_count": excluded_count,
                "comparison_status": (
                    "not_comparable"
                    if compatibility != "comparable"
                    else "complete"
                    if excluded_count == 0
                    else "review_required"
                ),
                "areas": area_results,
            }
        )
    overall = (
        "not_comparable"
        if all(item["compatibility"] != "comparable" for item in results)
        else "review_required"
        if any(item["comparison_status"] != "complete" for item in results)
        else "comparable"
    )
    return {
        "record_type": "indicator_comparison_assessment",
        "schema_version": "1.0",
        "status": overall,
        "left_profile_sha256": _sha256(left_raw),
        "right_profile_sha256": _sha256(right_raw),
        "request_sha256": _sha256(request_raw),
        "comparison_count": len(results),
        "comparisons": results,
        "limitations": [
            "Comparability checks are structural gates, not proof of construct validity.",
            "Review approval is required but does not establish scientific equivalence.",
            "Temporal differences are descriptive and do not establish causality.",
            "Only exact matching units, domains, spatial methods and boundary versions are admitted.",
            "Temporal-change comparisons additionally require matching construct, numerator, denominator, spatial resolution and aggregation method.",
            "Area results require observed values and both declared coverage fractions to meet the operator threshold.",
            "Missing and excluded values are not imputed; zero remains a valid observed value.",
            "No normalisation, composite score, ranking, significance test or policy recommendation is generated.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("left_profile", "right_profile", "request", "left_review", "right_review"):
        parser.add_argument(name)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        result = compare_indicator_profiles(
            args.left_profile,
            args.right_profile,
            args.request,
            args.left_review,
            args.right_review,
        )
        output = Path(args.output)
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, IndicatorComparisonError) as error:
        parser.exit(1, f"Indicator comparison failed: {error}\n")
    print(
        json.dumps(
            {
                "status": result["status"],
                "comparison_count": result["comparison_count"],
                "output": args.output,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
