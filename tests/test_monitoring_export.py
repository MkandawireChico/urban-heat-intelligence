from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient

import heatadapt.api as api_module
from heatadapt.api import app
from heatadapt.monitoring_export import (
    MonitoringExportError,
    main,
    verify_monitoring_audit_export,
)
from heatadapt.monitoring_store import record_monitoring_alert_review


def _manifest(plan_id: str) -> dict:
    return {
        "schema_version": "1.0",
        "plan_id": plan_id,
        "intervention_id": "shade",
        "site_id": "site-01",
        "decision_id": None,
        "feasibility_assessment_id": "feasibility-01",
        "geography": "Blantyre, Malawi",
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
                        "date": "2026-11-20",
                        "value": 14,
                        "verification_status": "recorded_unverified",
                        "source_reference": "site-register:page-4",
                        "verification_method": "Initial transcription",
                    }
                ],
            }
        ],
    }


def test_monitoring_audit_export_contains_history_evidence_and_checksum_manifest(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence"))
    client = TestClient(app)
    plan_id = "audit-export-plan"
    created = client.post(
        "/api/v1/monitoring-plans",
        json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201

    source = b"%PDF-1.7\nsite observation source"
    uploaded = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        files={"file": ("source.pdf", source, "application/pdf")},
        data={
            "source_description": "Site register scan",
            "uploaded_by": "Field Officer",
            "expected_version": "1",
        },
    )
    assert uploaded.status_code == 201
    attachment = uploaded.json()

    reviewed = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/review",
        json={
            "action": "accept",
            "reviewer": "Reviewer A",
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
        current_observation = current_manifest["indicators"][0]["observations"][0]
        assert current_observation["verification_status"] == "verified"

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
        assert attachments[0]["metadata_integrity_status"] == "intact"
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
    archive_path = tmp_path / "complete-audit.zip"
    archive_path.write_bytes(response.content)
    verified = verify_monitoring_audit_export(archive_path)
    assert verified["status"] == "verified"
    assert verified["attachments_included"] == 1


def test_monitoring_audit_export_returns_not_found_for_unknown_plan(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    response = TestClient(app).get("/api/v1/monitoring-plans/not-a-plan/audit-export")
    assert response.status_code == 404


def test_monitoring_audit_export_omits_checksum_mismatch_but_preserves_manifest(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    evidence_root = tmp_path / "evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    client = TestClient(app)
    plan_id = "audit-export-corrupt"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    source = b"%PDF-1.7\nsource bytes"
    uploaded = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        files={"file": ("source.pdf", source, "application/pdf")},
        data={
            "source_description": "Site register",
            "uploaded_by": "Officer",
            "expected_version": "1",
        },
    )
    assert uploaded.status_code == 201
    digest = uploaded.json()["sha256"]
    stored = evidence_root / "objects" / digest[:2] / digest
    stored.write_bytes(b"%PDF-1.7\ntampered bytes")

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


def test_verifier_checks_package_checksums_and_plan_history(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "verify-monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "verify-evidence"))
    client = TestClient(app)
    plan_id = "verify-package-plan"
    created = client.post(
        "/api/v1/monitoring-plans",
        json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    archive_path = tmp_path / "monitoring-audit.zip"
    archive_path.write_bytes(response.content)

    report = verify_monitoring_audit_export(archive_path)
    assert report["status"] == "verified"
    assert report["package_checksums_verified"] is True
    assert report["plan_history_chain_verified"] is True
    assert report["monitoring_plan_id"] == plan_id


def test_verifier_rejects_changed_package_entry(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "verify-tamper.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "verify-tamper-evidence"))
    client = TestClient(app)
    plan_id = "verify-tamper-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    original = zipfile.ZipFile(io.BytesIO(response.content))
    archive_path = tmp_path / "tampered-audit.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as changed:
        for name in original.namelist():
            content = original.read(name)
            if name == "monitoring/manifest.json":
                content += b" "
            changed.writestr(name, content)
    original.close()
    with pytest.raises(MonitoringExportError, match="Package checksum mismatch"):
        verify_monitoring_audit_export(archive_path)


def test_verifier_rejects_unsafe_zip_paths(tmp_path) -> None:
    archive_path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../outside.txt", b"not allowed")
    with pytest.raises(MonitoringExportError, match="unsafe ZIP entry"):
        verify_monitoring_audit_export(archive_path)


def test_verifier_cli_writes_report_without_overwriting(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "cli-monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "cli-evidence"))
    client = TestClient(app)
    plan_id = "verify-cli-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    archive_path = tmp_path / "cli-audit.zip"
    archive_path.write_bytes(response.content)
    report_path = tmp_path / "verification.json"
    assert main([str(archive_path), "--output", str(report_path)]) == 0
    assert json.loads(report_path.read_text(encoding="utf-8"))["status"] == "verified"
    assert main([str(archive_path), "--output", str(report_path)]) == 1


def test_verifier_separates_valid_package_checksums_from_broken_plan_history(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "verify-history.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "verify-history-evidence"))
    client = TestClient(app)
    plan_id = "verify-history-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    source = zipfile.ZipFile(io.BytesIO(response.content))
    entries = {name: source.read(name) for name in source.namelist()}
    source.close()

    history = json.loads(entries["history/versions.json"])
    history[0]["manifest"]["site_id"] = "Tampered history value"
    entries["history/versions.json"] = (
        json.dumps(history, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    export_manifest = json.loads(entries["audit/export-manifest.json"])
    checksums = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in entries.items()
        if name not in {"audit/export-manifest.json", "SHA256SUMS.txt"}
    }
    export_manifest["checksums_sha256"] = checksums
    export_manifest["entry_count_excluding_export_manifest_and_checksums"] = len(checksums)
    entries["audit/export-manifest.json"] = (
        json.dumps(export_manifest, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    package_checksums = {
        **checksums,
        "audit/export-manifest.json": hashlib.sha256(
            entries["audit/export-manifest.json"]
        ).hexdigest(),
    }
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}{chr(10)}" for name, digest in sorted(package_checksums.items())
    ).encode("utf-8")
    tampered_path = tmp_path / "history-tampered-but-checksummed.zip"
    with zipfile.ZipFile(tampered_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)

    report = verify_monitoring_audit_export(tampered_path)
    assert report["package_checksums_verified"] is True
    assert report["plan_history_chain_verified"] is False
    assert report["status"] == "review_required"


def test_audit_export_omits_attachment_with_tampered_metadata(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "metadata-export.sqlite3"))
    evidence_root = tmp_path / "metadata-export-evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    client = TestClient(app)
    plan_id = "metadata-export-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    uploaded = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        files={"file": ("source.pdf", b"%PDF-1.7\nsource", "application/pdf")},
        data={
            "source_description": "Original register",
            "uploaded_by": "Officer",
            "expected_version": "1",
        },
    )
    assert uploaded.status_code == 201
    attachment_id = uploaded.json()["attachment_id"]
    with sqlite3.connect(evidence_root / "evidence.sqlite3") as connection:
        connection.execute(
            "UPDATE observation_evidence SET source_description = ? WHERE attachment_id = ?",
            ("Altered register description", attachment_id),
        )

    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        manifest = json.loads(archive.read("audit/attachment-manifest.json"))
        assert manifest[0]["metadata_integrity_status"] == "metadata_mismatch"
        assert manifest[0]["archive_status"] == "omitted_integrity_error"
        assert manifest[0]["archive_path"] is None
        report = json.loads(archive.read("audit/integrity-report.json"))
        assert report["attachment_integrity"]["metadata_mismatches"] == 1
        assert report["attachment_integrity"]["omitted_from_export"] == 1


def test_export_verifier_rejects_snapshot_id_mismatch_even_with_rebuilt_checksums(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "snapshot-verify.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "snapshot-verify-evidence"))
    client = TestClient(app)
    plan_id = "snapshot-verifier-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    source = zipfile.ZipFile(io.BytesIO(response.content))
    entries = {name: source.read(name) for name in source.namelist()}
    source.close()

    export_manifest = json.loads(entries["audit/export-manifest.json"])
    export_manifest["snapshot_id"] = "0" * 64
    entries["audit/export-manifest.json"] = (
        json.dumps(export_manifest, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    checksums = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in entries.items()
        if name not in {"audit/export-manifest.json", "SHA256SUMS.txt"}
    }
    package_checksums = {
        **checksums,
        "audit/export-manifest.json": hashlib.sha256(
            entries["audit/export-manifest.json"]
        ).hexdigest(),
    }
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}{chr(10)}" for name, digest in sorted(package_checksums.items())
    ).encode("utf-8")
    tampered_path = tmp_path / "snapshot-id-tampered.zip"
    with zipfile.ZipFile(tampered_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)

    with pytest.raises(MonitoringExportError, match="snapshot identity"):
        verify_monitoring_audit_export(tampered_path)


def test_audit_export_snapshot_verifies_captured_alert_review_dispositions(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "alert-snapshot.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "alert-snapshot-evidence"))
    client = TestClient(app)
    plan_id = "alert-snapshot-export-plan"
    created = client.post(
        "/api/v1/monitoring-plans",
        json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201
    record_monitoring_alert_review(
        "alert-snapshot-01",
        plan_id,
        "OUT-01",
        "action_required",
        "Reviewer A",
        "Follow-up is required.",
    )

    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    assert response.headers["x-monitoring-record-version"] == "1"
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        decisions = json.loads(archive.read("audit/reviewer-decisions.json"))
        export_manifest = json.loads(archive.read("audit/export-manifest.json"))
    assert len(decisions["latest_alert_review_dispositions"]) == 1
    assert decisions["latest_alert_review_dispositions"][0]["disposition"] == "action_required"
    assert export_manifest["snapshot_id"] == response.headers["x-monitoring-snapshot-id"]

    package_path = tmp_path / "alert-review-export.zip"
    package_path.write_bytes(response.content)
    verification = verify_monitoring_audit_export(package_path)
    assert verification["status"] == "verified"
    assert verification["snapshot_id"] == response.headers["x-monitoring-snapshot-id"]


def test_audit_export_uses_exact_bytes_captured_before_file_changes(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "captured-bytes.sqlite3"))
    evidence_root = tmp_path / "captured-bytes-evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    client = TestClient(app)
    plan_id = "captured-evidence-bytes-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    original_bytes = b"%PDF-1.7\noriginal evidence"
    upload = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        files={"file": ("register.pdf", original_bytes, "application/pdf")},
        data={
            "source_description": "Original register",
            "uploaded_by": "Officer",
            "expected_version": "1",
        },
    )
    assert upload.status_code == 201
    object_path = evidence_root / "objects" / upload.json()["sha256"][:2] / upload.json()["sha256"]
    original_builder = api_module.build_monitoring_audit_export
    mutation_results = []

    def mutate_after_capture(plan_id_arg, snapshot=None, evidence_snapshot=None):
        captured = evidence_snapshot["attachments"][0]["content_bytes"]
        mutation_results.append(captured)
        object_path.write_bytes(b"%PDF-1.7\nchanged after capture")
        return original_builder(
            plan_id_arg,
            snapshot=snapshot,
            evidence_snapshot=evidence_snapshot,
        )

    monkeypatch.setattr(api_module, "build_monitoring_audit_export", mutate_after_capture)
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    assert mutation_results == [original_bytes]
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        attachment_manifest = json.loads(archive.read("audit/attachment-manifest.json"))
        assert attachment_manifest[0]["metadata_event_count"] == 1
        assert len(attachment_manifest[0]["metadata_event_hashes"]) == 1
        archived_path = attachment_manifest[0]["archive_path"]
        assert archive.read(archived_path) == original_bytes
    package_path = tmp_path / "captured-bytes.zip"
    package_path.write_bytes(response.content)
    verified = verify_monitoring_audit_export(package_path)
    assert verified["status"] == "verified"
    assert verified["evidence_snapshot_id"] == response.headers["x-monitoring-evidence-snapshot-id"]


def test_new_attachment_changes_evidence_and_combined_report_snapshot_ids(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "evidence-identity.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence-identity-store"))
    client = TestClient(app)
    plan_id = "evidence-snapshot-identity-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    first = client.get(
        f"/api/v1/monitoring-plans/{plan_id}/report-consistency",
    ).json()
    upload = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        files={"file": ("register.pdf", b"%PDF-1.7\nregister", "application/pdf")},
        data={
            "source_description": "Original register",
            "uploaded_by": "Officer",
            "expected_version": "1",
        },
    )
    assert upload.status_code == 201
    second = client.get(
        f"/api/v1/monitoring-plans/{plan_id}/report-consistency",
    ).json()
    assert second["snapshot_id"] == first["snapshot_id"]
    assert second["evidence_snapshot_id"] != first["evidence_snapshot_id"]
    assert second["report_snapshot_id"] != first["report_snapshot_id"]


def test_export_verifier_rejects_evidence_inventory_tampering_after_package_rehash(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv(
        "HEATADAPT_MONITORING_DB", str(tmp_path / "evidence-inventory-verify.sqlite3")
    )
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence-inventory-verify-store"))
    client = TestClient(app)
    plan_id = "evidence-inventory-tamper-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    upload = client.post(
        f"/api/v1/monitoring-plans/{plan_id}/observations/OUT-01/2026-11-20/evidence",
        files={"file": ("register.pdf", b"%PDF-1.7\nregister", "application/pdf")},
        data={
            "source_description": "Original register",
            "uploaded_by": "Officer",
            "expected_version": "1",
        },
    )
    assert upload.status_code == 201
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    source = zipfile.ZipFile(io.BytesIO(response.content))
    entries = {name: source.read(name) for name in source.namelist()}
    source.close()

    attachment_manifest = json.loads(entries["audit/attachment-manifest.json"])
    attachment_manifest[0]["source_description"] = "Altered after capture"
    entries["audit/attachment-manifest.json"] = (
        json.dumps(attachment_manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    export_manifest = json.loads(entries["audit/export-manifest.json"])
    checksums = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in entries.items()
        if name not in {"audit/export-manifest.json", "SHA256SUMS.txt"}
    }
    export_manifest["checksums_sha256"] = checksums
    entries["audit/export-manifest.json"] = (
        json.dumps(export_manifest, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    package_checksums = {
        **checksums,
        "audit/export-manifest.json": hashlib.sha256(
            entries["audit/export-manifest.json"]
        ).hexdigest(),
    }
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}{chr(10)}" for name, digest in sorted(package_checksums.items())
    ).encode("utf-8")
    tampered_path = tmp_path / "evidence-inventory-tampered.zip"
    with zipfile.ZipFile(tampered_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)

    with pytest.raises(
        MonitoringExportError, match="evidence or combined report snapshot identity"
    ):
        verify_monitoring_audit_export(tampered_path)


def test_audit_export_captures_only_plan_import_batches_and_verifies_snapshot(
    tmp_path,
    monkeypatch,
) -> None:
    database = tmp_path / "import-batch-export.sqlite3"
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(database))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "import-batch-evidence"))
    client = TestClient(app)
    plan_id = "import-batch-snapshot-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )

    csv_content = (
        "plan_id,indicator_id,date,value,source_reference,verification_method,notes\n"
        f"{plan_id},OUT-01,2026-11-21,18,site-register:page-5,Field count,Imported row\n"
    ).encode()
    preview_response = client.post(
        "/api/v1/monitoring-imports/preview",
        files={"file": ("observations.csv", csv_content, "text/csv")},
    )
    assert preview_response.status_code == 200
    preview = preview_response.json()
    batch_id = preview["batch_id"]
    assert batch_id

    committed = client.post(
        f"/api/v1/monitoring-imports/{batch_id}/commit",
        json={
            "expected_version": 1,
            "selected_row_numbers": [2],
            "reviewer": "Reviewer",
            "approval_note": "Approved imported row.",
        },
    )
    assert committed.status_code == 200
    assert committed.json()["version"] == 2

    connection = sqlite3.connect(database)
    other_digest = "b" * 64
    other_preview = {
        "record_type": "monitoring_csv_import_preview",
        "status": "ready_for_review",
        "csv_sha256": other_digest,
        "plan_id": "unrelated-plan",
        "row_count": 1,
        "valid_row_count": 1,
        "rejected_row_count": 0,
        "rows": [],
    }
    connection.execute(
        """INSERT INTO monitoring_import_batches
        (batch_id, plan_id, csv_sha256, preview_json, status, created_at, expires_at)
        VALUES (?, ?, ?, ?, 'ready_for_review', ?, ?)""",
        (
            "batch-other-plan",
            "unrelated-plan",
            other_digest,
            json.dumps(other_preview),
            "2026-11-25T12:00:00+00:00",
            "2026-12-25T12:00:00+00:00",
        ),
    )
    connection.commit()
    connection.close()

    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    package_path = tmp_path / "import-batches.zip"
    package_path.write_bytes(response.content)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        batch_export = json.loads(archive.read("audit/import-batches.json"))
        export_manifest = json.loads(archive.read("audit/export-manifest.json"))
    assert [item["batch_id"] for item in batch_export["batches"]] == [batch_id]
    assert batch_export["batches"][0]["status"] == "committed"
    assert batch_export["batches"][0]["preview"]["commit_receipt"]["selected_row_numbers"] == [2]
    assert export_manifest["import_batch_count"] == 1
    assert export_manifest["schema_version"] == "1.2"
    verified = verify_monitoring_audit_export(package_path)
    assert verified["status"] == "verified"
    assert verified["import_batches_checked"] == 1

    with zipfile.ZipFile(package_path) as source:
        entries = {name: source.read(name) for name in source.namelist()}
    batch_export = json.loads(entries["audit/import-batches.json"])
    batch_export["batches"][0]["created_at"] = "2026-11-25T12:01:00+00:00"
    entries["audit/import-batches.json"] = (
        json.dumps(batch_export, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    export_manifest = json.loads(entries["audit/export-manifest.json"])
    checksums = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in entries.items()
        if name not in {"audit/export-manifest.json", "SHA256SUMS.txt"}
    }
    export_manifest["checksums_sha256"] = checksums
    entries["audit/export-manifest.json"] = (
        json.dumps(export_manifest, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    package_checksums = {
        **checksums,
        "audit/export-manifest.json": hashlib.sha256(
            entries["audit/export-manifest.json"]
        ).hexdigest(),
    }
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}{chr(10)}" for name, digest in sorted(package_checksums.items())
    ).encode("utf-8")
    tampered_path = tmp_path / "import-batch-tampered.zip"
    with zipfile.ZipFile(tampered_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)

    with pytest.raises(MonitoringExportError, match="snapshot identity"):
        verify_monitoring_audit_export(tampered_path)


def test_export_verifier_rejects_alert_review_tampering_after_package_rehash(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "alert-review-tamper.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "alert-review-tamper-evidence"))
    client = TestClient(app)
    plan_id = "alert-review-tamper-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    record_monitoring_alert_review(
        "alert-tamper-01",
        plan_id,
        "OUT-01",
        "reviewed",
        "Reviewer",
        "Checked source records.",
    )
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as source:
        entries = {name: source.read(name) for name in source.namelist()}

    decisions = json.loads(entries["audit/reviewer-decisions.json"])
    decisions["latest_alert_review_dispositions"][0]["notes"] = "Altered review note"
    entries["audit/reviewer-decisions.json"] = (
        json.dumps(decisions, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    export_manifest = json.loads(entries["audit/export-manifest.json"])
    checksums = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in entries.items()
        if name not in {"audit/export-manifest.json", "SHA256SUMS.txt"}
    }
    export_manifest["checksums_sha256"] = checksums
    entries["audit/export-manifest.json"] = (
        json.dumps(export_manifest, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    package_checksums = {
        **checksums,
        "audit/export-manifest.json": hashlib.sha256(
            entries["audit/export-manifest.json"]
        ).hexdigest(),
    }
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}{chr(10)}" for name, digest in sorted(package_checksums.items())
    ).encode("utf-8")
    tampered_path = tmp_path / "alert-review-tampered.zip"
    with zipfile.ZipFile(tampered_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)

    with pytest.raises(MonitoringExportError, match="snapshot identity"):
        verify_monitoring_audit_export(tampered_path)


def test_export_verifier_rejects_commit_receipt_not_linked_to_history_even_after_rehash(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "receipt-history.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "receipt-history-evidence"))
    client = TestClient(app)
    plan_id = "receipt-history-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    csv_content = (
        "plan_id,indicator_id,date,value,source_reference,verification_method\n"
        f"{plan_id},OUT-01,2026-11-21,18,site-register:page-5,Field count\n"
    )
    preview = client.post(
        "/api/v1/monitoring-imports/preview",
        files={"file": ("observations.csv", csv_content, "text/csv")},
    ).json()
    committed = client.post(
        f"/api/v1/monitoring-imports/{preview['batch_id']}/commit",
        json={
            "expected_version": 1,
            "selected_row_numbers": [2],
            "reviewer": "Reviewer",
            "approval_note": "Approved.",
        },
    )
    assert committed.status_code == 200
    exported = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert exported.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exported.content)) as source:
        entries = {name: source.read(name) for name in source.namelist()}

    batches = json.loads(entries["audit/import-batches.json"])
    batches["batches"][0]["preview"]["commit_receipt"]["committed_record_hash"] = "f" * 64
    entries["audit/import-batches.json"] = (
        json.dumps(batches, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    decisions = json.loads(entries["audit/reviewer-decisions.json"])
    export_manifest = json.loads(entries["audit/export-manifest.json"])
    history = json.loads(entries["history/versions.json"])
    current = json.loads(entries["monitoring/current-record.json"])
    snapshot_payload = {
        "plan_id": plan_id,
        "version": current["version"],
        "record_hash": current["record_hash"],
        "history_hashes": [event["event_hash"] for event in history],
        "alert_reviews": decisions["latest_alert_review_dispositions"],
        "import_batches": batches["batches"],
    }
    export_manifest["snapshot_id"] = hashlib.sha256(
        json.dumps(
            snapshot_payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    checksums = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in entries.items()
        if name not in {"audit/export-manifest.json", "SHA256SUMS.txt"}
    }
    export_manifest["checksums_sha256"] = checksums
    entries["audit/export-manifest.json"] = (
        json.dumps(export_manifest, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    package_checksums = {
        **checksums,
        "audit/export-manifest.json": hashlib.sha256(
            entries["audit/export-manifest.json"]
        ).hexdigest(),
    }
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}{chr(10)}" for name, digest in sorted(package_checksums.items())
    ).encode("utf-8")
    tampered_path = tmp_path / "receipt-history-tampered.zip"
    with zipfile.ZipFile(tampered_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)

    with pytest.raises(MonitoringExportError, match="does not match plan history"):
        verify_monitoring_audit_export(tampered_path)


def test_audit_export_preserves_expired_pending_import_state(tmp_path, monkeypatch) -> None:
    database = tmp_path / "expired-import-export.sqlite3"
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(database))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "expired-import-evidence"))
    client = TestClient(app)
    plan_id = "expired-export-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    preview = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "expired.csv",
                "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                f"{plan_id},OUT-01,2026-11-22,9,register,Count\n",
                "text/csv",
            )
        },
    ).json()
    batch_id = preview["batch_id"]
    connection = sqlite3.connect(database)
    connection.execute(
        "UPDATE monitoring_import_batches SET expires_at = ? WHERE batch_id = ?",
        ("2020-01-01T00:00:00+00:00", batch_id),
    )
    connection.commit()
    connection.close()

    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    package_path = tmp_path / "expired-import-export.zip"
    package_path.write_bytes(response.content)
    with zipfile.ZipFile(package_path) as archive:
        batch_export = json.loads(archive.read("audit/import-batches.json"))
    assert batch_export["batches"][0]["status"] == "expired"
    assert batch_export["batches"][0]["expires_at"] == "2020-01-01T00:00:00+00:00"
    verified = verify_monitoring_audit_export(package_path)
    assert verified["import_batches_checked"] == 1


