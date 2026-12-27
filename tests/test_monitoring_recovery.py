from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from heatadapt.monitoring_recovery import (
    CoordinatedBackupError,
    create_coordinated_backup,
    restore_coordinated_backup_to_staging,
    verify_coordinated_backup,
)


def _monitoring_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.executescript("""
            CREATE TABLE monitoring_records (
                plan_id TEXT PRIMARY KEY, current_version INTEGER NOT NULL,
                current_hash TEXT NOT NULL, manifest_json TEXT NOT NULL,
                assessment_json TEXT NOT NULL
            );
            CREATE TABLE monitoring_events (
                event_id INTEGER PRIMARY KEY, plan_id TEXT NOT NULL,
                version INTEGER NOT NULL, action TEXT NOT NULL,
                manifest_json TEXT NOT NULL, assessment_json TEXT NOT NULL,
                previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            );
            CREATE TABLE monitoring_alert_reviews (
                review_id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_id TEXT NOT NULL, plan_id TEXT NOT NULL,
                indicator_id TEXT NOT NULL, disposition TEXT NOT NULL,
                reviewer TEXT NOT NULL, notes TEXT NOT NULL, reviewed_at TEXT NOT NULL
            );
            CREATE TABLE monitoring_import_batches (
                batch_id TEXT PRIMARY KEY, plan_id TEXT NOT NULL,
                csv_sha256 TEXT NOT NULL, preview_json TEXT NOT NULL,
                status TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
                committed_at TEXT, committed_by TEXT, commit_note TEXT,
                cancelled_at TEXT, cancelled_by TEXT, cancellation_reason TEXT
            );
        """)
        connection.commit()
    finally:
        connection.close()


def test_coordinated_backup_requires_write_pause_attestation(tmp_path: Path) -> None:
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    with pytest.raises(CoordinatedBackupError, match="writes"):
        create_coordinated_backup(
            tmp_path / "backup",
            writes_paused=False,
            monitoring_database=monitoring,
        )


