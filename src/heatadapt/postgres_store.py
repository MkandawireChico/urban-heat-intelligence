"""PostgreSQL persistence primitives for the UHI application role."""

from __future__ import annotations

import logging
import os
import re
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

logger = logging.getLogger(__name__)


def _connect() -> psycopg.Connection[dict[str, Any]]:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(url, connect_timeout=8, sslmode="require", row_factory=dict_row)


def postgres_enabled() -> bool:
    """Enable persistent writes only after API authentication is configured."""
    return (
        bool(os.environ.get("DATABASE_URL"))
        and os.environ.get("UHI_ENABLE_PERSISTENCE", "").lower() == "true"
    )


class DatabaseConnectionError(RuntimeError):
    """Safe database diagnostic with no connection string or server message."""

    def __init__(self, reason: str, sqlstate: str | None = None) -> None:
        self.reason = reason
        self.sqlstate = sqlstate
        super().__init__(reason)


def _database_error_reason(error: psycopg.Error) -> str:
    """Map PostgreSQL errors to safe, actionable diagnostic categories."""
    state = error.sqlstate or ""
    if state.startswith("28"):
        return "authentication_failed"
    if state == "3D000":
        return "database_not_found"
    if state == "3F000":
        return "schema_not_found"
    if state == "42501":
        return "permission_denied"
    if state == "42P01":
        return "required_table_missing"
    if state == "42703":
        return "database_column_missing"
    if state == "42601":
        return "sql_syntax_error"
    if state == "57P03":
        return "server_unavailable"
    if state.startswith("08"):
        return "connection_failed"

    # libpq and client-side ProgrammingError instances do not always carry
    # a SQLSTATE. Map known patterns to safe categories; never return the
    # raw server message, DSN, or credentials to the API client.
    message = str(error).lower()
    if "password authentication failed" in message or "authentication failed" in message:
        return "authentication_failed"
    if "no password supplied" in message:
        return "password_missing"
    if "invalid dsn" in message or "invalid connection string" in message:
        return "invalid_connection_string"
    if "invalid connection option" in message:
        return "invalid_connection_option"
    if "permission denied" in message:
        return "permission_denied"
    if "does not exist" in message and "relation" in message:
        return "required_table_missing"
    if "does not exist" in message and "column" in message:
        return "database_column_missing"
    if "does not exist" in message and "schema" in message:
        return "schema_not_found"
    if "syntax error" in message:
        return "sql_syntax_error"
    if "could not translate host name" in message or "name or service not known" in message:
        return "dns_resolution_failed"
    if "timeout expired" in message or "timed out" in message:
        return "connection_timeout"
    if "connection refused" in message:
        return "connection_refused"
    if "ssl" in message or "certificate" in message:
        return "ssl_error"
    if isinstance(error, psycopg.OperationalError):
        return "connection_failed"
    if isinstance(error, psycopg.InterfaceError):
        return "driver_interface_error"
    if isinstance(error, psycopg.ProgrammingError):
        return "database_programming_error"
    return "postgresql_error"


def check_database_connection() -> None:
    """Check the restricted application role and required UHI tables."""
    if not os.environ.get("DATABASE_URL"):
        raise DatabaseConnectionError("database_url_missing")
    try:
        with _connect() as connection:
            row = connection.execute(
                """SELECT current_user AS role,
                          to_regclass('uhi.application_records') IS NOT NULL AS records,
                          to_regclass('uhi.audit_events') IS NOT NULL AS events"""
            ).fetchone()
    except psycopg.Error as error:
        reason = _database_error_reason(error)
        # Log a bounded diagnostic, never the configured DATABASE_URL.
        detail = str(error)
        detail = re.sub(r"(?i)postgres(?:ql)?://[^\s'\"]+", "postgresql://[REDACTED]", detail)
        detail = re.sub(r"(?i)(password\s*[=:]\s*)[^\s,;]+", r"\1[REDACTED]", detail)
        detail = re.sub(r"(?i)(user\s*[=:]\s*)[^\s,;]+", r"\1[REDACTED]", detail)
        logger.error(
            "Database health check failed: category=%s exception=%s sqlstate=%s detail=%s",
            reason,
            type(error).__name__,
            error.sqlstate,
            detail[:400],
        )
        raise DatabaseConnectionError(reason, error.sqlstate) from error
    if row is None or row["role"] != "uhi_app":
        raise DatabaseConnectionError("application_role_mismatch")
    if not row["records"] or not row["events"]:
        raise DatabaseConnectionError("required_tables_missing")


