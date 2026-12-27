from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient

from heatadapt.api import app

EVIDENCE_CHECKLIST = {
    "source_material_examined": True,
    "site_and_date_match": True,
    "indicator_and_unit_match": True,
    "method_matches_indicator": True,
    "transcription_reconciled": True,
}


def manifest(plan_id: str = "api-monitor-1") -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "plan_id": plan_id,
        "intervention_id": "tree-canopy",
        "site_id": "site-1",
        "decision_id": None,
        "feasibility_assessment_id": "feasibility-1",
        "geography": "Blantyre, Malawi",
        "boundary_version": "provisional-2018",
        "evidence_references": [],
        "indicators": [
            {
                "indicator_id": "OUT-1",
                "indicator_type": "output",
                "name": "Trees planted",
                "unit": "trees",
                "measurement_method": "Count",
                "data_source": "Register",
                "collection_frequency": "Monthly",
                "responsible_party": "Implementer",
                "target_direction": "higher",
                "baseline": {
                    "status": "unavailable",
                    "date": None,
                    "value": None,
                    "source_reference": None,
                },
                "target": {"date": "2027-01-01", "value": 50, "rationale": "Project target"},
                "observations": [],
            }
        ],
    }


def test_monitoring_api_create_read_update_history_and_conflict(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "api.sqlite3"))
    client = TestClient(app)
    created = client.post("/api/v1/monitoring-plans", json={"manifest": manifest()})
    assert created.status_code == 201
    assert created.json()["version"] == 1

    listed = client.get("/api/v1/monitoring-plans")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    read = client.get("/api/v1/monitoring-plans/api-monitor-1")
    assert read.status_code == 200
    assert read.json()["manifest"]["plan_id"] == "api-monitor-1"

    revised = manifest()
    revised["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 0,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log",
            "verification_method": "Pending review",
        }
    ]
    update = client.put(
        "/api/v1/monitoring-plans/api-monitor-1",
        json={"manifest": revised, "expected_version": 1},
    )
    assert update.status_code == 200
    assert update.json()["version"] == 2

    stale = client.put(
        "/api/v1/monitoring-plans/api-monitor-1",
        json={"manifest": revised, "expected_version": 1},
    )
    assert stale.status_code == 409

    history = client.get("/api/v1/monitoring-plans/api-monitor-1/history")
    assert history.status_code == 200
    assert history.json()["verified"] is True
    assert len(history.json()["events"]) == 2


def test_monitoring_api_duplicate_and_missing_records(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "api.sqlite3"))
    client = TestClient(app)
    assert client.post("/api/v1/monitoring-plans", json={"manifest": manifest()}).status_code == 201
    assert client.post("/api/v1/monitoring-plans", json={"manifest": manifest()}).status_code == 409
    assert client.get("/api/v1/monitoring-plans/unknown").status_code == 404
    assert client.get("/api/v1/monitoring-plans/unknown/history").status_code == 404


def test_monitoring_alerts_api_reports_follow_up_and_review_flags(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "alerts.sqlite3"))
    client = TestClient(app)
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-01",
            "value": 12,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log-1",
            "verification_method": "Pending source review",
        },
        {
            "date": "2026-11-10",
            "value": 8,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log-2",
            "verification_method": "Signed register review",
        },
    ]
    data["indicators"][0]["target_direction"] = "higher"
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    verified = client.post(
        "/api/v1/monitoring-plans/api-monitor-1/observations/OUT-1/2026-11-10/review",
        json={
            "action": "accept",
            "reviewer": "Reviewer A",
            "notes": "Checked against the signed field register.",
            "expected_version": 1,
            "review_checklist": {
                "source_material_examined": True,
                "site_and_date_match": True,
                "indicator_and_unit_match": True,
                "method_matches_indicator": True,
                "transcription_reconciled": True,
            },
        },
    )
    assert verified.status_code == 200
    response = client.get("/api/v1/monitoring-alerts?as_of=2026-12-23")
    assert response.status_code == 200
    result = response.json()
    assert result["alert_counts"]["overdue_measurement"] == 1
    assert result["alert_counts"]["unverified_observation"] == 1
    assert result["alert_counts"]["directional_change_review"] == 1
    assert all(alert["is_effectiveness_finding"] is False for alert in result["alerts"])


def test_monitoring_alerts_api_empty_register_is_valid(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "empty-alerts.sqlite3"))
    response = TestClient(app).get("/api/v1/monitoring-alerts?as_of=2026-11-23")
    assert response.status_code == 200
    assert response.json()["status"] == "no_alerts"
    assert response.json()["alert_count"] == 0


def test_monitoring_alert_review_is_persisted_and_retrievable(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "alert-review.sqlite3"))
    client = TestClient(app)
    data = manifest("review-plan")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-01",
            "value": 4,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log",
            "verification_method": "Awaiting source review",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    alerts = client.get("/api/v1/monitoring-alerts?as_of=2026-11-23").json()["alerts"]
    alert = next(item for item in alerts if item["alert_type"] == "unverified_observation")
    payload = {
        "alert_id": alert["alert_id"],
        "plan_id": "review-plan",
        "indicator_id": "OUT-1",
        "disposition": "action_required",
        "reviewer": "Monitoring Officer",
        "notes": "Source document needs independent review.",
    }
    saved = client.post("/api/v1/monitoring-alert-reviews", json=payload)
    assert saved.status_code == 201
    assert saved.json()["disposition"] == "action_required"
    listed = client.get("/api/v1/monitoring-alert-reviews")
    assert listed.status_code == 200
    assert listed.json()[0]["alert_id"] == alert["alert_id"]