def test_coordinated_backup_captures_and_verifies_both_stores(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    created = create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    assert created["status"] == "backup_created"
    assert (backup / "evidence-store" / "evidence.sqlite3").is_file()
    assert (backup / "monitoring.sqlite3").is_file()
    verified = verify_coordinated_backup(backup)
    assert verified["status"] == "verified"
    assert verified["evidence_store"]["status"] == "verified"
    assert verified["monitoring_store"]["sqlite_integrity_check"] == "ok"
    assert verified["monitoring_store"]["snapshot_inventory_assessment"]["status"] == "verified"
    report = verified["recovery_report"]
    assert report["status"] == "verified"
    assert report["check_summary"] == {"total": 7, "passed": 7, "held": 0}
    assert all(item["status"] == "passed" for item in report["checks"])


def test_coordinated_manifest_rejects_paths_outside_recovery_package(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    manifest_path = backup / "COORDINATED-BACKUP.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"].append(
        {
            "path": "../outside.txt",
            "sha256": "0" * 64,
            "byte_size": 0,
        }
    )
    manifest["file_count"] = len(manifest["files"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(CoordinatedBackupError, match="Unsafe or invalid"):
        verify_coordinated_backup(backup)


def test_coordinated_manifest_requires_timezone_aware_capture_time(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    manifest_path = backup / "COORDINATED-BACKUP.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["created_at"] = "2026-12-20T10:00:00"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(CoordinatedBackupError, match="must include a timezone"):
        verify_coordinated_backup(backup)


def test_coordinated_manifest_requires_monitoring_database_inventory_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    manifest_path = backup / "COORDINATED-BACKUP.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"] = [item for item in manifest["files"] if item["path"] != "monitoring.sqlite3"]
    manifest["file_count"] = len(manifest["files"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = verify_coordinated_backup(backup)
    assert result["status"] == "hold"
    assert "monitoring.sqlite3" in result["outer_inventory"]["missing_files"]
    assert "monitoring.sqlite3" in result["outer_inventory"]["unexpected_files"]


def test_coordinated_backup_holds_when_import_batch_schema_is_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from heatadapt.monitoring_recovery import _inventory

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    connection = sqlite3.connect(backup / "monitoring.sqlite3")
    connection.execute("DROP TABLE monitoring_import_batches")
    connection.commit()
    connection.close()
    manifest_path = backup / "COORDINATED-BACKUP.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"] = _inventory(backup)
    manifest["file_count"] = len(manifest["files"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = verify_coordinated_backup(backup)
    assert result["status"] == "hold"
    checks = {item["check"]: item["status"] for item in result["recovery_report"]["checks"]}
    assert checks["monitoring_schema"] == "hold"
    assert checks["monitoring_history_and_reviews"] == "hold"


def test_coordinated_backup_is_not_published_when_preflight_verification_holds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import heatadapt.monitoring_recovery as recovery

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    destination = tmp_path / "coordinated-backup"
    monkeypatch.setattr(
        recovery,
        "verify_coordinated_backup",
        lambda _path: {
            "status": "hold",
            "recovery_report": {"status": "hold", "failure_details": {"test": True}},
        },
    )

    with pytest.raises(CoordinatedBackupError, match="pre-publication verification"):
        recovery.create_coordinated_backup(
            destination,
            writes_paused=True,
            monitoring_database=monitoring,
        )

    assert not destination.exists()
    assert not list(tmp_path.glob(".coordinated-backup.*.tmp"))


def test_coordinated_verification_holds_on_cross_store_attachment_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import heatadapt.monitoring_recovery as recovery

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    recovery.create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    monkeypatch.setattr(
        recovery,
        "_verify_reviewed_attachment_objects",
        lambda *_args: {
            "status": "hold",
            "reviewed_attachment_references_checked": 0,
            "correction_attachment_references_checked": 1,
            "history_snapshots_checked": 1,
            "failures": [
                {
                    "type": "correction_attachment_missing_from_evidence_store",
                    "detail": "plan-1:v2:attachment-1",
                }
            ],
        },
    )

    result = recovery.verify_coordinated_backup(backup)
    assert result["status"] == "hold"
    assert result["cross_store_reviewed_attachment_assessment"]["status"] == "hold"
    assert (
        result["recovery_report"]["failure_details"]["cross_store_reviewed_attachments"][0]["type"]
        == "correction_attachment_missing_from_evidence_store"
    )
    checks = {item["check"]: item["status"] for item in result["recovery_report"]["checks"]}
    assert checks["cross_store_reviewed_attachment_references"] == "hold"


def test_coordinated_backup_rejects_symlink_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    real_directory = tmp_path / "real-backup-location"
    real_directory.mkdir()
    link = tmp_path / "backup-link"
    link.symlink_to(real_directory, target_is_directory=True)

    with pytest.raises(CoordinatedBackupError, match="symbolic link"):
        create_coordinated_backup(
            link,
            writes_paused=True,
            monitoring_database=monitoring,
        )
    assert link.is_symlink()
    assert not list(tmp_path.glob(".backup-link.*.tmp"))


def test_coordinated_restore_rejects_symlink_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    real_directory = tmp_path / "real-restore-location"
    real_directory.mkdir()
    link = tmp_path / "restore-link"
    link.symlink_to(real_directory, target_is_directory=True)

    with pytest.raises(CoordinatedBackupError, match="symbolic link"):
        restore_coordinated_backup_to_staging(
            backup,
            link,
            writes_paused=True,
        )
    assert link.is_symlink()
    assert not list(tmp_path.glob(".restore-link.*.restore"))


def test_coordinated_backup_reports_hold_when_evidence_store_is_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    import shutil

    shutil.rmtree(backup / "evidence-store")

    result = verify_coordinated_backup(backup)
    assert result["status"] == "hold"
    assert result["evidence_store"]["status"] == "hold"
    checks = {item["check"]: item["status"] for item in result["recovery_report"]["checks"]}
    assert checks["evidence_store_backup"] == "hold"
    assert "evidence-store/BACKUP-MANIFEST.json" in result["outer_inventory"]["missing_files"]


def test_coordinated_backup_holds_when_required_monitoring_column_is_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from heatadapt.monitoring_recovery import _inventory

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    connection = sqlite3.connect(backup / "monitoring.sqlite3")
    connection.execute("ALTER TABLE monitoring_import_batches DROP COLUMN committed_by")
    connection.commit()
    connection.close()
    manifest_path = backup / "COORDINATED-BACKUP.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"] = _inventory(backup)
    manifest["file_count"] = len(manifest["files"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = verify_coordinated_backup(backup)
    assert result["status"] == "hold"
    checks = {item["check"]: item["status"] for item in result["recovery_report"]["checks"]}
    assert checks["monitoring_schema"] == "hold"
    assert checks["monitoring_history_and_reviews"] == "hold"
    assert any(
        "missing_columns:monitoring_import_batches:committed_by" in failure["detail"]
        for failure in result["monitoring_store"]["history_assessment"]["failures"]
    )


def test_coordinated_backup_reports_hold_for_unreadable_monitoring_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from heatadapt.monitoring_recovery import _inventory

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    (backup / "monitoring.sqlite3").write_bytes(b"not-a-sqlite-database")
    manifest_path = backup / "COORDINATED-BACKUP.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"] = _inventory(backup)
    manifest["file_count"] = len(manifest["files"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = verify_coordinated_backup(backup)
    assert result["status"] == "hold"
    assert result["monitoring_store"]["sqlite_integrity_check"] == "unreadable"
    checks = {item["check"]: item["status"] for item in result["recovery_report"]["checks"]}
    assert checks["monitoring_schema"] == "hold"
    assert checks["monitoring_history_and_reviews"] == "hold"


def test_coordinated_backup_detects_monitoring_database_tampering(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    with (backup / "monitoring.sqlite3").open("ab") as stream:
        stream.write(b"tamper")
    result = verify_coordinated_backup(backup)
    assert result["status"] == "hold"
    assert "monitoring.sqlite3" in result["outer_inventory"]["checksum_or_size_mismatches"]


def test_coordinated_manifest_is_required(tmp_path: Path) -> None:
    with pytest.raises(CoordinatedBackupError, match="missing"):
        verify_coordinated_backup(tmp_path / "absent")


def test_coordinated_restore_stages_both_stores(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from heatadapt.monitoring_recovery import restore_coordinated_backup_to_staging

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    restored = tmp_path / "restored"
    result = restore_coordinated_backup_to_staging(
        backup,
        restored,
        writes_paused=True,
    )
    assert result["status"] == "coordinated_staged_restore_verified"
    assert (restored / "monitoring.sqlite3").is_file()
    assert (restored / "evidence-store" / "evidence.sqlite3").is_file()
    assert result["activation_performed"] is False
    assert result["monitoring_snapshot_assessment"]["status"] == "verified"
    assert result["recovery_report"]["status"] == "verified"
    assert result["recovery_report"]["check_summary"] == {
        "total": 8,
        "passed": 8,
        "held": 0,
    }
    assert all(check["status"] == "passed" for check in result["recovery_report"]["checks"])


def test_coordinated_restore_rechecks_copied_inventory_before_publish(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import heatadapt.monitoring_recovery as recovery

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )

    original_inventory = recovery._inventory

    def tamper_staged_monitoring_database(root: Path) -> list[dict[str, object]]:
        staged_database = root / "monitoring.sqlite3"
        if root.name.endswith(".restore") or root.name.startswith(".restored."):
            with staged_database.open("ab") as stream:
                stream.write(b"post-copy-change")
        return original_inventory(root)

    monkeypatch.setattr(recovery, "_inventory", tamper_staged_monitoring_database)
    destination = tmp_path / "restored"
    with pytest.raises(CoordinatedBackupError, match="inventory differs"):
        recovery.restore_coordinated_backup_to_staging(
            backup,
            destination,
            writes_paused=True,
        )

    assert not destination.exists()
    assert not list(tmp_path.glob(".restored.*.restore"))


def test_coordinated_restore_requires_write_pause(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from heatadapt.monitoring_recovery import restore_coordinated_backup_to_staging

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    with pytest.raises(CoordinatedBackupError, match="writes"):
        restore_coordinated_backup_to_staging(
            backup,
            tmp_path / "restored",
            writes_paused=False,
        )


def test_coordinated_restore_refuses_existing_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from heatadapt.monitoring_recovery import restore_coordinated_backup_to_staging

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )
    destination = tmp_path / "restored"
    destination.mkdir()
    with pytest.raises(CoordinatedBackupError, match="already exists"):
        restore_coordinated_backup_to_staging(
            backup,
            destination,
            writes_paused=True,
        )


def _add_valid_monitoring_plan(path: Path, plan_id: str = "plan-1") -> None:
    import hashlib

    manifest = {"plan_id": plan_id, "indicators": [{"indicator_id": "ind-1"}]}
    assessment = {"summary": {"verified_observation_count": 0, "rejected_observation_count": 0}}
    manifest_json = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assessment_json = json.dumps(
        assessment, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    recorded_at = "2026-11-25T10:00:00+00:00"
    payload = {
        "plan_id": plan_id,
        "version": 1,
        "action": "created",
        "manifest_json": manifest_json,
        "assessment_json": assessment_json,
        "previous_hash": "",
        "recorded_at": recorded_at,
    }
    event_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )
    ).hexdigest()
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            "INSERT INTO monitoring_records VALUES (?, 1, ?, ?, ?)",
            (plan_id, event_hash, manifest_json, assessment_json),
        )
        connection.execute(
            """INSERT INTO monitoring_events
            (plan_id, version, action, manifest_json, assessment_json, previous_hash, event_hash, recorded_at)
            VALUES (?, 1, 'created', ?, ?, '', ?, ?)""",
            (plan_id, manifest_json, assessment_json, event_hash, recorded_at),
        )
        connection.commit()
    finally:
        connection.close()


def test_monitoring_history_verifier_checks_all_plan_chains_and_alert_reviews(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_database(database)
    _add_valid_monitoring_plan(database, "plan-1")
    _add_valid_monitoring_plan(database, "plan-2")
    connection = sqlite3.connect(database)
    connection.execute(
        """INSERT INTO monitoring_alert_reviews
        (alert_id, plan_id, indicator_id, disposition, reviewer, notes, reviewed_at)
        VALUES ('alert-1', 'plan-1', 'ind-1', 'reviewed', 'Reviewer', 'Checked source', '2026-11-25T11:00:00+00:00')"""
    )
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "verified"
    assert result["plans_checked"] == 2
    assert result["events_checked"] == 2
    assert result["alert_reviews_checked"] == 1


def test_monitoring_history_verifier_rejects_tampered_event_hash(tmp_path: Path) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_database(database)
    _add_valid_monitoring_plan(database)
    connection = sqlite3.connect(database)
    connection.execute("UPDATE monitoring_events SET event_hash = ?", ("f" * 64,))
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "hold"
    assert any(item["type"] == "event_hash" for item in result["failures"])


def test_monitoring_history_verifier_rejects_missing_history_and_orphan_events(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_database(database)
    _add_valid_monitoring_plan(database, "missing-events")
    connection = sqlite3.connect(database)
    connection.execute("DELETE FROM monitoring_events WHERE plan_id = 'missing-events'")
    connection.execute(
        """INSERT INTO monitoring_events
        (plan_id, version, action, manifest_json, assessment_json, previous_hash, event_hash, recorded_at)
        VALUES ('orphan', 1, 'created', '{}', '{}', '', 'orphan-hash', '2026-11-25T10:00:00+00:00')"""
    )
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "hold"
    kinds = {item["type"] for item in result["failures"]}
    assert "missing_event_history" in kinds
    assert "orphan_events" in kinds


def test_monitoring_history_verifier_rejects_current_record_mismatch(tmp_path: Path) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_database(database)
    _add_valid_monitoring_plan(database)
    connection = sqlite3.connect(database)
    connection.execute("UPDATE monitoring_records SET current_hash = ?", ("0" * 64,))
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "hold"
    assert any(item["type"] == "current_record_mismatch" for item in result["failures"])


def test_monitoring_history_verifier_retains_expired_pending_import_metadata(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_database(database)
    _add_valid_monitoring_plan(database)
    digest = "a" * 64
    preview = {
        "record_type": "monitoring_csv_import_preview",
        "status": "ready_for_review",
        "csv_sha256": digest,
        "plan_id": "plan-1",
        "row_count": 1,
        "valid_row_count": 1,
        "rejected_row_count": 0,
        "rows": [{"row_number": 2, "status": "valid", "errors": []}],
    }
    connection = sqlite3.connect(database)
    connection.execute(
        """INSERT INTO monitoring_import_batches
        (batch_id, plan_id, csv_sha256, preview_json, status, created_at, expires_at)
        VALUES (?, ?, ?, ?, 'ready_for_review', ?, ?)""",
        (
            "batch-1",
            "plan-1",
            digest,
            json.dumps(preview),
            "2019-11-25T10:00:00+00:00",
            "2020-12-25T10:00:00+00:00",
        ),
    )
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "verified"
    assert result["import_batches_checked"] == 1


def test_monitoring_history_verifier_rejects_orphan_and_inconsistent_import_batches(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_database(database)
    _add_valid_monitoring_plan(database)
    preview = {
        "record_type": "monitoring_csv_import_preview",
        "status": "ready_for_review",
        "csv_sha256": "b" * 64,
        "plan_id": "missing-plan",
        "row_count": 1,
        "valid_row_count": 1,
        "rows": [],
    }
    connection = sqlite3.connect(database)
    connection.execute(
        """INSERT INTO monitoring_import_batches
        (batch_id, plan_id, csv_sha256, preview_json, status, created_at, expires_at)
        VALUES (?, ?, ?, ?, 'committed', ?, ?)""",
        (
            "batch-orphan",
            "missing-plan",
            "c" * 64,
            json.dumps(preview),
            "2026-11-25T10:00:00+00:00",
            "2026-12-25T10:00:00+00:00",
        ),
    )
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "hold"
    kinds = {item["type"] for item in result["failures"]}
    assert "import_batch_missing_plan" in kinds
    assert "import_batch_provenance_mismatch" in kinds
    assert "committed_import_metadata_incomplete" in kinds


def test_monitoring_history_verifier_rejects_alert_identity_reassignment(tmp_path: Path) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    database = tmp_path / "monitoring.sqlite3"
    _monitoring_database(database)
    _add_valid_monitoring_plan(database)
    _add_valid_monitoring_plan(database, "plan-2")
    connection = sqlite3.connect(database)
    connection.executemany(
        """INSERT INTO monitoring_alert_reviews
        (alert_id, plan_id, indicator_id, disposition, reviewer, notes, reviewed_at)
        VALUES (?, ?, 'ind-1', 'reviewed', 'Reviewer', 'Checked', '2026-11-25T11:00:00+00:00')""",
        [("stable-alert", "plan-1"), ("stable-alert", "plan-2")],
    )
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "hold"
    assert any(item["type"] == "alert_review_identity_changed" for item in result["failures"])


def test_monitoring_history_verifier_accepts_cancelled_pending_import(tmp_path: Path) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    database = tmp_path / "cancelled-import.sqlite3"
    _monitoring_database(database)
    _add_valid_monitoring_plan(database)
    digest = "d" * 64
    preview = {
        "record_type": "monitoring_csv_import_preview",
        "status": "ready_for_review",
        "csv_sha256": digest,
        "plan_id": "plan-1",
        "plan_version": 1,
        "row_count": 1,
        "valid_row_count": 1,
        "rejected_row_count": 0,
        "rows": [{"row_number": 2, "status": "valid", "errors": []}],
    }
    connection = sqlite3.connect(database)
    connection.execute(
        """INSERT INTO monitoring_import_batches
        (batch_id, plan_id, csv_sha256, preview_json, status, created_at, expires_at,
         cancelled_at, cancelled_by, cancellation_reason)
        VALUES (?, ?, ?, ?, 'ready_for_review', ?, ?, ?, ?, ?)""",
        (
            "batch-cancelled",
            "plan-1",
            digest,
            json.dumps(preview),
            "2026-11-25T10:00:00+00:00",
            "2026-12-25T10:00:00+00:00",
            "2026-11-25T11:00:00+00:00",
            "Reviewer",
            "Source register needs correction.",
        ),
    )
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "verified"
    assert result["import_batches_checked"] == 1


def test_monitoring_history_verifier_rejects_duplicate_or_inconsistent_preview_rows(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history

    database = tmp_path / "duplicate-preview.sqlite3"
    _monitoring_database(database)
    _add_valid_monitoring_plan(database)
    digest = "e" * 64
    preview = {
        "record_type": "monitoring_csv_import_preview",
        "status": "ready_for_review",
        "csv_sha256": digest,
        "plan_id": "plan-1",
        "plan_version": 1,
        "row_count": 2,
        "valid_row_count": 2,
        "rejected_row_count": 0,
        "rows": [
            {"row_number": 2, "status": "valid", "errors": []},
            {"row_number": 2, "status": "valid", "errors": []},
        ],
    }
    connection = sqlite3.connect(database)
    connection.execute(
        """INSERT INTO monitoring_import_batches
        (batch_id, plan_id, csv_sha256, preview_json, status, created_at, expires_at)
        VALUES (?, ?, ?, ?, 'ready_for_review', ?, ?)""",
        (
            "batch-duplicate-rows",
            "plan-1",
            digest,
            json.dumps(preview),
            "2026-11-25T10:00:00+00:00",
            "2026-12-25T10:00:00+00:00",
        ),
    )
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "hold"
    assert any(item["type"] == "import_preview_rows_invalid" for item in result["failures"])


def test_monitoring_history_verifier_rejects_review_metadata_on_unverified_observation(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history
    from heatadapt.monitoring_store import _canonical, _hash_event

    database = tmp_path / "review-metadata.sqlite3"
    _monitoring_database(database)
    manifest = {
        "plan_id": "plan-review",
        "indicators": [
            {
                "indicator_id": "ind-1",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "value": 24.5,
                        "source_reference": "field-log-1",
                        "verification_method": "manual reading",
                        "verification_status": "recorded_unverified",
                        "reviewed_by": "Reviewer",
                        "reviewed_at": "2026-11-25T10:00:00+00:00",
                        "review_notes": "Reviewed",
                        "correction_history": [],
                        "reviewed_attachments": [],
                    }
                ],
            }
        ],
    }
    assessment = {
        "summary": {
            "verified_observation_count": 0,
            "rejected_observation_count": 0,
        }
    }
    manifest_json = _canonical(manifest)
    assessment_json = _canonical(assessment)
    recorded_at = "2026-11-25T10:00:00+00:00"
    event_hash = _hash_event(
        "plan-review",
        1,
        "created",
        manifest_json,
        assessment_json,
        "",
        recorded_at,
    )
    connection = sqlite3.connect(database)
    connection.execute(
        "INSERT INTO monitoring_records VALUES (?, 1, ?, ?, ?)",
        ("plan-review", event_hash, manifest_json, assessment_json),
    )
    connection.execute(
        """INSERT INTO monitoring_events
        (plan_id, version, action, manifest_json, assessment_json,
         previous_hash, event_hash, recorded_at)
        VALUES (?, 1, 'created', ?, ?, '', ?, ?)""",
        ("plan-review", manifest_json, assessment_json, event_hash, recorded_at),
    )
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "hold"
    assert any(
        item["type"] == "current_manifest"
        and "unverified observation contains review" in item["detail"]
        for item in result["failures"]
    )


def test_monitoring_history_verifier_rejects_invalid_reviewed_attachment_checksum(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import verify_monitoring_database_history
    from heatadapt.monitoring_store import _canonical, _hash_event

    database = tmp_path / "reviewed-attachment.sqlite3"
    _monitoring_database(database)
    manifest = {
        "plan_id": "plan-attachment",
        "indicators": [
            {
                "indicator_id": "ind-1",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "value": 24.5,
                        "source_reference": "field-log-1",
                        "verification_method": "manual reading",
                        "verification_status": "verified",
                        "reviewed_by": "Reviewer",
                        "reviewed_at": "2026-11-25T10:00:00+00:00",
                        "review_notes": "Source checked",
                        "review_checklist": None,
                        "correction_history": [],
                        "reviewed_attachments": [
                            {
                                "attachment_id": "attachment-1",
                                "filename": "field-note.pdf",
                                "media_type": "application/pdf",
                                "sha256": "not-a-valid-checksum",
                                "checksum_verified_at": "2026-11-25T10:00:00+00:00",
                            }
                        ],
                    }
                ],
            }
        ],
    }
    assessment = {
        "summary": {
            "verified_observation_count": 1,
            "rejected_observation_count": 0,
        }
    }
    manifest_json = _canonical(manifest)
    assessment_json = _canonical(assessment)
    recorded_at = "2026-11-25T10:00:00+00:00"
    event_hash = _hash_event(
        "plan-attachment",
        1,
        "created",
        manifest_json,
        assessment_json,
        "",
        recorded_at,
    )
    connection = sqlite3.connect(database)
    connection.execute(
        "INSERT INTO monitoring_records VALUES (?, 1, ?, ?, ?)",
        ("plan-attachment", event_hash, manifest_json, assessment_json),
    )
    connection.execute(
        """INSERT INTO monitoring_events
        (plan_id, version, action, manifest_json, assessment_json,
         previous_hash, event_hash, recorded_at)
        VALUES (?, 1, 'created', ?, ?, '', ?, ?)""",
        ("plan-attachment", manifest_json, assessment_json, event_hash, recorded_at),
    )
    connection.commit()
    connection.close()

    result = verify_monitoring_database_history(database)
    assert result["status"] == "hold"
    assert any(
        item["type"] == "current_manifest" and "reviewed attachment" in item["detail"]
        for item in result["failures"]
    )


def test_reviewed_attachment_references_reconcile_to_restored_evidence_metadata(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import _verify_reviewed_attachment_objects
    from heatadapt.monitoring_store import _canonical

    monitoring = tmp_path / "monitoring.sqlite3"
    evidence = tmp_path / "evidence.sqlite3"
    manifest = {
        "plan_id": "plan-cross-store",
        "indicators": [
            {
                "indicator_id": "indicator-1",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "reviewed_attachments": [
                            {
                                "attachment_id": "attachment-1",
                                "filename": "field-note.pdf",
                                "media_type": "application/pdf",
                                "sha256": "a" * 64,
                                "checksum_verified_at": "2026-11-25T10:00:00+00:00",
                            }
                        ],
                    }
                ],
            }
        ],
    }
    connection = sqlite3.connect(monitoring)
    connection.execute("CREATE TABLE monitoring_records (plan_id TEXT, manifest_json TEXT)")
    connection.execute(
        "CREATE TABLE monitoring_events (plan_id TEXT, version INTEGER, manifest_json TEXT)"
    )
    connection.execute(
        "INSERT INTO monitoring_records VALUES (?, ?)",
        ("plan-cross-store", _canonical(manifest)),
    )
    connection.execute(
        "INSERT INTO monitoring_events VALUES (?, 1, ?)",
        ("plan-cross-store", _canonical(manifest)),
    )
    connection.commit()
    connection.close()

    connection = sqlite3.connect(evidence)
    connection.execute(
        """CREATE TABLE observation_evidence (
            attachment_id TEXT, plan_id TEXT, indicator_id TEXT,
            observation_date TEXT, filename TEXT, media_type TEXT,
            sha256 TEXT, byte_size INTEGER, storage_key TEXT
        )"""
    )
    connection.execute(
        "INSERT INTO observation_evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "attachment-1",
            "plan-cross-store",
            "indicator-1",
            "2026-11-20",
            "field-note.pdf",
            "application/pdf",
            "a" * 64,
            1200,
            "aa/" + "a" * 64,
        ),
    )
    connection.commit()
    connection.close()

    result = _verify_reviewed_attachment_objects(monitoring, evidence)
    assert result["status"] == "consistent"
    assert result["reviewed_attachment_references_checked"] == 1


def test_reviewed_attachment_reconciliation_rejects_metadata_mismatch(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import _verify_reviewed_attachment_objects
    from heatadapt.monitoring_store import _canonical

    monitoring = tmp_path / "monitoring-mismatch.sqlite3"
    evidence = tmp_path / "evidence-mismatch.sqlite3"
    manifest = {
        "plan_id": "plan-cross-store",
        "indicators": [
            {
                "indicator_id": "indicator-1",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "reviewed_attachments": [
                            {
                                "attachment_id": "attachment-1",
                                "filename": "field-note.pdf",
                                "media_type": "application/pdf",
                                "sha256": "a" * 64,
                                "checksum_verified_at": "2026-11-25T10:00:00+00:00",
                            }
                        ],
                    }
                ],
            }
        ],
    }
    connection = sqlite3.connect(monitoring)
    connection.execute("CREATE TABLE monitoring_records (plan_id TEXT, manifest_json TEXT)")
    connection.execute(
        "CREATE TABLE monitoring_events (plan_id TEXT, version INTEGER, manifest_json TEXT)"
    )
    connection.execute(
        "INSERT INTO monitoring_records VALUES (?, ?)",
        ("plan-cross-store", _canonical(manifest)),
    )
    connection.execute(
        "INSERT INTO monitoring_events VALUES (?, 1, ?)",
        ("plan-cross-store", _canonical(manifest)),
    )
    connection.commit()
    connection.close()

    connection = sqlite3.connect(evidence)
    connection.execute(
        """CREATE TABLE observation_evidence (
            attachment_id TEXT, plan_id TEXT, indicator_id TEXT,
            observation_date TEXT, filename TEXT, media_type TEXT,
            sha256 TEXT, byte_size INTEGER, storage_key TEXT
        )"""
    )
    connection.execute(
        "INSERT INTO observation_evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "attachment-1",
            "plan-cross-store",
            "indicator-1",
            "2026-11-21",
            "field-note.pdf",
            "application/pdf",
            "b" * 64,
            1200,
            "bb/" + "b" * 64,
        ),
    )
    connection.commit()
    connection.close()

    result = _verify_reviewed_attachment_objects(monitoring, evidence)
    assert result["status"] == "hold"
    assert result["failures"][0]["type"] == "reviewed_attachment_metadata_mismatch"


def test_reviewed_attachment_reconciliation_checks_prior_history_revisions(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import _verify_reviewed_attachment_objects
    from heatadapt.monitoring_store import _canonical

    monitoring = tmp_path / "monitoring-history.sqlite3"
    evidence = tmp_path / "evidence-history.sqlite3"
    earlier_manifest = {
        "plan_id": "plan-history",
        "indicators": [
            {
                "indicator_id": "indicator-1",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "reviewed_attachments": [
                            {
                                "attachment_id": "missing-old-attachment",
                                "filename": "old.pdf",
                                "media_type": "application/pdf",
                                "sha256": "c" * 64,
                                "checksum_verified_at": "2026-11-24T10:00:00+00:00",
                            }
                        ],
                    }
                ],
            }
        ],
    }
    current_manifest = {
        "plan_id": "plan-history",
        "indicators": [
            {
                "indicator_id": "indicator-1",
                "observations": [{"date": "2026-11-20", "reviewed_attachments": []}],
            }
        ],
    }
    connection = sqlite3.connect(monitoring)
    connection.execute("CREATE TABLE monitoring_records (plan_id TEXT, manifest_json TEXT)")
    connection.execute(
        "CREATE TABLE monitoring_events (plan_id TEXT, version INTEGER, manifest_json TEXT)"
    )
    connection.execute(
        "INSERT INTO monitoring_records VALUES (?, ?)",
        ("plan-history", _canonical(current_manifest)),
    )
    connection.executemany(
        "INSERT INTO monitoring_events VALUES (?, ?, ?)",
        [
            ("plan-history", 1, _canonical(earlier_manifest)),
            ("plan-history", 2, _canonical(current_manifest)),
        ],
    )
    connection.commit()
    connection.close()

    connection = sqlite3.connect(evidence)
    connection.execute(
        """CREATE TABLE observation_evidence (
            attachment_id TEXT, plan_id TEXT, indicator_id TEXT,
            observation_date TEXT, filename TEXT, media_type TEXT,
            sha256 TEXT, byte_size INTEGER, storage_key TEXT
        )"""
    )
    connection.commit()
    connection.close()

    result = _verify_reviewed_attachment_objects(monitoring, evidence)
    assert result["status"] == "hold"
    assert result["history_snapshots_checked"] == 2
    assert result["failures"][0]["type"] == "reviewed_attachment_missing_from_evidence_store"


def test_review_decision_history_requires_timezone_and_chronological_revisions(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import _review_decision_history_errors
    from heatadapt.monitoring_store import _canonical

    database = tmp_path / "review-history.sqlite3"
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE events (plan_id TEXT, version INTEGER, manifest_json TEXT)")
    first = {
        "indicators": [
            {
                "indicator_id": "indicator-1",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "verification_status": "verified",
                        "reviewed_by": "Reviewer A",
                        "reviewed_at": "2026-11-24T10:00:00+00:00",
                        "review_notes": "Checked source",
                    }
                ],
            }
        ],
    }
    second = {
        "indicators": [
            {
                "indicator_id": "indicator-1",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "verification_status": "rejected",
                        "reviewed_by": "Reviewer B",
                        "reviewed_at": "2026-11-24T10:00:00+00:00",
                        "review_notes": "Reassessment",
                    }
                ],
            }
        ],
    }
    connection.executemany(
        "INSERT INTO events VALUES (?, ?, ?)",
        [
            ("plan-review-history", 1, _canonical(first)),
            ("plan-review-history", 2, _canonical(second)),
        ],
    )
    events = connection.execute("SELECT * FROM events ORDER BY version").fetchall()
    failures = _review_decision_history_errors(events)
    connection.close()

    assert len(failures) == 1
    assert failures[0]["type"] == "review_decision_history"
    assert "later timestamp" in failures[0]["detail"]


def test_review_decision_history_rejects_timezone_naive_timestamp(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import _review_decision_history_errors
    from heatadapt.monitoring_store import _canonical

    database = tmp_path / "review-timezone.sqlite3"
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE events (plan_id TEXT, version INTEGER, manifest_json TEXT)")
    manifest = {
        "indicators": [
            {
                "indicator_id": "indicator-1",
                "observations": [
                    {
                        "date": "2026-11-20",
                        "verification_status": "verified",
                        "reviewed_by": "Reviewer A",
                        "reviewed_at": "2026-11-24T10:00:00",
                        "review_notes": "Checked source",
                    }
                ],
            }
        ],
    }
    connection.execute(
        "INSERT INTO events VALUES (?, 1, ?)",
        ("plan-review-timezone", _canonical(manifest)),
    )
    events = connection.execute("SELECT * FROM events ORDER BY version").fetchall()
    failures = _review_decision_history_errors(events)
    connection.close()

    assert len(failures) == 1
    assert "must include timezone" in failures[0]["detail"]


def test_correction_history_links_first_correction_to_prior_revision() -> None:
    from heatadapt.monitoring_recovery import _correction_history_errors
    from heatadapt.monitoring_store import _canonical

    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    original = {
        "date": "2026-11-20",
        "value": 12.5,
        "source_reference": "field-sheet-1",
        "verification_method": "manual reading",
        "verification_status": "recorded_unverified",
        "reviewed_attachments": [],
    }
    corrected = {
        **original,
        "value": 13.0,
        "source_reference": "field-sheet-2",
        "verification_method": "calibrated reading",
        "verification_status": "recorded_unverified",
        "reviewed_by": "Reviewer A",
        "reviewed_at": "2026-11-24T10:00:00+00:00",
        "review_notes": "Corrected; new evidence requires independent review. Updated field sheet.",
        "review_checklist": checklist,
        "correction_history": [
            {
                "previous_value": 12.5,
                "corrected_value": 13.0,
                "previous_source_reference": "field-sheet-1",
                "corrected_source_reference": "field-sheet-2",
                "previous_verification_method": "manual reading",
                "corrected_method": "calibrated reading",
                "corrected_by": "Reviewer A",
                "corrected_at": "2026-11-24T10:00:00+00:00",
                "reason": "Updated field sheet",
                "previous_verification_status": "recorded_unverified",
                "review_checklist": checklist,
                "previous_reviewed_attachments": [],
            }
        ],
    }
    manifests = [
        {"indicators": [{"indicator_id": "heat", "observations": [original]}]},
        {"indicators": [{"indicator_id": "heat", "observations": [corrected]}]},
    ]
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE events (plan_id TEXT, version INTEGER, manifest_json TEXT, recorded_at TEXT)"
    )
    connection.executemany(
        "INSERT INTO events VALUES (?, ?, ?, ?)",
        [
            ("plan-correction", 1, _canonical(manifests[0]), "2026-11-24T09:00:00+00:00"),
            ("plan-correction", 2, _canonical(manifests[1]), "2026-11-24T10:01:00+00:00"),
        ],
    )
    events = connection.execute("SELECT * FROM events ORDER BY version").fetchall()

    assert _correction_history_errors(events) == []
    connection.close()


def test_correction_history_rejects_prior_value_mismatch_even_when_current_value_matches() -> None:
    from heatadapt.monitoring_recovery import _correction_history_errors
    from heatadapt.monitoring_store import _canonical

    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    original = {
        "date": "2026-11-20",
        "value": 12.5,
        "source_reference": "field-sheet-1",
        "verification_method": "manual reading",
        "verification_status": "recorded_unverified",
        "reviewed_attachments": [],
    }
    corrected = {
        **original,
        "value": 13.0,
        "source_reference": "field-sheet-2",
        "verification_method": "calibrated reading",
        "verification_status": "recorded_unverified",
        "reviewed_by": "Reviewer A",
        "reviewed_at": "2026-11-24T10:00:00+00:00",
        "review_notes": "Corrected; new evidence requires independent review. Updated field sheet.",
        "review_checklist": checklist,
        "correction_history": [
            {
                "previous_value": 99.0,
                "corrected_value": 13.0,
                "previous_source_reference": "field-sheet-1",
                "corrected_source_reference": "field-sheet-2",
                "previous_verification_method": "manual reading",
                "corrected_method": "calibrated reading",
                "corrected_by": "Reviewer A",
                "corrected_at": "2026-11-24T10:00:00+00:00",
                "reason": "Updated field sheet",
                "previous_verification_status": "recorded_unverified",
                "review_checklist": checklist,
                "previous_reviewed_attachments": [],
            }
        ],
    }
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE events (plan_id TEXT, version INTEGER, manifest_json TEXT, recorded_at TEXT)"
    )
    connection.executemany(
        "INSERT INTO events VALUES (?, ?, ?, ?)",
        [
            (
                "plan-correction-bad",
                1,
                _canonical({"indicators": [{"indicator_id": "heat", "observations": [original]}]}),
                "2026-11-24T09:00:00+00:00",
            ),
            (
                "plan-correction-bad",
                2,
                _canonical({"indicators": [{"indicator_id": "heat", "observations": [corrected]}]}),
                "2026-11-24T10:01:00+00:00",
            ),
        ],
    )
    events = connection.execute("SELECT * FROM events ORDER BY version").fetchall()
    failures = _correction_history_errors(events)

    assert len(failures) == 1
    assert failures[0]["type"] == "correction_history"
    assert "previous_value" in failures[0]["detail"]
    connection.close()


def test_correction_prior_attachments_are_reconciled_with_evidence_store(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import _verify_reviewed_attachment_objects
    from heatadapt.monitoring_store import _canonical

    reference = {
        "attachment_id": "historic-review-attachment",
        "filename": "site-check.pdf",
        "media_type": "application/pdf",
        "sha256": "d" * 64,
        "checksum_verified_at": "2026-11-24T10:00:00+00:00",
    }
    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    before = {
        "date": "2026-11-20",
        "value": 12.5,
        "source_reference": "field-sheet-1",
        "verification_method": "manual reading",
        "verification_status": "verified",
        "reviewed_by": "Reviewer A",
        "reviewed_at": "2026-11-24T09:00:00+00:00",
        "review_notes": "Reviewed source",
        "review_checklist": checklist,
        "reviewed_attachments": [reference],
    }
    correction = {
        "previous_value": 12.5,
        "corrected_value": 13.0,
        "previous_source_reference": "field-sheet-1",
        "corrected_source_reference": "field-sheet-2",
        "previous_verification_method": "manual reading",
        "corrected_method": "calibrated reading",
        "corrected_by": "Reviewer B",
        "corrected_at": "2026-11-24T10:00:00+00:00",
        "reason": "Updated field sheet",
        "previous_verification_status": "verified",
        "review_checklist": checklist,
        "previous_reviewed_attachments": [reference],
    }
    after = {
        "date": "2026-11-20",
        "value": 13.0,
        "source_reference": "field-sheet-2",
        "verification_method": "calibrated reading",
        "verification_status": "recorded_unverified",
        "reviewed_by": "Reviewer B",
        "reviewed_at": "2026-11-24T10:00:00+00:00",
        "review_notes": (
            "Corrected; new evidence requires independent review. Updated field sheet."
        ),
        "review_checklist": checklist,
        "reviewed_attachments": [],
        "correction_history": [correction],
    }
    monitoring = tmp_path / "correction-attachment-monitoring.sqlite3"
    evidence = tmp_path / "correction-attachment-evidence.sqlite3"
    connection = sqlite3.connect(monitoring)
    connection.execute(
        "CREATE TABLE monitoring_events (plan_id TEXT, version INTEGER, manifest_json TEXT)"
    )
    connection.executemany(
        "INSERT INTO monitoring_events VALUES (?, ?, ?)",
        [
            (
                "plan-correction-attachment",
                1,
                _canonical({"indicators": [{"indicator_id": "heat", "observations": [before]}]}),
            ),
            (
                "plan-correction-attachment",
                2,
                _canonical({"indicators": [{"indicator_id": "heat", "observations": [after]}]}),
            ),
        ],
    )
    connection.commit()
    connection.close()
    connection = sqlite3.connect(evidence)
    connection.execute(
        """CREATE TABLE observation_evidence (
            attachment_id TEXT, plan_id TEXT, indicator_id TEXT,
            observation_date TEXT, filename TEXT, media_type TEXT,
            sha256 TEXT, byte_size INTEGER, storage_key TEXT
        )"""
    )
    connection.commit()
    connection.close()

    result = _verify_reviewed_attachment_objects(monitoring, evidence)

    assert result["status"] == "hold"
    assert any(
        failure["type"] == "correction_attachment_missing_from_evidence_store"
        for failure in result["failures"]
    )


def test_correction_prior_attachment_metadata_is_reconciled(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import _verify_reviewed_attachment_objects
    from heatadapt.monitoring_store import _canonical

    reference = {
        "attachment_id": "historic-review-attachment",
        "filename": "site-check.pdf",
        "media_type": "application/pdf",
        "sha256": "e" * 64,
        "checksum_verified_at": "2026-11-24T07:00:00+00:00",
    }
    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    before = {
        "date": "2026-11-20",
        "value": 12.5,
        "source_reference": "field-sheet-1",
        "verification_method": "manual reading",
        "verification_status": "verified",
        "reviewed_by": "Reviewer A",
        "reviewed_at": "2026-11-24T08:00:00+00:00",
        "review_notes": "Reviewed source",
        "review_checklist": checklist,
        "reviewed_attachments": [reference],
    }
    correction = {
        "previous_value": 12.5,
        "corrected_value": 13.0,
        "previous_source_reference": "field-sheet-1",
        "corrected_source_reference": "field-sheet-2",
        "previous_verification_method": "manual reading",
        "corrected_method": "calibrated reading",
        "corrected_by": "Reviewer B",
        "corrected_at": "2026-11-24T10:00:00+00:00",
        "reason": "Updated field sheet",
        "previous_verification_status": "verified",
        "review_checklist": checklist,
        "previous_reviewed_attachments": [reference],
    }
    after = {
        "date": "2026-11-20",
        "value": 13.0,
        "source_reference": "field-sheet-2",
        "verification_method": "calibrated reading",
        "verification_status": "recorded_unverified",
        "reviewed_by": "Reviewer B",
        "reviewed_at": "2026-11-24T10:00:00+00:00",
        "review_notes": "Corrected; new evidence requires independent review. Updated field sheet.",
        "review_checklist": checklist,
        "reviewed_attachments": [],
        "correction_history": [correction],
    }
    monitoring = tmp_path / "correction-attachment-valid-monitoring.sqlite3"
    evidence = tmp_path / "correction-attachment-valid-evidence.sqlite3"
    connection = sqlite3.connect(monitoring)
    connection.execute(
        "CREATE TABLE monitoring_events (plan_id TEXT, version INTEGER, manifest_json TEXT)"
    )
    connection.executemany(
        "INSERT INTO monitoring_events VALUES (?, ?, ?)",
        [
            (
                "plan-correction-attachment-valid",
                1,
                _canonical({"indicators": [{"indicator_id": "heat", "observations": [before]}]}),
            ),
            (
                "plan-correction-attachment-valid",
                2,
                _canonical({"indicators": [{"indicator_id": "heat", "observations": [after]}]}),
            ),
        ],
    )
    connection.commit()
    connection.close()
    connection = sqlite3.connect(evidence)
    connection.execute(
        """CREATE TABLE observation_evidence (
            attachment_id TEXT, plan_id TEXT, indicator_id TEXT,
            observation_date TEXT, filename TEXT, media_type TEXT,
            sha256 TEXT, byte_size INTEGER, storage_key TEXT
        )"""
    )
    connection.execute(
        "INSERT INTO observation_evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "historic-review-attachment",
            "plan-correction-attachment-valid",
            "heat",
            "2026-11-20",
            "site-check.pdf",
            "application/pdf",
            "e" * 64,
            1500,
            "ee/" + "e" * 64,
        ),
    )
    connection.commit()
    connection.close()

    result = _verify_reviewed_attachment_objects(monitoring, evidence)

    assert result["status"] == "consistent"
    assert result["reviewed_attachment_references_checked"] == 1


def _review_history_events_for_correction_recheck(
    correction_reviewer: str,
    correction_time: str,
    review_reviewer: str,
    review_time: str,
    review_checklist: dict[str, bool] | None,
) -> list[sqlite3.Row]:
    from heatadapt.monitoring_store import _canonical

    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    original = {
        "date": "2026-11-20",
        "value": 12.5,
        "source_reference": "field-sheet-1",
        "verification_method": "manual reading",
        "verification_status": "recorded_unverified",
        "reviewed_attachments": [],
        "correction_history": [],
    }
    correction = {
        "previous_value": 12.5,
        "corrected_value": 13.0,
        "previous_source_reference": "field-sheet-1",
        "corrected_source_reference": "field-sheet-2",
        "previous_verification_method": "manual reading",
        "corrected_method": "calibrated reading",
        "corrected_by": correction_reviewer,
        "corrected_at": correction_time,
        "reason": "Updated field sheet",
        "previous_verification_status": "recorded_unverified",
        "review_checklist": checklist,
        "previous_reviewed_attachments": [],
    }
    corrected = {
        **original,
        "value": 13.0,
        "source_reference": "field-sheet-2",
        "verification_method": "calibrated reading",
        "reviewed_by": correction_reviewer,
        "reviewed_at": correction_time,
        "review_notes": "Corrected; new evidence requires independent review. Updated field sheet.",
        "review_checklist": checklist,
        "correction_history": [correction],
    }
    reviewed = {
        **corrected,
        "verification_status": "verified",
        "reviewed_by": review_reviewer,
        "reviewed_at": review_time,
        "review_notes": "Independent review of corrected source.",
        "review_checklist": review_checklist,
    }
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE events (plan_id TEXT, version INTEGER, manifest_json TEXT)")
    manifests = [original, corrected, reviewed]
    connection.executemany(
        "INSERT INTO events VALUES (?, ?, ?)",
        [
            (
                "plan-correction-review",
                version,
                _canonical(
                    {
                        "indicators": [
                            {
                                "indicator_id": "heat",
                                "observations": [manifest],
                            }
                        ],
                    }
                ),
            )
            for version, manifest in enumerate(manifests, start=1)
        ],
    )
    rows = connection.execute("SELECT * FROM events ORDER BY version").fetchall()
    # Keep the in-memory database alive for the lifetime of its rows.
    _REVIEW_HISTORY_TEST_CONNECTIONS.append(connection)
    return rows


_REVIEW_HISTORY_TEST_CONNECTIONS: list[sqlite3.Connection] = []


def test_post_correction_review_requires_distinct_reviewer_and_later_timestamp() -> None:
    from heatadapt.monitoring_recovery import _review_decision_history_errors

    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    valid = _review_history_events_for_correction_recheck(
        "Correction Reviewer",
        "2026-11-24T10:00:00+00:00",
        "Independent Reviewer",
        "2026-11-24T11:00:00+00:00",
        checklist,
    )
    assert _review_decision_history_errors(valid) == []

    same_reviewer = _review_history_events_for_correction_recheck(
        "Correction Reviewer",
        "2026-11-24T10:00:00+00:00",
        " correction reviewer ",
        "2026-11-24T11:00:00+00:00",
        checklist,
    )
    assert any(
        "other than the correction author" in item["detail"]
        for item in _review_decision_history_errors(same_reviewer)
    )


def test_post_correction_review_timestamp_must_follow_correction() -> None:
    from heatadapt.monitoring_recovery import _review_decision_history_errors

    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    events = _review_history_events_for_correction_recheck(
        "Correction Reviewer",
        "2026-11-24T10:00:00+00:00",
        "Independent Reviewer",
        "2026-11-24T10:00:00+00:00",
        checklist,
    )
    assert any(
        "must have a later timestamp" in item["detail"]
        for item in _review_decision_history_errors(events)
    )


def test_post_correction_review_requires_fresh_complete_checklist() -> None:
    from heatadapt.monitoring_recovery import _review_decision_history_errors

    events = _review_history_events_for_correction_recheck(
        "Correction Reviewer",
        "2026-11-24T10:00:00+00:00",
        "Independent Reviewer",
        "2026-11-24T11:00:00+00:00",
        {"source_material_examined": True},
    )
    assert any(
        "fresh complete evidence checklist" in item["detail"]
        for item in _review_decision_history_errors(events)
    )


def test_correction_must_follow_the_reviewed_decision_it_supersedes() -> None:
    from heatadapt.monitoring_recovery import _correction_history_errors
    from heatadapt.monitoring_store import _canonical

    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    before = {
        "date": "2026-11-20",
        "value": 12.5,
        "source_reference": "source-a",
        "verification_method": "manual",
        "verification_status": "verified",
        "reviewed_by": "Reviewer A",
        "reviewed_at": "2026-11-24T10:00:00+00:00",
        "review_notes": "Checked",
        "review_checklist": checklist,
        "reviewed_attachments": [],
    }
    correction = {
        "previous_value": 12.5,
        "corrected_value": 13.0,
        "previous_source_reference": "source-a",
        "corrected_source_reference": "source-b",
        "previous_verification_method": "manual",
        "corrected_method": "calibrated",
        "corrected_by": "Reviewer B",
        "corrected_at": "2026-11-24T10:00:00+00:00",
        "reason": "Transcription correction",
        "previous_verification_status": "verified",
        "review_checklist": checklist,
        "previous_reviewed_attachments": [],
    }
    after = {
        **before,
        "value": 13.0,
        "source_reference": "source-b",
        "verification_method": "calibrated",
        "verification_status": "recorded_unverified",
        "reviewed_by": "Reviewer B",
        "reviewed_at": correction["corrected_at"],
        "review_notes": "Corrected; new evidence requires independent review. Transcription correction.",
        "review_checklist": checklist,
        "reviewed_attachments": [],
        "correction_history": [correction],
    }
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE events (plan_id TEXT, version INTEGER, manifest_json TEXT, recorded_at TEXT)"
    )
    for version, observation in enumerate((before, after), start=1):
        connection.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?)",
            (
                "plan-correction-order",
                version,
                _canonical(
                    {"indicators": [{"indicator_id": "heat", "observations": [observation]}]}
                ),
                f"2026-11-24T{9 + version:02d}:00:00+00:00",
            ),
        )
    events = connection.execute("SELECT * FROM events ORDER BY version").fetchall()
    failures = _correction_history_errors(events)
    connection.close()
    assert any(
        "correction must follow the reviewed decision" in item["detail"] for item in failures
    )


