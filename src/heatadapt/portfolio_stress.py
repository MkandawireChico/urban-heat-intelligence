"""Uncertainty-aware portfolio stress testing.

Scenario ranges are explicit analyst assumptions. Results are deterministic
stress tests, not probabilities, forecasts or measured intervention outcomes.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from heatadapt.portfolio import PortfolioError, optimise_portfolios


class PortfolioStressError(ValueError):
    """Raised for invalid stress-test assumptions."""


def _finite(value: Any, label: str, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PortfolioStressError(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result < minimum:
        raise PortfolioStressError(f"{label} must be finite and at least {minimum}")
    return result


def stress_test_portfolios(manifest: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "1.0":
        raise PortfolioStressError("schema_version must be 1.0")
    base = manifest.get("base_request")
    scenarios = manifest.get("scenarios")
    if not isinstance(base, dict) or not isinstance(scenarios, list) or len(scenarios) < 2:
        raise PortfolioStressError("base_request and at least two scenarios are required")
    base_candidates = base.get("candidates")
    if not isinstance(base_candidates, list) or not base_candidates:
        raise PortfolioStressError("base_request must contain candidates")
    base_ids = [item.get("option_id") for item in base_candidates if isinstance(item, dict)]
    if len(base_ids) != len(base_candidates) or len(set(base_ids)) != len(base_ids):
        raise PortfolioStressError("Base candidate IDs must be present and unique")
    if len(base_candidates) > 18:
        raise PortfolioStressError("At most 18 candidates are supported")
    scenario_ids: set[str] = set()
    results: list[dict[str, Any]] = []
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            raise PortfolioStressError("Each scenario must be an object")
        scenario_id = scenario.get("scenario_id")
        if (
            not isinstance(scenario_id, str)
            or not scenario_id.strip()
            or scenario_id in scenario_ids
        ):
            raise PortfolioStressError("Scenario IDs must be non-empty and unique")
        scenario_ids.add(scenario_id)
        budget_factor = _finite(scenario.get("budget_factor", 1.0), f"{scenario_id}.budget_factor")
        cost_factor = _finite(scenario.get("cost_factor", 1.0), f"{scenario_id}.cost_factor")
        benefit_factor = _finite(
            scenario.get("benefit_factor", 1.0), f"{scenario_id}.benefit_factor"
        )
        feasibility_overrides = scenario.get("feasibility_overrides", [])
        if not isinstance(feasibility_overrides, list) or any(
            not isinstance(value, str) or value not in base_ids for value in feasibility_overrides
        ):
            raise PortfolioStressError(
                f"{scenario_id}: feasibility_overrides must reference known candidates"
            )
        if len(set(feasibility_overrides)) != len(feasibility_overrides):
            raise PortfolioStressError(f"{scenario_id}: duplicate feasibility override")
        constraints_override = scenario.get("constraints")
        if constraints_override is not None and not isinstance(constraints_override, dict):
            raise PortfolioStressError(f"{scenario_id}: constraints must be an object")
        request = {
            **base,
            "budget": _finite(base.get("budget"), "base budget") * budget_factor,
            "constraints": {**base.get("constraints", {}), **(constraints_override or {})},
            "candidates": [],
        }
        for candidate in base_candidates:
            item = dict(candidate)
            item["lifecycle_cost"] = (
                _finite(item.get("lifecycle_cost"), f"{item.get('option_id')}.lifecycle_cost")
                * cost_factor
            )
            item["benefit_score"] = min(
                1.0,
                _finite(item.get("benefit_score"), f"{item.get('option_id')}.benefit_score")
                * benefit_factor,
            )
            if item["option_id"] in feasibility_overrides:
                item["feasibility_status"] = "review_required"
            request["candidates"].append(item)
        try:
            outcome = optimise_portfolios(request)
        except PortfolioError as error:
            raise PortfolioStressError(f"{scenario_id}: {error}") from error
        results.append(
            {
                "scenario_id": scenario_id,
                "assumptions": {
                    "budget_factor": budget_factor,
                    "cost_factor": cost_factor,
                    "benefit_factor": benefit_factor,
                    "feasibility_overrides": sorted(feasibility_overrides),
                    "constraints": request["constraints"],
                },
                "budget": outcome["budget"],
                "status": outcome["status"],
                "feasible_portfolio_count": outcome["feasible_portfolio_count"],
                "pareto_frontier": outcome["pareto_frontier"],
                "excluded_candidates": outcome["excluded_candidates"],
            }
        )
    portfolio_keys: set[tuple[str, ...]] = set()
    for result in results:
        for portfolio in result["pareto_frontier"]:
            portfolio_keys.add(tuple(portfolio["option_ids"]))
    stability = []
    for key in sorted(portfolio_keys):
        present = [
            result["scenario_id"]
            for result in results
            if any(tuple(item["option_ids"]) == key for item in result["pareto_frontier"])
        ]
        stability.append(
            {
                "option_ids": list(key),
                "frontier_scenario_count": len(present),
                "scenario_count": len(results),
                "frontier_scenario_fraction": round(len(present) / len(results), 6),
                "present_in_scenarios": present,
            }
        )
    stability.sort(
        key=lambda item: (
            -int(item["frontier_scenario_count"]),
            tuple(str(option_id) for option_id in item["option_ids"]),
        )
    )
    return {
        "record_type": "intervention_portfolio_stress_test",
        "schema_version": "1.0",
        "status": "stress_test_complete",
        "scenario_count": len(results),
        "scenario_results": results,
        "frontier_recurrence": stability,
        "interpretation": [
            "Scenario fractions count declared scenarios; they are not probabilities.",
            "A portfolio appearing on several frontiers is not thereby proven optimal or equitable.",
            "Stress factors and feasibility overrides are analyst assumptions, not forecasts.",
            "Benefit scores remain screening assumptions, not measured cooling, exposure or health outcomes.",
            "Candidate interactions, spatial spillovers, diminishing returns and implementation delays are not modelled.",
            "A scenario frontier is conditional on its declared budget, cost, benefit and geographic constraints.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        payload = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        result = stress_test_portfolios(payload)
        output = Path(args.output)
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, PortfolioStressError) as error:
        parser.exit(1, f"Portfolio stress testing failed: {error}\n")
    print(
        json.dumps(
            {
                "status": result["status"],
                "scenario_count": result["scenario_count"],
                "frontier_recurrence_count": len(result["frontier_recurrence"]),
                "output": args.output,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