def test_monitoring_alert_review_rejects_unknown_alert(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "unknown-alert.sqlite3"))
    payload = {
        "alert_id": "missing",
        "plan_id": "unknown",
        "indicator_id": "IND-1",
        "disposition": "reviewed",
        "reviewer": "Officer",
        "notes": "Checked.",
    }
    response = TestClient(app).post("/api/v1/monitoring-alert-reviews", json=payload)
    assert response.status_code == 404


def test_alert_review_history_appends_and_latest_disposition_is_returned(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "alert-review-history.sqlite3"))
    client = TestClient(app)
    data = manifest("review-history-plan")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 3,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log",
            "verification_method": "Awaiting verification",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    alert = next(
        item
        for item in client.get("/api/v1/monitoring-alerts").json()["alerts"]
        if item["alert_type"] == "unverified_observation"
    )
    payload = {
        "alert_id": alert["alert_id"],
        "plan_id": "review-history-plan",
        "indicator_id": "OUT-1",
        "disposition": "reviewed",
        "reviewer": "Officer A",
        "notes": "Source checked.",
    }
    first = client.post("/api/v1/monitoring-alert-reviews", json=payload)
    second = client.post(
        "/api/v1/monitoring-alert-reviews",
        json={**payload, "disposition": "action_required", "notes": "Follow-up still required."},
    )
    assert first.status_code == second.status_code == 201
    latest = client.get("/api/v1/monitoring-alert-reviews").json()
    assert len(latest) == 1
    assert latest[0]["disposition"] == "action_required"
    assert latest[0]["notes"] == "Follow-up still required."


def test_csv_import_preview_commit_and_batch_replay_protection(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "csv-import.sqlite3"))
    client = TestClient(app)
    created = client.post(
        "/api/v1/monitoring-plans",
        json={"manifest": manifest("csv-plan")},
    )
    assert created.status_code == 201
    csv_content = (
        "plan_id,indicator_id,date,value,source_reference,verification_method,notes\n"
        "csv-plan,OUT-1,2026-11-20,15,field-register,Manual count,North site\n"
        "csv-plan,OUT-1,2026-11-21,18,field-register,Manual count,South site\n"
    )
    preview = client.post(
        "/api/v1/monitoring-imports/preview",
        files={"file": ("observations.csv", csv_content, "text/csv")},
    )
    assert preview.status_code == 200
    report = preview.json()
    assert report["valid_row_count"] == 2
    assert report["plan_version"] == 1
    assert report["batch_id"]

    committed = client.post(
        f"/api/v1/monitoring-imports/{report['batch_id']}/commit",
        json={
            "selected_row_numbers": [2, 3],
            "expected_version": 1,
            "reviewer": "Field Data Officer",
            "approval_note": "Matched both rows to signed field registers.",
        },
    )
    assert committed.status_code == 200
    assert committed.json()["imported_observation_count"] == 2
    assert committed.json()["version"] == 2
    assert committed.json()["verification_status"] == "recorded_unverified"

    saved = client.get("/api/v1/monitoring-plans/csv-plan").json()
    observations = saved["manifest"]["indicators"][0]["observations"]
    assert [row["value"] for row in observations] == [15, 18]
    assert all(row["verification_status"] == "recorded_unverified" for row in observations)
    assert all("CSV import" in row["verification_method"] for row in observations)
    assert all(report["csv_sha256"] in row["verification_method"] for row in observations)
    assert all("Field Data Officer" in row["notes"] for row in observations)
    history = client.get("/api/v1/monitoring-plans/csv-plan/history").json()
    assert history["verified"] is True
    assert (
        "signed field registers"
        in history["events"][-1]["manifest"]["indicators"][0]["observations"][0]["notes"]
    )
    batch = client.get(f"/api/v1/monitoring-imports/{report['batch_id']}").json()
    assert batch["status"] == "committed"
    assert batch["committed_by"] == "Field Data Officer"
    assert "signed field registers" in batch["commit_note"]
    receipt = batch["preview"]["commit_receipt"]
    assert receipt["committed_version"] == 2
    assert receipt["committed_record_hash"] == committed.json()["record_hash"]
    assert receipt["selected_row_numbers"] == [2, 3]
    assert receipt["imported_observation_count"] == 2
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    recovery_check = verify_monitoring_database_history(tmp_path / "csv-import.sqlite3")
    assert recovery_check["status"] == "verified"
    assert recovery_check["import_batches_checked"] == 1
    replay = client.post(
        f"/api/v1/monitoring-imports/{report['batch_id']}/commit",
        json={
            "selected_row_numbers": [2],
            "expected_version": 2,
            "reviewer": "Field Data Officer",
            "approval_note": "Replay attempt.",
        },
    )
    assert replay.status_code == 409


