from __future__ import annotations

import hashlib
import zipfile

import pytest

from scripts.audit_blantyre_boundary_package import audit_package, REQUIRED_BASENAMES


def _write_package(path, *, unsafe_member: bool = False, omit: str | None = None):
    source_bytes = b"original-source-archive"
    members = {
        name: (source_bytes if name == "source_archive_original.zip" else b"fixture")
        for name in REQUIRED_BASENAMES
        if name != omit
    }
    if unsafe_member:
        members["../escape.txt"] = b"unsafe"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return hashlib.sha256(path.read_bytes()).hexdigest(), hashlib.sha256(source_bytes).hexdigest()


def test_package_audit_verifies_delivery_and_embedded_source_hashes(tmp_path):
    package = tmp_path / "delivery.zip"
    delivery_hash, source_hash = _write_package(package)

    report = audit_package(
        str(package),
        expected_delivery_sha256=delivery_hash,
        expected_source_sha256=source_hash,
    )

    assert report["success"] is True
    assert report["delivery_package_checksum_match"] is True
    assert report["embedded_source_archive_checksum_match"] is True
    assert report["zip_crc_integrity"] == "passed"
    assert report["geometry_validation_performed"] is False


def test_package_audit_rejects_delivery_checksum_mismatch(tmp_path):
    package = tmp_path / "delivery.zip"
    _write_package(package)

    with pytest.raises(ValueError, match="Delivery package checksum mismatch"):
        audit_package(str(package), expected_delivery_sha256="0" * 64)


def test_package_audit_rejects_missing_required_member(tmp_path):
    package = tmp_path / "delivery.zip"
    delivery_hash, source_hash = _write_package(
        package, omit="blantyre_boundaries_2018.gpkg"
    )

    with pytest.raises(ValueError, match="Required delivery members are missing"):
        audit_package(
            str(package),
            expected_delivery_sha256=delivery_hash,
            expected_source_sha256=source_hash,
        )


def test_package_audit_rejects_unsafe_archive_paths(tmp_path):
    package = tmp_path / "delivery.zip"
    delivery_hash, source_hash = _write_package(package, unsafe_member=True)

    with pytest.raises(ValueError, match="unsafe member paths"):
        audit_package(
            str(package),
            expected_delivery_sha256=delivery_hash,
            expected_source_sha256=source_hash,
        )
