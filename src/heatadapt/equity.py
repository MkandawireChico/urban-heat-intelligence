"""Transparent calculations for the seven candidate equity indicators.

This module calculates arithmetic only. Callers must supply validated, comparable
inputs and retain provenance and review state alongside every result.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

MetricId = Literal["EQ-01", "EQ-02", "EQ-03", "EQ-04", "EQ-05", "EQ-06", "EQ-07"]
MetricStatus = Literal[
    "blocked_missing_data",
    "blocked_quality_gate",
    "not_calculable",
    "calculated_provisional",
]

FORMULAS = {
    "EQ-01": "eligible population reached / eligible population",
    "EQ-02": "allocated modelled benefit / total modelled benefit",
    "EQ-03": "resource share / validated need share",
    "EQ-04": "coverage rate for group A - coverage rate for group B",
    "EQ-05": "burden attributed to group / total recorded burden",
    "EQ-06": "participants represented / defined eligible stakeholder set",
    "EQ-07": "maintenance burden assigned to group / total recorded maintenance burden",
}


@dataclass(frozen=True, slots=True)
class EquityObservation:
    """One sourced metric observation with explicit review declarations."""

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
    """Calculation result with provenance and explicit limitations."""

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


def _result(
    observation: EquityObservation,
    status: MetricStatus,
    explanation: str,
    value: float | None = None,
) -> EquityResult:
    return EquityResult(
        metric_id=observation.metric_id,
        status=status,
        value=value,
        unit=observation.unit,
        formula=FORMULAS[observation.metric_id],
        explanation=explanation,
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


def _is_finite_number(value: float | None) -> bool:
    """Return whether a supplied value is a finite numeric scalar."""
    if value is None or isinstance(value, bool):
        return value is None
    return isinstance(value, (int, float)) and value == value and abs(value) != float("inf")


def calculate_equity_metric(observation: EquityObservation) -> EquityResult:
    """Calculate a provisional metric only when all declared gates pass."""
    provenance_missing = (
        not observation.source_ids
        or not observation.source_versions
        or not observation.geography
        or not observation.boundary_version
        or not observation.reference_period
    )
    if provenance_missing:
        return _result(
            observation,
            "blocked_missing_data",
            "Source IDs, versions, geography, boundary version and period are required.",
        )

    if observation.numerator is None or observation.denominator is None:
        return _result(
            observation,
            "blocked_missing_data",
            "A required numerator or denominator is missing. Missing is not zero.",
        )

    if not (
        observation.quality_gate_passed
        and observation.privacy_reviewed
        and observation.spatial_temporal_compatibility_confirmed
    ):
        return _result(
            observation,
            "blocked_quality_gate",
            "Quality, privacy and spatial-temporal compatibility gates must all pass.",
        )

    values = (
        observation.numerator,
        observation.denominator,
        observation.comparison_numerator,
        observation.comparison_denominator,
    )
    if not all(_is_finite_number(value) for value in values):
        return _result(
            observation,
            "not_calculable",
            "Inputs must be finite numeric values.",
        )

    numerator = observation.numerator
    denominator = observation.denominator

    if observation.metric_id == "EQ-03":
        invalid_share = (
            denominator <= 0
            or numerator < 0
            or numerator > 1
            or denominator > 1
        )
        if invalid_share:
            return _result(
                observation,
                "not_calculable",
                "Resource and need shares must be proportions; need share must be positive.",
            )
        value = numerator / denominator
    elif observation.metric_id == "EQ-04":
        comparison_numerator = observation.comparison_numerator
        comparison_denominator = observation.comparison_denominator
        if comparison_numerator is None or comparison_denominator is None:
            return _result(
                observation,
                "blocked_missing_data",
                "Both groups require a numerator and denominator for the coverage gap.",
            )
        if denominator <= 0 or comparison_denominator <= 0:
            return _result(
                observation,
                "not_calculable",
                "Both group denominators must be greater than zero.",
            )
        valid_group_a = 0 <= numerator <= denominator
        valid_group_b = 0 <= comparison_numerator <= comparison_denominator
        if not (valid_group_a and valid_group_b):
            return _result(
                observation,
                "not_calculable",
                "Each group numerator must be between zero and its denominator.",
            )
        value = (
            numerator / denominator
            - comparison_numerator / comparison_denominator
        )
    else:
        if denominator <= 0:
            return _result(
                observation,
                "not_calculable",
                "The denominator must be greater than zero.",
            )
        if numerator < 0 or numerator > denominator:
            return _result(
                observation,
                "not_calculable",
                "The numerator must be between zero and the denominator.",
            )
        value = numerator / denominator

    return _result(
        observation,
        "calculated_provisional",
        "Calculated from supplied inputs after declared gates passed. "
        "Independent review is still required.",
        float(value),
    )