def test_csv_import_rejects_duplicate_existing_observation_and_stale_preview(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "csv-stale.sqlite3"))
    client = TestClient(app)
    initial = manifest("csv-stale-plan")
    initial["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 2,
            "verification_status": "recorded_unverified",
            "source_reference": "existing-register",
            "verification_method": "Pending review",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": initial}).status_code == 201
    duplicate = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "duplicate.csv",
                "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                "csv-stale-plan,OUT-1,2026-11-20,7,register,Count\n",
                "text/csv",
            )
        },
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["valid_row_count"] == 0
    assert duplicate.json()["batch_id"] is None

    fresh = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "fresh.csv",
                "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                "csv-stale-plan,OUT-1,2026-11-21,7,register,Count\n",
                "text/csv",
            )
        },
    )
    batch_id = fresh.json()["batch_id"]
    changed = manifest("csv-stale-plan")
    changed["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 2,
            "verification_status": "recorded_unverified",
            "source_reference": "existing-register",
            "verification_method": "Pending review",
        },
        {
            "date": "2026-11-19",
            "value": 1,
            "verification_status": "recorded_unverified",
            "source_reference": "new-entry",
            "verification_method": "Manual check",
        },
    ]
    assert (
        client.put(
            "/api/v1/monitoring-plans/csv-stale-plan",
            json={"manifest": changed, "expected_version": 1},
        ).status_code
        == 200
    )
    staged_after_revision = client.get(f"/api/v1/monitoring-imports/{batch_id}")
    assert staged_after_revision.status_code == 200
    assert staged_after_revision.json()["status"] == "superseded"
    stale = client.post(
        f"/api/v1/monitoring-imports/{batch_id}/commit",
        json={
            "selected_row_numbers": [2],
            "expected_version": 2,
            "reviewer": "Officer",
            "approval_note": "Reviewed.",
        },
    )
    assert stale.status_code == 409


def test_csv_import_requires_csv_extension_and_valid_headers(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "csv-invalid.sqlite3"))
    client = TestClient(app)
    wrong_extension = client.post(
        "/api/v1/monitoring-imports/preview",
        files={"file": ("observations.txt", "hello", "text/plain")},
    )
    assert wrong_extension.status_code == 422
    bad_headers = client.post(
        "/api/v1/monitoring-imports/preview",
        files={"file": ("observations.csv", "wrong,columns\none,two\n", "text/csv")},
    )
    assert bad_headers.status_code == 422


def test_csv_import_requires_explicit_reviewer_approval(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "csv-approval.sqlite3"))
    client = TestClient(app)
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": manifest("approval-plan")},
        ).status_code
        == 201
    )
    preview = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "approval.csv",
                "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                "approval-plan,OUT-1,2026-11-20,7,register,Count\n",
                "text/csv",
            )
        },
    ).json()
    rejected = client.post(
        f"/api/v1/monitoring-imports/{preview['batch_id']}/commit",
        json={"selected_row_numbers": [2], "expected_version": 1},
    )
    assert rejected.status_code == 422
    assert client.get("/api/v1/monitoring-plans/approval-plan").json()["version"] == 1
    assert (
        client.get(
            f"/api/v1/monitoring-imports/{preview['batch_id']}",
        ).json()["status"]
        == "ready_for_review"
    )


def test_csv_import_capacity_is_checked_against_selected_rows(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "csv-capacity.sqlite3"))
    client = TestClient(app)
    data = manifest("capacity-plan")
    data["indicators"][0]["observations"] = [
        {
            "date": (date(2024, 1, 1) + timedelta(days=index)).isoformat(),
            "value": index,
            "verification_status": "recorded_unverified",
            "source_reference": f"register-{index}",
            "verification_method": "Manual count",
        }
        for index in range(500)
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    preview = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "capacity.csv",
                "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                "capacity-plan,OUT-1,2026-11-20,7,register,Count\n",
                "text/csv",
            )
        },
    ).json()
    assert preview["valid_row_count"] == 1
    assert preview["capacity_warnings"][0]["remaining_capacity"] == 0
    committed = client.post(
        f"/api/v1/monitoring-imports/{preview['batch_id']}/commit",
        json={
            "selected_row_numbers": [2],
            "expected_version": 1,
            "reviewer": "Officer",
            "approval_note": "Reviewed row.",
        },
    )
    assert committed.status_code == 422
    assert client.get("/api/v1/monitoring-plans/capacity-plan").json()["version"] == 1


def test_observation_review_api_appends_acceptance_and_correction_history(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "observation-review.sqlite3"))
    client = TestClient(app)
    data = manifest("review-plan")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-4",
            "verification_method": "Initial transcription",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    route = "/api/v1/monitoring-plans/review-plan/observations/OUT-1/2026-11-20/review"
    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    accepted = client.post(
        route,
        json={
            "action": "accept",
            "reviewer": "Monitoring Reviewer",
            "notes": "Matched against the signed site register.",
            "expected_version": 1,
            "review_checklist": checklist,
        },
    )
    assert accepted.status_code == 200
    assert accepted.json()["version"] == 2
    accepted_observation = accepted.json()["manifest"]["indicators"][0]["observations"][0]
    assert accepted_observation["verification_status"] == "verified"
    assert accepted_observation["review_checklist"] == checklist
    assert (
        accepted.json()["assessment"]["indicators"][0]["observations"][0]["review_checklist"]
        == checklist
    )

    corrected = client.post(
        route,
        json={
            "action": "correct",
            "reviewer": "Data Supervisor",
            "notes": "Original register shows a transcription error.",
            "expected_version": 2,
            "corrected_value": 12,
            "corrected_source_reference": "site-register:page-4-line-2",
            "corrected_method": "Recounted against original register",
            "review_checklist": checklist,
        },
    )
    assert corrected.status_code == 200
    current = client.get("/api/v1/monitoring-plans/review-plan").json()
    observation = current["manifest"]["indicators"][0]["observations"][0]
    assert observation["value"] == 12
    assert observation["verification_status"] == "recorded_unverified"
    assert observation["correction_history"][0]["previous_value"] == 14
    assert observation["review_checklist"] == checklist
    history = client.get("/api/v1/monitoring-plans/review-plan/history").json()
    assert history["verified"] is True
    assert len(history["events"]) == 3
    assert (
        history["events"][1]["manifest"]["indicators"][0]["observations"][0]["verification_status"]
        == "verified"
    )


