"""Coordinated backup and verification for monitoring and evidence stores."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from heatadapt.monitoring_evidence import (
    MonitoringEvidenceError,
    _sha256_file,
    create_evidence_backup,
    restore_evidence_backup_to_staging,
    verify_evidence_backup,
)
from heatadapt.monitoring_store import DEFAULT_DATABASE_PATH, _canonical, _hash_event

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class CoordinatedBackupError(ValueError):
    """Invalid or incomplete coordinated recovery package."""


def _monitoring_path(value: str | Path | None) -> Path:
    if value is not None:
        return Path(value).expanduser().resolve()
    configured = os.getenv("HEATADAPT_MONITORING_DB")
    return (
        Path(configured).expanduser().resolve() if configured else DEFAULT_DATABASE_PATH.resolve()
    )


def _inventory(root: Path) -> list[dict[str, Any]]:
    entries = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise CoordinatedBackupError("Backup package must not contain symbolic links")
        if path.is_file() and path.name != "COORDINATED-BACKUP.json":
            digest, size = _sha256_file(path)
            entries.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "sha256": digest,
                    "byte_size": size,
                }
            )
    return entries


def _monitoring_snapshot_inventory(
    database_path: str | Path,
    captured_at: str,
) -> list[dict[str, Any]]:
    """Recreate monitoring-store snapshot IDs from a frozen database and capture time."""
    try:
        captured_time = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
    except ValueError as error:
        raise CoordinatedBackupError("Snapshot capture timestamp is invalid") from error
    if captured_time.tzinfo is None or captured_time.utcoffset() is None:
        raise CoordinatedBackupError("Snapshot capture timestamp must include a timezone")
    path = Path(database_path).expanduser().resolve()
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        records = connection.execute(
            "SELECT plan_id, current_version, current_hash FROM monitoring_records ORDER BY plan_id"
        ).fetchall()
        snapshots: list[dict[str, Any]] = []
        for record in records:
            plan_id = record["plan_id"]
            events = connection.execute(
                "SELECT event_hash FROM monitoring_events WHERE plan_id = ? ORDER BY version",
                (plan_id,),
            ).fetchall()
            alert_rows = connection.execute(
                """SELECT review_id, alert_id, plan_id, indicator_id, disposition,
                          reviewer, notes, reviewed_at
                   FROM monitoring_alert_reviews AS current
                   WHERE plan_id = ? AND review_id = (
                       SELECT MAX(previous.review_id)
                       FROM monitoring_alert_reviews AS previous
                       WHERE previous.alert_id = current.alert_id
                   )
                   ORDER BY reviewed_at DESC""",
                (plan_id,),
            ).fetchall()
            import_rows = connection.execute(
                """SELECT batches.batch_id, batches.plan_id, batches.csv_sha256,
                          batches.preview_json, batches.status, batches.created_at,
                          batches.expires_at, batches.committed_at, batches.committed_by,
                          batches.commit_note, batches.cancelled_at, batches.cancelled_by,
                          batches.cancellation_reason, records.current_version AS plan_version
                   FROM monitoring_import_batches AS batches
                   LEFT JOIN monitoring_records AS records ON records.plan_id = batches.plan_id
                   WHERE batches.plan_id = ? ORDER BY batches.created_at, batches.batch_id""",
                (plan_id,),
            ).fetchall()
            batches = []
            for item in import_rows:
                preview = json.loads(item["preview_json"])
                status = (
                    "cancelled"
                    if item["cancelled_at"] is not None
                    else "expired"
                    if item["status"] == "ready_for_review"
                    and datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00"))
                    <= captured_time
                    else "superseded"
                    if item["status"] == "ready_for_review"
                    and item["plan_version"] != preview.get("plan_version")
                    else item["status"]
                )
                batches.append(
                    {
                        "batch_id": item["batch_id"],
                        "plan_id": item["plan_id"],
                        "csv_sha256": item["csv_sha256"],
                        "preview": preview,
                        "status": status,
                        "created_at": item["created_at"],
                        "expires_at": item["expires_at"],
                        "committed_at": item["committed_at"],
                        "committed_by": item["committed_by"],
                        "commit_note": item["commit_note"],
                        "cancelled_at": item["cancelled_at"],
                        "cancelled_by": item["cancelled_by"],
                        "cancellation_reason": item["cancellation_reason"],
                    }
                )
            payload = {
                "plan_id": plan_id,
                "version": record["current_version"],
                "record_hash": record["current_hash"],
                "history_hashes": [item["event_hash"] for item in events],
                "alert_reviews": [dict(item) for item in alert_rows],
                "import_batches": batches,
            }
            digest = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
            snapshots.append(
                {
                    "plan_id": plan_id,
                    "captured_at": captured_at,
                    "snapshot_id": digest,
                    "version": record["current_version"],
                    "record_hash": record["current_hash"],
                }
            )
        return snapshots
    except (KeyError, TypeError, ValueError, json.JSONDecodeError, sqlite3.Error) as error:
        raise CoordinatedBackupError(
            f"Could not recreate monitoring snapshot inventory: {error}"
        ) from error
    finally:
        connection.close()


def verify_monitoring_database_history(database_path: str | Path) -> dict[str, Any]:
    """Verify every monitoring record, append-only event chain and alert review reference."""
    path = Path(database_path).expanduser().resolve()
    if not path.is_file():
        raise CoordinatedBackupError("Monitoring database is missing")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    connection.row_factory = sqlite3.Row
    failures: list[dict[str, str]] = []
    try:
        integrity_row = connection.execute("PRAGMA integrity_check").fetchone()
        integrity = str(integrity_row[0]) if integrity_row else "no_result"
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        required = {
            "monitoring_records": {
                "plan_id",
                "current_version",
                "current_hash",
                "manifest_json",
                "assessment_json",
            },
            "monitoring_events": {
                "plan_id",
                "version",
                "action",
                "manifest_json",
                "assessment_json",
                "previous_hash",
                "event_hash",
                "recorded_at",
            },
            "monitoring_alert_reviews": {
                "review_id",
                "alert_id",
                "plan_id",
                "indicator_id",
                "disposition",
                "reviewer",
                "notes",
                "reviewed_at",
            },
            "monitoring_import_batches": {
                "batch_id",
                "plan_id",
                "csv_sha256",
                "preview_json",
                "status",
                "created_at",
                "expires_at",
                "committed_at",
                "committed_by",
                "commit_note",
                "cancelled_at",
                "cancelled_by",
                "cancellation_reason",
            },
        }
        schema_errors: list[str] = []
        for table, columns in required.items():
            if table not in tables:
                schema_errors.append(f"missing_table:{table}")
                continue
            actual_columns = {
                row["name"] for row in connection.execute(f"PRAGMA table_info({table})")
            }
            missing_columns = sorted(columns - actual_columns)
            if missing_columns:
                schema_errors.append(f"missing_columns:{table}:{','.join(missing_columns)}")
        if integrity != "ok":
            failures.append({"type": "sqlite_integrity", "detail": integrity})
        if schema_errors:
            failures.extend({"type": "schema", "detail": item} for item in schema_errors)
            return {
                "status": "hold",
                "sqlite_integrity_check": integrity,
                "plans_checked": 0,
                "events_checked": 0,
                "alert_reviews_checked": 0,
                "import_batches_checked": 0,
                "failures": failures,
                "tables": sorted(tables),
            }

        records = connection.execute(
            "SELECT plan_id, current_version, current_hash, manifest_json, assessment_json "
            "FROM monitoring_records ORDER BY plan_id"
        ).fetchall()
        events = connection.execute(
            "SELECT plan_id, version, action, manifest_json, assessment_json, "
            "previous_hash, event_hash, recorded_at FROM monitoring_events "
            "ORDER BY plan_id, version"
        ).fetchall()
        events_by_plan: dict[str, list[sqlite3.Row]] = {}
        for event in events:
            events_by_plan.setdefault(str(event["plan_id"]), []).append(event)
        for plan_events in events_by_plan.values():
            failures.extend(_correction_history_errors(plan_events))
            failures.extend(_review_decision_history_errors(plan_events))
        record_ids = {str(record["plan_id"]) for record in records}
        record_versions = {
            str(record["plan_id"]): int(record["current_version"]) for record in records
        }
        event_ids = set(events_by_plan)
        for orphan_id in sorted(event_ids - record_ids):
            failures.append({"type": "orphan_events", "detail": orphan_id})

        valid_plan_indicators: dict[str, set[str]] = {}
        for record in records:
            plan_id = str(record["plan_id"])
            plan_events = events_by_plan.get(plan_id, [])
            if not plan_events:
                failures.append({"type": "missing_event_history", "detail": plan_id})
                continue
            previous_hash = ""
            chain_valid = True
            for expected_version, event in enumerate(plan_events, start=1):
                version = event["version"]
                if version != expected_version:
                    failures.append(
                        {
                            "type": "event_sequence",
                            "detail": f"{plan_id}:expected={expected_version}:actual={version}",
                        }
                    )
                    chain_valid = False
                    break
                if event["previous_hash"] != previous_hash:
                    failures.append({"type": "previous_hash", "detail": f"{plan_id}:v{version}"})
                    chain_valid = False
                    break
                if event["action"] not in {"created", "updated"}:
                    failures.append({"type": "event_action", "detail": f"{plan_id}:v{version}"})
                    chain_valid = False
                    break
                try:
                    manifest = json.loads(event["manifest_json"])
                    assessment = json.loads(event["assessment_json"])
                    if not isinstance(manifest, dict) or not isinstance(assessment, dict):
                        raise ValueError("event payloads must be JSON objects")
                    expected_hash = _hash_event(
                        plan_id,
                        expected_version,
                        str(event["action"]),
                        str(event["manifest_json"]),
                        str(event["assessment_json"]),
                        previous_hash,
                        str(event["recorded_at"]),
                    )
                except (TypeError, ValueError, json.JSONDecodeError) as error:
                    failures.append(
                        {
                            "type": "event_payload",
                            "detail": f"{plan_id}:v{version}:{error}",
                        }
                    )
                    chain_valid = False
                    break
                if expected_hash != event["event_hash"]:
                    failures.append({"type": "event_hash", "detail": f"{plan_id}:v{version}"})
                    chain_valid = False
                    break
                if expected_version == 1 and event["action"] != "created":
                    failures.append({"type": "initial_event_action", "detail": plan_id})
                    chain_valid = False
                    break
                if expected_version > 1 and event["action"] != "updated":
                    failures.append(
                        {"type": "subsequent_event_action", "detail": f"{plan_id}:v{version}"}
                    )
                    chain_valid = False
                    break
                previous_hash = expected_hash
            if not chain_valid:
                continue
            latest = plan_events[-1]
            if (
                record["current_version"] != latest["version"]
                or record["current_hash"] != previous_hash
                or record["manifest_json"] != latest["manifest_json"]
                or record["assessment_json"] != latest["assessment_json"]
            ):
                failures.append({"type": "current_record_mismatch", "detail": plan_id})
                continue
            try:
                current_manifest = json.loads(record["manifest_json"])
                indicators = current_manifest.get("indicators", [])
                if not isinstance(indicators, list):
                    raise ValueError("indicators must be a list")
                valid_plan_indicators[plan_id] = set()
                for indicator in indicators:
                    if not isinstance(indicator, dict) or not isinstance(
                        indicator.get("indicator_id"), str
                    ):
                        raise ValueError("indicator identity is invalid")
                    indicator_id = indicator["indicator_id"]
                    valid_plan_indicators[plan_id].add(indicator_id)
                    observations = indicator.get("observations", [])
                    if not isinstance(observations, list):
                        raise ValueError(f"{indicator_id}: observations must be an array")
                    for observation in observations:
                        if not isinstance(observation, dict):
                            raise ValueError(f"{indicator_id}: observation must be an object")
                        status = observation.get("verification_status")
                        reviewed_by = observation.get("reviewed_by")
                        reviewed_at = observation.get("reviewed_at")
                        review_notes = observation.get("review_notes")
                        checklist = observation.get("review_checklist")
                        corrections = observation.get("correction_history", [])
                        reviewed_attachments = observation.get("reviewed_attachments", [])
                        if not isinstance(corrections, list) or not isinstance(
                            reviewed_attachments, list
                        ):
                            raise ValueError(
                                f"{indicator_id}: review audit collections are invalid"
                            )
                        attachment_ids: set[str] = set()
                        for attachment_index, attachment in enumerate(reviewed_attachments):
                            if not isinstance(attachment, dict):
                                raise ValueError(
                                    f"{indicator_id}: reviewed attachment must be an object"
                                )
                            attachment_id = attachment.get("attachment_id")
                            filename = attachment.get("filename")
                            media_type = attachment.get("media_type")
                            digest = attachment.get("sha256")
                            checked_at = attachment.get("checksum_verified_at")
                            if (
                                not isinstance(attachment_id, str)
                                or not attachment_id.strip()
                                or attachment_id in attachment_ids
                                or not isinstance(filename, str)
                                or not filename.strip()
                                or not isinstance(media_type, str)
                                or not media_type.strip()
                                or not isinstance(digest, str)
                                or len(digest) != 64
                                or any(character not in "0123456789abcdef" for character in digest)
                                or not isinstance(checked_at, str)
                                or not checked_at.strip()
                            ):
                                raise ValueError(
                                    f"{indicator_id}:{observation.get('date')}: reviewed "
                                    f"attachment {attachment_index} has invalid identity or checksum metadata"
                                )
                            attachment_ids.add(attachment_id)
                            if (
                                attachment.get("plan_id", plan_id) != plan_id
                                or attachment.get("indicator_id", indicator_id) != indicator_id
                                or attachment.get("observation_date", observation.get("date"))
                                != observation.get("date")
                            ):
                                raise ValueError(
                                    f"{indicator_id}:{observation.get('date')}: reviewed "
                                    "attachment reference points to a different observation"
                                )
                        has_review = any(
                            value is not None
                            for value in (reviewed_by, reviewed_at, review_notes, checklist)
                        ) or bool(reviewed_attachments)
                        correction_review_valid = bool(corrections) and (
                            isinstance(corrections[-1], dict)
                            and reviewed_by == corrections[-1].get("corrected_by")
                            and reviewed_at == corrections[-1].get("corrected_at")
                            and isinstance(review_notes, str)
                            and review_notes.startswith(
                                "Corrected; new evidence requires independent review."
                            )
                            and checklist == corrections[-1].get("review_checklist")
                        )
                        if (
                            status == "recorded_unverified"
                            and has_review
                            and not correction_review_valid
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation.get('date')}: unverified observation "
                                "contains review metadata without a matching correction"
                            )
                        if (
                            status == "recorded_unverified"
                            and corrections
                            and not correction_review_valid
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation.get('date')}: correction metadata is inconsistent"
                            )
                        if status in {"verified", "rejected"} and not all(
                            isinstance(value, str) and value.strip()
                            for value in (reviewed_by, reviewed_at, review_notes)
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation.get('date')}: reviewed observation "
                                "is missing reviewer metadata"
                            )
                        if checklist is not None and (
                            not isinstance(checklist, dict)
                            or set(checklist)
                            != {
                                "source_material_examined",
                                "site_and_date_match",
                                "indicator_and_unit_match",
                                "method_matches_indicator",
                                "transcription_reconciled",
                            }
                            or any(type(value) is not bool for value in checklist.values())
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation.get('date')}: review checklist is invalid"
                            )
                        previous_correction_date = ""
                        previous_corrected_value: float | None = None
                        previous_corrected_source: str | None = None
                        previous_corrected_method: str | None = None
                        for correction_index, correction in enumerate(corrections):
                            if not isinstance(correction, dict):
                                raise ValueError("correction history entry must be an object")
                            corrected_at = correction.get("corrected_at")
                            corrected_by = correction.get("corrected_by")
                            reason = correction.get("reason")
                            corrected_value = correction.get("corrected_value")
                            corrected_source = correction.get("corrected_source_reference")
                            corrected_method = correction.get("corrected_method")
                            if (
                                not isinstance(corrected_at, str)
                                or not corrected_at.strip()
                                or not isinstance(corrected_by, str)
                                or not corrected_by.strip()
                                or not isinstance(reason, str)
                                or not reason.strip()
                                or not isinstance(corrected_value, (int, float))
                                or isinstance(corrected_value, bool)
                                or not math.isfinite(float(corrected_value))
                                or not isinstance(corrected_source, str)
                                or not corrected_source.strip()
                                or not isinstance(corrected_method, str)
                                or not corrected_method.strip()
                                or corrected_at < previous_correction_date
                            ):
                                raise ValueError(
                                    f"{indicator_id}:{observation.get('date')}: "
                                    f"correction entry {correction_index} has invalid fields/order"
                                )
                            if previous_corrected_value is not None and (
                                correction.get("previous_value") != previous_corrected_value
                                or correction.get("previous_source_reference")
                                != previous_corrected_source
                                or correction.get("previous_verification_method")
                                != previous_corrected_method
                            ):
                                raise ValueError(
                                    f"{indicator_id}:{observation.get('date')}: correction chain is discontinuous"
                                )
                            previous_correction_date = corrected_at
                            previous_corrected_value = float(corrected_value)
                            previous_corrected_source = corrected_source
                            previous_corrected_method = corrected_method
                        if corrections and (
                            previous_corrected_value != observation.get("value")
                            or previous_corrected_source != observation.get("source_reference")
                            or previous_corrected_method != observation.get("verification_method")
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation.get('date')}: latest correction "
                                "does not match current observation"
                            )
            except (TypeError, ValueError, json.JSONDecodeError) as error:
                failures.append({"type": "current_manifest", "detail": f"{plan_id}:{error}"})

        alert_reviews = connection.execute(
            "SELECT review_id, alert_id, plan_id, indicator_id, disposition, reviewer, "
            "notes, reviewed_at FROM monitoring_alert_reviews ORDER BY review_id"
        ).fetchall()
        previous_review_id = 0
        alert_identity: dict[str, tuple[str, str]] = {}
        for review in alert_reviews:
            review_id = int(review["review_id"])
            plan_id = str(review["plan_id"])
            indicator_id = str(review["indicator_id"])
            alert_id = str(review["alert_id"])
            if review_id <= previous_review_id:
                failures.append({"type": "alert_review_sequence", "detail": str(review_id)})
            previous_review_id = review_id
            identity = (plan_id, indicator_id)
            if alert_id in alert_identity and alert_identity[alert_id] != identity:
                failures.append({"type": "alert_review_identity_changed", "detail": str(review_id)})
            alert_identity[alert_id] = identity
            if plan_id not in record_ids:
                failures.append({"type": "alert_review_missing_plan", "detail": str(review_id)})
            elif indicator_id not in valid_plan_indicators.get(plan_id, set()):
                failures.append(
                    {"type": "alert_review_missing_indicator", "detail": str(review_id)}
                )
            if (
                not alert_id.strip()
                or review["disposition"] not in {"reviewed", "action_required", "not_applicable"}
                or not str(review["reviewer"]).strip()
                or not str(review["notes"]).strip()
                or not str(review["reviewed_at"]).strip()
            ):
                failures.append({"type": "alert_review_invalid_fields", "detail": str(review_id)})
            else:
                try:
                    datetime.fromisoformat(str(review["reviewed_at"]).replace("Z", "+00:00"))
                except ValueError:
                    failures.append(
                        {"type": "alert_review_invalid_timestamp", "detail": str(review_id)}
                    )

        superseded_import_batches = 0
        import_batches = connection.execute(
            "SELECT batch_id, plan_id, csv_sha256, preview_json, status, created_at, expires_at, "
            "committed_at, committed_by, commit_note, cancelled_at, cancelled_by, "
            "cancellation_reason FROM monitoring_import_batches ORDER BY batch_id"
        ).fetchall()
        for batch in import_batches:
            batch_id = str(batch["batch_id"])
            plan_id = str(batch["plan_id"])
            digest = str(batch["csv_sha256"])
            try:
                preview = json.loads(batch["preview_json"])
                if not isinstance(preview, dict):
                    raise ValueError("preview must be a JSON object")
            except (TypeError, ValueError, json.JSONDecodeError) as error:
                failures.append({"type": "import_preview_invalid", "detail": f"{batch_id}:{error}"})
                continue
            if not batch_id.strip() or not plan_id.strip() or plan_id not in record_ids:
                failures.append({"type": "import_batch_missing_plan", "detail": batch_id})
            if (
                len(digest) != 64
                or any(character not in "0123456789abcdef" for character in digest)
                or preview.get("csv_sha256") != digest
                or preview.get("record_type") != "monitoring_csv_import_preview"
                or preview.get("plan_id") != plan_id
            ):
                failures.append({"type": "import_batch_provenance_mismatch", "detail": batch_id})
            if batch["status"] == "committed" and (
                not str(batch["committed_at"] or "").strip()
                or not str(batch["committed_by"] or "").strip()
                or not str(batch["commit_note"] or "").strip()
                or preview.get("status") != "ready_for_review"
            ):
                failures.append(
                    {"type": "committed_import_metadata_incomplete", "detail": batch_id}
                )
            preview_rows = preview.get("rows")
            valid_rows: dict[int, dict[str, Any]] = {}
            seen_row_numbers: set[int] = set()
            rejected_rows = 0
            preview_rows_valid = isinstance(preview_rows, list)
            preview_rows_list = preview_rows if isinstance(preview_rows, list) else []
            if preview_rows_valid:
                for row in preview_rows_list:
                    if not isinstance(row, dict):
                        preview_rows_valid = False
                        break
                    row_number = row.get("row_number")
                    row_status = row.get("status")
                    errors = row.get("errors")
                    if (
                        not isinstance(row_number, int)
                        or isinstance(row_number, bool)
                        or row_number < 2
                        or row_number in seen_row_numbers
                        or not isinstance(errors, list)
                    ):
                        preview_rows_valid = False
                        break
                    seen_row_numbers.add(row_number)
                    if row_status == "valid":
                        if errors:
                            preview_rows_valid = False
                            break
                        valid_rows[row_number] = row
                    elif row_status == "rejected":
                        if not errors:
                            preview_rows_valid = False
                            break
                        rejected_rows += 1
                    else:
                        preview_rows_valid = False
                        break
            if (
                not preview_rows_valid
                or len(valid_rows) != preview.get("valid_row_count")
                or rejected_rows != preview.get("rejected_row_count")
                or len(preview_rows_list) != preview.get("row_count")
                or preview.get("status") not in {"ready_for_review", "hold"}
                or (preview.get("status") == "ready_for_review" and not valid_rows)
                or (preview.get("status") == "hold" and valid_rows)
            ):
                failures.append({"type": "import_preview_rows_invalid", "detail": batch_id})
                continue
            cancelled = batch["cancelled_at"] is not None
            if batch["status"] not in {"ready_for_review", "committed"}:
                failures.append({"type": "import_batch_invalid_status", "detail": batch_id})
            if not str(batch["created_at"]).strip() or not str(batch["expires_at"]).strip():
                failures.append(
                    {"type": "import_batch_missing_lifecycle_timestamp", "detail": batch_id}
                )
            else:
                try:
                    created_at = datetime.fromisoformat(
                        str(batch["created_at"]).replace("Z", "+00:00")
                    )
                    expires_at = datetime.fromisoformat(
                        str(batch["expires_at"]).replace("Z", "+00:00")
                    )
                    if expires_at <= created_at:
                        failures.append(
                            {
                                "type": "import_batch_expiry_not_after_creation",
                                "detail": batch_id,
                            }
                        )
                except ValueError:
                    failures.append(
                        {
                            "type": "import_batch_invalid_lifecycle_timestamp",
                            "detail": batch_id,
                        }
                    )
            cancellation_fields = ("cancelled_at", "cancelled_by", "cancellation_reason")
            if cancelled:
                if (
                    not str(batch["cancelled_by"] or "").strip()
                    or not str(batch["cancellation_reason"] or "").strip()
                    or batch["status"] != "ready_for_review"
                    or any(
                        batch[field] is not None
                        for field in ("committed_at", "committed_by", "commit_note")
                    )
                ):
                    failures.append(
                        {"type": "import_batch_cancellation_metadata_invalid", "detail": batch_id}
                    )
                try:
                    cancelled_at = datetime.fromisoformat(
                        str(batch["cancelled_at"]).replace("Z", "+00:00")
                    )
                    created_at = datetime.fromisoformat(
                        str(batch["created_at"]).replace("Z", "+00:00")
                    )
                    if cancelled_at < created_at:
                        failures.append(
                            {
                                "type": "import_batch_cancelled_before_creation",
                                "detail": batch_id,
                            }
                        )
                    if cancelled_at >= datetime.fromisoformat(
                        str(batch["expires_at"]).replace("Z", "+00:00")
                    ):
                        failures.append(
                            {"type": "import_batch_cancelled_after_expiry", "detail": batch_id}
                        )
                except (TypeError, ValueError):
                    failures.append(
                        {"type": "import_batch_invalid_cancellation_timestamp", "detail": batch_id}
                    )
            elif any(batch[field] is not None for field in cancellation_fields):
                failures.append(
                    {"type": "import_batch_partial_cancellation_metadata", "detail": batch_id}
                )
            if batch["status"] == "ready_for_review":
                preview_version = preview.get("plan_version")
                current_version = record_versions.get(plan_id)
                if (
                    not cancelled
                    and isinstance(preview_version, int)
                    and not isinstance(preview_version, bool)
                    and current_version is not None
                    and preview_version != current_version
                    and datetime.fromisoformat(str(batch["expires_at"]).replace("Z", "+00:00"))
                    > datetime.now(UTC)
                ):
                    superseded_import_batches += 1
                if any(
                    batch[field] is not None
                    for field in ("committed_at", "committed_by", "commit_note")
                ):
                    failures.append(
                        {"type": "pending_import_has_commit_metadata", "detail": batch_id}
                    )
                if preview.get("status") != "ready_for_review":
                    failures.append(
                        {"type": "pending_import_preview_not_ready", "detail": batch_id}
                    )
            elif batch["status"] == "committed":
                if cancelled:
                    failures.append({"type": "committed_import_was_cancelled", "detail": batch_id})
                if batch["committed_at"]:
                    try:
                        committed_at = datetime.fromisoformat(
                            str(batch["committed_at"]).replace("Z", "+00:00")
                        )
                        if batch["expires_at"] and committed_at >= datetime.fromisoformat(
                            str(batch["expires_at"]).replace("Z", "+00:00")
                        ):
                            failures.append(
                                {
                                    "type": "import_batch_committed_after_expiry",
                                    "detail": batch_id,
                                }
                            )
                    except ValueError:
                        failures.append(
                            {"type": "import_batch_invalid_commit_timestamp", "detail": batch_id}
                        )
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
                    or len(receipt["committed_record_hash"]) != 64
                    or any(
                        char not in "0123456789abcdef" for char in receipt["committed_record_hash"]
                    )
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
                    failures.append({"type": "import_batch_receipt_invalid", "detail": batch_id})
                    continue
                if preview.get("status") != "ready_for_review" or any(
                    number not in valid_rows for number in selected_numbers
                ):
                    failures.append(
                        {"type": "import_batch_receipt_rows_invalid", "detail": batch_id}
                    )
                    continue
                plan_events = events_by_plan.get(plan_id, [])
                committed_event = next(
                    (
                        event
                        for event in plan_events
                        if event["version"] == receipt["committed_version"]
                    ),
                    None,
                )
                if (
                    committed_event is None
                    or committed_event["event_hash"] != receipt["committed_record_hash"]
                    or committed_event["recorded_at"] != batch["committed_at"]
                    or committed_event["action"] != "updated"
                ):
                    failures.append(
                        {"type": "import_batch_receipt_history_mismatch", "detail": batch_id}
                    )
                    continue
                try:
                    committed_manifest = json.loads(committed_event["manifest_json"])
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
                            and observation.get("source_reference")
                            == source_row.get("source_reference")
                            and observation.get("verification_method") == expected_method
                            and str(observation.get("notes") or "").startswith(expected_note_prefix)
                            and observation.get("verification_status") == "recorded_unverified"
                        ]
                        if len(matches) != 1:
                            failures.append(
                                {
                                    "type": "import_batch_observation_mismatch",
                                    "detail": f"{batch_id}:row={row_number}",
                                }
                            )
                except (AttributeError, TypeError, ValueError):
                    failures.append(
                        {"type": "import_batch_event_manifest_invalid", "detail": batch_id}
                    )

        return {
            "status": "verified" if not failures else "hold",
            "sqlite_integrity_check": integrity,
            "plans_checked": len(records),
            "events_checked": len(events),
            "alert_reviews_checked": len(alert_reviews),
            "import_batches_checked": len(import_batches),
            "superseded_pending_import_batches": superseded_import_batches,
            "failures": failures,
            "tables": sorted(tables),
        }
    finally:
        connection.close()


def create_coordinated_backup(
    destination: str | Path,
    *,
    writes_paused: bool,
    monitoring_database: str | Path | None = None,
) -> dict[str, Any]:
    """Back up both stores; caller must pause writes across the application first."""
    if writes_paused is not True:
        raise CoordinatedBackupError(
            "Coordinated backup requires explicit confirmation that writes to both stores are paused"
        )
    source_db = _monitoring_path(monitoring_database)
    if not source_db.is_file():
        raise CoordinatedBackupError(f"Monitoring database does not exist: {source_db}")
    requested_target = Path(destination).expanduser()
    if requested_target.exists() or requested_target.is_symlink():
        raise CoordinatedBackupError("Backup destination already exists or is a symbolic link")
    target = requested_target.resolve()
    evidence_root = (
        Path(
            os.getenv(
                "HEATADAPT_EVIDENCE_DIR",
                str(PROJECT_ROOT / "data" / "monitoring_evidence"),
            )
        )
        .expanduser()
        .resolve()
    )
    if target == source_db or source_db in target.parents or target in source_db.parents:
        raise CoordinatedBackupError("Backup destination must not overlap the monitoring database")
    if (
        target == evidence_root
        or evidence_root in target.parents
        or target in evidence_root.parents
    ):
        raise CoordinatedBackupError("Backup destination must not overlap the live evidence store")
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    staging.mkdir()
    try:
        evidence_backup_path = staging / "evidence-store"
        evidence_result = create_evidence_backup(evidence_backup_path)
        evidence_verification = verify_evidence_backup(evidence_backup_path)
        if evidence_verification.get("status") != "verified":
            raise CoordinatedBackupError(
                "Evidence-store backup failed immediate verification: "
                + json.dumps(evidence_verification, ensure_ascii=False)
            )
        monitoring_backup_path = staging / "monitoring.sqlite3"
        source = sqlite3.connect(f"file:{source_db}?mode=ro", uri=True, timeout=10)
        try:
            source.execute("BEGIN")
            backup = sqlite3.connect(monitoring_backup_path)
            try:
                source.backup(backup)
            finally:
                backup.close()
        finally:
            source.close()
        check = sqlite3.connect(f"file:{monitoring_backup_path}?mode=ro", uri=True)
        try:
            integrity = check.execute("PRAGMA integrity_check").fetchone()
            tables = {
                row[0]
                for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        finally:
            check.close()
        history_check = verify_monitoring_database_history(monitoring_backup_path)
        if not integrity or integrity[0] != "ok" or history_check["status"] != "verified":
            raise CoordinatedBackupError(
                "Monitoring database backup failed integrity, history or alert-review checks: "
                + json.dumps(history_check.get("failures", []), ensure_ascii=False)
            )
        entries = _inventory(staging)
        snapshot_captured_at = datetime.now(UTC).isoformat()
        snapshot_inventory = _monitoring_snapshot_inventory(
            monitoring_backup_path,
            snapshot_captured_at,
        )
        live_snapshot_inventory = _monitoring_snapshot_inventory(
            source_db,
            snapshot_captured_at,
        )
        if live_snapshot_inventory != snapshot_inventory:
            raise CoordinatedBackupError(
                "Live monitoring database changed while the coordinated backup was being created"
            )
        manifest = {
            "schema_version": "1.0",
            "backup_type": "urban_heat_intelligence_coordinated_monitoring_recovery",
            "created_at": snapshot_captured_at,
            "monitoring_snapshot_inventory": snapshot_inventory,
            "writes_paused_attested": True,
            "monitoring_database_source": str(source_db),
            "monitoring_database_backup": "monitoring.sqlite3",
            "monitoring_sqlite_integrity_check": "ok",
            "monitoring_tables": sorted(tables),
            "monitoring_history_assessment": history_check,
            "evidence_backup": "evidence-store",
            "evidence_backup_status": evidence_result["status"],
            "file_count": len(entries),
            "files": entries,
            "limitations": [
                "The caller attests that writes to both stores were paused before backup.",
                "The two databases are copied sequentially and do not share a cross-database transaction.",
                "Keep application writes paused until both backups complete and verify the package after creation.",
                "A coordinated package does not prove off-site durability, source authenticity or successful application cutover.",
            ],
        }
        (staging / "COORDINATED-BACKUP.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        package_verification = verify_coordinated_backup(staging)
        if package_verification.get("status") != "verified":
            raise CoordinatedBackupError(
                "Coordinated backup failed pre-publication verification: "
                + json.dumps(package_verification.get("recovery_report", {}), ensure_ascii=False)
            )
        os.replace(staging, target)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {
        "status": "backup_created",
        "backup_path": str(target),
        "file_count": len(entries),
        "total_bytes": sum(item["byte_size"] for item in entries),
        "evidence_backup_status": evidence_result["status"],
        "monitoring_sqlite_integrity_check": "ok",
        "monitoring_history_assessment": history_check,
    }


def _build_recovery_verification_report(
    *,
    outer_inventory_valid: bool,
    outer_inventory_failures: dict[str, list[str]],
    evidence_result: dict[str, Any],
    monitoring_integrity: str,
    schema_valid: bool,
    history_check: dict[str, Any],
    snapshot_inventory_check: dict[str, Any],
    limitations: list[str],
    additional_checks: list[dict[str, str]] | None = None,
    additional_failure_details: dict[str, list[dict[str, str]]] | None = None,
) -> dict[str, Any]:
    """Return a compact, machine-readable recovery decision with explicit gates."""
    checks = [
        {
            "check": "coordinated_file_inventory",
            "status": "passed" if outer_inventory_valid else "hold",
            "detail": "All declared files, sizes and SHA-256 hashes match."
            if outer_inventory_valid
            else "Missing, unexpected or altered package files were found.",
        },
        {
            "check": "evidence_store_backup",
            "status": "passed" if evidence_result.get("status") == "verified" else "hold",
            "detail": "Evidence database, objects and backup manifest passed verification."
            if evidence_result.get("status") == "verified"
            else "Evidence-store verification did not pass.",
        },
        {
            "check": "monitoring_sqlite_integrity",
            "status": "passed" if monitoring_integrity == "ok" else "hold",
            "detail": f"SQLite integrity result: {monitoring_integrity}.",
        },
        {
            "check": "monitoring_schema",
            "status": "passed" if schema_valid else "hold",
            "detail": "Required monitoring tables and columns are present."
            if schema_valid
            else "One or more required monitoring tables or columns are missing.",
        },
        {
            "check": "monitoring_history_and_reviews",
            "status": "passed" if history_check.get("status") == "verified" else "hold",
            "detail": (
                f"Plans: {history_check.get('plans_checked', 0)}; "
                f"events: {history_check.get('events_checked', 0)}; "
                f"alert reviews: {history_check.get('alert_reviews_checked', 0)}; "
                f"import batches: {history_check.get('import_batches_checked', 0)}; "
                f"failures: {len(history_check.get('failures', []))}."
            ),
        },
        {
            "check": "monitoring_snapshot_identity",
            "status": "passed" if snapshot_inventory_check.get("status") == "verified" else "hold",
            "detail": (
                f"Per-plan snapshots checked: {snapshot_inventory_check.get('plans_checked', 0)}; "
                f"failures: {len(snapshot_inventory_check.get('failures', []))}."
            ),
        },
    ]
    checks.extend(additional_checks or [])
    passed = sum(item["status"] == "passed" for item in checks)
    held = len(checks) - passed
    return {
        "report_type": "coordinated_monitoring_recovery_verification",
        "schema_version": "1.0",
        "status": "verified" if held == 0 else "hold",
        "decision": (
            "Eligible for a separate staged-restore drill."
            if held == 0
            else "Do not rely on this backup for recovery until every held check is resolved."
        ),
        "check_summary": {
            "total": len(checks),
            "passed": passed,
            "held": held,
        },
        "checks": checks,
        "failure_details": {
            "monitoring_history": history_check.get("failures", []),
            "snapshot_identity": snapshot_inventory_check.get("failures", []),
            "evidence_store": evidence_result.get("failures", []),
            "outer_inventory": outer_inventory_failures,
            **(additional_failure_details or {}),
        },
        "limitations": limitations,
    }


def verify_coordinated_backup(backup_path: str | Path) -> dict[str, Any]:
    """Verify outer inventory plus each underlying SQLite/evidence backup."""
    root = Path(backup_path).expanduser().resolve()
    manifest_path = root / "COORDINATED-BACKUP.json"
    if not root.is_dir() or not manifest_path.is_file():
        raise CoordinatedBackupError("Coordinated backup or manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CoordinatedBackupError(f"Coordinated manifest is unreadable: {error}") from error
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != "1.0"
        or manifest.get("backup_type") != "urban_heat_intelligence_coordinated_monitoring_recovery"
        or manifest.get("writes_paused_attested") is not True
        or not isinstance(manifest.get("files"), list)
    ):
        raise CoordinatedBackupError("Coordinated backup manifest is invalid")
    created_at = manifest.get("created_at")
    declared_count = manifest.get("file_count")
    if (
        not isinstance(created_at, str)
        or not created_at
        or not isinstance(declared_count, int)
        or isinstance(declared_count, bool)
        or declared_count != len(manifest["files"])
        or manifest.get("monitoring_database_backup") != "monitoring.sqlite3"
        or manifest.get("evidence_backup") != "evidence-store"
        or manifest.get("evidence_backup_status") != "backup_created"
        or not isinstance(manifest.get("monitoring_snapshot_inventory"), list)
    ):
        raise CoordinatedBackupError("Coordinated backup manifest metadata is invalid")
    try:
        created_timestamp = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError as error:
        raise CoordinatedBackupError("Coordinated backup creation time is invalid") from error
    if created_timestamp.tzinfo is None or created_timestamp.utcoffset() is None:
        raise CoordinatedBackupError("Coordinated backup creation time must include a timezone")
    snapshot_rows = manifest["monitoring_snapshot_inventory"]
    snapshot_ids: set[str] = set()
    for snapshot in snapshot_rows:
        if not isinstance(snapshot, dict):
            raise CoordinatedBackupError("Coordinated snapshot inventory entry is invalid")
        plan_id = snapshot.get("plan_id")
        snapshot_id = snapshot.get("snapshot_id")
        version = snapshot.get("version")
        record_hash = snapshot.get("record_hash")
        if (
            not isinstance(plan_id, str)
            or not plan_id.strip()
            or plan_id in snapshot_ids
            or snapshot.get("captured_at") != created_at
            or not isinstance(snapshot_id, str)
            or not re.fullmatch(r"[0-9a-f]{64}", snapshot_id)
            or not isinstance(record_hash, str)
            or not re.fullmatch(r"[0-9a-f]{64}", record_hash)
            or not isinstance(version, int)
            or isinstance(version, bool)
            or version < 1
        ):
            raise CoordinatedBackupError("Coordinated snapshot inventory entry is invalid")
        snapshot_ids.add(plan_id)
    expected: dict[str, dict[str, Any]] = {}
    for item in manifest["files"]:
        if not isinstance(item, dict):
            raise CoordinatedBackupError("Invalid file inventory entry")
        relative = item.get("path")
        digest = item.get("sha256")
        size = item.get("byte_size")
        if (
            not isinstance(relative, str)
            or not relative
            or relative.startswith("/")
            or "\\" in relative
            or any(part in {"", ".", ".."} for part in relative.split("/"))
            or relative in expected
            or not (
                relative
                in {
                    "monitoring.sqlite3",
                    "evidence-store/BACKUP-MANIFEST.json",
                    "evidence-store/evidence.sqlite3",
                }
                or re.fullmatch(r"evidence-store/objects/[0-9a-f]{2}/[0-9a-f]{64}", relative)
            )
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or not isinstance(size, int)
            or isinstance(size, bool)
            or size < 0
        ):
            raise CoordinatedBackupError("Unsafe or invalid file inventory entry")
        expected[relative] = item
    symlinks = [path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_symlink()]
    actual = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name != "COORDINATED-BACKUP.json" and not path.is_symlink()
    }
    missing = sorted(set(expected) - actual)
    for required_path in (
        "monitoring.sqlite3",
        "evidence-store/BACKUP-MANIFEST.json",
        "evidence-store/evidence.sqlite3",
    ):
        if required_path not in expected and required_path not in missing:
            missing.append(required_path)
    missing.sort()
    unexpected = sorted((actual - set(expected)) | set(symlinks))
    mismatches = []
    for relative in sorted(set(expected) & actual):
        digest, size = _sha256_file(root / relative)
        if digest != expected[relative]["sha256"] or size != expected[relative]["byte_size"]:
            mismatches.append(relative)
    try:
        evidence_result = verify_evidence_backup(root / "evidence-store")
    except (MonitoringEvidenceError, OSError, sqlite3.Error, ValueError) as error:
        evidence_result = {
            "status": "hold",
            "failures": [{"type": "evidence_backup_verification", "detail": str(error)}],
        }
    monitoring_path = root / "monitoring.sqlite3"
    monitoring_integrity = "missing"
    monitoring_tables: list[str] = []
    required_monitoring_columns = {
        "monitoring_records": {
            "plan_id",
            "current_version",
            "current_hash",
            "manifest_json",
            "assessment_json",
        },
        "monitoring_events": {
            "plan_id",
            "version",
            "action",
            "manifest_json",
            "assessment_json",
            "previous_hash",
            "event_hash",
            "recorded_at",
        },
        "monitoring_alert_reviews": {
            "review_id",
            "alert_id",
            "plan_id",
            "indicator_id",
            "disposition",
            "reviewer",
            "notes",
            "reviewed_at",
        },
        "monitoring_import_batches": {
            "batch_id",
            "plan_id",
            "csv_sha256",
            "preview_json",
            "status",
            "created_at",
            "expires_at",
            "committed_at",
            "committed_by",
            "commit_note",
            "cancelled_at",
            "cancelled_by",
            "cancellation_reason",
        },
    }
    schema_errors: list[str] = []
    if monitoring_path.is_file():
        connection = None
        try:
            connection = sqlite3.connect(f"file:{monitoring_path}?mode=ro", uri=True)
            row = connection.execute("PRAGMA integrity_check").fetchone()
            monitoring_integrity = str(row[0]) if row else "no_result"
            monitoring_tables = sorted(
                item[0]
                for item in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            )
            for table, required_columns in required_monitoring_columns.items():
                if table not in monitoring_tables:
                    schema_errors.append(f"missing_table:{table}")
                    continue
                actual_columns = {
                    item[1] for item in connection.execute(f"PRAGMA table_info({table})")
                }
                missing_columns = sorted(required_columns - actual_columns)
                if missing_columns:
                    schema_errors.append(f"missing_columns:{table}:{','.join(missing_columns)}")
        except sqlite3.Error as error:
            monitoring_integrity = "unreadable"
            schema_errors.append(f"database_unreadable:{error}")
        finally:
            if connection is not None:
                connection.close()
    else:
        schema_errors.append("missing_database:monitoring.sqlite3")
    schema_valid = not schema_errors
    history_check = (
        verify_monitoring_database_history(monitoring_path)
        if monitoring_integrity == "ok" and schema_valid
        else {
            "status": "hold",
            "failures": [{"type": "schema_or_integrity", "detail": item} for item in schema_errors]
            or [{"type": "schema_or_integrity", "detail": monitoring_integrity}],
        }
    )
    snapshot_inventory_check: dict[str, Any] = {
        "status": "hold",
        "plans_checked": 0,
        "failures": [],
    }
    if monitoring_integrity == "ok" and schema_valid:
        try:
            expected_snapshots = _monitoring_snapshot_inventory(
                monitoring_path,
                str(manifest.get("created_at", "")),
            )
            recorded_snapshots = manifest.get("monitoring_snapshot_inventory")
            if not isinstance(recorded_snapshots, list):
                raise CoordinatedBackupError("Snapshot inventory is missing")
            if recorded_snapshots != expected_snapshots:
                raise CoordinatedBackupError(
                    "Recorded monitoring snapshot inventory differs from restored database contents"
                )
            snapshot_inventory_check = {
                "status": "verified",
                "plans_checked": len(expected_snapshots),
                "failures": [],
            }
        except CoordinatedBackupError as error:
            snapshot_inventory_check = {
                "status": "hold",
                "plans_checked": 0,
                "failures": [{"type": "snapshot_inventory_mismatch", "detail": str(error)}],
            }
    inventory_valid = (
        not missing
        and not unexpected
        and not mismatches
        and manifest.get("file_count") == len(expected)
    )
    cross_store_assessment: dict[str, Any] = {
        "status": "hold",
        "reviewed_attachment_references_checked": 0,
        "correction_attachment_references_checked": 0,
        "history_snapshots_checked": 0,
        "failures": [
            {
                "type": "prerequisite_verification",
                "detail": (
                    "Both monitoring schema and evidence-store backup must verify before "
                    "cross-store attachment reconciliation."
                ),
            }
        ],
    }
    if (
        monitoring_integrity == "ok"
        and schema_valid
        and evidence_result.get("status") == "verified"
    ):
        try:
            cross_store_assessment = _verify_reviewed_attachment_objects(
                monitoring_path,
                root / "evidence-store" / "evidence.sqlite3",
            )
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as error:
            cross_store_assessment = {
                "status": "hold",
                "reviewed_attachment_references_checked": 0,
                "correction_attachment_references_checked": 0,
                "history_snapshots_checked": 0,
                "failures": [{"type": "cross_store_verification_error", "detail": str(error)}],
            }
    valid = (
        inventory_valid
        and evidence_result["status"] == "verified"
        and monitoring_integrity == "ok"
        and schema_valid
        and history_check["status"] == "verified"
        and snapshot_inventory_check["status"] == "verified"
        and cross_store_assessment["status"] == "consistent"
    )
    recovery_limitations = [
        "Verification checks package bytes, evidence objects and SQLite structural integrity.",
        "It does not prove the two database states were captured at one globally atomic instant.",
        "The write-pause declaration is an operator attestation, not independently enforced.",
        "Run a staged restore and application-level recovery drill before relying on this package.",
    ]
    recovery_report = _build_recovery_verification_report(
        outer_inventory_valid=inventory_valid,
        outer_inventory_failures={
            "missing_files": missing,
            "unexpected_files": unexpected,
            "checksum_or_size_mismatches": mismatches,
        },
        evidence_result=evidence_result,
        monitoring_integrity=monitoring_integrity,
        schema_valid=schema_valid,
        history_check=history_check,
        snapshot_inventory_check=snapshot_inventory_check,
        limitations=recovery_limitations,
        additional_failure_details={
            "cross_store_reviewed_attachments": cross_store_assessment.get("failures", []),
        },
        additional_checks=[
            {
                "check": "cross_store_reviewed_attachment_references",
                "status": "passed" if cross_store_assessment["status"] == "consistent" else "hold",
                "detail": (
                    f"Reviewed references: {cross_store_assessment.get('reviewed_attachment_references_checked', 0)}; "
                    f"correction references: {cross_store_assessment.get('correction_attachment_references_checked', 0)}; "
                    f"history snapshots: {cross_store_assessment.get('history_snapshots_checked', 0)}; "
                    f"failures: {len(cross_store_assessment.get('failures', []))}."
                ),
            }
        ],
    )
    return {
        "status": "verified" if valid else "hold",
        "recovery_report": recovery_report,
        "backup_path": str(root),
        "outer_inventory": {
            "valid": inventory_valid,
            "file_count": len(expected),
            "missing_files": missing,
            "unexpected_files": unexpected,
            "checksum_or_size_mismatches": mismatches,
        },
        "evidence_store": evidence_result,
        "cross_store_reviewed_attachment_assessment": cross_store_assessment,
        "monitoring_store": {
            "sqlite_integrity_check": monitoring_integrity,
            "required_schema_present": schema_valid,
            "tables": monitoring_tables,
            "history_assessment": history_check,
            "snapshot_inventory_assessment": snapshot_inventory_check,
        },
        "limitations": recovery_limitations,
    }


def _correction_history_errors(
    events: list[sqlite3.Row],
) -> list[dict[str, str]]:
    """Reconcile every correction against the observation state in the prior revision."""
    failures: list[dict[str, str]] = []
    previous: dict[tuple[str, str], dict[str, Any]] = {}
    checklist_keys = {
        "source_material_examined",
        "site_and_date_match",
        "indicator_and_unit_match",
        "method_matches_indicator",
        "transcription_reconciled",
    }
    for event in events:
        plan_id = str(event["plan_id"])
        version = int(event["version"])
        try:
            manifest = json.loads(event["manifest_json"])
            if not isinstance(manifest, dict) or not isinstance(manifest.get("indicators"), list):
                raise ValueError("manifest indicators must be an array")
            event_time_text = event["recorded_at"] if "recorded_at" in event.keys() else None
            event_time = None
            if event_time_text:
                event_time = datetime.fromisoformat(str(event_time_text).replace("Z", "+00:00"))
                if event_time.tzinfo is None:
                    raise ValueError("event timestamp must include timezone")
            current: dict[tuple[str, str], dict[str, Any]] = {}
            for indicator in manifest["indicators"]:
                if not isinstance(indicator, dict) or not isinstance(
                    indicator.get("indicator_id"), str
                ):
                    raise ValueError("indicator identity is invalid")
                indicator_id = indicator["indicator_id"]
                observations = indicator.get("observations", [])
                if not isinstance(observations, list):
                    raise ValueError(f"{indicator_id}: observations must be an array")
                for observation in observations:
                    if not isinstance(observation, dict):
                        raise ValueError(f"{indicator_id}: observation must be an object")
                    observation_date = observation.get("date")
                    if not isinstance(observation_date, str) or not observation_date.strip():
                        raise ValueError(f"{indicator_id}: observation date is invalid")
                    key = (indicator_id, observation_date)
                    if key in current:
                        raise ValueError(
                            f"{indicator_id}:{observation_date}: duplicate observation"
                        )
                    corrections = observation.get("correction_history", [])
                    if not isinstance(corrections, list) or len(corrections) > 50:
                        raise ValueError(
                            f"{indicator_id}:{observation_date}: invalid correction history"
                        )
                    prior = previous.get(key)
                    prior_corrections = prior.get("corrections", []) if prior else []
                    if (
                        len(corrections) < len(prior_corrections)
                        or corrections[: len(prior_corrections)] != prior_corrections
                    ):
                        raise ValueError(
                            f"{indicator_id}:{observation_date}: correction history was removed or rewritten"
                        )
                    added = corrections[len(prior_corrections) :]
                    if len(added) > 1:
                        previous_added_time: datetime | None = None
                        for correction in added:
                            if not isinstance(correction, dict) or not isinstance(
                                correction.get("corrected_at"), str
                            ):
                                continue
                            added_time = datetime.fromisoformat(
                                correction["corrected_at"].replace("Z", "+00:00")
                            )
                            if added_time.tzinfo is None or added_time.utcoffset() is None:
                                raise ValueError(
                                    f"{indicator_id}:{observation_date}: correction timestamp must include timezone"
                                )
                            if (
                                previous_added_time is not None
                                and added_time <= previous_added_time
                            ):
                                raise ValueError(
                                    f"{indicator_id}:{observation_date}: each correction must have a strictly later timestamp"
                                )
                            previous_added_time = added_time
                        raise ValueError(
                            f"{indicator_id}:{observation_date}: more than one correction was added in one revision"
                        )
                    if prior is None and corrections:
                        raise ValueError(
                            f"{indicator_id}:{observation_date}: initial observation already contains correction history"
                        )
                    if added:
                        if prior is None:
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: correction history requires a prior observation"
                            )
                        correction = added[0]
                        if not isinstance(correction, dict):
                            raise ValueError("correction entry must be an object")
                        expected_previous = {
                            "previous_value": prior["value"],
                            "previous_source_reference": prior["source_reference"],
                            "previous_verification_method": prior["verification_method"],
                            "previous_verification_status": prior["verification_status"],
                            "previous_reviewed_attachments": prior["reviewed_attachments"],
                        }
                        if prior["verification_status"] in {"verified", "rejected"}:
                            prior_reviewed_at = prior.get("reviewed_at")
                            if (
                                not isinstance(prior_reviewed_at, str)
                                or not prior_reviewed_at.strip()
                            ):
                                raise ValueError(
                                    f"{indicator_id}:{observation_date}: prior reviewed observation "
                                    "has no review timestamp"
                                )
                            prior_review_time = datetime.fromisoformat(
                                prior_reviewed_at.replace("Z", "+00:00")
                            )
                            correction_time_text = correction.get("corrected_at")
                            if not isinstance(correction_time_text, str):
                                raise ValueError(
                                    f"{indicator_id}:{observation_date}: correction timestamp is missing"
                                )
                            correction_time = datetime.fromisoformat(
                                correction_time_text.replace("Z", "+00:00")
                            )
                            if prior_review_time.tzinfo is None or correction_time.tzinfo is None:
                                raise ValueError(
                                    f"{indicator_id}:{observation_date}: review and correction timestamps "
                                    "must include timezone"
                                )
                            if correction_time <= prior_review_time:
                                raise ValueError(
                                    f"{indicator_id}:{observation_date}: correction must follow "
                                    "the reviewed decision it supersedes"
                                )
                        for field, expected in expected_previous.items():
                            if (
                                correction.get(
                                    field, [] if field == "previous_reviewed_attachments" else None
                                )
                                != expected
                            ):
                                raise ValueError(
                                    f"{indicator_id}:{observation_date}: correction does not match prior revision field {field}"
                                )
                    previous_correction_time: datetime | None = None
                    for correction_index, correction in enumerate(corrections):
                        if not isinstance(correction, dict):
                            raise ValueError("correction entry must be an object")
                        corrected_at = correction.get("corrected_at")
                        previous_value = correction.get("previous_value")
                        corrected_value = correction.get("corrected_value")
                        if (
                            isinstance(previous_value, bool)
                            or not isinstance(previous_value, (int, float))
                            or not math.isfinite(float(previous_value))
                            or isinstance(corrected_value, bool)
                            or not isinstance(corrected_value, (int, float))
                            or not math.isfinite(float(corrected_value))
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: correction {correction_index} has invalid numeric values"
                            )
                        for field in (
                            "previous_source_reference",
                            "corrected_source_reference",
                            "previous_verification_method",
                            "corrected_method",
                            "corrected_by",
                            "reason",
                            "corrected_at",
                        ):
                            if (
                                not isinstance(correction.get(field), str)
                                or not correction[field].strip()
                            ):
                                raise ValueError(
                                    f"{indicator_id}:{observation_date}: correction {correction_index} missing {field}"
                                )
                        if correction.get("previous_verification_status") not in {
                            "recorded_unverified",
                            "verified",
                            "rejected",
                        }:
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: correction {correction_index} has invalid prior status"
                            )
                        if not isinstance(corrected_at, str):
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: correction timestamp is missing"
                            )
                        corrected_at_dt = datetime.fromisoformat(
                            corrected_at.replace("Z", "+00:00")
                        )
                        if corrected_at_dt.tzinfo is None:
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: correction timestamp must include timezone"
                            )
                        if event_time and corrected_at_dt > event_time:
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: correction timestamp is after its event"
                            )
                        if previous_correction_time and corrected_at_dt <= previous_correction_time:
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: each correction must have a strictly later timestamp"
                            )
                        previous_correction_time = corrected_at_dt
                        checklist = correction.get("review_checklist")
                        if (
                            not isinstance(checklist, dict)
                            or set(checklist) != checklist_keys
                            or any(type(value) is not bool for value in checklist.values())
                            or not all(checklist.values())
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: correction checklist is incomplete"
                            )
                        prior_attachments = correction.get("previous_reviewed_attachments", [])
                        if not isinstance(prior_attachments, list):
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: prior reviewed attachments must be an array"
                            )
                        if correction_index > 0:
                            earlier = corrections[correction_index - 1]
                            chain_fields = {
                                "previous_value": earlier.get("corrected_value"),
                                "previous_source_reference": earlier.get(
                                    "corrected_source_reference"
                                ),
                                "previous_verification_method": earlier.get("corrected_method"),
                            }
                            for field, expected in chain_fields.items():
                                if correction.get(field) != expected:
                                    raise ValueError(
                                        f"{indicator_id}:{observation_date}: correction chain breaks at {field}"
                                    )
                    if corrections:
                        latest = corrections[-1]
                        if (
                            observation.get("value") != latest.get("corrected_value")
                            or observation.get("source_reference")
                            != latest.get("corrected_source_reference")
                            or observation.get("verification_method")
                            != latest.get("corrected_method")
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: latest correction does not match observation values"
                            )
                        if observation.get("verification_status") == "recorded_unverified" and (
                            observation.get("reviewed_by") != latest.get("corrected_by")
                            or observation.get("reviewed_at") != latest.get("corrected_at")
                            or not isinstance(observation.get("review_notes"), str)
                            or not observation["review_notes"].startswith(
                                "Corrected; new evidence requires independent review."
                            )
                            or observation.get("review_checklist") != latest.get("review_checklist")
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: corrected observation review metadata does not match correction"
                            )
                    elif prior is not None and (
                        observation.get("value") != prior["value"]
                        or observation.get("source_reference") != prior["source_reference"]
                        or observation.get("verification_method") != prior["verification_method"]
                    ):
                        raise ValueError(
                            f"{indicator_id}:{observation_date}: observation values changed without a correction record"
                        )
                    current[key] = {
                        "value": observation.get("value"),
                        "source_reference": observation.get("source_reference"),
                        "verification_method": observation.get("verification_method"),
                        "verification_status": observation.get("verification_status"),
                        "reviewed_by": observation.get("reviewed_by"),
                        "reviewed_at": observation.get("reviewed_at"),
                        "reviewed_attachments": observation.get("reviewed_attachments", []),
                        "corrections": corrections,
                    }
            removed_observations = set(previous) - set(current)
            if removed_observations:
                removed_id, removed_date = sorted(removed_observations)[0]
                raise ValueError(
                    f"{removed_id}:{removed_date}: observation disappeared from a later revision"
                )
            previous = current
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            failures.append(
                {
                    "type": "correction_history",
                    "detail": f"{plan_id}:v{version}:{error}",
                }
            )
    return failures


def _review_decision_history_errors(
    events: list[sqlite3.Row],
) -> list[dict[str, str]]:
    """Validate reviewer attribution and decision transitions across event revisions."""
    failures: list[dict[str, str]] = []
    previous: dict[tuple[str, str], dict[str, Any]] = {}
    for event in events:
        plan_id = str(event["plan_id"])
        version = int(event["version"])
        try:
            manifest = json.loads(event["manifest_json"])
            if not isinstance(manifest, dict) or not isinstance(manifest.get("indicators"), list):
                raise ValueError("manifest indicators must be an array")
            current: dict[tuple[str, str], dict[str, Any]] = {}
            for indicator in manifest["indicators"]:
                if not isinstance(indicator, dict) or not isinstance(
                    indicator.get("indicator_id"), str
                ):
                    raise ValueError("indicator identity is invalid")
                indicator_id = indicator["indicator_id"]
                observations = indicator.get("observations", [])
                if not isinstance(observations, list):
                    raise ValueError(f"{indicator_id}: observations must be an array")
                for observation in observations:
                    if not isinstance(observation, dict):
                        raise ValueError(f"{indicator_id}: observation must be an object")
                    observation_date = observation.get("date")
                    if not isinstance(observation_date, str) or not observation_date.strip():
                        raise ValueError(f"{indicator_id}: observation date is invalid")
                    key = (indicator_id, observation_date)
                    if key in current:
                        raise ValueError(
                            f"{indicator_id}:{observation_date}: duplicate observation"
                        )
                    status = observation.get("verification_status")
                    reviewer = observation.get("reviewed_by")
                    reviewed_at = observation.get("reviewed_at")
                    notes = observation.get("review_notes")
                    if status not in {"recorded_unverified", "verified", "rejected"}:
                        raise ValueError(
                            f"{indicator_id}:{observation_date}: invalid review status"
                        )
                    if status in {"verified", "rejected"}:
                        if not all(
                            isinstance(value, str) and value.strip()
                            for value in (reviewer, reviewed_at, notes)
                        ):
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: reviewer, timestamp and decision notes required"
                            )
                        if not isinstance(reviewed_at, str):
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: review timestamp is missing"
                            )
                        parsed = datetime.fromisoformat(reviewed_at.replace("Z", "+00:00"))
                        if parsed.tzinfo is None:
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: review timestamp must include timezone"
                            )
                    elif any(value is not None for value in (reviewer, reviewed_at, notes)):
                        corrections = observation.get("correction_history", [])
                        latest_correction = (
                            corrections[-1]
                            if isinstance(corrections, list) and corrections
                            else None
                        )
                        correction_review_valid = (
                            isinstance(latest_correction, dict)
                            and reviewer == latest_correction.get("corrected_by")
                            and reviewed_at == latest_correction.get("corrected_at")
                            and isinstance(notes, str)
                            and notes.startswith(
                                "Corrected; new evidence requires independent review."
                            )
                            and observation.get("review_checklist")
                            == latest_correction.get("review_checklist")
                        )
                        if not correction_review_valid:
                            raise ValueError(
                                f"{indicator_id}:{observation_date}: unverified observation "
                                "has reviewer metadata without a matching correction"
                            )
                    corrections = observation.get("correction_history", [])
                    latest_correction = (
                        corrections[-1]
                        if isinstance(corrections, list)
                        and corrections
                        and isinstance(corrections[-1], dict)
                        else None
                    )
                    current[key] = {
                        "status": status,
                        "reviewer": reviewer,
                        "reviewed_at": reviewed_at,
                        "notes": notes,
                        "review_checklist": observation.get("review_checklist"),
                        "latest_correction": latest_correction,
                    }
            for key, decision in current.items():
                prior = previous.get(key)
                if prior is None:
                    continue
                if decision["status"] in {"verified", "rejected"}:
                    current_time = datetime.fromisoformat(
                        decision["reviewed_at"].replace("Z", "+00:00")
                    )
                    prior_time_text = prior.get("reviewed_at")
                    if prior_time_text and prior["status"] in {"verified", "rejected"}:
                        prior_time = datetime.fromisoformat(prior_time_text.replace("Z", "+00:00"))
                        reviewer_changed = (
                            decision["reviewer"] != prior.get("reviewer")
                            or decision["notes"] != prior.get("notes")
                            or decision["status"] != prior.get("status")
                        )
                        if reviewer_changed and current_time <= prior_time:
                            raise ValueError(
                                f"{key[0]}:{key[1]}: changed review record must have a later timestamp"
                            )
                        if decision["status"] != prior["status"] and (
                            decision["reviewer"] == prior.get("reviewer")
                            and decision["notes"] == prior.get("notes")
                        ):
                            raise ValueError(
                                f"{key[0]}:{key[1]}: changed decision lacks a distinct reviewer record"
                            )
                    if prior["status"] == "recorded_unverified" and prior.get("latest_correction"):
                        correction = prior["latest_correction"]
                        correction_time = datetime.fromisoformat(
                            correction["corrected_at"].replace("Z", "+00:00")
                        )
                        if current_time <= correction_time:
                            raise ValueError(
                                f"{key[0]}:{key[1]}: independent post-correction review "
                                "must have a later timestamp"
                            )
                        if (
                            decision["reviewer"].strip().casefold()
                            == str(correction["corrected_by"]).strip().casefold()
                        ):
                            raise ValueError(
                                f"{key[0]}:{key[1]}: post-correction review must be completed "
                                "by a reviewer other than the correction author"
                            )
                        checklist = decision.get("review_checklist")
                        required_checks = {
                            "source_material_examined",
                            "site_and_date_match",
                            "indicator_and_unit_match",
                            "method_matches_indicator",
                            "transcription_reconciled",
                        }
                        if (
                            not isinstance(checklist, dict)
                            or set(checklist) != required_checks
                            or any(type(value) is not bool for value in checklist.values())
                        ):
                            raise ValueError(
                                f"{key[0]}:{key[1]}: post-correction review requires "
                                "a fresh complete evidence checklist"
                            )
            previous = current
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            failures.append(
                {
                    "type": "review_decision_history",
                    "detail": f"{plan_id}:v{version}:{error}",
                }
            )
    return failures


def _verify_reviewed_attachment_objects(
    monitoring_database_path: str | Path,
    evidence_database_path: str | Path,
) -> dict[str, Any]:
    """Reconcile every reviewed attachment reference with restored evidence metadata."""
    monitoring = sqlite3.connect(
        f"file:{Path(monitoring_database_path).resolve()}?mode=ro", uri=True
    )
    monitoring.row_factory = sqlite3.Row
    evidence = sqlite3.connect(f"file:{Path(evidence_database_path).resolve()}?mode=ro", uri=True)
    evidence.row_factory = sqlite3.Row
    failures: list[dict[str, str]] = []
    checked = 0
    correction_checked = 0
    try:
        history = monitoring.execute(
            "SELECT plan_id, version, manifest_json FROM monitoring_events "
            "ORDER BY plan_id, version"
        ).fetchall()
        events_by_plan: dict[str, list[sqlite3.Row]] = {}
        for history_event in history:
            events_by_plan.setdefault(str(history_event["plan_id"]), []).append(history_event)
        if not history:
            return {
                "status": "consistent",
                "reviewed_attachment_references_checked": 0,
                "correction_attachment_references_checked": 0,
                "history_snapshots_checked": 0,
                "failures": [],
            }
        attachments = {
            row["attachment_id"]: row
            for row in evidence.execute(
                "SELECT attachment_id, plan_id, indicator_id, observation_date, "
                "filename, media_type, sha256, byte_size, storage_key "
                "FROM observation_evidence"
            ).fetchall()
        }
        for event in history:
            plan_id = str(event["plan_id"])
            version = int(event["version"])
            snapshot_ids: set[str] = set()
            try:
                manifest = json.loads(event["manifest_json"])
                for indicator in manifest["indicators"]:
                    indicator_id = indicator["indicator_id"]
                    for observation in indicator.get("observations", []):
                        for reference in observation.get("reviewed_attachments", []):
                            attachment_id = reference["attachment_id"]
                            checksum_time_text = reference.get("checksum_verified_at")
                            review_time_text = observation.get("reviewed_at")
                            try:
                                if (
                                    not isinstance(checksum_time_text, str)
                                    or not checksum_time_text.strip()
                                ):
                                    raise ValueError("checksum verification timestamp is required")
                                checksum_time = datetime.fromisoformat(
                                    checksum_time_text.replace("Z", "+00:00")
                                )
                                if (
                                    checksum_time.tzinfo is None
                                    or checksum_time.utcoffset() is None
                                ):
                                    raise ValueError("checksum timestamp must include timezone")
                                if review_time_text is not None:
                                    if (
                                        not isinstance(review_time_text, str)
                                        or not review_time_text.strip()
                                    ):
                                        raise ValueError(
                                            "review timestamp must be a non-empty string"
                                        )
                                    review_time = datetime.fromisoformat(
                                        review_time_text.replace("Z", "+00:00")
                                    )
                                    if (
                                        review_time.tzinfo is None
                                        or review_time.utcoffset() is None
                                    ):
                                        raise ValueError("review timestamp must include timezone")
                                    if checksum_time > review_time:
                                        raise ValueError(
                                            "attachment checksum was recorded after the review"
                                        )
                            except ValueError as error:
                                failures.append(
                                    {
                                        "type": "reviewed_attachment_timestamp_invalid",
                                        "detail": f"{plan_id}:v{version}:{attachment_id}:{error}",
                                    }
                                )
                            if attachment_id in snapshot_ids:
                                failures.append(
                                    {
                                        "type": "duplicate_reviewed_attachment_reference",
                                        "detail": f"{plan_id}:v{version}:{attachment_id}",
                                    }
                                )
                                continue
                            snapshot_ids.add(attachment_id)
                            row = attachments.get(attachment_id)
                            if row is None:
                                failures.append(
                                    {
                                        "type": "reviewed_attachment_missing_from_evidence_store",
                                        "detail": f"{plan_id}:v{version}:{attachment_id}",
                                    }
                                )
                                continue
                            expected = {
                                "plan_id": plan_id,
                                "indicator_id": indicator_id,
                                "observation_date": observation["date"],
                                "filename": reference["filename"],
                                "media_type": reference["media_type"],
                                "sha256": reference["sha256"],
                            }
                            mismatches = [
                                field for field, value in expected.items() if row[field] != value
                            ]
                            if mismatches:
                                failures.append(
                                    {
                                        "type": "reviewed_attachment_metadata_mismatch",
                                        "detail": (
                                            f"{plan_id}:v{version}:{attachment_id}:"
                                            f"{','.join(mismatches)}"
                                        ),
                                    }
                                )
                            else:
                                checked += 1
                        corrections = observation.get("correction_history", [])
                        if not isinstance(corrections, list):
                            raise ValueError("correction_history must be an array")
                        for correction_index, correction in enumerate(corrections):
                            if not isinstance(correction, dict):
                                raise ValueError("correction history entry must be an object")
                            previous_references = correction.get(
                                "previous_reviewed_attachments", []
                            )
                            if not isinstance(previous_references, list):
                                raise ValueError("previous_reviewed_attachments must be an array")
                            correction_attachment_ids: set[str] = set()
                            for reference in previous_references:
                                if not isinstance(reference, dict):
                                    raise ValueError(
                                        "prior reviewed attachment reference must be an object"
                                    )
                                attachment_id = reference.get("attachment_id")
                                if not isinstance(attachment_id, str) or not attachment_id.strip():
                                    raise ValueError("prior reviewed attachment ID is invalid")
                                checksum_time_text = reference.get("checksum_verified_at")
                                corrected_at_text = correction.get("corrected_at")
                                try:
                                    if not isinstance(checksum_time_text, str) or not isinstance(
                                        corrected_at_text, str
                                    ):
                                        raise ValueError(
                                            "checksum and correction timestamps are required"
                                        )
                                    checksum_time = datetime.fromisoformat(
                                        checksum_time_text.replace("Z", "+00:00")
                                    )
                                    corrected_time = datetime.fromisoformat(
                                        corrected_at_text.replace("Z", "+00:00")
                                    )
                                    if (
                                        checksum_time.tzinfo is None
                                        or corrected_time.tzinfo is None
                                    ):
                                        raise ValueError(
                                            "checksum and correction timestamps must include timezone"
                                        )
                                    if checksum_time > corrected_time:
                                        raise ValueError(
                                            "prior attachment checksum was recorded after the correction"
                                        )
                                except ValueError as error:
                                    failures.append(
                                        {
                                            "type": "correction_attachment_timestamp_invalid",
                                            "detail": (
                                                f"{plan_id}:v{version}:{indicator_id}:"
                                                f"{observation['date']}:{attachment_id}:{error}"
                                            ),
                                        }
                                    )
                                if attachment_id in correction_attachment_ids:
                                    failures.append(
                                        {
                                            "type": "duplicate_correction_attachment_reference",
                                            "detail": (
                                                f"{plan_id}:v{version}:{indicator_id}:"
                                                f"{observation['date']}:c{correction_index}:{attachment_id}"
                                            ),
                                        }
                                    )
                                    continue
                                correction_attachment_ids.add(attachment_id)
                                row = attachments.get(attachment_id)
                                if row is None:
                                    failures.append(
                                        {
                                            "type": "correction_attachment_missing_from_evidence_store",
                                            "detail": (
                                                f"{plan_id}:v{version}:{indicator_id}:"
                                                f"{observation['date']}:c{correction_index}:{attachment_id}"
                                            ),
                                        }
                                    )
                                    continue
                                expected = {
                                    "plan_id": plan_id,
                                    "indicator_id": indicator_id,
                                    "observation_date": observation["date"],
                                    "filename": reference.get("filename"),
                                    "media_type": reference.get("media_type"),
                                    "sha256": reference.get("sha256"),
                                }
                                mismatches = [
                                    field
                                    for field, value in expected.items()
                                    if row[field] != value
                                ]
                                if mismatches:
                                    failures.append(
                                        {
                                            "type": "correction_attachment_metadata_mismatch",
                                            "detail": (
                                                f"{plan_id}:v{version}:{attachment_id}:"
                                                f"{','.join(mismatches)}"
                                            ),
                                        }
                                    )
                                else:
                                    correction_checked += 1
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                failures.append(
                    {
                        "type": "reviewed_attachment_manifest_invalid",
                        "detail": f"{plan_id}:v{version}:{error}",
                    }
                )
    finally:
        monitoring.close()
        evidence.close()
    return {
        "status": "consistent" if not failures else "hold",
        "reviewed_attachment_references_checked": checked,
        "correction_attachment_references_checked": correction_checked,
        "history_snapshots_checked": len(history),
        "failures": failures,
    }


def restore_coordinated_backup_to_staging(
    backup_path: str | Path,
    destination: str | Path,
    *,
    writes_paused: bool,
) -> dict[str, Any]:
    """Restore both stores into one isolated directory and cross-check their links."""
    if writes_paused is not True:
        raise CoordinatedBackupError(
            "Coordinated restore requires explicit confirmation that application writes are paused"
        )
    source = Path(backup_path).expanduser().resolve()
    requested_target = Path(destination).expanduser()
    if requested_target.exists() or requested_target.is_symlink():
        raise CoordinatedBackupError("Restore destination already exists or is a symbolic link")
    target = requested_target.resolve()
    if target == source or source in target.parents or target in source.parents:
        raise CoordinatedBackupError("Restore source and destination must be separate")
    backup_check = verify_coordinated_backup(source)
    if backup_check["status"] != "verified":
        raise CoordinatedBackupError(
            "Coordinated backup verification failed; restore was not started"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_name(f".{target.name}.{uuid4().hex}.restore")
    staging.mkdir()
    try:
        staged_monitoring = staging / "monitoring.sqlite3"
        shutil.copy2(source / "monitoring.sqlite3", staged_monitoring)
        monitoring_check = sqlite3.connect(
            f"file:{staged_monitoring}?mode=ro",
            uri=True,
        )
        try:
            integrity = monitoring_check.execute("PRAGMA integrity_check").fetchone()
            tables = {
                row[0]
                for row in monitoring_check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        finally:
            monitoring_check.close()
        history_check = verify_monitoring_database_history(staged_monitoring)
        backup_manifest = json.loads(
            (source / "COORDINATED-BACKUP.json").read_text(encoding="utf-8")
        )
        staged_snapshot_inventory = _monitoring_snapshot_inventory(
            staged_monitoring,
            str(backup_manifest.get("created_at", "")),
        )
        recorded_snapshot_inventory = backup_manifest.get("monitoring_snapshot_inventory")
        snapshot_assessment = {
            "status": (
                "verified" if staged_snapshot_inventory == recorded_snapshot_inventory else "hold"
            ),
            "plans_checked": len(staged_snapshot_inventory),
        }
        if (
            not integrity
            or integrity[0] != "ok"
            or history_check["status"] != "verified"
            or snapshot_assessment["status"] != "verified"
        ):
            raise CoordinatedBackupError(
                "Staged monitoring database failed integrity, history, alert-review or snapshot identity checks: "
                + json.dumps(
                    {
                        "history_failures": history_check.get("failures", []),
                        "snapshot_assessment": snapshot_assessment,
                    },
                    ensure_ascii=False,
                )
            )
        evidence_result = restore_evidence_backup_to_staging(
            source / "evidence-store",
            staging / "evidence-store",
            monitoring_database_path=staged_monitoring,
        )
        reviewed_attachment_assessment = _verify_reviewed_attachment_objects(
            staged_monitoring,
            staging / "evidence-store" / "evidence.sqlite3",
        )
        if reviewed_attachment_assessment["status"] != "consistent":
            raise CoordinatedBackupError(
                "Reviewed attachment references do not match restored evidence objects: "
                + json.dumps(reviewed_attachment_assessment["failures"], ensure_ascii=False)
            )
        staged_package_inventory = _inventory(staging)
        expected_staged_inventory = sorted(
            backup_manifest["files"],
            key=lambda item: item["path"],
        )
        if staged_package_inventory != expected_staged_inventory:
            raise CoordinatedBackupError(
                "Staged restore file inventory differs from the verified backup manifest"
            )
        staged_recovery_report = _build_recovery_verification_report(
            outer_inventory_valid=backup_check["outer_inventory"]["valid"],
            outer_inventory_failures={
                "missing_files": backup_check["outer_inventory"]["missing_files"],
                "unexpected_files": backup_check["outer_inventory"]["unexpected_files"],
                "checksum_or_size_mismatches": backup_check["outer_inventory"][
                    "checksum_or_size_mismatches"
                ],
            },
            evidence_result={
                "status": "verified"
                if evidence_result.get("status") == "staged_restore_verified"
                else "hold",
                "failures": evidence_result.get("failures", []),
            },
            monitoring_integrity="ok" if integrity and integrity[0] == "ok" else "hold",
            schema_valid={
                "monitoring_records",
                "monitoring_events",
                "monitoring_alert_reviews",
                "monitoring_import_batches",
            }.issubset(tables),
            history_check=history_check,
            snapshot_inventory_check=snapshot_assessment,
            limitations=[
                "Staged restore has not been activated or tested through a running application.",
                "The write-pause declaration is an operator attestation, not independently enforced.",
                "Production permissions, service startup, API integration and cutover remain untested.",
            ],
            additional_checks=[
                {
                    "check": "staged_observation_cross_store_links",
                    "status": "passed"
                    if evidence_result["observation_link_assessment"]["status"] == "consistent"
                    else "hold",
                    "detail": (
                        f"Attachment-to-observation references checked: "
                        f"{evidence_result['observation_link_assessment'].get('references_checked', 0)}."
                    ),
                },
                {
                    "check": "staged_reviewed_attachment_references",
                    "status": "passed"
                    if reviewed_attachment_assessment["status"] == "consistent"
                    else "hold",
                    "detail": (
                        f"Reviewed references checked: "
                        f"{reviewed_attachment_assessment.get('reviewed_attachment_references_checked', 0)}; "
                        f"correction references checked: "
                        f"{reviewed_attachment_assessment.get('correction_attachment_references_checked', 0)}."
                    ),
                },
            ],
        )
        if staged_recovery_report["status"] != "verified":
            raise CoordinatedBackupError(
                "Consolidated staged recovery report contains held checks: "
                + json.dumps(staged_recovery_report, ensure_ascii=False)
            )
        os.replace(staging, target)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {
        "status": "coordinated_staged_restore_verified",
        "restore_path": str(target),
        "monitoring_database": str(target / "monitoring.sqlite3"),
        "evidence_store": str(target / "evidence-store"),
        "monitoring_sqlite_integrity_check": "ok",
        "monitoring_schema_valid": True,
        "monitoring_history_assessment": history_check,
        "monitoring_snapshot_assessment": snapshot_assessment,
        "recovery_report": staged_recovery_report,
        "evidence_restore": evidence_result,
        "cross_store_observation_links": evidence_result["observation_link_assessment"],
        "reviewed_attachment_assessment": reviewed_attachment_assessment,
        "staged_file_count": len(staged_package_inventory),
        "activation_performed": False,
        "limitations": [
            "Both stores are restored into an isolated directory and are not activated.",
            "Every monitoring plan event chain and every alert-review reference is checked against the staged monitoring database, including plans without attachments.",
            "This does not perform service startup, API integration, permissions validation or production cutover.",
            "The backup's write-pause declaration is an operator attestation, not independently enforced.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create, verify or stage-restore coordinated monitoring recovery backups"
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--backup-to", type=Path)
    action.add_argument("--verify", type=Path)
    action.add_argument("--restore-to", type=Path)
    parser.add_argument("--from-backup", type=Path)
    parser.add_argument("--writes-paused", action="store_true")
    parser.add_argument("--monitoring-database", type=Path)
    args = parser.parse_args()
    try:
        if args.backup_to:
            result = create_coordinated_backup(
                args.backup_to,
                writes_paused=args.writes_paused,
                monitoring_database=args.monitoring_database,
            )
        elif args.verify:
            result = verify_coordinated_backup(args.verify)
        else:
            if args.from_backup is None:
                parser.error("--from-backup is required with --restore-to")
            result = restore_coordinated_backup_to_staging(
                args.from_backup,
                args.restore_to,
                writes_paused=args.writes_paused,
            )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if result["status"] == "hold":
            raise SystemExit(1)
    except (CoordinatedBackupError, MonitoringEvidenceError, OSError, sqlite3.Error) as error:
        parser.exit(2, f"error: {error}\n")


if __name__ == "__main__":
    main()
