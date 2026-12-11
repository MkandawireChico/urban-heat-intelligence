"""Small, secret-safe connectivity check for the UHI Supabase database."""
from __future__ import annotations

import os

import psycopg
from psycopg.rows import tuple_row


def check_database_connection() -> None:
    """Check the restricted application role and required UHI tables."""
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured")

    try:
        with psycopg.connect(
            database_url,
            connect_timeout=8,
            sslmode="require",
            row_factory=tuple_row,
        ) as connection:
            row = connection.execute(
                """
                SELECT current_user,
                       to_regclass('uhi.application_records') IS NOT NULL,
                       to_regclass('uhi.audit_events') IS NOT NULL
                """
            ).fetchone()
    except psycopg.Error as error:
        raise RuntimeError("Supabase PostgreSQL connection failed") from error

    if row is None or row[0] != "uhi_app" or row[1] is not True or row[2] is not True:
        raise RuntimeError("UHI database role or schema verification failed")
