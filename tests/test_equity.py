"""Tests for guarded equity indicator calculations."""

from heatadapt.equity import EquityObservation, calculate_equity_metric


def observation(**overrides):
    values = dict(
        metric_id="EQ-01",
        numerator=60,
        denominator=100,
        source_ids=("population-2025",),
        source_versions=("v1",),
        geography="Blantyre ward",
        boundary_version="boundary-v1",
        reference_period="2025",
        quality_gate_passed=True,
        privacy_reviewed=True,
        spatial_temporal_compatibility_confirmed=True,
    )
    values.update(overrides)
    return EquityObservation(**values)


def test_population_coverage_returns_provisional_proportion():
    result = calculate_equity_metric(observation())
    assert result.status == "calculated_provisional"
    assert result.value == 0.6
    assert result.unit == "proportion"


def test_missing_denominator_is_not_replaced_with_zero():
    result = calculate_equity_metric(observation(denominator=None))
    assert result.status == "blocked_missing_data"
    assert result.value is None


def test_failed_quality_gate_blocks_calculation():
    result = calculate_equity_metric(observation(quality_gate_passed=False))
    assert result.status == "blocked_quality_gate"
    assert result.value is None


def test_zero_denominator_is_not_calculable():
    result = calculate_equity_metric(observation(denominator=0))
    assert result.status == "not_calculable"
    assert result.value is None


def test_need_allocation_ratio_uses_share_ratio():
    result = calculate_equity_metric(observation(metric_id="EQ-03", numerator=0.3, denominator=0.2))
    assert result.status == "calculated_provisional"
    assert round(result.value, 8) == 1.5


def test_access_gap_compares_two_group_coverage_rates():
    result = calculate_equity_metric(
        observation(
            metric_id="EQ-04",
            numerator=80,
            denominator=100,
            comparison_numerator=30,
            comparison_denominator=60,
        )
    )
    assert result.status == "calculated_provisional"
    assert round(result.value, 8) == 0.3


def test_access_gap_requires_both_groups():
    result = calculate_equity_metric(observation(metric_id="EQ-04", comparison_numerator=None))
    assert result.status == "blocked_missing_data"
    assert result.value is None


def test_ratio_rejects_numerator_above_denominator():
    result = calculate_equity_metric(observation(numerator=101))
    assert result.status == "not_calculable"
    assert result.value is None
