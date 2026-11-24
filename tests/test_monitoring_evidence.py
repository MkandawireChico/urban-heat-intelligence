from __future__ import annotations

import hashlib

import pytest

from heatadapt.monitoring_evidence import (
    MonitoringEvidenceError,
    list_observation_attachments,
    read_observation_attachment,
    register_observation_attachment,
)
from heatadapt.monitoring_store import create_monitoring_record


def _plan() -> dict:
    return {
        "schema_version": "1.0", "plan_id": "evidence-plan",
        "intervention_id": "shade", "site_id": "site-01",
        "decision_id": None, "feasibility_assessment_id": "feasibility-01",
        "geography": "Blantyre", "boundary_version": "provisional",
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
                "date": "2026-05-01", "value": 12,
                "verification_status": "recorded_unverified",
                "source_reference": "register:page-2",
                "verification_method": "Register count",
            }],
        }],
    }


@pytest.fixture()
def evidence_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence"))
    create_monitoring_record(_plan())


def test_registers_content_addressed_evidence_for_observation(evidence_environment):
    content = b"%PDF-1.7\nfield evidence"
    item = register_observation_attachment(
        "evidence-plan", "OUT-01", "2026-05-01", "field-record.pdf",
        "application/pdf", content, "Signed site register extract", "Reviewer A",
    )
    assert item["sha256"] == hashlib.sha256(content).hexdigest()
    assert item["evidence_status"] == "attached_not_independently_verified"
    listed = list_observation_attachments("evidence-plan", "OUT-01", "2026-05-01")
    assert len(listed) == 1
    assert listed[0]["attachment_id"] == item["attachment_id"]
    metadata, downloaded = read_observation_attachment(item["attachment_id"])
    assert downloaded == content
    assert metadata["sha256"] == item["sha256"]


def test_rejects_attachment_for_unknown_observation(evidence_environment):
    with pytest.raises(MonitoringEvidenceError, match="Observation reference not found"):
        register_observation_attachment(
            "evidence-plan", "OUT-01", "2026-05-02", "field.pdf",
            "application/pdf", b"%PDF-1.7\nsource", "Source record", "Reviewer A",
        )


def test_rejects_mime_mismatch_and_oversized_attachment(evidence_environment):
    with pytest.raises(MonitoringEvidenceError, match="content does not match"):
        register_observation_attachment(
            "evidence-plan", "OUT-01", "2026-05-01", "field.pdf",
            "application/pdf", b"not a pdf", "Source record", "Reviewer A",
        )
    with pytest.raises(MonitoringEvidenceError, match="between 1 byte and 10 MiB"):
        register_observation_attachment(
            "evidence-plan", "OUT-01", "2026-05-01", "field.pdf",
            "application/pdf", b"", "Source record", "Reviewer A",
        )


def test_rejects_missing_provenance_metadata(evidence_environment):
    with pytest.raises(MonitoringEvidenceError, match="Source description is required"):
        register_observation_attachment(
            "evidence-plan", "OUT-01", "2026-05-01", "field.pdf",
            "application/pdf", b"%PDF-1.7\nsource", " ", "Reviewer A",
        )


def test_detects_tampered_stored_attachment(evidence_environment, tmp_path, monkeypatch):
    item = register_observation_attachment(
        "evidence-plan", "OUT-01", "2026-05-01", "field.pdf",
        "application/pdf", b"%PDF-1.7\noriginal", "Source record", "Reviewer A",
    )
    path = tmp_path / "evidence" / "objects" / item["sha256"][:2] / item["sha256"]
    path.write_bytes(b"%PDF-1.7\ntampered")
    with pytest.raises(MonitoringEvidenceError, match="checksum verification failed"):
        read_observation_attachment(item["attachment_id"])
