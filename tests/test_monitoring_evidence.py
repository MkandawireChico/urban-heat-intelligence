from __future__ import annotations

import hashlib
import sqlite3

import pytest

from heatadapt import monitoring_evidence as evidence_module
from heatadapt.monitoring_evidence import (
    MonitoringEvidenceError,
    build_evidence_integrity_report,
    list_observation_attachments,
    read_observation_attachment,
    register_observation_attachment,
    verify_observation_evidence_history,
)
from heatadapt.monitoring_store import create_monitoring_record


def _plan() -> dict:
    return {
        "schema_version": "1.0",
        "plan_id": "evidence-plan",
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
                    }
                ],
            }
        ],
    }


@pytest.fixture()
def evidence_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence"))
    create_monitoring_record(_plan())


def test_registers_content_addressed_evidence_for_observation(evidence_environment):
    content = b"%PDF-1.7\nfield evidence"
    item = register_observation_attachment(
        "evidence-plan",
        "OUT-01",
        "2026-05-01",
        "field-record.pdf",
        "application/pdf",
        content,
        "Signed site register extract",
        "Reviewer A",
        expected_version=1,
    )
    assert item["sha256"] == hashlib.sha256(content).hexdigest()
    assert item["evidence_status"] == "attached_not_independently_verified"
    assert verify_observation_evidence_history(item["attachment_id"]) is True
    listed = list_observation_attachments("evidence-plan", "OUT-01", "2026-05-01")
    assert len(listed) == 1
    assert listed[0]["attachment_id"] == item["attachment_id"]
    assert listed[0]["metadata_integrity_status"] == "intact"
    metadata, downloaded = read_observation_attachment(item["attachment_id"])
    assert downloaded == content
    assert metadata["sha256"] == item["sha256"]


def test_rejects_attachment_for_unknown_observation(evidence_environment):
    with pytest.raises(MonitoringEvidenceError, match="Observation reference not found"):
        register_observation_attachment(
            "evidence-plan",
            "OUT-01",
            "2026-05-02",
            "field.pdf",
            "application/pdf",
            b"%PDF-1.7\nsource",
            "Source record",
            "Reviewer A",
            expected_version=1,
        )


def test_rejects_mime_mismatch_and_oversized_attachment(evidence_environment):
    with pytest.raises(MonitoringEvidenceError, match="content does not match"):
        register_observation_attachment(
            "evidence-plan",
            "OUT-01",
            "2026-05-01",
            "field.pdf",
            "application/pdf",
            b"not a pdf",
            "Source record",
            "Reviewer A",
            expected_version=1,
        )
    with pytest.raises(MonitoringEvidenceError, match="between 1 byte and 10 MiB"):
        register_observation_attachment(
            "evidence-plan",
            "OUT-01",
            "2026-05-01",
            "field.pdf",
            "application/pdf",
            b"",
            "Source record",
            "Reviewer A",
            expected_version=1,
        )


def test_rejects_missing_provenance_metadata(evidence_environment):
    with pytest.raises(MonitoringEvidenceError, match="Source description is required"):
        register_observation_attachment(
            "evidence-plan",
            "OUT-01",
            "2026-05-01",
            "field.pdf",
            "application/pdf",
            b"%PDF-1.7\nsource",
            " ",
            "Reviewer A",
            expected_version=1,
        )


def test_detects_tampered_stored_attachment(evidence_environment, tmp_path, monkeypatch):
    item = register_observation_attachment(
        "evidence-plan",
        "OUT-01",
        "2026-05-01",
        "field.pdf",
        "application/pdf",
        b"%PDF-1.7\noriginal",
        "Source record",
        "Reviewer A",
        expected_version=1,
    )
    path = tmp_path / "evidence" / "objects" / item["sha256"][:2] / item["sha256"]
    path.write_bytes(b"%PDF-1.7\ntampered")
    with pytest.raises(MonitoringEvidenceError, match="checksum verification failed"):
        read_observation_attachment(item["attachment_id"])


def test_detects_tampered_attachment_metadata(evidence_environment, tmp_path, monkeypatch):
    item = register_observation_attachment(
        "evidence-plan",
        "OUT-01",
        "2026-05-01",
        "field.pdf",
        "application/pdf",
        b"%PDF-1.7\\nsource",
        "Original source description",
        "Reviewer A",
        expected_version=1,
    )
    database = tmp_path / "evidence" / "evidence.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE observation_evidence SET source_description = ? WHERE attachment_id = ?",
            ("Tampered description", item["attachment_id"]),
        )
    assert verify_observation_evidence_history(item["attachment_id"]) is False
    with pytest.raises(MonitoringEvidenceError, match="metadata history failed integrity"):
        read_observation_attachment(item["attachment_id"])
    report = build_evidence_integrity_report()
    assert report["attachment_integrity"]["metadata_mismatches"] == 1
    assert report["attachments"][0]["metadata_integrity_status"] == "metadata_mismatch"


