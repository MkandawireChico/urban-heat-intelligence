"""Explainable screening scores; not physical cooling or health-impact estimates."""

from __future__ import annotations

from dataclasses import dataclass

from heatadapt.models import InterventionOption, PlanningArea, ScoringWeights


@dataclass(frozen=True, slots=True)
class RankedOption:
    option_id: str
    area_id: str
    intervention_type: str
    priority_score: float
    evidence_confidence: float
    lifecycle_cost: float
    component_scores: dict[str, float]


def rank_interventions(
    areas: list[PlanningArea],
    options: list[InterventionOption],
    weights: ScoringWeights | None = None,
    *,
    maintenance_years: int = 5,
) -> list[RankedOption]:
    """Rank options using declared indicators and a transparent weighted score.

    The score is a screening index, not degrees of cooling, avoided illness, or
    causal impact. Lifecycle cost is undiscounted capital plus stated maintenance.
    """
    if maintenance_years < 0:
        raise ValueError("maintenance_years must not be negative")

    active_weights = weights if weights is not None else ScoringWeights()
    area_by_id = {area.area_id: area for area in areas}
    if len(area_by_id) != len(areas):
        raise ValueError("Planning area IDs must be unique")

    weight_total = sum(
        (
            active_weights.heat,
            active_weights.population,
            active_weights.vulnerability,
            active_weights.feasibility,
            active_weights.co_benefit,
        )
    )
    ranked: list[RankedOption] = []

    for option in options:
        area = area_by_id.get(option.area_id)
        if area is None:
            raise ValueError(f"Unknown planning area: {option.area_id}")

        components = {
            "heat": area.heat_exposure * option.benefit_potential,
            "population": area.population_exposure * option.benefit_potential,
            "vulnerability": area.social_vulnerability * option.benefit_potential,
            "feasibility": option.feasibility,
            "co_benefit": option.co_benefit,
        }
        score = sum(
            getattr(active_weights, key) * value
            for key, value in components.items()
        ) / weight_total
        lifecycle_cost = (
            option.capital_cost
            + maintenance_years * option.annual_maintenance_cost
        )
        ranked.append(
            RankedOption(
                option_id=option.option_id,
                area_id=option.area_id,
                intervention_type=option.intervention_type,
                priority_score=round(score, 6),
                evidence_confidence=area.data_confidence,
                lifecycle_cost=lifecycle_cost,
                component_scores=components,
            )
        )

    return sorted(
        ranked,
        key=lambda item: (
            -item.priority_score,
            item.lifecycle_cost,
            item.option_id,
        ),
    )



@dataclass(frozen=True, slots=True)
class RankSensitivity:
    """Descriptive ranking variation across explicitly supplied alternatives."""

    option_id: str
    area_id: str
    intervention_type: str
    evidence_confidence: float
    scenario_ranks: dict[str, int]
    scenario_scores: dict[str, float]
    best_rank: int
    worst_rank: int
    mean_rank: float
    top_rank_count: int
    lifecycle_cost: float


def compare_weight_scenarios(
    areas: list[PlanningArea],
    options: list[InterventionOption],
    scenarios: dict[str, ScoringWeights],
    *,
    maintenance_years: int = 5,
) -> list[RankSensitivity]:
    """Compare option ranks across user-defined weight alternatives.

    Scenario frequencies are counts over the supplied alternatives. They are
    not probabilities, forecasts, or evidence of intervention effectiveness.
    """
    if not areas:
        raise ValueError("At least one planning area is required")
    if not options:
        raise ValueError("At least one intervention option is required")
    if len(scenarios) < 2:
        raise ValueError("At least two named weight scenarios are required")
    if any(not scenario_id.strip() for scenario_id in scenarios):
        raise ValueError("Scenario identifiers must not be empty")

    ranks_by_option: dict[str, dict[str, int]] = {
        option.option_id: {} for option in options
    }
    scores_by_option: dict[str, dict[str, float]] = {
        option.option_id: {} for option in options
    }
    option_by_id = {option.option_id: option for option in options}
    if len(option_by_id) != len(options):
        raise ValueError("Intervention option IDs must be unique")

    for scenario_id, weights in scenarios.items():
        ranked = rank_interventions(
            areas,
            options,
            weights,
            maintenance_years=maintenance_years,
        )
        for rank, result in enumerate(ranked, start=1):
            ranks_by_option[result.option_id][scenario_id] = rank
            scores_by_option[result.option_id][scenario_id] = result.priority_score

    summaries: list[RankSensitivity] = []
    for option_id, ranks in ranks_by_option.items():
        option = option_by_id[option_id]
        rank_values = list(ranks.values())
        summaries.append(
            RankSensitivity(
                option_id=option_id,
                area_id=option.area_id,
                intervention_type=option.intervention_type,
                evidence_confidence=next(
                    area.data_confidence for area in areas if area.area_id == option.area_id
                ),
                scenario_ranks=ranks,
                scenario_scores=scores_by_option[option_id],
                best_rank=min(rank_values),
                worst_rank=max(rank_values),
                mean_rank=round(sum(rank_values) / len(rank_values), 2),
                top_rank_count=sum(rank == 1 for rank in rank_values),
                lifecycle_cost=(
                    option.capital_cost
                    + maintenance_years * option.annual_maintenance_cost
                ),
            )
        )

    return sorted(
        summaries,
        key=lambda item: (
            item.mean_rank,
            item.worst_rank,
            item.lifecycle_cost,
            item.option_id,
        ),
    )