def test_audit_export_preserves_cancelled_import_reason_and_verifies(tmp_path, monkeypatch) -> None:
    database = tmp_path / "cancelled-import-export.sqlite3"
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(database))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "cancelled-import-evidence"))
    client = TestClient(app)
    plan_id = "cancelled-export-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    preview_response = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "cancelled.csv",
                (
                    "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                    f"{plan_id},OUT-01,2026-11-22,11,register,Field count\n"
                ).encode(),
                "text/csv",
            )
        },
    )
    assert preview_response.status_code == 200
    batch_id = preview_response.json()["batch_id"]
    cancelled = client.post(
        f"/api/v1/monitoring-imports/{batch_id}/cancel",
        json={"reviewer": "Supervisor", "reason": "Duplicate source upload."},
    )
    assert cancelled.status_code == 200

    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    package_path = tmp_path / "cancelled-import.zip"
    package_path.write_bytes(response.content)
    with zipfile.ZipFile(package_path) as archive:
        batch_export = json.loads(archive.read("audit/import-batches.json"))
    batch = batch_export["batches"][0]
    assert batch["status"] == "cancelled"
    assert batch["cancelled_by"] == "Supervisor"
    assert batch["cancellation_reason"] == "Duplicate source upload."
    verified = verify_monitoring_audit_export(package_path)
    assert verified["status"] == "verified"
    assert verified["import_batches_checked"] == 1


