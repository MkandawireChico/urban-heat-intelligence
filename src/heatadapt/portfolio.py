"""Budget-constrained intervention portfolio enumeration.

Benefits are analyst-entered screening values, not measured cooling or health
outcomes. The engine enumerates feasible subsets and reports trade-offs; it
does not select a policy winner.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
from pathlib import Path
from typing import Any


class PortfolioError(ValueError):
    """Raised when portfolio assumptions are incomplete or inconsistent."""


def _number(value: Any, label: str, *, minimum: float = 0.0, maximum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PortfolioError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result < minimum or (maximum is not None and result > maximum):
        raise PortfolioError(f"{label} is outside its permitted range")
    return result


def optimise_portfolios(manifest: dict[str, Any]) -> dict[str, Any]:
    """Enumerate portfolios under declared budget, feasibility and equity rules."""
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "1.0":
        raise PortfolioError("schema_version must be 1.0")
    budget = _number(manifest.get("budget"), "budget")
    cost_unit = manifest.get("cost_unit")
    if not isinstance(cost_unit, str) or not cost_unit.strip():
        raise PortfolioError("cost_unit must be explicit")
    constraints = manifest.get("constraints")
    if not isinstance(constraints, dict):
        raise PortfolioError("constraints must be an object")
    minimum_areas = constraints.get("minimum_areas_covered", 1)
    maximum_per_area = constraints.get("maximum_options_per_area", 1)
    if isinstance(minimum_areas, bool) or not isinstance(minimum_areas, int) or minimum_areas < 1:
        raise PortfolioError("minimum_areas_covered must be a positive integer")
    if (
        isinstance(maximum_per_area, bool)
        or not isinstance(maximum_per_area, int)
        or maximum_per_area < 1
    ):
        raise PortfolioError("maximum_options_per_area must be a positive integer")
    maximum_share = _number(
        constraints.get("maximum_budget_share_per_area", 1.0),
        "maximum_budget_share_per_area",
        maximum=1.0,
    )
    candidates = manifest.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise PortfolioError("candidates must be a non-empty array")
    if len(candidates) > 18:
        raise PortfolioError("At most 18 candidates are supported per exact enumeration")
    ids: set[str] = set()
    parsed: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    for item in candidates:
        if not isinstance(item, dict):
            raise PortfolioError("Each candidate must be an object")
        option_id, area_id = item.get("option_id"), item.get("area_id")
        if not isinstance(option_id, str) or not option_id.strip() or option_id in ids:
            raise PortfolioError("Candidate option_id values must be non-empty and unique")
        ids.add(option_id)
        if not isinstance(area_id, str) or not area_id.strip():
            raise PortfolioError(f"{option_id}: area_id must be non-empty text")
        status = item.get("feasibility_status")
        if status not in {"feasible_for_review", "review_required", "not_feasible"}:
            raise PortfolioError(f"{option_id}: invalid feasibility_status")
        if status != "feasible_for_review":
            excluded.append({"option_id": option_id, "reason": f"feasibility status is {status}"})
            continue
        screening = item.get("screening_status")
        if screening != "approved_for_portfolio_screening":
            excluded.append(
                {"option_id": option_id, "reason": "not approved for portfolio screening"}
            )
            continue
        evidence = item.get("benefit_evidence_reference")
        if not isinstance(evidence, str) or not evidence.strip():
            raise PortfolioError(f"{option_id}: benefit evidence reference is required")
        cost = _number(item.get("lifecycle_cost"), f"{option_id}.lifecycle_cost")
        benefit = _number(item.get("benefit_score"), f"{option_id}.benefit_score", maximum=1.0)
        parsed.append(
            {
                "option_id": option_id,
                "area_id": area_id,
                "lifecycle_cost": cost,
                "benefit_score": benefit,
                "benefit_evidence_reference": evidence.strip(),
            }
        )
    if not parsed:
        raise PortfolioError("No candidates passed the feasibility and screening gates")
    portfolios: list[dict[str, Any]] = []
    for size in range(1, len(parsed) + 1):
        for subset in itertools.combinations(parsed, size):
            total_cost = sum(item["lifecycle_cost"] for item in subset)
            if total_cost > budget + 1e-9:
                continue
            area_costs: dict[str, float] = {}
            area_counts: dict[str, int] = {}
            for item in subset:
                area_costs[item["area_id"]] = (
                    area_costs.get(item["area_id"], 0.0) + item["lifecycle_cost"]
                )
                area_counts[item["area_id"]] = area_counts.get(item["area_id"], 0) + 1
            if len(area_costs) < minimum_areas or any(
                count > maximum_per_area for count in area_counts.values()
            ):
                continue
            if total_cost > 0 and any(
                area_cost / total_cost > maximum_share + 1e-9 for area_cost in area_costs.values()
            ):
                continue
            benefit_total = sum(item["benefit_score"] for item in subset)
            portfolios.append(
                {
                    "option_ids": sorted(item["option_id"] for item in subset),
                    "option_count": len(subset),
                    "areas_covered": sorted(area_costs),
                    "area_count": len(area_costs),
                    "lifecycle_cost": round(total_cost, 6),
                    "budget_remaining": round(budget - total_cost, 6),
                    "budget_utilisation": round(total_cost / budget, 6) if budget else 0.0,
                    "summed_screening_benefit": round(benefit_total, 6),
                    "mean_screening_benefit": round(benefit_total / len(subset), 6),
                    "area_cost_shares": {
                        key: round(value / total_cost, 6) if total_cost else 0.0
                        for key, value in sorted(area_costs.items())
                    },
                }
            )
    if not portfolios:
        status = "no_portfolio_satisfies_constraints"
        frontier: list[dict[str, Any]] = []
    else:
        # Keep portfolios not dominated on total screening benefit and lower cost.
        frontier = []
        for candidate in portfolios:
            dominated = any(
                other["summed_screening_benefit"] >= candidate["summed_screening_benefit"]
                and other["lifecycle_cost"] <= candidate["lifecycle_cost"]
                and (
                    other["summed_screening_benefit"] > candidate["summed_screening_benefit"]
                    or other["lifecycle_cost"] < candidate["lifecycle_cost"]
                )
                for other in portfolios
            )
            if not dominated:
                frontier.append(candidate)
        frontier.sort(
            key=lambda item: (
                item["lifecycle_cost"],
                -item["summed_screening_benefit"],
                item["option_ids"],
            )
        )
        status = "portfolios_available_for_review"
    return {
        "record_type": "intervention_portfolio_optimisation",
        "schema_version": "1.0",
        "status": status,
        "budget": budget,
        "cost_unit": cost_unit.strip(),
        "candidate_count": len(candidates),
        "eligible_candidate_count": len(parsed),
        "excluded_candidates": excluded,
        "feasible_portfolio_count": len(portfolios),
        "pareto_frontier": frontier,
        "constraints_applied": {
            "minimum_areas_covered": minimum_areas,
            "maximum_options_per_area": maximum_per_area,
            "maximum_budget_share_per_area": maximum_share,
        },
        "limitations": [
            "Benefit scores are analyst-supplied screening assumptions, not measured cooling, exposure or health effects.",
            "Only candidates marked feasible_for_review and approved_for_portfolio_screening are eligible.",
            "Feasible for review does not mean project approval, procurement clearance or delivery authorisation.",
            "Summed benefits assume additivity and do not model interaction, overlap, displacement or diminishing returns.",
            "The Pareto frontier shows cost-benefit trade-offs; it does not identify a universally optimal policy.",
            "Budget and lifecycle costs use the declared common cost unit and cost horizon.",
            "Equity is represented only by the explicit geographic coverage and budget-share constraints supplied by the analyst.",
            "No missing values are imputed and no candidate is promoted automatically.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        result = optimise_portfolios(manifest)
        output = Path(args.output)
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, PortfolioError) as error:
        parser.exit(1, f"Portfolio optimisation failed: {error}\n")
    print(
        json.dumps(
            {
                "status": result["status"],
                "feasible_portfolio_count": result["feasible_portfolio_count"],
                "pareto_frontier_count": len(result["pareto_frontier"]),
                "output": args.output,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
