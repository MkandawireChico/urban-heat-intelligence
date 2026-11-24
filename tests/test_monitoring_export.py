from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from heatadapt.api import app


def _manifest(plan_id: str) -> dict:
    return {
        "schema_version": "1.0", "plan_id": plan_id,
        "intervention_id": "shade", "site_id": "site-01",
        "decision_id": None, "feasibility_assessment_id": "feasibility-01",
        "geography": "Blantyre, Malawi", "boundary_version": "provisional",
        "evidence_references": [],
        "indicators": [{
            "indicator_id": "OUT-01", "indicator_type": "output",
            "name": "Trees planted", "unit": "trees",
            "measurement_method": "Count", "data_source": "Site register",
            "collection_frequency": "Monthly", "responsible_party": "Implementer",
            "target_direction": "higher",
            "baseline": {"status": "unavailable", "date": None, "value": None,
                         "source_reference": None},
            "target": {"date": "2027-01-01", "value": 100, "rationale": "Plan"},
            "observations": [{
                "date": "2026-11-20", "value": 14,
                "verification_status": "recorded_unverified",
                "source_reference": "site-register:page-4",
                "verification_method": "Initial transcription",
            }],
        }],
    }


def test_monitoring_audit_export_contains_history_evidence_and_checksum_manifest(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence"))
    client = TestClient(app)
    plan_id = "audit-export-plan"
    created = client.post(
        "/api/v1/monitoring-plans", json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201

    source = b"%PDF-1.7\nsite observation source"
    uploaded = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        files={"file": ("source.pdf", source, "application/pdf")},
        data={"source_description": "Site register scan", "uploaded_by": "Field Officer"},
    )
    assert uploaded.status_code == 201
    attachment = uploaded.json()

    reviewed = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/review",
        json={
            "action": "accept", "reviewer": "Reviewer A",
            "notes": "Compared with the signed register.",
            "expected_version": 1,
            "reviewed_attachment_ids": [attachment["attachment_id"]],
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

    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        assert "monitoring/manifest.json" in names
        assert "history/versions.json" in names
        assert "audit/reviewer-decisions.json" in names
        assert "audit/attachment-manifest.json" in names
        assert "audit/integrity-report.json" in names
        assert "audit/export-manifest.json" in names
        assert "SHA256SUMS.txt" in names

        current_manifest = json.loads(archive.read("monitoring/manifest.json"))
        assert current_manifest["indicators"][0]["observations"][0]["verification_status"] == "verified"

        history = json.loads(archive.read("history/versions.json"))
        assert len(history) == 2
        decisions = json.loads(archive.read("audit/reviewer-decisions.json"))
        review = decisions["plan_history_events"][1]["observation_review_decisions"][0]
        assert review["reviewed_by"] == "Reviewer A"
        assert review["verification_status"] == "verified"
        assert review["review_checklist"]["source_material_examined"] is True
        assert review["reviewed_attachments"][0]["attachment_id"] == attachment["attachment_id"]

        attachments = json.loads(archive.read("audit/attachment-manifest.json"))
        assert attachments[0]["attachment_id"] == attachment["attachment_id"]
        assert attachments[0]["archive_status"] == "included_checksum_verified"
        assert attachments[0]["evidence_status"] == "attached_not_independently_verified"
        source_path = attachments[0]["archive_path"]
        assert archive.read(source_path) == source

        export_manifest = json.loads(archive.read("audit/export-manifest.json"))
        assert export_manifest["history_chain_verified"] is True
        sums = archive.read("SHA256SUMS.txt").decode("utf-8")
        expected = hashlib.sha256(archive.read(source_path)).hexdigest()
        assert f"{expected}  {source_path}" in sums
        export_manifest_hash = hashlib.sha256(
            archive.read("audit/export-manifest.json")
        ).hexdigest()
        assert f"{export_manifest_hash}  audit/export-manifest.json" in sums


def test_monitoring_audit_export_returns_not_found_for_unknown_plan(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    response = TestClient(app).get("/api/v1/monitoring-plans/not-a-plan/audit-export")
    assert response.status_code == 404



def test_monitoring_audit_export_omits_checksum_mismatch_but_preserves_manifest(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    evidence_root = tmp_path / "evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    client = TestClient(app)
    plan_id = "audit-export-corrupt"
    assert client.post(
        "/api/v1/monitoring-plans", json={"manifest": _manifest(plan_id)},
    ).status_code == 201
    source = b"%PDF-1.7\\nsource bytes"
    uploaded = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        files={"file": ("source.pdf", source, "application/pdf")},
        data={"source_description": "Site register", "uploaded_by": "Officer"},
    )
    assert uploaded.status_code == 201
    digest = uploaded.json()["sha256"]
    stored = evidence_root / "objects" / digest[:2] / digest
    stored.write_bytes(b"%PDF-1.7\\ntampered bytes")

    exported = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert exported.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        attachment_manifest = json.loads(archive.read("audit/attachment-manifest.json"))
        assert attachment_manifest[0]["integrity_status"] == "checksum_mismatch"
        assert attachment_manifest[0]["archive_status"] == "omitted_integrity_error"
        assert attachment_manifest[0]["archive_path"] is None
        assert not any(name.startswith("attachments/") for name in archive.namelist())
        report = json.loads(archive.read("audit/integrity-report.json"))
        assert report["attachment_integrity"]["checksum_failures"] == 1
        assert report["attachment_integrity"]["omitted_from_export"] == 1
