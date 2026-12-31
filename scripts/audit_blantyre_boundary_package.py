"""Read-only integrity audit for the verified Blantyre boundary delivery ZIP."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import PurePosixPath
from typing import Any

EXPECTED_DELIVERY_SHA256 = (
    "696718b3a8cd996aade0207bb3a8c446e340c51f22ed65e9c7ea51948cd7bedb"
)
EXPECTED_SOURCE_ARCHIVE_SHA256 = (
    "8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7"
)
REQUIRED_BASENAMES = {
    "README.txt",
    "BOUNDARY_QA_REPORT.json",
    "MWI_BlantyreCity.shp",
    "MWI_BlantyreCity.shx",
    "MWI_BlantyreCity.dbf",
    "MWI_BlantyreCity.prj",
    "blantyre_wards_2018.geojson",
    "blantyre_city_2018.geojson",
    "blantyre_boundaries_2018.gpkg",
    "source_archive_original.zip",
}


def sha256_bytes(value: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(value)
    return digest.hexdigest()


def audit_package(
    package_path: str,
    *,
    expected_delivery_sha256: str = EXPECTED_DELIVERY_SHA256,
    expected_source_sha256: str = EXPECTED_SOURCE_ARCHIVE_SHA256,
) -> dict[str, Any]:
    """Verify archive identity, ZIP integrity, safe paths and required package members."""
    from pathlib import Path

    package = Path(package_path)
    if not package.is_file():
        raise FileNotFoundError(package)

    package_hash = hashlib.sha256(package.read_bytes()).hexdigest()
    if package_hash.lower() != expected_delivery_sha256.lower():
        raise ValueError(
            "Delivery package checksum mismatch: "
            f"expected {expected_delivery_sha256}, received {package_hash}"
        )

    with zipfile.ZipFile(package) as archive:
        members = archive.infolist()
        names = [member.filename for member in members]
        if len(names) != len(set(names)):
            raise ValueError("Delivery package contains duplicate member paths.")

        unsafe = []
        for name in names:
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name:
                unsafe.append(name)
        if unsafe:
            raise ValueError(f"Delivery package contains unsafe member paths: {unsafe}")

        corrupt_member = archive.testzip()
        if corrupt_member is not None:
            raise ValueError(f"ZIP CRC validation failed for member: {corrupt_member}")

        by_basename: dict[str, list[str]] = {}
        for name in names:
            if not name.endswith("/"):
                by_basename.setdefault(PurePosixPath(name).name, []).append(name)

        missing = sorted(REQUIRED_BASENAMES - set(by_basename))
        ambiguous = sorted(name for name, paths in by_basename.items() if len(paths) > 1)
        if missing:
            raise ValueError(f"Required delivery members are missing: {missing}")
        if ambiguous:
            raise ValueError(f"Delivery package has ambiguous duplicate basenames: {ambiguous}")

        source_member = by_basename["source_archive_original.zip"][0]
        source_bytes = archive.read(source_member)
        source_hash = sha256_bytes(source_bytes)
        if source_hash.lower() != expected_source_sha256.lower():
            raise ValueError(
                "Embedded source archive checksum mismatch: "
                f"expected {expected_source_sha256}, received {source_hash}"
            )

    return {
        "success": True,
        "delivery_package": str(package),
        "delivery_package_sha256": package_hash,
        "delivery_package_checksum_match": True,
        "zip_crc_integrity": "passed",
        "member_count": len(members),
        "required_member_count": len(REQUIRED_BASENAMES),
        "required_members": sorted(REQUIRED_BASENAMES),
        "embedded_source_archive": source_member,
        "embedded_source_archive_sha256": source_hash,
        "embedded_source_archive_checksum_match": True,
        "geometry_validation_performed": False,
        "legal_authority_confirmed": False,
        "geographic_classification": "26 provisional planning areas",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", help="Path to the supplied boundary delivery ZIP")
    args = parser.parse_args()
    try:
        report = audit_package(args.package)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print(json.dumps({"success": False, "error": str(error)}, indent=2), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
