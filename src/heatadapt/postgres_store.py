"""PostgreSQL persistence primitives for the UHI application role."""
from __future__ import annotations

import os
from typing import Any

import psycopg
from psycopg.rows import dict_row, tuple_row
from psycopg.types.json import Jsonb


def _connect() -> psycopg.Connection:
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


def check_database_connection() -> None:
    """Check the restricted application role and required UHI tables."""
    try:
        with _connect() as connection:
            row = connection.execute(
                """SELECT current_user AS role,
                          to_regclass('uhi.application_records') IS NOT NULL AS records,
                          to_regclass('uhi.audit_events') IS NOT NULL AS events"""
            ).fetchone()
    except psycopg.Error as error:
        raise RuntimeError("Supabase PostgreSQL connection failed") from error
    if row is None or row["role"] != "uhi_app" or not row["records"] or not row["events"]:
        raise RuntimeError("UHI database role or schema verification failed")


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
    return [{"record_id": row["record_id"], "payload": row["payload"],
             "version": row["version"]} for row in rows]


def get_events(collection: str, record_id: str) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT event_payload, created_at FROM uhi.audit_events
               WHERE collection = %s AND record_id = %s ORDER BY id""",
            (collection, record_id),
        ).fetchall()
    return [dict(row["event_payload"]) for row in rows]


def create_record(
    collection: str, record_id: str, payload: dict[str, Any],
    event: dict[str, Any], action: str = "created",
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
    collection: str, record_id: str, expected_version: int,
    payload: dict[str, Any], event: dict[str, Any],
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