def test_observation_review_api_requires_complete_checklist_and_current_version(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv(
        "HEATADAPT_MONITORING_DB", str(tmp_path / "observation-review-stale.sqlite3")
    )
    client = TestClient(app)
    data = manifest("review-stale")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-4",
            "verification_method": "Initial transcription",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    route = "/api/v1/monitoring-plans/review-stale/observations/OUT-1/2026-11-20/review"
    incomplete = client.post(
        route,
        json={
            "action": "accept",
            "reviewer": "Reviewer",
            "notes": "Checked.",
            "expected_version": 1,
            "review_checklist": {
                "source_material_examined": True,
                "site_and_date_match": True,
                "indicator_and_unit_match": True,
                "method_matches_indicator": True,
                "transcription_reconciled": False,
            },
        },
    )
    assert incomplete.status_code == 422
    coerced = client.post(
        route,
        json={
            "action": "accept",
            "reviewer": "Reviewer",
            "notes": "Checked.",
            "expected_version": 1,
            "review_checklist": {
                "source_material_examined": "true",
                "site_and_date_match": True,
                "indicator_and_unit_match": True,
                "method_matches_indicator": True,
                "transcription_reconciled": True,
            },
        },
    )
    assert coerced.status_code == 422
    missing = client.post(
        route,
        json={
            "action": "accept",
            "reviewer": "Reviewer",
            "notes": "No checklist supplied.",
            "expected_version": 1,
        },
    )
    assert missing.status_code == 422
    stale = client.post(
        route,
        json={
            "action": "reject",
            "reviewer": "Reviewer",
            "notes": "Source not available.",
            "expected_version": 2,
        },
    )
    assert stale.status_code == 409
    current = client.get("/api/v1/monitoring-plans/review-stale").json()
    assert current["version"] == 1
    assert (
        current["manifest"]["indicators"][0]["observations"][0]["verification_status"]
        == "recorded_unverified"
    )


def test_observation_rejection_requires_named_reviewer_and_reason(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(
        "HEATADAPT_MONITORING_DB", str(tmp_path / "observation-review-reject.sqlite3")
    )
    client = TestClient(app)
    data = manifest("review-reject")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-4",
            "verification_method": "Initial transcription",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    route = "/api/v1/monitoring-plans/review-reject/observations/OUT-1/2026-11-20/review"
    response = client.post(
        route,
        json={
            "action": "reject",
            "reviewer": "Reviewer",
            "notes": "Register did not support this count.",
            "expected_version": 1,
        },
    )
    assert response.status_code == 200
    result = response.json()["assessment"]
    assert result["summary"]["rejected_observation_count"] == 1
    assert result["summary"]["verified_observation_count"] == 0


def test_observation_review_api_preserves_verification_and_correction_history(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "review-flow.sqlite3"))
    client = TestClient(app)
    data = manifest("review-flow")
    observation = {
        "date": "2026-11-20",
        "value": 14,
        "verification_status": "recorded_unverified",
        "source_reference": "site-register:page-4",
        "verification_method": "Initial transcription",
    }
    data["indicators"][0]["observations"] = [observation]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201

    edited = manifest("review-flow")
    edited["indicators"][0]["observations"] = [
        {
            **observation,
            "verification_status": "verified",
            "verified_by": "Unauthorised editor",
        }
    ]
    direct_edit = client.put(
        "/api/v1/monitoring-plans/review-flow",
        json={"manifest": edited, "expected_version": 1},
    )
    assert direct_edit.status_code == 422

    endpoint = "/api/v1/monitoring-plans/review-flow/observations/OUT-1/2026-11-20/review"
    accepted = client.post(
        endpoint,
        json={
            "action": "accept",
            "reviewer": "Quality Officer",
            "notes": "Matched against the signed register.",
            "expected_version": 1,
            "review_checklist": EVIDENCE_CHECKLIST,
        },
    )
    assert accepted.status_code == 200
    assert (
        accepted.json()["manifest"]["indicators"][0]["observations"][0]["verified_by"]
        == "Quality Officer"
    )

    stale = client.post(
        endpoint,
        json={
            "action": "reject",
            "reviewer": "Second Officer",
            "notes": "Stale review attempt.",
            "expected_version": 1,
        },
    )
    assert stale.status_code == 409

    corrected = client.post(
        endpoint,
        json={
            "action": "correct",
            "reviewer": "Data Supervisor",
            "notes": "Transcription error confirmed from source.",
            "expected_version": 2,
            "corrected_value": 12,
            "corrected_source_reference": "site-register:page-4-line-2",
            "corrected_method": "Recounted against original register",
            "review_checklist": {
                "source_material_examined": True,
                "site_and_date_match": True,
                "indicator_and_unit_match": True,
                "method_matches_indicator": True,
                "transcription_reconciled": True,
            },
        },
    )
    assert corrected.status_code == 200
    current = client.get("/api/v1/monitoring-plans/review-flow").json()
    corrected_observation = current["manifest"]["indicators"][0]["observations"][0]
    assert corrected_observation["value"] == 12
    assert corrected_observation["verification_status"] == "recorded_unverified"
    assert corrected_observation["correction_history"][0]["previous_value"] == 14
    history = client.get("/api/v1/monitoring-plans/review-flow/history").json()
    assert history["verified"] is True
    assert len(history["events"]) == 3


def test_monitoring_plan_creation_rejects_preverified_observations(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "preverified.sqlite3"))
    client = TestClient(app)
    data = manifest("preverified-plan")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 4,
            "verification_status": "verified",
            "verified_by": "Entered by submitter",
            "source_reference": "register",
            "verification_method": "Manual count",
        }
    ]
    response = client.post("/api/v1/monitoring-plans", json={"manifest": data})
    assert response.status_code == 422


