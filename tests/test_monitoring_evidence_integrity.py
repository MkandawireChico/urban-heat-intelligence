from __future__ import annotations

import pytest

from heatadapt.monitoring_evidence import (
    build_evidence_integrity_report,
    register_observation_attachment,
)
from heatadapt.monitoring_store import create_monitoring_record, update_monitoring_record
from heatadapt.monitoring_verification import apply_observation_review


def _manifest() -> dict:
    return {
        "schema_version": "1.0",
        "plan_id": "integrity-plan",
        "intervention_id": "shade",
        "site_id": "site-01",
        "decision_id": None,
        "feasibility_assessment_id": "feasibility-01",
        "geography": "Blantyre",
        "boundary_version": "provisional",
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
                "target": {"date": "2027-01-01", "value": 100, "rationale": "Plan"},
                "observations": [
                    {
                        "date": "2026-05-01",
                        "value": 12,
                        "verification_status": "recorded_unverified",
                        "source_reference": "register:page-2",
                        "verification_method": "Register count",
                    },
                    {
                        "date": "2026-05-02",
                        "value": 13,
                        "verification_status": "recorded_unverified",
                        "source_reference": "register:page-3",
                        "verification_method": "Register count",
                    },
                ],
            }
        ],
    }


@pytest.fixture()
def integrity_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence"))
    manifest = _manifest()
    create_monitoring_record(manifest)
    revised = apply_observation_review(
        manifest,
        "OUT-01",
        "2026-05-02",
        "accept",
        "Reviewer",
        "Source register reconciled",
        review_checklist={
            "source_material_examined": True,
            "site_and_date_match": True,
            "indicator_and_unit_match": True,
            "method_matches_indicator": True,
            "transcription_reconciled": True,
        },
    )
    update_monitoring_record(
        "integrity-plan",
        revised,
        expected_version=1,
        allow_observation_review=True,
    )
    return tmp_path


def test_integrity_report_separates_missing_files_duplicates_and_review_status(
    integrity_environment,
):
    content = b"%PDF-1.7\\nidentical source"
    for day in ("2026-05-01", "2026-05-02"):
        register_observation_attachment(
            "integrity-plan",
            "OUT-01",
            day,
            "source.pdf",
            "application/pdf",
            content,
            "Signed source register",
            "Officer",
            expected_version=2,
        )
    report = build_evidence_integrity_report()
    assert report["status"] == "review_required"
    assert report["scope"] == {"monitoring_plans": 1, "observations": 2, "attachments": 2}
    assert report["attachment_integrity"]["intact"] == 2
    assert report["attachment_integrity"]["duplicate_files"] == 1
    assert report["observation_coverage"]["observations_awaiting_measurement_review"] == 1
    assert report["observation_coverage"]["verified_observations"] == 1
    assert report["observation_coverage"]["observations_without_attachments"] == 0
    assert all(
        item["evidence_status"] == "attached_not_independently_verified"
        for item in report["attachments"]
    )


def test_integrity_report_flags_missing_object_and_checksum_failure(integrity_environment):
    item = register_observation_attachment(
        "integrity-plan",
        "OUT-01",
        "2026-05-01",
        "source.pdf",
        "application/pdf",
        b"%PDF-1.7\\noriginal",
        "Source",
        "Officer",
        expected_version=2,
    )
    root = integrity_environment / "evidence" / "objects"
    stored = root / item["sha256"][:2] / item["sha256"]
    stored.write_bytes(b"%PDF-1.7\\ntampered")
    report = build_evidence_integrity_report()
    assert report["attachment_integrity"]["checksum_failures"] == 1
    assert report["attachments"][0]["integrity_status"] == "checksum_mismatch"
    stored.unlink()
    report = build_evidence_integrity_report()
    assert report["attachment_integrity"]["missing_objects"] == 1
    assert report["attachments"][0]["integrity_status"] == "missing_object"


def test_integrity_report_lists_observations_without_attachments(integrity_environment):
    report = build_evidence_integrity_report()
    assert report["observation_coverage"]["observations_without_attachments"] == 2
    assert len(report["observation_coverage"]["observations_without_attachments_refs"]) == 2
    assert report["observation_coverage"]["observations_awaiting_measurement_review"] == 1