def test_evidence_metadata_event_log_is_append_only(evidence_environment, tmp_path):
    item = register_observation_attachment(
        "evidence-plan",
        "OUT-01",
        "2026-05-01",
        "field.pdf",
        "application/pdf",
        b"%PDF-1.7\\nsource",
        "Source description",
        "Reviewer A",
        expected_version=1,
    )
    database = tmp_path / "evidence" / "evidence.sqlite3"
    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE observation_evidence_events SET metadata_json = '{}' WHERE attachment_id = ?",
                (item["attachment_id"],),
            )
    assert verify_observation_evidence_history(item["attachment_id"]) is True


def test_registration_rolls_back_if_plan_changes_during_upload(
    evidence_environment,
    tmp_path,
    monkeypatch,
):
    original_lookup = evidence_module.get_monitoring_record
    calls = 0

    def changing_lookup(plan_id: str):
        nonlocal calls
        calls += 1
        record = original_lookup(plan_id)
        if calls >= 2 and record is not None:
            return {**record, "version": record["version"] + 1}
        return record

    monkeypatch.setattr(evidence_module, "get_monitoring_record", changing_lookup)
    with pytest.raises(MonitoringEvidenceError, match="changed during attachment registration"):
        register_observation_attachment(
            "evidence-plan",
            "OUT-01",
            "2026-05-01",
            "field.pdf",
            "application/pdf",
            b"%PDF-1.7\\nsource",
            "Source record",
            "Reviewer A",
            expected_version=1,
        )

    database = tmp_path / "evidence" / "evidence.sqlite3"
    with sqlite3.connect(database) as connection:
        count = connection.execute("SELECT COUNT(*) FROM observation_evidence").fetchone()[0]
    assert count == 0


def test_registration_rechecks_plan_before_commit(
    evidence_environment,
    tmp_path,
    monkeypatch,
):
    original_lookup = evidence_module.get_monitoring_record
    calls = 0

    def changing_lookup(plan_id: str):
        nonlocal calls
        calls += 1
        record = original_lookup(plan_id)
        if calls >= 3 and record is not None:
            return {**record, "record_hash": "f" * 64}
        return record

    monkeypatch.setattr(evidence_module, "get_monitoring_record", changing_lookup)
    with pytest.raises(MonitoringEvidenceError, match="changed while attachment registration"):
        register_observation_attachment(
            "evidence-plan",
            "OUT-01",
            "2026-05-01",
            "field.pdf",
            "application/pdf",
            b"%PDF-1.7\\nsource",
            "Source record",
            "Reviewer A",
            expected_version=1,
        )

    database = tmp_path / "evidence" / "evidence.sqlite3"
    with sqlite3.connect(database) as connection:
        count = connection.execute("SELECT COUNT(*) FROM observation_evidence").fetchone()[0]
    assert count == 0


def test_evidence_backup_holds_metadata_writer_lock_across_object_copy(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence_root, _database = evidence_module._paths()
    (evidence_root / "objects").mkdir(exist_ok=True)
    (evidence_root / "objects" / "ab").mkdir(exist_ok=True)
    destination = tmp_path / "evidence-backup"
    original_copytree = evidence_module.shutil.copytree
    lock_observations: list[bool] = []

    def inspect_writer_lock(source, target, *args, **kwargs):
        writer = sqlite3.connect(evidence_root / "evidence.sqlite3", timeout=0.0)
        try:
            try:
                writer.execute("DELETE FROM observation_evidence")
                writer.commit()
                lock_observations.append(False)
            except sqlite3.OperationalError as error:
                if "locked" not in str(error).lower():
                    raise
                lock_observations.append(True)
        finally:
            writer.close()
        return original_copytree(source, target, *args, **kwargs)

    monkeypatch.setattr(evidence_module.shutil, "copytree", inspect_writer_lock)
    created = evidence_module.create_evidence_backup(destination)

    assert created["status"] == "backup_created"
    assert lock_observations and all(lock_observations)
    assert evidence_module.verify_evidence_backup(destination)["status"] == "verified"
