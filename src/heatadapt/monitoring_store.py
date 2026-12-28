"""Persistent, versioned monitoring records with an append-only hash chain."""

from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from heatadapt.monitoring import MonitoringError, assess_monitoring_plan
from heatadapt.postgres_store import create_record as pg_create_record
from heatadapt.postgres_store import get_events as pg_get_events
from heatadapt.postgres_store import get_record as pg_get_record
from heatadapt.postgres_store import get_related_records_snapshot as pg_get_related_records_snapshot
from heatadapt.postgres_store import list_records as pg_list_records
from heatadapt.postgres_store import postgres_enabled
from heatadapt.postgres_store import update_record as pg_update_record
from heatadapt.postgres_store import update_records_atomically as pg_update_records_atomically

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "intervention_monitoring.sqlite3"
IMPORT_BATCH_TTL_DAYS = 30


class MonitoringRecordConflict(MonitoringError):
    """Raised for duplicate IDs or stale expected versions."""


def _database_path() -> Path:
    configured = os.environ.get("HEATADAPT_MONITORING_DB")
    return Path(configured).expanduser() if configured else DEFAULT_DATABASE_PATH


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash_event(
    plan_id: str,
    version: int,
    action: str,
    manifest_json: str,
    assessment_json: str,
    previous_hash: str,
    recorded_at: str,
) -> str:
    payload = {
        "plan_id": plan_id,
        "version": version,
        "action": action,
        "manifest_json": manifest_json,
        "assessment_json": assessment_json,
        "previous_hash": previous_hash,
        "recorded_at": recorded_at,
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _initialise(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS monitoring_records (
            plan_id TEXT PRIMARY KEY,
            current_version INTEGER NOT NULL,
            current_hash TEXT NOT NULL,
            manifest_json TEXT NOT NULL,
            assessment_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS monitoring_import_batches (
            batch_id TEXT PRIMARY KEY,
            plan_id TEXT NOT NULL,
            csv_sha256 TEXT NOT NULL,
            preview_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('ready_for_review', 'committed')),
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            committed_at TEXT,
            committed_by TEXT,
            commit_note TEXT,
            cancelled_at TEXT,
            cancelled_by TEXT,
            cancellation_reason TEXT
        );
        CREATE TABLE IF NOT EXISTS monitoring_alert_reviews (
            review_id INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_id TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            indicator_id TEXT NOT NULL,
            disposition TEXT NOT NULL CHECK (
                disposition IN ('reviewed', 'action_required', 'not_applicable')
            ),
            reviewer TEXT NOT NULL,
            notes TEXT NOT NULL,
            reviewed_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_monitoring_alert_reviews_alert_id
            ON monitoring_alert_reviews(alert_id, review_id);
        CREATE TABLE IF NOT EXISTS monitoring_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            action TEXT NOT NULL CHECK (action IN ('created', 'updated')),
            manifest_json TEXT NOT NULL,
            assessment_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE,
            recorded_at TEXT NOT NULL,
            UNIQUE(plan_id, version),
            FOREIGN KEY(plan_id) REFERENCES monitoring_records(plan_id)
                DEFERRABLE INITIALLY DEFERRED
        );
        """
    )
    columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(monitoring_import_batches)").fetchall()
    }
    if "committed_by" not in columns:
        connection.execute("ALTER TABLE monitoring_import_batches ADD COLUMN committed_by TEXT")
    if "commit_note" not in columns:
        connection.execute("ALTER TABLE monitoring_import_batches ADD COLUMN commit_note TEXT")
    if "expires_at" not in columns:
        connection.execute("ALTER TABLE monitoring_import_batches ADD COLUMN expires_at TEXT")
        legacy_rows = connection.execute(
            "SELECT batch_id, created_at FROM monitoring_import_batches WHERE expires_at IS NULL"
        ).fetchall()
        for legacy in legacy_rows:
            created = datetime.fromisoformat(legacy["created_at"].replace("Z", "+00:00"))
            connection.execute(
                "UPDATE monitoring_import_batches SET expires_at = ? WHERE batch_id = ?",
                (
                    (created + timedelta(days=IMPORT_BATCH_TTL_DAYS)).isoformat(),
                    legacy["batch_id"],
                ),
            )
    for column in ("cancelled_at", "cancelled_by", "cancellation_reason"):
        if column not in columns:
            connection.execute(f"ALTER TABLE monitoring_import_batches ADD COLUMN {column} TEXT")


def _envelope(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "plan_id": row["plan_id"],
        "version": row["current_version"],
        "record_hash": row["current_hash"],
        "manifest": json.loads(row["manifest_json"]),
        "assessment": json.loads(row["assessment_json"]),
    }


def _validate_observation_changes(
    previous: dict[str, Any] | None,
    current: dict[str, Any],
    allow_review: bool = False,
) -> None:
    """Keep new records unverified and protect existing observations from generic edits."""
    if allow_review:
        return
    old_indicators = {item["indicator_id"]: item for item in (previous or {}).get("indicators", [])}
    current_indicators = {item["indicator_id"]: item for item in current.get("indicators", [])}
    removed_ids = set(old_indicators) - set(current_indicators)
    if removed_ids:
        raise MonitoringError("Existing indicator IDs cannot be removed from a monitoring plan")
    for indicator in current.get("indicators", []):
        indicator_id = indicator["indicator_id"]
        old = old_indicators.get(indicator_id)
        old_by_date = (
            {row["date"]: row for row in old.get("observations", [])} if old is not None else {}
        )
        for observation in indicator.get("observations", []):
            prior = old_by_date.pop(observation["date"], None)
            if prior is not None:
                if observation != prior:
                    raise MonitoringError(
                        "Existing observations are immutable through plan edits; "
                        "use the observation review endpoint"
                    )
                continue
            if (
                observation.get("verification_status") != "recorded_unverified"
                or observation.get("verified_by") is not None
                or observation.get("reviewed_by") is not None
                or observation.get("reviewed_at") is not None
                or observation.get("review_notes") is not None
                or observation.get("correction_history")
            ):
                raise MonitoringError(
                    "New observations must be recorded_unverified; "
                    "use the observation review endpoint for verification"
                )
        if old_by_date:
            raise MonitoringError("Existing observations cannot be removed through plan edits")


def create_monitoring_record(manifest: dict[str, Any]) -> dict[str, Any]:
    """Validate and persist a monitoring plan as immutable version one."""
    assessment = assess_monitoring_plan(manifest)
    _validate_observation_changes(None, manifest)
    plan_id = str(manifest["plan_id"])
    manifest_json, assessment_json = _canonical(manifest), _canonical(assessment)
    recorded_at = datetime.now(UTC).isoformat()
    event_hash = _hash_event(plan_id, 1, "created", manifest_json, assessment_json, "", recorded_at)
    if postgres_enabled():
        try:
            pg_create_record(
                "monitoring_plans",
                plan_id,
                {"manifest": manifest, "assessment": assessment, "current_hash": event_hash},
                {
                    "version": 1,
                    "action": "created",
                    "manifest": manifest,
                    "assessment": assessment,
                    "previous_hash": "",
                    "event_hash": event_hash,
                    "recorded_at": recorded_at,
                },
            )
        except ValueError as error:
            raise MonitoringRecordConflict(
                f"Monitoring plan ID already exists: {plan_id}"
            ) from error
        return {
            "plan_id": plan_id,
            "version": 1,
            "record_hash": event_hash,
            "manifest": manifest,
            "assessment": assessment,
        }

    with _connect() as connection:
        _initialise(connection)
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute(
            "SELECT 1 FROM monitoring_records WHERE plan_id = ?", (plan_id,)
        ).fetchone():
            raise MonitoringRecordConflict(f"Monitoring plan ID already exists: {plan_id}")
        connection.execute(
            """INSERT INTO monitoring_records
            (plan_id, current_version, current_hash, manifest_json, assessment_json)
            VALUES (?, 1, ?, ?, ?)""",
            (plan_id, event_hash, manifest_json, assessment_json),
        )
        connection.execute(
            """INSERT INTO monitoring_events
            (plan_id, version, action, manifest_json, assessment_json,
             previous_hash, event_hash, recorded_at)
            VALUES (?, 1, 'created', ?, ?, '', ?, ?)""",
            (plan_id, manifest_json, assessment_json, event_hash, recorded_at),
        )
    return {
        "plan_id": plan_id,
        "version": 1,
        "record_hash": event_hash,
        "manifest": manifest,
        "assessment": assessment,
    }


def update_monitoring_record(
    plan_id: str,
    manifest: dict[str, Any],
    expected_version: int,
    allow_observation_review: bool = False,
) -> dict[str, Any]:
    """Append a new version, preserving prior records and rejecting stale writes."""
    if manifest.get("plan_id") != plan_id:
        raise MonitoringError("Path plan_id must match manifest plan_id")
    assessment = assess_monitoring_plan(manifest)
    manifest_json, assessment_json = _canonical(manifest), _canonical(assessment)
    if postgres_enabled():
        stored = pg_get_record("monitoring_plans", plan_id)
        if stored is None:
            raise KeyError(plan_id)
        if stored["version"] != expected_version:
            raise MonitoringRecordConflict(
                f"Version conflict: expected {expected_version}, current version is {stored['version']}"
            )
        previous_manifest = stored["payload"]["manifest"]
        _validate_observation_changes(previous_manifest, manifest, allow_observation_review)
        for field in ("intervention_id", "site_id", "geography", "boundary_version"):
            if manifest.get(field) != previous_manifest.get(field):
                raise MonitoringError(f"{field} is immutable after plan creation")
        version = expected_version + 1
        previous_hash = str(stored["payload"]["current_hash"])
        recorded_at = datetime.now(UTC).isoformat()
        event_hash = _hash_event(
            plan_id, version, "updated", manifest_json, assessment_json, previous_hash, recorded_at
        )
        try:
            pg_update_record(
                "monitoring_plans",
                plan_id,
                expected_version,
                {"manifest": manifest, "assessment": assessment, "current_hash": event_hash},
                {
                    "version": version,
                    "action": "updated",
                    "manifest": manifest,
                    "assessment": assessment,
                    "previous_hash": previous_hash,
                    "event_hash": event_hash,
                    "recorded_at": recorded_at,
                },
            )
        except ValueError as error:
            raise MonitoringRecordConflict(str(error)) from error
        return {
            "plan_id": plan_id,
            "version": version,
            "record_hash": event_hash,
            "manifest": manifest,
            "assessment": assessment,
        }

    with _connect() as connection:
        _initialise(connection)
        connection.execute("BEGIN IMMEDIATE")
        current = connection.execute(
            "SELECT current_version, current_hash, manifest_json FROM monitoring_records "
            "WHERE plan_id = ?",
            (plan_id,),
        ).fetchone()
        if current is None:
            raise KeyError(plan_id)
        if current["current_version"] != expected_version:
            raise MonitoringRecordConflict(
                f"Version conflict: expected {expected_version}, "
                f"current version is {current['current_version']}"
            )
        previous_manifest = json.loads(current["manifest_json"])
        _validate_observation_changes(previous_manifest, manifest, allow_observation_review)
        for field in ("intervention_id", "site_id", "geography", "boundary_version"):
            if manifest.get(field) != previous_manifest.get(field):
                raise MonitoringError(f"{field} is immutable after plan creation")
        version = expected_version + 1
        previous_hash = str(current["current_hash"])
        recorded_at = datetime.now(UTC).isoformat()
        event_hash = _hash_event(
            plan_id,
            version,
            "updated",
            manifest_json,
            assessment_json,
            previous_hash,
            recorded_at,
        )
        connection.execute(
            """INSERT INTO monitoring_events
            (plan_id, version, action, manifest_json, assessment_json,
             previous_hash, event_hash, recorded_at)
            VALUES (?, ?, 'updated', ?, ?, ?, ?, ?)""",
            (
                plan_id,
                version,
                manifest_json,
                assessment_json,
                previous_hash,
                event_hash,
                recorded_at,
            ),
        )
        connection.execute(
            """UPDATE monitoring_records SET current_version = ?, current_hash = ?,
            manifest_json = ?, assessment_json = ? WHERE plan_id = ?""",
            (version, event_hash, manifest_json, assessment_json, plan_id),
        )
    return {
        "plan_id": plan_id,
        "version": version,
        "record_hash": event_hash,
        "manifest": manifest,
        "assessment": assessment,
    }


def get_monitoring_record(plan_id: str) -> dict[str, Any] | None:
    if postgres_enabled():
        stored = pg_get_record("monitoring_plans", plan_id)
        if stored is None:
            return None
        return {
            "plan_id": plan_id,
            "version": stored["version"],
            "record_hash": stored["payload"]["current_hash"],
            "manifest": stored["payload"]["manifest"],
            "assessment": stored["payload"]["assessment"],
        }
    with _connect() as connection:
        _initialise(connection)
        row = connection.execute(
            "SELECT * FROM monitoring_records WHERE plan_id = ?", (plan_id,)
        ).fetchone()
    return None if row is None else _envelope(row)


def list_monitoring_records() -> list[dict[str, Any]]:
    if postgres_enabled():
        return [
            {
                "plan_id": item["record_id"],
                "version": item["version"],
                "record_hash": item["payload"]["current_hash"],
                "manifest": item["payload"]["manifest"],
                "assessment": item["payload"]["assessment"],
            }
            for item in pg_list_records("monitoring_plans")
        ]
    with _connect() as connection:
        _initialise(connection)
        rows = connection.execute("SELECT * FROM monitoring_records ORDER BY plan_id").fetchall()
    return [_envelope(row) for row in rows]


def get_monitoring_history(plan_id: str) -> list[dict[str, Any]] | None:
    if postgres_enabled():
        if pg_get_record("monitoring_plans", plan_id) is None:
            return None
        return pg_get_events("monitoring_plans", plan_id)
    with _connect() as connection:
        _initialise(connection)
        exists = connection.execute(
            "SELECT 1 FROM monitoring_records WHERE plan_id = ?", (plan_id,)
        ).fetchone()
        if exists is None:
            return None
        rows = connection.execute(
            "SELECT version, action, manifest_json, assessment_json, previous_hash, "
            "event_hash, recorded_at FROM monitoring_events WHERE plan_id = ? ORDER BY version",
            (plan_id,),
        ).fetchall()
    return [
        {
            "version": row["version"],
            "action": row["action"],
            "manifest": json.loads(row["manifest_json"]),
            "assessment": json.loads(row["assessment_json"]),
            "previous_hash": row["previous_hash"],
            "event_hash": row["event_hash"],
            "recorded_at": row["recorded_at"],
        }
        for row in rows
    ]


def verify_monitoring_history(plan_id: str) -> bool:
    events = get_monitoring_history(plan_id)
    if events is None or not events:
        return False
    previous_hash = ""
    for expected_version, event in enumerate(events, start=1):
        if event["version"] != expected_version or event["previous_hash"] != previous_hash:
            return False
        manifest_json = _canonical(event["manifest"])
        assessment_json = _canonical(event["assessment"])
        expected_hash = _hash_event(
            plan_id,
            expected_version,
            event["action"],
            manifest_json,
            assessment_json,
            previous_hash,
            event["recorded_at"],
        )
        if expected_hash != event["event_hash"]:
            return False
        previous_hash = expected_hash
    current = get_monitoring_record(plan_id)
    return current is not None and current["record_hash"] == previous_hash


def record_monitoring_alert_review(
    alert_id: str,
    plan_id: str,
    indicator_id: str,
    disposition: str,
    reviewer: str,
    notes: str,
) -> dict[str, Any]:
    """Append a reviewer disposition for a monitoring alert."""
    values = {
        "alert_id": alert_id,
        "plan_id": plan_id,
        "indicator_id": indicator_id,
        "reviewer": reviewer,
        "notes": notes,
    }
    for field, value in values.items():
        if not isinstance(value, str) or not value.strip():
            raise MonitoringError(f"{field} must be non-empty text")
    if disposition not in {"reviewed", "action_required", "not_applicable"}:
        raise MonitoringError("disposition must be reviewed, action_required or not_applicable")
    reviewed_at = datetime.now(UTC).isoformat()
    payload = {
        "alert_id": alert_id.strip(),
        "plan_id": plan_id.strip(),
        "indicator_id": indicator_id.strip(),
        "disposition": disposition,
        "reviewer": reviewer.strip(),
        "notes": notes.strip(),
        "reviewed_at": reviewed_at,
    }
    if postgres_enabled():
        review_id = str(uuid.uuid4())
        pg_create_record(
            "monitoring_alert_reviews",
            review_id,
            payload,
            {"review_id": review_id, **payload},
            action="created",
        )
        return {"review_id": review_id, **payload}
    with _connect() as connection:
        _initialise(connection)
        connection.execute(
            """INSERT INTO monitoring_alert_reviews
            (alert_id, plan_id, indicator_id, disposition, reviewer, notes, reviewed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                payload["alert_id"],
                payload["plan_id"],
                payload["indicator_id"],
                disposition,
                payload["reviewer"],
                payload["notes"],
                reviewed_at,
            ),
        )
        review_id = connection.execute("SELECT last_insert_rowid()").fetchone()[0]
    return {"review_id": review_id, **payload}


def list_monitoring_alert_reviews() -> list[dict[str, Any]]:
    """Return the latest recorded reviewer disposition for each alert."""
    if postgres_enabled():
        latest: dict[str, dict[str, Any]] = {}
        for item in pg_list_records("monitoring_alert_reviews"):
            payload = item["payload"]
            alert_id = payload.get("alert_id")
            if not isinstance(alert_id, str):
                continue
            current = latest.get(alert_id)
            if current is None or (str(payload.get("reviewed_at", "")), item["record_id"]) > (
                str(current.get("reviewed_at", "")),
                str(current.get("review_id", "")),
            ):
                latest[alert_id] = {"review_id": item["record_id"], **payload}
        return sorted(
            latest.values(), key=lambda item: str(item.get("reviewed_at", "")), reverse=True
        )
    with _connect() as connection:
        _initialise(connection)
        rows = connection.execute(
            """SELECT review_id, alert_id, plan_id, indicator_id, disposition,
                      reviewer, notes, reviewed_at
               FROM monitoring_alert_reviews AS current
               WHERE review_id = (
                   SELECT MAX(previous.review_id)
                   FROM monitoring_alert_reviews AS previous
                   WHERE previous.alert_id = current.alert_id
               )
               ORDER BY reviewed_at DESC"""
        ).fetchall()
    return [dict(row) for row in rows]


def _monitoring_import_payload(
    batch_id: str,
    plan_id: str,
    csv_sha256: str,
    preview: dict[str, Any],
    created_at: str,
    expires_at: str,
) -> dict[str, Any]:
    return {
        "batch_id": batch_id,
        "plan_id": plan_id,
        "csv_sha256": csv_sha256,
        "preview": preview,
        "status": "ready_for_review",
        "created_at": created_at,
        "expires_at": expires_at,
        "committed_at": None,
        "committed_by": None,
        "commit_note": None,
        "cancelled_at": None,
        "cancelled_by": None,
        "cancellation_reason": None,
    }


def _monitoring_import_status(
    payload: dict[str, Any],
    current_version: int | None,
) -> str:
    status = str(payload.get("status", "unavailable"))
    if payload.get("cancelled_at") is not None:
        return "cancelled"
    if status == "ready_for_review":
        expires_at = payload.get("expires_at")
        if not isinstance(expires_at, str):
            return "unavailable"
        try:
            if datetime.fromisoformat(expires_at.replace("Z", "+00:00")) <= datetime.now(UTC):
                return "expired"
        except ValueError:
            return "unavailable"
        preview = payload.get("preview")
        if (
            current_version is None
            or not isinstance(preview, dict)
            or preview.get("plan_version") != current_version
        ):
            return "superseded"
    return status


def stage_monitoring_import(
    batch_id: str,
    plan_id: str,
    csv_sha256: str,
    preview: dict[str, Any],
) -> dict[str, Any]:
    """Persist a validated import preview until reviewed or committed."""
    created = datetime.now(UTC)
    created_at = created.isoformat()
    expires_at = (created + timedelta(days=IMPORT_BATCH_TTL_DAYS)).isoformat()
    payload = _monitoring_import_payload(
        batch_id,
        plan_id,
        csv_sha256,
        preview,
        created_at,
        expires_at,
    )
    if postgres_enabled():
        pg_create_record(
            "monitoring_import_batches",
            batch_id,
            payload,
            {"batch_id": batch_id, "action": "staged", **payload},
            action="created",
        )
    else:
        with _connect() as connection:
            _initialise(connection)
            connection.execute(
                """INSERT INTO monitoring_import_batches
                (batch_id, plan_id, csv_sha256, preview_json, status, created_at, expires_at)
                VALUES (?, ?, ?, ?, 'ready_for_review', ?, ?)""",
                (batch_id, plan_id, csv_sha256, _canonical(preview), created_at, expires_at),
            )
    return {
        "batch_id": batch_id,
        "plan_id": plan_id,
        "csv_sha256": csv_sha256,
        "status": "ready_for_review",
        "created_at": created_at,
        "expires_at": expires_at,
    }


def get_monitoring_import(batch_id: str) -> dict[str, Any] | None:
    """Retrieve a persisted import preview and its current review state."""
    if postgres_enabled():
        stored = pg_get_record("monitoring_import_batches", batch_id)
        if stored is None:
            return None
        payload = stored["payload"]
        plan = pg_get_record("monitoring_plans", str(payload.get("plan_id", "")))
        current_version = plan["version"] if plan is not None else None
        return {
            **payload,
            "status": _monitoring_import_status(payload, current_version),
        }
    with _connect() as connection:
        _initialise(connection)
        row = connection.execute(
            "SELECT * FROM monitoring_import_batches WHERE batch_id = ?",
            (batch_id,),
        ).fetchone()
    if row is None:
        return None
    preview = json.loads(row["preview_json"])
    with _connect() as connection:
        _initialise(connection)
        plan = connection.execute(
            "SELECT current_version FROM monitoring_records WHERE plan_id = ?",
            (row["plan_id"],),
        ).fetchone()
    current_version = plan["current_version"] if plan is not None else None
    status = row["status"]
    if row["cancelled_at"] is not None:
        status = "cancelled"
    elif status == "ready_for_review":
        if datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00")) <= datetime.now(UTC):
            status = "expired"
        elif current_version is None or preview.get("plan_version") != current_version:
            status = "superseded"
    return {
        "batch_id": row["batch_id"],
        "plan_id": row["plan_id"],
        "csv_sha256": row["csv_sha256"],
        "preview": preview,
        "status": status,
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "committed_at": row["committed_at"],
        "committed_by": row["committed_by"],
        "commit_note": row["commit_note"],
        "cancelled_at": row["cancelled_at"],
        "cancelled_by": row["cancelled_by"],
        "cancellation_reason": row["cancellation_reason"],
    }


def cancel_monitoring_import(
    batch_id: str,
    reviewer: str,
    reason: str,
) -> dict[str, Any]:
    """Cancel an uncommitted import preview without changing its monitoring plan."""
    if not reviewer.strip() or not reason.strip():
        raise MonitoringError("reviewer and cancellation reason are required")
    cancelled_at = datetime.now(UTC).isoformat()
    if postgres_enabled():
        stored = pg_get_record("monitoring_import_batches", batch_id)
        if stored is None:
            raise KeyError(batch_id)
        payload = stored["payload"]
        status = _monitoring_import_status(
            payload,
            (pg_get_record("monitoring_plans", str(payload.get("plan_id", ""))) or {}).get(
                "version"
            ),
        )
        if payload.get("committed_at") is not None or payload.get("status") == "committed":
            raise MonitoringRecordConflict("Committed import batches cannot be cancelled")
        if payload.get("cancelled_at") is not None:
            raise MonitoringRecordConflict("Import batch has already been cancelled")
        if status == "expired":
            raise MonitoringRecordConflict("Expired import batches cannot be cancelled")
        if status != "ready_for_review":
            raise MonitoringRecordConflict("Import batch is not pending review")
        updated = {
            **payload,
            "cancelled_at": cancelled_at,
            "cancelled_by": reviewer.strip(),
            "cancellation_reason": reason.strip(),
        }
        event = {"batch_id": batch_id, "action": "cancelled", **updated}
        try:
            pg_update_record(
                "monitoring_import_batches",
                batch_id,
                stored["version"],
                updated,
                event,
            )
        except ValueError as error:
            raise MonitoringRecordConflict(str(error)) from error
        return {**updated, "status": "cancelled"}
    with _connect() as connection:
        _initialise(connection)
        connection.execute("BEGIN IMMEDIATE")
        batch = connection.execute(
            """SELECT status, expires_at, cancelled_at, committed_at
               FROM monitoring_import_batches WHERE batch_id = ?""",
            (batch_id,),
        ).fetchone()
        if batch is None:
            raise KeyError(batch_id)
        if batch["committed_at"] is not None or batch["status"] == "committed":
            raise MonitoringRecordConflict("Committed import batches cannot be cancelled")
        if batch["cancelled_at"] is not None:
            raise MonitoringRecordConflict("Import batch has already been cancelled")
        expires_at = datetime.fromisoformat(batch["expires_at"].replace("Z", "+00:00"))
        if expires_at <= datetime.now(UTC):
            raise MonitoringRecordConflict("Expired import batches cannot be cancelled")
        if batch["status"] != "ready_for_review":
            raise MonitoringRecordConflict("Import batch is not pending review")
        cursor = connection.execute(
            """UPDATE monitoring_import_batches
               SET cancelled_at = ?, cancelled_by = ?, cancellation_reason = ?
               WHERE batch_id = ? AND status = 'ready_for_review'
                 AND cancelled_at IS NULL AND committed_at IS NULL""",
            (cancelled_at, reviewer.strip(), reason.strip(), batch_id),
        )
        if cursor.rowcount != 1:
            raise MonitoringRecordConflict("Import batch changed during cancellation")
    result = get_monitoring_import(batch_id)
    if result is None:
        raise KeyError(batch_id)
    return result


def _validate_import_preview_for_commit(
    preview: Any,
    batch_plan_id: str,
    batch_sha256: str,
    expected_version: int,
) -> set[int]:
    """Validate the complete persisted preview before selected rows enter a plan."""
    if not isinstance(preview, dict):
        raise MonitoringRecordConflict("Persisted import preview is not an object")
    if (
        preview.get("record_type") != "monitoring_csv_import_preview"
        or preview.get("plan_id") != batch_plan_id
        or preview.get("plan_version") != expected_version
        or preview.get("csv_sha256") != batch_sha256
        or len(batch_sha256) != 64
        or any(character not in "0123456789abcdef" for character in batch_sha256)
    ):
        raise MonitoringRecordConflict("Persisted import preview provenance is inconsistent")
    rows = preview.get("rows")
    if not isinstance(rows, list) or not rows:
        raise MonitoringRecordConflict("Persisted import preview has no row inventory")
    if (
        preview.get("row_count") != len(rows)
        or isinstance(preview.get("row_count"), bool)
        or not isinstance(preview.get("valid_row_count"), int)
        or isinstance(preview.get("valid_row_count"), bool)
        or not isinstance(preview.get("rejected_row_count"), int)
        or isinstance(preview.get("rejected_row_count"), bool)
    ):
        raise MonitoringRecordConflict("Persisted import preview row counts are inconsistent")
    row_numbers: set[int] = set()
    valid_numbers: set[int] = set()
    rejected_count = 0
    for row in rows:
        if not isinstance(row, dict):
            raise MonitoringRecordConflict("Persisted import preview contains an invalid row")
        number = row.get("row_number")
        if (
            not isinstance(number, int)
            or isinstance(number, bool)
            or number < 2
            or number in row_numbers
        ):
            raise MonitoringRecordConflict("Persisted import preview row numbers are invalid")
        row_numbers.add(number)
        status = row.get("status")
        errors = row.get("errors")
        if not isinstance(errors, list) or any(not isinstance(error, str) for error in errors):
            raise MonitoringRecordConflict("Persisted import preview row errors are invalid")
        if status == "valid":
            value = row.get("value")
            if value is None:
                raise MonitoringRecordConflict("Valid preview row has no numeric value")
            try:
                from datetime import date

                parsed_date = date.fromisoformat(str(row.get("date", "")))
                numeric_value = float(value)
            except (OverflowError, TypeError, ValueError) as error:
                raise MonitoringRecordConflict(
                    "Valid preview row has an invalid date or numeric value"
                ) from error
            if (
                parsed_date.isoformat() != row.get("date")
                or row.get("plan_id") != batch_plan_id
                or not isinstance(row.get("indicator_id"), str)
                or not row["indicator_id"].strip()
                or not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(numeric_value)
                or not isinstance(row.get("source_reference"), str)
                or not row["source_reference"].strip()
                or not isinstance(row.get("verification_method"), str)
                or not row["verification_method"].strip()
                or errors
            ):
                raise MonitoringRecordConflict("Valid preview row content is inconsistent")
            valid_numbers.add(number)
        elif status == "rejected":
            if not errors:
                raise MonitoringRecordConflict("Rejected preview row has no rejection reason")
            rejected_count += 1
        else:
            raise MonitoringRecordConflict(
                "Persisted import preview contains an unknown row status"
            )
    if (
        len(valid_numbers) != preview["valid_row_count"]
        or rejected_count != preview["rejected_row_count"]
        or len(rows) != preview["valid_row_count"] + preview["rejected_row_count"]
        or preview.get("status") != ("ready_for_review" if valid_numbers else "hold")
        or not valid_numbers
    ):
        raise MonitoringRecordConflict("Persisted import preview summary is inconsistent")
    return valid_numbers


def commit_monitoring_import_record(
    plan_id: str,
    manifest: dict[str, Any],
    expected_version: int,
    batch_id: str,
    reviewer: str,
    approval_note: str,
    selected_row_numbers: list[int],
) -> dict[str, Any]:
    """Append imported observations and consume their batch in one transaction."""
    if manifest.get("plan_id") != plan_id:
        raise MonitoringError("Path plan_id must match manifest plan_id")
    if not reviewer.strip() or not approval_note.strip():
        raise MonitoringError("reviewer and approval_note are required")
    assessment = assess_monitoring_plan(manifest)
    manifest_json, assessment_json = _canonical(manifest), _canonical(assessment)
    recorded_at = datetime.now(UTC).isoformat()
    if postgres_enabled():
        batch_record = pg_get_record("monitoring_import_batches", batch_id)
        if batch_record is None:
            raise KeyError(batch_id)
        batch_payload = batch_record["payload"]
        batch_status = _monitoring_import_status(
            batch_payload,
            (pg_get_record("monitoring_plans", plan_id) or {}).get("version"),
        )
        if batch_payload.get("cancelled_at") is not None or batch_status == "cancelled":
            raise MonitoringRecordConflict("Import batch has been cancelled")
        if (
            batch_payload.get("status") != "ready_for_review"
            or batch_payload.get("plan_id") != plan_id
        ):
            raise MonitoringRecordConflict("Import batch is no longer available for this plan")
        if batch_status == "expired":
            raise MonitoringRecordConflict("Import batch has expired; create a new preview")
        if batch_status == "superseded":
            raise MonitoringRecordConflict(
                "Monitoring plan changed after preview; create a fresh preview"
            )
        current = pg_get_record("monitoring_plans", plan_id)
        if current is None:
            raise KeyError(plan_id)
        if current["version"] != expected_version:
            raise MonitoringRecordConflict(
                f"Version conflict: expected {expected_version}, "
                f"current version is {current['version']}"
            )
        previous_manifest = current["payload"]["manifest"]
        _validate_observation_changes(previous_manifest, manifest)
        preview = batch_payload.get("preview")
        valid_row_numbers = _validate_import_preview_for_commit(
            preview,
            plan_id,
            str(batch_payload.get("csv_sha256", "")),
            expected_version,
        )
        if (
            not isinstance(selected_row_numbers, list)
            or not selected_row_numbers
            or any(
                not isinstance(number, int) or isinstance(number, bool)
                for number in selected_row_numbers
            )
            or len(set(selected_row_numbers)) != len(selected_row_numbers)
            or any(number not in valid_row_numbers for number in selected_row_numbers)
        ):
            raise MonitoringRecordConflict(
                "Selected rows do not match the persisted import preview"
            )
        for field in ("intervention_id", "site_id", "geography", "boundary_version"):
            if manifest.get(field) != previous_manifest.get(field):
                raise MonitoringError(f"{field} is immutable after plan creation")
        version = expected_version + 1
        previous_hash = str(current["payload"]["current_hash"])
        event_hash = _hash_event(
            plan_id,
            version,
            "updated",
            manifest_json,
            assessment_json,
            previous_hash,
            recorded_at,
        )
        updated_preview = dict(preview)
        updated_preview["commit_receipt"] = {
            "committed_version": version,
            "committed_record_hash": event_hash,
            "selected_row_numbers": selected_row_numbers,
            "imported_observation_count": len(selected_row_numbers),
        }
        updated_batch = {
            **batch_payload,
            "status": "committed",
            "committed_at": recorded_at,
            "committed_by": reviewer.strip(),
            "commit_note": approval_note.strip(),
            "preview": updated_preview,
        }
        plan_event = {
            "version": version,
            "action": "updated",
            "manifest": manifest,
            "assessment": assessment,
            "previous_hash": previous_hash,
            "event_hash": event_hash,
            "recorded_at": recorded_at,
        }
        batch_event = {
            "batch_id": batch_id,
            "action": "committed",
            "committed_version": version,
            "committed_record_hash": event_hash,
            "selected_row_numbers": selected_row_numbers,
            "imported_observation_count": len(selected_row_numbers),
            "committed_at": recorded_at,
            "committed_by": reviewer.strip(),
            "commit_note": approval_note.strip(),
        }
        try:
            pg_update_records_atomically(
                [
                    {
                        "collection": "monitoring_plans",
                        "record_id": plan_id,
                        "expected_version": expected_version,
                        "payload": {
                            "manifest": manifest,
                            "assessment": assessment,
                            "current_hash": event_hash,
                        },
                        "event": plan_event,
                        "action": "updated",
                    },
                    {
                        "collection": "monitoring_import_batches",
                        "record_id": batch_id,
                        "expected_version": batch_record["version"],
                        "payload": updated_batch,
                        "event": batch_event,
                        "action": "updated",
                    },
                ]
            )
        except ValueError as error:
            raise MonitoringRecordConflict(str(error)) from error
        return {
            "plan_id": plan_id,
            "version": version,
            "record_hash": event_hash,
            "manifest": manifest,
            "assessment": assessment,
        }
    with _connect() as connection:
        _initialise(connection)
        connection.execute("BEGIN IMMEDIATE")
        batch = connection.execute(
            """SELECT plan_id, csv_sha256, status, preview_json, expires_at,
                      cancelled_at FROM monitoring_import_batches WHERE batch_id = ?""",
            (batch_id,),
        ).fetchone()
        if batch is None:
            raise KeyError(batch_id)
        if batch["cancelled_at"] is not None:
            raise MonitoringRecordConflict("Import batch has been cancelled")
        if batch["status"] != "ready_for_review" or batch["plan_id"] != plan_id:
            raise MonitoringRecordConflict("Import batch is no longer available for this plan")
        expires_at = datetime.fromisoformat(batch["expires_at"].replace("Z", "+00:00"))
        if expires_at <= datetime.now(UTC):
            raise MonitoringRecordConflict("Import batch has expired; create a new preview")
        current = connection.execute(
            "SELECT current_version, current_hash, manifest_json "
            "FROM monitoring_records WHERE plan_id = ?",
            (plan_id,),
        ).fetchone()
        if current is None:
            raise KeyError(plan_id)
        if current["current_version"] != expected_version:
            raise MonitoringRecordConflict(
                f"Version conflict: expected {expected_version}, "
                f"current version is {current['current_version']}"
            )
        previous_manifest = json.loads(current["manifest_json"])
        _validate_observation_changes(previous_manifest, manifest)
        try:
            preview = json.loads(batch["preview_json"])
        except (TypeError, ValueError) as error:
            raise MonitoringRecordConflict("Persisted import preview is unreadable") from error
        valid_row_numbers = _validate_import_preview_for_commit(
            preview,
            plan_id,
            batch["csv_sha256"],
            expected_version,
        )
        selected_numbers = selected_row_numbers
        if (
            not isinstance(selected_numbers, list)
            or not selected_numbers
            or any(
                not isinstance(number, int) or isinstance(number, bool)
                for number in selected_numbers
            )
            or len(set(selected_numbers)) != len(selected_numbers)
            or any(number not in valid_row_numbers for number in selected_numbers)
        ):
            raise MonitoringRecordConflict(
                "Selected rows do not match the persisted import preview"
            )
        for field in ("intervention_id", "site_id", "geography", "boundary_version"):
            if manifest.get(field) != previous_manifest.get(field):
                raise MonitoringError(f"{field} is immutable after plan creation")
        version = expected_version + 1
        previous_hash = str(current["current_hash"])
        event_hash = _hash_event(
            plan_id,
            version,
            "updated",
            manifest_json,
            assessment_json,
            previous_hash,
            recorded_at,
        )
        connection.execute(
            """INSERT INTO monitoring_events
            (plan_id, version, action, manifest_json, assessment_json,
             previous_hash, event_hash, recorded_at)
            VALUES (?, ?, 'updated', ?, ?, ?, ?, ?)""",
            (
                plan_id,
                version,
                manifest_json,
                assessment_json,
                previous_hash,
                event_hash,
                recorded_at,
            ),
        )
        connection.execute(
            """UPDATE monitoring_records SET current_version = ?, current_hash = ?,
               manifest_json = ?, assessment_json = ? WHERE plan_id = ?""",
            (version, event_hash, manifest_json, assessment_json, plan_id),
        )
        cursor = connection.execute(
            """UPDATE monitoring_import_batches
               SET status = 'committed', committed_at = ?, committed_by = ?,
                   commit_note = ?
               WHERE batch_id = ? AND status = 'ready_for_review'""",
            (recorded_at, reviewer.strip(), approval_note.strip(), batch_id),
        )
        if cursor.rowcount != 1:
            raise MonitoringRecordConflict("Import batch was consumed concurrently")
        preview["commit_receipt"] = {
            "committed_version": version,
            "committed_record_hash": event_hash,
            "selected_row_numbers": selected_row_numbers,
            "imported_observation_count": len(selected_row_numbers),
        }
        connection.execute(
            "UPDATE monitoring_import_batches SET preview_json = ? WHERE batch_id = ?",
            (_canonical(preview), batch_id),
        )
    return {
        "plan_id": plan_id,
        "version": version,
        "record_hash": event_hash,
        "manifest": manifest,
        "assessment": assessment,
    }


def get_monitoring_snapshot(plan_id: str) -> dict[str, Any] | None:
    """Read the current record and complete event history from one database snapshot."""
    if postgres_enabled():
        stored = pg_get_related_records_snapshot(
            "monitoring_plans",
            plan_id,
            ["monitoring_alert_reviews", "monitoring_import_batches"],
        )
        if stored is None:
            return None
        current = stored["record"]
        record = {
            "plan_id": plan_id,
            "version": current["version"],
            "record_hash": current["payload"]["current_hash"],
            "manifest": current["payload"]["manifest"],
            "assessment": current["payload"]["assessment"],
        }
        events = stored["events"]
        previous_hash = ""
        verified = bool(events)
        for expected_version, event in enumerate(events, start=1):
            if event["version"] != expected_version or event["previous_hash"] != previous_hash:
                verified = False
                break
            expected_hash = _hash_event(
                plan_id,
                expected_version,
                event["action"],
                _canonical(event["manifest"]),
                _canonical(event["assessment"]),
                previous_hash,
                event["recorded_at"],
            )
            if expected_hash != event["event_hash"]:
                verified = False
                break
            previous_hash = expected_hash
        verified = bool(
            verified
            and record["version"] == len(events)
            and record["record_hash"] == previous_hash
            and events[-1]["manifest"] == record["manifest"]
            and events[-1]["assessment"] == record["assessment"]
        )
        review_latest: dict[str, dict[str, Any]] = {}
        for item in stored["related"]["monitoring_alert_reviews"]:
            payload = item["payload"]
            if payload.get("plan_id") != plan_id:
                continue
            alert_id = payload.get("alert_id")
            if not isinstance(alert_id, str):
                continue
            candidate = {"review_id": item["record_id"], **payload}
            existing = review_latest.get(alert_id)
            if existing is None or (
                str(candidate.get("reviewed_at", "")),
                str(candidate["review_id"]),
            ) > (str(existing.get("reviewed_at", "")), str(existing["review_id"])):
                review_latest[alert_id] = candidate
        alert_reviews = sorted(
            review_latest.values(),
            key=lambda item: str(item.get("reviewed_at", "")),
        )
        batch_records = [
            item["payload"]
            for item in stored["related"]["monitoring_import_batches"]
            if item["payload"].get("plan_id") == plan_id
        ]
        snapshot_evaluated_at = datetime.now(UTC)
        import_batches = []
        for payload in sorted(
            batch_records,
            key=lambda item: (str(item.get("created_at", "")), str(item.get("batch_id", ""))),
        ):
            batch = {
                **payload,
                "status": _monitoring_import_status(payload, record["version"]),
            }
            import_batches.append(batch)
        snapshot_payload = {
            "plan_id": plan_id,
            "version": record["version"],
            "record_hash": record["record_hash"],
            "history_hashes": [event["event_hash"] for event in events],
            "alert_reviews": alert_reviews,
            "import_batches": [
                {
                    "batch_id": item["batch_id"],
                    "plan_id": item["plan_id"],
                    "csv_sha256": item["csv_sha256"],
                    "preview": item["preview"],
                    "status": item["status"],
                    "created_at": item["created_at"],
                    "expires_at": item["expires_at"],
                    "committed_at": item.get("committed_at"),
                    "committed_by": item.get("committed_by"),
                    "commit_note": item.get("commit_note"),
                    "cancelled_at": item.get("cancelled_at"),
                    "cancelled_by": item.get("cancelled_by"),
                    "cancellation_reason": item.get("cancellation_reason"),
                }
                for item in import_batches
            ],
        }
        capture_times = [
            datetime.fromisoformat(event["recorded_at"].replace("Z", "+00:00")) for event in events
        ]
        capture_times.extend(
            datetime.fromisoformat(item["reviewed_at"].replace("Z", "+00:00"))
            for item in alert_reviews
        )
        for item in import_batches:
            for field in ("created_at", "committed_at", "cancelled_at"):
                value = item.get(field)
                if value:
                    capture_times.append(datetime.fromisoformat(value.replace("Z", "+00:00")))
            if item["status"] == "expired" and isinstance(item.get("expires_at"), str):
                capture_times.append(
                    datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00"))
                )
        captured_at = (
            max(capture_times).astimezone(UTC).isoformat()
            if capture_times
            else datetime.now(UTC).isoformat()
        )
        snapshot_id = hashlib.sha256(_canonical(snapshot_payload).encode("utf-8")).hexdigest()
        return {
            "snapshot_id": snapshot_id,
            "captured_at": captured_at,
            "record": record,
            "history": events,
            "history_verified": verified,
            "alert_reviews": alert_reviews,
            "import_batches": snapshot_payload["import_batches"],
        }
    with _connect() as connection:
        _initialise(connection)
        connection.execute("BEGIN")
        row = connection.execute(
            "SELECT * FROM monitoring_records WHERE plan_id = ?", (plan_id,)
        ).fetchone()
        if row is None:
            return None
        event_rows = connection.execute(
            """SELECT version, action, manifest_json, assessment_json, previous_hash,
                      event_hash, recorded_at
               FROM monitoring_events WHERE plan_id = ? ORDER BY version""",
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
        record = _envelope(row)
        events = [
            {
                "version": item["version"],
                "action": item["action"],
                "manifest": json.loads(item["manifest_json"]),
                "assessment": json.loads(item["assessment_json"]),
                "previous_hash": item["previous_hash"],
                "event_hash": item["event_hash"],
                "recorded_at": item["recorded_at"],
            }
            for item in event_rows
        ]

    previous_hash = ""
    verified = bool(events)
    for expected_version, event in enumerate(events, start=1):
        if event["version"] != expected_version or event["previous_hash"] != previous_hash:
            verified = False
            break
        expected_hash = _hash_event(
            plan_id,
            expected_version,
            event["action"],
            _canonical(event["manifest"]),
            _canonical(event["assessment"]),
            previous_hash,
            event["recorded_at"],
        )
        if expected_hash != event["event_hash"]:
            verified = False
            break
        previous_hash = expected_hash
    verified = bool(
        verified
        and record["version"] == len(events)
        and record["record_hash"] == previous_hash
        and events[-1]["manifest"] == record["manifest"]
        and events[-1]["assessment"] == record["assessment"]
    )
    # Use wall-clock time only to evaluate expiring import previews. The public
    # snapshot timestamp is derived from persisted state so repeated reads agree.
    snapshot_evaluated_at = datetime.now(UTC)
    snapshot_payload = {
        "plan_id": plan_id,
        "version": record["version"],
        "record_hash": record["record_hash"],
        "history_hashes": [event["event_hash"] for event in events],
        "alert_reviews": [dict(item) for item in alert_rows],
        "import_batches": [
            {
                "batch_id": item["batch_id"],
                "plan_id": item["plan_id"],
                "csv_sha256": item["csv_sha256"],
                "preview": json.loads(item["preview_json"]),
                "status": (
                    "cancelled"
                    if item["cancelled_at"] is not None
                    else "expired"
                    if item["status"] == "ready_for_review"
                    and datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00"))
                    <= snapshot_evaluated_at
                    else "superseded"
                    if item["status"] == "ready_for_review"
                    and item["plan_version"] != json.loads(item["preview_json"]).get("plan_version")
                    else item["status"]
                ),
                "created_at": item["created_at"],
                "expires_at": item["expires_at"],
                "committed_at": item["committed_at"],
                "committed_by": item["committed_by"],
                "commit_note": item["commit_note"],
                "cancelled_at": item["cancelled_at"],
                "cancelled_by": item["cancelled_by"],
                "cancellation_reason": item["cancellation_reason"],
            }
            for item in import_rows
        ],
    }
    capture_times = [
        datetime.fromisoformat(event["recorded_at"].replace("Z", "+00:00")) for event in events
    ]
    capture_times.extend(
        datetime.fromisoformat(item["reviewed_at"].replace("Z", "+00:00")) for item in alert_rows
    )
    for item in import_rows:
        for field in ("created_at", "committed_at", "cancelled_at"):
            if item[field]:
                capture_times.append(datetime.fromisoformat(item[field].replace("Z", "+00:00")))
        if (
            item["status"] == "ready_for_review"
            and datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00"))
            <= snapshot_evaluated_at
        ):
            capture_times.append(datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00")))
    captured_at = max(capture_times).astimezone(UTC).isoformat()
    snapshot_id = hashlib.sha256(_canonical(snapshot_payload).encode("utf-8")).hexdigest()
    return {
        "snapshot_id": snapshot_id,
        "captured_at": captured_at,
        "record": record,
        "history": events,
        "history_verified": verified,
        "alert_reviews": [dict(item) for item in alert_rows],
        "import_batches": snapshot_payload["import_batches"],
    }
