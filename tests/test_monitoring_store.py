from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

import pytest

import heatadapt.monitoring_store as monitoring_store
from heatadapt.monitoring import MonitoringError
from heatadapt.monitoring_store import (
    MonitoringRecordConflict,
    create_monitoring_record,
    get_monitoring_history,
    get_monitoring_record,
    get_monitoring_snapshot,
    list_monitoring_records,
    record_monitoring_alert_review,
    update_monitoring_record,
    verify_monitoring_history,
)


def sample() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "plan_id": "persistent-001",
        "intervention_id": "tree-canopy",
        "site_id": "site-A",
        "decision_id": None,
        "feasibility_assessment_id": "feasibility-1",
        "geography": "Blantyre, Malawi",
        "boundary_version": "provisional-2018",
        "evidence_references": [],
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "indicator_type": "output",
                "name": "Trees planted",
                "unit": "trees",
                "measurement_method": "Count",
                "data_source": "Site register",
                "collection_frequency": "Monthly",
                "responsible_party": "Implementer",
                "target_direction": "higher",
                "baseline": {
                    "status": "unavailable",
                    "date": None,
                    "value": None,
                    "source_reference": None,
                },
                "target": {"date": "2027-01-01", "value": 100, "rationale": "Project plan"},
                "observations": [],
            }
        ],
    }


@pytest.fixture()
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))