def test_audit_export_marks_pending_preview_superseded_after_plan_revision(
    tmp_path, monkeypatch
) -> None:
    database = tmp_path / "superseded-import-export.sqlite3"
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(database))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "superseded-import-evidence"))
    client = TestClient(app)
    plan_id = "superseded-export-plan"
    created = client.post(
        "/api/v1/monitoring-plans",
        json={"manifest": _manifest(plan_id)},
    )
    assert created.status_code == 201
    preview_response = client.post(
        "/api/v1/monitoring-imports/preview",
        files={
            "file": (
                "stale.csv",
                (
                    "plan_id,indicator_id,date,value,source_reference,verification_method\n"
                    f"{plan_id},OUT-01,2026-11-22,13,register,Field count\n"
                ).encode(),
                "text/csv",
            )
        },
    )
    assert preview_response.status_code == 200
    batch_id = preview_response.json()["batch_id"]
    current = client.get(f"/api/v1/monitoring-plans/{plan_id}").json()
    changed = current["manifest"]
    changed["indicators"][0]["target"]["rationale"] = "Revised after CSV preview"
    updated = client.put(
        f"/api/v1/monitoring-plans/{plan_id}",
        json={"manifest": changed, "expected_version": 1},
    )
    assert updated.status_code == 200
    assert client.get(f"/api/v1/monitoring-imports/{batch_id}").json()["status"] == "superseded"

    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    package_path = tmp_path / "superseded-import.zip"
    package_path.write_bytes(response.content)
    with zipfile.ZipFile(package_path) as archive:
        batches = json.loads(archive.read("audit/import-batches.json"))["batches"]
    assert batches[0]["status"] == "superseded"
    verified = verify_monitoring_audit_export(package_path)
    assert verified["status"] == "verified"


