"""Append-only, hash-chained decision record ledger backed by SQLite.

The ledger is an application foundation. Deployments must place the database on
persistent storage and protect write endpoints with authenticated role controls.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from heatadapt.postgres_store import create_record as pg_create_record
from heatadapt.postgres_store import get_events as pg_get_events
from heatadapt.postgres_store import get_record as pg_get_record
from heatadapt.postgres_store import list_records as pg_list_records
from heatadapt.postgres_store import postgres_enabled
from heatadapt.postgres_store import update_record as pg_update_record

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = PROJECT_ROOT / "schemas" / "decision-log.schema.json"
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "decision_log.sqlite3"

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "proposed": {"evidence_review", "on_hold", "rejected"},
    "evidence_review": {"on_hold", "reviewed", "rejected"},
    "on_hold": {"evidence_review", "reviewed", "rejected"},
    "reviewed": {"approved", "rejected", "on_hold"},
    "approved": {"superseded"},
    "rejected": {"superseded"},
    "superseded": set(),
}


class DecisionRecordError(ValueError):
    """Raised when a decision record violates its schema or lifecycle."""


class DecisionConflictError(DecisionRecordError):
    """Raised when a record version or decision transition conflicts."""


def _database_path() -> Path:
    configured = os.environ.get("HEATADAPT_DECISION_DB")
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


def _schema_validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    record_schema = schema["properties"]["records"]["items"]
    return Draft202012Validator(record_schema, format_checker=FormatChecker())


def validate_decision_record(record: dict[str, Any]) -> None:
    """Validate a complete record against the published JSON Schema."""
    errors = sorted(
        _schema_validator().iter_errors(record),
        key=lambda error: list(error.absolute_path),
    )
    if errors:
        first = errors[0]
        location = ".".join(str(part) for part in first.absolute_path) or "record"
        raise DecisionRecordError(f"{location}: {first.message}")

    if record["status"] == "approved":
        review = record["review"]
        decision = record["decision"]
        if not review["reviewer"].strip() or not review.get("review_date"):
            raise DecisionRecordError("Approved records require a named reviewer and review date")
        if decision["outcome"] != "approved":
            raise DecisionRecordError("Approved status requires an approved decision outcome")
        if not decision["decision_maker"].strip() or not decision.get("decision_date"):
            raise DecisionRecordError("Approved records require a decision maker and decision date")
        if any(item["status"] in {"fail", "pending"} for item in record["constraints"]):
            raise DecisionRecordError(
                "Failed or pending constraints prevent approval; resolve or formally scope them"
            )


def _canonical_json(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _event_hash(
    decision_id: str,
    version: int,
    action: str,
    record_json: str,
    previous_hash: str,
    recorded_at: str,
) -> str:
    payload = {
        "decision_id": decision_id,
        "version": version,
        "action": action,
        "record_json": record_json,
        "previous_hash": previous_hash,
        "recorded_at": recorded_at,
    }
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _initialise(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS decision_records (
            decision_id TEXT PRIMARY KEY,
            current_version INTEGER NOT NULL,
            current_hash TEXT NOT NULL,
            record_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS decision_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            decision_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            action TEXT NOT NULL CHECK (action IN ('created', 'updated')),
            record_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE,
            recorded_at TEXT NOT NULL,
            UNIQUE(decision_id, version),
            FOREIGN KEY(decision_id) REFERENCES decision_records(decision_id)
                DEFERRABLE INITIALLY DEFERRED
        );
        """
    )


