import pytest

from heatadapt.models import InterventionOption, PlanningArea, ScoringWeights
from heatadapt.scoring import rank_interventions


def test_higher_exposure_and_vulnerability_raise_priority() -> None:
    areas = [
        PlanningArea("a", "Area A", 0.9, 0.8, 0.9),
        PlanningArea("b", "Area B", 0.3, 0.4, 0.2),
    ]
    options = [
        InterventionOption("opt-a", "a", "shade", 100, 10, 0.8, 0.8),
        InterventionOption("opt-b", "b", "shade", 100, 10, 0.8, 0.8),
    ]
    result = rank_interventions(areas, options)
    assert result[0].option_id == "opt-a"
    assert result[0].priority_score > result[1].priority_score


def test_lifecycle_cost_includes_maintenance_assumption() -> None:
    area = PlanningArea("a", "Area A", 0.8, 0.8, 0.8)
    option = InterventionOption("opt-a", "a", "trees", 500, 20, 0.7, 0.9)
    result = rank_interventions([area], [option], maintenance_years=4)
    assert result[0].lifecycle_cost == 580


def test_unknown_area_is_rejected() -> None:
    option = InterventionOption("opt-a", "missing", "trees", 500, 20, 0.7, 0.9)
    with pytest.raises(ValueError, match="Unknown planning area"):
        rank_interventions([], [option])


def test_invalid_indicator_is_rejected() -> None:
    with pytest.raises(ValueError, match="heat_exposure"):
        PlanningArea("a", "Area A", 1.2, 0.8, 0.8)


def test_weights_must_have_positive_total() -> None:
    with pytest.raises(ValueError, match="positive"):
        ScoringWeights(0, 0, 0, 0, 0)


def test_results_are_sorted_deterministically() -> None:
    area = PlanningArea("a", "Area A", 0.5, 0.5, 0.5)
    options = [
        InterventionOption("b", "a", "shade", 100, 0, 0.5, 0.5),
        InterventionOption("a", "a", "trees", 100, 0, 0.5, 0.5),
    ]
    result = rank_interventions([area], options)
    assert [item.option_id for item in result] == ["a", "b"]

from heatadapt.scoring import compare_weight_scenarios


def test_weight_sensitivity_reports_rank_variation_without_probabilities() -> None:
    areas = [
        PlanningArea("a", "Area A", 0.9, 0.2, 0.3),
        PlanningArea("b", "Area B", 0.2, 0.9, 0.9),
    ]
    options = [
        InterventionOption("shade-a", "a", "shade", 100, 10, 0.8, 0.8),
        InterventionOption("shade-b", "b", "shade", 100, 10, 0.8, 0.8),
    ]
    scenarios = {
        "heat-led": ScoringWeights(heat=0.7, population=0.1, vulnerability=0.1,
                                   feasibility=0.05, co_benefit=0.05),
        "equity-led": ScoringWeights(heat=0.05, population=0.2, vulnerability=0.6,
                                     feasibility=0.1, co_benefit=0.05),
    }

    result = compare_weight_scenarios(areas, options, scenarios)

    assert {item.option_id for item in result} == {"shade-a", "shade-b"}
    assert all(set(item.scenario_ranks) == set(scenarios) for item in result)
    assert all(item.best_rank <= item.worst_rank for item in result)
    assert all(item.top_rank_count in (0, 1, 2) for item in result)
    by_id = {item.option_id: item for item in result}
    assert by_id["shade-a"].scenario_ranks == {"heat-led": 1, "equity-led": 2}
    assert by_id["shade-b"].scenario_ranks == {"heat-led": 2, "equity-led": 1}


def test_weight_sensitivity_requires_two_scenarios() -> None:
    area = PlanningArea("a", "Area A", 0.5, 0.5, 0.5)
    option = InterventionOption("o", "a", "shade", 10, 1, 0.5, 0.5)
    with pytest.raises(ValueError, match="At least two"):
        compare_weight_scenarios([area], [option], {"single": ScoringWeights()})


def test_weight_sensitivity_rejects_duplicate_option_ids() -> None:
    area = PlanningArea("a", "Area A", 0.5, 0.5, 0.5)
    option = InterventionOption("same", "a", "shade", 100, 0, 0.5, 0.5)
    with pytest.raises(ValueError, match="unique"):
        compare_weight_scenarios(
            [area],
            [option, option],
            {"first": ScoringWeights(), "second": ScoringWeights()},
        )


def test_non_finite_costs_are_rejected() -> None:
    with pytest.raises(ValueError, match="capital_cost"):
        InterventionOption("opt", "a", "shade", float("nan"), 0, 0.5, 0.5)
    with pytest.raises(ValueError, match="annual_maintenance_cost"):
        InterventionOption("opt", "a", "shade", 10, float("inf"), 0.5, 0.5)


def test_non_finite_weights_are_rejected() -> None:
    with pytest.raises(ValueError, match="weights"):
        ScoringWeights(heat=float("nan"))
    with pytest.raises(ValueError, match="weights"):
        ScoringWeights(heat=1e308, population=1e308)


def test_weight_sensitivity_rejects_empty_area_or_option_lists() -> None:
    scenarios = {"first": ScoringWeights(), "second": ScoringWeights(heat=0.4)}
    with pytest.raises(ValueError, match="planning area"):
        compare_weight_scenarios([], [], scenarios)
    area = PlanningArea("a", "Area A", 0.5, 0.5, 0.5)
    with pytest.raises(ValueError, match="intervention option"):
        compare_weight_scenarios([area], [], scenarios)