def test_repeated_corrections_require_strictly_increasing_timestamps() -> None:
    from heatadapt.monitoring_recovery import _correction_history_errors
    from heatadapt.monitoring_store import _canonical

    checklist = {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }
    original = {
        "date": "2026-11-20",
        "value": 10.0,
        "source_reference": "a",
        "verification_method": "manual",
        "verification_status": "recorded_unverified",
        "reviewed_attachments": [],
    }
    first = {
        "previous_value": 10.0,
        "corrected_value": 11.0,
        "previous_source_reference": "a",
        "corrected_source_reference": "b",
        "previous_verification_method": "manual",
        "corrected_method": "calibrated",
        "corrected_by": "Reviewer A",
        "corrected_at": "2026-11-24T10:00:00+00:00",
        "reason": "First correction",
        "previous_verification_status": "recorded_unverified",
        "review_checklist": checklist,
        "previous_reviewed_attachments": [],
    }
    second = {
        "previous_value": 11.0,
        "corrected_value": 12.0,
        "previous_source_reference": "b",
        "corrected_source_reference": "c",
        "previous_verification_method": "calibrated",
        "corrected_method": "recalibrated",
        "corrected_by": "Reviewer B",
        "corrected_at": "2026-11-24T10:00:00+00:00",
        "reason": "Second correction",
        "previous_verification_status": "recorded_unverified",
        "review_checklist": checklist,
        "previous_reviewed_attachments": [],
    }
    revised = {
        **original,
        "value": 12.0,
        "source_reference": "c",
        "verification_method": "recalibrated",
        "reviewed_by": "Reviewer B",
        "reviewed_at": second["corrected_at"],
        "review_notes": "Corrected; new evidence requires independent review. Second correction.",
        "review_checklist": checklist,
        "correction_history": [first, second],
    }
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE events (plan_id TEXT, version INTEGER, manifest_json TEXT, recorded_at TEXT)"
    )
    for version, observation in enumerate((original, revised), start=1):
        connection.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?)",
            (
                "plan-repeated-correction",
                version,
                _canonical(
                    {"indicators": [{"indicator_id": "heat", "observations": [observation]}]}
                ),
                "2026-11-24T12:00:00+00:00",
            ),
        )
    events = connection.execute("SELECT * FROM events ORDER BY version").fetchall()
    failures = _correction_history_errors(events)
    connection.close()
    assert any("strictly later timestamp" in item["detail"] for item in failures)


