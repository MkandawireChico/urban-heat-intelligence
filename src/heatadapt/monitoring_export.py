"""Portable, checksum-indexed audit exports for intervention monitoring plans."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sqlite3
import stat
import sys
import zipfile
import zlib
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from heatadapt.monitoring_evidence import capture_plan_evidence_snapshot

MAX_EXPORT_BYTES = 100 * 1024 * 1024


class MonitoringExportError(ValueError):
    """Raised when a monitoring audit export cannot be assembled safely."""


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def build_monitoring_audit_export(
    plan_id: str,
    snapshot: dict[str, Any] | None = None,
    evidence_snapshot: dict[str, Any] | None = None,
) -> tuple[str, bytes]:
    """Build a ZIP from one immutable record/history snapshot."""
    if snapshot is None:
        from heatadapt.monitoring_store import get_monitoring_snapshot

        snapshot = get_monitoring_snapshot(plan_id)
    if snapshot is None:
        raise KeyError(plan_id)
    record = snapshot["record"]
    history = snapshot["history"]
    chain_verified = snapshot["history_verified"]
    manifest = record["manifest"]
    if evidence_snapshot is None:
        observation_refs = {
            (indicator["indicator_id"], observation["date"])
            for indicator in manifest["indicators"]
            for observation in indicator["observations"]
        }
        evidence_snapshot = capture_plan_evidence_snapshot(
            plan_id,
            snapshot["snapshot_id"],
            observation_refs,
        )
    if (
        evidence_snapshot.get("plan_id") != plan_id
        or evidence_snapshot.get("plan_snapshot_id") != snapshot["snapshot_id"]
    ):
        raise MonitoringExportError("Evidence snapshot does not match the plan snapshot")

    integrity_rows = evidence_snapshot["attachments"]
    attachment_manifest: list[dict[str, Any]] = []
    archive_entries: dict[str, bytes] = {}
    total_attachment_bytes = 0
    for captured in integrity_rows:
        content = captured.get("content_bytes")
        item = {key: value for key, value in captured.items() if key != "content_bytes"}
        item.update({"archive_path": None, "archive_status": "not_exported"})
        if (
            captured["integrity_status"] == "intact"
            and captured["metadata_integrity_status"] == "intact"
            and content is not None
        ):
            total_attachment_bytes += len(content)
            if total_attachment_bytes > MAX_EXPORT_BYTES:
                raise MonitoringExportError(
                    "Plan attachments exceed the 100 MiB audit export limit"
                )
            archive_path = f"attachments/{captured['attachment_id']}_{captured['filename']}"
            archive_entries[archive_path] = content
            item["archive_path"] = archive_path
            item["archive_status"] = "included_checksum_verified"
        else:
            item["archive_status"] = "omitted_integrity_error"
            item["archive_error"] = (
                "Captured object, metadata history or observation link failed its integrity check"
            )
        attachment_manifest.append(item)

    plan_alert_reviews = snapshot["alert_reviews"]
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
                    if observation.get("reviewed_by")
                    or observation.get("verified_by")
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
        "generated_at": evidence_snapshot["captured_at"],
        "plan_snapshot_id": snapshot["snapshot_id"],
        "evidence_snapshot_id": evidence_snapshot["evidence_snapshot_id"],
        "report_snapshot_id": evidence_snapshot["report_snapshot_id"],
        "monitoring_plan_id": plan_id,
        "status": "review_required",
        "plan_history_chain_verified": chain_verified,
        "attachment_integrity": {
            "attachments": len(integrity_rows),
            "intact": sum(row["integrity_status"] == "intact" for row in integrity_rows),
            "missing_objects": sum(
                row["integrity_status"] == "missing_object" for row in integrity_rows
            ),
            "checksum_failures": sum(
                row["integrity_status"] == "checksum_mismatch" for row in integrity_rows
            ),
            "unsupported_types": sum(
                row["integrity_status"] == "unsupported_type" for row in integrity_rows
            ),
            "duplicate_files": evidence_snapshot["counts"]["duplicate_files"],
            "orphan_attachments": sum(
                not row["observation_reference_exists"] for row in integrity_rows
            ),
            "omitted_from_export": sum(
                item["archive_status"] != "included_checksum_verified"
                for item in attachment_manifest
            ),
            "missing_metadata_events": sum(
                row["metadata_integrity_status"] == "missing_event" for row in integrity_rows
            ),
            "metadata_chain_failures": sum(
                row["metadata_integrity_status"] == "invalid_event" for row in integrity_rows
            ),
            "metadata_mismatches": sum(
                row["metadata_integrity_status"] == "metadata_mismatch" for row in integrity_rows
            ),
            "unreadable_objects": evidence_snapshot["counts"]["unreadable_objects"],
            "oversized_objects": evidence_snapshot["counts"]["oversized_objects"],
            "capture_limit_exceeded": evidence_snapshot["counts"]["capture_limit_exceeded"],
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
        "interpretation_limits": [
            "Attachment metadata history and file bytes are checked independently of measurement validity.",
            "A checksum confirms byte integrity, not source authenticity, authorship or measurement truth.",
            "Duplicate checksums do not prove duplicate observations or fraud.",
            "The plan and evidence databases do not share an atomic transaction.",
        ],
    }

    generated_at = datetime.now(UTC).isoformat()
    entries: dict[str, bytes] = {
        "README.txt": (
            "URBAN HEAT INTELLIGENCE - MONITORING AUDIT EXPORT\n\n"
            f"Monitoring plan: {plan_id}\n"
            f"Export generated (UTC): {generated_at}\n\n"
            "Contents include the latest plan manifest, append-only plan versions, "
            "review decisions, correction history, CSV import previews, attachment "
            "metadata, a plan-level integrity report and source files whose checksums "
            "passed at export time.\n\n"
            "This package is an evidence-preservation aid, not an independent audit "
            "opinion. Operator-entered reviewer identities are not authenticated. "
            "Attachment checksums establish byte integrity only. They do not prove "
            "authenticity, authorship, measurement accuracy or intervention impact. "
            "Unverified observations remain unverified.\n"
        ).encode(),
        "monitoring/manifest.json": _json_bytes(manifest),
        "monitoring/current-record.json": _json_bytes(
            {
                "plan_id": record["plan_id"],
                "version": record["version"],
                "record_hash": record["record_hash"],
                "assessment": record["assessment"],
            }
        ),
        "history/versions.json": _json_bytes(history),
        "audit/reviewer-decisions.json": _json_bytes(reviewer_decisions),
        "audit/import-batches.json": _json_bytes(
            {
                "monitoring_plan_id": plan_id,
                "batches": snapshot["import_batches"],
                "limitations": [
                    "The original CSV bytes are not retained in the monitoring database.",
                    "The CSV checksum is compared with the stored preview, not recomputed "
                    "from the original file.",
                ],
            }
        ),
        "audit/attachment-manifest.json": _json_bytes(attachment_manifest),
        "audit/integrity-report.json": _json_bytes(plan_integrity),
    }
    entries.update(archive_entries)

    checksums = {
        name: hashlib.sha256(content).hexdigest() for name, content in sorted(entries.items())
    }
    export_manifest = {
        "package_type": "urban_heat_intelligence_monitoring_audit_export",
        "schema_version": "1.2",
        "monitoring_plan_id": plan_id,
        "generated_at": generated_at,
        "record_version": record["version"],
        "record_hash": record["record_hash"],
        "snapshot_id": snapshot["snapshot_id"],
        "snapshot_captured_at": snapshot["captured_at"],
        "evidence_snapshot_id": evidence_snapshot["evidence_snapshot_id"],
        "evidence_snapshot_captured_at": evidence_snapshot["captured_at"],
        "report_snapshot_id": evidence_snapshot["report_snapshot_id"],
        "history_chain_verified": chain_verified,
        "entry_count_excluding_export_manifest_and_checksums": len(entries),
        "attachment_count": len(attachment_manifest),
        "import_batch_count": len(snapshot["import_batches"]),
        "attachments_included": len(archive_entries),
        "attachments_omitted": len(attachment_manifest) - len(archive_entries),
        "checksums_sha256": checksums,
        "limitations": [
            "Plan and evidence records are captured in separate database transactions.",
            "File bytes are captured and hashed once; the archive contains those captured bytes.",
            "The combined report snapshot ID binds the plan snapshot ID to the evidence inventory digest.",
            (
                "A valid hash chain is tamper-evident within the application database, "
                "not externally anchored."
            ),
            "Reviewer and uploader identities are not authenticated.",
            "Attachments are not independently verified by inclusion in this package.",
            "No intervention effectiveness, cooling or health outcome is inferred.",
        ],
    }
    entries["audit/export-manifest.json"] = _json_bytes(export_manifest)
    package_checksums = {
        **checksums,
        "audit/export-manifest.json": hashlib.sha256(
            entries["audit/export-manifest.json"]
        ).hexdigest(),
    }
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}\n" for name, digest in sorted(package_checksums.items())
    ).encode("utf-8")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in sorted(entries.items()):
            archive.writestr(name, content)
    safe_plan_id = re.sub(r"[^A-Za-z0-9._-]", "_", plan_id)[:100] or "plan"
    return f"monitoring-audit-{safe_plan_id}.zip", buffer.getvalue()


MAX_PACKAGE_UNCOMPRESSED_BYTES = 125 * 1024 * 1024
MAX_PACKAGE_ENTRIES = 10_000
_REQUIRED_EXPORT_ENTRIES = {
    "README.txt",
    "monitoring/manifest.json",
    "monitoring/current-record.json",
    "history/versions.json",
    "audit/reviewer-decisions.json",
    "audit/import-batches.json",
    "audit/attachment-manifest.json",
    "audit/integrity-report.json",
    "audit/export-manifest.json",
    "SHA256SUMS.txt",
}


def _safe_archive_name(name: str) -> bool:
    path = PurePosixPath(name)
    return (
        bool(name)
        and not path.is_absolute()
        and bool(path.parts)
        and not name.startswith("//")
        and ":" not in path.parts[0]
        and "\\" not in name
        and "\x00" not in name
        and all(part not in {"", ".", ".."} for part in name.split("/"))
    )


def _verify_exported_history(
    plan_id: str,
    events: list[dict[str, Any]],
    current_record: dict[str, Any],
    current_manifest: dict[str, Any],
) -> bool:
    if not events:
        return False
    previous_hash = ""
    for expected_version, event in enumerate(events, start=1):
        if (
            not isinstance(event, dict)
            or not isinstance(event.get("manifest"), dict)
            or not isinstance(event.get("assessment"), dict)
        ):
            return False
        if (
            event.get("version") != expected_version
            or event.get("previous_hash") != previous_hash
            or not isinstance(event.get("recorded_at"), str)
            or not isinstance(event.get("action"), str)
        ):
            return False
        manifest_json = json.dumps(
            event.get("manifest"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        assessment_json = json.dumps(
            event.get("assessment"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        payload = {
            "plan_id": plan_id,
            "version": event["version"],
            "action": event["action"],
            "manifest_json": manifest_json,
            "assessment_json": assessment_json,
            "previous_hash": previous_hash,
            "recorded_at": event["recorded_at"],
        }
        expected_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
                "utf-8"
            )
        ).hexdigest()
        if expected_hash != event.get("event_hash"):
            return False
        previous_hash = expected_hash
    latest = events[-1]
    if not (
        latest.get("event_hash") == current_record.get("record_hash")
        and latest.get("version") == current_record.get("version")
        and latest.get("manifest") == current_manifest
        and latest.get("assessment") == current_record.get("assessment")
    ):
        return False

    # Re-run the same semantic history checks used by coordinated recovery.
    # The export must preserve valid reviewer decisions and correction lineage,
    # not merely a self-consistent hash chain.
    try:
        from heatadapt.monitoring_recovery import (
            _correction_history_errors,
            _review_decision_history_errors,
        )

        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute(
            "CREATE TABLE exported_events (plan_id TEXT, version INTEGER, "
            "manifest_json TEXT, recorded_at TEXT)"
        )
        connection.executemany(
            "INSERT INTO exported_events VALUES (?, ?, ?, ?)",
            [
                (
                    plan_id,
                    event["version"],
                    json.dumps(
                        event["manifest"],
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                    ),
                    event["recorded_at"],
                )
                for event in events
            ],
        )
        semantic_events = connection.execute(
            "SELECT * FROM exported_events ORDER BY version"
        ).fetchall()
        semantic_errors = _correction_history_errors(
            semantic_events
        ) + _review_decision_history_errors(semantic_events)
        connection.close()
        return not semantic_errors
    except (ImportError, KeyError, TypeError, ValueError, sqlite3.Error):
        return False


def _assert_export_attachment_references(
    history: list[dict[str, Any]],
    attachment_manifest: list[dict[str, Any]],
) -> int:
    """Reconcile every reviewed and correction-prior attachment in retained history."""
    if not isinstance(attachment_manifest, list):
        raise MonitoringExportError("Audit attachment manifest must be a list")
    evidence_by_id: dict[str, dict[str, Any]] = {}
    for item in attachment_manifest:
        if not isinstance(item, dict):
            raise MonitoringExportError("Audit attachment manifest contains an invalid row")
        attachment_id = item.get("attachment_id")
        if (
            not isinstance(attachment_id, str)
            or not attachment_id
            or attachment_id in evidence_by_id
        ):
            raise MonitoringExportError("Audit attachment IDs must be unique non-empty strings")
        evidence_by_id[attachment_id] = item

    checked = 0
    for event in history:
        event_manifest = event.get("manifest") if isinstance(event, dict) else None
        if not isinstance(event_manifest, dict):
            raise MonitoringExportError("History event has no observation manifest")
        indicators = event_manifest.get("indicators")
        if not isinstance(indicators, list):
            raise MonitoringExportError("History event indicator inventory is invalid")
        for indicator in indicators:
            if not isinstance(indicator, dict) or not isinstance(
                indicator.get("observations"), list
            ):
                raise MonitoringExportError("History event observation inventory is invalid")
            indicator_id = indicator.get("indicator_id")
            for observation in indicator["observations"]:
                if not isinstance(observation, dict):
                    raise MonitoringExportError("History contains an invalid observation")
                references: list[dict[str, Any]] = []
                reviewed = observation.get("reviewed_attachments", [])
                if not isinstance(reviewed, list):
                    raise MonitoringExportError("Reviewed attachment references must be a list")
                references.extend(reviewed)
                corrections = observation.get("correction_history", [])
                if not isinstance(corrections, list):
                    raise MonitoringExportError("Correction history must be a list")
                for correction in corrections:
                    if not isinstance(correction, dict):
                        raise MonitoringExportError("Correction history contains an invalid entry")
                    previous = correction.get("previous_reviewed_attachments", [])
                    if not isinstance(previous, list):
                        raise MonitoringExportError("Correction prior attachments must be a list")
                    references.extend(previous)

                seen: set[str] = set()
                for reference in references:
                    if not isinstance(reference, dict):
                        raise MonitoringExportError("Reviewed attachment reference is invalid")
                    attachment_id = reference.get("attachment_id")
                    if (
                        not isinstance(attachment_id, str)
                        or not attachment_id
                        or attachment_id in seen
                    ):
                        raise MonitoringExportError(
                            "Duplicate or invalid reviewed attachment reference"
                        )
                    seen.add(attachment_id)
                    evidence = evidence_by_id.get(attachment_id)
                    if evidence is None:
                        raise MonitoringExportError(
                            f"Reviewed attachment {attachment_id} is absent from the evidence manifest"
                        )
                    expected = {
                        "plan_id": event_manifest.get("plan_id"),
                        "indicator_id": indicator_id,
                        "observation_date": observation.get("date"),
                    }
                    for field, value in expected.items():
                        if evidence.get(field) != value:
                            raise MonitoringExportError(
                                f"Reviewed attachment {attachment_id} has mismatched {field}"
                            )
                    for field in ("filename", "media_type", "sha256"):
                        if reference.get(field) != evidence.get(field):
                            raise MonitoringExportError(
                                f"Reviewed attachment {attachment_id} has mismatched {field}"
                            )
                    if (
                        evidence.get("integrity_status") != "intact"
                        or evidence.get("metadata_integrity_status") != "intact"
                        or evidence.get("archive_status") != "included_checksum_verified"
                    ):
                        raise MonitoringExportError(
                            f"Reviewed attachment {attachment_id} is not intact in the exported package"
                        )
                    checked += 1
    return checked


def _assert_export_assessment_matches_manifest(
    manifest: dict[str, Any],
    assessment: dict[str, Any],
) -> dict[str, int]:
    """Reconcile the exported compiled assessment with its exact observation manifest."""
    source_indicators = manifest.get("indicators")
    assessed_indicators = assessment.get("indicators")
    if not isinstance(source_indicators, list) or not isinstance(assessed_indicators, list):
        raise MonitoringExportError("Assessment and manifest indicator inventories are required")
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
        raise MonitoringExportError("Assessment indicator inventory differs from the manifest")

    counts = {"verified": 0, "recorded_unverified": 0, "rejected": 0}
    for indicator_id, source in source_by_id.items():
        assessed = assessed_by_id[indicator_id]
        source_rows = source.get("observations")
        assessed_rows = assessed.get("observations")
        if not isinstance(source_rows, list) or not isinstance(assessed_rows, list):
            raise MonitoringExportError(f"Observation inventory is invalid for {indicator_id}")
        source_by_date = {row.get("date"): row for row in source_rows if isinstance(row, dict)}
        assessed_by_date = {row.get("date"): row for row in assessed_rows if isinstance(row, dict)}
        if (
            len(source_by_date) != len(source_rows)
            or len(assessed_by_date) != len(assessed_rows)
            or source_by_date.keys() != assessed_by_date.keys()
        ):
            raise MonitoringExportError(f"Assessment observation dates differ for {indicator_id}")
        for observation_date, source_row in source_by_date.items():
            assessed_row = assessed_by_date[observation_date]
            for field in (
                "value",
                "verification_status",
                "source_reference",
                "verification_method",
            ):
                if source_row.get(field) != assessed_row.get(field):
                    raise MonitoringExportError(
                        f"Assessment observation {indicator_id}/{observation_date} "
                        f"differs in {field}"
                    )
            status = assessed_row.get("verification_status")
            if status not in counts:
                raise MonitoringExportError("Assessment contains an unsupported observation status")
            counts[status] += 1

    summary = assessment.get("summary")
    if not isinstance(summary, dict):
        raise MonitoringExportError("Assessment summary is missing")
    expected = {
        "indicator_count": len(source_indicators),
        "output_indicator_count": sum(
            item.get("indicator_type") == "output" for item in source_indicators
        ),
        "outcome_indicator_count": sum(
            item.get("indicator_type") == "outcome" for item in source_indicators
        ),
        "verified_observation_count": counts["verified"],
        "rejected_observation_count": counts["rejected"],
    }
    for field, value in expected.items():
        if summary.get(field) != value:
            raise MonitoringExportError(
                f"Assessment summary {field} does not match the manifest inventory"
            )
    return counts


def verify_monitoring_audit_export(archive_path: str | Path) -> dict[str, Any]:
    """Verify package structure, SHA-256 inventory, plan history and attachment links."""
    path = Path(archive_path).expanduser()
    if not path.is_file():
        raise MonitoringExportError("Audit export file does not exist")
    if path.stat().st_size > MAX_PACKAGE_UNCOMPRESSED_BYTES:
        raise MonitoringExportError("Audit export exceeds the package size limit")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_PACKAGE_ENTRIES:
                raise MonitoringExportError("Audit export has an invalid entry count")
            names = [item.filename for item in infos]
            if len(names) != len(set(names)):
                raise MonitoringExportError("Audit export contains duplicate entry names")
            total_uncompressed = sum(item.file_size for item in infos)
            if total_uncompressed > MAX_PACKAGE_UNCOMPRESSED_BYTES:
                raise MonitoringExportError("Audit export exceeds the uncompressed size limit")
            for item in infos:
                mode = item.external_attr >> 16
                if (
                    not _safe_archive_name(item.filename)
                    or stat.S_ISLNK(mode)
                    or item.flag_bits & 0x1
                    or item.is_dir()
                ):
                    raise MonitoringExportError("Audit export contains an unsafe ZIP entry")
            entries = {item.filename: archive.read(item) for item in infos}
    except (zipfile.BadZipFile, OSError, RuntimeError, EOFError, KeyError, zlib.error) as error:
        raise MonitoringExportError(f"Unable to read audit export: {error}") from error

    missing = _REQUIRED_EXPORT_ENTRIES - set(entries)
    if missing:
        raise MonitoringExportError(
            "Audit export is missing required entries: " + ", ".join(sorted(missing))
        )
    try:
        checksum_lines = entries["SHA256SUMS.txt"].decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise MonitoringExportError("SHA256SUMS.txt is not valid UTF-8") from error
    listed_checksums: dict[str, str] = {}
    for line in checksum_lines:
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match is None:
            raise MonitoringExportError("SHA256SUMS.txt contains an invalid line")
        digest, name = match.groups()
        if not _safe_archive_name(name) or name == "SHA256SUMS.txt" or name in listed_checksums:
            raise MonitoringExportError("SHA256SUMS.txt contains an unsafe or duplicate path")
        listed_checksums[name] = digest
    expected_names = set(entries) - {"SHA256SUMS.txt"}
    if set(listed_checksums) != expected_names:
        raise MonitoringExportError(
            "SHA256SUMS.txt does not cover every package entry exactly once"
        )
    for name, expected_digest in listed_checksums.items():
        if hashlib.sha256(entries[name]).hexdigest() != expected_digest:
            raise MonitoringExportError(f"Package checksum mismatch: {name}")

    try:
        export_manifest = json.loads(entries["audit/export-manifest.json"])
        current_record = json.loads(entries["monitoring/current-record.json"])
        current_manifest = json.loads(entries["monitoring/manifest.json"])
        history = json.loads(entries["history/versions.json"])
        attachment_manifest = json.loads(entries["audit/attachment-manifest.json"])
        import_batch_export = json.loads(entries["audit/import-batches.json"])
        integrity_report = json.loads(entries["audit/integrity-report.json"])
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise MonitoringExportError(f"Audit export contains invalid JSON: {error}") from error
    if not all(
        isinstance(value, dict)
        for value in (export_manifest, current_record, current_manifest, integrity_report)
    ):
        raise MonitoringExportError("Audit export JSON entries must contain objects")
    plan_id = export_manifest.get("monitoring_plan_id")
    if (
        export_manifest.get("package_type") != "urban_heat_intelligence_monitoring_audit_export"
        or export_manifest.get("schema_version") != "1.2"
        or not isinstance(plan_id, str)
        or not plan_id
        or current_record.get("plan_id") != plan_id
        or current_manifest.get("plan_id") != plan_id
        or integrity_report.get("monitoring_plan_id") != plan_id
    ):
        raise MonitoringExportError("Audit export plan identifiers do not match")
    if export_manifest.get("record_version") != current_record.get("version"):
        raise MonitoringExportError("Export manifest version does not match current record")
    if export_manifest.get("record_hash") != current_record.get("record_hash"):
        raise MonitoringExportError("Export manifest record hash does not match current record")
    if (
        not isinstance(current_record.get("record_hash"), str)
        or re.fullmatch(r"[0-9a-f]{64}", current_record["record_hash"]) is None
        or not isinstance(current_record.get("version"), int)
        or isinstance(current_record.get("version"), bool)
        or current_record["version"] < 1
    ):
        raise MonitoringExportError("Export current record identity is invalid")
    if not isinstance(history, list):
        raise MonitoringExportError("Audit export version history must be a list")
    reviewed_attachment_references_checked = _assert_export_attachment_references(
        history,
        attachment_manifest,
    )
    snapshot_id = export_manifest.get("snapshot_id")
    snapshot_captured_at = export_manifest.get("snapshot_captured_at")
    try:
        snapshot_time = datetime.fromisoformat(str(snapshot_captured_at).replace("Z", "+00:00"))
    except ValueError as error:
        raise MonitoringExportError("Audit export snapshot timestamp is invalid") from error
    if snapshot_time.tzinfo is None or snapshot_time.utcoffset() is None:
        raise MonitoringExportError("Audit export snapshot timestamp must include a timezone")
    history_hashes = [
        event.get("event_hash") if isinstance(event, dict) else None for event in history
    ]
    try:
        reviewer_decisions = json.loads(entries["audit/reviewer-decisions.json"])
        alert_reviews = reviewer_decisions["latest_alert_review_dispositions"]
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise MonitoringExportError("Audit export alert-review snapshot is invalid") from error
    if not isinstance(alert_reviews, list):
        raise MonitoringExportError("Audit export alert-review snapshot must be a list")
    if (
        not isinstance(reviewer_decisions, dict)
        or reviewer_decisions.get("monitoring_plan_id") != plan_id
    ):
        raise MonitoringExportError("Audit export reviewer decisions are outside the plan scope")
    if (
        not isinstance(import_batch_export, dict)
        or import_batch_export.get("monitoring_plan_id") != plan_id
        or not isinstance(import_batch_export.get("batches"), list)
    ):
        raise MonitoringExportError("Audit export import-batch snapshot is invalid")
    import_batches = import_batch_export["batches"]
    batch_ids: set[str] = set()
    for batch in import_batches:
        if not isinstance(batch, dict):
            raise MonitoringExportError("Audit export contains an invalid import batch")
        batch_id = batch.get("batch_id")
        preview = batch.get("preview")
        digest = batch.get("csv_sha256")
        if (
            not isinstance(batch_id, str)
            or not batch_id
            or batch_id in batch_ids
            or batch.get("plan_id") != plan_id
            or not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or not isinstance(preview, dict)
            or preview.get("record_type") != "monitoring_csv_import_preview"
            or preview.get("plan_id") != plan_id
            or preview.get("csv_sha256") != digest
            or batch.get("status")
            not in {"ready_for_review", "expired", "superseded", "cancelled", "committed"}
            or not isinstance(batch.get("created_at"), str)
            or not batch["created_at"]
            or not isinstance(batch.get("expires_at"), str)
            or not batch["expires_at"]
        ):
            raise MonitoringExportError("Audit export import-batch provenance is inconsistent")
        try:
            created_at = datetime.fromisoformat(batch["created_at"].replace("Z", "+00:00"))
            expires_at = datetime.fromisoformat(batch["expires_at"].replace("Z", "+00:00"))
            if (
                created_at.tzinfo is None
                or created_at.utcoffset() is None
                or expires_at.tzinfo is None
                or expires_at.utcoffset() is None
            ):
                raise ValueError("lifecycle timestamps must include a timezone")
            if expires_at <= created_at and batch["status"] != "expired":
                raise ValueError("expiry must follow creation unless the batch is expired")
        except ValueError as error:
            raise MonitoringExportError("Import batch lifecycle timestamps are invalid") from error
        batch_ids.add(batch_id)
        if batch["status"] in {"ready_for_review", "expired", "superseded", "cancelled"}:
            if batch["status"] == "cancelled":
                try:
                    cancelled_at = datetime.fromisoformat(
                        batch["cancelled_at"].replace("Z", "+00:00")
                    )
                except (AttributeError, ValueError) as error:
                    raise MonitoringExportError(
                        "Cancelled import batch timestamp is invalid"
                    ) from error
                if (
                    not isinstance(batch.get("cancelled_by"), str)
                    or not batch["cancelled_by"].strip()
                    or not isinstance(batch.get("cancellation_reason"), str)
                    or not batch["cancellation_reason"].strip()
                    or cancelled_at < created_at
                    or cancelled_at >= expires_at
                    or cancelled_at > snapshot_time
                ):
                    raise MonitoringExportError("Cancelled import batch metadata is inconsistent")
            elif any(
                batch.get(field) is not None
                for field in ("cancelled_at", "cancelled_by", "cancellation_reason")
            ):
                raise MonitoringExportError(
                    "Uncancelled import batch contains cancellation metadata"
                )
            if batch["status"] == "expired" and expires_at > snapshot_time:
                raise MonitoringExportError("Import batch expiry state is inconsistent")
            if batch["status"] == "ready_for_review" and (
                expires_at <= snapshot_time
                or preview.get("plan_version") != current_record.get("version")
            ):
                raise MonitoringExportError("Pending import batch state is inconsistent")
            if batch["status"] == "superseded" and (
                expires_at <= snapshot_time
                or preview.get("plan_version") == current_record.get("version")
            ):
                raise MonitoringExportError("Superseded import batch state is inconsistent")
            has_commit_metadata = any(
                batch.get(field) is not None
                for field in ("committed_at", "committed_by", "commit_note")
            )
            if has_commit_metadata or preview.get("status") != "ready_for_review":
                raise MonitoringExportError("Pending import batch contains commit metadata")
        else:
            if (
                not all(
                    isinstance(batch.get(field), str) and batch[field].strip()
                    for field in ("committed_at", "committed_by", "commit_note")
                )
                or preview.get("status") != "ready_for_review"
            ):
                raise MonitoringExportError("Committed import batch metadata is incomplete")
            try:
                committed_at = datetime.fromisoformat(batch["committed_at"].replace("Z", "+00:00"))
                if committed_at >= expires_at:
                    raise ValueError("batch committed after expiry")
            except ValueError as error:
                raise MonitoringExportError(
                    "Committed import batch timestamp is invalid or after expiry"
                ) from error
            receipt = preview.get("commit_receipt")
            selected_numbers = (
                receipt.get("selected_row_numbers") if isinstance(receipt, dict) else None
            )
            preview_rows = preview.get("rows")
            if (
                not isinstance(receipt, dict)
                or not isinstance(preview.get("plan_version"), int)
                or isinstance(preview.get("plan_version"), bool)
                or receipt.get("committed_version") != preview["plan_version"] + 1
                or not isinstance(receipt.get("committed_record_hash"), str)
                or re.fullmatch(r"[0-9a-f]{64}", receipt["committed_record_hash"]) is None
                or not isinstance(selected_numbers, list)
                or not selected_numbers
                or any(
                    not isinstance(number, int) or isinstance(number, bool)
                    for number in selected_numbers
                )
                or len(set(selected_numbers)) != len(selected_numbers)
                or receipt.get("imported_observation_count") != len(selected_numbers)
                or not isinstance(preview_rows, list)
            ):
                raise MonitoringExportError("Committed import batch receipt is invalid")
            valid_rows = {
                row.get("row_number"): row
                for row in preview_rows
                if isinstance(row, dict) and row.get("status") == "valid"
            }
            if any(number not in valid_rows for number in selected_numbers):
                raise MonitoringExportError(
                    "Import receipt selects rows absent from the saved preview"
                )
            committed_event = next(
                (
                    event
                    for event in history
                    if isinstance(event, dict)
                    and event.get("version") == receipt["committed_version"]
                ),
                None,
            )
            if (
                committed_event is None
                or committed_event.get("action") != "updated"
                or committed_event.get("event_hash") != receipt["committed_record_hash"]
                or committed_event.get("recorded_at") != batch["committed_at"]
            ):
                raise MonitoringExportError("Committed import receipt does not match plan history")
            committed_manifest = committed_event.get("manifest")
            if not isinstance(committed_manifest, dict):
                raise MonitoringExportError("Committed import history manifest is invalid")
            committed_indicators = {
                item.get("indicator_id"): item
                for item in committed_manifest.get("indicators", [])
                if isinstance(item, dict)
            }
            for row_number in selected_numbers:
                source_row = valid_rows[row_number]
                indicator = committed_indicators.get(source_row.get("indicator_id"))
                observations = indicator.get("observations", []) if indicator else []
                expected_method = (
                    f"CSV import {batch_id} (SHA-256 {digest}); "
                    f"{source_row.get('verification_method')}"
                )
                expected_note_prefix = (
                    f"CSV row {row_number} approved by {batch['committed_by']}: "
                    f"{batch['commit_note']}."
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
                    raise MonitoringExportError(
                        "Committed import rows do not reconcile with the recorded plan version"
                    )

    indicator_ids = {
        item.get("indicator_id")
        for item in current_manifest.get("indicators", [])
        if isinstance(item, dict)
    }
    alert_ids: set[str] = set()
    review_ids: set[int] = set()
    for review in alert_reviews:
        if (
            not isinstance(review, dict)
            or review.get("plan_id") != plan_id
            or not isinstance(review.get("review_id"), int)
            or isinstance(review.get("review_id"), bool)
            or review["review_id"] < 1
            or review["review_id"] in review_ids
            or not isinstance(review.get("alert_id"), str)
            or not review["alert_id"]
            or review["alert_id"] in alert_ids
            or review.get("indicator_id") not in indicator_ids
            or review.get("disposition") not in {"reviewed", "action_required", "not_applicable"}
            or not isinstance(review.get("reviewer"), str)
            or not review["reviewer"].strip()
            or not isinstance(review.get("notes"), str)
            or not review["notes"].strip()
            or not isinstance(review.get("reviewed_at"), str)
        ):
            raise MonitoringExportError("Audit export alert-review snapshot is inconsistent")
        try:
            reviewed_at = datetime.fromisoformat(review["reviewed_at"].replace("Z", "+00:00"))
        except ValueError as error:
            raise MonitoringExportError("Audit export alert-review timestamp is invalid") from error
        if reviewed_at.tzinfo is None or reviewed_at.utcoffset() is None:
            raise MonitoringExportError(
                "Audit export alert-review timestamp must include a timezone"
            )
        alert_ids.add(review["alert_id"])
        review_ids.add(review["review_id"])

    snapshot_payload = {
        "plan_id": plan_id,
        "version": current_record.get("version"),
        "record_hash": current_record.get("record_hash"),
        "history_hashes": history_hashes,
        "alert_reviews": alert_reviews,
        "import_batches": import_batches,
    }
    expected_snapshot_id = hashlib.sha256(
        json.dumps(
            snapshot_payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    if (
        not isinstance(snapshot_id, str)
        or snapshot_id != expected_snapshot_id
        or not isinstance(snapshot_captured_at, str)
        or not snapshot_captured_at
    ):
        raise MonitoringExportError("Export snapshot identity is missing or inconsistent")
    declared_checksums = export_manifest.get("checksums_sha256")
    declared_names = expected_names - {"audit/export-manifest.json"}
    if (
        not isinstance(declared_checksums, dict)
        or set(declared_checksums) != declared_names
        or export_manifest.get("entry_count_excluding_export_manifest_and_checksums")
        != len(declared_names)
    ):
        raise MonitoringExportError("Export manifest checksum inventory is incomplete")
    if any(declared_checksums[name] != listed_checksums[name] for name in declared_names):
        raise MonitoringExportError(
            "Export manifest checksum inventory does not match SHA256SUMS.txt"
        )

    if (
        not isinstance(history, list)
        or not isinstance(attachment_manifest, list)
        or any(not isinstance(item, dict) for item in attachment_manifest)
    ):
        raise MonitoringExportError("Audit export history or attachment manifest is invalid")
    evidence_identity_fields = (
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
    evidence_identity_rows = []
    for item in attachment_manifest:
        if any(field not in item for field in evidence_identity_fields):
            raise MonitoringExportError(
                "Attachment manifest lacks evidence snapshot identity fields"
            )
        event_hashes = item["metadata_event_hashes"]
        if (
            not isinstance(event_hashes, list)
            or item["metadata_event_count"] != len(event_hashes)
            or any(
                not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None
                for value in event_hashes
            )
        ):
            raise MonitoringExportError("Attachment metadata event inventory is invalid")
        evidence_identity_rows.append({field: item[field] for field in evidence_identity_fields})
    expected_evidence_snapshot_id = hashlib.sha256(
        json.dumps(
            {"plan_id": plan_id, "attachments": evidence_identity_rows},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    evidence_snapshot_id = export_manifest.get("evidence_snapshot_id")
    evidence_snapshot_captured_at = export_manifest.get("evidence_snapshot_captured_at")
    report_snapshot_id = export_manifest.get("report_snapshot_id")
    expected_report_snapshot_id = hashlib.sha256(
        json.dumps(
            {
                "plan_snapshot_id": snapshot_id,
                "evidence_snapshot_id": expected_evidence_snapshot_id,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    try:
        evidence_capture_time = datetime.fromisoformat(
            str(evidence_snapshot_captured_at).replace("Z", "+00:00")
        )
    except ValueError as error:
        raise MonitoringExportError("Evidence snapshot timestamp is invalid") from error
    if (
        evidence_capture_time.tzinfo is None
        or evidence_capture_time.utcoffset() is None
        or evidence_snapshot_id != expected_evidence_snapshot_id
        or report_snapshot_id != expected_report_snapshot_id
        or integrity_report.get("generated_at") != evidence_snapshot_captured_at
    ):
        raise MonitoringExportError(
            "Export evidence or combined report snapshot identity is inconsistent"
        )
    if (
        export_manifest.get("attachment_count") != len(attachment_manifest)
        or export_manifest.get("import_batch_count") != len(import_batches)
        or not isinstance(current_record.get("version"), int)
        or not isinstance(current_record.get("record_hash"), str)
    ):
        raise MonitoringExportError("Audit export record or attachment counts are inconsistent")

    # The integrity report is a second representation of the same frozen
    # attachment inventory. Verify its identity and independently recompute
    # the summary counters rather than trusting ZIP checksums alone.
    if (
        integrity_report.get("report_type") != "monitoring_plan_evidence_integrity"
        or integrity_report.get("plan_snapshot_id") != snapshot_id
        or integrity_report.get("evidence_snapshot_id") != evidence_snapshot_id
        or integrity_report.get("report_snapshot_id") != report_snapshot_id
        or integrity_report.get("attachment_checks") != attachment_manifest
    ):
        raise MonitoringExportError(
            "Integrity report identity or attachment inventory does not match the export"
        )
    integrity_counts = integrity_report.get("attachment_integrity")
    if not isinstance(integrity_counts, dict):
        raise MonitoringExportError("Integrity report attachment counts are missing")
    expected_integrity_counts = {
        "attachments": len(attachment_manifest),
        "intact": sum(item.get("integrity_status") == "intact" for item in attachment_manifest),
        "missing_objects": sum(
            item.get("integrity_status") == "missing_object" for item in attachment_manifest
        ),
        "checksum_failures": sum(
            item.get("integrity_status") == "checksum_mismatch" for item in attachment_manifest
        ),
        "unsupported_types": sum(
            item.get("integrity_status") == "unsupported_type" for item in attachment_manifest
        ),
        "orphan_attachments": sum(
            not item.get("observation_reference_exists") for item in attachment_manifest
        ),
        "missing_metadata_events": sum(
            item.get("metadata_integrity_status") == "missing_event" for item in attachment_manifest
        ),
        "metadata_chain_failures": sum(
            item.get("metadata_integrity_status") == "invalid_event" for item in attachment_manifest
        ),
        "metadata_mismatches": sum(
            item.get("metadata_integrity_status") == "metadata_mismatch"
            for item in attachment_manifest
        ),
        "unreadable_objects": sum(
            item.get("integrity_status") == "unreadable_object" for item in attachment_manifest
        ),
        "oversized_objects": sum(
            item.get("integrity_status") == "oversized_object" for item in attachment_manifest
        ),
        "capture_limit_exceeded": sum(
            item.get("integrity_status") == "capture_limit_exceeded" for item in attachment_manifest
        ),
        "omitted_from_export": sum(
            item.get("archive_status") != "included_checksum_verified"
            for item in attachment_manifest
        ),
    }
    if any(integrity_counts.get(key) != value for key, value in expected_integrity_counts.items()):
        raise MonitoringExportError("Integrity report attachment counts do not reconcile")
    coverage = integrity_report.get("observation_coverage")
    if not isinstance(coverage, dict):
        raise MonitoringExportError("Integrity report observation coverage is missing")
    observations = [
        (indicator, observation)
        for indicator in current_manifest.get("indicators", [])
        if isinstance(indicator, dict)
        for observation in indicator.get("observations", [])
        if isinstance(observation, dict)
    ]
    attached_refs = {
        (item.get("indicator_id"), item.get("observation_date"))
        for item in attachment_manifest
        if item.get("observation_reference_exists")
    }
    expected_coverage = {
        "observations": len(observations),
        "observations_without_attachments": sum(
            (indicator.get("indicator_id"), observation.get("date")) not in attached_refs
            for indicator, observation in observations
        ),
        "observations_awaiting_measurement_review": sum(
            observation.get("verification_status") == "recorded_unverified"
            for _, observation in observations
        ),
        "verified_observations": sum(
            observation.get("verification_status") == "verified" for _, observation in observations
        ),
        "rejected_observations": sum(
            observation.get("verification_status") == "rejected" for _, observation in observations
        ),
    }
    if any(coverage.get(key) != value for key, value in expected_coverage.items()):
        raise MonitoringExportError("Integrity report observation coverage does not reconcile")
    included_paths: set[str] = set()
    for attachment in attachment_manifest:
        archive_status = attachment.get("archive_status")
        if not isinstance(archive_status, str) or archive_status not in {
            "included_checksum_verified",
            "omitted_integrity_error",
            "not_exported",
        }:
            raise MonitoringExportError("Attachment manifest contains an unknown export status")
        archive_name = attachment.get("archive_path")
        if attachment.get("archive_status") == "included_checksum_verified":
            if (
                not isinstance(archive_name, str)
                or not archive_name.startswith("attachments/")
                or archive_name not in entries
                or archive_name in included_paths
                or attachment.get("integrity_status") != "intact"
                or attachment.get("metadata_integrity_status") != "intact"
                or attachment.get("captured_content_sha256") != attachment.get("sha256")
            ):
                raise MonitoringExportError("Attachment manifest contains an invalid archive path")
            if hashlib.sha256(entries[archive_name]).hexdigest() != attachment.get("sha256"):
                raise MonitoringExportError(
                    "Included attachment checksum does not match its manifest"
                )
            included_paths.add(archive_name)
        elif archive_name is not None:
            raise MonitoringExportError("Omitted attachment unexpectedly has an archive path")
    archived_attachments = {name for name in entries if name.startswith("attachments/")}
    if archived_attachments != included_paths:
        raise MonitoringExportError(
            "Archive attachment entries do not match the attachment manifest"
        )
    if export_manifest.get("attachments_included") != len(included_paths) or export_manifest.get(
        "attachments_omitted"
    ) != len(attachment_manifest) - len(included_paths):
        raise MonitoringExportError("Export manifest attachment counts do not match the archive")

    history_verified = _verify_exported_history(
        plan_id,
        history,
        current_record,
        current_manifest,
    )
    verification_counts = _assert_export_assessment_matches_manifest(
        current_manifest,
        current_record.get("assessment", {}),
    )
    if export_manifest.get("history_chain_verified") is not history_verified:
        history_verified = False
    return {
        "report_type": "monitoring_audit_export_verification",
        "status": "verified" if history_verified else "review_required",
        "package_checksums_verified": True,
        "plan_history_chain_verified": history_verified,
        "monitoring_plan_id": plan_id,
        "record_version": current_record["version"],
        "snapshot_id": snapshot_id,
        "import_batches_checked": len(import_batches),
        "alert_reviews_checked": len(alert_reviews),
        "evidence_snapshot_id": evidence_snapshot_id,
        "report_snapshot_id": report_snapshot_id,
        "observation_counts": verification_counts,
        "reviewed_attachment_references_checked": reviewed_attachment_references_checked,
        "entries_checked": len(expected_names),
        "attachments_included": len(included_paths),
        "attachments_omitted": len(attachment_manifest) - len(included_paths),
        "limitations": [
            (
                "Package checksums detect changes relative to the included checksum inventory; "
                "they do not authenticate the package creator."
            ),
            (
                "Plan event hashes are verified from the exported event data but are "
                "not externally anchored."
            ),
            "Reviewer and uploader identities remain operator-entered and unauthenticated.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify the checksums and monitoring history in a portable audit ZIP.",
    )
    parser.add_argument("archive", type=Path, help="Monitoring audit ZIP package")
    parser.add_argument("--output", type=Path, help="Optional JSON verification report")
    args = parser.parse_args(argv)
    try:
        report = verify_monitoring_audit_export(args.archive)
        rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        if args.output is not None:
            if args.output.exists():
                raise MonitoringExportError("Output report already exists")
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except (OSError, ValueError) as error:
        sys.stderr.write(f"Audit export verification failed: {error}\n")
        return 1
    return 0 if report["status"] == "verified" else 2
