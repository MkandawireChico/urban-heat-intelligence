from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile

import pytest
from fastapi.testclient import TestClient

import heatadapt.api as api_module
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
                    "status": "unavailable",
                    "date": None,
                    "value": None,
                    "source_reference": None,
                },
                "target": {
                    "date": "2027-01-01",
                    "value": 100,
                    "rationale": "Approved site delivery target",
                },
                "observations": [
                    {
                        "date": "2026-11-20",
                        "value": 14,
                        "verification_status": "recorded_unverified",
                        "source_reference": "site-register:page-4",
                        "verification_method": "Initial transcription",
                    },
                    {
                        "date": "2026-11-21",
                        "value": 18,
                        "verification_status": "recorded_unverified",
                        "source_reference": "site-register:page-5",
                        "verification_method": "Initial transcription",
                    },
                ],
            }
        ],
    }


def test_monitoring_pdf_report_download_contains_valid_pdf_and_scoped_headers(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence"))
    client = TestClient(app)
    plan_id = "report-site-01"
    created = client.post(
        "/api/v1/monitoring-plans",
        json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201

    reviewed = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/review",
        json={
            "action": "accept",
            "reviewer": "Reviewer A",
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
        'filename="monitoring-report-report-site-01.pdf"' in response.headers["content-disposition"]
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
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "snapshot.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "snapshot-evidence"))
    client = TestClient(app)
    plan_id = "snapshot-consistency-plan"
    created = client.post(
        "/api/v1/monitoring-plans",
        json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201
    uploaded = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        data={
            "source_description": "Original site register scan",
            "uploaded_by": "Evidence custodian",
            "expected_version": "1",
        },
        files={"file": ("register.pdf", b"%PDF-1.4\\nSnapshot parity evidence", "application/pdf")},
    )
    assert uploaded.status_code == 201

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
    captured_time = snapshot["captured_at"].replace("Z", "+00:00")
    assert captured_time.encode("ascii") in pdf.content
    repeated_pdf = client.get(f"/api/v1/monitoring-plans/{plan_id}/report.pdf")
    assert repeated_pdf.status_code == 200
    assert captured_time.encode("ascii") in repeated_pdf.content
    assert pdf.headers["x-monitoring-snapshot-id"] == snapshot["snapshot_id"]
    assert audit.headers["x-monitoring-snapshot-id"] == snapshot["snapshot_id"]
    assert pdf.headers["x-monitoring-evidence-snapshot-id"] == snapshot["evidence_snapshot_id"]
    assert audit.headers["x-monitoring-evidence-snapshot-id"] == snapshot["evidence_snapshot_id"]
    assert pdf.headers["x-monitoring-report-snapshot-id"] == snapshot["report_snapshot_id"]
    assert audit.headers["x-monitoring-report-snapshot-id"] == snapshot["report_snapshot_id"]
    assert pdf.headers["x-monitoring-record-version"] == str(snapshot["record_version"])
    assert audit.headers["x-monitoring-record-version"] == str(snapshot["record_version"])
    assert pdf.headers["x-monitoring-record-hash"] == snapshot["record_hash"]
    assert audit.headers["x-monitoring-record-hash"] == snapshot["record_hash"]
    assert (
        hashlib.sha256(
            json.dumps(
                {
                    "plan_snapshot_id": snapshot["snapshot_id"],
                    "evidence_snapshot_id": snapshot["evidence_snapshot_id"],
                },
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        == snapshot["report_snapshot_id"]
    )
    assert f"Snapshot ID: {snapshot['snapshot_id']}".encode("ascii") in pdf.content
    assert f"record_hash: {snapshot['record_hash']}".encode("ascii") in pdf.content
    assert b"CSV import batches" in pdf.content
    assert f"report_snapshot_id={snapshot['report_snapshot_id']}".encode("ascii") in pdf.content

    with zipfile.ZipFile(io.BytesIO(audit.content)) as archive:
        export_manifest = json.loads(archive.read("audit/export-manifest.json"))
        current_record = json.loads(archive.read("monitoring/current-record.json"))
        attachment_manifest = json.loads(archive.read("audit/attachment-manifest.json"))
        archived_attachments = [
            name for name in archive.namelist() if name.startswith("attachments/")
        ]
    assert len(attachment_manifest) == 1
    assert attachment_manifest[0]["attachment_id"] == uploaded.json()["attachment_id"]
    assert len(archived_attachments) == 1
    assert export_manifest["snapshot_id"] == snapshot["snapshot_id"]
    assert export_manifest["evidence_snapshot_id"] == snapshot["evidence_snapshot_id"]
    assert export_manifest["report_snapshot_id"] == snapshot["report_snapshot_id"]
    assert current_record["version"] == snapshot["record_version"]
    assert current_record["record_hash"] == snapshot["record_hash"]


@pytest.mark.parametrize("report_kind", ["pdf", "audit"])
def test_report_uses_frozen_version_when_plan_changes_during_generation(
    tmp_path,
    monkeypatch,
    report_kind,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / f"race-{report_kind}.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / f"race-{report_kind}-evidence"))
    client = TestClient(app)
    plan_id = f"concurrent-{report_kind}-plan"
    original_manifest = _manifest(plan_id)
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": original_manifest},
        ).status_code
        == 201
    )
    initial_snapshot = client.get(
        f"/api/v1/monitoring-plans/{plan_id}/report-consistency",
    ).json()
    revised_manifest = _manifest(plan_id)
    revised_manifest["indicators"][0]["target"]["rationale"] = (
        "Revised after report snapshot capture"
    )
    update_payload = {"manifest": revised_manifest, "expected_version": 1}
    update_results = []

    if report_kind == "pdf":
        original_builder = api_module.build_monitoring_pdf_report

        def concurrent_pdf_builder(*args, **kwargs):
            update_results.append(
                client.put(
                    f"/api/v1/monitoring-plans/{plan_id}",
                    json=update_payload,
                )
            )
            return original_builder(*args, **kwargs)

        monkeypatch.setattr(api_module, "build_monitoring_pdf_report", concurrent_pdf_builder)
        response = client.get(f"/api/v1/monitoring-plans/{plan_id}/report.pdf")
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF-")
        assert f"Snapshot ID: {initial_snapshot['snapshot_id']}".encode("ascii") in response.content
    else:
        original_builder = api_module.build_monitoring_audit_export

        def concurrent_audit_builder(plan_id_arg, snapshot=None, evidence_snapshot=None):
            update_results.append(
                client.put(
                    f"/api/v1/monitoring-plans/{plan_id}",
                    json=update_payload,
                )
            )
            return original_builder(
                plan_id_arg,
                snapshot=snapshot,
                evidence_snapshot=evidence_snapshot,
            )

        monkeypatch.setattr(api_module, "build_monitoring_audit_export", concurrent_audit_builder)
        response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
        assert response.status_code == 200
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            export_manifest = json.loads(archive.read("audit/export-manifest.json"))
            current_record = json.loads(archive.read("monitoring/current-record.json"))
        assert export_manifest["snapshot_id"] == initial_snapshot["snapshot_id"]
        assert current_record["version"] == 1
        assert current_record["record_hash"] == initial_snapshot["record_hash"]

    assert len(update_results) == 1
    assert update_results[0].status_code == 200
    assert response.headers["x-monitoring-snapshot-id"] == initial_snapshot["snapshot_id"]
    assert response.headers["x-monitoring-record-version"] == "1"
    latest = client.get(f"/api/v1/monitoring-plans/{plan_id}")
    assert latest.status_code == 200
    assert latest.json()["version"] == 2
    assert latest.json()["manifest"]["indicators"][0]["target"]["rationale"] == (
        "Revised after report snapshot capture"
    )


def test_pdf_report_rejects_assessment_observation_inventory_mismatch(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "mismatch.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "mismatch-evidence"))
    client = TestClient(app)
    plan_id = "report-inventory-mismatch"
    created = client.post(
        "/api/v1/monitoring-plans",
        json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201

    original_get_snapshot = api_module.get_monitoring_snapshot

    def mismatched_snapshot(requested_plan_id):
        snapshot = original_get_snapshot(requested_plan_id)
        if snapshot is not None:
            snapshot["record"]["assessment"]["indicators"][0]["observations"][0][
                "verification_status"
            ] = "verified"
        return snapshot

    monkeypatch.setattr(api_module, "get_monitoring_snapshot", mismatched_snapshot)
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/report.pdf")
    assert response.status_code == 409
    assert "differs in verification_status" in response.json()["detail"]


def test_pdf_evidence_coverage_reconciles_with_observation_statuses() -> None:
    from heatadapt.monitoring_report import _assert_report_evidence_coverage

    manifest = {
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "observations": [
                    {"date": "2026-11-20", "verification_status": "verified"},
                    {"date": "2026-11-21", "verification_status": "recorded_unverified"},
                    {"date": "2026-11-22", "verification_status": "rejected"},
                ],
            }
        ],
    }
    integrity = {
        "observation_coverage": {
            "observations": 3,
            "observations_with_attachments": 2,
            "observations_without_attachments": 1,
            "observations_awaiting_measurement_review": 1,
            "verified_observations": 1,
            "rejected_observations": 1,
        },
        "attachment_integrity": {
            "attachments": 2,
            "intact": 1,
            "missing_objects": 0,
            "checksum_failures": 1,
            "unsupported_types": 0,
            "unreadable_objects": 0,
            "oversized_objects": 0,
            "capture_limit_exceeded": 0,
            "missing_metadata_events": 0,
            "metadata_chain_failures": 0,
            "metadata_mismatches": 0,
        },
    }
    _assert_report_evidence_coverage(manifest, integrity)


def test_pdf_evidence_coverage_rejects_inconsistent_review_counts() -> None:
    from heatadapt.monitoring_report import _assert_report_evidence_coverage

    manifest = {
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "observations": [
                    {"date": "2026-11-20", "verification_status": "verified"},
                    {"date": "2026-11-21", "verification_status": "recorded_unverified"},
                ],
            }
        ],
    }
    integrity = {
        "observation_coverage": {
            "observations": 2,
            "observations_with_attachments": 1,
            "observations_without_attachments": 1,
            "observations_awaiting_measurement_review": 0,
            "verified_observations": 2,
            "rejected_observations": 0,
        },
        "attachment_integrity": {
            "attachments": 1,
            "intact": 1,
            "missing_objects": 0,
            "checksum_failures": 0,
            "unsupported_types": 0,
            "unreadable_objects": 0,
            "oversized_objects": 0,
            "capture_limit_exceeded": 0,
            "missing_metadata_events": 0,
            "metadata_chain_failures": 0,
            "metadata_mismatches": 0,
        },
    }
    with pytest.raises(ValueError, match="observations_awaiting_measurement_review"):
        _assert_report_evidence_coverage(manifest, integrity)


def test_pdf_history_gate_accepts_sequential_unreviewed_history() -> None:
    from heatadapt.monitoring_report import _assert_report_history_review_semantics

    history = [
        {
            "version": 1,
            "recorded_at": "2026-11-20T09:00:00+00:00",
            "manifest": {
                "plan_id": "history-plan",
                "indicators": [
                    {
                        "indicator_id": "OUT-01",
                        "observations": [
                            {
                                "date": "2026-11-20",
                                "value": 5,
                                "verification_status": "recorded_unverified",
                                "source_reference": "register:1",
                                "verification_method": "Transcription",
                            }
                        ],
                    }
                ],
            },
        },
    ]
    _assert_report_history_review_semantics(history, "history-plan")


def test_pdf_history_gate_rejects_review_decision_without_reviewer() -> None:
    from heatadapt.monitoring_report import _assert_report_history_review_semantics

    history = [
        {
            "version": 1,
            "recorded_at": "2026-11-20T09:00:00+00:00",
            "manifest": {
                "plan_id": "history-plan",
                "indicators": [
                    {
                        "indicator_id": "OUT-01",
                        "observations": [
                            {
                                "date": "2026-11-20",
                                "value": 5,
                                "verification_status": "recorded_unverified",
                                "source_reference": "register:1",
                                "verification_method": "Transcription",
                            }
                        ],
                    }
                ],
            },
        },
        {
            "version": 2,
            "recorded_at": "2026-11-21T09:00:00+00:00",
            "manifest": {
                "plan_id": "history-plan",
                "indicators": [
                    {
                        "indicator_id": "OUT-01",
                        "observations": [
                            {
                                "date": "2026-11-20",
                                "value": 5,
                                "verification_status": "verified",
                                "source_reference": "register:1",
                                "verification_method": "Transcription",
                                "reviewed_at": "2026-11-21T08:00:00+00:00",
                                "review_notes": "Accepted",
                            }
                        ],
                    }
                ],
            },
        },
    ]
    with pytest.raises(ValueError, match="inconsistent reviewer decisions"):
        _assert_report_history_review_semantics(history, "history-plan")


def _pdf_evidence_inventory_snapshot(plan_id: str, plan_snapshot_id: str, attachments: list[dict]):
    import hashlib

    from heatadapt.monitoring_evidence import _canonical

    identity_fields = (
        "attachment_id",
        "plan_id",
        "indicator_id",
        "observation_date",
        "filename",
        "media_type",
        "byte_size",
        "sha256",
        "source_description",
        "uploaded_by",
        "recorded_at",
        "evidence_status",
        "metadata_integrity_status",
        "metadata_event_count",
        "metadata_event_hashes",
        "integrity_status",
        "captured_content_sha256",
        "duplicate_checksum",
        "observation_reference_exists",
    )
    identity_rows = [{field: item.get(field) for field in identity_fields} for item in attachments]
    evidence_id = hashlib.sha256(
        _canonical({"plan_id": plan_id, "attachments": identity_rows}).encode("utf-8")
    ).hexdigest()
    report_id = hashlib.sha256(
        _canonical(
            {
                "plan_snapshot_id": plan_snapshot_id,
                "evidence_snapshot_id": evidence_id,
            }
        ).encode("utf-8")
    ).hexdigest()
    return {
        "attachment_inventory": attachments,
        "plan_snapshot_id": plan_snapshot_id,
        "evidence_snapshot_id": evidence_id,
        "report_snapshot_id": report_id,
    }


def test_pdf_attachment_inventory_matches_historical_correction_references() -> None:
    from heatadapt.monitoring_report import _assert_report_attachment_inventory

    attachment = {
        "attachment_id": "evidence-01",
        "plan_id": "plan-a",
        "indicator_id": "OUT-01",
        "observation_date": "2026-11-20",
        "filename": "source.pdf",
        "media_type": "application/pdf",
        "byte_size": 123,
        "sha256": "a" * 64,
        "source_description": "Register scan",
        "uploaded_by": "operator",
        "recorded_at": "2026-11-20T10:00:00+00:00",
        "evidence_status": "attached_not_independently_verified",
        "metadata_integrity_status": "intact",
        "metadata_event_count": 1,
        "metadata_event_hashes": ["b" * 64],
        "integrity_status": "intact",
        "captured_content_sha256": "a" * 64,
        "duplicate_checksum": False,
        "observation_reference_exists": True,
    }
    history = [
        {
            "manifest": {
                "plan_id": "plan-a",
                "indicators": [
                    {
                        "indicator_id": "OUT-01",
                        "observations": [
                            {
                                "date": "2026-11-20",
                                "reviewed_attachments": [],
                                "correction_history": [
                                    {
                                        "previous_reviewed_attachments": [
                                            {
                                                "attachment_id": "evidence-01",
                                                "filename": "source.pdf",
                                                "media_type": "application/pdf",
                                                "sha256": "a" * 64,
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            },
        }
    ]
    snapshot = _pdf_evidence_inventory_snapshot("plan-a", "c" * 64, [attachment])
    result = _assert_report_attachment_inventory(
        history,
        snapshot,
        "plan-a",
        "c" * 64,
    )
    assert result[0]["attachment_id"] == "evidence-01"


def test_pdf_attachment_inventory_rejects_missing_historical_evidence() -> None:
    from heatadapt.monitoring_report import _assert_report_attachment_inventory

    history = [
        {
            "manifest": {
                "plan_id": "plan-a",
                "indicators": [
                    {
                        "indicator_id": "OUT-01",
                        "observations": [
                            {
                                "date": "2026-11-20",
                                "reviewed_attachments": [
                                    {
                                        "attachment_id": "missing-evidence",
                                        "filename": "source.pdf",
                                        "media_type": "application/pdf",
                                        "sha256": "a" * 64,
                                    }
                                ],
                                "correction_history": [],
                            }
                        ],
                    }
                ],
            },
        }
    ]
    snapshot = _pdf_evidence_inventory_snapshot("plan-a", "c" * 64, [])
    with pytest.raises(ValueError, match="absent from report snapshot"):
        _assert_report_attachment_inventory(
            history,
            snapshot,
            "plan-a",
            "c" * 64,
        )


def test_pdf_evidence_inventory_rejects_snapshot_digest_mismatch() -> None:
    from heatadapt.monitoring_report import _assert_report_attachment_inventory

    snapshot = _pdf_evidence_inventory_snapshot("plan-a", "c" * 64, [])
    snapshot["evidence_snapshot_id"] = "f" * 64
    with pytest.raises(ValueError, match="evidence snapshot ID"):
        _assert_report_attachment_inventory([], snapshot, "plan-a", "c" * 64)


@pytest.mark.parametrize("report_kind", ["pdf", "audit"])
@pytest.mark.parametrize("object_change", ["replace", "delete"])
def test_reports_use_captured_attachment_bytes_after_live_object_change(
    tmp_path,
    monkeypatch,
    report_kind,
    object_change,
) -> None:
    evidence_root = tmp_path / f"evidence-{report_kind}-{object_change}"
    monkeypatch.setenv(
        "HEATADAPT_MONITORING_DB", str(tmp_path / f"db-{report_kind}-{object_change}.sqlite3")
    )
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    client = TestClient(app)
    plan_id = f"captured-object-{report_kind}-{object_change}"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    original_bytes = b"%PDF-1.4\\nOriginal captured evidence bytes"
    uploaded = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        data={
            "source_description": "Original evidence for snapshot test",
            "uploaded_by": "Evidence custodian",
            "expected_version": "1",
        },
        files={"file": ("source.pdf", original_bytes, "application/pdf")},
    )
    assert uploaded.status_code == 201
    object_path = next(path for path in (evidence_root / "objects").rglob("*") if path.is_file())
    assert object_path.read_bytes() == original_bytes

    if report_kind == "pdf":
        original_capture = api_module.capture_plan_evidence_snapshot

        def capture_then_change(*args, **kwargs):
            captured = original_capture(*args, **kwargs)
            if object_change == "delete":
                object_path.unlink()
            else:
                object_path.write_bytes(b"%PDF-1.4\\nReplacement evidence bytes")
            return captured

        monkeypatch.setattr(api_module, "capture_plan_evidence_snapshot", capture_then_change)
        original_builder = api_module.build_monitoring_pdf_report
        captured_report_evidence = {}

        def inspect_captured_report(*args, **kwargs):
            integrity = args[4]
            captured_report_evidence["attachment"] = integrity["attachment_inventory"][0]
            return original_builder(*args, **kwargs)

        monkeypatch.setattr(api_module, "build_monitoring_pdf_report", inspect_captured_report)
        response = client.get(f"/api/v1/monitoring-plans/{plan_id}/report.pdf")
        assert response.status_code == 200
        assert captured_report_evidence["attachment"]["integrity_status"] == "intact"
        assert (
            captured_report_evidence["attachment"]["captured_content_sha256"]
            == hashlib.sha256(original_bytes).hexdigest()
        )
        assert response.headers["x-monitoring-evidence-snapshot-id"]
        assert response.headers["x-monitoring-report-snapshot-id"]
        assert response.content.startswith(b"%PDF-")
    else:
        original_capture = api_module.capture_plan_evidence_snapshot

        def capture_then_change(*args, **kwargs):
            captured = original_capture(*args, **kwargs)
            if object_change == "delete":
                object_path.unlink()
            else:
                object_path.write_bytes(b"%PDF-1.4\\nReplacement evidence bytes")
            return captured

        monkeypatch.setattr(api_module, "capture_plan_evidence_snapshot", capture_then_change)
        response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
        assert response.status_code == 200
        assert response.headers["x-monitoring-evidence-snapshot-id"]
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            manifest = json.loads(archive.read("audit/attachment-manifest.json"))
            attachment = manifest[0]
            assert attachment["sha256"] == hashlib.sha256(original_bytes).hexdigest()
            assert archive.read(attachment["archive_path"]) == original_bytes


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("metadata_event_hashes", ["not-a-hash"], "invalid integrity metadata"),
        ("metadata_event_count", 2, "invalid integrity metadata"),
        ("integrity_status", "unknown", "unknown integrity state"),
        ("metadata_integrity_status", "unknown", "unknown metadata state"),
        ("captured_content_sha256", "c" * 64, "matching captured bytes"),
    ],
)
def test_pdf_attachment_inventory_rejects_invalid_integrity_metadata(
    field,
    value,
    message,
) -> None:
    from heatadapt.monitoring_report import _assert_report_attachment_inventory

    attachment = {
        "attachment_id": "evidence-02",
        "plan_id": "plan-a",
        "indicator_id": "OUT-01",
        "observation_date": "2026-11-20",
        "filename": "source.pdf",
        "media_type": "application/pdf",
        "byte_size": 123,
        "sha256": "a" * 64,
        "source_description": "Register scan",
        "uploaded_by": "operator",
        "recorded_at": "2026-11-20T10:00:00+00:00",
        "evidence_status": "attached_not_independently_verified",
        "metadata_integrity_status": "intact",
        "metadata_event_count": 1,
        "metadata_event_hashes": ["b" * 64],
        "integrity_status": "intact",
        "captured_content_sha256": "a" * 64,
        "duplicate_checksum": False,
        "observation_reference_exists": True,
    }
    attachment[field] = value
    snapshot = _pdf_evidence_inventory_snapshot("plan-a", "c" * 64, [attachment])
    with pytest.raises(ValueError, match=message):
        _assert_report_attachment_inventory([], snapshot, "plan-a", "c" * 64)


def test_pdf_snapshot_metadata_requires_timezone_aware_capture_timestamp() -> None:
    from heatadapt.monitoring_report import build_monitoring_pdf_report

    record = {
        "plan_id": "metadata-plan",
        "version": 1,
        "record_hash": "a" * 64,
        "snapshot_id": "b" * 64,
        "snapshot_captured_at": "2026-11-20T10:00:00",
        "evidence_snapshot_id": "c" * 64,
        "report_snapshot_id": "d" * 64,
        "manifest": {"indicators": []},
        "assessment": {
            "indicators": [],
            "summary": {
                "indicator_count": 0,
                "verified_observation_count": 0,
                "rejected_observation_count": 0,
            },
        },
    }
    integrity = {
        "attachment_inventory": [],
        "plan_snapshot_id": "b" * 64,
        "evidence_snapshot_id": "c" * 64,
        "report_snapshot_id": "d" * 64,
        "observation_coverage": {
            "observations": 0,
            "observations_with_attachments": 0,
            "observations_without_attachments": 0,
            "observations_awaiting_measurement_review": 0,
            "verified_observations": 0,
            "rejected_observations": 0,
        },
        "attachment_integrity": {
            "attachments": 0,
            "intact": 0,
            "missing_objects": 0,
            "checksum_failures": 0,
            "unsupported_types": 0,
            "unreadable_objects": 0,
            "oversized_objects": 0,
            "capture_limit_exceeded": 0,
            "missing_metadata_events": 0,
            "metadata_chain_failures": 0,
            "metadata_mismatches": 0,
        },
    }
    with pytest.raises(ValueError, match="must include a timezone"):
        build_monitoring_pdf_report(record, [], True, [], integrity)


def test_pdf_record_content_must_match_recomputed_latest_history_hash() -> None:
    from heatadapt.monitoring_report import _assert_report_record_matches_history
    from heatadapt.monitoring_store import _hash_event

    manifest = {"plan_id": "hash-plan", "indicators": []}
    assessment = {"summary": {"indicator_count": 0}}
    manifest_json = json.dumps(
        manifest,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    assessment_json = json.dumps(
        assessment,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    recorded_at = "2026-11-20T10:00:00+00:00"
    event_hash = _hash_event(
        "hash-plan",
        1,
        "created",
        manifest_json,
        assessment_json,
        "",
        recorded_at,
    )
    event = {
        "plan_id": "hash-plan",
        "version": 1,
        "action": "created",
        "manifest": manifest,
        "assessment": assessment,
        "previous_hash": "",
        "event_hash": event_hash,
        "recorded_at": recorded_at,
    }
    record = {
        "plan_id": "hash-plan",
        "version": 1,
        "record_hash": event_hash,
        "manifest": manifest,
        "assessment": assessment,
    }
    _assert_report_record_matches_history(record, [event])

    tampered = dict(record)
    tampered["manifest"] = {"plan_id": "hash-plan", "indicators": [{"indicator_id": "forged"}]}
    with pytest.raises(ValueError, match="does not match the latest frozen history event"):
        _assert_report_record_matches_history(tampered, [event])

    bad_event = dict(event)
    bad_event["manifest"] = tampered["manifest"]
    with pytest.raises(ValueError, match="hash does not match"):
        _assert_report_record_matches_history(
            {**record, "manifest": tampered["manifest"]}, [bad_event]
        )


def test_pdf_history_verifies_every_retained_revision_hash_and_link() -> None:
    from heatadapt.monitoring_report import _assert_report_record_matches_history
    from heatadapt.monitoring_store import _hash_event

    plan_id = "full-history-plan"
    previous_hash = ""
    history = []
    for version in (1, 2, 3):
        manifest = {"plan_id": plan_id, "indicators": [], "revision_note": str(version)}
        assessment = {"summary": {"indicator_count": 0, "revision": version}}
        manifest_json = json.dumps(
            manifest,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        assessment_json = json.dumps(
            assessment,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        action = "created" if version == 1 else "updated"
        recorded_at = f"2026-11-{20 + version:02d}T10:00:00+00:00"
        event_hash = _hash_event(
            plan_id,
            version,
            action,
            manifest_json,
            assessment_json,
            previous_hash,
            recorded_at,
        )
        history.append(
            {
                "plan_id": plan_id,
                "version": version,
                "action": action,
                "manifest": manifest,
                "assessment": assessment,
                "previous_hash": previous_hash,
                "event_hash": event_hash,
                "recorded_at": recorded_at,
            }
        )
        previous_hash = event_hash

    latest = history[-1]
    record = {
        "plan_id": plan_id,
        "version": 3,
        "record_hash": latest["event_hash"],
        "manifest": latest["manifest"],
        "assessment": latest["assessment"],
    }
    _assert_report_record_matches_history(record, history)

    tampered_prior = [dict(event) for event in history]
    tampered_prior[1]["manifest"] = {
        **tampered_prior[1]["manifest"],
        "revision_note": "altered",
    }
    with pytest.raises(ValueError, match="event 2 hash is invalid"):
        _assert_report_record_matches_history(record, tampered_prior)

    broken_link = [dict(event) for event in history]
    broken_link[2]["previous_hash"] = "f" * 64
    with pytest.raises(ValueError, match="previous-hash chain"):
        _assert_report_record_matches_history(record, broken_link)


def test_pdf_alert_review_must_match_plan_indicator_and_reviewer_metadata() -> None:
    from heatadapt.monitoring_report import _assert_report_alert_reviews

    manifest = {"indicators": [{"indicator_id": "OUT-01"}]}
    valid = {
        "review_id": 4,
        "alert_id": "alert-1",
        "plan_id": "plan-a",
        "indicator_id": "OUT-01",
        "disposition": "action_required",
        "reviewer": "Reviewer A",
        "notes": "Follow up with site team.",
        "reviewed_at": "2026-11-22T10:00:00+00:00",
    }
    _assert_report_alert_reviews([valid], "plan-a", manifest)
    invalid = {**valid, "indicator_id": "UNKNOWN"}
    with pytest.raises(ValueError, match="alert review metadata"):
        _assert_report_alert_reviews([invalid], "plan-a", manifest)
    naive = {**valid, "reviewed_at": "2026-11-22T10:00:00"}
    with pytest.raises(ValueError, match="must include a timezone"):
        _assert_report_alert_reviews([naive], "plan-a", manifest)


def test_pdf_import_receipt_must_reconcile_each_selected_preview_row() -> None:
    from heatadapt.monitoring_report import _assert_report_import_batches

    plan_id = "import-report-plan"
    batch_id = "batch-01"
    digest = "a" * 64
    source_row = {
        "row_number": 2,
        "status": "valid",
        "indicator_id": "OUT-01",
        "date": "2026-11-20",
        "value": 12,
        "source_reference": "register:page-2",
        "verification_method": "Visual register check",
    }
    preview = {
        "record_type": "monitoring_csv_import_preview",
        "plan_id": plan_id,
        "csv_sha256": digest,
        "rows": [source_row],
        "commit_receipt": {
            "committed_version": 2,
            "committed_record_hash": "b" * 64,
            "selected_row_numbers": [2],
            "imported_observation_count": 1,
        },
    }
    observation = {
        "date": source_row["date"],
        "value": source_row["value"],
        "source_reference": source_row["source_reference"],
        "verification_method": f"CSV import {batch_id} (SHA-256 {digest}); Visual register check",
        "verification_status": "recorded_unverified",
        "notes": "CSV row 2 approved by Reviewer A: Checked source.",
    }
    history = [
        {"version": 1, "event_hash": "c" * 64, "manifest": {"indicators": []}},
        {
            "version": 2,
            "event_hash": "b" * 64,
            "manifest": {
                "indicators": [{"indicator_id": "OUT-01", "observations": [observation]}],
            },
        },
    ]
    batch = {
        "batch_id": batch_id,
        "plan_id": plan_id,
        "csv_sha256": digest,
        "preview": preview,
        "status": "committed",
        "committed_by": "Reviewer A",
        "commit_note": "Checked source.",
    }
    _assert_report_import_batches([batch], history, plan_id)
    bad_history = [history[0], {**history[1], "manifest": {"indicators": []}}]
    with pytest.raises(ValueError, match="does not match committed history"):
        _assert_report_import_batches([batch], bad_history, plan_id)


def test_pdf_plan_snapshot_digest_binds_alert_reviews_and_import_batches() -> None:
    from heatadapt.monitoring_report import _assert_report_plan_snapshot_identity
    from heatadapt.monitoring_store import _canonical

    history = [{"event_hash": "a" * 64}]
    alerts = [
        {
            "review_id": 1,
            "alert_id": "alert-1",
            "plan_id": "plan-a",
            "indicator_id": "OUT-01",
            "disposition": "reviewed",
            "reviewer": "Reviewer A",
            "notes": "Reviewed.",
            "reviewed_at": "2026-11-22T10:00:00+00:00",
        }
    ]
    batches = [
        {
            "batch_id": "batch-1",
            "plan_id": "plan-a",
            "csv_sha256": "b" * 64,
            "preview": {"record_type": "monitoring_csv_import_preview"},
            "status": "ready_for_review",
        }
    ]
    record = {
        "plan_id": "plan-a",
        "version": 1,
        "record_hash": "c" * 64,
    }
    payload = {
        "plan_id": record["plan_id"],
        "version": record["version"],
        "record_hash": record["record_hash"],
        "history_hashes": [event["event_hash"] for event in history],
        "alert_reviews": alerts,
        "import_batches": batches,
    }
    record["snapshot_id"] = hashlib.sha256(
        _canonical(payload).encode("utf-8"),
    ).hexdigest()
    _assert_report_plan_snapshot_identity(record, history, alerts, batches)

    altered_alerts = [{**alerts[0], "notes": "Changed after capture."}]
    with pytest.raises(ValueError, match="snapshot ID does not match"):
        _assert_report_plan_snapshot_identity(record, history, altered_alerts, batches)

    altered_batches = [{**batches[0], "status": "expired"}]
    with pytest.raises(ValueError, match="snapshot ID does not match"):
        _assert_report_plan_snapshot_identity(record, history, alerts, altered_batches)
