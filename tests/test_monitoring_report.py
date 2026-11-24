from __future__ import annotations

import io
import json
import re
import zipfile

from fastapi.testclient import TestClient

from heatadapt.api import app


def _manifest(plan_id: str) -> dict:
    return {
        "schema_version": "1.0",
        "plan_id": plan_id,
        "intervention_id": "shade",
        "site_id": "site-01",
        "decision_id": None,
        "feasibility_assessment_id": "feasibility-01",
        "geography": "Blantyre, Malawi",
        "boundary_version": "provisional-v1",
        "evidence_references": ["EVIDENCE-01"],
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "indicator_type": "output",
                "name": "Trees planted",
                "unit": "trees",
                "measurement_method": "Verified site count",
                "data_source": "Site register",
                "collection_frequency": "Monthly",
                "responsible_party": "Implementing partner",
                "target_direction": "higher",
                "baseline": {
                    "status": "unavailable", "date": None,
                    "value": None, "source_reference": None,
                },
                "target": {
                    "date": "2027-01-01", "value": 100,
                    "rationale": "Approved site delivery target",
                },
                "observations": [
                    {
                        "date": "2026-11-20", "value": 14,
                        "verification_status": "recorded_unverified",
                        "source_reference": "site-register:page-4",
                        "verification_method": "Initial transcription",
                    },
                    {
                        "date": "2026-11-21", "value": 18,
                        "verification_status": "recorded_unverified",
                        "source_reference": "site-register:page-5",
                        "verification_method": "Initial transcription",
                    }
                ],
            }
        ],
    }


def test_monitoring_pdf_report_download_contains_valid_pdf_and_scoped_headers(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence"))
    client = TestClient(app)
    plan_id = "report-site-01"
    created = client.post(
        "/api/v1/monitoring-plans", json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201

    reviewed = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/review",
        json={
            "action": "accept", "reviewer": "Reviewer A",
            "notes": "Reconciled against the source register.",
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
    assert reviewed.status_code == 200

    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/report.pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"
    assert (
        'filename="monitoring-report-report-site-01.pdf"'
        in response.headers["content-disposition"]
    )
    assert response.content.startswith(b"%PDF-")
    assert len(response.content) > 1000
    assert re.search(rb"%%EOF\s*$", response.content)


def test_monitoring_pdf_report_returns_404_for_unknown_plan(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence"))
    response = TestClient(app).get("/api/v1/monitoring-plans/missing/report.pdf")
    assert response.status_code == 404



def test_pdf_and_audit_zip_share_one_monitoring_snapshot_identity(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "snapshot.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "snapshot-evidence"))
    client = TestClient(app)
    plan_id = "snapshot-consistency-plan"
    created = client.post(
        "/api/v1/monitoring-plans", json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201

    consistency = client.get(
        f"/api/v1/monitoring-plans/{plan_id}/report-consistency",
    )
    assert consistency.status_code == 200
    snapshot = consistency.json()
    assert snapshot["counts"]["observations"] == 2
    assert snapshot["counts"]["unverified"] == 2
    assert snapshot["counts"]["verified"] == 0
    assert snapshot["history_chain_verified"] is True
    assert snapshot["assessment_count_mismatches"] == []
    assert snapshot["status"] == "consistent_snapshot"

    pdf = client.get(f"/api/v1/monitoring-plans/{plan_id}/report.pdf")
    audit = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert pdf.status_code == 200
    assert audit.status_code == 200
    assert pdf.headers["x-monitoring-snapshot-id"] == snapshot["snapshot_id"]
    assert audit.headers["x-monitoring-snapshot-id"] == snapshot["snapshot_id"]
    assert pdf.headers["x-monitoring-record-version"] == "1"
    assert audit.headers["x-monitoring-record-version"] == "1"
    assert f"Snapshot ID: {snapshot['snapshot_id']}".encode("ascii") in pdf.content

    with zipfile.ZipFile(io.BytesIO(audit.content)) as archive:
        export_manifest = json.loads(archive.read("audit/export-manifest.json"))
        current_record = json.loads(archive.read("monitoring/current-record.json"))
    assert export_manifest["snapshot_id"] == snapshot["snapshot_id"]
    assert current_record["version"] == snapshot["record_version"]
    assert current_record["record_hash"] == snapshot["record_hash"]