def create_decision_record(record: dict[str, Any]) -> dict[str, Any]:
    """Create version 1 and its immutable audit event."""
    validate_decision_record(record)
    if record["status"] != "proposed":
        raise DecisionConflictError("New decision records must start in proposed status")
    decision_id = record["decision_id"]
    record_json = _canonical_json(record)
    recorded_at = datetime.now(UTC).isoformat()
    event_hash = _event_hash(decision_id, 1, "created", record_json, "", recorded_at)

    if postgres_enabled():
        try:
            pg_create_record(
                "decisions",
                decision_id,
                {"record": record, "current_hash": event_hash},
                {
                    "version": 1,
                    "action": "created",
                    "record": record,
                    "previous_hash": "",
                    "event_hash": event_hash,
                    "recorded_at": recorded_at,
                },
            )
        except ValueError as error:
            raise DecisionConflictError(f"Decision ID already exists: {decision_id}") from error
        return {
            "decision_id": decision_id,
            "version": 1,
            "record_hash": event_hash,
            "record": record,
        }

    with _connect() as connection:
        _initialise(connection)
        existing = connection.execute(
            "SELECT 1 FROM decision_records WHERE decision_id = ?",
            (decision_id,),
        ).fetchone()
        if existing:
            raise DecisionConflictError(f"Decision ID already exists: {decision_id}")
        connection.execute(
            """
            INSERT INTO decision_records
            (decision_id, current_version, current_hash, record_json)
            VALUES (?, 1, ?, ?)
            """,
            (decision_id, event_hash, record_json),
        )
        connection.execute(
            """
            INSERT INTO decision_events
            (decision_id, version, action, record_json, previous_hash, event_hash, recorded_at)
            VALUES (?, 1, 'created', ?, '', ?, ?)
            """,
            (decision_id, record_json, event_hash, recorded_at),
        )
    return {
        "decision_id": decision_id,
        "version": 1,
        "record_hash": event_hash,
        "record": record,
    }


def update_decision_record(
    decision_id: str,
    record: dict[str, Any],
    expected_version: int,
) -> dict[str, Any]:
    """Append a new version after optimistic concurrency and lifecycle checks."""
    validate_decision_record(record)
    if record["decision_id"] != decision_id:
        raise DecisionRecordError("Path decision_id must match record decision_id")

    if postgres_enabled():
        stored = pg_get_record("decisions", decision_id)
        if stored is None:
            raise KeyError(decision_id)
        if stored["version"] != expected_version:
            raise DecisionConflictError(
                f"Version conflict: expected {expected_version}, current version is {stored['version']}"
            )
        previous_record = stored["payload"]["record"]
        old_status, new_status = previous_record["status"], record["status"]
        if old_status in {"approved", "rejected", "superseded"} and new_status == old_status:
            raise DecisionConflictError(
                "Terminal decisions cannot be edited; create a new record or supersede the decision"
            )
        if new_status != old_status and new_status not in ALLOWED_TRANSITIONS[old_status]:
            raise DecisionConflictError(
                f"Invalid decision lifecycle transition: {old_status} -> {new_status}"
            )
        if record["decision_id"] != previous_record["decision_id"]:
            raise DecisionRecordError("Decision identifiers are immutable")
        version = expected_version + 1
        previous_hash = str(stored["payload"]["current_hash"])
        record_json = _canonical_json(record)
        recorded_at = datetime.now(UTC).isoformat()
        event_hash = _event_hash(
            decision_id, version, "updated", record_json, previous_hash, recorded_at
        )
        try:
            pg_update_record(
                "decisions",
                decision_id,
                expected_version,
                {"record": record, "current_hash": event_hash},
                {
                    "version": version,
                    "action": "updated",
                    "record": record,
                    "previous_hash": previous_hash,
                    "event_hash": event_hash,
                    "recorded_at": recorded_at,
                },
            )
        except ValueError as error:
            raise DecisionConflictError(str(error)) from error
        return {
            "decision_id": decision_id,
            "version": version,
            "record_hash": event_hash,
            "record": record,
        }

    with _connect() as connection:
        _initialise(connection)
        connection.execute("BEGIN IMMEDIATE")
        current = connection.execute(
            "SELECT current_version, current_hash, record_json "
            "FROM decision_records WHERE decision_id = ?",
            (decision_id,),
        ).fetchone()
        if current is None:
            raise KeyError(decision_id)
        if current["current_version"] != expected_version:
            raise DecisionConflictError(
                f"Version conflict: expected {expected_version}, "
                f"current version is {current['current_version']}"
            )

        previous_record = json.loads(current["record_json"])
        old_status = previous_record["status"]
        new_status = record["status"]
        if old_status in {"approved", "rejected", "superseded"} and new_status == old_status:
            raise DecisionConflictError(
                "Terminal decisions cannot be edited; create a new record or supersede the decision"
            )
        if new_status != old_status and new_status not in ALLOWED_TRANSITIONS[old_status]:
            raise DecisionConflictError(
                f"Invalid decision lifecycle transition: {old_status} -> {new_status}"
            )
        if record["decision_id"] != previous_record["decision_id"]:
            raise DecisionRecordError("Decision identifiers are immutable")

        version = expected_version + 1
        previous_hash = str(current["current_hash"])
        record_json = _canonical_json(record)
        recorded_at = datetime.now(UTC).isoformat()
        event_hash = _event_hash(
            decision_id, version, "updated", record_json, previous_hash, recorded_at
        )
        connection.execute(
            """
            INSERT INTO decision_events
            (decision_id, version, action, record_json, previous_hash, event_hash, recorded_at)
            VALUES (?, ?, 'updated', ?, ?, ?, ?)
            """,
            (decision_id, version, record_json, previous_hash, event_hash, recorded_at),
        )
        connection.execute(
            """
            UPDATE decision_records
            SET current_version = ?, current_hash = ?, record_json = ?
            WHERE decision_id = ?
            """,
            (version, event_hash, record_json, decision_id),
        )

    return {
        "decision_id": decision_id,
        "version": version,
        "record_hash": event_hash,
        "record": record,
    }


