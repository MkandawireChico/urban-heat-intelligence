from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

import pytest

from heatadapt.monitoring import MonitoringError
from heatadapt.monitoring_store import (
    MonitoringRecordConflict,
    create_monitoring_record,
    get_monitoring_history,
    get_monitoring_record,
    get_monitoring_snapshot,
    record_monitoring_alert_review,
    list_monitoring_records,
    update_monitoring_record,
    verify_monitoring_history,
)


def sample() -> dict[str, object]:
    return {
        "schema_version": "1.0", "plan_id": "persistent-001",
        "intervention_id": "tree-canopy", "site_id": "site-A",
        "decision_id": None, "feasibility_assessment_id": "feasibility-1",
        "geography": "Blantyre, Malawi", "boundary_version": "provisional-2018",
        "evidence_references": [],
        "indicators": [{
            "indicator_id": "OUT-01", "indicator_type": "output",
            "name": "Trees planted", "unit": "trees",
            "measurement_method": "Count", "data_source": "Site register",
            "collection_frequency": "Monthly", "responsible_party": "Implementer",
            "target_direction": "higher",
            "baseline": {"status": "unavailable", "date": None, "value": None,
                         "source_reference": None},
            "target": {"date": "2027-01-01", "value": 100, "rationale": "Project plan"},
            "observations": [],
        }],
    }


@pytest.fixture()
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))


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
    revised["indicators"][0]["observations"] = [{
        "date": "2026-02-01", "value": 0,
        "verification_status": "recorded_unverified",
        "source_reference": "field-log-1", "verification_method": "Pending check",
    }]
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
    second.update({
        "indicator_id": "OUT-02", "name": "Shade structures installed",
        "unit": "structures",
        "baseline": {"status": "unavailable", "date": None, "value": None,
                     "source_reference": None},
        "target": {"date": "2027-06-01", "value": 8, "rationale": "Site plan"},
        "observations": [{
            "date": "2026-03-01", "value": 2,
            "verification_status": "recorded_unverified",
            "source_reference": "installation-log",
            "verification_method": "Register review",
        }],
    })
    plan["indicators"].append(second)
    created = create_monitoring_record(plan)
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
        "alert-001", "persistent-001", "OUT-01",
        "action_required", "Reviewer A", "Follow-up required.",
    )
    after_review = get_monitoring_snapshot("persistent-001")
    assert after_review is not None
    assert before_review["alert_reviews"] == []
    assert len(after_review["alert_reviews"]) == 1
    assert after_review["alert_reviews"][0]["disposition"] == "action_required"
    assert after_review["snapshot_id"] != before_review["snapshot_id"]


def test_postgres_alert_reviews_use_authenticated_audit_actor(monkeypatch) -> None:
    import heatadapt.monitoring_store as store

    captured: dict[str, object] = {}
    monkeypatch.setattr(store, "postgres_enabled", lambda: True)

    def append(collection, record_id, action, event, actor_id):
        captured.update({
            "collection": collection, "record_id": record_id,
            "action": action, "event": event, "actor_id": actor_id,
        })
        return 42

    monkeypatch.setattr(store, "pg_append_audit_event", append)
    result = record_monitoring_alert_review(
        "alert-001", "plan-001", "OUT-01", "reviewed",
        "Display reviewer", "Checked source.", actor_id="supabase-user-123",
    )

    assert result["review_id"] == 42
    assert captured["collection"] == "monitoring_alert_reviews"
    assert captured["record_id"] == "alert-001"
    assert captured["action"] == "reviewed"
    assert captured["actor_id"] == "supabase-user-123"
    assert isinstance(captured["event"], dict)
    assert captured["event"].get("reviewer") == "Display reviewer"


def test_postgres_alert_review_rejects_missing_authenticated_actor(monkeypatch) -> None:
    import heatadapt.monitoring_store as store

    monkeypatch.setattr(store, "postgres_enabled", lambda: True)
    with pytest.raises(ValueError, match="Authenticated actor ID"):
        record_monitoring_alert_review(
            "alert-001", "plan-001", "OUT-01", "reviewed",
            "Display reviewer", "Checked source.",
        )