def get_record(collection: str, record_id: str) -> dict[str, Any] | None:
    with _connect() as connection:
        row = connection.execute(
            """SELECT payload, version FROM uhi.application_records
               WHERE collection = %s AND record_id = %s""",
            (collection, record_id),
        ).fetchone()
    if row is None:
        return None
    return {"payload": row["payload"], "version": row["version"]}


def list_records(collection: str) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT record_id, payload, version FROM uhi.application_records
               WHERE collection = %s ORDER BY record_id""",
            (collection,),
        ).fetchall()
    return [
        {"record_id": row["record_id"], "payload": row["payload"], "version": row["version"]}
        for row in rows
    ]


def get_events(collection: str, record_id: str) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT event_payload, created_at FROM uhi.audit_events
               WHERE collection = %s AND record_id = %s ORDER BY id""",
            (collection, record_id),
        ).fetchall()
    return [dict(row["event_payload"]) for row in rows]


def create_record(
    collection: str,
    record_id: str,
    payload: dict[str, Any],
    event: dict[str, Any],
    action: str = "created",
) -> None:
    try:
        with _connect() as connection:
            connection.execute(
                """INSERT INTO uhi.application_records
                   (collection, record_id, payload, version)
                   VALUES (%s, %s, %s, 1)""",
                (collection, record_id, Jsonb(payload)),
            )
            connection.execute(
                """INSERT INTO uhi.audit_events
                   (collection, record_id, action, actor, event_payload)
                   VALUES (%s, %s, %s, 'api', %s)""",
                (collection, record_id, action, Jsonb(event)),
            )
    except psycopg.errors.UniqueViolation as error:
        raise ValueError(f"{collection} record already exists: {record_id}") from error


def update_record(
    collection: str,
    record_id: str,
    expected_version: int,
    payload: dict[str, Any],
    event: dict[str, Any],
) -> None:
    with _connect() as connection:
        current = connection.execute(
            """SELECT version FROM uhi.application_records
               WHERE collection = %s AND record_id = %s FOR UPDATE""",
            (collection, record_id),
        ).fetchone()
        if current is None:
            raise KeyError(record_id)
        if current["version"] != expected_version:
            raise ValueError(
                f"Version conflict: expected {expected_version}, current version is {current['version']}"
            )
        connection.execute(
            """UPDATE uhi.application_records
               SET payload = %s, version = %s, updated_at = now()
               WHERE collection = %s AND record_id = %s""",
            (Jsonb(payload), expected_version + 1, collection, record_id),
        )
        connection.execute(
            """INSERT INTO uhi.audit_events
               (collection, record_id, action, actor, event_payload)
               VALUES (%s, %s, 'updated', 'api', %s)""",
            (collection, record_id, Jsonb(event)),
        )


def get_related_records_snapshot(
    collection: str,
    record_id: str,
    related_collections: list[str],
) -> dict[str, Any] | None:
    """Read a record, its audit chain and related collections from one MVCC snapshot."""
    with _connect() as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        current = connection.execute(
            """SELECT payload, version FROM uhi.application_records
               WHERE collection = %s AND record_id = %s""",
            (collection, record_id),
        ).fetchone()
        if current is None:
            return None
        events = connection.execute(
            """SELECT event_payload FROM uhi.audit_events
               WHERE collection = %s AND record_id = %s ORDER BY id""",
            (collection, record_id),
        ).fetchall()
        related: dict[str, list[dict[str, Any]]] = {}
        for related_collection in related_collections:
            rows = connection.execute(
                """SELECT record_id, payload, version
                   FROM uhi.application_records
                   WHERE collection = %s ORDER BY record_id""",
                (related_collection,),
            ).fetchall()
            related[related_collection] = [
                {
                    "record_id": row["record_id"],
                    "payload": row["payload"],
                    "version": row["version"],
                }
                for row in rows
            ]
    return {
        "record": {"payload": current["payload"], "version": current["version"]},
        "events": [row["event_payload"] for row in events],
        "related": related,
    }