def _exported_correction_history(review_reviewer: str) -> tuple[list[dict], dict, dict]:
    from heatadapt.monitoring_store import _canonical, _hash_event

    plan_id = "export-correction-semantics"
    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    original = {
        "date": "2026-11-20",
        "value": 12.0,
        "source_reference": "source-a",
        "verification_method": "manual",
        "verification_status": "recorded_unverified",
        "reviewed_attachments": [],
    }
    correction = {
        "previous_value": 12.0,
        "corrected_value": 13.0,
        "previous_source_reference": "source-a",
        "corrected_source_reference": "source-b",
        "previous_verification_method": "manual",
        "corrected_method": "calibrated",
        "corrected_by": "Correction Reviewer",
        "corrected_at": "2026-11-24T10:00:00+00:00",
        "reason": "Corrected transcription",
        "previous_verification_status": "recorded_unverified",
        "review_checklist": checklist,
        "previous_reviewed_attachments": [],
    }
    corrected = {
        **original,
        "value": 13.0,
        "source_reference": "source-b",
        "verification_method": "calibrated",
        "reviewed_by": "Correction Reviewer",
        "reviewed_at": correction["corrected_at"],
        "review_notes": "Corrected; new evidence requires independent review. Corrected transcription.",
        "review_checklist": checklist,
        "correction_history": [correction],
    }
    reviewed = {
        **corrected,
        "verification_status": "verified",
        "reviewed_by": review_reviewer,
        "reviewed_at": "2026-11-24T11:00:00+00:00",
        "review_notes": "Independent review of corrected source.",
        "review_checklist": checklist,
    }
    manifests = [
        {"plan_id": plan_id, "indicators": [{"indicator_id": "heat", "observations": [item]}]}
        for item in (original, corrected, reviewed)
    ]
    events = []
    previous_hash = ""
    for version, manifest in enumerate(manifests, start=1):
        recorded_at = f"2026-11-24T{8 + version:02d}:00:00+00:00"
        manifest_json = _canonical(manifest)
        assessment_json = _canonical({})
        event_hash = _hash_event(
            plan_id,
            version,
            "created" if version == 1 else "updated",
            manifest_json,
            assessment_json,
            previous_hash,
            recorded_at,
        )
        events.append(
            {
                "version": version,
                "action": "created" if version == 1 else "updated",
                "manifest": manifest,
                "assessment": {},
                "previous_hash": previous_hash,
                "event_hash": event_hash,
                "recorded_at": recorded_at,
            }
        )
        previous_hash = event_hash
    current_record = {
        "version": 3,
        "record_hash": previous_hash,
        "assessment": {},
    }
    return events, current_record, manifests[-1]


