from __future__ import annotations

import pytest

from heatadapt.portfolio import PortfolioError, optimise_portfolios


def _candidate(
    option_id: str,
    area_id: str,
    cost: float,
    benefit: float,
    *,
    feasibility: str = "feasible_for_review",
    screening: str = "approved_for_portfolio_screening",
) -> dict[str, object]:
    return {
        "option_id": option_id,
        "area_id": area_id,
        "lifecycle_cost": cost,
        "benefit_score": benefit,
        "benefit_evidence_reference": f"evidence:{option_id}",
        "feasibility_status": feasibility,
        "screening_status": screening,
    }


def _manifest(candidates: list[dict[str, object]]) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "budget": 100,
        "cost_unit": "MWK",
        "constraints": {
            "minimum_areas_covered": 2,
            "maximum_options_per_area": 1,
            "maximum_budget_share_per_area": 0.7,
        },
        "candidates": candidates,
    }


def test_enumerates_budget_and_equity_constrained_portfolios() -> None:
    result = optimise_portfolios(
        [
            _manifest(
                [
                    _candidate("a1", "A", 40, 0.8),
                    _candidate("b1", "B", 40, 0.7),
                    _candidate("c1", "C", 30, 0.6),
                ]
            )
        ][0]
    )
    assert result["status"] == "portfolios_available_for_review"
    assert result["feasible_portfolio_count"] == 3
    assert all(item["area_count"] >= 2 for item in result["pareto_frontier"])


def test_excludes_unreviewed_and_failed_candidates() -> None:
    result = optimise_portfolios(
        _manifest(
            [
                _candidate("a1", "A", 20, 0.8, screening="review_required"),
                _candidate("b1", "B", 20, 0.7, feasibility="not_feasible"),
                _candidate("c1", "C", 20, 0.6),
                _candidate("d1", "D", 20, 0.5),
            ]
        )
    )
    assert result["eligible_candidate_count"] == 2
    assert len(result["excluded_candidates"]) == 2
    assert result["feasible_portfolio_count"] == 1


def test_rejects_area_budget_concentration() -> None:
    manifest = _manifest(
        [
            _candidate("a1", "A", 70, 0.8),
            _candidate("b1", "B", 30, 0.6),
        ]
    )
    manifest["constraints"]["maximum_budget_share_per_area"] = 0.6
    result = optimise_portfolios(manifest)
    assert result["feasible_portfolio_count"] == 0
    assert result["status"] == "no_portfolio_satisfies_constraints"


def test_rejects_duplicate_ids_and_bad_benefit() -> None:
    duplicate = _manifest(
        [
            _candidate("same", "A", 10, 0.5),
            _candidate("same", "B", 10, 0.6),
        ]
    )
    with pytest.raises(PortfolioError, match="unique"):
        optimise_portfolios(duplicate)
    bad = _manifest([_candidate("x", "A", 10, 1.2)])
    with pytest.raises(PortfolioError, match="permitted range"):
        optimise_portfolios(bad)


def test_exact_enumeration_has_candidate_limit() -> None:
    candidates = [_candidate(f"x{i}", f"A{i}", 1, 0.1) for i in range(19)]
    with pytest.raises(PortfolioError, match="18 candidates"):
        optimise_portfolios(_manifest(candidates))


def test_cost_unit_and_budget_are_explicit() -> None:
    manifest = _manifest([_candidate("a", "A", 1, 0.5)])
    manifest["cost_unit"] = ""
    with pytest.raises(PortfolioError, match="cost_unit"):
        optimise_portfolios(manifest)