def get_decision_record(decision_id: str) -> dict[str, Any] | None:
    """Return the latest record and its current audit hash."""
    if postgres_enabled():
        stored = pg_get_record("decisions", decision_id)
        if stored is None:
            return None
        return {
            "decision_id": decision_id,
            "version": stored["version"],
            "record_hash": stored["payload"]["current_hash"],
            "record": stored["payload"]["record"],
        }

    with _connect() as connection:
        _initialise(connection)
        row = connection.execute(
            "SELECT current_version, current_hash, record_json "
            "FROM decision_records WHERE decision_id = ?",
            (decision_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "decision_id": decision_id,
        "version": row["current_version"],
        "record_hash": row["current_hash"],
        "record": json.loads(row["record_json"]),
    }


def list_decision_records() -> list[dict[str, Any]]:
    """Return latest versions ordered by stable decision ID."""
    if postgres_enabled():
        return [
            {
                "decision_id": item["record_id"],
                "version": item["version"],
                "record_hash": item["payload"]["current_hash"],
                "record": item["payload"]["record"],
            }
            for item in pg_list_records("decisions")
        ]

    with _connect() as connection:
        _initialise(connection)
        rows = connection.execute(
            "SELECT decision_id, current_version, current_hash, record_json "
            "FROM decision_records ORDER BY decision_id"
        ).fetchall()
    return [
        {
            "decision_id": row["decision_id"],
            "version": row["current_version"],
            "record_hash": row["current_hash"],
            "record": json.loads(row["record_json"]),
        }
        for row in rows
    ]


def get_decision_history(decision_id: str) -> list[dict[str, Any]] | None:
    """Return immutable event history for one decision."""
    if postgres_enabled():
        if pg_get_record("decisions", decision_id) is None:
            return None
        return pg_get_events("decisions", decision_id)

    with _connect() as connection:
        _initialise(connection)
        exists = connection.execute(
            "SELECT 1 FROM decision_records WHERE decision_id = ?",
            (decision_id,),
        ).fetchone()
        if exists is None:
            return None
        rows = connection.execute(
            """
            SELECT version, action, record_json, previous_hash, event_hash, recorded_at
            FROM decision_events WHERE decision_id = ? ORDER BY version
            """,
            (decision_id,),
        ).fetchall()
    return [
        {
            "version": row["version"],
            "action": row["action"],
            "record": json.loads(row["record_json"]),
            "previous_hash": row["previous_hash"],
            "event_hash": row["event_hash"],
            "recorded_at": row["recorded_at"],
        }
        for row in rows
    ]


def verify_decision_history(decision_id: str) -> bool:
    """Verify the hash chain and current snapshot for tamper evidence."""
    history = get_decision_history(decision_id)
    if history is None:
        return False
    previous_hash = ""
    for expected_version, event in enumerate(history, start=1):
        if event["version"] != expected_version or event["previous_hash"] != previous_hash:
            return False
        record_json = _canonical_json(event["record"])
        expected_hash = _event_hash(
            decision_id,
            expected_version,
            event["action"],
            record_json,
            previous_hash,
            event["recorded_at"],
        )
        if expected_hash != event["event_hash"]:
            return False
        previous_hash = expected_hash
    current = get_decision_record(decision_id)
    return bool(
        history
        and current
        and current["version"] == len(history)
        and current["record_hash"] == previous_hash
    )
