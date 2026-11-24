from __future__ import annotations

import re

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