def test_audit_export_history_verifies_correction_and_independent_review_semantics() -> None:
    from heatadapt.monitoring_export import _verify_exported_history

    events, record, manifest = _exported_correction_history("Independent Reviewer")
    assert _verify_exported_history(
        "export-correction-semantics",
        events,
        record,
        manifest,
    )


def test_audit_export_history_rejects_correction_author_reapproving_own_correction() -> None:
    from heatadapt.monitoring_export import _verify_exported_history

    events, record, manifest = _exported_correction_history("Correction Reviewer")
    assert not _verify_exported_history(
        "export-correction-semantics",
        events,
        record,
        manifest,
    )


def test_export_assessment_inventory_matches_manifest() -> None:
    from heatadapt.monitoring_export import _assert_export_assessment_matches_manifest

    manifest = {
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "indicator_type": "output",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "value": 14,
                        "verification_status": "recorded_unverified",
                        "source_reference": "register:4",
                        "verification_method": "Count",
                    }
                ],
            }
        ],
    }
    assessment = {
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "value": 14,
                        "verification_status": "recorded_unverified",
                        "source_reference": "register:4",
                        "verification_method": "Count",
                    }
                ],
            }
        ],
        "summary": {
            "indicator_count": 1,
            "output_indicator_count": 1,
            "outcome_indicator_count": 0,
            "verified_observation_count": 0,
            "rejected_observation_count": 0,
        },
    }
    assert _assert_export_assessment_matches_manifest(manifest, assessment) == {
        "verified": 0,
        "recorded_unverified": 1,
        "rejected": 0,
    }


