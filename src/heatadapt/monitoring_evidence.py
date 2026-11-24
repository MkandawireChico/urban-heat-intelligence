"""Content-addressed source attachments for individual monitoring observations.

Attachments are provenance records, not independently verified evidence.
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from heatadapt.monitoring_store import get_monitoring_record

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {
    "application/pdf": {".pdf"},
    "image/jpeg": {".jpg", ".jpeg"},
    "image/png": {".png"},
    "text/csv": {".csv"},
    "text/plain": {".txt"},
}
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class MonitoringEvidenceError(ValueError):
    """Invalid attachment, observation reference or metadata."""


def _paths() -> tuple[Path, Path]:
    root = Path(os.getenv("HEATADAPT_EVIDENCE_DIR", str(PROJECT_ROOT / "data" / "monitoring_evidence")))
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
            storage_key TEXT NOT NULL UNIQUE
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_observation_evidence_ref
        ON observation_evidence(plan_id, indicator_id, observation_date)
    """)
    return connection


def register_observation_attachment(
    plan_id: str, indicator_id: str, observation_date: str,
    filename: str, media_type: str, content: bytes,
    source_description: str, uploaded_by: str,
) -> dict[str, Any]:
    """Store a bounded attachment and link its checksum to an existing observation."""
    record = get_monitoring_record(plan_id)
    if record is None:
        raise MonitoringEvidenceError("Monitoring plan not found")
    indicator = next((item for item in record["manifest"]["indicators"]
                      if item["indicator_id"] == indicator_id), None)
    if indicator is None or not any(
        item["date"] == observation_date for item in indicator["observations"]
    ):
        raise MonitoringEvidenceError("Observation reference not found in the saved plan")
    safe_name = Path(filename.replace("\\", "/")).name
    suffix = Path(safe_name).suffix.lower()
    if (\n        not safe_name or len(safe_name) > 180\n        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._()-]*", safe_name)\n        or suffix not in ALLOWED_TYPES.get(media_type, set())\n    ):
        raise MonitoringEvidenceError("Unsupported filename or media type")
    if not content or len(content) > MAX_ATTACHMENT_BYTES:
        raise MonitoringEvidenceError("Attachment must be between 1 byte and 10 MiB")
    if not source_description.strip() or len(source_description) > 1000:
        raise MonitoringEvidenceError("Source description is required and limited to 1,000 characters")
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
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if hashlib.sha256(destination.read_bytes()).hexdigest() != checksum:
            raise MonitoringEvidenceError("Existing content-addressed object failed checksum verification")
    else:
        temporary = destination.with_name(f".{checksum}.{uuid4().hex}.tmp")
        temporary.write_bytes(content)
        os.replace(temporary, destination)
    connection = _connect()
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            INSERT INTO observation_evidence
            (attachment_id, plan_id, indicator_id, observation_date, filename,
             media_type, byte_size, sha256, source_description, uploaded_by,
             recorded_at, storage_key)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            attachment_id, plan_id, indicator_id, observation_date, safe_name,
            media_type, len(content), checksum, source_description.strip(),
            uploaded_by.strip(), datetime.now(UTC).isoformat(), storage_key,
        ))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return {
        "attachment_id": attachment_id, "plan_id": plan_id,
        "indicator_id": indicator_id, "observation_date": observation_date,
        "filename": safe_name, "media_type": media_type, "byte_size": len(content),
        "sha256": checksum, "source_description": source_description.strip(),
        "uploaded_by": uploaded_by.strip(),
        "evidence_status": "attached_not_independently_verified",
    }


def list_observation_attachments(
    plan_id: str, indicator_id: str, observation_date: str,
) -> list[dict[str, Any]]:
    connection = _connect()
    try:
        rows = connection.execute("""
            SELECT attachment_id, plan_id, indicator_id, observation_date,
                   filename, media_type, byte_size, sha256, source_description,
                   uploaded_by, recorded_at
            FROM observation_evidence
            WHERE plan_id = ? AND indicator_id = ? AND observation_date = ?
            ORDER BY recorded_at, attachment_id
        """, (plan_id, indicator_id, observation_date)).fetchall()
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
    finally:
        connection.close()
    if row is None:
        return None
    root, _ = _paths()
    path = root / "objects" / row["storage_key"]
    if not path.is_file():
        raise MonitoringEvidenceError("Stored attachment object is missing")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != row["sha256"]:
        raise MonitoringEvidenceError("Stored attachment checksum verification failed")
    metadata = {key: row[key] for key in (
        "attachment_id", "plan_id", "indicator_id", "observation_date",
        "filename", "media_type", "byte_size", "sha256", "source_description",
        "uploaded_by", "recorded_at",
    )}
    metadata["evidence_status"] = "attached_not_independently_verified"
    return metadata, content
