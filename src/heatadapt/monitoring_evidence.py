"""Content-addressed source attachments for individual monitoring observations.

Attachments are provenance records, not independently verified evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from heatadapt.monitoring_store import get_monitoring_record

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_EVIDENCE_SNAPSHOT_BYTES = 100 * 1024 * 1024
ALLOWED_TYPES = {
    "application/pdf": {".pdf"},
    "image/jpeg": {".jpg", ".jpeg"},
    "image/png": {".png"},
    "text/csv": {".csv"},
    "text/plain": {".txt"},
}
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _evidence_metadata(row: Any) -> dict[str, Any]:
    return {
        key: row[key]
        for key in (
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
            "storage_key",
        )
    }


def _evidence_event_hash(
    attachment_id: str,
    event_type: str,
    metadata_json: str,
    previous_hash: str,
    recorded_at: str,
) -> str:
    payload = {
        "attachment_id": attachment_id,
        "event_type": event_type,
        "metadata": json.loads(metadata_json),
        "previous_hash": previous_hash,
        "recorded_at": recorded_at,
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


class MonitoringEvidenceError(ValueError):
    """Invalid attachment, observation reference or metadata."""


class MonitoringEvidenceConflict(MonitoringEvidenceError):
    """The monitoring plan no longer matches the upload precondition."""


def _paths() -> tuple[Path, Path]:
    root = Path(
        os.getenv("HEATADAPT_EVIDENCE_DIR", str(PROJECT_ROOT / "data" / "monitoring_evidence"))
    )
    root.mkdir(parents=True, exist_ok=True)
    return root, root / "evidence.sqlite3"


def _connect() -> sqlite3.Connection:
    _, database = _paths()
    connection = sqlite3.connect(database, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS observation_evidence (
            attachment_id TEXT PRIMARY KEY,
            plan_id TEXT NOT NULL,
            indicator_id TEXT NOT NULL,
            observation_date TEXT NOT NULL,
            filename TEXT NOT NULL,
            media_type TEXT NOT NULL,
            byte_size INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            source_description TEXT NOT NULL,
            uploaded_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            storage_key TEXT NOT NULL
        )
    """)

    # Older databases enforced one metadata row per content object. That
    # conflicts with content-addressed storage, where multiple observations
    # must be allowed to reference the same verified object.
    unique_storage_key_index = None
    for index in connection.execute("PRAGMA index_list(observation_evidence)").fetchall():
        if not index["unique"]:
            continue
        index_name = index["name"].replace('"', '""')
        indexed_columns = [
            column["name"]
            for column in connection.execute(f'PRAGMA index_info("{index_name}")').fetchall()
        ]
        if indexed_columns == ["storage_key"]:
            unique_storage_key_index = index["name"]
            break
    if unique_storage_key_index is not None:
        connection.execute("BEGIN IMMEDIATE")
        try:
            connection.execute("""
                CREATE TABLE observation_evidence_migrated (
                    attachment_id TEXT PRIMARY KEY,
                    plan_id TEXT NOT NULL,
                    indicator_id TEXT NOT NULL,
                    observation_date TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    byte_size INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    source_description TEXT NOT NULL,
                    uploaded_by TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    storage_key TEXT NOT NULL
                )
            """)
            connection.execute("""
                INSERT INTO observation_evidence_migrated
                SELECT attachment_id, plan_id, indicator_id, observation_date,
                       filename, media_type, byte_size, sha256, source_description,
                       uploaded_by, recorded_at, storage_key
                FROM observation_evidence
            """)
            connection.execute("DROP TABLE observation_evidence")
            connection.execute(
                "ALTER TABLE observation_evidence_migrated RENAME TO observation_evidence"
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_observation_evidence_ref
        ON observation_evidence(plan_id, indicator_id, observation_date)
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS observation_evidence_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            attachment_id TEXT NOT NULL,
            event_type TEXT NOT NULL CHECK (event_type = 'registered'),
            metadata_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL,
            recorded_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_observation_evidence_events_attachment
        ON observation_evidence_events(attachment_id, event_id)
    """)
    connection.executescript("""
        CREATE TRIGGER IF NOT EXISTS observation_evidence_events_no_update
        BEFORE UPDATE ON observation_evidence_events
        BEGIN
            SELECT RAISE(ABORT, 'evidence metadata events are append-only');
        END;
        CREATE TRIGGER IF NOT EXISTS observation_evidence_events_no_delete
        BEFORE DELETE ON observation_evidence_events
        BEGIN
            SELECT RAISE(ABORT, 'evidence metadata events are append-only');
        END;
    """)
    return connection


def register_observation_attachment(
    plan_id: str,
    indicator_id: str,
    observation_date: str,
    filename: str,
    media_type: str,
    content: bytes,
    source_description: str,
    uploaded_by: str,
    expected_version: int,
) -> dict[str, Any]:
    """Store a bounded attachment and link its checksum to an existing observation."""
    record = get_monitoring_record(plan_id)
    if record is None:
        raise MonitoringEvidenceError("Monitoring plan not found")

    def plan_fingerprint(candidate: dict[str, Any] | None) -> tuple[int, str] | None:
        if candidate is None:
            return None
        return candidate["version"], candidate["record_hash"]

    def observation_exists(candidate: dict[str, Any] | None) -> bool:
        if candidate is None:
            return False
        indicator = next(
            (
                item
                for item in candidate["manifest"]["indicators"]
                if item["indicator_id"] == indicator_id
            ),
            None,
        )
        return indicator is not None and any(
            item["date"] == observation_date for item in indicator["observations"]
        )

    expected_plan_fingerprint = plan_fingerprint(record)
    if record["version"] != expected_version:
        raise MonitoringEvidenceConflict(
            "Monitoring plan version changed; reload the plan before attaching evidence"
        )
    if not observation_exists(record):
        raise MonitoringEvidenceError("Observation reference not found in the saved plan")
    safe_name = Path(filename.replace("\\", "/")).name
    suffix = Path(safe_name).suffix.lower()
    if (
        not safe_name
        or len(safe_name) > 180
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._()-]*", safe_name)
        or suffix not in ALLOWED_TYPES.get(media_type, set())
    ):
        raise MonitoringEvidenceError("Unsupported filename or media type")
    if not content or len(content) > MAX_ATTACHMENT_BYTES:
        raise MonitoringEvidenceError("Attachment must be between 1 byte and 10 MiB")
    if not source_description.strip() or len(source_description) > 1000:
        raise MonitoringEvidenceError(
            "Source description is required and limited to 1,000 characters"
        )
    if not uploaded_by.strip() or len(uploaded_by) > 200:
        raise MonitoringEvidenceError("Uploader name is required and limited to 200 characters")
    # Reject obvious MIME mismatches rather than trusting the browser's declaration.
    signatures = {
        "application/pdf": content.startswith(b"%PDF-"),
        "image/jpeg": content.startswith(b"\xff\xd8\xff"),
        "image/png": content.startswith(b"\x89PNG\r\n\x1a\n"),
        "text/csv": b"\x00" not in content,
        "text/plain": b"\x00" not in content,
    }
    if not signatures.get(media_type, False):
        raise MonitoringEvidenceError("File content does not match the declared media type")
    checksum = hashlib.sha256(content).hexdigest()
    attachment_id = str(uuid4())
    storage_key = f"{checksum[:2]}/{checksum}"
    root, _ = _paths()
    destination = root / "objects" / storage_key
    connection = _connect()
    try:
        # Serialize object creation with cleanup inventory/deletion.
        connection.execute("BEGIN IMMEDIATE")
        current_record = get_monitoring_record(plan_id)
        if plan_fingerprint(current_record) != expected_plan_fingerprint or not observation_exists(
            current_record
        ):
            raise MonitoringEvidenceConflict(
                "Monitoring plan changed during attachment registration; reload the plan and retry"
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            if hashlib.sha256(destination.read_bytes()).hexdigest() != checksum:
                raise MonitoringEvidenceError(
                    "Existing content-addressed object failed checksum verification"
                )
        else:
            temporary = destination.with_name(f".{checksum}.{uuid4().hex}.tmp")
            try:
                with temporary.open("xb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, destination)
            finally:
                if temporary.exists():
                    temporary.unlink()
        recorded_at = datetime.now(UTC).isoformat()
        connection.execute(
            """
            INSERT INTO observation_evidence
            (attachment_id, plan_id, indicator_id, observation_date, filename,
             media_type, byte_size, sha256, source_description, uploaded_by,
             recorded_at, storage_key)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                attachment_id,
                plan_id,
                indicator_id,
                observation_date,
                safe_name,
                media_type,
                len(content),
                checksum,
                source_description.strip(),
                uploaded_by.strip(),
                recorded_at,
                storage_key,
            ),
        )
        metadata = {
            "attachment_id": attachment_id,
            "plan_id": plan_id,
            "indicator_id": indicator_id,
            "observation_date": observation_date,
            "filename": safe_name,
            "media_type": media_type,
            "byte_size": len(content),
            "sha256": checksum,
            "source_description": source_description.strip(),
            "uploaded_by": uploaded_by.strip(),
            "recorded_at": recorded_at,
            "storage_key": storage_key,
        }
        metadata_json = _canonical(metadata)
        event_hash = _evidence_event_hash(
            attachment_id,
            "registered",
            metadata_json,
            "",
            recorded_at,
        )
        connection.execute(
            """
            INSERT INTO observation_evidence_events
            (attachment_id, event_type, metadata_json, previous_hash, event_hash, recorded_at)
            VALUES (?, 'registered', ?, '', ?, ?)
        """,
            (attachment_id, metadata_json, event_hash, recorded_at),
        )
        latest_record = get_monitoring_record(plan_id)
        if plan_fingerprint(latest_record) != expected_plan_fingerprint or not observation_exists(
            latest_record
        ):
            raise MonitoringEvidenceConflict(
                "Monitoring plan changed while attachment registration was being committed; retry against the latest version"
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return {
        "attachment_id": attachment_id,
        "plan_id": plan_id,
        "indicator_id": indicator_id,
        "observation_date": observation_date,
        "filename": safe_name,
        "media_type": media_type,
        "byte_size": len(content),
        "sha256": checksum,
        "source_description": source_description.strip(),
        "uploaded_by": uploaded_by.strip(),
        "evidence_status": "attached_not_independently_verified",
    }


def list_observation_attachments(
    plan_id: str,
    indicator_id: str,
    observation_date: str,
) -> list[dict[str, Any]]:
    """List attachment provenance with metadata-chain status for one observation."""
    connection = _connect()
    try:
        rows = connection.execute(
            """
            SELECT * FROM observation_evidence
            WHERE plan_id = ? AND indicator_id = ? AND observation_date = ?
            ORDER BY recorded_at, attachment_id
        """,
            (plan_id, indicator_id, observation_date),
        ).fetchall()
        event_rows = connection.execute(
            "SELECT * FROM observation_evidence_events WHERE attachment_id IN "
            "(SELECT attachment_id FROM observation_evidence "
            "WHERE plan_id = ? AND indicator_id = ? AND observation_date = ?) "
            "ORDER BY attachment_id, event_id",
            (plan_id, indicator_id, observation_date),
        ).fetchall()
    finally:
        connection.close()
    events_by_attachment: dict[str, list[Any]] = {}
    for event in event_rows:
        events_by_attachment.setdefault(event["attachment_id"], []).append(event)
    visible_fields = (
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
    )
    return [
        {
            **{key: row[key] for key in visible_fields},
            "evidence_status": "attached_not_independently_verified",
            "metadata_integrity_status": _metadata_chain_status(
                row,
                events_by_attachment.get(row["attachment_id"], []),
            ),
        }
        for row in rows
    ]


def list_plan_observation_attachments(plan_id: str) -> list[dict[str, Any]]:
    """List all registered attachment metadata for one plan, including orphaned links."""
    connection = _connect()
    try:
        rows = connection.execute(
            """
            SELECT attachment_id, plan_id, indicator_id, observation_date,
                   filename, media_type, byte_size, sha256, source_description,
                   uploaded_by, recorded_at
            FROM observation_evidence
            WHERE plan_id = ?
            ORDER BY indicator_id, observation_date, recorded_at, attachment_id
        """,
            (plan_id,),
        ).fetchall()
    finally:
        connection.close()
    return [{**dict(row), "evidence_status": "attached_not_independently_verified"} for row in rows]


def read_observation_attachment(attachment_id: str) -> tuple[dict[str, Any], bytes] | None:
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM observation_evidence WHERE attachment_id = ?",
            (attachment_id,),
        ).fetchone()
        if row is None:
            return None
        events = connection.execute(
            "SELECT * FROM observation_evidence_events WHERE attachment_id = ? ORDER BY event_id",
            (attachment_id,),
        ).fetchall()
        if _metadata_chain_status(row, events) != "intact":
            raise MonitoringEvidenceError(
                "Stored attachment metadata history failed integrity verification"
            )
    finally:
        connection.close()
    root, _ = _paths()
    path = root / "objects" / row["storage_key"]
    if not path.is_file():
        raise MonitoringEvidenceError("Stored attachment object is missing")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != row["sha256"]:
        raise MonitoringEvidenceError("Stored attachment checksum verification failed")
    metadata = {
        key: row[key]
        for key in (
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
        )
    }
    metadata["evidence_status"] = "attached_not_independently_verified"
    return metadata, content


