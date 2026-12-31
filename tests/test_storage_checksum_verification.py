"""Tests for the offline Supabase Storage export checksum verifier."""

import hashlib
import json
from pathlib import Path

import pytest

from scripts.verify_storage_export import verify_export


def _snapshot(path: Path, objects: list[dict]) -> Path:
    path.write_text(json.dumps({"objects": objects}), encoding="utf-8")
    return path


def test_export_verifier_hashes_registered_objects(tmp_path: Path) -> None:
    payload = b"boundary-content"
    digest = hashlib.sha256(payload).hexdigest()
    export = tmp_path / "export"
    object_path = "published/boundaries/city.geojson"
    target = export / object_path
    target.parent.mkdir(parents=True)
    target.write_bytes(payload)
    snapshot = _snapshot(tmp_path / "snapshot.json", [{
        "name": object_path, "registry_match": True,
        "registry_checksum_sha256": digest, "registry_size_bytes": len(payload),
    }])

    report = verify_export(export, snapshot)

    assert report["summary"]["verified"] == 1
    assert report["summary"]["mismatched"] == 0
    assert report["summary"]["unexpected_export_files"] == 0
    assert report["objects"][0]["actual_sha256"] == digest


def test_export_verifier_detects_checksum_and_size_mismatch(tmp_path: Path) -> None:
    export = tmp_path / "export"
    target = export / "incoming/data.json"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"changed")
    snapshot = _snapshot(tmp_path / "snapshot.json", [{
        "name": "incoming/data.json", "registry_match": True,
        "registry_checksum_sha256": hashlib.sha256(b"original").hexdigest(),
        "registry_size_bytes": len(b"original"),
    }])

    report = verify_export(export, snapshot)

    assert report["summary"]["mismatched"] == 1
    assert report["objects"][0]["checksum_matches"] is False
    assert report["objects"][0]["size_matches"] is False


def test_export_verifier_reports_missing_and_unregistered_objects(tmp_path: Path) -> None:
    export = tmp_path / "export"
    export.mkdir()
    target = export / "deployment/archive.zip"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"archive")
    snapshot = _snapshot(tmp_path / "snapshot.json", [
        {"name": "incoming/missing.json", "registry_match": True,
         "registry_checksum_sha256": hashlib.sha256(b"x").hexdigest(),
         "registry_size_bytes": 1},
        {"name": "deployment/archive.zip", "registry_match": False,
         "registry_checksum_sha256": None, "registry_size_bytes": None},
    ])

    report = verify_export(export, snapshot)

    assert report["summary"]["missing"] == 1
    assert report["summary"]["present_unregistered"] == 1
    assert report["summary"]["unexpected_export_files"] == 0


def test_export_verifier_detects_unexpected_files(tmp_path: Path) -> None:
    export = tmp_path / "export"
    target = export / "unlisted/object.bin"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"unexpected")
    snapshot = _snapshot(tmp_path / "snapshot.json", [])

    report = verify_export(export, snapshot)

    assert report["summary"]["unexpected_export_files"] == 1
    assert report["unexpected_files"] == ["unlisted/object.bin"]


def test_export_verifier_rejects_duplicate_inventory_paths(tmp_path: Path) -> None:
    path = "incoming/repeated.json"
    snapshot = _snapshot(tmp_path / "snapshot.json", [
        {"name": path, "registry_match": False},
        {"name": path, "registry_match": False},
    ])

    with pytest.raises(ValueError, match="duplicate object paths"):
        verify_export(tmp_path / "export", snapshot)


def test_export_verifier_rejects_paths_outside_export_root(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path / "snapshot.json", [{
        "name": "../outside.json", "registry_match": False,
        "registry_checksum_sha256": None, "registry_size_bytes": None,
    }])

    with pytest.raises(ValueError, match="escapes export directory"):
        verify_export(tmp_path / "export", snapshot)


def test_export_verifier_rejects_symlinked_objects(tmp_path: Path) -> None:
    export = tmp_path / "export"
    export.mkdir()
    external = tmp_path / "outside.bin"
    external.write_bytes(b"outside")
    (export / "object.bin").symlink_to(external)
    snapshot = _snapshot(tmp_path / "snapshot.json", [{
        "name": "object.bin", "registry_match": False,
        "registry_checksum_sha256": None, "registry_size_bytes": None,
    }])

    with pytest.raises(ValueError, match="symlink"):
        verify_export(export, snapshot)


def test_export_verifier_rejects_symlink_aliases_inside_export_root(tmp_path: Path) -> None:
    export = tmp_path / "export"
    export.mkdir()
    target = export / "real.bin"
    target.write_bytes(b"real")
    (export / "alias.bin").symlink_to(target)
    snapshot = _snapshot(tmp_path / "snapshot.json", [{
        "name": "alias.bin", "registry_match": False,
        "registry_checksum_sha256": None, "registry_size_bytes": None,
    }])

    with pytest.raises(ValueError, match="symlink"):
        verify_export(export, snapshot)
