from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from heatadapt.monitoring_recovery import (
    CoordinatedBackupError,
    create_coordinated_backup,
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
        """)
        connection.commit()
    finally:
        connection.close()


def test_coordinated_backup_requires_write_pause_attestation(tmp_path: Path) -> None:
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    with pytest.raises(CoordinatedBackupError, match="writes"):
        create_coordinated_backup(
            tmp_path / "backup", writes_paused=False,
            monitoring_database=monitoring,
        )


def test_coordinated_backup_captures_and_verifies_both_stores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    created = create_coordinated_backup(
        backup, writes_paused=True, monitoring_database=monitoring,
    )
    assert created["status"] == "backup_created"
    assert (backup / "evidence-store" / "evidence.sqlite3").is_file()
    assert (backup / "monitoring.sqlite3").is_file()
    verified = verify_coordinated_backup(backup)
    assert verified["status"] == "verified"
    assert verified["evidence_store"]["status"] == "verified"
    assert verified["monitoring_store"]["sqlite_integrity_check"] == "ok"


def test_coordinated_backup_detects_monitoring_database_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup, writes_paused=True, monitoring_database=monitoring,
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
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from heatadapt.monitoring_recovery import restore_coordinated_backup_to_staging

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup, writes_paused=True, monitoring_database=monitoring,
    )
    restored = tmp_path / "restored"
    result = restore_coordinated_backup_to_staging(
        backup, restored, writes_paused=True,
    )
    assert result["status"] == "coordinated_staged_restore_verified"
    assert (restored / "monitoring.sqlite3").is_file()
    assert (restored / "evidence-store" / "evidence.sqlite3").is_file()
    assert result["activation_performed"] is False


def test_coordinated_restore_requires_write_pause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from heatadapt.monitoring_recovery import restore_coordinated_backup_to_staging

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup, writes_paused=True, monitoring_database=monitoring,
    )
    with pytest.raises(CoordinatedBackupError, match="writes"):
        restore_coordinated_backup_to_staging(
            backup, tmp_path / "restored", writes_paused=False,
        )


def test_coordinated_restore_refuses_existing_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from heatadapt.monitoring_recovery import restore_coordinated_backup_to_staging

    evidence_root = tmp_path / "live-evidence"
    monitoring = tmp_path / "monitoring.sqlite3"
    _monitoring_database(monitoring)
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(evidence_root))
    backup = tmp_path / "coordinated-backup"
    create_coordinated_backup(
        backup, writes_paused=True, monitoring_database=monitoring,
    )
    destination = tmp_path / "restored"
    destination.mkdir()
    with pytest.raises(CoordinatedBackupError, match="already exists"):
        restore_coordinated_backup_to_staging(
            backup, destination, writes_paused=True,
        )