def _metadata_chain_status(row: Any, events: list[Any]) -> str:
    if not events:
        return "missing_event"
    previous_hash = ""
    latest_metadata: dict[str, Any] | None = None
    for event in events:
        try:
            metadata_json = event["metadata_json"]
            metadata = json.loads(metadata_json)
        except (TypeError, json.JSONDecodeError):
            return "invalid_event"
        if (
            event["attachment_id"] != row["attachment_id"]
            or event["previous_hash"] != previous_hash
            or event["event_type"] != "registered"
        ):
            return "invalid_event"
        expected_hash = _evidence_event_hash(
            event["attachment_id"],
            event["event_type"],
            metadata_json,
            event["previous_hash"],
            event["recorded_at"],
        )
        if expected_hash != event["event_hash"]:
            return "invalid_event"
        previous_hash = expected_hash
        latest_metadata = metadata
    if latest_metadata != _evidence_metadata(row):
        return "metadata_mismatch"
    return "intact"


def verify_observation_evidence_history(attachment_id: str) -> bool:
    """Verify the append-only metadata event chain and current attachment row."""
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM observation_evidence WHERE attachment_id = ?",
            (attachment_id,),
        ).fetchone()
        if row is None:
            return False
        events = connection.execute(
            "SELECT * FROM observation_evidence_events WHERE attachment_id = ? ORDER BY event_id",
            (attachment_id,),
        ).fetchall()
        return _metadata_chain_status(row, events) == "intact"
    finally:
        connection.close()