def test_reviewed_attachment_checksum_time_must_precede_review(
    tmp_path: Path,
) -> None:
    from heatadapt.monitoring_recovery import _verify_reviewed_attachment_objects
    from heatadapt.monitoring_store import _canonical

    reference = {
        "attachment_id": "late-checksum-attachment",
        "filename": "review.pdf",
        "media_type": "application/pdf",
        "sha256": "f" * 64,
        "checksum_verified_at": "2026-11-24T12:00:00+00:00",
    }
    observation = {
        "date": "2026-11-20",
        "value": 20.0,
        "source_reference": "source",
        "verification_method": "manual",
        "verification_status": "verified",
        "reviewed_by": "Reviewer",
        "reviewed_at": "2026-11-24T11:00:00+00:00",
        "review_notes": "Reviewed",
        "reviewed_attachments": [reference],
    }
    monitoring = tmp_path / "late-checksum-monitoring.sqlite3"
    evidence = tmp_path / "late-checksum-evidence.sqlite3"
    connection = sqlite3.connect(monitoring)
    connection.execute(
        "CREATE TABLE monitoring_events (plan_id TEXT, version INTEGER, manifest_json TEXT)"
    )
    connection.execute(
        "INSERT INTO monitoring_events VALUES (?, ?, ?)",
        (
            "plan-late-checksum",
            1,
            _canonical({"indicators": [{"indicator_id": "heat", "observations": [observation]}]}),
        ),
    )
    connection.commit()
    connection.close()
    connection = sqlite3.connect(evidence)
    connection.execute(
        """CREATE TABLE observation_evidence (
            attachment_id TEXT, plan_id TEXT, indicator_id TEXT,
            observation_date TEXT, filename TEXT, media_type TEXT,
            sha256 TEXT, byte_size INTEGER, storage_key TEXT
        )"""
    )
    connection.execute(
        "INSERT INTO observation_evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "late-checksum-attachment",
            "plan-late-checksum",
            "heat",
            "2026-11-20",
            "review.pdf",
            "application/pdf",
            "f" * 64,
            1000,
            "ff/" + "f" * 64,
        ),
    )
    connection.commit()
    connection.close()
    result = _verify_reviewed_attachment_objects(monitoring, evidence)
    assert result["status"] == "hold"
    assert any(
        failure["type"] == "reviewed_attachment_timestamp_invalid" for failure in result["failures"]
    )


