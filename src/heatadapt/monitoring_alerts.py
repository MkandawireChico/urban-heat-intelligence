"""Rule-based monitoring follow-up alerts, not intervention-effectiveness judgements."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

CADENCE_DAYS = {
    "daily": 1,
    "weekly": 7,
    "fortnightly": 14,
    "monthly": 30,
    "quarterly": 90,
    "every 6 months": 182,
    "semiannual": 182,
    "annually": 365,
    "annual": 365,
}
SUPPORTED_CADENCE_NOTE = (
    "Monthly and longer calendar frequencies use approximate day intervals for "
    "follow-up screening. Confirm the actual programme collection calendar."
)


def _alert(
    alerts: list[dict[str, Any]],
    *,
    alert_id: str,
    alert_type: str,
    severity: str,
    plan_id: str,
    site_id: str,
    indicator_id: str,
    indicator_name: str,
    message: str,
    action: str,
    observed_date: str | None = None,
) -> None:
    alerts.append(
        {
            "alert_id": alert_id,
            "alert_type": alert_type,
            "severity": severity,
            "plan_id": plan_id,
            "site_id": site_id,
            "indicator_id": indicator_id,
            "indicator_name": indicator_name,
            "observed_date": observed_date,
            "message": message,
            "recommended_action": action,
            "is_effectiveness_finding": False,
        }
    )


def build_monitoring_alerts(
    records: list[dict[str, Any]],
    as_of: date | None = None,
) -> dict[str, Any]:
    """Generate transparent follow-up flags from saved monitoring records."""
    reference_date = as_of or date.today()
    alerts: list[dict[str, Any]] = []
    cadence_unassessed = 0
    indicators_assessed = 0

    for record in records:
        plan_id = str(record.get("plan_id", ""))
        assessment = record.get("assessment", {})
        if not isinstance(assessment, dict):
            continue
        site_id = str(assessment.get("site_id", ""))
        for indicator in assessment.get("indicators", []):
            if not isinstance(indicator, dict):
                continue
            indicators_assessed += 1
            indicator_id = str(indicator.get("indicator_id", ""))
            name = str(indicator.get("name", indicator_id))
            observations = sorted(
                indicator.get("observations", []),
                key=lambda item: str(item.get("date", "")),
            )
            cadence = str(indicator.get("collection_frequency", "")).strip().lower()
            interval = CADENCE_DAYS.get(cadence)
            if not observations:
                _alert(
                    alerts,
                    alert_id=f"{plan_id}:{indicator_id}:missing",
                    alert_type="missing_measurement",
                    severity="follow_up",
                    plan_id=plan_id,
                    site_id=site_id,
                    indicator_id=indicator_id,
                    indicator_name=name,
                    message="No observation has been recorded for this indicator.",
                    action=(
                        "Confirm whether collection has started. Record an observation "
                        "or document why none is available."
                    ),
                )
                if interval is None:
                    cadence_unassessed += 1
                continue

            latest = observations[-1]
            latest_date = date.fromisoformat(str(latest["date"]))
            if interval is None:
                cadence_unassessed += 1
            elif reference_date > latest_date + timedelta(days=interval):
                days_late = (reference_date - (latest_date + timedelta(days=interval))).days
                _alert(
                    alerts,
                    alert_id=f"{plan_id}:{indicator_id}:overdue",
                    alert_type="overdue_measurement",
                    severity="follow_up",
                    plan_id=plan_id,
                    site_id=site_id,
                    indicator_id=indicator_id,
                    indicator_name=name,
                    observed_date=str(latest["date"]),
                    message=(
                        f"No newer observation is recorded. The supported {cadence} "
                        f"screening interval was exceeded by {days_late} days."
                    ),
                    action=(
                        "Contact the responsible party and confirm the next collection date. "
                        "Check for data-entry delays before treating this as a missed visit."
                    ),
                )

            for observation in observations:
                if observation.get("verification_status") == "recorded_unverified":
                    _alert(
                        alerts,
                        alert_id=f"{plan_id}:{indicator_id}:unverified:{observation['date']}",
                        alert_type="unverified_observation",
                        severity="review",
                        plan_id=plan_id,
                        site_id=site_id,
                        indicator_id=indicator_id,
                        indicator_name=name,
                        observed_date=str(observation["date"]),
                        message=(
                            "An observation is recorded but has no completed reviewer verification."
                        ),
                        action=(
                            "Review the cited source and method. Record reviewer verification "
                            "only after checking the evidence."
                        ),
                    )

            if len(observations) >= 2:
                previous, current = observations[-2], observations[-1]
                direction = indicator.get("target_direction")
                previous_value, current_value = previous.get("value"), current.get("value")
                adverse = (direction == "higher" and current_value < previous_value) or (
                    direction == "lower" and current_value > previous_value
                )
                if adverse:
                    _alert(
                        alerts,
                        alert_id=f"{plan_id}:{indicator_id}:directional-change:{current['date']}",
                        alert_type="directional_change_review",
                        severity="review",
                        plan_id=plan_id,
                        site_id=site_id,
                        indicator_id=indicator_id,
                        indicator_name=name,
                        observed_date=str(current["date"]),
                        message=(
                            "The latest recorded value moved opposite to the declared "
                            "preferred direction compared with the previous observation."
                        ),
                        action=(
                            "Check measurement comparability, seasonality, source quality and "
                            "site context before deciding whether follow-up is needed."
                        ),
                    )

    alerts.sort(
        key=lambda item: (
            {"follow_up": 0, "review": 1}.get(item["severity"], 2),
            item["alert_type"],
            item["plan_id"],
            item["indicator_id"],
        )
    )
    counts = {
        alert_type: sum(item["alert_type"] == alert_type for item in alerts)
        for alert_type in (
            "missing_measurement",
            "overdue_measurement",
            "unverified_observation",
            "directional_change_review",
        )
    }
    return {
        "record_type": "monitoring_alert_register",
        "as_of": reference_date.isoformat(),
        "status": "alerts_present" if alerts else "no_alerts",
        "indicator_count_assessed": indicators_assessed,
        "alert_count": len(alerts),
        "alert_counts": counts,
        "cadence_not_assessed_count": cadence_unassessed,
        "alerts": alerts,
        "limitations": [
            (
                "Alerts are administrative and directional review prompts, not findings of "
                "intervention failure or effectiveness."
            ),
            "No observation is not treated as a measured zero.",
            (
                "Overdue screening uses supported collection-frequency labels only; monthly and "
                "longer intervals are approximate day counts."
            ),
            (
                "Unsupported schedules, including event-based or custom frequencies, are not "
                "assigned an inferred due date."
            ),
            (
                "A directional change is not a statistical trend and may reflect measurement "
                "error, seasonality or context."
            ),
            (
                "Verification flags reflect recorded workflow status; source evidence is not "
                "independently inspected."
            ),
            "Target attainment, cooling, exposure and health effects are not calculated.",
        ],
    }