def test_legacy_import_batch_schema_migrates_without_losing_records(tmp_path: Path) -> None:
    from datetime import datetime, timedelta

    from heatadapt.monitoring_store import IMPORT_BATCH_TTL_DAYS, _initialise

    database_path = tmp_path / "legacy-monitoring.sqlite3"
    created_at = "2026-01-15T10:30:00+00:00"
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute(
            """CREATE TABLE monitoring_import_batches (
                batch_id TEXT PRIMARY KEY,
                plan_id TEXT NOT NULL,
                csv_sha256 TEXT NOT NULL,
                preview_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('ready_for_review', 'committed')),
                created_at TEXT NOT NULL,
                committed_at TEXT
            )"""
        )
        connection.execute(
            """INSERT INTO monitoring_import_batches
            (batch_id, plan_id, csv_sha256, preview_json, status, created_at, committed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                "legacy-batch",
                "legacy-plan",
                "a" * 64,
                '{"plan_id":"legacy-plan"}',
                "ready_for_review",
                created_at,
                None,
            ),
        )
        _initialise(connection)
        _initialise(connection)
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(monitoring_import_batches)").fetchall()
        }
        row = connection.execute(
            """SELECT batch_id, plan_id, csv_sha256, preview_json, status,
                      created_at, expires_at, committed_by, commit_note,
                      cancelled_at, cancelled_by, cancellation_reason
               FROM monitoring_import_batches WHERE batch_id = ?""",
            ("legacy-batch",),
        ).fetchone()
        row = tuple(row) if row is not None else None
    finally:
        connection.close()

    expected_expiry = (
        datetime.fromisoformat(created_at) + timedelta(days=IMPORT_BATCH_TTL_DAYS)
    ).isoformat()
    assert {
        "expires_at",
        "committed_by",
        "commit_note",
        "cancelled_at",
        "cancelled_by",
        "cancellation_reason",
    }.issubset(columns)
    assert row == (
        "legacy-batch",
        "legacy-plan",
        "a" * 64,
        '{"plan_id":"legacy-plan"}',
        "ready_for_review",
        created_at,
        expected_expiry,
        None,
        None,
        None,
        None,
        None,
    )


def test_create_persists_version_one_and_hash_chain(database) -> None:
    created = create_monitoring_record(sample())
    assert created["version"] == 1
    assert get_monitoring_record("persistent-001")["record_hash"] == created["record_hash"]
    assert verify_monitoring_history("persistent-001")
    assert len(get_monitoring_history("persistent-001")) == 1


def test_duplicate_plan_id_is_rejected(database) -> None:
    create_monitoring_record(sample())
    with pytest.raises(MonitoringRecordConflict, match="already exists"):
        create_monitoring_record(sample())


def test_update_appends_version_and_preserves_history(database) -> None:
    create_monitoring_record(sample())
    revised = sample()
    revised["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 0,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log-1",
            "verification_method": "Pending check",
        }
    ]
    result = update_monitoring_record("persistent-001", revised, 1)
    assert result["version"] == 2
    assert len(get_monitoring_history("persistent-001")) == 2
    assert verify_monitoring_history("persistent-001")
    latest = get_monitoring_record("persistent-001")
    assert latest is not None
    assert latest["assessment"]["indicators"][0]["latest_observation"]["value"] == 0


def test_stale_version_is_rejected(database) -> None:
    create_monitoring_record(sample())
    update_monitoring_record("persistent-001", sample(), 1)
    with pytest.raises(MonitoringRecordConflict, match="Version conflict"):
        update_monitoring_record("persistent-001", sample(), 1)


def test_site_and_geography_identity_are_immutable(database) -> None:
    create_monitoring_record(sample())
    revised = sample()
    revised["site_id"] = "different-site"
    with pytest.raises(MonitoringError, match="site_id is immutable"):
        update_monitoring_record("persistent-001", revised, 1)


def test_list_returns_latest_versions(database) -> None:
    create_monitoring_record(sample())
    assert len(list_monitoring_records()) == 1
    assert list_monitoring_records()[0]["version"] == 1


def test_missing_record_history_is_none(database) -> None:
    assert get_monitoring_history("unknown") is None
    assert not verify_monitoring_history("unknown")


def test_hash_chain_detects_event_tampering(database) -> None:
    create_monitoring_record(sample())
    database_path = Path(os.environ["HEATADAPT_MONITORING_DB"])
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "UPDATE monitoring_events SET assessment_json = ? WHERE plan_id = ? AND version = 1",
            (json.dumps({"tampered": True}), "persistent-001"),
        )
    assert not verify_monitoring_history("persistent-001")


def test_persistence_round_trips_multiple_indicator_histories(database) -> None:
    plan = sample()
    second = dict(plan["indicators"][0])
    second.update(
        {
            "indicator_id": "OUT-02",
            "name": "Shade structures installed",
            "unit": "structures",
            "baseline": {
                "status": "unavailable",
                "date": None,
                "value": None,
                "source_reference": None,
            },
            "target": {"date": "2027-06-01", "value": 8, "rationale": "Site plan"},
            "observations": [
                {
                    "date": "2026-03-01",
                    "value": 2,
                    "verification_status": "recorded_unverified",
                    "source_reference": "installation-log",
                    "verification_method": "Register review",
                }
            ],
        }
    )
    plan["indicators"].append(second)
    create_monitoring_record(plan)
    saved = get_monitoring_record("persistent-001")
    assert saved is not None
    assert len(saved["manifest"]["indicators"]) == 2
    assert len(saved["assessment"]["indicators"]) == 2
    assert saved["assessment"]["indicators"][1]["latest_observation"]["value"] == 2
    assert verify_monitoring_history("persistent-001")


def test_monitoring_snapshot_freezes_alert_review_dispositions(database) -> None:
    create_monitoring_record(sample())
    before_review = get_monitoring_snapshot("persistent-001")
    assert before_review is not None
    assert before_review["alert_reviews"] == []

    record_monitoring_alert_review(
        "alert-001",
        "persistent-001",
        "OUT-01",
        "action_required",
        "Reviewer A",
        "Follow-up required.",
    )
    after_review = get_monitoring_snapshot("persistent-001")
    assert after_review is not None
    assert before_review["alert_reviews"] == []
    assert len(after_review["alert_reviews"]) == 1
    assert after_review["alert_reviews"][0]["disposition"] == "action_required"
    assert after_review["snapshot_id"] != before_review["snapshot_id"]


def test_postgres_monitoring_snapshot_includes_alert_reviews_and_import_batches(
    database,
    monkeypatch,
) -> None:
    created = create_monitoring_record(sample())
    history = get_monitoring_history("persistent-001")
    assert history is not None
    review = {
        "review_id": "review-001",
        "alert_id": "alert-001",
        "plan_id": "persistent-001",
        "indicator_id": "OUT-01",
        "disposition": "action_required",
        "reviewer": "Reviewer A",
        "notes": "Follow-up required.",
        "reviewed_at": "2026-02-01T10:00:00+00:00",
    }
    batch = {
        "batch_id": "batch-001",
        "plan_id": "persistent-001",
        "csv_sha256": "a" * 64,
        "preview": {"plan_version": 1},
        "status": "committed",
        "created_at": "2026-02-01T09:00:00+00:00",
        "expires_at": "2026-03-03T09:00:00+00:00",
        "committed_at": "2026-02-01T11:00:00+00:00",
        "committed_by": "Reviewer A",
        "commit_note": "Approved.",
        "cancelled_at": None,
        "cancelled_by": None,
        "cancellation_reason": None,
    }
    monkeypatch.setattr(monitoring_store, "postgres_enabled", lambda: True)
    monkeypatch.setattr(
        monitoring_store,
        "pg_get_related_records_snapshot",
        lambda collection, record_id, related_collections: {
            "record": {
                "payload": {
                    "manifest": created["manifest"],
                    "assessment": created["assessment"],
                    "current_hash": created["record_hash"],
                },
                "version": created["version"],
            },
            "events": history,
            "related": {
                "monitoring_alert_reviews": [
                    {"record_id": "review-001", "payload": review, "version": 1},
                ],
                "monitoring_import_batches": [
                    {"record_id": "batch-001", "payload": batch, "version": 2},
                ],
            },
        },
    )

    snapshot = get_monitoring_snapshot("persistent-001")

    assert snapshot is not None
    assert snapshot["history_verified"] is True
    assert snapshot["alert_reviews"] == [review]
    assert snapshot["import_batches"][0]["batch_id"] == "batch-001"
    assert snapshot["import_batches"][0]["committed_by"] == "Reviewer A"


def test_postgres_import_commit_updates_plan_and_batch_atomically(
    database,
    monkeypatch,
) -> None:
    created = create_monitoring_record(sample())
    manifest = created["manifest"]
    manifest["indicators"][0]["observations"].append(
        {
            "date": "2026-02-10",
            "value": 12,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register-2026-02",
            "verification_method": "CSV import; site register review",
            "verified_by": None,
            "notes": "Approved by Reviewer A.",
        }
    )
    csv_hash = "a" * 64
    preview = {
        "record_type": "monitoring_csv_import_preview",
        "plan_id": "persistent-001",
        "plan_version": 1,
        "csv_sha256": csv_hash,
        "status": "ready_for_review",
        "row_count": 1,
        "valid_row_count": 1,
        "rejected_row_count": 0,
        "rows": [
            {
                "row_number": 2,
                "plan_id": "persistent-001",
                "indicator_id": "OUT-01",
                "date": "2026-02-10",
                "value": 12,
                "source_reference": "site-register-2026-02",
                "verification_method": "site register review",
                "status": "valid",
                "errors": [],
            }
        ],
    }
    plan_record = {
        "version": 1,
        "payload": {
            "manifest": created["manifest"],
            "assessment": created["assessment"],
            "current_hash": created["record_hash"],
        },
    }
    batch_record = {
        "version": 1,
        "payload": {
            "batch_id": "batch-001",
            "plan_id": "persistent-001",
            "csv_sha256": csv_hash,
            "preview": preview,
            "status": "ready_for_review",
            "created_at": "2026-02-01T09:00:00+00:00",
            "expires_at": "2027-02-01T09:00:00+00:00",
            "committed_at": None,
            "committed_by": None,
            "commit_note": None,
            "cancelled_at": None,
            "cancelled_by": None,
            "cancellation_reason": None,
        },
    }
    updates = []
    monkeypatch.setattr(monitoring_store, "postgres_enabled", lambda: True)

    def get_record(collection: str, record_id: str):
        if collection == "monitoring_plans":
            return plan_record
        if collection == "monitoring_import_batches":
            return batch_record
        return None

    monkeypatch.setattr(monitoring_store, "pg_get_record", get_record)
    monkeypatch.setattr(
        monitoring_store,
        "pg_update_records_atomically",
        lambda records: updates.extend(records),
    )

    saved = monitoring_store.commit_monitoring_import_record(
        "persistent-001",
        manifest,
        1,
        "batch-001",
        "Reviewer A",
        "Approved for import.",
        [2],
    )

    assert saved["version"] == 2
    assert len(updates) == 2
    assert {item["collection"] for item in updates} == {
        "monitoring_plans",
        "monitoring_import_batches",
    }
    batch_update = next(
        item for item in updates if item["collection"] == "monitoring_import_batches"
    )
    assert batch_update["payload"]["status"] == "committed"
    assert batch_update["payload"]["preview"]["commit_receipt"]["selected_row_numbers"] == [2]
