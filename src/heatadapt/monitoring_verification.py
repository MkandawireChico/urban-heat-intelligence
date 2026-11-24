"""Reviewer-led verification and correction of persisted field observations."""

from __future__ import annotations

import math
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any, Literal

from heatadapt.monitoring import (
    MonitoringError, REVIEW_CHECKLIST_KEYS, assess_monitoring_plan,
)

ReviewAction = Literal["accept", "reject", "correct"]


def apply_observation_review(
    manifest: dict[str, Any],
    indicator_id: str,
    observation_date: str,
    action: ReviewAction,
    reviewer: str,
    notes: str,
    corrected_value: float | None = None,
    corrected_source_reference: str | None = None,
    corrected_method: str | None = None,
    review_checklist: dict[str, bool] | None = None,
    reviewed_attachments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return a validated revised manifest; caller persists it as a new version."""
    revised = deepcopy(manifest)
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise MonitoringError("reviewer must be non-empty text")
    if not isinstance(notes, str) or not notes.strip():
        raise MonitoringError("review notes or correction reason are required")
    if action not in {"accept", "reject", "correct"}:
        raise MonitoringError("action must be accept, reject or correct")
    if action in {"accept", "correct"} and (
        not isinstance(review_checklist, dict)
        or set(review_checklist) != OBSERVATION_REVIEW_CHECKS
        or any(type(value) is not bool for value in review_checklist.values())
        or not all(review_checklist.values())
    ):
        raise MonitoringError(
            "A complete evidence review checklist is required; all evidence checks must be confirmed"
        )
    indicator = next(
        (item for item in revised.get("indicators", [])
         if item.get("indicator_id") == indicator_id),
        None,
    )
    if indicator is None:
        raise KeyError(indicator_id)
    observation = next(
        (item for item in indicator.get("observations", [])
         if item.get("date") == observation_date),
        None,
    )
    if observation is None:
        raise KeyError(observation_date)
    if review_checklist is not None:
        if set(review_checklist) != set(REVIEW_CHECKLIST_KEYS):
            raise MonitoringError(
                "review_checklist must contain exactly the required evidence checks"
            )
        if any(type(review_checklist[key]) is not bool for key in REVIEW_CHECKLIST_KEYS):
            raise MonitoringError("review_checklist values must be booleans")
    if action in {"accept", "correct"}:
        if review_checklist is None:
            raise MonitoringError(
                "acceptance and correction require the complete evidence review checklist"
            )
        incomplete = [
            key for key in REVIEW_CHECKLIST_KEYS
            if review_checklist[key] is not True
        ]
        if incomplete:
            raise MonitoringError(
                "all evidence checks must be confirmed before acceptance or correction: "
                + ", ".join(incomplete)
            )
    reviewed_attachments = reviewed_attachments or []
    if len(reviewed_attachments) > 10:
        raise MonitoringError("no more than 10 attachments can be linked to one review")
    attachment_ids = [item.get("attachment_id") for item in reviewed_attachments]
    if len(attachment_ids) != len(set(attachment_ids)):
        raise MonitoringError("reviewed attachment IDs must be unique")
    for item in reviewed_attachments:
        if set(item) != {
            "attachment_id", "filename", "media_type", "sha256", "checksum_verified_at",
        }:
            raise MonitoringError("reviewed attachment metadata is incomplete or contains extra fields")
    current_status = observation.get("verification_status")
    if action in {"accept", "reject"} and current_status != "recorded_unverified":
        raise MonitoringError(
            "Only unverified observations can be accepted or rejected; "
            "use a correction to amend an existing review"
        )
    now = datetime.now(UTC).isoformat()
    if action == "accept":
        observation["verification_status"] = "verified"
        observation["verified_by"] = reviewer.strip()
        observation["reviewed_by"] = reviewer.strip()
        observation["reviewed_at"] = now
        observation["review_notes"] = notes.strip()
        observation["review_checklist"] = dict(review_checklist or {})
        observation["reviewed_attachments"] = [dict(item) for item in reviewed_attachments]
    elif action == "reject":
        observation["verification_status"] = "rejected"
        observation["verified_by"] = None
        observation["reviewed_by"] = reviewer.strip()
        observation["reviewed_at"] = now
        observation["review_notes"] = notes.strip()
        observation["review_checklist"] = dict(review_checklist) if review_checklist else None
        observation["reviewed_attachments"] = [dict(item) for item in reviewed_attachments]
    else:
        if (
            isinstance(corrected_value, bool)
            or not isinstance(corrected_value, (int, float))
            or not math.isfinite(corrected_value)
        ):
            raise MonitoringError("corrected_value must be a finite number")
        if (
            not isinstance(corrected_source_reference, str)
            or not corrected_source_reference.strip()
        ):
            raise MonitoringError("corrected_source_reference is required")
        if not isinstance(corrected_method, str) or not corrected_method.strip():
            raise MonitoringError("corrected_method is required")
        history = observation.setdefault("correction_history", [])
        if not isinstance(history, list) or len(history) >= 50:
            raise MonitoringError("correction history must contain fewer than 50 entries")
        history.append({
            "previous_value": observation["value"],
            "corrected_value": float(corrected_value),
            "previous_source_reference": observation["source_reference"],
            "corrected_source_reference": corrected_source_reference.strip(),
            "previous_verification_method": observation["verification_method"],
            "corrected_method": corrected_method.strip(),
            "corrected_by": reviewer.strip(),
            "corrected_at": now,
            "reason": notes.strip(),
            "previous_verification_status": current_status,
            "review_checklist": review_checklist,
        })
        observation["value"] = float(corrected_value)
        observation["source_reference"] = corrected_source_reference.strip()
        observation["verification_method"] = corrected_method.strip()
        observation["verification_status"] = "recorded_unverified"
        observation["verified_by"] = None
        observation["reviewed_by"] = reviewer.strip()
        observation["reviewed_at"] = now
        observation["review_notes"] = (
            "Corrected; new evidence requires independent review. "
            f"{notes.strip()}"
        )
        observation["review_checklist"] = None
        observation["review_checklist"] = dict(review_checklist or {})
        observation["reviewed_attachments"] = [dict(item) for item in reviewed_attachments]
    assess_monitoring_plan(revised)
    return revised
