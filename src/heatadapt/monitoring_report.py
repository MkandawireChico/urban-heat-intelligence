"""Reproducible PDF reports for intervention monitoring records."""

from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
from datetime import UTC, datetime
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _safe(value: Any) -> str:
    if value is None or value == "":
        return "Not recorded"
    return escape(str(value)).replace("\n", "<br/>")


def _number(value: Any, unit: str) -> str:
    if value is None:
        return "Unavailable"
    if isinstance(value, (int, float)):
        return f"{value:,.4g} {escape(unit)}".strip()
    return f"{_safe(value)} {escape(unit)}".strip()


def _assert_assessment_matches_manifest(
    manifest: dict[str, Any],
    assessment: dict[str, Any],
) -> None:
    """Reject PDF inputs whose compiled observation inventory differs from the saved manifest."""
    source_indicators = manifest.get("indicators")
    assessed_indicators = assessment.get("indicators")
    if not isinstance(source_indicators, list) or not isinstance(assessed_indicators, list):
        raise ValueError("Monitoring report requires indicator inventories in both snapshots")

    source_by_id = {
        item.get("indicator_id"): item for item in source_indicators if isinstance(item, dict)
    }
    assessed_by_id = {
        item.get("indicator_id"): item for item in assessed_indicators if isinstance(item, dict)
    }
    if (
        len(source_by_id) != len(source_indicators)
        or len(assessed_by_id) != len(assessed_indicators)
        or source_by_id.keys() != assessed_by_id.keys()
    ):
        raise ValueError("Assessment indicator inventory does not match the saved manifest")

    counts = {"verified": 0, "recorded_unverified": 0, "rejected": 0}
    for indicator_id, source in source_by_id.items():
        assessed = assessed_by_id[indicator_id]
        source_rows = source.get("observations")
        assessed_rows = assessed.get("observations")
        if not isinstance(source_rows, list) or not isinstance(assessed_rows, list):
            raise ValueError(f"Observation inventory is invalid for indicator {indicator_id}")
        source_rows_by_date = {row.get("date"): row for row in source_rows if isinstance(row, dict)}
        assessed_rows_by_date = {
            row.get("date"): row for row in assessed_rows if isinstance(row, dict)
        }
        if (
            len(source_rows_by_date) != len(source_rows)
            or len(assessed_rows_by_date) != len(assessed_rows)
            or source_rows_by_date.keys() != assessed_rows_by_date.keys()
        ):
            raise ValueError(f"Assessment observation dates differ for indicator {indicator_id}")
        for observation_date, source_row in source_rows_by_date.items():
            assessed_row = assessed_rows_by_date[observation_date]
            for field in (
                "value",
                "verification_status",
                "source_reference",
                "verification_method",
            ):
                if source_row.get(field) != assessed_row.get(field):
                    raise ValueError(
                        f"Assessment observation {indicator_id}/{observation_date} "
                        f"differs in {field}"
                    )
            status = assessed_row.get("verification_status")
            if status not in counts:
                raise ValueError("Assessment contains an unsupported observation status")
            counts[status] += 1

    summary = assessment.get("summary")
    if not isinstance(summary, dict):
        raise ValueError("Monitoring report assessment summary is missing")
    expected = {
        "indicator_count": len(source_indicators),
        "verified_observation_count": counts["verified"],
        "rejected_observation_count": counts["rejected"],
    }
    for field, value in expected.items():
        if summary.get(field) != value:
            raise ValueError(f"Assessment summary {field} does not match the observation inventory")


def _assert_report_history_review_semantics(
    history: list[dict[str, Any]],
    plan_id: str,
) -> None:
    """Apply the recovery verifier's reviewer and correction rules to PDF history."""
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    try:
        connection.execute(
            """CREATE TABLE report_history (
                plan_id TEXT, version INTEGER, manifest_json TEXT, recorded_at TEXT
            )"""
        )
        for event in history:
            if not isinstance(event, dict) or not isinstance(event.get("manifest"), dict):
                raise ValueError("Monitoring report history contains an invalid event manifest")
            connection.execute(
                "INSERT INTO report_history VALUES (?, ?, ?, ?)",
                (
                    plan_id,
                    event.get("version"),
                    json.dumps(event["manifest"], sort_keys=True, ensure_ascii=False),
                    event.get("recorded_at"),
                ),
            )
        rows = connection.execute("SELECT * FROM report_history ORDER BY version").fetchall()
        if [row["version"] for row in rows] != list(range(1, len(rows) + 1)):
            raise ValueError("Monitoring report history versions are not sequential")
        from heatadapt.monitoring_recovery import (
            _correction_history_errors,
            _review_decision_history_errors,
        )

        review_errors = _review_decision_history_errors(rows)
        correction_errors = _correction_history_errors(rows)
        if review_errors or correction_errors:
            details = (review_errors + correction_errors)[:5]
            raise ValueError(
                f"Monitoring report history contains inconsistent reviewer decisions "
                f"or corrections: {details}"
            )
    except (KeyError, TypeError, ValueError, sqlite3.Error) as error:
        if isinstance(error, ValueError) and str(error).startswith(
            "Monitoring report history contains inconsistent"
        ):
            raise
        raise ValueError(f"Monitoring report history validation failed: {error}") from error
    finally:
        connection.close()


