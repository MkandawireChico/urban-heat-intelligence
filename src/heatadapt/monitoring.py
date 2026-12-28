"""Traceable intervention monitoring plans and observed-result registers."""

from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime
from pathlib import Path
from typing import Any

INDICATOR_TYPES = {"output", "outcome"}
DIRECTIONS = {"higher", "lower", "monitor_only"}
BASELINE_STATUSES = {"measured", "unavailable", "not_applicable"}
OBSERVATION_STATUSES = {"recorded_unverified", "verified", "rejected"}
OBSERVATION_REVIEW_CHECKS = {
    "source_material_examined",
    "site_and_date_match",
    "indicator_and_unit_match",
    "method_matches_indicator",
    "transcription_reconciled",
}
REVIEW_CHECKLIST_KEYS = (
    "source_material_examined",
    "site_and_date_match",
    "indicator_and_unit_match",
    "method_matches_indicator",
    "transcription_reconciled",
)


class MonitoringError(ValueError):
    """Invalid or inconsistent monitoring manifest."""


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MonitoringError(f"{field} must be non-empty text")
    return value.strip()


def _date(value: Any, field: str, allow_future: bool = False) -> date:
    if not isinstance(value, str):
        raise MonitoringError(f"{field} must be an ISO date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise MonitoringError(f"{field} must be an ISO date") from error
    if parsed.isoformat() != value:
        raise MonitoringError(f"{field} must use YYYY-MM-DD")
    if not allow_future and parsed > date.today():
        raise MonitoringError(f"{field} cannot be in the future")
    return parsed


def _number(value: Any, field: str, nullable: bool = False) -> float | None:
    if value is None and nullable:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise MonitoringError(f"{field} must be a finite number" + (" or null" if nullable else ""))
    return float(value)


def _validate_reviewed_attachments(value: Any, field: str) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 10:
        raise MonitoringError(f"{field} must be an array with no more than 10 items")
    validated: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    expected = {
        "attachment_id",
        "filename",
        "media_type",
        "sha256",
        "checksum_verified_at",
    }
    for index, item in enumerate(value):
        path = f"{field}[{index}]"
        if not isinstance(item, dict) or set(item) != expected:
            raise MonitoringError(f"{path} must contain the required attachment metadata")
        attachment_id = _text(item["attachment_id"], f"{path}.attachment_id")
        if attachment_id in seen_ids:
            raise MonitoringError(f"{field} contains duplicate attachment IDs")
        seen_ids.add(attachment_id)
        _text(item["filename"], f"{path}.filename")
        _text(item["media_type"], f"{path}.media_type")
        checksum = _text(item["sha256"], f"{path}.sha256")
        if len(checksum) != 64 or any(
            character not in "0123456789abcdef" for character in checksum.lower()
        ):
            raise MonitoringError(f"{path}.sha256 must be a 64-character hexadecimal digest")
        checked_at = _text(item["checksum_verified_at"], f"{path}.checksum_verified_at")
        try:
            parsed = datetime.fromisoformat(checked_at.replace("Z", "+00:00"))
        except ValueError as error:
            raise MonitoringError(f"{path}.checksum_verified_at must be an ISO datetime") from error
        if parsed.tzinfo is None:
            raise MonitoringError(f"{path}.checksum_verified_at must include a timezone")
        validated.append(dict(item))
    return validated


def assess_monitoring_plan(manifest: dict[str, Any]) -> dict[str, Any]:
    """Validate a plan and summarise observations without claiming effectiveness."""
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "1.0":
        raise MonitoringError("schema_version must be 1.0")
    for field in (
        "plan_id",
        "intervention_id",
        "site_id",
        "geography",
        "boundary_version",
        "feasibility_assessment_id",
    ):
        _text(manifest.get(field), field)
    decision_id = manifest.get("decision_id")
    if decision_id is not None:
        _text(decision_id, "decision_id")
    evidence_refs = manifest.get("evidence_references", [])
    if (
        not isinstance(evidence_refs, list)
        or any(not isinstance(x, str) or not x.strip() for x in evidence_refs)
        or len(set(evidence_refs)) != len(evidence_refs)
    ):
        raise MonitoringError("evidence_references must be unique non-empty text values")

    decision_version = manifest.get("decision_record_version")
    decision_hash = manifest.get("decision_record_hash")
    if decision_version is not None or decision_hash is not None:
        if decision_id is None:
            raise MonitoringError("decision record version and hash require a decision_id")
        if (
            isinstance(decision_version, bool)
            or not isinstance(decision_version, int)
            or decision_version < 1
        ):
            raise MonitoringError("decision_record_version must be a positive integer")
        if (
            not isinstance(decision_hash, str)
            or len(decision_hash) != 64
            or any(character not in "0123456789abcdef" for character in decision_hash.lower())
        ):
            raise MonitoringError("decision_record_hash must be a 64-character hexadecimal digest")

    evidence_snapshot = manifest.get("evidence_reference_snapshot", [])
    if not isinstance(evidence_snapshot, list):
        raise MonitoringError("evidence_reference_snapshot must be an array")
    snapshot_ids: set[str] = set()
    for index, item in enumerate(evidence_snapshot):
        field = f"evidence_reference_snapshot[{index}]"
        if not isinstance(item, dict):
            raise MonitoringError(f"{field} must be an object")
        evidence_id = _text(item.get("evidence_id"), f"{field}.evidence_id")
        if evidence_id in snapshot_ids or evidence_id not in evidence_refs:
            raise MonitoringError(
                f"{field}.evidence_id must be unique and present in evidence_references"
            )
        snapshot_ids.add(evidence_id)
        _text(item.get("source_version"), f"{field}.source_version")
        _text(item.get("decision_source_version"), f"{field}.decision_source_version")
        if item.get("review_status") not in {"unreviewed", "screened", "appraised", "excluded"}:
            raise MonitoringError(f"{field}.review_status is invalid")
        if item.get("relevance_to_blantyre") not in {
            "direct",
            "contextual",
            "uncertain",
            "not_assessed",
        }:
            raise MonitoringError(f"{field}.relevance_to_blantyre is invalid")
        if not isinstance(item.get("linked_to_decision"), bool):
            raise MonitoringError(f"{field}.linked_to_decision must be boolean")
    if evidence_snapshot and decision_version is None:
        raise MonitoringError("evidence_reference_snapshot requires a versioned decision reference")

    indicators = manifest.get("indicators")
    if not isinstance(indicators, list) or not indicators:
        raise MonitoringError("indicators must be a non-empty array")
    if len(indicators) > 50:
        raise MonitoringError("a monitoring plan cannot contain more than 50 indicators")
    seen_ids: set[str] = set()
    compiled: list[dict[str, Any]] = []
    for index, item in enumerate(indicators):
        prefix = f"indicators[{index}]"
        if not isinstance(item, dict):
            raise MonitoringError(f"{prefix} must be an object")
        indicator_id = _text(item.get("indicator_id"), f"{prefix}.indicator_id")
        if indicator_id in seen_ids:
            raise MonitoringError(f"duplicate indicator_id: {indicator_id}")
        seen_ids.add(indicator_id)
        kind = item.get("indicator_type")
        if kind not in INDICATOR_TYPES:
            raise MonitoringError(f"{indicator_id}: indicator_type must be output or outcome")
        for field in (
            "name",
            "unit",
            "measurement_method",
            "data_source",
            "collection_frequency",
            "responsible_party",
        ):
            _text(item.get(field), f"{indicator_id}.{field}")
        direction = item.get("target_direction")
        if direction not in DIRECTIONS:
            raise MonitoringError(f"{indicator_id}: invalid target_direction")
        baseline, target = item.get("baseline"), item.get("target")
        observations = item.get("observations", [])
        if not isinstance(baseline, dict) or not isinstance(target, dict):
            raise MonitoringError(f"{indicator_id}: baseline and target must be objects")
        if not isinstance(observations, list):
            raise MonitoringError(f"{indicator_id}: observations must be an array")
        if len(observations) > 500:
            raise MonitoringError(
                f"{indicator_id}: no more than 500 observations are allowed per indicator"
            )

        baseline_status = baseline.get("status")
        if baseline_status not in BASELINE_STATUSES:
            raise MonitoringError(f"{indicator_id}: invalid baseline status")
        baseline_value = _number(baseline.get("value"), f"{indicator_id}.baseline.value", True)
        baseline_date = baseline.get("date")
        if baseline_status == "measured":
            _date(baseline_date, f"{indicator_id}.baseline.date")
            if baseline_value is None:
                raise MonitoringError(f"{indicator_id}: measured baseline requires a value")
            _text(baseline.get("source_reference"), f"{indicator_id}.baseline.source_reference")
        elif baseline_value is not None or baseline_date is not None:
            raise MonitoringError(f"{indicator_id}: unavailable baseline must not carry value/date")

        target_value = _number(target.get("value"), f"{indicator_id}.target.value")
        target_date = _date(target.get("date"), f"{indicator_id}.target.date", allow_future=True)
        _text(target.get("rationale"), f"{indicator_id}.target.rationale")
        rows: list[dict[str, Any]] = []
        seen_dates: set[str] = set()
        for j, obs in enumerate(observations):
            op = f"{indicator_id}.observations[{j}]"
            if not isinstance(obs, dict):
                raise MonitoringError(f"{op} must be an object")
            obs_date = _date(obs.get("date"), f"{op}.date").isoformat()
            if obs_date in seen_dates:
                raise MonitoringError(f"{indicator_id}: duplicate observation date {obs_date}")
            seen_dates.add(obs_date)
            value = _number(obs.get("value"), f"{op}.value")
            verification = obs.get("verification_status")
            if verification not in OBSERVATION_STATUSES:
                raise MonitoringError(f"{op}.verification_status is invalid")
            source = _text(obs.get("source_reference"), f"{op}.source_reference")
            method = _text(obs.get("verification_method"), f"{op}.verification_method")
            reviewer = obs.get("verified_by")
            if verification == "verified":
                _text(reviewer, f"{op}.verified_by")
            elif reviewer is not None and (not isinstance(reviewer, str) or not reviewer.strip()):
                raise MonitoringError(f"{op}.verified_by must be non-empty text or null")
            reviewed_by = obs.get("reviewed_by")
            reviewed_at = obs.get("reviewed_at")
            review_notes = obs.get("review_notes")
            reviewed_attachments = _validate_reviewed_attachments(
                obs.get("reviewed_attachments", []),
                f"{op}.reviewed_attachments",
            )
            review_checklist = obs.get("review_checklist")
            if review_checklist is not None:
                if (
                    not isinstance(review_checklist, dict)
                    or set(review_checklist) != OBSERVATION_REVIEW_CHECKS
                    or any(type(value) is not bool for value in review_checklist.values())
                ):
                    raise MonitoringError(f"{op}.review_checklist is invalid")
            if verification == "verified" and (
                review_checklist is None or not all(review_checklist.values())
            ):
                raise MonitoringError(
                    f"{op}.review_checklist must confirm all evidence checks for verified observations"
                )
            if verification == "rejected":
                _text(reviewed_by, f"{op}.reviewed_by")
                _text(reviewed_at, f"{op}.reviewed_at")
                assert isinstance(reviewed_at, str)
                _text(review_notes, f"{op}.review_notes")
                _date(reviewed_at[:10], f"{op}.reviewed_at")
            elif reviewed_by is not None and (
                not isinstance(reviewed_by, str) or not reviewed_by.strip()
            ):
                raise MonitoringError(f"{op}.reviewed_by must be non-empty text or null")
            if reviewed_at is not None:
                _text(reviewed_at, f"{op}.reviewed_at")
                _date(reviewed_at[:10], f"{op}.reviewed_at")
            if review_notes is not None and not isinstance(review_notes, str):
                raise MonitoringError(f"{op}.review_notes must be text or null")
            review_checklist = obs.get("review_checklist")
            if review_checklist is not None:
                if not isinstance(review_checklist, dict):
                    raise MonitoringError(f"{op}.review_checklist must be an object or null")
                if set(review_checklist) != set(REVIEW_CHECKLIST_KEYS):
                    raise MonitoringError(
                        f"{op}.review_checklist must contain exactly the required evidence checks"
                    )
                if any(type(review_checklist[key]) is not bool for key in REVIEW_CHECKLIST_KEYS):
                    raise MonitoringError(f"{op}.review_checklist values must be booleans")
            corrections = obs.get("correction_history", [])
            if not isinstance(corrections, list):
                raise MonitoringError(f"{op}.correction_history must be an array")
            if len(corrections) > 50:
                raise MonitoringError(f"{op}.correction_history exceeds 50 entries")
            for correction_index, correction in enumerate(corrections):
                cp = f"{op}.correction_history[{correction_index}]"
                if not isinstance(correction, dict):
                    raise MonitoringError(f"{cp} must be an object")
                _number(correction.get("previous_value"), f"{cp}.previous_value")
                _number(correction.get("corrected_value"), f"{cp}.corrected_value")
                for key in (
                    "corrected_by",
                    "corrected_at",
                    "reason",
                    "previous_source_reference",
                    "corrected_source_reference",
                    "previous_verification_method",
                    "corrected_method",
                ):
                    _text(correction.get(key), f"{cp}.{key}")
                if correction.get("previous_verification_status") not in OBSERVATION_STATUSES:
                    raise MonitoringError(f"{cp}.previous_verification_status is invalid")
                if "previous_reviewed_attachments" in correction:
                    _validate_reviewed_attachments(
                        correction["previous_reviewed_attachments"],
                        f"{cp}.previous_reviewed_attachments",
                    )
                correction_checklist = correction.get("review_checklist")
                if (
                    not isinstance(correction_checklist, dict)
                    or set(correction_checklist) != OBSERVATION_REVIEW_CHECKS
                    or any(type(value) is not bool for value in correction_checklist.values())
                    or not all(correction_checklist.values())
                ):
                    raise MonitoringError(f"{cp}.review_checklist must confirm all evidence checks")
                _date(correction["corrected_at"][:10], f"{cp}.corrected_at")
            notes = obs.get("notes")
            if notes is not None and not isinstance(notes, str):
                raise MonitoringError(f"{op}.notes must be text or null")
            rows.append(
                {
                    "date": obs_date,
                    "value": value,
                    "verification_status": verification,
                    "source_reference": source,
                    "verification_method": method,
                    "verified_by": reviewer,
                    "notes": notes,
                    "reviewed_by": reviewed_by,
                    "reviewed_at": reviewed_at,
                    "review_notes": review_notes,
                    "review_checklist": review_checklist,
                    "reviewed_attachments": reviewed_attachments,
                    "correction_history": corrections,
                }
            )
        rows.sort(key=lambda row: row["date"])
        verified = sum(row["verification_status"] == "verified" for row in rows)
        rejected = sum(row["verification_status"] == "rejected" for row in rows)
        unverified = sum(row["verification_status"] == "recorded_unverified" for row in rows)
        progress = (
            "planned_no_observations"
            if not rows
            else "observations_verified"
            if verified == len(rows)
            else "observations_rejected"
            if rejected == len(rows)
            else "observations_unverified"
            if verified == 0 and rejected == 0
            else "observations_reviewed_with_rejections"
            if unverified == 0
            else "mixed_verification"
        )
        compiled.append(
            {
                "indicator_id": indicator_id,
                "indicator_type": kind,
                "name": item["name"].strip(),
                "unit": item["unit"].strip(),
                "measurement_method": item["measurement_method"].strip(),
                "data_source": item["data_source"].strip(),
                "collection_frequency": item["collection_frequency"].strip(),
                "responsible_party": item["responsible_party"].strip(),
                "target_direction": direction,
                "baseline": {
                    "date": baseline_date,
                    "value": baseline_value,
                    "status": baseline_status,
                    "source_reference": baseline.get("source_reference"),
                },
                "target": {
                    "date": target_date.isoformat(),
                    "value": target_value,
                    "rationale": target["rationale"].strip(),
                },
                "observations": rows,
                "latest_observation": rows[-1] if rows else None,
                "observation_count": len(rows),
                "verified_observation_count": verified,
                "rejected_observation_count": rejected,
                "reviewed_observation_count": sum(
                    row.get("reviewed_by") is not None for row in rows
                ),
                "progress_status": progress,
                "target_attainment": "not_assessed",
            }
        )
    return {
        "record_type": "intervention_monitoring_assessment",
        "schema_version": "1.0",
        "plan_id": manifest["plan_id"],
        "intervention_id": manifest["intervention_id"],
        "site_id": manifest["site_id"],
        "decision_id": decision_id,
        "feasibility_assessment_id": manifest["feasibility_assessment_id"],
        "geography": manifest["geography"],
        "boundary_version": manifest["boundary_version"],
        "evidence_references": evidence_refs,
        "status": "monitoring_started"
        if any(x["observation_count"] for x in compiled)
        else "plan_registered_no_observations",
        "indicators": compiled,
        "summary": {
            "indicator_count": len(compiled),
            "output_indicator_count": sum(x["indicator_type"] == "output" for x in compiled),
            "outcome_indicator_count": sum(x["indicator_type"] == "outcome" for x in compiled),
            "indicators_with_observations": sum(bool(x["observation_count"]) for x in compiled),
            "verified_observation_count": sum(x["verified_observation_count"] for x in compiled),
            "rejected_observation_count": sum(x["rejected_observation_count"] for x in compiled),
            "reviewed_observation_count": sum(x["reviewed_observation_count"] for x in compiled),
        },
        "limitations": [
            "Plans, baselines, targets, observations and references are operator-supplied.",
            "A registered plan does not prove implementation or delivery.",
            "Recorded observations are not independently verified by this compiler.",
            (
                "Verified means a named reviewer and method were recorded; "
                "source evidence is not inspected."
            ),
            (
                "Target attainment is not calculated; comparability and evidence quality "
                "require review."
            ),
            "No cooling, air-temperature, personal-exposure, health or causal effect is inferred.",
            "Outcome indicators need a defensible evaluation design before causal attribution.",
            "No automatic update is made to the decision register or feasibility assessment.",
        ],
    }


def assess_file(path: str | Path) -> dict[str, Any]:
    try:
        manifest = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise MonitoringError(f"Cannot read monitoring manifest: {error}") from error
    return assess_monitoring_plan(manifest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        result = assess_file(args.manifest)
        output = Path(args.output)
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, MonitoringError) as error:
        parser.exit(1, f"Monitoring assessment failed: {error}\n")
    print(
        json.dumps(
            {
                "status": result["status"],
                "plan_id": result["plan_id"],
                "indicator_count": result["summary"]["indicator_count"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
