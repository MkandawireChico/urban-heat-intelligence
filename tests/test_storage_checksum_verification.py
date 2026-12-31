"""Tests for the offline Supabase Storage export checksum verifier."""

import hashlib
import json
from pathlib import Path

from scripts.verify_storage_export import verify_export


def _snapshot(path: Path, objects: list[dict]) -> Path:
    snapshot = {
        "objects": objects,
    }
    path.write_text(json.dumps(snapshot), encoding="utf-8")
    return path


def test_export_verifier_hashes_registered_objects(tmp_path: Path) -> None:
    payload = b"boundary-content"
    digest = hashlib.sha256(payload).hexdigest()
    export = tmp_path / "export"
    object_path = "published/boundaries/city.geojson"
    target = export / object_path
    target.parent.mkdir(parents=True)
    target.write_bytes(payload)
    snapshot = _snapshot(
        tmp_path / "snapshot.json",
        [
            {
                "name": object_path,
                "registry_match": True,
                "registry_checksum_sha256": digest,
                "registry_size_bytes": len(payload),
            }
        ],
    )

    report = verify_export(export, snapshot)

    assert report["summary"]["verified"] == 1
    assert report["summary"]["mismatched"] == 0
    assert report["objects"][0]["actual_sha256"] == digest


def test_export_verifier_detects_checksum_and_size_mismatch(tmp_path: Path) -> None:
    export = tmp_path / "export"
    object_path = "incoming/data.json"
    target = export / object_path
    target.parent.mkdir(parents=True)
    target.write_bytes(b"changed")
    snapshot = _snapshot(
        tmp_path / "snapshot.json",
        [
            {
                "name": object_path,
                "registry_match": True,
                "registry_checksum_sha256": hashlib.sha256(b"original").hexdigest(),
                "registry_size_bytes": len(b"original"),
            }
        ],
    )

    report = verify_export(export, snapshot)

    assert report["summary"]["mismatched"] == 1
    assert report["objects"][0]["checksum_matches"] is False
    assert report["objects"][0]["size_matches"] is False


def test_export_verifier_reports_missing_and_unregistered_objects(tmp_path: Path) -> None:
    export = tmp_path / "export"
    export.mkdir()
    unregistered_path = "deployment/archive.zip"
    target = export / unregistered_path
    target.parent.mkdir(parents=True)
    target.write_bytes(b"archive")
    snapshot = _snapshot(
        tmp_path / "snapshot.json",
        [
            {
                "name": "incoming/missing.json",
                "registry_match": True,
                "registry_checksum_sha256": hashlib.sha256(b"x").hexdigest(),
                "registry_size_bytes": 1,
            },
            {
                "name": unregistered_path,
                "registry_match": False,
                "registry_checksum_sha256": None,
                "registry_size_bytes": None,
            },
        ],
    )

    report = verify_export(export, snapshot)

    assert report["summary"]["missing"] == 1
    assert report["summary"]["present_unregistered"] == 1


def test_export_verifier_rejects_paths_outside_export_root(tmp_path: Path) -> None:
    snapshot = _snapshot(
        tmp_path / "snapshot.json",
        [
            {
                "name": "../outside.json",
                "registry_match": False,
                "registry_checksum_sha256": None,
                "registry_size_bytes": None,
            }
        ],
    )

    try:
        verify_export(tmp_path / "export", snapshot)
    except ValueError as error:
        assert "escapes export directory" in str(error)
    else:
        raise AssertionError("Expected unsafe Storage path to be rejected")