def test_coordinated_backup_rejects_snapshot_inventory_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    _add_valid_monitoring_plan(monitoring, "snapshot-plan")
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "snapshot-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )

    manifest_path = backup / "COORDINATED-BACKUP.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    inventory = manifest["monitoring_snapshot_inventory"]
    assert len(inventory) == 1
    assert inventory[0]["plan_id"] == "snapshot-plan"
    inventory[0]["snapshot_id"] = "0" * 64
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + chr(10),
        encoding="utf-8",
    )

    result = verify_coordinated_backup(backup)
    assert result["status"] == "hold"
    assert result["monitoring_store"]["snapshot_inventory_assessment"]["status"] == "hold"
    assert result["monitoring_store"]["snapshot_inventory_assessment"]["failures"]
    assert result["recovery_report"]["status"] == "hold"
    assert result["recovery_report"]["check_summary"]["held"] >= 1
    assert any(check["status"] == "hold" for check in result["recovery_report"]["checks"])


def test_coordinated_backup_rejects_alert_change_even_after_file_inventory_rebuild(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import hashlib
    import json

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    _add_valid_monitoring_plan(monitoring, "alert-snapshot-plan")
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "alert-snapshot-backup"
    create_coordinated_backup(
        backup,
        writes_paused=True,
        monitoring_database=monitoring,
    )

    connection = sqlite3.connect(backup / "monitoring.sqlite3")
    connection.execute(
        """INSERT INTO monitoring_alert_reviews
        (alert_id, plan_id, indicator_id, disposition, reviewer, notes, reviewed_at)
        VALUES ('alert-new', 'alert-snapshot-plan', 'ind-1', 'reviewed',
                'Reviewer', 'Reviewed after capture.', '2026-11-25T12:00:00+00:00')"""
    )
    connection.commit()
    connection.close()

    manifest_path = backup / "COORDINATED-BACKUP.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    database_path = backup / "monitoring.sqlite3"
    digest = hashlib.sha256(database_path.read_bytes()).hexdigest()
    for item in manifest["files"]:
        if item["path"] == "monitoring.sqlite3":
            item["sha256"] = digest
            item["byte_size"] = database_path.stat().st_size
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + chr(10),
        encoding="utf-8",
    )

    result = verify_coordinated_backup(backup)
    assert result["status"] == "hold"
    assert result["outer_inventory"]["valid"] is True
    assert result["monitoring_store"]["snapshot_inventory_assessment"]["status"] == "hold"


