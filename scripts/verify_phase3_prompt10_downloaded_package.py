#!/usr/bin/env python3
"""Independently verify the downloaded Prompt 10 GitHub Actions source package."""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOWNLOAD = ROOT / "artifacts" / "downloaded_prompt10"
EXPECTED_RUN_ID = 53095662865
EXPECTED_PACKAGE_SHA256 = "238b28fd82b78b377899224ad252c6e29feefe638f557033bf9accd74927324c"
EXPECTED_SOURCE_COUNT = 53
EXPECTED_SOURCE_BYTES = 1_888_377_137


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    package_path = DOWNLOAD / "phase3_blantyre_source_package.zip"
    receipt_path = DOWNLOAD / "phase3_prompt10_source_package_receipt.json"
    if not package_path.is_file() or not receipt_path.is_file():
        raise SystemExit("Downloaded artifact is missing the package ZIP or receipt.")

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("status") != "success":
        raise SystemExit("Build receipt does not report success.")
    if receipt.get("package_archive_sha256") != EXPECTED_PACKAGE_SHA256:
        raise SystemExit("Receipt package SHA256 differs from the successful build record.")
    if receipt.get("source_file_count") != EXPECTED_SOURCE_COUNT:
        raise SystemExit("Receipt source file count differs from expected.")
    if receipt.get("source_file_bytes") != EXPECTED_SOURCE_BYTES:
        raise SystemExit("Receipt source byte count differs from expected.")

    actual_archive_sha = sha256_file(package_path)
    if actual_archive_sha != EXPECTED_PACKAGE_SHA256:
        raise SystemExit(f"Package archive SHA256 mismatch: {actual_archive_sha}")

    with zipfile.ZipFile(package_path) as archive:
        corrupt_member = archive.testzip()
        if corrupt_member:
            raise SystemExit(f"ZIP CRC failure in member: {corrupt_member}")
        names = set(archive.namelist())
        prefix = "phase3_blantyre_source_package/"
        manifest_name = prefix + "source_package_manifest.json"
        sums_name = prefix + "SHA256SUMS.txt"
        if manifest_name not in names or sums_name not in names:
            raise SystemExit("Package manifest or SHA256SUMS file is missing.")
        manifest_bytes = archive.read(manifest_name)
        manifest = json.loads(manifest_bytes)
        if manifest.get("file_count") != EXPECTED_SOURCE_COUNT:
            raise SystemExit("Embedded manifest file count mismatch.")
        if manifest.get("total_file_bytes") != EXPECTED_SOURCE_BYTES:
            raise SystemExit("Embedded manifest source byte count mismatch.")
        if len(manifest.get("accepted_sources", [])) != 5:
            raise SystemExit("Expected five accepted source groups.")
        if manifest.get("openstreetmap_verification", {}).get("feature_count") != 198547:
            raise SystemExit("OSM feature count mismatch.")
        if len(manifest.get("copernicus_dem_tiles", [])) != 4:
            raise SystemExit("Expected four Copernicus DEM tiles.")

        sums_text = archive.read(sums_name).decode("utf-8")
        entries = {}
        for line in sums_text.splitlines():
            digest, relative_path = line.split("  ", 1)
            entries[relative_path] = digest
        manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
        if entries.get("source_package_manifest.json") != manifest_digest:
            raise SystemExit("Manifest checksum does not match SHA256SUMS.")

        checked = 0
        for row in manifest["files"]:
            relative = row["path"]
            member = prefix + relative
            if member not in names:
                raise SystemExit(f"Manifest file missing from archive: {relative}")
            expected = row["sha256"]
            if entries.get(relative) != expected:
                raise SystemExit(f"SHA256SUMS entry differs from manifest: {relative}")
            with archive.open(member) as source:
                digest = hashlib.sha256()
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
            if digest.hexdigest() != expected:
                raise SystemExit(f"File checksum mismatch: {relative}")
            checked += 1

    result = {
        "status": "success",
        "workflow_run_id": EXPECTED_RUN_ID,
        "package_archive_sha256": actual_archive_sha,
        "source_file_count": checked,
        "source_file_bytes": EXPECTED_SOURCE_BYTES,
        "zip_crc_check": "passed",
        "manifest_and_sha256s": "passed",
        "all_source_file_sha256": "passed",
        "accepted_source_count": 5,
        "osm_feature_count": 198547,
        "dem_tile_count": 4,
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