def build_evidence_integrity_report() -> dict[str, Any]:
    """Report attachment integrity and observation coverage without judging evidence quality."""
    from collections import Counter

    from heatadapt.monitoring_store import list_monitoring_records

    root, _ = _paths()
    connection = _connect()
    try:
        rows = connection.execute("""
            SELECT attachment_id, plan_id, indicator_id, observation_date,
                   filename, media_type, byte_size, sha256, source_description,
                   uploaded_by, recorded_at, storage_key
            FROM observation_evidence
            ORDER BY plan_id, indicator_id, observation_date, recorded_at
        """).fetchall()
        event_rows = connection.execute(
            "SELECT * FROM observation_evidence_events ORDER BY attachment_id, event_id"
        ).fetchall()
    finally:
        connection.close()

    events_by_attachment: dict[str, list[Any]] = {}
    for event in event_rows:
        events_by_attachment.setdefault(event["attachment_id"], []).append(event)
    records = list_monitoring_records()
    observation_refs: set[tuple[str, str, str]] = set()
    pending_review = 0
    rejected_observations = 0
    verified_observations = 0
    for record in records:
        plan_id = record["plan_id"]
        for indicator in record["manifest"]["indicators"]:
            for observation in indicator["observations"]:
                observation_refs.add((plan_id, indicator["indicator_id"], observation["date"]))
                status = observation["verification_status"]
                pending_review += status == "recorded_unverified"
                rejected_observations += status == "rejected"
                verified_observations += status == "verified"

    attachments_by_ref: dict[tuple[str, str, str], int] = {}
    checksum_counts = Counter(row["sha256"] for row in rows)
    attachment_checks: list[dict[str, Any]] = []
    missing_objects = 0
    checksum_failures = 0
    unsupported_types = 0
    orphan_attachments = 0
    missing_metadata_events = 0
    metadata_chain_failures = 0
    metadata_mismatches = 0
    row_attachment_ids = {row["attachment_id"] for row in rows}
    orphan_events = len(
        {
            event["attachment_id"]
            for event in event_rows
            if event["attachment_id"] not in row_attachment_ids
        }
    )
    duplicate_files = sum(count - 1 for count in checksum_counts.values() if count > 1)
    for row in rows:
        reference = (row["plan_id"], row["indicator_id"], row["observation_date"])
        attachments_by_ref[reference] = attachments_by_ref.get(reference, 0) + 1
        path = root / "objects" / row["storage_key"]
        integrity = "intact"
        if row["media_type"] not in ALLOWED_TYPES or Path(
            row["filename"]
        ).suffix.lower() not in ALLOWED_TYPES.get(row["media_type"], set()):
            integrity = "unsupported_type"
            unsupported_types += 1
        elif not path.is_file():
            integrity = "missing_object"
            missing_objects += 1
        elif hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            integrity = "checksum_mismatch"
            checksum_failures += 1
        if reference not in observation_refs:
            orphan_attachments += 1
        metadata_status = _metadata_chain_status(
            row,
            events_by_attachment.get(row["attachment_id"], []),
        )
        missing_metadata_events += metadata_status == "missing_event"
        metadata_chain_failures += metadata_status == "invalid_event"
        metadata_mismatches += metadata_status == "metadata_mismatch"
        attachment_checks.append(
            {
                "attachment_id": row["attachment_id"],
                "metadata_integrity_status": metadata_status,
                "plan_id": row["plan_id"],
                "indicator_id": row["indicator_id"],
                "observation_date": row["observation_date"],
                "filename": row["filename"],
                "media_type": row["media_type"],
                "byte_size": row["byte_size"],
                "sha256": row["sha256"],
                "integrity_status": integrity,
                "duplicate_checksum": checksum_counts[row["sha256"]] > 1,
                "observation_reference_exists": reference in observation_refs,
                "evidence_status": "attached_not_independently_verified",
            }
        )

    missing_attachment_refs = sorted(observation_refs - set(attachments_by_ref))
    return {
        "report_type": "monitoring_evidence_integrity",
        "status": "review_required",
        "generated_at": datetime.now(UTC).isoformat(),
        "scope": {
            "monitoring_plans": len(records),
            "observations": len(observation_refs),
            "attachments": len(rows),
        },
        "attachment_integrity": {
            "intact": sum(item["integrity_status"] == "intact" for item in attachment_checks),
            "missing_objects": missing_objects,
            "checksum_failures": checksum_failures,
            "unsupported_types": unsupported_types,
            "duplicate_files": duplicate_files,
            "orphan_attachments": orphan_attachments,
            "missing_metadata_events": missing_metadata_events,
            "metadata_chain_failures": metadata_chain_failures,
            "metadata_mismatches": metadata_mismatches,
            "orphan_events": orphan_events,
        },
        "observation_coverage": {
            "observations_without_attachments": len(missing_attachment_refs),
            "observations_with_attachments": len(observation_refs) - len(missing_attachment_refs),
            "observations_awaiting_measurement_review": pending_review,
            "verified_observations": verified_observations,
            "rejected_observations": rejected_observations,
            "observations_without_attachments_refs": [
                {"plan_id": plan, "indicator_id": indicator, "observation_date": date}
                for plan, indicator, date in missing_attachment_refs
            ],
        },
        "attachments": attachment_checks,
        "interpretation_limits": [
            "Missing attachments are a documentation coverage signal, not proof that a measurement is invalid.",
            "Duplicate checksums indicate identical bytes, not necessarily duplicate observations or fraudulent evidence.",
            "Checksum integrity confirms byte equality with the registered digest, not source authenticity or measurement accuracy.",
            "Metadata event hashes expose ordinary row tampering but are not anchored outside this SQLite database and are not tamper-proof against database replacement.",
            "Measurement verification status is reported separately from attachment integrity.",
            "This report does not assess intervention effectiveness or health outcomes.",
        ],
    }


