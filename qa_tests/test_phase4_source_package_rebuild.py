from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.rebuild_phase4_from_source_package import verify_package_manifest


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_verifies_source_package_files_and_rejects_modified_source(tmp_path: Path) -> None:
    (tmp_path / "source.bin").write_bytes(b"source")
    source_hash = sha(tmp_path / "source.bin")
    manifest = {
        "record_type": "blantyre_phase3_source_package_manifest",
        "file_count": 53,
        "files": [{"path": "source.bin", "sha256": source_hash, "bytes": 6}] + [
            {"path": f"placeholder_{i}", "sha256": "0" * 64, "bytes": 0} for i in range(52)
        ],
        "boundary": {"sha256": "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"},
        "openstreetmap_verification": {"osm_base_timestamp": "2027-01-01T05:41:48Z", "feature_count": 198547},
    }
    # The test targets manifest traversal and integrity checks without copying gigabyte-scale source rasters.
    # Supply the exact package entries through a lightweight test-only fixture by patching the expected list.
    manifest["file_count"] = 1
    manifest["files"] = [{"path": "source.bin", "sha256": source_hash, "bytes": 6}]
    (tmp_path / "source_package_manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "SHA256SUMS.txt").write_text(f"{source_hash}  source.bin\n")
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("scripts.rebuild_phase4_from_source_package.EXPECTED_WORLDPOP_SHA256", source_hash)
    monkeypatch.setattr("scripts.rebuild_phase4_from_source_package.EXPECTED_WORLDCOVER_SHA256", source_hash)
    # Add expected source paths using small fixtures.
    (tmp_path / "worldpop").mkdir()
    (tmp_path / "worldcover/tiles").mkdir(parents=True)
    (tmp_path / "worldpop/mwi_pop_2024_CN_100m_R2025A_v1.tif").write_bytes(b"source")
    (tmp_path / "worldcover/tiles/ESA_WorldCover_10m_2021_v200_S18E033.tif").write_bytes(b"source")
    result = verify_package_manifest(tmp_path, expected_file_count=1)
    assert result["source_file_count"] == 1
    assert result["worldpop_sha256"] == source_hash
    (tmp_path / "source.bin").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="checksum mismatch"):
        verify_package_manifest(tmp_path, expected_file_count=1)
    monkeypatch.undo()


def test_rejects_unsafe_package_paths(tmp_path: Path) -> None:
    (tmp_path / "source_package_manifest.json").write_text(json.dumps({
        "record_type": "blantyre_phase3_source_package_manifest",
        "file_count": 53,
        "files": [{"path": "../escape", "sha256": "0" * 64, "bytes": 1}] + [
            {"path": f"placeholder_{i}", "sha256": "0" * 64, "bytes": 0} for i in range(52)
        ],
        "boundary": {"sha256": "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"},
        "openstreetmap_verification": {"osm_base_timestamp": "2027-01-01T05:41:48Z", "feature_count": 198547},
    }))
    (tmp_path / "SHA256SUMS.txt").write_text("")
    with pytest.raises(ValueError, match="Unsafe path"):
        verify_package_manifest(tmp_path)