def _assert_report_attachment_inventory(
    history: list[dict[str, Any]],
    integrity_report: dict[str, Any],
    plan_id: str,
    plan_snapshot_id: str,
) -> list[dict[str, Any]]:
    """Match report attachment inventory to the captured evidence snapshot and history."""
    attachments = integrity_report.get("attachment_inventory")
    if not isinstance(attachments, list):
        raise ValueError("Monitoring report attachment inventory is missing")
    by_id: dict[str, dict[str, Any]] = {}
    for item in attachments:
        if not isinstance(item, dict):
            raise ValueError("Monitoring report attachment inventory contains an invalid row")
        attachment_id = item.get("attachment_id")
        if not isinstance(attachment_id, str) or not attachment_id or attachment_id in by_id:
            raise ValueError("Monitoring report attachment IDs must be unique")
        if (
            item.get("plan_id") != plan_id
            or not isinstance(item.get("indicator_id"), str)
            or not isinstance(item.get("observation_date"), str)
            or not isinstance(item.get("filename"), str)
            or not isinstance(item.get("media_type"), str)
            or not isinstance(item.get("sha256"), str)
            or re.fullmatch(r"[0-9a-f]{64}", item["sha256"]) is None
            or not isinstance(item.get("byte_size"), int)
            or isinstance(item.get("byte_size"), bool)
            or item["byte_size"] < 0
        ):
            raise ValueError(f"Attachment {attachment_id} has invalid snapshot metadata")
        if item.get("integrity_status") not in {
            "intact",
            "missing_object",
            "checksum_mismatch",
            "unsupported_type",
            "unreadable_object",
            "oversized_object",
            "capture_limit_exceeded",
        }:
            raise ValueError(f"Attachment {attachment_id} has an unknown integrity state")
        if item.get("metadata_integrity_status") not in {
            "intact",
            "missing_event",
            "invalid_event",
            "metadata_mismatch",
        }:
            raise ValueError(f"Attachment {attachment_id} has an unknown metadata state")
        event_hashes = item.get("metadata_event_hashes")
        event_count = item.get("metadata_event_count")
        if (
            not isinstance(event_hashes, list)
            or not isinstance(event_count, int)
            or isinstance(event_count, bool)
            or event_count != len(event_hashes)
            or any(
                not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None
                for value in event_hashes
            )
            or not isinstance(item.get("observation_reference_exists"), bool)
            or not isinstance(item.get("duplicate_checksum"), bool)
        ):
            raise ValueError(f"Attachment {attachment_id} has invalid integrity metadata")
        captured_digest = item.get("captured_content_sha256")
        if captured_digest is not None and (
            not isinstance(captured_digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", captured_digest) is None
        ):
            raise ValueError(f"Attachment {attachment_id} has an invalid captured-content checksum")
        if item["integrity_status"] == "intact" and captured_digest != item["sha256"]:
            raise ValueError(f"Intact attachment {attachment_id} lacks matching captured bytes")
        by_id[attachment_id] = item

    identity_fields = (
        "attachment_id",
        "plan_id",
        "indicator_id",
        "observation_date",
        "filename",
        "media_type",
        "byte_size",
        "sha256",
        "source_description",
        "uploaded_by",
        "recorded_at",
        "evidence_status",
        "metadata_integrity_status",
        "metadata_event_count",
        "metadata_event_hashes",
        "integrity_status",
        "captured_content_sha256",
        "duplicate_checksum",
        "observation_reference_exists",
    )
    identity_rows = [
        {field: item.get(field) for field in identity_fields} for item in by_id.values()
    ]
    from heatadapt.monitoring_evidence import _canonical

    evidence_snapshot_id = hashlib.sha256(
        _canonical({"plan_id": plan_id, "attachments": identity_rows}).encode("utf-8")
    ).hexdigest()
    if integrity_report.get("plan_snapshot_id") != plan_snapshot_id:
        raise ValueError("PDF evidence inventory belongs to a different plan snapshot")
    report_snapshot_id = hashlib.sha256(
        _canonical(
            {
                "plan_snapshot_id": plan_snapshot_id,
                "evidence_snapshot_id": evidence_snapshot_id,
            }
        ).encode("utf-8")
    ).hexdigest()
    if evidence_snapshot_id != integrity_report.get("evidence_snapshot_id"):
        raise ValueError(
            "PDF evidence snapshot ID does not match the captured attachment inventory"
        )
    if report_snapshot_id != integrity_report.get("report_snapshot_id"):
        raise ValueError("PDF report snapshot ID does not match the plan and evidence snapshots")

    references: set[str] = set()
    for event in history:
        event_manifest = event.get("manifest") if isinstance(event, dict) else None
        if not isinstance(event_manifest, dict):
            raise ValueError("Report history contains an invalid manifest")
        for indicator in event_manifest.get("indicators", []):
            if not isinstance(indicator, dict):
                raise ValueError("Report history contains an invalid indicator")
            for observation in indicator.get("observations", []):
                if not isinstance(observation, dict):
                    raise ValueError("Report history contains an invalid observation")
                attachment_refs = observation.get("reviewed_attachments", [])
                if not isinstance(attachment_refs, list):
                    raise ValueError("Reviewed attachment references must be a list")
                correction_history = observation.get("correction_history", [])
                if not isinstance(correction_history, list):
                    raise ValueError("Correction history must be a list")
                for correction in correction_history:
                    if not isinstance(correction, dict):
                        raise ValueError("Correction history contains an invalid entry")
                    prior_refs = correction.get("previous_reviewed_attachments", [])
                    if not isinstance(prior_refs, list):
                        raise ValueError("Correction attachment references must be a list")
                    attachment_refs = [*attachment_refs, *prior_refs]
                for reference in attachment_refs:
                    if not isinstance(reference, dict):
                        raise ValueError("Historical reviewed attachment reference is invalid")
                    attachment_id = reference.get("attachment_id")
                    if not isinstance(attachment_id, str) or not attachment_id:
                        raise ValueError("Historical reviewed attachment ID is invalid")
                    captured = by_id.get(attachment_id)
                    if captured is None:
                        raise ValueError(
                            f"Historical reviewed attachment {attachment_id} is absent from report snapshot"
                        )
                    if captured.get("indicator_id") != indicator.get(
                        "indicator_id"
                    ) or captured.get("observation_date") != observation.get("date"):
                        raise ValueError(
                            f"Historical reviewed attachment {attachment_id} points to another observation"
                        )
                    for field in ("filename", "media_type", "sha256"):
                        if reference.get(field) != captured.get(field):
                            raise ValueError(
                                f"Historical reviewed attachment {attachment_id} has mismatched {field}"
                            )
                    if (
                        captured.get("integrity_status") != "intact"
                        or captured.get("metadata_integrity_status") != "intact"
                        or not captured.get("captured_content_sha256")
                        or captured.get("captured_content_sha256") != captured.get("sha256")
                    ):
                        raise ValueError(
                            f"Historical reviewed attachment {attachment_id} is not intact in report snapshot"
                        )
                    references.add(attachment_id)
    return sorted(
        by_id.values(),
        key=lambda item: (
            item["indicator_id"],
            item["observation_date"],
            item["attachment_id"],
        ),
    )


def _assert_report_evidence_coverage(
    manifest: dict[str, Any],
    integrity_report: dict[str, Any],
) -> None:
    """Ensure PDF evidence coverage and integrity totals describe this exact plan snapshot."""
    indicators = manifest.get("indicators")
    if not isinstance(indicators, list):
        raise ValueError("Monitoring report indicator inventory is invalid")
    observations: list[tuple[str, dict[str, Any]]] = []
    for indicator in indicators:
        if not isinstance(indicator, dict) or not isinstance(indicator.get("observations"), list):
            raise ValueError("Monitoring report observation inventory is invalid")
        indicator_id = indicator.get("indicator_id")
        if not isinstance(indicator_id, str) or not indicator_id:
            raise ValueError("Monitoring report indicator identity is invalid")
        for observation in indicator["observations"]:
            if not isinstance(observation, dict) or not isinstance(observation.get("date"), str):
                raise ValueError("Monitoring report contains an invalid observation reference")
            observations.append((indicator_id, observation))

    coverage = integrity_report.get("observation_coverage")
    attachment = integrity_report.get("attachment_integrity")
    if not isinstance(coverage, dict) or not isinstance(attachment, dict):
        raise ValueError("Monitoring report evidence coverage is missing")
    expected_coverage = {
        "observations": len(observations),
        "observations_with_attachments": coverage.get("observations_with_attachments"),
        "observations_without_attachments": coverage.get("observations_without_attachments"),
        "observations_awaiting_measurement_review": sum(
            row.get("verification_status") == "recorded_unverified" for _, row in observations
        ),
        "verified_observations": sum(
            row.get("verification_status") == "verified" for _, row in observations
        ),
        "rejected_observations": sum(
            row.get("verification_status") == "rejected" for _, row in observations
        ),
    }
    with_attachments = expected_coverage["observations_with_attachments"]
    without_attachments = expected_coverage["observations_without_attachments"]
    if (
        not isinstance(with_attachments, int)
        or isinstance(with_attachments, bool)
        or not isinstance(without_attachments, int)
        or isinstance(without_attachments, bool)
        or with_attachments < 0
        or without_attachments < 0
        or with_attachments + without_attachments != len(observations)
    ):
        raise ValueError("Monitoring report attachment coverage totals are inconsistent")
    for field, expected in expected_coverage.items():
        if coverage.get(field) != expected:
            raise ValueError(f"Monitoring report coverage {field} does not match the plan snapshot")

    attachment_count = attachment.get("attachments")
    integrity_fields = (
        "intact",
        "missing_objects",
        "checksum_failures",
        "unsupported_types",
        "unreadable_objects",
        "oversized_objects",
        "capture_limit_exceeded",
    )
    values = [attachment.get(field) for field in integrity_fields]
    if (
        not isinstance(attachment_count, int)
        or isinstance(attachment_count, bool)
        or attachment_count < 0
        or any(
            not isinstance(value, int) or isinstance(value, bool) or value < 0 for value in values
        )
        or sum(
            value for value in values if isinstance(value, int) and not isinstance(value, bool)
        ) != attachment_count
    ):
        raise ValueError("Monitoring report attachment integrity totals are inconsistent")
    metadata_issue_fields = (
        "missing_metadata_events",
        "metadata_chain_failures",
        "metadata_mismatches",
    )
    metadata_values = [attachment.get(field) for field in metadata_issue_fields]
    if (
        any(
            not isinstance(value, int) or isinstance(value, bool) or value < 0
            for value in metadata_values
        )
        or sum(
            value
            for value in metadata_values
            if isinstance(value, int) and not isinstance(value, bool)
        ) > attachment_count
    ):
        raise ValueError("Monitoring report attachment metadata totals are inconsistent")


def _assert_report_record_matches_history(
    record: dict[str, Any],
    history: list[dict[str, Any]],
) -> None:
    """Recompute every retained event hash and bind the PDF to the final record."""
    from heatadapt.monitoring_store import _hash_event

    if not history:
        raise ValueError("PDF report requires a non-empty plan history")
    previous_hash = ""
    for expected_version, event in enumerate(history, start=1):
        if not isinstance(event, dict) or event.get("version") != expected_version:
            raise ValueError("PDF history versions are not sequential")
        if event.get("previous_hash") != previous_hash:
            raise ValueError("PDF history previous-hash chain is inconsistent")
        if event.get("action") != ("created" if expected_version == 1 else "updated"):
            raise ValueError("PDF history event action is inconsistent")
        try:
            manifest_json = json.dumps(
                event["manifest"], sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
            assessment_json = json.dumps(
                event["assessment"], sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
            expected_hash = _hash_event(
                record["plan_id"],
                expected_version,
                event["action"],
                manifest_json,
                assessment_json,
                previous_hash,
                event["recorded_at"],
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"PDF history event {expected_version} is incomplete") from error
        if expected_hash != event.get("event_hash"):
            raise ValueError(
                f"PDF history event {expected_version} hash is invalid: hash does not match the recomputed event"
            )
        previous_hash = expected_hash

    latest = history[-1]
    if (
        latest.get("version") != record.get("version")
        or latest.get("event_hash") != record.get("record_hash")
        or latest.get("manifest") != record.get("manifest")
        or latest.get("assessment") != record.get("assessment")
    ):
        raise ValueError("PDF record content does not match the latest frozen history event")


def _assert_report_alert_reviews(
    reviews: list[dict[str, Any]],
    plan_id: str,
    manifest: dict[str, Any],
) -> None:
    indicator_ids = {
        item.get("indicator_id")
        for item in manifest.get("indicators", [])
        if isinstance(item, dict)
    }
    seen_alerts: set[str] = set()
    seen_review_ids: set[int] = set()
    for review in reviews:
        if not isinstance(review, dict):
            raise ValueError("PDF alert review inventory contains an invalid row")
        alert_id = review.get("alert_id")
        review_id = review.get("review_id")
        if (
            review.get("plan_id") != plan_id
            or not isinstance(alert_id, str)
            or not alert_id
            or alert_id in seen_alerts
            or not isinstance(review_id, int)
            or isinstance(review_id, bool)
            or review_id < 1
            or review_id in seen_review_ids
            or review.get("indicator_id") not in indicator_ids
            or review.get("disposition") not in {"reviewed", "action_required", "not_applicable"}
            or not isinstance(review.get("reviewer"), str)
            or not review["reviewer"].strip()
            or not isinstance(review.get("notes"), str)
            or not review["notes"].strip()
        ):
            raise ValueError("PDF alert review metadata is inconsistent with the frozen plan")
        try:
            reviewed_at = datetime.fromisoformat(str(review["reviewed_at"]).replace("Z", "+00:00"))
        except (KeyError, ValueError) as error:
            raise ValueError("PDF alert review timestamp is invalid") from error
        if reviewed_at.tzinfo is None or reviewed_at.utcoffset() is None:
            raise ValueError("PDF alert review timestamp must include a timezone")
        seen_alerts.add(alert_id)
        seen_review_ids.add(review_id)


def _assert_report_import_batches(
    batches: list[dict[str, Any]],
    history: list[dict[str, Any]],
    plan_id: str,
) -> None:
    seen: set[str] = set()
    events_by_version = {event["version"]: event for event in history}
    for batch in batches:
        if not isinstance(batch, dict):
            raise ValueError("PDF import batch inventory contains an invalid row")
        batch_id = batch.get("batch_id")
        digest = batch.get("csv_sha256")
        preview = batch.get("preview")
        if (
            not isinstance(batch_id, str)
            or not batch_id
            or batch_id in seen
            or batch.get("plan_id") != plan_id
            or not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or not isinstance(preview, dict)
            or preview.get("record_type") != "monitoring_csv_import_preview"
            or preview.get("plan_id") != plan_id
            or preview.get("csv_sha256") != digest
            or batch.get("status")
            not in {"ready_for_review", "committed", "cancelled", "expired", "superseded"}
        ):
            raise ValueError("PDF import batch provenance is inconsistent")
        seen.add(batch_id)
        for timestamp_field in ("created_at", "expires_at"):
            if timestamp_field not in batch:
                continue
            try:
                parsed = datetime.fromisoformat(str(batch[timestamp_field]).replace("Z", "+00:00"))
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"PDF import batch {timestamp_field} timestamp is invalid"
                ) from error
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise ValueError(
                    f"PDF import batch {timestamp_field} timestamp must include a timezone"
                )
        preview_rows_list = preview.get("rows")
        if not isinstance(preview_rows_list, list):
            raise ValueError("PDF import batch preview rows are invalid")
        row_numbers = [row.get("row_number") for row in preview_rows_list if isinstance(row, dict)]
        if (
            len(row_numbers) != len(preview_rows_list)
            or any(
                not isinstance(number, int) or isinstance(number, bool) for number in row_numbers
            )
            or len(set(row_numbers)) != len(row_numbers)
        ):
            raise ValueError("PDF import batch preview row numbers are invalid")
        if batch.get("status") == "committed":
            receipt = preview.get("commit_receipt")
            if not isinstance(receipt, dict):
                raise ValueError("PDF committed import batch has no commit receipt")
            version = receipt.get("committed_version")
            selected = receipt.get("selected_row_numbers")
            if (
                not isinstance(version, int)
                or isinstance(version, bool)
                or (
                    preview.get("plan_version") is not None
                    and version != preview["plan_version"] + 1
                )
                or version not in events_by_version
                or receipt.get("committed_record_hash")
                != events_by_version[version].get("event_hash")
                or not isinstance(batch.get("committed_by"), str)
                or not batch["committed_by"].strip()
                or not isinstance(batch.get("commit_note"), str)
                or not batch["commit_note"].strip()
                or not isinstance(selected, list)
                or not selected
                or any(
                    not isinstance(number, int) or isinstance(number, bool) for number in selected
                )
                or len(set(selected)) != len(selected)
                or receipt.get("imported_observation_count") != len(selected)
            ):
                raise ValueError("PDF import commit receipt does not match retained history")
            rows = {
                row.get("row_number"): row
                for row in preview.get("rows", [])
                if isinstance(row, dict)
            }
            if any(
                number not in rows or rows[number].get("status") != "valid" for number in selected
            ):
                raise ValueError("PDF import receipt selects rows outside its saved preview")
            event_manifest = events_by_version[version].get("manifest", {})
            event_indicators = {
                item.get("indicator_id"): item
                for item in event_manifest.get("indicators", [])
                if isinstance(item, dict)
            }
            preview_rows = {
                row.get("row_number"): row
                for row in preview.get("rows", [])
                if isinstance(row, dict)
            }
            for row_number in selected:
                source_row = preview_rows[row_number]
                indicator = event_indicators.get(source_row.get("indicator_id"))
                observations = indicator.get("observations", []) if indicator else []
                expected_method = (
                    f"CSV import {batch_id} (SHA-256 {digest}); "
                    f"{source_row.get('verification_method')}"
                )
                expected_note_prefix = (
                    f"CSV row {row_number} approved by {batch.get('committed_by')}: "
                    f"{batch.get('commit_note')}"
                )
                matches = [
                    observation
                    for observation in observations
                    if isinstance(observation, dict)
                    and observation.get("date") == source_row.get("date")
                    and observation.get("value") == source_row.get("value")
                    and observation.get("source_reference") == source_row.get("source_reference")
                    and observation.get("verification_method") == expected_method
                    and str(observation.get("notes") or "").startswith(expected_note_prefix)
                    and observation.get("verification_status") == "recorded_unverified"
                ]
                if len(matches) != 1:
                    raise ValueError(
                        f"PDF import receipt row {row_number} does not match committed history"
                    )
            if "committed_at" in batch:
                try:
                    committed_at = datetime.fromisoformat(
                        str(batch["committed_at"]).replace("Z", "+00:00")
                    )
                except (TypeError, ValueError) as error:
                    raise ValueError("PDF import commit timestamp is invalid") from error
                if committed_at.tzinfo is None or committed_at.utcoffset() is None:
                    raise ValueError("PDF import commit timestamp must include a timezone")
                event_time = datetime.fromisoformat(
                    str(events_by_version[version]["recorded_at"]).replace("Z", "+00:00")
                )
                if committed_at != event_time:
                    raise ValueError("PDF import commit time differs from its history event")
        elif preview.get("commit_receipt") is not None:
            raise ValueError("PDF non-committed import batch contains a commit receipt")
        elif batch.get("status") == "cancelled":
            for field in ("cancelled_at", "cancelled_by", "cancellation_reason"):
                if not isinstance(batch.get(field), str) or not batch[field].strip():
                    raise ValueError("PDF cancelled import batch metadata is incomplete")


def _assert_report_plan_snapshot_identity(
    record: dict[str, Any],
    history: list[dict[str, Any]],
    alert_reviews: list[dict[str, Any]],
    import_batches: list[dict[str, Any]],
) -> None:
    """Recompute the same plan snapshot digest used by the monitoring store."""
    from heatadapt.monitoring_store import _canonical

    payload = {
        "plan_id": record.get("plan_id"),
        "version": record.get("version"),
        "record_hash": record.get("record_hash"),
        "history_hashes": [event.get("event_hash") for event in history],
        "alert_reviews": alert_reviews,
        "import_batches": import_batches,
    }
    expected = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
    if expected != record.get("snapshot_id"):
        raise ValueError(
            "PDF plan snapshot ID does not match its history, alert reviews and import batches"
        )


def build_monitoring_pdf_report(
    record: dict[str, Any],
    history: list[dict[str, Any]],
    history_verified: bool,
    alert_reviews: list[dict[str, Any]],
    integrity_report: dict[str, Any],
    import_batches: list[dict[str, Any]] | None = None,
) -> bytes:
    """Render a point-in-time PDF report without inferring target attainment."""
    manifest = record["manifest"]
    assessment = record["assessment"]
    _assert_assessment_matches_manifest(manifest, assessment)
    captured_at = record.get("snapshot_captured_at")
    if not isinstance(captured_at, str):
        raise ValueError("PDF plan snapshot capture timestamp is missing")
    try:
        capture_time = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("PDF plan snapshot capture timestamp is invalid") from error
    if capture_time.tzinfo is None or capture_time.utcoffset() is None:
        raise ValueError("PDF plan snapshot capture timestamp must include a timezone")
    if not history_verified:
        raise ValueError("PDF report refuses an unverified monitoring history")
    _assert_report_record_matches_history(record, history)
    _assert_report_history_review_semantics(history, record["plan_id"])
    _assert_report_alert_reviews(alert_reviews, record["plan_id"], manifest)
    _assert_report_import_batches(import_batches or [], history, record["plan_id"])
    _assert_report_plan_snapshot_identity(
        record,
        history,
        alert_reviews,
        import_batches or [],
    )
    attachment_inventory = _assert_report_attachment_inventory(
        history,
        integrity_report,
        record["plan_id"],
        record["snapshot_id"],
    )
    for field in ("evidence_snapshot_id", "report_snapshot_id"):
        if record.get(field) != integrity_report.get(field):
            raise ValueError(f"PDF record {field} does not match the captured evidence report")
    for field in ("snapshot_id", "evidence_snapshot_id", "report_snapshot_id", "record_hash"):
        value = record.get(field)
        if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
            raise ValueError(f"PDF snapshot metadata field {field} is invalid")
    _assert_report_evidence_coverage(manifest, integrity_report)
    # Anchor the report's displayed generation time to the frozen snapshot.
    # Re-requesting the same snapshot therefore does not rewrite report content
    # merely because wall-clock time has advanced.
    generated = capture_time.astimezone(UTC).isoformat()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        pageCompression=0,
        title=f"Monitoring report - {record['plan_id']}",
        author="Urban Heat Intelligence",
    )
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            fontSize=19,
            leading=23,
            alignment=TA_CENTER,
            spaceAfter=5 * mm,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionHeading",
            parent=styles["Heading2"],
            fontSize=12,
            leading=15,
            spaceBefore=5 * mm,
            spaceAfter=2 * mm,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SmallNote",
            parent=styles["BodyText"],
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#475569"),
        )
    )
    styles.add(
        ParagraphStyle(
            name="Cell",
            parent=styles["BodyText"],
            fontSize=7.5,
            leading=9,
        )
    )
    story: list[Any] = [
        Paragraph("Intervention Monitoring Report", styles["ReportTitle"]),
        Paragraph(
            "Urban Heat Intelligence | Blantyre, Malawi planning context", styles["BodyText"]
        ),
        Spacer(1, 3 * mm),
    ]

    metadata = [
        ["Plan ID", _safe(record["plan_id"]), "Current version", str(record["version"])],
        ["Intervention", _safe(manifest["intervention_id"]), "Site", _safe(manifest["site_id"])],
        [
            "Geography",
            _safe(manifest["geography"]),
            "Boundary version",
            _safe(manifest["boundary_version"]),
        ],
        ["Report generated (UTC)", _safe(generated), "Plan status", _safe(assessment["status"])],
        [
            "Record hash",
            _safe(record["record_hash"]),
            "History chain",
            "Verified" if history_verified else "FAILED / NOT VERIFIED",
        ],
        [
            "Plan snapshot ID",
            _safe(record.get("snapshot_id")),
            "Captured (UTC)",
            _safe(record.get("snapshot_captured_at")),
        ],
        [
            "Evidence snapshot ID",
            _safe(record.get("evidence_snapshot_id")),
            "Report snapshot ID",
            _safe(record.get("report_snapshot_id")),
        ],
    ]
    meta = Table(metadata, colWidths=[31 * mm, 54 * mm, 31 * mm, 54 * mm])
    meta.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eff4f8")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#eff4f8")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend(
        [
            meta,
            Paragraph(
                f"Audit record identity: record_version: {record['version']}; "
                f"record_hash: {record['record_hash']}",
                styles["SmallNote"],
            ),
            Paragraph("Executive summary", styles["SectionHeading"]),
        ]
    )

    summary = assessment["summary"]
    summary_rows = [
        ["Indicators", "Outputs", "Outcomes", "Observations verified", "Observations rejected"],
        [
            str(summary["indicator_count"]),
            str(summary["output_indicator_count"]),
            str(summary["outcome_indicator_count"]),
            str(summary["verified_observation_count"]),
            str(summary.get("rejected_observation_count", 0)),
        ],
    ]
    summary_table = Table(summary_rows, colWidths=[31 * mm, 25 * mm, 27 * mm, 44 * mm, 38 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.extend(
        [
            summary_table,
            Spacer(1, 2 * mm),
            Paragraph(
                "Counts describe records and review labels. They are not evidence of intervention "
                "effectiveness, cooling benefit, heat-exposure reduction or health impact.",
                styles["SmallNote"],
            ),
        ]
    )

    story.append(Paragraph("Indicator results", styles["SectionHeading"]))
    for indicator in assessment["indicators"]:
        baseline = indicator["baseline"]
        target = indicator["target"]
        observations = indicator["observations"]
        verified = [row for row in observations if row["verification_status"] == "verified"]
        unverified = [
            row for row in observations if row["verification_status"] == "recorded_unverified"
        ]
        rejected = [row for row in observations if row["verification_status"] == "rejected"]
        header = [
            f"<b>{_safe(indicator['name'])}</b> ({_safe(indicator['indicator_id'])})",
            f"Type: {_safe(indicator['indicator_type'])}",
            f"Unit: {_safe(indicator['unit'])}",
        ]
        detail = [
            [
                "Baseline",
                _number(baseline["value"], indicator["unit"]),
                f"Status: {_safe(baseline['status'])}",
                f"Date: {_safe(baseline['date'])}",
            ],
            [
                "Target",
                _number(target["value"], indicator["unit"]),
                f"Target date: {_safe(target['date'])}",
                "Attainment: NOT ASSESSED",
            ],
            [
                "Observations",
                str(len(observations)),
                f"Verified: {len(verified)}",
                f"Unverified: {len(unverified)} / Rejected: {len(rejected)}",
            ],
        ]
        detail_table = Table(detail, colWidths=[26 * mm, 42 * mm, 49 * mm, 48 * mm])
        detail_table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d5dde6")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(
            KeepTogether(
                [
                    Paragraph(" | ".join(header), styles["BodyText"]),
                    Paragraph(
                        f"Measurement method: {_safe(indicator['measurement_method'])} | "
                        f"Data source: {_safe(indicator['data_source'])} | "
                        f"Responsible: {_safe(indicator['responsible_party'])}",
                        styles["SmallNote"],
                    ),
                    detail_table,
                    Paragraph(
                        f"Baseline source: {_safe(baseline.get('source_reference'))} | "
                        f"Target rationale: {_safe(target.get('rationale'))}",
                        styles["SmallNote"],
                    ),
                ]
            )
        )
        if observations:
            rows: list[list[Any]] = [
                [
                    "Date",
                    "Value",
                    "Verification",
                    "Source reference",
                    "Reviewer / decision",
                ]
            ]
            for observation in observations:
                reviewer = observation.get("reviewed_by") or observation.get("verified_by")
                decision = observation.get("review_notes") or observation.get("notes")
                rows.append(
                    [
                        _safe(observation["date"]),
                        _number(observation["value"], indicator["unit"]),
                        _safe(observation["verification_status"]),
                        Paragraph(_safe(observation["source_reference"]), styles["Cell"]),
                        Paragraph(
                            f"{_safe(reviewer)}<br/>{_safe(decision)}",
                            styles["Cell"],
                        ),
                    ]
                )
            observation_table = Table(
                rows,
                repeatRows=1,
                colWidths=[22 * mm, 27 * mm, 29 * mm, 48 * mm, 39 * mm],
            )
            observation_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("FONTSIZE", (0, 0), (-1, -1), 7),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(observation_table)
        else:
            story.append(Paragraph("No observations recorded.", styles["SmallNote"]))
        story.append(Spacer(1, 3 * mm))

    story.append(Paragraph("Reviewer decisions and corrections", styles["SectionHeading"]))
    review_rows: list[list[Any]] = [
        ["Version", "Date", "Indicator", "Observation", "Decision / correction details"]
    ]
    for event in history:
        for indicator in event["manifest"]["indicators"]:
            for observation in indicator["observations"]:
                if (
                    observation.get("reviewed_by")
                    or observation.get("verified_by")
                    or observation.get("correction_history")
                    or observation.get("verification_status") == "rejected"
                ):
                    notes = observation.get("review_notes") or observation.get("notes") or ""
                    corrections = observation.get("correction_history", [])
                    correction_text = "; ".join(
                        f"{item.get('corrected_at')}: {item.get('previous_value')} -> "
                        f"{item.get('corrected_value')} ({item.get('reason')})"
                        for item in corrections
                    )
                    review_rows.append(
                        [
                            str(event["version"]),
                            _safe(event["recorded_at"]),
                            _safe(indicator["indicator_id"]),
                            _safe(observation["date"]),
                            Paragraph(
                                f"Status: {_safe(observation['verification_status'])}<br/>"
                                f"Reviewer: {_safe(observation.get('reviewed_by') or observation.get('verified_by'))}<br/>"
                                f"Notes: {_safe(notes)}<br/>Corrections: {_safe(correction_text)}",
                                styles["Cell"],
                            ),
                        ]
                    )
    if len(review_rows) == 1:
        review_rows.append(["-", "-", "-", "-", "No reviewer decisions or corrections recorded"])
    review_table = Table(
        review_rows,
        repeatRows=1,
        colWidths=[15 * mm, 31 * mm, 27 * mm, 24 * mm, 68 * mm],
    )
    review_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(review_table)

    story.append(Paragraph("Evidence integrity and coverage", styles["SectionHeading"]))
    attachment_rows = integrity_report.get("attachment_integrity", {})
    coverage = integrity_report.get("observation_coverage", {})
    integrity_table = Table(
        [
            [
                "Attachments",
                "Intact",
                "Missing",
                "Checksum failures",
                "Unsupported",
                "Metadata issues",
            ],
            [
                str(attachment_rows.get("attachments", 0)),
                str(attachment_rows.get("intact", 0)),
                str(attachment_rows.get("missing_objects", 0)),
                str(attachment_rows.get("checksum_failures", 0)),
                str(attachment_rows.get("unsupported_types", 0)),
                str(
                    attachment_rows.get("missing_metadata_events", 0)
                    + attachment_rows.get("metadata_chain_failures", 0)
                    + attachment_rows.get("metadata_mismatches", 0)
                ),
            ],
            [
                "Observations",
                "With attachments",
                "Without attachments",
                "Awaiting review",
                "Verified",
                "Rejected",
            ],
            [
                str(coverage.get("observations", 0)),
                str(coverage.get("observations_with_attachments", 0)),
                str(coverage.get("observations_without_attachments", 0)),
                str(coverage.get("observations_awaiting_measurement_review", 0)),
                str(coverage.get("verified_observations", 0)),
                str(coverage.get("rejected_observations", 0)),
            ],
        ],
        colWidths=[29 * mm, 29 * mm, 29 * mm, 29 * mm, 29 * mm, 29 * mm],
    )
    integrity_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#e8eef5")),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend(
        [
            integrity_table,
            Paragraph(
                f"Integrity report status: {_safe(integrity_report.get('status'))}. "
                "An intact checksum confirms stored bytes match the registered digest. "
                "It does not prove source authenticity, authorship or measurement truth.",
                styles["SmallNote"],
            ),
        ]
    )

    story.append(Paragraph("Captured attachment inventory", styles["SectionHeading"]))
    if attachment_inventory:
        attachment_rows_pdf = [
            [
                "Attachment ID",
                "Observation",
                "File",
                "Type",
                "Bytes",
                "SHA-256",
                "File / metadata status",
            ]
        ]
        for item in attachment_inventory:
            attachment_rows_pdf.append(
                [
                    _safe(item["attachment_id"]),
                    _safe(f"{item['indicator_id']} / {item['observation_date']}"),
                    _safe(item["filename"]),
                    _safe(item["media_type"]),
                    f"{item['byte_size']:,}",
                    Paragraph(_safe(item["sha256"]), styles["Cell"]),
                    _safe(f"{item['integrity_status']} / {item['metadata_integrity_status']}"),
                ]
            )
        attachment_table = Table(
            attachment_rows_pdf,
            repeatRows=1,
            colWidths=[22 * mm, 27 * mm, 27 * mm, 20 * mm, 12 * mm, 42 * mm, 23 * mm],
        )
        attachment_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(attachment_table)
    else:
        story.append(
            Paragraph("No attachments captured for this plan snapshot.", styles["SmallNote"])
        )

    story.append(Paragraph("Alert review dispositions", styles["SectionHeading"]))
    if alert_reviews:
        alert_rows = [["Alert ID", "Disposition", "Reviewer", "Reviewed at", "Notes"]]
        for review in alert_reviews:
            alert_rows.append(
                [
                    _safe(review.get("alert_id")),
                    _safe(review.get("disposition")),
                    _safe(review.get("reviewer")),
                    _safe(review.get("reviewed_at")),
                    Paragraph(_safe(review.get("notes")), styles["Cell"]),
                ]
            )
        alert_table = Table(
            alert_rows,
            repeatRows=1,
            colWidths=[35 * mm, 27 * mm, 30 * mm, 34 * mm, 39 * mm],
        )
        alert_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(alert_table)
    else:
        story.append(Paragraph("No alert review dispositions recorded.", styles["SmallNote"]))

    story.append(Paragraph("CSV import batches", styles["SectionHeading"]))
    if import_batches:
        batch_rows = [
            [
                "Batch ID",
                "Status",
                "CSV SHA-256",
                "Created",
                "Commit receipt",
            ]
        ]
        for batch in import_batches:
            preview = batch["preview"]
            receipt = preview.get("commit_receipt") or {}
            selected_rows = receipt.get("selected_row_numbers", [])
            receipt_text = (
                f"v{receipt.get('committed_version')}; "
                f"{len(selected_rows)} rows; by {batch.get('committed_by')}"
                if batch.get("status") == "committed"
                else _safe(batch.get("cancellation_reason") or batch.get("status"))
            )
            batch_rows.append(
                [
                    Paragraph(_safe(batch["batch_id"]), styles["Cell"]),
                    _safe(batch["status"]),
                    Paragraph(_safe(batch["csv_sha256"]), styles["Cell"]),
                    Paragraph(_safe(batch.get("created_at")), styles["Cell"]),
                    Paragraph(_safe(receipt_text), styles["Cell"]),
                ]
            )
        batch_table = Table(
            batch_rows,
            repeatRows=1,
            colWidths=[30 * mm, 23 * mm, 48 * mm, 32 * mm, 48 * mm],
        )
        batch_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("FONTSIZE", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(batch_table)
    else:
        story.append(Paragraph("No CSV import batches recorded.", styles["SmallNote"]))

    story.append(Paragraph("Version history", styles["SectionHeading"]))
    event_rows = [["Version", "Action", "Recorded at", "Previous hash", "Event hash"]]
    for event in history:
        event_rows.append(
            [
                str(event["version"]),
                _safe(event["action"]),
                _safe(event["recorded_at"]),
                _safe(event["previous_hash"][:16] if event["previous_hash"] else "Genesis"),
                _safe(event["event_hash"]),
            ]
        )
    event_table = Table(
        event_rows,
        repeatRows=1,
        colWidths=[14 * mm, 19 * mm, 39 * mm, 40 * mm, 53 * mm],
    )
    event_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 6.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(event_table)

    story.append(PageBreak())
    story.append(Paragraph("Interpretation limits and reporting notes", styles["SectionHeading"]))
    limitations = list(assessment.get("limitations", [])) + [
        "The report reproduces operator-entered monitoring records. It does not independently validate measurements.",
        "Recorded-unverified and rejected observations are shown separately and are not counted as verified.",
        "Target attainment is not calculated. Values with different dates or methods are not assumed comparable.",
        "Output delivery records do not demonstrate outcome change or causal intervention impact.",
        "No cooling, air-temperature, personal heat-exposure, clinical or health benefit is inferred.",
        "Reviewer and uploader names are operator-entered. The API does not authenticate identities.",
        "A verified plan hash chain is tamper-evident within the database, not externally anchored.",
        "The evidence integrity report is a point-in-time operational check, not an independent audit opinion.",
    ]
    for note in dict.fromkeys(limitations):
        story.append(Paragraph(f"• {_safe(note)}", styles["BodyText"]))
        story.append(Spacer(1, 1.5 * mm))

    def footer(canvas: Any, document: Any) -> None:
        canvas.setSubject(
            f"Snapshot ID: {record.get('snapshot_id', 'not-recorded')}; "
            f"Evidence snapshot ID: {record.get('evidence_snapshot_id', 'not-recorded')}; "
            f"Report snapshot ID: {record.get('report_snapshot_id', 'not-recorded')}; "
            f"record version: {record['version']}; record hash: {record['record_hash']}"
        )
        canvas.setKeywords(
            f"plan_id={record['plan_id']};snapshot_id={record.get('snapshot_id', 'not-recorded')};"
            f"evidence_snapshot_id={record.get('evidence_snapshot_id', 'not-recorded')};"
            f"report_snapshot_id={record.get('report_snapshot_id', 'not-recorded')};"
            f"record_version={record['version']};record_hash={record['record_hash']}"
        )
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(
            16 * mm,
            9 * mm,
            "Urban Heat Intelligence | Monitoring report | Internal planning record",
        )
        canvas.drawRightString(194 * mm, 9 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