def capture_plan_evidence_snapshot(
    plan_id: str,
    plan_snapshot_id: str,
    observation_refs: set[tuple[str, str]],
) -> dict[str, Any]:
    """Capture one plan's evidence metadata and bytes for a reproducible report.

    SQLite rows and metadata events share one read transaction. File objects are
    outside SQLite, so each object is read once and its captured bytes are hashed.
    The returned bytes are the exact bytes a caller should archive or report.
    """
    from collections import Counter

    root, _database = _paths()
    connection = _connect()
    try:
        connection.execute("BEGIN")
        rows = connection.execute(
            """SELECT attachment_id, plan_id, indicator_id, observation_date,
                      filename, media_type, byte_size, sha256, source_description,
                      uploaded_by, recorded_at, storage_key
               FROM observation_evidence WHERE plan_id = ?
               ORDER BY indicator_id, observation_date, recorded_at, attachment_id""",
            (plan_id,),
        ).fetchall()
        event_rows = connection.execute(
            """SELECT events.* FROM observation_evidence_events AS events
               INNER JOIN observation_evidence AS attachments
                   ON attachments.attachment_id = events.attachment_id
               WHERE attachments.plan_id = ?
               ORDER BY events.attachment_id, events.event_id""",
            (plan_id,),
        ).fetchall()
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    events_by_attachment: dict[str, list[Any]] = {}
    for event in event_rows:
        events_by_attachment.setdefault(event["attachment_id"], []).append(event)

    captured: list[dict[str, Any]] = []
    checksum_counts = Counter(row["sha256"] for row in rows)
    captured_bytes_total = 0
    for row in rows:
        metadata = {
            key: row[key]
            for key in (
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
            )
        }
        metadata["evidence_status"] = "attached_not_independently_verified"
        attachment_events = events_by_attachment.get(row["attachment_id"], [])
        metadata_status = _metadata_chain_status(row, attachment_events)
        content: bytes | None = None
        captured_content_sha256: str | None = None
        content_status = "intact"
        if row["media_type"] not in ALLOWED_TYPES or Path(
            row["filename"]
        ).suffix.lower() not in ALLOWED_TYPES.get(row["media_type"], set()):
            content_status = "unsupported_type"
        elif captured_bytes_total + row["byte_size"] > MAX_EVIDENCE_SNAPSHOT_BYTES:
            content_status = "capture_limit_exceeded"
        else:
            object_path = root / "objects" / row["storage_key"]
            try:
                chunks: list[bytes] = []
                total = 0
                digest = hashlib.sha256()
                complete_read = True
                with object_path.open("rb") as stream:
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > MAX_ATTACHMENT_BYTES:
                            content_status = "oversized_object"
                            complete_read = False
                            break
                        digest.update(chunk)
                        chunks.append(chunk)
                if complete_read:
                    captured_content_sha256 = digest.hexdigest()
                if content_status == "intact":
                    content = b"".join(chunks)
                    captured_bytes_total += len(content)
                    if total != row["byte_size"] or captured_content_sha256 != row["sha256"]:
                        content_status = "checksum_mismatch"
                        content = None
            except FileNotFoundError:
                content_status = "missing_object"
            except OSError:
                content_status = "unreadable_object"

        captured.append(
            {
                **metadata,
                "metadata_integrity_status": metadata_status,
                "metadata_event_count": len(attachment_events),
                "metadata_event_hashes": [event["event_hash"] for event in attachment_events],
                "integrity_status": content_status,
                "captured_content_sha256": captured_content_sha256,
                "duplicate_checksum": checksum_counts[row["sha256"]] > 1,
                "observation_reference_exists": (
                    (row["indicator_id"], row["observation_date"]) in observation_refs
                ),
                "content_bytes": content,
            }
        )

    identity_rows = [
        {
            key: item[key]
            for key in (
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
        }
        for item in captured
    ]
    evidence_snapshot_id = hashlib.sha256(
        _canonical({"plan_id": plan_id, "attachments": identity_rows}).encode("utf-8")
    ).hexdigest()
    report_snapshot_id = hashlib.sha256(
        _canonical(
            {
                "plan_snapshot_id": plan_snapshot_id,
                "evidence_snapshot_id": evidence_snapshot_id,
            }
        ).encode("utf-8")
    ).hexdigest()
    return {
        "plan_id": plan_id,
        "plan_snapshot_id": plan_snapshot_id,
        "evidence_snapshot_id": evidence_snapshot_id,
        "report_snapshot_id": report_snapshot_id,
        "captured_at": datetime.now(UTC).isoformat(),
        "attachments": captured,
        "counts": {
            "attachments": len(captured),
            "intact": sum(item["integrity_status"] == "intact" for item in captured),
            "missing_objects": sum(
                item["integrity_status"] == "missing_object" for item in captured
            ),
            "checksum_failures": sum(
                item["integrity_status"] == "checksum_mismatch" for item in captured
            ),
            "unsupported_types": sum(
                item["integrity_status"] == "unsupported_type" for item in captured
            ),
            "unreadable_objects": sum(
                item["integrity_status"] == "unreadable_object" for item in captured
            ),
            "oversized_objects": sum(
                item["integrity_status"] == "oversized_object" for item in captured
            ),
            "capture_limit_exceeded": sum(
                item["integrity_status"] == "capture_limit_exceeded" for item in captured
            ),
            "metadata_issues": sum(
                item["metadata_integrity_status"] != "intact" for item in captured
            ),
            "duplicate_files": sum(item["duplicate_checksum"] for item in captured),
            "orphan_attachments": sum(
                not item["observation_reference_exists"] for item in captured
            ),
        },
        "limitations": [
            "Attachment metadata and event history were captured in one evidence-database read transaction.",
            "File objects are stored outside SQLite and are verified from the bytes captured for this report.",
            "The plan database and evidence database do not share an atomic transaction.",
            "Checksums establish byte integrity, not source authenticity, authorship or measurement truth.",
        ],
    }


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def create_evidence_backup(destination: str | Path) -> dict[str, Any]:
    """Create a self-contained evidence-store backup and checksum manifest."""
    root, database = _paths()
    target = Path(destination).resolve()
    if target.exists():
        raise MonitoringEvidenceError("Backup destination already exists")
    if target == root.resolve() or root.resolve() in target.parents:
        raise MonitoringEvidenceError("Backup destination must be outside the live evidence store")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    temporary.mkdir()
    connection = _connect()
    try:
        # Finalize any schema initialization before taking the writer lock.
        connection.commit()
        # Reserve the evidence database for this complete snapshot window.
        # A separate read connection performs the online backup while this
        # connection prevents metadata writers and cleanup from changing the
        # object inventory.
        connection.execute("BEGIN IMMEDIATE")
        backup_db = temporary / "evidence.sqlite3"
        snapshot_connection = sqlite3.connect(database, timeout=10)
        backup_connection = sqlite3.connect(backup_db)
        try:
            snapshot_connection.backup(backup_connection)
        finally:
            backup_connection.close()
            snapshot_connection.close()

        objects = root / "objects"
        if objects.exists():
            shutil.copytree(objects, temporary / "objects", symlinks=True)
        entries: list[dict[str, Any]] = []
        for path in sorted(temporary.rglob("*")):
            if path.is_symlink():
                raise MonitoringEvidenceError("Backup contains an unexpected symbolic link")
            if not path.is_file():
                continue
            digest, size = _sha256_file(path)
            entries.append(
                {
                    "path": path.relative_to(temporary).as_posix(),
                    "sha256": digest,
                    "byte_size": size,
                }
            )
        manifest = {
            "schema_version": "1.0",
            "backup_type": "monitoring_evidence_store",
            "created_at": datetime.now(UTC).isoformat(),
            "file_count": len(entries),
            "files": entries,
            "limitations": [
                "The evidence SQLite database is copied with SQLite's online backup API.",
                "Object files are copied while evidence metadata writers are blocked.",
                "The monitoring-plan database is separate and is not included.",
                "This backup does not establish authenticity or off-site durability.",
            ],
        }
        manifest_path = temporary / "BACKUP-MANIFEST.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        connection.commit()
        os.replace(temporary, target)
    except Exception:
        connection.rollback()
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    finally:
        connection.close()
    return {
        "status": "backup_created",
        "backup_path": str(target),
        "manifest_path": str(target / "BACKUP-MANIFEST.json"),
        "file_count": len(entries),
        "total_bytes": sum(item["byte_size"] for item in entries),
    }


def verify_evidence_backup(backup_path: str | Path) -> dict[str, Any]:
    """Verify backup file inventory, byte counts and SHA-256 checksums."""
    root = Path(backup_path).resolve()
    manifest_path = root / "BACKUP-MANIFEST.json"
    if not root.is_dir() or not manifest_path.is_file():
        raise MonitoringEvidenceError("Backup directory or manifest is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise MonitoringEvidenceError(f"Backup manifest is unreadable: {error}") from error
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != "1.0"
        or manifest.get("backup_type") != "monitoring_evidence_store"
        or not isinstance(manifest.get("files"), list)
    ):
        raise MonitoringEvidenceError("Backup manifest schema or backup type is invalid")
    created_at = manifest.get("created_at")
    if (
        not isinstance(created_at, str)
        or not created_at
        or not isinstance(manifest.get("file_count"), int)
        or isinstance(manifest.get("file_count"), bool)
        or manifest.get("file_count") != len(manifest["files"])
    ):
        raise MonitoringEvidenceError("Backup manifest metadata is invalid")
    try:
        created_timestamp = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError as error:
        raise MonitoringEvidenceError("Backup manifest creation time is invalid") from error
    if created_timestamp.tzinfo is None or created_timestamp.utcoffset() is None:
        raise MonitoringEvidenceError("Backup manifest creation time must include a timezone")
    expected: dict[str, dict[str, Any]] = {}
    for entry in manifest["files"]:
        if not isinstance(entry, dict):
            raise MonitoringEvidenceError("Backup manifest contains an invalid file entry")
        relative = entry.get("path")
        if (
            not isinstance(relative, str)
            or not relative
            or relative.startswith("/")
            or "\\\\" in relative
            or any(part in {"", ".", ".."} for part in relative.split("/"))
            or relative in expected
            or not (
                relative == "evidence.sqlite3"
                or re.fullmatch(r"objects/[0-9a-f]{2}/[0-9a-f]{64}", relative)
            )
            or not isinstance(entry.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
            or not isinstance(entry.get("byte_size"), int)
            or entry["byte_size"] < 0
        ):
            raise MonitoringEvidenceError("Backup manifest contains an unsafe or invalid path")
        expected[relative] = entry
    symlinks = sorted(
        path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_symlink()
    )
    actual = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name != "BACKUP-MANIFEST.json" and not path.is_symlink()
    }
    missing = sorted(set(expected) - actual)
    if "evidence.sqlite3" not in expected:
        missing.append("evidence.sqlite3")
    unexpected = sorted((actual - set(expected)) | set(symlinks))
    mismatches: list[dict[str, Any]] = []
    for relative in sorted(set(expected) & actual):
        path = root / relative
        digest, size = _sha256_file(path)
        entry = expected[relative]
        if digest != entry["sha256"] or size != entry["byte_size"]:
            mismatches.append(
                {
                    "path": relative,
                    "expected_sha256": entry["sha256"],
                    "actual_sha256": digest,
                    "expected_byte_size": entry["byte_size"],
                    "actual_byte_size": size,
                }
            )
    database_path = root / "evidence.sqlite3"
    database_check = "missing"
    if database_path.is_file():
        check = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
        try:
            result = check.execute("PRAGMA integrity_check").fetchone()
            database_check = str(result[0]) if result else "no_result"
        finally:
            check.close()
    valid = (
        not missing
        and not unexpected
        and not mismatches
        and database_check == "ok"
        and manifest.get("file_count") == len(expected)
    )
    return {
        "status": "verified" if valid else "hold",
        "backup_path": str(root),
        "manifest_file_count": len(expected),
        "missing_files": missing,
        "unexpected_files": unexpected,
        "symbolic_links": symlinks,
        "checksum_or_size_mismatches": mismatches,
        "sqlite_integrity_check": database_check,
        "limitations": [
            "A verified backup passed inventory, checksum, size and SQLite structural checks.",
            "Verification does not prove source authenticity, backup completeness outside this store, or restore success.",
            "The separate monitoring-plan database is not included.",
            "Perform a controlled restore drill before relying on this backup for disaster recovery.",
        ],
    }


def _attachment_observation_link_status(
    rows: list[Any],
    monitoring_database_path: str | Path | None,
) -> dict[str, Any]:
    """Verify attachment references and the complete monitoring event chains."""
    if not rows:
        return {
            "status": "consistent",
            "monitoring_database": None,
            "attachments_checked": 0,
            "missing_plans": [],
            "missing_observations": [],
            "invalid_manifests": [],
            "history_checks": [],
            "orphan_event_plans": [],
            "monitoring_plans_checked": 0,
            "monitoring_events_checked": 0,
            "monitoring_snapshot_sha256": hashlib.sha256(b"{}").hexdigest(),
        }
    configured = os.getenv("HEATADAPT_MONITORING_DB")
    candidate = (
        Path(monitoring_database_path)
        if monitoring_database_path is not None
        else Path(configured)
        if configured
        else PROJECT_ROOT / "data" / "intervention_monitoring.sqlite3"
    )
    if not candidate.is_file():
        return {
            "status": "not_assessed",
            "monitoring_database": str(candidate),
            "attachments_checked": 0,
            "missing_plans": [],
            "missing_observations": [],
            "invalid_manifests": [],
            "history_checks": [],
            "orphan_event_plans": [],
            "monitoring_plans_checked": 0,
            "monitoring_events_checked": 0,
            "monitoring_snapshot_sha256": None,
        }
    connection = sqlite3.connect(f"file:{candidate.resolve()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("BEGIN")
        table_names = {
            item["name"]
            for item in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        required_tables = {"monitoring_records", "monitoring_events"}
        if not required_tables.issubset(table_names):
            return {
                "status": "invalid_monitoring_database",
                "monitoring_database": str(candidate),
                "attachments_checked": 0,
                "missing_plans": [],
                "missing_observations": [],
                "invalid_manifests": ["monitoring records or event table missing"],
                "history_checks": [],
                "orphan_event_plans": [],
                "monitoring_plans_checked": 0,
                "monitoring_events_checked": 0,
                "monitoring_snapshot_sha256": None,
            }
        record_columns = {
            item["name"]
            for item in connection.execute("PRAGMA table_info(monitoring_records)").fetchall()
        }
        event_columns = {
            item["name"]
            for item in connection.execute("PRAGMA table_info(monitoring_events)").fetchall()
        }
        if not {
            "plan_id",
            "current_version",
            "current_hash",
            "manifest_json",
            "assessment_json",
        }.issubset(record_columns):
            raise MonitoringEvidenceError(
                "Monitoring record table is missing history verification columns"
            )
        if not {
            "plan_id",
            "version",
            "action",
            "manifest_json",
            "assessment_json",
            "previous_hash",
            "event_hash",
            "recorded_at",
        }.issubset(event_columns):
            raise MonitoringEvidenceError(
                "Monitoring event table is missing required history columns"
            )
        plan_ids = sorted({row["plan_id"] for row in rows})
        records = {}
        event_groups: dict[str, list[Any]] = {}
        snapshot_plans: list[dict[str, Any]] = []
        for plan_id in plan_ids:
            record = connection.execute(
                "SELECT * FROM monitoring_records WHERE plan_id = ?", (plan_id,)
            ).fetchone()
            if record is not None:
                records[plan_id] = record
            event_groups[plan_id] = connection.execute(
                """SELECT version, action, manifest_json, assessment_json,
                          previous_hash, event_hash, recorded_at
                   FROM monitoring_events WHERE plan_id = ? ORDER BY version""",
                (plan_id,),
            ).fetchall()
            snapshot_plans.append(
                {
                    "plan_id": plan_id,
                    "record": dict(records[plan_id]) if plan_id in records else None,
                    "events": [dict(event) for event in event_groups[plan_id]],
                }
            )
        orphan_events = connection.execute(
            """SELECT DISTINCT event.plan_id FROM monitoring_events AS event
               LEFT JOIN monitoring_records AS record ON record.plan_id = event.plan_id
               WHERE record.plan_id IS NULL ORDER BY event.plan_id"""
        ).fetchall()
    finally:
        connection.close()

    monitoring_snapshot_sha256 = hashlib.sha256(
        _canonical(
            {
                "plans": snapshot_plans,
                "orphan_event_plans": [item["plan_id"] for item in orphan_events],
            }
        ).encode("utf-8")
    ).hexdigest()
    missing_plans: list[str] = []
    missing_observations: list[dict[str, str]] = []
    invalid_manifests: list[str] = []
    history_checks: list[dict[str, Any]] = []
    for plan_id in plan_ids:
        record = records.get(plan_id)
        events = event_groups.get(plan_id, [])
        if record is None:
            missing_plans.append(plan_id)
            history_checks.append(
                {"plan_id": plan_id, "status": "missing_record", "events_checked": 0}
            )
            continue
        previous_hash = ""
        valid = bool(events)
        last_manifest: dict[str, Any] | None = None
        last_assessment: dict[str, Any] | None = None
        failure_reason = None
        for expected_version, event in enumerate(events, start=1):
            try:
                manifest = json.loads(event["manifest_json"])
                assessment = json.loads(event["assessment_json"])
                if not isinstance(manifest, dict) or not isinstance(assessment, dict):
                    raise ValueError("event payloads must be JSON objects")
                if event["version"] != expected_version or event["previous_hash"] != previous_hash:
                    raise ValueError("event sequence or previous-hash link is invalid")
                payload = {
                    "plan_id": plan_id,
                    "version": expected_version,
                    "action": event["action"],
                    "manifest_json": _canonical(manifest),
                    "assessment_json": _canonical(assessment),
                    "previous_hash": previous_hash,
                    "recorded_at": event["recorded_at"],
                }
                expected_hash = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
                if expected_hash != event["event_hash"]:
                    raise ValueError("event hash mismatch")
                previous_hash = expected_hash
                last_manifest, last_assessment = manifest, assessment
            except (TypeError, ValueError, json.JSONDecodeError) as error:
                valid = False
                failure_reason = str(error)
                break
        try:
            current_manifest = json.loads(record["manifest_json"])
            current_assessment = json.loads(record["assessment_json"])
        except (TypeError, ValueError, json.JSONDecodeError):
            current_manifest, current_assessment = None, None
        if (
            not valid
            or record["current_version"] != len(events)
            or record["current_hash"] != previous_hash
            or last_manifest != current_manifest
            or last_assessment != current_assessment
        ):
            valid = False
            failure_reason = (
                failure_reason or "current record does not match verified event-chain head"
            )
        history_checks.append(
            {
                "plan_id": plan_id,
                "status": "intact" if valid else "failed",
                "events_checked": len(events),
                "failure_reason": failure_reason,
            }
        )
        if current_manifest is None or current_manifest.get("plan_id") != plan_id:
            invalid_manifests.append(plan_id)
            continue
        indicators = current_manifest.get("indicators")
        for attachment in (item for item in rows if item["plan_id"] == plan_id):
            indicator = (
                next(
                    (
                        item
                        for item in indicators
                        if isinstance(item, dict)
                        and item.get("indicator_id") == attachment["indicator_id"]
                    ),
                    None,
                )
                if isinstance(indicators, list)
                else None
            )
            observations = indicator.get("observations") if indicator else None
            exists = isinstance(observations, list) and any(
                isinstance(item, dict) and item.get("date") == attachment["observation_date"]
                for item in observations
            )
            if not exists:
                missing_observations.append(
                    {
                        "attachment_id": attachment["attachment_id"],
                        "plan_id": plan_id,
                        "indicator_id": attachment["indicator_id"],
                        "observation_date": attachment["observation_date"],
                    }
                )
    status = (
        "consistent"
        if not missing_plans
        and not missing_observations
        and not invalid_manifests
        and all(item["status"] == "intact" for item in history_checks)
        and not orphan_events
        else "review_required"
    )
    return {
        "status": status,
        "monitoring_database": str(candidate),
        "attachments_checked": len(rows),
        "missing_plans": sorted(missing_plans),
        "missing_observations": missing_observations,
        "invalid_manifests": sorted(set(invalid_manifests)),
        "history_checks": history_checks,
        "orphan_event_plans": [item["plan_id"] for item in orphan_events],
        "monitoring_plans_checked": len(plan_ids),
        "monitoring_events_checked": sum(len(items) for items in event_groups.values()),
        "monitoring_snapshot_sha256": monitoring_snapshot_sha256,
    }


def assess_evidence_backup_recovery(
    backup_path: str | Path, monitoring_database_path: str | Path | None = None
) -> dict[str, Any]:
    """Assess whether a verified evidence backup is ready for an isolated restore drill."""
    root = Path(backup_path).resolve()
    inventory = verify_evidence_backup(root)
    report: dict[str, Any] = {
        "report_type": "monitoring_evidence_backup_recovery",
        "backup_verification": inventory,
        "attachment_count": 0,
        "metadata_chains_intact": 0,
        "metadata_chain_failures": [],
        "orphan_metadata_event_attachments": [],
        "objects_intact": 0,
        "object_failures": [],
        "unreferenced_object_files": [],
        "unreferenced_object_bytes": 0,
    }
    if inventory["status"] != "verified":
        report["status"] = "hold"
        report["limitations"] = [
            "Backup inventory, file checksums, sizes or SQLite integrity checks failed.",
            "No restore readiness is inferred from a failed backup verification.",
        ]
        return report
    database_path = root / "evidence.sqlite3"
    connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        required = {"observation_evidence", "observation_evidence_events"}
        if not required.issubset(tables):
            raise MonitoringEvidenceError(
                "Backup database is missing required evidence metadata tables"
            )
        rows = connection.execute(
            "SELECT * FROM observation_evidence ORDER BY attachment_id"
        ).fetchall()
        events = connection.execute(
            "SELECT * FROM observation_evidence_events ORDER BY attachment_id, event_id"
        ).fetchall()
    except sqlite3.Error as error:
        raise MonitoringEvidenceError(
            f"Could not inspect backup evidence database: {error}"
        ) from error
    finally:
        connection.close()
    grouped: dict[str, list[Any]] = {}
    for event in events:
        grouped.setdefault(event["attachment_id"], []).append(event)
    row_ids = {row["attachment_id"] for row in rows}
    orphan_ids = sorted(set(grouped) - row_ids)
    report["attachment_count"] = len(rows)
    report["orphan_metadata_event_attachments"] = orphan_ids
    referenced_storage_keys = {row["storage_key"] for row in rows}
    objects_root = root / "objects"
    if objects_root.is_dir():
        for object_path in sorted(objects_root.rglob("*")):
            if object_path.is_symlink() or not object_path.is_file():
                continue
            storage_key = object_path.relative_to(objects_root).as_posix()
            if storage_key not in referenced_storage_keys:
                report["unreferenced_object_files"].append(storage_key)
                report["unreferenced_object_bytes"] += object_path.stat().st_size
    for row in rows:
        chain_status = _metadata_chain_status(row, grouped.get(row["attachment_id"], []))
        if chain_status == "intact":
            report["metadata_chains_intact"] += 1
        else:
            report["metadata_chain_failures"].append(
                {
                    "attachment_id": row["attachment_id"],
                    "status": chain_status,
                }
            )
        key = row["storage_key"]
        if (
            not isinstance(key, str)
            or key.startswith("/")
            or "\\\\" in key
            or any(part in {"", ".", ".."} for part in key.split("/"))
        ):
            report["object_failures"].append(
                {
                    "attachment_id": row["attachment_id"],
                    "reason": "unsafe_storage_key",
                }
            )
            continue
        object_path = root / "objects" / key
        if not object_path.is_file() or object_path.is_symlink():
            report["object_failures"].append(
                {
                    "attachment_id": row["attachment_id"],
                    "reason": "missing_or_unsafe_object",
                }
            )
            continue
        digest, size = _sha256_file(object_path)
        if digest != row["sha256"] or size != row["byte_size"]:
            report["object_failures"].append(
                {
                    "attachment_id": row["attachment_id"],
                    "reason": "checksum_or_size_mismatch",
                }
            )
            continue
        report["objects_intact"] += 1
    report["observation_link_assessment"] = _attachment_observation_link_status(
        rows, monitoring_database_path
    )
    ready = (
        report["observation_link_assessment"]["status"] == "consistent"
        and not report["metadata_chain_failures"]
        and not report["orphan_metadata_event_attachments"]
        and not report["object_failures"]
        and report["metadata_chains_intact"] == len(rows)
        and report["objects_intact"] == len(rows)
    )
    report["status"] = "ready_for_staged_restore" if ready else "hold"
    report["recovery_summary"] = {
        "overall_status": report["status"],
        "evidence_backup_status": inventory["status"],
        "attachment_count": report["attachment_count"],
        "attachment_objects_intact": report["objects_intact"],
        "attachment_metadata_chains_intact": report["metadata_chains_intact"],
        "unreferenced_object_count": len(report["unreferenced_object_files"]),
        "unreferenced_object_bytes": report["unreferenced_object_bytes"],
        "monitoring_link_status": report["observation_link_assessment"]["status"],
        "monitoring_plans_checked": report["observation_link_assessment"][
            "monitoring_plans_checked"
        ],
        "monitoring_events_checked": report["observation_link_assessment"][
            "monitoring_events_checked"
        ],
        "monitoring_snapshot_sha256": report["observation_link_assessment"][
            "monitoring_snapshot_sha256"
        ],
    }
    report["limitations"] = [
        "Readiness covers evidence-store backup integrity, attachment metadata chains and stored objects.",
        "This assessment does not perform a restore or activate the backup.",
        "The separate monitoring-plan database is read-only and is not included in the evidence backup.",
        "The monitoring snapshot digest identifies checked records and events; it is not a digital signature.",
        "The evidence backup and monitoring database snapshot are captured separately, not as one atomic cross-database transaction.",
        "Unreferenced object files are reported separately. They are not required by an attachment record and should be reviewed before cleanup.",
        "Concurrent writes between the two captures can create timing differences; repeat assessment during a controlled write freeze before recovery.",
        "A ready status does not prove authenticity, off-site durability or application-level recovery.",
    ]
    return report


def restore_evidence_backup_to_staging(
    backup_path: str | Path,
    destination: str | Path,
    monitoring_database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Restore a verified evidence backup into a new isolated staging directory."""
    source = Path(backup_path).resolve()
    target = Path(destination).resolve()
    if target.exists():
        raise MonitoringEvidenceError("Restore destination already exists")
    if target == source or source in target.parents or target in source.parents:
        raise MonitoringEvidenceError("Restore source and destination must be separate directories")
    try:
        verification = verify_evidence_backup(source)
    except MonitoringEvidenceError as error:
        raise MonitoringEvidenceError(
            f"Backup verification failed; restore was not started: {error}"
        ) from error
    if verification["status"] != "verified":
        raise MonitoringEvidenceError("Backup verification failed; restore was not started")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{uuid4().hex}.restore")
    try:
        shutil.copytree(source, temporary, symlinks=True)
        staged_verification = verify_evidence_backup(temporary)
        if staged_verification["status"] != "verified":
            raise MonitoringEvidenceError("Staged restore failed checksum verification")
        database_path = temporary / "evidence.sqlite3"
        connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        try:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            required_columns = {
                "observation_evidence": {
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
                    "storage_key",
                },
                "observation_evidence_events": {
                    "event_id",
                    "attachment_id",
                    "event_type",
                    "metadata_json",
                    "previous_hash",
                    "event_hash",
                    "recorded_at",
                },
            }
            missing_tables = sorted(set(required_columns) - tables)
            if missing_tables:
                raise MonitoringEvidenceError(
                    "Restored evidence database is missing required tables: "
                    + ", ".join(missing_tables)
                )
            for table, expected_columns in required_columns.items():
                actual_columns = {
                    column["name"]
                    for column in connection.execute(f"PRAGMA table_info({table})").fetchall()
                }
                missing_columns = sorted(expected_columns - actual_columns)
                if missing_columns:
                    raise MonitoringEvidenceError(
                        f"Restored evidence table {table} is missing required columns: "
                        + ", ".join(missing_columns)
                    )
            rows = connection.execute(
                "SELECT * FROM observation_evidence ORDER BY attachment_id"
            ).fetchall()
            events = connection.execute(
                "SELECT * FROM observation_evidence_events ORDER BY attachment_id, event_id"
            ).fetchall()
        finally:
            connection.close()
        referenced_storage_keys = {row["storage_key"] for row in rows}
        unreferenced_object_files: list[str] = []
        unreferenced_object_bytes = 0
        objects_root = temporary / "objects"
        if objects_root.is_dir():
            for object_path in sorted(objects_root.rglob("*")):
                if object_path.is_symlink() or not object_path.is_file():
                    continue
                storage_key = object_path.relative_to(objects_root).as_posix()
                if storage_key not in referenced_storage_keys:
                    unreferenced_object_files.append(storage_key)
                    unreferenced_object_bytes += object_path.stat().st_size
        events_by_attachment: dict[str, list[Any]] = {}
        for event in events:
            events_by_attachment.setdefault(event["attachment_id"], []).append(event)
        row_ids = {row["attachment_id"] for row in rows}
        orphan_event_ids = sorted(
            attachment_id for attachment_id in events_by_attachment if attachment_id not in row_ids
        )
        if orphan_event_ids:
            raise MonitoringEvidenceError(
                "Restored evidence database contains metadata events without attachment records"
            )
        observation_link_assessment = _attachment_observation_link_status(
            rows, monitoring_database_path
        )
        if observation_link_assessment["status"] != "consistent":
            raise MonitoringEvidenceError(
                "Attachment references do not match monitoring-plan records"
            )
        checked_objects = 0
        for row in rows:
            storage_key = row["storage_key"]
            if (
                not isinstance(storage_key, str)
                or storage_key.startswith("/")
                or "\\\\" in storage_key
                or any(part in {"", ".", ".."} for part in storage_key.split("/"))
            ):
                raise MonitoringEvidenceError("Restored database contains an unsafe storage key")
            object_path = temporary / "objects" / storage_key
            if not object_path.is_file() or object_path.is_symlink():
                raise MonitoringEvidenceError(
                    f"Restored database references a missing object: {storage_key}"
                )
            actual_hash, actual_size = _sha256_file(object_path)
            if actual_hash != row["sha256"] or actual_size != row["byte_size"]:
                raise MonitoringEvidenceError(
                    f"Restored object failed metadata checksum verification: {storage_key}"
                )
            chain_status = _metadata_chain_status(
                row, events_by_attachment.get(row["attachment_id"], [])
            )
            if chain_status != "intact":
                raise MonitoringEvidenceError(
                    f"Restored attachment metadata history failed verification "
                    f"({chain_status}): {row['attachment_id']}"
                )
            checked_objects += 1
        os.replace(temporary, target)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return {
        "status": "staged_restore_verified",
        "restore_path": str(target),
        "source_backup": str(source),
        "attachment_objects_checked": checked_objects,
        "attachment_metadata_chains_verified": checked_objects,
        "orphan_metadata_event_attachments": orphan_event_ids,
        "unreferenced_object_files": unreferenced_object_files,
        "unreferenced_object_bytes": unreferenced_object_bytes,
        "observation_link_assessment": observation_link_assessment,
        "recovery_summary": {
            "overall_status": "staged_restore_verified",
            "evidence_backup_status": staged_verification["status"],
            "attachment_objects_checked": checked_objects,
            "attachment_metadata_chains_verified": checked_objects,
            "unreferenced_object_count": len(unreferenced_object_files),
            "unreferenced_object_bytes": unreferenced_object_bytes,
            "monitoring_link_status": observation_link_assessment["status"],
            "monitoring_plans_checked": observation_link_assessment["monitoring_plans_checked"],
            "monitoring_events_checked": observation_link_assessment["monitoring_events_checked"],
            "monitoring_snapshot_sha256": observation_link_assessment["monitoring_snapshot_sha256"],
        },
        "sqlite_integrity_check": staged_verification["sqlite_integrity_check"],
        "activation_performed": False,
        "limitations": [
            "The restore is isolated and is not connected to the live application.",
            "The monitoring-plan database is not restored or reconciled.",
            "No application startup, API integration or end-to-end restore drill is performed.",
            "Review access controls, configuration, backups and database compatibility before any manual cutover.",
        ],
    }


def inspect_and_cleanup_evidence_storage(
    minimum_age_hours: float = 24.0,
    apply: bool = False,
) -> dict[str, Any]:
    """Inventory orphaned content objects; delete only when explicitly requested."""
    if not isinstance(minimum_age_hours, (int, float)) or not 24 <= minimum_age_hours <= 8760:
        raise MonitoringEvidenceError("Minimum cleanup age must be between 24 and 8,760 hours")
    root, _ = _paths()
    objects_root = root / "objects"
    objects_root.mkdir(parents=True, exist_ok=True)
    cutoff = datetime.now(UTC).timestamp() - float(minimum_age_hours) * 3600
    connection = _connect()
    candidates: list[tuple[Path, str, int]] = []
    removed = 0
    removed_bytes = 0
    try:
        connection.execute("BEGIN IMMEDIATE")
        referenced = {
            row["storage_key"]
            for row in connection.execute("SELECT storage_key FROM observation_evidence").fetchall()
        }
        for path in objects_root.rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(objects_root).as_posix()
            is_temporary = (
                re.fullmatch(r"\.[0-9a-f]{64}\.[0-9a-f]{32}\.tmp", path.name) is not None
            )
            is_unreferenced_object = (
                relative not in referenced
                and re.fullmatch(r"[0-9a-f]{2}/[0-9a-f]{64}", relative) is not None
            )
            if not (is_temporary or is_unreferenced_object):
                continue
            try:
                stat = path.stat()
            except FileNotFoundError:
                continue
            if stat.st_mtime > cutoff:
                continue
            reason = "stale_temporary_upload" if is_temporary else "unreferenced_object"
            candidates.append((path, reason, stat.st_size))
        if apply:
            for path, _, size in candidates:
                try:
                    path.unlink()
                    removed += 1
                    removed_bytes += size
                except FileNotFoundError:
                    continue
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return {
        "report_type": "monitoring_evidence_storage_cleanup",
        "mode": "applied" if apply else "dry_run",
        "minimum_age_hours": float(minimum_age_hours),
        "candidate_count": len(candidates),
        "candidate_bytes": sum(item[2] for item in candidates),
        "removed_count": removed,
        "removed_bytes": removed_bytes,
        "candidates": [
            {
                "storage_path": path.relative_to(root).as_posix(),
                "reason": reason,
                "byte_size": size,
            }
            for path, reason, size in candidates
        ],
        "limitations": [
            "Only unreferenced SHA-256 object paths and stale temporary upload files are considered.",
            "A minimum age of at least 24 hours protects ordinary in-flight uploads.",
            "The evidence database write lock prevents metadata registration commits during inventory and deletion.",
            "The monitoring database and filesystem do not share an atomic transaction.",
            "Dry-run is the default; deletion requires explicit apply mode.",
            "Back up the evidence database and object store before cleanup.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Back up, verify, stage-restore or safely clean the monitoring evidence store."
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--backup-to", type=Path, help="Create a new evidence-store backup directory."
    )
    actions.add_argument(
        "--verify-backup", type=Path, help="Verify an existing evidence-store backup."
    )
    actions.add_argument(
        "--assess-backup", type=Path, help="Assess backup readiness for an isolated restore drill."
    )
    actions.add_argument(
        "--restore-to",
        type=Path,
        help="Restore a verified backup into a new isolated staging directory.",
    )
    actions.add_argument(
        "--apply", action="store_true", help="Delete cleanup candidates instead of dry-run."
    )
    parser.add_argument("--from-backup", type=Path, help="Backup source for --restore-to.")
    parser.add_argument(
        "--monitoring-database",
        type=Path,
        help="Monitoring-plan SQLite database for attachment link validation.",
    )
    parser.add_argument("--minimum-age-hours", type=float, default=24.0)
    args = parser.parse_args()
    try:
        if args.backup_to is not None:
            report = create_evidence_backup(args.backup_to)
        elif args.verify_backup is not None:
            report = verify_evidence_backup(args.verify_backup)
        elif args.assess_backup is not None:
            report = assess_evidence_backup_recovery(args.assess_backup, args.monitoring_database)
        elif args.restore_to is not None:
            if args.from_backup is None:
                parser.error("--restore-to requires --from-backup")
            report = restore_evidence_backup_to_staging(
                args.from_backup, args.restore_to, args.monitoring_database
            )
        else:
            if args.from_backup is not None:
                parser.error("--from-backup is only valid with --restore-to")
            report = inspect_and_cleanup_evidence_storage(
                minimum_age_hours=args.minimum_age_hours,
                apply=args.apply,
            )
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Evidence storage operation failed: {error}\\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return (
        0
        if report.get("status")
        in {
            None,
            "backup_created",
            "verified",
            "ready_for_staged_restore",
            "staged_restore_verified",
        }
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