def test_observation_review_api_accepts_rejects_and_corrects_with_version_history(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "review-history.sqlite3"))
    client = TestClient(app)
    data = manifest("review-history")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-4",
            "verification_method": "Initial transcription",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    endpoint = "/api/v1/monitoring-plans/review-history/observations/OUT-1/2026-11-20/review"

    direct = manifest("review-history")
    direct["indicators"][0]["observations"] = [
        {
            **data["indicators"][0]["observations"][0],
            "verification_status": "verified",
            "verified_by": "Unapproved editor",
        }
    ]
    assert (
        client.put(
            "/api/v1/monitoring-plans/review-history",
            json={"manifest": direct, "expected_version": 1},
        ).status_code
        == 422
    )

    accepted = client.post(
        endpoint,
        json={
            "action": "accept",
            "reviewer": "Quality Officer",
            "notes": "Matched to the signed site register.",
            "expected_version": 1,
            "review_checklist": {
                "source_material_examined": True,
                "site_and_date_match": True,
                "indicator_and_unit_match": True,
                "method_matches_indicator": True,
                "transcription_reconciled": True,
            },
        },
    )
    assert accepted.status_code == 200
    assert (
        accepted.json()["manifest"]["indicators"][0]["observations"][0]["verified_by"]
        == "Quality Officer"
    )

    corrected = client.post(
        endpoint,
        json={
            "action": "correct",
            "reviewer": "Data Supervisor",
            "notes": "Transcription error confirmed from original register.",
            "expected_version": 2,
            "corrected_value": 12,
            "corrected_source_reference": "site-register:page-4-line-2",
            "corrected_method": "Recounted against the original register",
            "review_checklist": EVIDENCE_CHECKLIST,
        },
    )
    assert corrected.status_code == 200
    row = corrected.json()["manifest"]["indicators"][0]["observations"][0]
    assert row["value"] == 12
    assert row["verification_status"] == "recorded_unverified"
    assert row["correction_history"][0]["previous_value"] == 14
    history = client.get("/api/v1/monitoring-plans/review-history/history").json()
    assert history["verified"] is True
    assert len(history["events"]) == 3


def test_observation_rejection_and_preverified_creation_are_blocked_or_recorded(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "review-reject.sqlite3"))
    client = TestClient(app)
    preverified = manifest("preverified-review")
    preverified["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 0,
            "verification_status": "verified",
            "verified_by": "Submitter",
            "source_reference": "register",
            "verification_method": "Manual count",
        }
    ]
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": preverified},
        ).status_code
        == 422
    )

    data = manifest("review-reject")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 0,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-8",
            "verification_method": "Manual count",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    rejected = client.post(
        "/api/v1/monitoring-plans/review-reject/observations/OUT-1/2026-11-20/review",
        json={
            "action": "reject",
            "reviewer": "Quality Officer",
            "notes": "Source register does not support the recorded count.",
            "expected_version": 1,
        },
    )
    assert rejected.status_code == 200
    assessment = rejected.json()["assessment"]
    assert assessment["summary"]["rejected_observation_count"] == 1
    assert assessment["summary"]["verified_observation_count"] == 0


def test_observation_evidence_upload_list_download_and_checksum(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "evidence-api.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence-files"))
    client = TestClient(app)
    data = manifest("evidence-api-plan")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-4",
            "verification_method": "Initial transcription",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    endpoint = "/api/v1/monitoring-plans/evidence-api-plan/observations/OUT-1/2026-11-20/evidence"
    content = b"%PDF-1.7\nsource record"
    uploaded = client.post(
        endpoint,
        files={"file": ("field-record.pdf", content, "application/pdf")},
        data={
            "source_description": "Signed site register extract",
            "uploaded_by": "Officer A",
            "expected_version": "1",
        },
    )
    assert uploaded.status_code == 201
    metadata = uploaded.json()
    assert metadata["evidence_status"] == "attached_not_independently_verified"
    listed = client.get(endpoint)
    assert listed.status_code == 200
    assert listed.json()[0]["sha256"] == metadata["sha256"]
    assert listed.json()[0]["metadata_integrity_status"] == "intact"
    downloaded = client.get(
        f"/api/v1/monitoring-evidence/{metadata['attachment_id']}/content",
        headers={"Origin": "http://localhost:5173"},
    )
    assert downloaded.status_code == 200
    assert downloaded.content == content
    assert downloaded.headers["x-content-sha256"] == metadata["sha256"]
    exposed_headers = downloaded.headers["access-control-expose-headers"].lower()
    assert "x-content-sha256" in exposed_headers
    assert "x-evidence-status" in exposed_headers
    assert "attachment;" in downloaded.headers["content-disposition"]