def test_consolidated_recovery_report_explains_hold_conditions() -> None:
    from heatadapt.monitoring_recovery import _build_recovery_verification_report

    report = _build_recovery_verification_report(
        outer_inventory_valid=False,
        outer_inventory_failures={
            "missing_files": ["monitoring.sqlite3"],
            "unexpected_files": [],
            "checksum_or_size_mismatches": [],
        },
        evidence_result={"status": "verified", "failures": []},
        monitoring_integrity="ok",
        schema_valid=True,
        history_check={
            "status": "verified",
            "plans_checked": 2,
            "events_checked": 5,
            "alert_reviews_checked": 1,
            "import_batches_checked": 2,
            "failures": [],
        },
        snapshot_inventory_check={
            "status": "hold",
            "plans_checked": 0,
            "failures": [
                {"type": "snapshot_inventory_mismatch", "detail": "snapshot digest differs"},
            ],
        },
        limitations=["Application cutover has not been tested."],
    )
    assert report["status"] == "hold"
    assert report["check_summary"] == {"total": 6, "passed": 4, "held": 2}
    assert report["failure_details"]["outer_inventory"]["missing_files"] == [
        "monitoring.sqlite3",
    ]
    assert report["failure_details"]["snapshot_identity"][0]["type"] == (
        "snapshot_inventory_mismatch"
    )
    assert "Do not rely on this backup" in report["decision"]
    assert report["limitations"] == ["Application cutover has not been tested."]


def test_coordinated_backup_aborts_if_live_monitoring_changes_during_copy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import heatadapt.monitoring_recovery as recovery

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    _add_valid_monitoring_plan(monitoring, "live-change-plan")
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    original_snapshot = recovery._monitoring_snapshot_inventory

    def change_live_database_before_recheck(
        database_path: str | Path,
        captured_at: str,
    ) -> list[dict[str, object]]:
        if Path(database_path).resolve() == monitoring.resolve():
            connection = sqlite3.connect(monitoring)
            try:
                connection.execute(
                    "UPDATE monitoring_records SET current_hash = ?",
                    ("f" * 64,),
                )
                connection.commit()
            finally:
                connection.close()
        return original_snapshot(database_path, captured_at)

    monkeypatch.setattr(
        recovery,
        "_monitoring_snapshot_inventory",
        change_live_database_before_recheck,
    )
    destination = tmp_path / "coordinated-backup"

    with pytest.raises(CoordinatedBackupError, match="changed while"):
        recovery.create_coordinated_backup(
            destination,
            writes_paused=True,
            monitoring_database=monitoring,
        )

    assert not destination.exists()
    assert not list(tmp_path.glob(".coordinated-backup.*.tmp"))
