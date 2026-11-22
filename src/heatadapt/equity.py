"""Transparent calculations for the seven candidate equity indicators.

This module calculates arithmetic only. Callers must supply validated, comparable
inputs and retain the provenance and review state alongside every result.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

MetricId = Literal["EQ-01", "EQ-02", "EQ-03", "EQ-04", "EQ-05", "EQ-06", "EQ-07"]
MetricStatus = Literal[
    "blocked_missing_data", "blocked_quality_gate", "not_calculable",
    "calculated_provisional",
]


@dataclass(frozen=True, slots=True)
class EquityObservation:
    metric_id: MetricId
    numerator: float | None
    denominator: float | None
    comparison_numerator: float | None = None
    comparison_denominator: float | None = None
    unit: str = "proportion"
    source_ids: tuple[str, ...] = ()
    source_versions: tuple[str, ...] = ()
    geography: str = ""
    boundary_version: str = ""
    reference_period: str = ""
    quality_gate_passed: bool = False
    privacy_reviewed: bool = False
    spatial_temporal_compatibility_confirmed: bool = False


@dataclass(frozen=True, slots=True)
class EquityResult:
    metric_id: str
    status: MetricStatus
    value: float | None
    unit: str
    formula: str
    explanation: str
    source_ids: tuple[str, ...]
    source_versions: tuple[str, ...]
    geography: str
    boundary_version: str
    reference_period: str
    limitations: tuple[str, ...]


FORMULAS = {
    "EQ-01": "eligible population reached / eligible population",
    "EQ-02": "allocated modelled benefit / total modelled benefit",
    "EQ-03": "resource share / validated need share",
    "EQ-04": "coverage rate for group A - coverage rate for group B",
    "EQ-05": "burden attributed to group / total recorded burden",
    "EQ-06": "participants represented / defined eligible stakeholder set",
    "EQ-07": "maintenance burden assigned to group / total recorded maintenance burden",
}


def calculate_equity_metric(observation: EquityObservation) -> EquityResult:
    """Calculate a provisional metric only when all declared gates pass."""
    base = dict(
        metric_id=observation.metric_id,
        unit=observation.unit,
        formula=FORMULAS[observation.metric_id],
        source_ids=observation.source_ids,
        source_versions=observation.source_versions,
        geography=observation.geography,
        boundary_version=observation.boundary_version,
        reference_period=observation.reference_period,
        limitations=(
            "Arithmetic output only; input validity and representativeness require review.",
            "A provisional result is not a policy recommendation or proof of realised benefit.",
            "Area-level indicators do not establish individual characteristics.",
        ),
    )

    if not observation.source_ids or not observation.source_versions or not observation.geography or not observation.boundary_version or not observation.reference_period:
        return EquityResult(status="blocked_missing_data", value=None,
            explanation="Source IDs, source versions, geography, boundary version and reference period are required.", **base)

    if observation.numerator is None or observation.denominator is None:
        return EquityResult(status="blocked_missing_data", value=None,
            explanation="A required numerator or denominator is missing. Missing values are never treated as zero.", **base)

    if not observation.quality_gate_passed or not observation.privacy_reviewed or not observation.spatial_temporal_compatibility_confirmed:
        return EquityResult(status="blocked_quality_gate", value=None,
            explanation="Quality, privacy and spatial-temporal compatibility gates must all pass before calculation.", **base)

    values = (observation.numerator, observation.denominator,
              observation.comparison_numerator, observation.comparison_denominator)
    if any(value is not None and (not isinstance(value, (int, float)) or value != value or abs(value) == float("inf")) for value in values):
        return EquityResult(status="not_calculable", value=None,
            explanation="Inputs must be finite numeric values.", **base)

    if observation.metric_id == "EQ-03":
        if observation.denominator <= 0 or observation.numerator < 0 or observation.numerator > 1 or observation.denominator > 1:
            return EquityResult(status="not_calculable", value=None,
                explanation="Resource share and need share must be proportions, with need share greater than zero.", **base)
        value = observation.numerator / observation.denominator
    elif observation.metric_id == "EQ-04":
        if observation.comparison_numerator is None or observation.comparison_denominator is None:
            return EquityResult(status="blocked_missing_data", value=None,
                explanation="Both groups require a numerator and denominator to calculate the coverage gap.", **base)
        if observation.denominator <= 0 or observation.comparison_denominator <= 0:
            return EquityResult(status="not_calculable", value=None,
                explanation="Both group denominators must be greater than zero.", **base)
        if not (0 <= observation.numerator <= observation.denominator and 0 <= observation.comparison_numerator <= observation.comparison_denominator):
            return EquityResult(status="not_calculable", value=None,
                explanation="Each group numerator must be between zero and its denominator.", **base)
        value = observation.numerator / observation.denominator - observation.comparison_numerator / observation.comparison_denominator
    else:
        if observation.denominator <= 0:
            return EquityResult(status="not_calculable", value=None,
                explanation="The denominator must be greater than zero.", **base)
        if observation.numerator < 0 or observation.numerator > observation.denominator:
            return EquityResult(status="not_calculable", value=None,
                explanation="The numerator must be between zero and the denominator.", **base)
        value = observation.numerator / observation.denominator

    return EquityResult(status="calculated_provisional", value=float(value),
        explanation="Calculated from supplied inputs after declared gates passed. Independent review is still required.", **base)