def test_observation_evidence_api_rejects_unknown_observation_and_mime_mismatch(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "evidence-reject.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence-files"))
    client = TestClient(app)
    data = manifest("evidence-reject-plan")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "register",
            "verification_method": "Count",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    missing = client.post(
        "/api/v1/monitoring-plans/evidence-reject-plan/observations/OUT-1/2026-11-21/evidence",
        files={"file": ("field.pdf", b"%PDF-1.7\nfile", "application/pdf")},
        data={"source_description": "Source", "uploaded_by": "Officer", "expected_version": "1"},
    )
    assert missing.status_code == 422
    mismatch = client.post(
        "/api/v1/monitoring-plans/evidence-reject-plan/observations/OUT-1/2026-11-20/evidence",
        files={"file": ("field.pdf", b"not a pdf", "application/pdf")},
        data={"source_description": "Source", "uploaded_by": "Officer", "expected_version": "1"},
    )
    assert mismatch.status_code == 422


def test_monitoring_evidence_integrity_endpoint_reports_coverage(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "integrity-api.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "integrity-evidence"))
    client = TestClient(app)
    data = manifest("integrity-api-plan")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-4",
            "verification_method": "Initial transcription",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    response = client.get("/api/v1/monitoring-evidence/integrity")
    assert response.status_code == 200
    report = response.json()
    assert report["scope"]["observations"] == 1
    assert report["observation_coverage"]["observations_without_attachments"] == 1
    assert report["observation_coverage"]["observations_awaiting_measurement_review"] == 1
    assert report["status"] == "review_required"
    assert report["attachment_integrity"]["missing_metadata_events"] == 0
    assert report["attachment_integrity"]["metadata_chain_failures"] == 0
    assert report["attachment_integrity"]["metadata_mismatches"] == 0


def test_observation_review_binds_only_intact_attachments_to_the_audit_record(
    tmp_path,
    monkeypatch,
) -> None:
    import hashlib

    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "review-attachments.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "review-evidence"))
    client = TestClient(app)
    data = manifest("review-attachments")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-4",
            "verification_method": "Initial transcription",
        },
        {
            "date": "2026-11-21",
            "value": 15,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-5",
            "verification_method": "Initial transcription",
        },
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    evidence_url = (
        "/api/v1/monitoring-plans/review-attachments/observations/OUT-1/2026-11-20/evidence"
    )
    upload = client.post(
        evidence_url,
        files={"file": ("register.pdf", b"%PDF-1.7\nsource page four", "application/pdf")},
        data={
            "source_description": "Signed register page 4",
            "uploaded_by": "Field Officer",
            "expected_version": "1",
        },
    )
    assert upload.status_code == 201
    attachment = upload.json()
    assert attachment["sha256"] == hashlib.sha256(b"%PDF-1.7\nsource page four").hexdigest()
    review_url = "/api/v1/monitoring-plans/review-attachments/observations/OUT-1/2026-11-20/review"
    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    wrong_observation = client.post(
        review_url.replace("2026-11-20", "2026-11-21"),
        json={
            "action": "accept",
            "reviewer": "Quality Reviewer",
            "notes": "Checked the selected file.",
            "expected_version": 1,
            "review_checklist": checklist,
            "reviewed_attachment_ids": [attachment["attachment_id"]],
        },
    )
    assert wrong_observation.status_code == 422
    accepted = client.post(
        review_url,
        json={
            "action": "accept",
            "reviewer": "Quality Reviewer",
            "notes": "Matched the observation to the attached signed register.",
            "expected_version": 1,
            "review_checklist": checklist,
            "reviewed_attachment_ids": [attachment["attachment_id"]],
        },
    )
    assert accepted.status_code == 200
    observation = accepted.json()["manifest"]["indicators"][0]["observations"][0]
    assert observation["reviewed_attachments"] == [
        {
            "attachment_id": attachment["attachment_id"],
            "filename": "register.pdf",
            "media_type": "application/pdf",
            "sha256": attachment["sha256"],
            "checksum_verified_at": observation["reviewed_attachments"][0]["checksum_verified_at"],
        }
    ]
    assert accepted.json()["reviewed_attachment_count"] == 1
    corrected = client.post(
        review_url,
        json={
            "action": "correct",
            "reviewer": "Data Supervisor",
            "notes": "Corrected after rechecking the attached source.",
            "expected_version": 2,
            "corrected_value": 13,
            "corrected_source_reference": "site-register:page-4-corrected",
            "corrected_method": "Recounted against signed source",
            "review_checklist": checklist,
            "reviewed_attachment_ids": [attachment["attachment_id"]],
        },
    )
    assert corrected.status_code == 200
    current_observation = corrected.json()["manifest"]["indicators"][0]["observations"][0]
    assert current_observation["verification_status"] == "recorded_unverified"
    assert (
        current_observation["correction_history"][0]["previous_reviewed_attachments"][0]["sha256"]
        == attachment["sha256"]
    )
    history = client.get("/api/v1/monitoring-plans/review-attachments/history").json()
    assert history["verified"] is True
    assert len(history["events"]) == 3
    accepted_snapshot = history["events"][1]["manifest"]["indicators"][0]["observations"][0][
        "reviewed_attachments"
    ][0]
    corrected_snapshot = history["events"][-1]["manifest"]["indicators"][0]["observations"][0][
        "reviewed_attachments"
    ][0]
    assert accepted_snapshot["sha256"] == attachment["sha256"]
    assert corrected_snapshot["sha256"] == attachment["sha256"]


