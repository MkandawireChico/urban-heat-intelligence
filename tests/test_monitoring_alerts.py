from __future__ import annotations

from datetime import date

from heatadapt.monitoring_alerts import build_monitoring_alerts


def record(
    *,
    frequency: str = "Weekly",
    direction: str = "higher",
    observations: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "plan_id": "plan-1",
        "assessment": {
            "site_id": "site-1",
            "indicators": [
                {
                    "indicator_id": "IND-1",
                    "name": "Trees planted",
                    "target_direction": direction,
                    "collection_frequency": frequency,
                    "observations": observations or [],
                }
            ],
        },
    }


def observation(
    day: str,
    value: float,
    status: str = "verified",
) -> dict[str, object]:
    return {
        "date": day,
        "value": value,
        "verification_status": status,
    }


def test_missing_measurement_is_follow_up_not_zero_or_overdue() -> None:
    result = build_monitoring_alerts([record()], date(2026, 11, 23))
    assert result["alert_counts"]["missing_measurement"] == 1
    assert result["alert_counts"]["overdue_measurement"] == 0
    alert = result["alerts"][0]
    assert alert["severity"] == "follow_up"
    assert alert["is_effectiveness_finding"] is False


def test_overdue_uses_supported_collection_frequency() -> None:
    result = build_monitoring_alerts(
        [record(observations=[observation("2026-11-01", 5)])],
        date(2026, 11, 10),
    )
    assert result["alert_counts"]["overdue_measurement"] == 1
    assert "2 days" in result["alerts"][0]["message"]


def test_unverified_observations_create_individual_review_alerts() -> None:
    result = build_monitoring_alerts(
        [
            record(
                observations=[
                    observation("2026-11-10", 4, "recorded_unverified"),
                    observation("2026-11-17", 5, "recorded_unverified"),
                ]
            )
        ],
        date(2026, 11, 18),
    )
    assert result["alert_counts"]["unverified_observation"] == 2


def test_directional_change_is_a_review_prompt_not_failure() -> None:
    result = build_monitoring_alerts(
        [
            record(
                observations=[
                    observation("2026-11-10", 10),
                    observation("2026-11-17", 8),
                ]
            )
        ],
        date(2026, 11, 18),
    )
    assert result["alert_counts"]["directional_change_review"] == 1
    alert = next(x for x in result["alerts"] if x["alert_type"] == "directional_change_review")
    assert alert["severity"] == "review"
    assert alert["is_effectiveness_finding"] is False


def test_lower_is_preferred_flags_increase_but_monitor_only_does_not() -> None:
    observations = [observation("2026-11-10", 8), observation("2026-11-17", 9)]
    lower = build_monitoring_alerts(
        [record(direction="lower", observations=observations)], date(2026, 11, 18)
    )
    monitor_only = build_monitoring_alerts(
        [record(direction="monitor_only", observations=observations)], date(2026, 11, 18)
    )
    assert lower["alert_counts"]["directional_change_review"] == 1
    assert monitor_only["alert_counts"]["directional_change_review"] == 0


def test_unsupported_collection_frequency_is_not_given_an_inferred_due_date() -> None:
    result = build_monitoring_alerts(
        [record(frequency="At completion", observations=[observation("2026-01-01", 1)])],
        date(2026, 11, 23),
    )
    assert result["alert_counts"]["overdue_measurement"] == 0
    assert result["cadence_not_assessed_count"] == 1


def test_equal_values_do_not_trigger_directional_change() -> None:
    result = build_monitoring_alerts(
        [
            record(
                observations=[
                    observation("2026-11-10", 5),
                    observation("2026-11-17", 5),
                ]
            )
        ],
        date(2026, 11, 18),
    )
    assert result["alert_counts"]["directional_change_review"] == 0
