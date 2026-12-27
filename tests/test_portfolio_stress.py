from __future__ import annotations

import pytest

from heatadapt.portfolio_stress import PortfolioStressError, stress_test_portfolios


def _base() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "base_request": {
            "schema_version": "1.0",
            "budget": 100,
            "cost_unit": "MWK",
            "constraints": {
                "minimum_areas_covered": 2,
                "maximum_options_per_area": 1,
                "maximum_budget_share_per_area": 0.7,
            },
            "candidates": [
                {
                    "option_id": "a",
                    "area_id": "A",
                    "lifecycle_cost": 40,
                    "benefit_score": 0.8,
                    "benefit_evidence_reference": "e:a",
                    "feasibility_status": "feasible_for_review",
                    "screening_status": "approved_for_portfolio_screening",
                },
                {
                    "option_id": "b",
                    "area_id": "B",
                    "lifecycle_cost": 40,
                    "benefit_score": 0.7,
                    "benefit_evidence_reference": "e:b",
                    "feasibility_status": "feasible_for_review",
                    "screening_status": "approved_for_portfolio_screening",
                },
                {
                    "option_id": "c",
                    "area_id": "C",
                    "lifecycle_cost": 30,
                    "benefit_score": 0.6,
                    "benefit_evidence_reference": "e:c",
                    "feasibility_status": "feasible_for_review",
                    "screening_status": "approved_for_portfolio_screening",
                },
            ],
        },
        "scenarios": [
            {"scenario_id": "baseline"},
            {"scenario_id": "cost_pressure", "cost_factor": 1.5, "budget_factor": 0.9},
            {"scenario_id": "delivery_disruption", "feasibility_overrides": ["a"]},
        ],
    }


def test_stress_test_compares_declared_scenarios_and_recurrence() -> None:
    result = stress_test_portfolios(_base())
    assert result["scenario_count"] == 3
    assert len(result["scenario_results"]) == 3
    assert result["status"] == "stress_test_complete"
    assert all("frontier_scenario_fraction" in row for row in result["frontier_recurrence"])


def test_feasibility_override_removes_candidate_from_eligible_set() -> None:
    result = stress_test_portfolios(_base())
    disrupted = next(
        row for row in result["scenario_results"] if row["scenario_id"] == "delivery_disruption"
    )
    assert any(item["option_id"] == "a" for item in disrupted["excluded_candidates"])


def test_benefit_factor_is_capped_and_cost_factor_changes_budget_fit() -> None:
    payload = _base()
    payload["scenarios"] = [
        {"scenario_id": "normal"},
        {"scenario_id": "benefit_up", "benefit_factor": 2.0},
        {"scenario_id": "cost_up", "cost_factor": 3.0},
    ]
    result = stress_test_portfolios(payload)
    normal = result["scenario_results"][0]
    cost_up = result["scenario_results"][2]
    assert normal["feasible_portfolio_count"] > cost_up["feasible_portfolio_count"]
    assert all(
        item["summed_screening_benefit"] <= item["option_count"]
        for scenario in result["scenario_results"]
        for item in scenario["pareto_frontier"]
    )


def test_rejects_duplicate_scenario_ids_and_unknown_override() -> None:
    payload = _base()
    payload["scenarios"][1]["scenario_id"] = "baseline"
    with pytest.raises(PortfolioStressError, match="unique"):
        stress_test_portfolios(payload)
    payload = _base()
    payload["scenarios"][1]["feasibility_overrides"] = ["missing"]
    with pytest.raises(PortfolioStressError, match="known candidates"):
        stress_test_portfolios(payload)


def test_requires_at_least_two_scenarios() -> None:
    payload = _base()
    payload["scenarios"] = payload["scenarios"][:1]
    with pytest.raises(PortfolioStressError, match="at least two"):
        stress_test_portfolios(payload)