def test_observation_review_blocks_tampered_selected_attachment(tmp_path, monkeypatch) -> None:

    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "tampered-review.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "tampered-evidence"))
    client = TestClient(app)
    data = manifest("tampered-review")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "site-register:page-4",
            "verification_method": "Initial transcription",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    upload = client.post(
        "/api/v1/monitoring-plans/tampered-review/observations/OUT-1/2026-11-20/evidence",
        files={"file": ("register.pdf", b"%PDF-1.7\noriginal", "application/pdf")},
        data={
            "source_description": "Signed register page 4",
            "uploaded_by": "Field Officer",
            "expected_version": "1",
        },
    )
    assert upload.status_code == 201
    attachment = upload.json()
    object_path = (
        tmp_path / "tampered-evidence" / "objects" / attachment["sha256"][:2] / attachment["sha256"]
    )
    object_path.write_bytes(b"%PDF-1.7\ntampered")
    response = client.post(
        "/api/v1/monitoring-plans/tampered-review/observations/OUT-1/2026-11-20/review",
        json={
            "action": "accept",
            "reviewer": "Quality Reviewer",
            "notes": "Attempted review of modified file.",
            "expected_version": 1,
            "review_checklist": {
                "source_material_examined": True,
                "site_and_date_match": True,
                "indicator_and_unit_match": True,
                "method_matches_indicator": True,
                "transcription_reconciled": True,
            },
            "reviewed_attachment_ids": [attachment["attachment_id"]],
        },
    )
    assert response.status_code == 422
    assert "checksum verification failed" in response.json()["detail"]
    assert client.get("/api/v1/monitoring-plans/tampered-review").json()["version"] == 1


def test_observation_evidence_upload_rejects_stale_plan_version(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "evidence-stale.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence-stale-files"))
    client = TestClient(app)
    data = manifest("evidence-stale-plan")
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-11-20",
            "value": 14,
            "verification_status": "recorded_unverified",
            "source_reference": "register",
            "verification_method": "Count",
        }
    ]
    assert client.post("/api/v1/monitoring-plans", json={"manifest": data}).status_code == 201
    revised = client.put(
        "/api/v1/monitoring-plans/evidence-stale-plan",
        json={"manifest": data, "expected_version": 1},
    )
    assert revised.status_code == 200
    response = client.post(
        "/api/v1/monitoring-plans/evidence-stale-plan/observations/OUT-1/2026-11-20/evidence",
        files={"file": ("register.pdf", b"%PDF-1.7\nsource", "application/pdf")},
        data={
            "source_description": "Signed register",
            "uploaded_by": "Officer",
            "expected_version": "1",
        },
    )
    assert response.status_code == 409
    assert "version changed" in response.json()["detail"]
    assert client.get("/api/v1/monitoring-plans/evidence-stale-plan").json()["version"] == 2
    assert (
        client.get(
            "/api/v1/monitoring-plans/evidence-stale-plan/observations/OUT-1/2026-11-20/evidence"
        ).json()
        == []
    )


def test_expired_csv_import_batch_cannot_be_committed(tmp_path, monkeypatch) -> None:
    database = tmp_path / "csv-expired.sqlite3"
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(database))
    client = TestClient(app)
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": manifest("expired-import-plan")},
        ).status_code
        == 201
    )
    preview = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "expired.csv",
                "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                "expired-import-plan,OUT-1,2026-11-22,9,register,Count\n",
                "text/csv",
            )
        },
    )
    assert preview.status_code == 200
    batch_id = preview.json()["batch_id"]
    assert preview.json()["expires_at"]

    connection = sqlite3.connect(database)
    connection.execute(
        "UPDATE monitoring_import_batches SET expires_at = ? WHERE batch_id = ?",
        ("2020-01-01T00:00:00+00:00", batch_id),
    )
    connection.commit()
    connection.close()

    saved_batch = client.get(f"/api/v1/monitoring-imports/{batch_id}")
    assert saved_batch.status_code == 200
    assert saved_batch.json()["status"] == "expired"
    rejected = client.post(
        f"/api/v1/monitoring-imports/{batch_id}/commit",
        json={
            "selected_row_numbers": [2],
            "expected_version": 1,
            "reviewer": "Officer",
            "approval_note": "Attempt after expiry.",
        },
    )
    assert rejected.status_code == 409
    assert "expired" in rejected.json()["detail"].lower()
    assert client.get("/api/v1/monitoring-plans/expired-import-plan").json()["version"] == 1


