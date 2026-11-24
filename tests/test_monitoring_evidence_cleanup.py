from __future__ import annotations

from datetime import UTC, datetime, timedelta

from heatadapt.monitoring_evidence import inspect_and_cleanup_evidence_storage


def test_evidence_storage_cleanup_is_dry_run_by_default(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    monkeypatch.setenv("HEATADAPT_EVIDENCE_DIR", str(root))
    orphan = root / "objects" / "ab" / ("ab" * 32)
    orphan.parent.mkdir(parents=True)
    orphan.write_bytes(b"orphaned-content")
    stale_temp = root / "objects" / "cd" / ".upload.tmp"
    stale_temp.parent.mkdir(parents=True)
    stale_temp.write_bytes(b"partial")
    old = (datetime.now(UTC) - timedelta(hours=30)).timestamp()
    import os
    os.utime(orphan, (old, old))
    os.utime(stale_temp, (old, old))

    report = inspect_and_cleanup_evidence_storage()
    assert report["mode"] == "dry_run"
    assert report["candidate_count"] == 2
    assert report["removed_count"] == 0
    assert orphan.exists() and stale_temp.exists()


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