def update_records_atomically(updates: list[dict[str, Any]]) -> None:
    """Version-check and update multiple records with audit events in one transaction."""
    if not updates:
        raise ValueError("At least one record update is required")
    identities = [(str(item["collection"]), str(item["record_id"])) for item in updates]
    if len(set(identities)) != len(identities):
        raise ValueError("A record must appear only once in an atomic update")
    by_identity = {(str(item["collection"]), str(item["record_id"])): item for item in updates}
    with _connect() as connection:
        current_versions: dict[tuple[str, str], int] = {}
        for identity in sorted(by_identity):
            item = by_identity[identity]
            current = connection.execute(
                """SELECT version FROM uhi.application_records
                   WHERE collection = %s AND record_id = %s FOR UPDATE""",
                identity,
            ).fetchone()
            if current is None:
                raise KeyError(identity[1])
            expected = item["expected_version"]
            if current["version"] != expected:
                raise ValueError(
                    f"Version conflict for {identity[0]} {identity[1]}: "
                    f"expected {expected}, current version is {current['version']}"
                )
            current_versions[identity] = current["version"]
        for identity in sorted(by_identity):
            item = by_identity[identity]
            next_version = current_versions[identity] + 1
            connection.execute(
                """UPDATE uhi.application_records
                   SET payload = %s, version = %s, updated_at = now()
                   WHERE collection = %s AND record_id = %s""",
                (Jsonb(item["payload"]), next_version, *identity),
            )
            connection.execute(
                """INSERT INTO uhi.audit_events
                   (collection, record_id, action, actor, event_payload)
                   VALUES (%s, %s, %s, %s, %s)""",
                (
                    identity[0],
                    identity[1],
                    item.get("action", "updated"),
                    item.get("actor", "api"),
                    Jsonb(item["event"]),
                ),
            )


def register_dataset_asset(record: dict[str, Any]) -> str:
    """Insert or refresh a private, provenance-linked dataset asset record."""
    with _connect() as connection:
        connection.execute(
            """UPDATE uhi.dataset_registry
               SET is_current = false, updated_at = now()
               WHERE dataset_key = %s
                 AND is_current = true
                 AND version <> %s""",
            (record["dataset_key"], record["version"]),
        )
        row = connection.execute(
            """INSERT INTO uhi.dataset_registry (
                   dataset_key, version, title, theme, data_role, bucket_id,
                   object_path, media_type, file_size_bytes, checksum_sha256,
                   lifecycle_status, review_status, visibility, is_current,
                   created_by, metadata
               )
               VALUES (
                   %(dataset_key)s, %(version)s, %(title)s, %(theme)s, %(data_role)s,
                   %(bucket_id)s, %(object_path)s, %(media_type)s, %(file_size_bytes)s,
                   %(checksum_sha256)s, %(lifecycle_status)s, %(review_status)s,
                   %(visibility)s, %(is_current)s, %(created_by)s, %(metadata)s
               )
               ON CONFLICT (dataset_key, version) DO UPDATE
               SET title = EXCLUDED.title,
                   theme = EXCLUDED.theme,
                   data_role = CASE
                       WHEN uhi.dataset_registry.visibility = 'published'
                           THEN uhi.dataset_registry.data_role
                       ELSE EXCLUDED.data_role
                   END,
                   object_path = CASE
                       WHEN uhi.dataset_registry.visibility = 'published'
                           THEN uhi.dataset_registry.object_path
                       ELSE EXCLUDED.object_path
                   END,
                   media_type = EXCLUDED.media_type,
                   file_size_bytes = EXCLUDED.file_size_bytes,
                   checksum_sha256 = EXCLUDED.checksum_sha256,
                   is_current = EXCLUDED.is_current,
                   metadata = EXCLUDED.metadata,
                   updated_at = now()
               RETURNING dataset_id""",
            {**record, "metadata": Jsonb(record["metadata"])},
        ).fetchone()
    if row is None:
        raise RuntimeError("Dataset registry did not return the inserted record")
    return str(row["dataset_id"])


def publish_dataset_asset(
    bucket_id: str, source_path: str, destination_path: str
) -> str | None:
    """Record a storage move without marking scientific review as approved."""
    with _connect() as connection:
        row = connection.execute(
            """UPDATE uhi.dataset_registry
               SET object_path = %s,
                   data_role = 'published',
                   lifecycle_status = 'available',
                   visibility = 'published',
                   published_at = now(),
                   updated_at = now()
               WHERE bucket_id = %s
                 AND object_path = %s
                 AND visibility = 'private'
               RETURNING dataset_id""",
            (destination_path, bucket_id, source_path),
        ).fetchone()
    return str(row["dataset_id"]) if row else None


def delete_private_dataset_asset(bucket_id: str, object_path: str) -> str | None:
    """Remove registry metadata only for an object still in private intake."""
    with _connect() as connection:
        row = connection.execute(
            """DELETE FROM uhi.dataset_registry
               WHERE bucket_id = %s
                 AND object_path = %s
                 AND visibility = 'private'
               RETURNING dataset_id""",
            (bucket_id, object_path),
        ).fetchone()
    return str(row["dataset_id"]) if row else None