def test_legacy_import_batches_receive_expiry_from_creation_time(tmp_path, monkeypatch) -> None:
    database = tmp_path / "legacy-imports.sqlite3"
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(database))
    created_at = "2026-01-10T09:30:00+00:00"
    connection = sqlite3.connect(database)
    connection.execute(
        """CREATE TABLE monitoring_import_batches (
            batch_id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, csv_sha256 TEXT NOT NULL,
            preview_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('ready_for_review', 'committed')),
            created_at TEXT NOT NULL, committed_at TEXT, committed_by TEXT, commit_note TEXT
        )"""
    )
    preview = {
        "record_type": "monitoring_csv_import_preview",
        "status": "ready_for_review",
        "csv_sha256": "a" * 64,
        "plan_id": "legacy-plan",
        "rows": [],
    }
    connection.execute(
        """INSERT INTO monitoring_import_batches
        (batch_id, plan_id, csv_sha256, preview_json, status, created_at)
        VALUES (?, ?, ?, ?, 'ready_for_review', ?)""",
        ("legacy-batch", "legacy-plan", "a" * 64, json.dumps(preview), created_at),
    )
    connection.commit()
    connection.close()

    from heatadapt.monitoring_store import get_monitoring_import

    batch = get_monitoring_import("legacy-batch")
    expected_expiry = (datetime.fromisoformat(created_at) + timedelta(days=30)).isoformat()
    assert batch is not None
    assert batch["expires_at"] == expected_expiry


def test_csv_import_cancellation_is_audited_and_does_not_change_plan(tmp_path, monkeypatch) -> None:
    database = tmp_path / "csv-cancel.sqlite3"
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(database))
    client = TestClient(app)
    plan_id = "cancel-import-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": manifest(plan_id)},
        ).status_code
        == 201
    )
    preview = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "cancel.csv",
                "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                f"{plan_id},OUT-1,2026-11-22,9,register,Count\n",
                "text/csv",
            )
        },
    )
    assert preview.status_code == 200
    batch_id = preview.json()["batch_id"]
    cancelled = client.post(
        f"/api/v1/monitoring-imports/{batch_id}/cancel",
        json={"reviewer": "Field Supervisor", "reason": "Source sheet requires correction."},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancelled_by"] == "Field Supervisor"
    assert cancelled.json()["cancellation_reason"] == "Source sheet requires correction."
    assert client.get(f"/api/v1/monitoring-plans/{plan_id}").json()["version"] == 1
    commit = client.post(
        f"/api/v1/monitoring-imports/{batch_id}/commit",
        json={
            "selected_row_numbers": [2],
            "expected_version": 1,
            "reviewer": "Field Supervisor",
            "approval_note": "Attempt after cancellation.",
        },
    )
    assert commit.status_code == 409
    assert "cancelled" in commit.json()["detail"].lower()
    history = client.get(f"/api/v1/monitoring-plans/{plan_id}/history").json()
    assert len(history["events"]) == 1
    assert history["verified"] is True


def test_committed_csv_import_cannot_be_cancelled(tmp_path, monkeypatch) -> None:
    database = tmp_path / "csv-committed-cancel.sqlite3"
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(database))
    client = TestClient(app)
    plan_id = "committed-cancel-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": manifest(plan_id)},
        ).status_code
        == 201
    )
    preview = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "committed.csv",
                "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                f"{plan_id},OUT-1,2026-11-22,9,register,Count\n",
                "text/csv",
            )
        },
    ).json()
    batch_id = preview["batch_id"]
    committed = client.post(
        f"/api/v1/monitoring-imports/{batch_id}/commit",
        json={
            "selected_row_numbers": [2],
            "expected_version": 1,
            "reviewer": "Officer",
            "approval_note": "Reviewed against register.",
        },
    )
    assert committed.status_code == 200
    rejected = client.post(
        f"/api/v1/monitoring-imports/{batch_id}/cancel",
        json={"reviewer": "Officer", "reason": "Attempt to cancel committed batch."},
    )
    assert rejected.status_code == 409
    saved = client.get(f"/api/v1/monitoring-imports/{batch_id}").json()
    assert saved["status"] == "committed"
    assert saved["cancelled_at"] is None


def test_csv_import_commit_rejects_tampered_persisted_preview_inventory(
    tmp_path,
    monkeypatch,
) -> None:
    database = tmp_path / "tampered-import-preview.sqlite3"
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(database))
    client = TestClient(app)
    plan_id = "tampered-preview-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": manifest(plan_id)},
        ).status_code
        == 201
    )
    preview_response = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "tampered.csv",
                (
                    "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                    f"{plan_id},OUT-1,2026-11-22,9,register,Count\n"
                    f"{plan_id},OUT-1,2026-11-23,10,register,Count\n"
                ).encode(),
                "text/csv",
            )
        },
    )
    assert preview_response.status_code == 200
    batch_id = preview_response.json()["batch_id"]
    connection = sqlite3.connect(database)
    try:
        row = connection.execute(
            "SELECT preview_json FROM monitoring_import_batches WHERE batch_id = ?",
            (batch_id,),
        ).fetchone()
        saved_preview = json.loads(row[0])
        saved_preview["rows"][1]["row_number"] = saved_preview["rows"][0]["row_number"]
        connection.execute(
            "UPDATE monitoring_import_batches SET preview_json = ? WHERE batch_id = ?",
            (json.dumps(saved_preview), batch_id),
        )
        connection.commit()
    finally:
        connection.close()

    response = client.post(
        f"/api/v1/monitoring-imports/{batch_id}/commit",
        json={
            "selected_row_numbers": [2],
            "expected_version": 1,
            "reviewer": "Supervisor",
            "approval_note": "Reviewed preview.",
        },
    )
    assert response.status_code == 409
    assert "row numbers" in response.json()["detail"].lower()
    saved_plan = client.get(f"/api/v1/monitoring-plans/{plan_id}").json()
    assert saved_plan["version"] == 1
    assert saved_plan["manifest"]["indicators"][0]["observations"] == []
