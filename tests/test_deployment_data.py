from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import zipfile
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest

import heatadapt.deployment_data as deployment_data
from heatadapt.deployment_data import (
    ProvisioningError,
    fetch_and_install,
    install_bundle,
    upload_bundle_to_supabase,
    verify_deployment_data,
)

GENERATED_CSVS = (
    "data/processed/sentinel2/ndvi_20250904_planning_areas.csv",
    "data/processed/sentinel2/ndvi_20251016_planning_areas.csv",
    "data/processed/worldcover/worldcover_2021_planning_areas.csv",
)


def _review_csv() -> bytes:
    return (
        "ID_,status\r\n" + "".join(f"AREA-{index},review_required\r\n" for index in range(26))
    ).encode()


def _fixture() -> tuple[dict[str, bytes], dict[str, object]]:
    files = {path: _review_csv() for path in GENERATED_CSVS}
    runtime_files = {path: hashlib.sha256(content).hexdigest() for path, content in files.items()}
    manifest: dict[str, object] = {
        "schema_version": 1,
        "runtime_files": runtime_files,
        "processing_inputs": {},
        "generated_csvs": {path: {"kind": "sentinel2"} for path in GENERATED_CSVS},
        "review_required_json": {},
    }
    return files, manifest


def _write_bundle(path: Path, files: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, content in files.items():
            bundle.writestr(name, content)


def test_clean_bundle_install_is_ready_for_deployment_startup(tmp_path: Path) -> None:
    files, manifest = _fixture()
    bundle_path = tmp_path / "verified.zip"
    _write_bundle(bundle_path, files)
    expected_digest = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
    clean_root = tmp_path / "clean-checkout"
    clean_root.mkdir()

    install_bundle(bundle_path, expected_digest, clean_root, manifest)
    verify_deployment_data(clean_root, manifest)

    assert all((clean_root / path).is_file() for path in GENERATED_CSVS)


def test_preflight_names_missing_required_dataset(tmp_path: Path) -> None:
    files, manifest = _fixture()
    for relative, content in files.items():
        if relative != GENERATED_CSVS[1]:
            path = tmp_path / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    with pytest.raises(ProvisioningError, match="ndvi_20251016_planning_areas.csv"):
        verify_deployment_data(tmp_path, manifest)


def test_installer_rejects_bundle_sha256_mismatch(tmp_path: Path) -> None:
    files, manifest = _fixture()
    bundle_path = tmp_path / "verified.zip"
    _write_bundle(bundle_path, files)

    with pytest.raises(ProvisioningError, match="Bundle checksum mismatch"):
        install_bundle(bundle_path, "0" * 64, tmp_path / "clean-checkout", manifest)


def test_installer_rejects_member_checksum_mismatch(tmp_path: Path) -> None:
    files, manifest = _fixture()
    files[GENERATED_CSVS[0]] = b"changed,review_required\r\n"
    bundle_path = tmp_path / "tampered.zip"
    _write_bundle(bundle_path, files)
    expected_digest = hashlib.sha256(bundle_path.read_bytes()).hexdigest()

    with pytest.raises(ProvisioningError, match="Checksum mismatch"):
        install_bundle(bundle_path, expected_digest, tmp_path / "clean-checkout", manifest)


def test_preflight_checks_decompressed_osm_checksum(tmp_path: Path) -> None:
    files, manifest = _fixture()
    boundary_path = "data/boundaries/processed/blantyre_city_2018.geojson"
    boundary = b'{"type":"FeatureCollection","features":[]}'
    files[boundary_path] = boundary
    raw_osm = b'{"type":"FeatureCollection","features":[]}'
    compressed_path = "data/raw/blantyre_osm_context.geojson.gz"
    sidecar_path = "data/raw/blantyre_osm_context.geojson.json"
    compressed = gzip.compress(raw_osm)
    files[compressed_path] = compressed
    files[sidecar_path] = json.dumps(
        {
            "record_type": "openstreetmap_context_extract",
            "status": "downloaded_spatially_clipped_pending_source_and_completeness_review",
            "retrieved_at_utc": "2026-12-26T06:38:15Z",
            "source": {
                "attribution": "© OpenStreetMap contributors",
                "licence": "Open Database License (ODbL)",
                "boundary_status": "provisional_not_authoritative",
                "boundary_sha256": hashlib.sha256(boundary).hexdigest(),
                "osm_base_timestamp": "2026-12-26T06:32:34Z",
            },
            "results": {
                "output_sha256": hashlib.sha256(raw_osm).hexdigest(),
                "features_written": 1,
                "category_feature_counts": {"buildings": 1},
            },
            "limitations": ["test fixture"],
        }
    ).encode()
    runtime_files = manifest["runtime_files"]
    assert isinstance(runtime_files, dict)
    runtime_files[boundary_path] = hashlib.sha256(boundary).hexdigest()
    runtime_files[compressed_path] = hashlib.sha256(compressed).hexdigest()
    runtime_files[sidecar_path] = hashlib.sha256(files[sidecar_path]).hexdigest()
    manifest["osm_uncompressed_sha256"] = hashlib.sha256(b"different bytes").hexdigest()
    root = tmp_path / "runtime"
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    with pytest.raises(ProvisioningError, match="OSM decompressed extract checksum"):
        verify_deployment_data(root, manifest)


def test_installer_does_not_overwrite_existing_mismatched_data(tmp_path: Path) -> None:
    files, manifest = _fixture()
    bundle_path = tmp_path / "verified.zip"
    _write_bundle(bundle_path, files)
    expected_digest = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
    existing_root = tmp_path / "existing"
    existing_path = existing_root / GENERATED_CSVS[0]
    existing_path.parent.mkdir(parents=True, exist_ok=True)
    existing_path.write_bytes(b"keep existing user data")

    with pytest.raises(ProvisioningError, match="Refusing to replace existing deployment file"):
        install_bundle(bundle_path, expected_digest, existing_root, manifest)
    assert existing_path.read_bytes() == b"keep existing user data"


def test_preflight_rejects_unpinned_api_dataset_path_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files, manifest = _fixture()
    report_path = "data/processed/worldcover/worldcover_2021_planning_areas.json"
    report_bytes = b'{"status":"review_required"}'
    files[report_path] = report_bytes
    runtime_files = manifest["runtime_files"]
    assert isinstance(runtime_files, dict)
    runtime_files[report_path] = hashlib.sha256(report_bytes).hexdigest()
    review_required_json = manifest["review_required_json"]
    assert isinstance(review_required_json, dict)
    review_required_json[report_path] = "status"
    for relative, content in files.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    monkeypatch.setenv("HEATADAPT_WORLDCOVER_INDICATORS_PATH", str(tmp_path / "custom.json"))

    with pytest.raises(ProvisioningError, match="outside the pinned deployment manifest"):
        verify_deployment_data(tmp_path, manifest)


def test_fetch_requires_artifact_location_and_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.delenv("HEATADAPT_DATA_BUNDLE_SHA256", raising=False)

    with pytest.raises(ProvisioningError, match="HEATADAPT_DATA_BUNDLE_SHA256 is unset"):
        fetch_and_install()


def _set_supabase_env(monkeypatch: pytest.MonkeyPatch, sha256: str) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://project-ref.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test-only")
    monkeypatch.setenv("HEATADAPT_DATA_BUNDLE_SHA256", sha256)


class _Response(io.BytesIO):
    def __init__(
        self,
        content: bytes = b"",
        *,
        status: int = 200,
        headers: Message[str, str] | None = None,
    ) -> None:
        super().__init__(content)
        self.status = status
        self.headers = headers or Message()


def _http_error(status: int) -> HTTPError:
    return HTTPError(
        "https://project-ref.supabase.co/storage/v1/object",
        status,
        "request failed",
        Message(),
        io.BytesIO(b"response must not be logged"),
    )


def test_fetch_downloads_authenticated_private_storage_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files, manifest = _fixture()
    bundle_stream = io.BytesIO()
    with zipfile.ZipFile(bundle_stream, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, content in files.items():
            bundle.writestr(name, content)
    bundle_bytes = bundle_stream.getvalue()
    bundle_sha256 = hashlib.sha256(bundle_bytes).hexdigest()
    manifest_path = tmp_path / "data/deployment_data_manifest.json"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    _set_supabase_env(monkeypatch, bundle_sha256)
    seen_requests: list[Request] = []

    def fake_open(request: Request, timeout: int) -> _Response:
        seen_requests.append(request)
        assert timeout == deployment_data.STORAGE_REQUEST_TIMEOUT_SECONDS
        assert request.get_method() == "GET"
        assert request.get_header("Apikey") == "sb_secret_test-only"
        assert request.get_header("Authorization") is None
        assert request.full_url == (
            "https://project-ref.supabase.co/storage/v1/object/authenticated/"
            "uhi-datasets/deployment/uhi-deployment-data-"
            f"{bundle_sha256}.zip"
        )
        return _Response(bundle_bytes)

    monkeypatch.setattr(deployment_data, "_open_storage_request", fake_open)
    fetch_and_install(tmp_path)

    assert len(seen_requests) == 1
    verify_deployment_data(tmp_path, manifest)


def test_upload_uses_authenticated_apikey_and_immutable_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files, _ = _fixture()
    bundle_path = tmp_path / "verified.zip"
    _write_bundle(bundle_path, files)
    digest = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
    _set_supabase_env(monkeypatch, digest)
    seen_requests: list[Request] = []
    current_offset = 0

    def fake_open(request: Request, timeout: int) -> _Response:
        nonlocal current_offset
        seen_requests.append(request)
        assert timeout == deployment_data.STORAGE_REQUEST_TIMEOUT_SECONDS
        assert request.get_header("Apikey") == "sb_secret_test-only"
        assert request.get_header("Authorization") is None
        if request.get_method() == "POST":
            assert request.full_url == (
                "https://project-ref.storage.supabase.co/storage/v1/upload/resumable"
            )
            assert request.get_header("Tus-resumable") == "1.0.0"
            assert request.get_header("Upload-length") == str(bundle_path.stat().st_size)
            assert request.get_header("X-upsert") == "false"
            metadata_header = request.get_header("Upload-metadata")
            assert metadata_header is not None
            metadata = {}
            for entry in metadata_header.split(","):
                key, value = entry.split(" ", 1)
                metadata[key] = base64.b64decode(value).decode("utf-8")
            assert metadata == {
                "bucketName": "uhi-datasets",
                "objectName": f"deployment/uhi-deployment-data-{digest}.zip",
                "contentType": "application/zip",
                "cacheControl": "3600",
            }
            headers = Message()
            headers["Location"] = "/storage/v1/upload/resumable/test-upload"
            return _Response(status=201, headers=headers)

        assert request.get_method() == "PATCH"
        assert request.full_url == (
            "https://project-ref.storage.supabase.co/"
            "storage/v1/upload/resumable/test-upload"
        )
        assert request.get_header("Tus-resumable") == "1.0.0"
        assert request.get_header("Content-type") == "application/offset+octet-stream"
        assert request.get_header("Upload-offset") == str(current_offset)
        chunk = request.data
        if not isinstance(chunk, bytes):
            pytest.fail("TUS PATCH body must be buffered bytes")
        current_offset += len(chunk)
        headers = Message()
        headers["Upload-Offset"] = str(current_offset)
        return _Response(status=204, headers=headers)

    monkeypatch.setattr(deployment_data, "TUS_CHUNK_BYTES", 128)
    monkeypatch.setattr(deployment_data, "_open_storage_request", fake_open)
    object_path = upload_bundle_to_supabase(bundle_path, digest)

    assert object_path == f"deployment/uhi-deployment-data-{digest}.zip"
    assert len(seen_requests) > 2
    assert seen_requests[0].get_method() == "POST"
    assert all(request.get_method() == "PATCH" for request in seen_requests[1:])
    assert current_offset == bundle_path.stat().st_size


@pytest.mark.parametrize(("operation", "status"), [("download", 401), ("upload", 403)])
def test_storage_authentication_failures_are_reported_without_secrets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    status: int,
) -> None:
    files, _ = _fixture()
    bundle_path = tmp_path / "bundle.zip"
    _write_bundle(bundle_path, files)
    digest = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
    _set_supabase_env(monkeypatch, digest)

    def fail_open(request: Request, timeout: int) -> None:
        raise _http_error(status)

    monkeypatch.setattr(deployment_data, "_open_storage_request", fail_open)
    if operation == "download":
        with pytest.raises(ProvisioningError, match="unauthorized") as error:
            fetch_and_install(tmp_path)
    else:
        with pytest.raises(ProvisioningError, match="unauthorized") as error:
            upload_bundle_to_supabase(bundle_path, digest)

    assert "sb_secret_test-only" not in str(error.value)
    assert "response must not be logged" not in str(error.value)


def test_fetch_reports_missing_private_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    digest = "a" * 64
    _set_supabase_env(monkeypatch, digest)

    def missing_object(request: Request, timeout: int) -> None:
        raise _http_error(404)

    monkeypatch.setattr(deployment_data, "_open_storage_request", missing_object)
    with pytest.raises(ProvisioningError, match="object was not found"):
        fetch_and_install(tmp_path)


def test_fetch_rejects_storage_checksum_mismatch_before_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files, manifest = _fixture()
    bundle_stream = io.BytesIO()
    with zipfile.ZipFile(bundle_stream, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, content in files.items():
            bundle.writestr(name, content)
    original_bundle = bundle_stream.getvalue()
    digest = hashlib.sha256(original_bundle).hexdigest()
    manifest_path = tmp_path / "data/deployment_data_manifest.json"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    _set_supabase_env(monkeypatch, digest)
    monkeypatch.setattr(
        deployment_data,
        "_open_storage_request",
        lambda request, timeout: _Response(original_bundle + b"tampered"),
    )

    with pytest.raises(ProvisioningError, match="Downloaded bundle checksum mismatch"):
        fetch_and_install(tmp_path)
    assert not any((tmp_path / path).exists() for path in GENERATED_CSVS)


def test_fetch_reports_failed_storage_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_supabase_env(monkeypatch, "a" * 64)

    def failed_download(request: Request, timeout: int) -> None:
        from urllib.error import URLError

        raise URLError("connection reset")

    monkeypatch.setattr(deployment_data, "_open_storage_request", failed_download)
    with pytest.raises(ProvisioningError, match="download request failed"):
        fetch_and_install(tmp_path)


def test_download_removes_partial_file_after_network_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    digest = "a" * 64
    _set_supabase_env(monkeypatch, digest)

    class InterruptedResponse(_Response):
        reads = 0

        def read(self, amount: int | None = -1) -> bytes:
            self.reads += 1
            if self.reads == 1:
                return b"partial archive"
            raise URLError("connection reset")

    monkeypatch.setattr(
        deployment_data,
        "_open_storage_request",
        lambda request, timeout: InterruptedResponse(),
    )
    destination = tmp_path / "remote.zip"

    with pytest.raises(ProvisioningError, match="download request failed"):
        deployment_data._download_bundle_from_supabase(destination, digest)

    assert not destination.exists()
    assert list(tmp_path.iterdir()) == []


def test_download_rejects_non_supabase_host_before_sending_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    digest = "a" * 64
    _set_supabase_env(monkeypatch, digest)
    monkeypatch.setenv("SUPABASE_URL", "https://attacker.example")

    def unexpected_request(request: Request, timeout: int) -> None:
        pytest.fail("the secret key must not be sent to a non-Supabase host")

    monkeypatch.setattr(deployment_data, "_open_storage_request", unexpected_request)
    with pytest.raises(ProvisioningError, match="hosted HTTPS Supabase project URL"):
        deployment_data._download_bundle_from_supabase(tmp_path / "remote.zip", digest)


def test_download_does_not_overwrite_existing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    digest = "a" * 64
    _set_supabase_env(monkeypatch, digest)
    destination = tmp_path / "remote.zip"
    destination.write_bytes(b"preserve existing file")

    with pytest.raises(ProvisioningError, match="Refusing to overwrite"):
        deployment_data._download_bundle_from_supabase(destination, digest)

    assert destination.read_bytes() == b"preserve existing file"


def test_upload_rejects_local_checksum_mismatch_before_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files, _ = _fixture()
    bundle_path = tmp_path / "bundle.zip"
    _write_bundle(bundle_path, files)
    _set_supabase_env(monkeypatch, "a" * 64)

    def unexpected_request(request: Request, timeout: int) -> None:
        pytest.fail("network request must not run for a local checksum mismatch")

    monkeypatch.setattr(deployment_data, "_open_storage_request", unexpected_request)
    with pytest.raises(ProvisioningError, match="Bundle checksum mismatch"):
        upload_bundle_to_supabase(bundle_path, "a" * 64)


def test_upload_rejects_cross_origin_resumable_location(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files, _ = _fixture()
    bundle_path = tmp_path / "bundle.zip"
    _write_bundle(bundle_path, files)
    digest = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
    _set_supabase_env(monkeypatch, digest)
    seen_requests: list[Request] = []

    def fake_open(request: Request, timeout: int) -> _Response:
        seen_requests.append(request)
        headers = Message()
        headers["Location"] = "https://attacker.example/upload"
        return _Response(status=201, headers=headers)

    monkeypatch.setattr(deployment_data, "_open_storage_request", fake_open)
    with pytest.raises(ProvisioningError, match="unsafe resumable upload location"):
        upload_bundle_to_supabase(bundle_path, digest)

    assert len(seen_requests) == 1
    assert seen_requests[0].get_header("Apikey") == "sb_secret_test-only"


def test_storage_rejects_legacy_jwt_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_supabase_env(monkeypatch, "a" * 64)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "legacy-service-role-jwt")

    with pytest.raises(ProvisioningError, match="current sb_secret_ key"):
        fetch_and_install(tmp_path)
