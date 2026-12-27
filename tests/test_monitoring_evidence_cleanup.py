from __future__ import annotations

from datetime import UTC, datetime, timedelta

from heatadapt.monitoring_evidence import inspect_and_cleanup_evidence_storage


def test_evidence_storage_cleanup_is_dry_run_by_default(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(root))
    orphan = root / "objects" / "ab" / ("ab" * 32)
    orphan.parent.mkdir(parents=True)
    orphan.write_bytes(b"orphaned-content")
    stale_temp = root / "objects" / "cd" / ("." + ("cd" * 32) + "." + ("ab" * 16) + ".tmp")
    stale_temp.parent.mkdir(parents=True)
    stale_temp.write_bytes(b"partial")
    unrelated_temp = root / "objects" / "cd" / ".operator-notes.tmp"
    unrelated_temp.write_bytes(b"keep this file")
    old = (datetime.now(UTC) - timedelta(hours=30)).timestamp()
    import os

    os.utime(orphan, (old, old))
    os.utime(stale_temp, (old, old))

    report = inspect_and_cleanup_evidence_storage()
    assert report["mode"] == "dry_run"
    assert report["candidate_count"] == 2
    assert report["removed_count"] == 0
    assert orphan.exists() and stale_temp.exists()
    assert unrelated_temp.exists()
    assert all(
        item["storage_path"] != "objects/cd/.operator-notes.tmp" for item in report["candidates"]
    )


def test_evidence_storage_cleanup_apply_removes_only_old_orphans(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(root))
    orphan = root / "objects" / "ab" / ("ab" * 32)
    orphan.parent.mkdir(parents=True)
    orphan.write_bytes(b"orphaned-content")
    recent = root / "objects" / "cd" / ("cd" * 32)
    recent.parent.mkdir(parents=True)
    recent.write_bytes(b"recent-object")
    old = (datetime.now(UTC) - timedelta(hours=30)).timestamp()
    import os

    os.utime(orphan, (old, old))

    report = inspect_and_cleanup_evidence_storage(apply=True)
    assert report["mode"] == "applied"
    assert report["removed_count"] == 1
    assert not orphan.exists()
    assert recent.exists()


def test_evidence_storage_cleanup_rejects_unsafe_age(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "evidence"))
    import pytest

    from heatadapt.monitoring_evidence import MonitoringEvidenceError

    with pytest.raises(MonitoringEvidenceError, match="between 24 and 8,760"):
        inspect_and_cleanup_evidence_storage(minimum_age_hours=1, apply=True)


