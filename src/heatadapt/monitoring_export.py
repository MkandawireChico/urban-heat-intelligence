"""Portable, checksum-indexed audit exports for intervention monitoring plans."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime
from typing import Any

from heatadapt.monitoring_evidence import (
    MonitoringEvidenceError,
    build_evidence_integrity_report,
    list_observation_attachments,
    read_observation_attachment,
)
from heatadapt.monitoring_store import (
    get_monitoring_history,
    get_monitoring_record,
    list_monitoring_alert_reviews,
    verify_monitoring_history,
)

MAX_EXPORT_BYTES = 100 * 1024 * 1024


class MonitoringExportError(ValueError):
    """Raised when a monitoring audit export cannot be assembled safely."""


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def build_monitoring_audit_export(plan_id: str) -> tuple[str, bytes]:
    """Build a ZIP containing one plan's records, evidence and audit metadata."""
    record = get_monitoring_record(plan_id)
    if record is None:
        raise KeyError(plan_id)
    history = get_monitoring_history(plan_id)
    if history is None:
        raise MonitoringExportError("Monitoring plan history is unavailable")

    chain_verified = verify_monitoring_history(plan_id)
    manifest = record["manifest"]
    integrity_global = build_evidence_integrity_report()
    integrity_rows = [
        item for item in integrity_global["attachments"]
        if item["plan_id"] == plan_id
    ]
    integrity_by_id = {item["attachment_id"]: item for item in integrity_rows}

    attachment_manifest: list[dict[str, Any]] = []
    archive_entries: dict[str, bytes] = {}
    total_attachment_bytes = 0
    for indicator in manifest["indicators"]:
        for observation in indicator["observations"]:
            metadata_rows = list_observation_attachments(
                plan_id, indicator["indicator_id"], observation["date"],
            )
            for metadata in metadata_rows:
                integrity = integrity_by_id.get(metadata["attachment_id"], {})
                item = {
                    **metadata,
                    "integrity_status": integrity.get("integrity_status", "not_assessed"),
                    "duplicate_checksum": integrity.get("duplicate_checksum", False),
                    "observation_reference_exists": integrity.get(
                        "observation_reference_exists", True,
                    ),
                    "archive_path": None,
                    "archive_status": "not_exported",
                }
                try:
                    result = read_observation_attachment(metadata["attachment_id"])
                    if result is None:
                        raise MonitoringEvidenceError("Attachment metadata disappeared during export")
                    verified_metadata, content = result
                    total_attachment_bytes += len(content)
                    if total_attachment_bytes > MAX_EXPORT_BYTES:
                        raise MonitoringExportError(
                            "Plan attachments exceed the 100 MiB audit export limit"
                        )
                    archive_path = (
                        f"attachments/{metadata['attachment_id']}_{metadata['filename']}"
                    )
                    archive_entries[archive_path] = content
                    item["archive_path"] = archive_path
                    item["archive_status"] = "included_checksum_verified"
                    item["sha256"] = verified_metadata["sha256"]
                except MonitoringEvidenceError as error:
                    item["archive_status"] = "omitted_integrity_error"
                    item["archive_error"] = str(error)
                attachment_manifest.append(item)

    plan_alert_reviews = [
        review for review in list_monitoring_alert_reviews()
        if review["plan_id"] == plan_id
    ]
    reviewer_decisions = {
        "monitoring_plan_id": plan_id,
        "plan_history_chain_verified": chain_verified,
        "plan_history_events": [
            {
                "version": event["version"],
                "action": event["action"],
                "recorded_at": event["recorded_at"],
                "event_hash": event["event_hash"],
                "previous_hash": event["previous_hash"],
                "observation_review_decisions": [
                    {
                        "indicator_id": indicator["indicator_id"],
                        "observation_date": observation["date"],
                        "verification_status": observation["verification_status"],
                        "verified_by": observation.get("verified_by"),
                        "reviewed_by": observation.get("reviewed_by"),
                        "reviewed_at": observation.get("reviewed_at"),
                        "review_notes": observation.get("review_notes"),
                        "review_checklist": observation.get("review_checklist"),
                        "reviewed_attachments": observation.get("reviewed_attachments", []),
                        "correction_history": observation.get("correction_history", []),
                    }
                    for indicator in event["manifest"]["indicators"]
                    for observation in indicator["observations"]
                    if observation.get("reviewed_by") or observation.get("verified_by")
                    or observation.get("correction_history")
                    or observation.get("verification_status") == "rejected"
                ],
            }
            for event in history
        ],
        "latest_alert_review_dispositions": plan_alert_reviews,
        "identity_notice": (
            "Reviewer and uploader names are operator-entered. The API does not "
            "authenticate identities or provide cryptographic signatures."
        ),
    }

    plan_integrity = {
        "report_type": "monitoring_plan_evidence_integrity",
        "generated_at": integrity_global["generated_at"],
        "monitoring_plan_id": plan_id,
        "status": "review_required",
        "plan_history_chain_verified": chain_verified,
        "attachment_integrity": {
            "attachments": len(integrity_rows),
            "intact": sum(row["integrity_status"] == "intact" for row in integrity_rows),
            "missing_objects": sum(row["integrity_status"] == "missing_object" for row in integrity_rows),
            "checksum_failures": sum(row["integrity_status"] == "checksum_mismatch" for row in integrity_rows),
            "unsupported_types": sum(row["integrity_status"] == "unsupported_type" for row in integrity_rows),
            "duplicate_files": sum(row["duplicate_checksum"] for row in integrity_rows),
            "orphan_attachments": sum(not row["observation_reference_exists"] for row in integrity_rows),
            "omitted_from_export": sum(item["archive_status"] != "included_checksum_verified" for item in attachment_manifest),
        },
        "observation_coverage": {
            "observations": sum(len(item["observations"]) for item in manifest["indicators"]),
            "observations_without_attachments": sum(
                not any(
                    attachment["indicator_id"] == indicator["indicator_id"]
                    and attachment["observation_date"] == observation["date"]
                    for attachment in attachment_manifest
                )
                for indicator in manifest["indicators"]
                for observation in indicator["observations"]
            ),
            "observations_awaiting_measurement_review": sum(
                observation["verification_status"] == "recorded_unverified"
                for indicator in manifest["indicators"]
                for observation in indicator["observations"]
            ),
            "verified_observations": sum(
                observation["verification_status"] == "verified"
                for indicator in manifest["indicators"]
                for observation in indicator["observations"]
            ),
            "rejected_observations": sum(
                observation["verification_status"] == "rejected"
                for indicator in manifest["indicators"]
                for observation in indicator["observations"]
            ),
        },
        "attachment_checks": attachment_manifest,
        "interpretation_limits": integrity_global["interpretation_limits"],
    }

    generated_at = datetime.now(UTC).isoformat()
    entries: dict[str, bytes] = {
        "README.txt": (
            "URBAN HEAT INTELLIGENCE - MONITORING AUDIT EXPORT\n\n"
            f"Monitoring plan: {plan_id}\n"
            f"Export generated (UTC): {generated_at}\n\n"
            "Contents include the latest plan manifest, append-only plan versions, "
            "review decisions, correction history, attachment metadata, a plan-level "
            "integrity report and source files whose checksums passed at export time.\n\n"
            "This package is an evidence-preservation aid, not an independent audit "
            "opinion. Operator-entered reviewer identities are not authenticated. "
            "Attachment checksums establish byte integrity only. They do not prove "
            "authenticity, authorship, measurement accuracy or intervention impact. "
            "Unverified observations remain unverified.\n"
        ).encode("utf-8"),
        "monitoring/manifest.json": _json_bytes(manifest),
        "monitoring/current-record.json": _json_bytes({
            "plan_id": record["plan_id"],
            "version": record["version"],
            "record_hash": record["record_hash"],
            "assessment": record["assessment"],
        }),
        "history/versions.json": _json_bytes(history),
        "audit/reviewer-decisions.json": _json_bytes(reviewer_decisions),
        "audit/attachment-manifest.json": _json_bytes(attachment_manifest),
        "audit/integrity-report.json": _json_bytes(plan_integrity),
    }
    entries.update(archive_entries)

    checksums = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in sorted(entries.items())
    }
    export_manifest = {
        "package_type": "urban_heat_intelligence_monitoring_audit_export",
        "schema_version": "1.0",
        "monitoring_plan_id": plan_id,
        "generated_at": generated_at,
        "record_version": record["version"],
        "record_hash": record["record_hash"],
        "history_chain_verified": chain_verified,
        "entry_count_excluding_export_manifest_and_checksums": len(entries),
        "attachment_count": len(attachment_manifest),
        "attachments_included": len(archive_entries),
        "attachments_omitted": len(attachment_manifest) - len(archive_entries),
        "checksums_sha256": checksums,
        "limitations": [
            "Export reflects a point-in-time snapshot and does not lock the source database.",
            "A valid hash chain is tamper-evident within the application database, not externally anchored.",
            "Reviewer and uploader identities are not authenticated.",
            "Attachments are not independently verified by inclusion in this package.",
            "No intervention effectiveness, cooling or health outcome is inferred.",
        ],
    }
    entries["audit/export-manifest.json"] = _json_bytes(export_manifest)
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}\n" for name, digest in sorted(checksums.items())
    ).encode("utf-8")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in sorted(entries.items()):
            archive.writestr(name, content)
    return f"monitoring-audit-{plan_id}.zip", buffer.getvalue()