def test_export_assessment_inventory_rejects_review_status_mismatch() -> None:
    from heatadapt.monitoring_export import (
        MonitoringExportError,
        _assert_export_assessment_matches_manifest,
    )

    manifest = {
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "indicator_type": "output",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "value": 14,
                        "verification_status": "recorded_unverified",
                        "source_reference": "register:4",
                        "verification_method": "Count",
                    }
                ],
            }
        ],
    }
    assessment = {
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "value": 14,
                        "verification_status": "verified",
                        "source_reference": "register:4",
                        "verification_method": "Count",
                    }
                ],
            }
        ],
        "summary": {
            "indicator_count": 1,
            "output_indicator_count": 1,
            "outcome_indicator_count": 0,
            "verified_observation_count": 1,
            "rejected_observation_count": 0,
        },
    }
    with pytest.raises(MonitoringExportError, match="differs in verification_status"):
        _assert_export_assessment_matches_manifest(manifest, assessment)


def test_export_verifier_reconciles_reviewed_attachments_in_history() -> None:
    from heatadapt.monitoring_export import _assert_export_attachment_references

    attachment = {
        "attachment_id": "att-001",
        "plan_id": "plan-a",
        "indicator_id": "OUT-01",
        "observation_date": "2026-11-20",
        "filename": "register.pdf",
        "media_type": "application/pdf",
        "sha256": "a" * 64,
        "integrity_status": "intact",
        "metadata_integrity_status": "intact",
        "archive_status": "included_checksum_verified",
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
                                "reviewed_attachments": [
                                    {
                                        "attachment_id": "att-001",
                                        "filename": "register.pdf",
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
    assert _assert_export_attachment_references(history, [attachment]) == 1


def test_export_verifier_rejects_reviewed_attachment_metadata_mismatch() -> None:
    from heatadapt.monitoring_export import (
        MonitoringExportError,
        _assert_export_attachment_references,
    )

    attachment = {
        "attachment_id": "att-001",
        "plan_id": "plan-a",
        "indicator_id": "OUT-01",
        "observation_date": "2026-11-20",
        "filename": "register.pdf",
        "media_type": "application/pdf",
        "sha256": "b" * 64,
        "integrity_status": "intact",
        "metadata_integrity_status": "intact",
        "archive_status": "included_checksum_verified",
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
                                "reviewed_attachments": [
                                    {
                                        "attachment_id": "att-001",
                                        "filename": "register.pdf",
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
    with pytest.raises(MonitoringExportError, match="mismatched sha256"):
        _assert_export_attachment_references(history, [attachment])


def test_export_verifier_rejects_integrity_report_drift_after_package_rehash(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "integrity-report.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "integrity-report-evidence"))
    client = TestClient(app)
    plan_id = "integrity-report-reconciliation-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}

    integrity = json.loads(entries["audit/integrity-report.json"])
    integrity["observation_coverage"]["observations"] += 1
    entries["audit/integrity-report.json"] = (
        json.dumps(integrity, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")

    export_manifest = json.loads(entries["audit/export-manifest.json"])
    checksums = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in entries.items()
        if name not in {"audit/export-manifest.json", "SHA256SUMS.txt"}
    }
    export_manifest["checksums_sha256"] = checksums
    export_manifest["entry_count_excluding_export_manifest_and_checksums"] = len(checksums)
    entries["audit/export-manifest.json"] = (
        json.dumps(export_manifest, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    package_checksums = {
        **checksums,
        "audit/export-manifest.json": hashlib.sha256(
            entries["audit/export-manifest.json"]
        ).hexdigest(),
    }
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}{chr(10)}" for name, digest in sorted(package_checksums.items())
    ).encode("utf-8")

    tampered_path = tmp_path / "rehash-integrity-report.zip"
    with zipfile.ZipFile(tampered_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)

    with pytest.raises(MonitoringExportError, match="observation coverage"):
        verify_monitoring_audit_export(tampered_path)


def test_export_verifier_rejects_timezone_naive_alert_review_after_rehash(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "naive-review.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "naive-review-evidence"))
    client = TestClient(app)
    plan_id = "naive-review-export-plan"
    assert (
        client.post(
            "/api/v1/monitoring-plans",
            json={"manifest": _manifest(plan_id)},
        ).status_code
        == 201
    )
    record_monitoring_alert_review(
        "naive-alert",
        plan_id,
        "OUT-01",
        "reviewed",
        "Reviewer",
        "Reviewed source evidence.",
    )
    response = client.get(f"/api/v1/monitoring-plans/{plan_id}/audit-export")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as source:
        entries = {name: source.read(name) for name in source.namelist()}

    decisions = json.loads(entries["audit/reviewer-decisions.json"])
    decisions["latest_alert_review_dispositions"][0]["reviewed_at"] = "2026-11-25T10:00:00"
    entries["audit/reviewer-decisions.json"] = (
        json.dumps(decisions, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    export_manifest = json.loads(entries["audit/export-manifest.json"])
    package_checksums = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in entries.items()
        if name not in {"audit/export-manifest.json", "SHA256SUMS.txt"}
    }
    export_manifest["checksums_sha256"] = package_checksums
    entries["audit/export-manifest.json"] = (
        json.dumps(export_manifest, sort_keys=True, indent=2, ensure_ascii=False) + chr(10)
    ).encode("utf-8")
    complete_checksums = {
        **package_checksums,
        "audit/export-manifest.json": hashlib.sha256(
            entries["audit/export-manifest.json"]
        ).hexdigest(),
    }
    entries["SHA256SUMS.txt"] = "".join(
        f"{digest}  {name}{chr(10)}" for name, digest in sorted(complete_checksums.items())
    ).encode("utf-8")
    tampered_path = tmp_path / "naive-review-tampered.zip"
    with zipfile.ZipFile(tampered_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)

    with pytest.raises(MonitoringExportError, match="must include a timezone"):
        verify_monitoring_audit_export(tampered_path)