def test_cleanup_never_removes_database_referenced_storage_key(tmp_path, monkeypatch):
    import os
    from datetime import UTC, datetime, timedelta

    from heatadapt.monitoring_evidence import _connect

    root = tmp_path / "evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(root))
    storage_key = "ef/" + ("ef" * 32)
    obj = root / "objects" / storage_key
    obj.parent.mkdir(parents=True)
    obj.write_bytes(b"registered")
    connection = _connect()
    try:
        connection.execute(
            """INSERT INTO observation_evidence
            (attachment_id, plan_id, indicator_id, observation_date, filename,
             media_type, byte_size, sha256, source_description, uploaded_by,
             recorded_at, storage_key)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "attachment-1",
                "plan-1",
                "indicator-1",
                "2026-05-01",
                "source.pdf",
                "application/pdf",
                10,
                "ef" * 32,
                "Source",
                "Officer",
                "2026-05-01T00:00:00+00:00",
                storage_key,
            ),
        )
        connection.commit()
    finally:
        connection.close()
    old = (datetime.now(UTC) - timedelta(hours=30)).timestamp()
    os.utime(obj, (old, old))
    report = inspect_and_cleanup_evidence_storage(apply=True)
    assert report["candidate_count"] == 0
    assert obj.exists()


def test_evidence_backup_creation_and_verification(tmp_path, monkeypatch):
    import sqlite3

    from heatadapt.monitoring_evidence import create_evidence_backup, verify_evidence_backup

    root = tmp_path / "live-evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(root))
    objects = root / "objects" / "aa"
    objects.mkdir(parents=True)
    (objects / ("aa" * 32)).write_bytes(b"evidence-object")
    connection = sqlite3.connect(root / "evidence.sqlite3")
    connection.execute("CREATE TABLE backup_fixture (value TEXT)")
    connection.execute("INSERT INTO backup_fixture VALUES ('present')")
    connection.commit()
    connection.close()

    result = create_evidence_backup(tmp_path / "backup")
    assert result["status"] == "backup_created"
    verified = verify_evidence_backup(tmp_path / "backup")
    assert verified["status"] == "verified"
    assert verified["sqlite_integrity_check"] == "ok"


def test_backup_verification_rejects_manifest_paths_outside_store(tmp_path, monkeypatch):
    import json

    import pytest

    from heatadapt.monitoring_evidence import (
        MonitoringEvidenceError,
        create_evidence_backup,
        verify_evidence_backup,
    )

    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "live-evidence"))
    create_evidence_backup(tmp_path / "backup")
    manifest_path = tmp_path / "backup" / "BACKUP-MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"].append(
        {
            "path": "operator-notes.txt",
            "sha256": "0" * 64,
            "byte_size": 0,
        }
    )
    manifest["file_count"] = len(manifest["files"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(MonitoringEvidenceError, match="unsafe or invalid path"):
        verify_evidence_backup(tmp_path / "backup")


def test_backup_verification_requires_database_in_manifest(tmp_path, monkeypatch):
    import json

    from heatadapt.monitoring_evidence import create_evidence_backup, verify_evidence_backup

    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "live-evidence"))
    create_evidence_backup(tmp_path / "backup")
    manifest_path = tmp_path / "backup" / "BACKUP-MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"] = [item for item in manifest["files"] if item["path"] != "evidence.sqlite3"]
    manifest["file_count"] = len(manifest["files"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    report = verify_evidence_backup(tmp_path / "backup")
    assert report["status"] == "hold"
    assert "evidence.sqlite3" in report["missing_files"]


def test_evidence_backup_verification_detects_tampering_and_missing_files(
    tmp_path,
    monkeypatch,
):
    from heatadapt.monitoring_evidence import create_evidence_backup, verify_evidence_backup

    root = tmp_path / "live-evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(root))
    objects = root / "objects" / "bb"
    objects.mkdir(parents=True)
    source = objects / ("bb" * 32)
    source.write_bytes(b"original")
    create_evidence_backup(tmp_path / "backup")
    backup_object = tmp_path / "backup" / "objects" / "bb" / ("bb" * 32)
    backup_object.write_bytes(b"tampered")
    report = verify_evidence_backup(tmp_path / "backup")
    assert report["status"] == "hold"
    assert report["checksum_or_size_mismatches"][0]["path"] == "objects/bb/" + ("bb" * 32)
    backup_object.unlink()
    report = verify_evidence_backup(tmp_path / "backup")
    assert report["missing_files"] == ["objects/bb/" + ("bb" * 32)]


def test_evidence_backup_restores_to_isolated_staging_directory(tmp_path, monkeypatch):
    from heatadapt.monitoring_evidence import (
        create_evidence_backup,
        restore_evidence_backup_to_staging,
    )

    root = tmp_path / "live-evidence"
    monitoring_db = tmp_path / "monitoring.sqlite3"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(root))
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(monitoring_db))
    manifest = {
        "schema_version": "1.0",
        "plan_id": "restore-plan",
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
                "name": "Trees",
                "unit": "count",
                "measurement_method": "Count",
                "data_source": "Register",
                "collection_frequency": "Monthly",
                "responsible_party": "Team",
                "target_direction": "higher",
                "baseline": {
                    "status": "unavailable",
                    "date": None,
                    "value": None,
                    "source_reference": None,
                },
                "target": {"date": "2027-01-01", "value": 10, "rationale": "Plan"},
                "observations": [
                    {
                        "date": "2026-05-01",
                        "value": 1,
                        "verification_status": "recorded_unverified",
                        "source_reference": "register",
                        "verification_method": "Count",
                    }
                ],
            }
        ],
    }
    from heatadapt.monitoring_store import create_monitoring_record

    create_monitoring_record(manifest)
    from heatadapt.monitoring_evidence import register_observation_attachment

    register_observation_attachment(
        "restore-plan",
        "OUT-01",
        "2026-05-01",
        "source.pdf",
        "application/pdf",
        b"%PDF-1.7\\nsource",
        "Source",
        "Officer",
        expected_version=1,
    )
    create_evidence_backup(tmp_path / "backup")
    restored = restore_evidence_backup_to_staging(
        tmp_path / "backup",
        tmp_path / "restored-evidence",
        monitoring_db,
    )
    assert restored["status"] == "staged_restore_verified"
    assert restored["attachment_objects_checked"] == 1
    assert restored["recovery_summary"]["monitoring_link_status"] == "consistent"
    assert len(restored["recovery_summary"]["monitoring_snapshot_sha256"]) == 64
    assert restored["activation_performed"] is False
    assert (tmp_path / "restored-evidence" / "evidence.sqlite3").is_file()


def test_restore_refuses_corrupt_backup_and_existing_destination(tmp_path, monkeypatch):
    import pytest

    from heatadapt.monitoring_evidence import (
        MonitoringEvidenceError,
        create_evidence_backup,
        restore_evidence_backup_to_staging,
    )

    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "live-evidence"))
    create_evidence_backup(tmp_path / "backup")
    with pytest.raises(MonitoringEvidenceError, match="already exists"):
        restore_evidence_backup_to_staging(tmp_path / "backup", tmp_path / "backup")
    manifest = tmp_path / "backup" / "BACKUP-MANIFEST.json"
    manifest.write_text("{}", encoding="utf-8")
    with pytest.raises(MonitoringEvidenceError, match="verification failed"):
        restore_evidence_backup_to_staging(tmp_path / "backup", tmp_path / "restore")
    assert not (tmp_path / "restore").exists()


def test_restore_rejects_metadata_event_chain_tampering(tmp_path, monkeypatch):
    import sqlite3

    import pytest

    from heatadapt.monitoring_evidence import (
        MonitoringEvidenceError,
        create_evidence_backup,
        register_observation_attachment,
        restore_evidence_backup_to_staging,
    )
    from heatadapt.monitoring_store import create_monitoring_record

    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    root = tmp_path / "live-evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(root))
    manifest = {
        "schema_version": "1.0",
        "plan_id": "tampered-chain-plan",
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
                "name": "Trees",
                "unit": "count",
                "measurement_method": "Count",
                "data_source": "Register",
                "collection_frequency": "Monthly",
                "responsible_party": "Team",
                "target_direction": "higher",
                "baseline": {
                    "status": "unavailable",
                    "date": None,
                    "value": None,
                    "source_reference": None,
                },
                "target": {"date": "2027-01-01", "value": 10, "rationale": "Plan"},
                "observations": [
                    {
                        "date": "2026-05-01",
                        "value": 1,
                        "verification_status": "recorded_unverified",
                        "source_reference": "register",
                        "verification_method": "Count",
                    }
                ],
            }
        ],
    }
    create_monitoring_record(manifest)
    register_observation_attachment(
        "tampered-chain-plan",
        "OUT-01",
        "2026-05-01",
        "source.pdf",
        "application/pdf",
        b"%PDF-1.7\\nsource",
        "Source",
        "Officer",
        expected_version=1,
    )
    database = root / "evidence.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("DROP TRIGGER observation_evidence_events_no_update")
    connection.execute(
        "UPDATE observation_evidence_events SET metadata_json = ?",
        ('{"attachment_id":"forged"}',),
    )
    connection.commit()
    connection.close()
    create_evidence_backup(tmp_path / "backup")
    with pytest.raises(MonitoringEvidenceError, match="metadata history failed"):
        restore_evidence_backup_to_staging(
            tmp_path / "backup",
            tmp_path / "restored-evidence",
        )
    assert not (tmp_path / "restored-evidence").exists()


def test_backup_recovery_assessment_checks_objects_and_metadata_chains(tmp_path, monkeypatch):
    from heatadapt.monitoring_evidence import (
        assess_evidence_backup_recovery,
        create_evidence_backup,
        register_observation_attachment,
    )
    from heatadapt.monitoring_store import create_monitoring_record

    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "monitoring.sqlite3"))
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "live-evidence"))
    manifest = {
        "schema_version": "1.0",
        "plan_id": "recovery-assessment-plan",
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
                "name": "Trees",
                "unit": "count",
                "measurement_method": "Count",
                "data_source": "Register",
                "collection_frequency": "Monthly",
                "responsible_party": "Team",
                "target_direction": "higher",
                "baseline": {
                    "status": "unavailable",
                    "date": None,
                    "value": None,
                    "source_reference": None,
                },
                "target": {"date": "2027-01-01", "value": 10, "rationale": "Plan"},
                "observations": [
                    {
                        "date": "2026-05-01",
                        "value": 1,
                        "verification_status": "recorded_unverified",
                        "source_reference": "register",
                        "verification_method": "Count",
                    }
                ],
            }
        ],
    }
    create_monitoring_record(manifest)
    register_observation_attachment(
        "recovery-assessment-plan",
        "OUT-01",
        "2026-05-01",
        "source.pdf",
        "application/pdf",
        b"%PDF-1.7\\nsource",
        "Source",
        "Officer",
        expected_version=1,
    )
    create_evidence_backup(tmp_path / "backup")
    report = assess_evidence_backup_recovery(tmp_path / "backup")
    assert report["status"] == "ready_for_staged_restore"
    assert report["attachment_count"] == 1
    assert report["metadata_chains_intact"] == 1
    assert report["objects_intact"] == 1
    assert report["metadata_chain_failures"] == []
    assert report["observation_link_assessment"]["monitoring_plans_checked"] == 1
    assert report["observation_link_assessment"]["monitoring_events_checked"] == 1
    assert len(report["observation_link_assessment"]["monitoring_snapshot_sha256"]) == 64
    assert report["recovery_summary"]["overall_status"] == "ready_for_staged_restore"
    assert report["recovery_summary"]["monitoring_link_status"] == "consistent"


def test_backup_recovery_reports_unreferenced_object_files(tmp_path, monkeypatch):
    from heatadapt.monitoring_evidence import (
        assess_evidence_backup_recovery,
        create_evidence_backup,
        restore_evidence_backup_to_staging,
    )

    root = tmp_path / "live-evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(root))
    orphan = root / "objects" / "aa" / ("aa" * 32)
    orphan.parent.mkdir(parents=True)
    orphan.write_bytes(b"leftover object without metadata")

    create_evidence_backup(tmp_path / "backup")
    report = assess_evidence_backup_recovery(tmp_path / "backup")

    assert report["status"] == "ready_for_staged_restore"
    assert report["attachment_count"] == 0
    assert report["unreferenced_object_files"] == ["aa/" + ("aa" * 32)]
    assert report["unreferenced_object_bytes"] == len(b"leftover object without metadata")
    assert report["recovery_summary"]["unreferenced_object_count"] == 1

    restored = restore_evidence_backup_to_staging(
        tmp_path / "backup",
        tmp_path / "staged-evidence",
    )
    assert restored["unreferenced_object_files"] == report["unreferenced_object_files"]
    assert restored["unreferenced_object_bytes"] == report["unreferenced_object_bytes"]
    assert restored["recovery_summary"]["unreferenced_object_count"] == 1


def test_restore_rejects_database_missing_metadata_event_table_even_with_valid_backup_manifest(
    tmp_path,
    monkeypatch,
):
    import hashlib
    import json
    import sqlite3

    import pytest

    from heatadapt.monitoring_evidence import (
        MonitoringEvidenceError,
        create_evidence_backup,
        restore_evidence_backup_to_staging,
    )

    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(tmp_path / "live-evidence"))
    backup = tmp_path / "backup"
    create_evidence_backup(backup)
    database = backup / "evidence.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("DROP TABLE observation_evidence_events")
    connection.commit()
    connection.close()

    manifest_path = backup / "BACKUP-MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = []
    for path in sorted(backup.rglob("*")):
        if path.is_file() and path != manifest_path:
            payload = path.read_bytes()
            entries.append(
                {
                    "path": path.relative_to(backup).as_posix(),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "byte_size": len(payload),
                }
            )
    manifest["files"] = entries
    manifest["file_count"] = len(entries)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(MonitoringEvidenceError, match="observation_evidence_events"):
        restore_evidence_backup_to_staging(backup, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()


def _monitoring_link_fixture(database, observation_dates):
    import sqlite3

    from heatadapt.monitoring_store import _canonical, _hash_event

    plan_id = "plan-link-check"
    manifest = {
        "plan_id": plan_id,
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "observations": [{"date": value} for value in observation_dates],
            }
        ],
    }
    assessment = {"status": "review_required"}
    manifest_json = _canonical(manifest)
    assessment_json = _canonical(assessment)
    recorded_at = "2026-06-01T10:00:00+00:00"
    event_hash = _hash_event(plan_id, 1, "created", manifest_json, assessment_json, "", recorded_at)
    with sqlite3.connect(database) as connection:
        connection.execute("""
            CREATE TABLE monitoring_records (
                plan_id TEXT PRIMARY KEY, current_version INTEGER NOT NULL,
                current_hash TEXT NOT NULL, manifest_json TEXT NOT NULL,
                assessment_json TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE monitoring_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, plan_id TEXT NOT NULL,
                version INTEGER NOT NULL, action TEXT NOT NULL,
                manifest_json TEXT NOT NULL, assessment_json TEXT NOT NULL,
                previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            )
        """)
        connection.execute(
            "INSERT INTO monitoring_records VALUES (?, ?, ?, ?, ?)",
            (plan_id, 1, event_hash, manifest_json, assessment_json),
        )
        connection.execute(
            """
            INSERT INTO monitoring_events
            (plan_id, version, action, manifest_json, assessment_json,
             previous_hash, event_hash, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (plan_id, 1, "created", manifest_json, assessment_json, "", event_hash, recorded_at),
        )
    return plan_id


def test_attachment_observation_link_status_detects_missing_observation(tmp_path):
    from heatadapt.monitoring_evidence import _attachment_observation_link_status

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_link_fixture(database, ["2026-05-01"])
    attachment = {
        "attachment_id": "attachment-01",
        "plan_id": "plan-link-check",
        "indicator_id": "OUT-01",
        "observation_date": "2026-05-02",
    }
    result = _attachment_observation_link_status([attachment], database)
    assert result["status"] == "review_required"
    assert result["history_checks"][0]["status"] == "intact"
    assert result["missing_observations"] == [
        {
            "attachment_id": "attachment-01",
            "plan_id": "plan-link-check",
            "indicator_id": "OUT-01",
            "observation_date": "2026-05-02",
        }
    ]


def test_attachment_observation_link_status_accepts_exact_observation(tmp_path):
    from heatadapt.monitoring_evidence import _attachment_observation_link_status

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_link_fixture(database, ["2026-05-01"])
    result = _attachment_observation_link_status(
        [
            {
                "attachment_id": "attachment-01",
                "plan_id": "plan-link-check",
                "indicator_id": "OUT-01",
                "observation_date": "2026-05-01",
            }
        ],
        database,
    )
    assert result["status"] == "consistent"
    assert result["attachments_checked"] == 1
    assert result["history_checks"][0]["status"] == "intact"


def test_attachment_observation_link_status_rejects_corrupt_monitoring_history(tmp_path):
    import sqlite3

    from heatadapt.monitoring_evidence import _attachment_observation_link_status

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_link_fixture(database, ["2026-05-01"])
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE monitoring_events SET event_hash = ? WHERE plan_id = ?",
            ("0" * 64, "plan-link-check"),
        )
    result = _attachment_observation_link_status(
        [
            {
                "attachment_id": "attachment-01",
                "plan_id": "plan-link-check",
                "indicator_id": "OUT-01",
                "observation_date": "2026-05-01",
            }
        ],
        database,
    )
    assert result["status"] == "review_required"
    assert result["history_checks"][0]["status"] == "failed"
    assert "event hash mismatch" in result["history_checks"][0]["failure_reason"]
