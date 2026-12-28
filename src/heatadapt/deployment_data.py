"""Build and install checksum-pinned API data bundles."""

from __future__ import annotations

import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import zipfile
import zlib
from email.message import Message
from pathlib import Path, PurePosixPath
from typing import IO, Any, Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SUPABASE_STORAGE_BUCKET = "uhi-datasets"
SUPABASE_STORAGE_PREFIX = "deployment"
MAX_BUNDLE_BYTES = 45_000_000
DOWNLOAD_CHUNK_BYTES = 1024 * 1024
STORAGE_REQUEST_TIMEOUT_SECONDS = 60
TUS_CHUNK_BYTES = 6 * 1024 * 1024
GENERATED_CSV_FIELDS = {
    "data/processed/sentinel2/ndvi_20250904_planning_areas.csv",
    "data/processed/sentinel2/ndvi_20251016_planning_areas.csv",
    "data/processed/worldcover/worldcover_2021_planning_areas.csv",
}
DATA_PATH_OVERRIDES = {
    "HEATADAPT_BOUNDARY_GEOJSON": "data/boundaries/processed/blantyre_wards_2018.geojson",
    "HEATADAPT_PLANNING_AREAS_GEOJSON": "data/boundaries/processed/blantyre_wards_2018.geojson",
    "HEATADAPT_STUDY_BOUNDARY_GEOJSON": "data/boundaries/processed/blantyre_city_2018.geojson",
    "HEATADAPT_ANALYTICAL_SCREENING_PATH": "data/processed/planning_area_analytical_screening.json",
    "HEATADAPT_INTEGRATED_DATASET_PATH": "data/processed/blantyre_26_area_integrated_dataset.json",
    "HEATADAPT_INDICATOR_PROFILE_PATH": "data/processed/indicators/indicator_profile.json",
    "HEATADAPT_INDICATOR_REVIEW_PATH": "data/processed/indicators/indicator_review_report.json",
    "HEATADAPT_INDICATOR_READINESS_PATH": "data/processed/indicators/analytical_readiness.json",
    "HEATADAPT_VEGETATION_INDICATORS_PATH": (
        "data/processed/sentinel2/ndvi_20251016_planning_areas.json"
    ),
    "HEATADAPT_WORLDCOVER_INDICATORS_PATH": (
        "data/processed/worldcover/worldcover_2021_planning_areas.json"
    ),
    "HEATADAPT_OSM_CONTEXT_EXTRACT_PATH": "data/raw/blantyre_osm_context.geojson.gz",
    "HEATADAPT_OSM_AREA_INDICATORS_PATH": ("data/processed/osm/blantyre_osm_area_indicators.json"),
}


class ProvisioningError(RuntimeError):
    """Raised when a pinned deployment data set cannot be safely provisioned."""


def _shared_file_sha256(path: Path) -> str:
    from heatadapt.api import _file_sha256

    return _file_sha256(path)


def _safe_path(root: Path, relative: str) -> Path:
    pure_path = PurePosixPath(relative)
    if (
        not relative
        or "\\" in relative
        or pure_path.is_absolute()
        or any(part in {"", ".", ".."} for part in pure_path.parts)
    ):
        raise ProvisioningError(f"Unsafe deployment data path: {relative!r}")
    resolved_root = root.resolve()
    resolved_path = (resolved_root / Path(*pure_path.parts)).resolve()
    if not resolved_path.is_relative_to(resolved_root):
        raise ProvisioningError(f"Deployment data path escapes project root: {relative}")
    return resolved_path


def _load_manifest(root: Path, manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    if manifest is not None:
        payload = manifest
    else:
        try:
            payload = json.loads(
                (root / "data" / "deployment_data_manifest.json").read_text(encoding="utf-8")
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ProvisioningError(f"Cannot read deployment data manifest: {error}") from error
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ProvisioningError("Unsupported deployment data manifest schema")
    for collection in ("runtime_files", "processing_inputs"):
        entries = payload.get(collection)
        if not isinstance(entries, dict):
            raise ProvisioningError(f"Manifest {collection} must be an object")
        for relative, digest in entries.items():
            _safe_path(root, relative)
            if not isinstance(digest, str) or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
                raise ProvisioningError(f"Manifest checksum is invalid for {relative}")
    generated = payload.get("generated_csvs")
    if not isinstance(generated, dict) or not set(generated).issubset(payload["runtime_files"]):
        raise ProvisioningError("Manifest generated_csvs must reference runtime files")
    if set(generated) != GENERATED_CSV_FIELDS:
        raise ProvisioningError("Manifest must define all three reproducible planning-area CSVs")
    review_reports = payload.get("review_required_json", {})
    if not isinstance(review_reports, dict) or not set(review_reports).issubset(
        payload["runtime_files"]
    ):
        raise ProvisioningError("Manifest review_required_json must reference runtime files")
    for field in review_reports.values():
        if not isinstance(field, str) or not field:
            raise ProvisioningError(
                "Manifest review-required status fields must be nonempty strings"
            )
    osm_path = "data/raw/blantyre_osm_context.geojson.gz"
    if osm_path in payload["runtime_files"]:
        osm_files = {
            osm_path,
            "data/raw/blantyre_osm_context.geojson.json",
            "data/boundaries/processed/blantyre_city_2018.geojson",
        }
        digest = payload.get("osm_uncompressed_sha256")
        if not osm_files.issubset(payload["runtime_files"]) or (
            not isinstance(digest, str) or re.fullmatch(r"[a-f0-9]{64}", digest) is None
        ):
            raise ProvisioningError("Manifest OSM gzip, sidecar, boundary and digest are required")
    elif "osm_uncompressed_sha256" in payload:
        raise ProvisioningError("Manifest OSM checksum is present without its compressed extract")
    for relative, job in generated.items():
        if not isinstance(job, dict) or job.get("kind") not in {"sentinel2", "worldcover"}:
            raise ProvisioningError(f"Manifest processing job is invalid for {relative}")
    return payload


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _validate_data_path_overrides(
    project_root: Path,
    manifest: dict[str, Any],
) -> None:
    for variable, relative in DATA_PATH_OVERRIDES.items():
        configured = os.getenv(variable)
        if relative not in manifest["runtime_files"]:
            if configured or _safe_path(project_root, relative).is_file():
                raise ProvisioningError(
                    f"{variable} references an analytical report not present in the "
                    "pinned deployment manifest"
                )
            continue
        if configured and Path(configured).expanduser().resolve() != _safe_path(
            project_root, relative
        ):
            raise ProvisioningError(
                f"{variable} points outside the pinned deployment manifest; "
                "add its dataset and checksum before deployment"
            )


def _validate_content(payloads: dict[str, bytes], manifest: dict[str, Any]) -> None:
    expected_paths = set(manifest["runtime_files"])
    if set(payloads) != expected_paths:
        missing = sorted(expected_paths - set(payloads))
        extra = sorted(set(payloads) - expected_paths)
        raise ProvisioningError(
            f"Bundle file set does not match manifest; missing={missing}, extra={extra}"
        )
    for relative, expected in manifest["runtime_files"].items():
        actual = _sha256_bytes(payloads[relative])
        if actual != expected:
            raise ProvisioningError(
                f"Checksum mismatch for {relative}: expected {expected}, received {actual}"
            )

    for relative, status_key in manifest.get("review_required_json", {}).items():
        try:
            report = json.loads(payloads[relative])
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ProvisioningError(
                f"Required review report is invalid JSON: {relative}"
            ) from error
        if not isinstance(report, dict) or report.get(status_key) != "review_required":
            raise ProvisioningError(f"{relative} must remain marked review_required")

    for relative in manifest["generated_csvs"]:
        try:
            rows = list(csv.DictReader(io.StringIO(payloads[relative].decode("utf-8"))))
        except (UnicodeDecodeError, csv.Error) as error:
            raise ProvisioningError(
                f"Generated planning-area CSV is invalid: {relative}"
            ) from error
        if len(rows) != 26 or any(row.get("status") != "review_required" for row in rows):
            raise ProvisioningError(
                f"{relative} must contain 26 review_required planning-area rows"
            )

    compressed_path = "data/raw/blantyre_osm_context.geojson.gz"
    sidecar_path = "data/raw/blantyre_osm_context.geojson.json"
    if compressed_path in payloads:
        try:
            from heatadapt.api import _validate_osm_context_sidecar

            metadata = json.loads(payloads[sidecar_path])
            source, results = _validate_osm_context_sidecar(metadata)
            with gzip.GzipFile(fileobj=io.BytesIO(payloads[compressed_path])) as stream:
                digest = hashlib.sha256()
                for chunk in iter(lambda: stream.read(DOWNLOAD_CHUNK_BYTES), b""):
                    digest.update(chunk)
        except (
            OSError,
            EOFError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            ValueError,
            zlib.error,
        ) as error:
            raise ProvisioningError(
                f"OSM compressed extract or sidecar is invalid: {error}"
            ) from error
        expected_uncompressed = manifest.get("osm_uncompressed_sha256")
        if digest.hexdigest() != expected_uncompressed:
            raise ProvisioningError("OSM decompressed extract checksum does not match manifest")
        if results.get("output_sha256") != expected_uncompressed:
            raise ProvisioningError("OSM sidecar checksum does not match decompressed extract")
        boundary_path = "data/boundaries/processed/blantyre_city_2018.geojson"
        if source.get("boundary_sha256") != _sha256_bytes(payloads[boundary_path]):
            raise ProvisioningError("OSM sidecar does not match the provisioned study boundary")


def verify_deployment_data(
    project_root: Path = PROJECT_ROOT,
    manifest: dict[str, Any] | None = None,
) -> None:
    """Fail unless every pinned runtime asset and its provenance are present."""
    data_manifest = _load_manifest(project_root, manifest)
    _validate_data_path_overrides(project_root, data_manifest)
    payloads: dict[str, bytes] = {}
    missing: list[str] = []
    for relative in data_manifest["runtime_files"]:
        path = _safe_path(project_root, relative)
        try:
            payloads[relative] = path.read_bytes()
        except FileNotFoundError:
            missing.append(relative)
        except OSError as error:
            raise ProvisioningError(
                f"Cannot read required deployment file {relative}: {error}"
            ) from error
    if missing:
        raise ProvisioningError(
            f"Required deployment data are missing: {', '.join(sorted(missing))}"
        )
    _validate_content(payloads, data_manifest)


def _csv_bytes(report: dict[str, Any], relative: str) -> bytes:
    records = report.get("records")
    if (
        report.get("status") != "review_required"
        or report.get("area_count") != 26
        or not isinstance(records, list)
        or len(records) != 26
        or any(
            not isinstance(record, dict) or record.get("status") != "review_required"
            for record in records
        )
    ):
        raise ProvisioningError(
            f"Processing output for {relative} must contain 26 review_required records"
        )
    fields = list(records[0])
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="raise")
    writer.writeheader()
    for record in records:
        writer.writerow(
            {
                key: json.dumps(value, sort_keys=True, separators=(",", ":"))
                if isinstance(value, (dict, list))
                else value
                for key, value in record.items()
            }
        )
    return stream.getvalue().encode("utf-8")


def _run_summary_jobs(
    project_root: Path,
    manifest: dict[str, Any],
    temporary_root: Path,
) -> dict[str, bytes]:
    generated: dict[str, bytes] = {}
    for index, (csv_path, job) in enumerate(manifest["generated_csvs"].items()):
        output_path = temporary_root / f"summary-{index}.json"
        kind = job.get("kind")
        if kind == "sentinel2":
            command = [
                "heatadapt-compile-sentinel2-ndvi",
                "--ndvi",
                str(_safe_path(project_root, job["ndvi"])),
                "--ndvi-report",
                str(_safe_path(project_root, job["ndvi_report"])),
                "--planning-areas",
                str(
                    _safe_path(
                        project_root, "data/boundaries/processed/blantyre_wards_2018.geojson"
                    )
                ),
                "--boundary",
                str(
                    _safe_path(project_root, "data/boundaries/processed/blantyre_city_2018.geojson")
                ),
                "--area-id-field",
                "ID_",
                "--output",
                str(output_path),
            ]
        elif kind == "worldcover":
            command = [
                "heatadapt-compile-worldcover",
                "--raster",
                str(_safe_path(project_root, job["raster"])),
                "--raster-report",
                str(_safe_path(project_root, job["raster_report"])),
                "--planning-areas",
                str(
                    _safe_path(
                        project_root, "data/boundaries/processed/blantyre_wards_2018.geojson"
                    )
                ),
                "--boundary",
                str(
                    _safe_path(project_root, "data/boundaries/processed/blantyre_city_2018.geojson")
                ),
                "--output",
                str(output_path),
                "--area-id-field",
                "ID_",
            ]
        else:
            raise ProvisioningError(f"Unsupported generated CSV processor: {kind!r}")
        subprocess.run(command, cwd=project_root, check=True)
        try:
            fresh_report = json.loads(output_path.read_text(encoding="utf-8"))
            reference_path = _safe_path(project_root, job["summary_reference"])
            reference_report = json.loads(reference_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ProvisioningError(
                f"Cannot validate zonal summary for {csv_path}: {error}"
            ) from error
        if fresh_report.get("status") != "review_required" or fresh_report.get(
            "records"
        ) != reference_report.get("records"):
            raise ProvisioningError(
                f"Recomputed records differ from the verified summary for {csv_path}"
            )
        content = _csv_bytes(fresh_report, csv_path)
        if _sha256_bytes(content) != manifest["runtime_files"][csv_path]:
            raise ProvisioningError(
                f"Recomputed CSV checksum differs from pinned output: {csv_path}"
            )
        generated[csv_path] = content
    return generated


def build_bundle(output: Path, project_root: Path = PROJECT_ROOT) -> str:
    """Regenerate the planning-area CSVs and create a deterministic ZIP bundle."""
    manifest = _load_manifest(project_root)
    generated_paths = set(manifest["generated_csvs"])

    for relative, expected in manifest["processing_inputs"].items():
        path = _safe_path(project_root, relative)
        if not path.is_file():
            raise ProvisioningError(f"Required processing input is missing: {relative}")
        actual = _shared_file_sha256(path)
        if actual != expected:
            raise ProvisioningError(
                "Processing input checksum mismatch for "
                f"{relative}: expected {expected}, got {actual}"
            )
    for relative, expected in manifest["runtime_files"].items():
        if relative in generated_paths:
            continue
        path = _safe_path(project_root, relative)
        if not path.is_file():
            raise ProvisioningError(f"Required deployment file is missing: {relative}")
        actual = _shared_file_sha256(path)
        if actual != expected:
            raise ProvisioningError(
                "Deployment file checksum mismatch for "
                f"{relative}: expected {expected}, got {actual}"
            )

    output = output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ProvisioningError(f"Refusing to overwrite existing bundle: {output}")

    with tempfile.TemporaryDirectory(prefix="uhi-data-bundle-") as workdir:
        generated = _run_summary_jobs(project_root, manifest, Path(workdir))
        payloads = {
            relative: (
                generated[relative]
                if relative in generated
                else _safe_path(project_root, relative).read_bytes()
            )
            for relative in manifest["runtime_files"]
        }
        _validate_content(payloads, manifest)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{output.name}.", suffix=".tmp", dir=output.parent
        )
        os.close(descriptor)
        temporary_output = Path(temporary_name)
        try:
            with zipfile.ZipFile(
                temporary_output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
            ) as bundle:
                for relative, content in sorted(payloads.items()):
                    entry = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
                    entry.compress_type = zipfile.ZIP_DEFLATED
                    entry.external_attr = (stat.S_IFREG | 0o644) << 16
                    bundle.writestr(entry, content)
            if temporary_output.stat().st_size > MAX_BUNDLE_BYTES:
                raise ProvisioningError(
                    f"Deployment data bundle exceeds the {MAX_BUNDLE_BYTES}-byte Storage limit"
                )
            os.link(temporary_output, output)
        finally:
            temporary_output.unlink(missing_ok=True)

    digest = _shared_file_sha256(output)
    return digest


def install_bundle(
    bundle_path: Path,
    expected_sha256: str,
    project_root: Path = PROJECT_ROOT,
    manifest: dict[str, Any] | None = None,
) -> None:
    """Verify a pinned archive and atomically install its files without overwrites."""
    data_manifest = _load_manifest(project_root, manifest)
    if re.fullmatch(r"[a-f0-9]{64}", expected_sha256) is None:
        raise ProvisioningError("Bundle SHA-256 must be 64 lowercase hexadecimal characters")
    if not bundle_path.is_file():
        raise ProvisioningError(f"Deployment data bundle is missing: {bundle_path}")
    if bundle_path.stat().st_size > MAX_BUNDLE_BYTES:
        raise ProvisioningError(f"Deployment data bundle exceeds {MAX_BUNDLE_BYTES} bytes")
    actual_bundle_sha256 = _shared_file_sha256(bundle_path)
    if actual_bundle_sha256 != expected_sha256:
        raise ProvisioningError(
            f"Bundle checksum mismatch: expected {expected_sha256}, got {actual_bundle_sha256}"
        )

    payloads: dict[str, bytes] = {}
    try:
        with zipfile.ZipFile(bundle_path) as bundle:
            infos = bundle.infolist()
            names = [entry.filename for entry in infos]
            expected_names = set(data_manifest["runtime_files"])
            if len(names) != len(set(names)) or set(names) != expected_names:
                missing = sorted(expected_names - set(names))
                extra = sorted(set(names) - expected_names)
                raise ProvisioningError(
                    f"Bundle entries do not match manifest; missing={missing}, extra={extra}"
                )
            total_size = 0
            for entry in infos:
                if stat.S_ISLNK(entry.external_attr >> 16):
                    raise ProvisioningError(f"Bundle contains a symbolic link: {entry.filename}")
                total_size += entry.file_size
                if entry.file_size > MAX_BUNDLE_BYTES or total_size > MAX_BUNDLE_BYTES:
                    raise ProvisioningError("Bundle uncompressed contents exceed the size limit")
                payloads[entry.filename] = bundle.read(entry)
    except zipfile.BadZipFile as error:
        raise ProvisioningError(
            f"Deployment data bundle is not a valid ZIP file: {error}"
        ) from error
    _validate_content(payloads, data_manifest)

    for relative, expected in data_manifest["runtime_files"].items():
        destination = _safe_path(project_root, relative)
        if destination.exists():
            if not destination.is_file() or _shared_file_sha256(destination) != expected:
                raise ProvisioningError(
                    f"Refusing to replace existing deployment file with different bytes: {relative}"
                )

    for relative, content in payloads.items():
        destination = _safe_path(project_root, relative)
        if destination.is_file():
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".deployment-data-", dir=destination.parent
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, destination)
        except OSError:
            Path(temporary_name).unlink(missing_ok=True)
            raise
    verify_deployment_data(project_root, data_manifest)


def _supabase_config() -> tuple[str, str]:
    project_url = os.getenv("SUPABASE_URL", "").strip()
    secret_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    if not project_url:
        raise ProvisioningError("Required environment variable SUPABASE_URL is unset")
    if not secret_key:
        raise ProvisioningError("Required environment variable SUPABASE_SECRET_KEY is unset")
    parsed = urlparse(project_url)
    hostname = parsed.hostname
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or hostname is None
        or not hostname.endswith(".supabase.co")
        or parsed.netloc.lower() != hostname.lower()
        or parsed.username
        or parsed.password
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ProvisioningError(
            "SUPABASE_URL must be a hosted HTTPS Supabase project URL without "
            "credentials, a port, or a path"
        )
    if not secret_key.startswith("sb_secret_"):
        raise ProvisioningError(
            "SUPABASE_SECRET_KEY must be a current sb_secret_ key; legacy JWT keys are unsupported"
        )
    return project_url.rstrip("/"), secret_key


def _storage_object_path(expected_sha256: str) -> str:
    if re.fullmatch(r"[a-f0-9]{64}", expected_sha256) is None:
        raise ProvisioningError("Bundle SHA-256 must be 64 lowercase hexadecimal characters")
    return (
        f"{SUPABASE_STORAGE_PREFIX}/uhi-deployment-data-{expected_sha256}.zip"
    )


def _storage_url(project_url: str, object_path: str, *, download: bool) -> str:
    route = "object/authenticated" if download else "object"
    bucket = quote(SUPABASE_STORAGE_BUCKET, safe="")
    object_name = quote(object_path, safe="/")
    return f"{project_url}/storage/v1/{route}/{bucket}/{object_name}"


class _RejectRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
        self,
        request: Request,
        response: IO[bytes],
        code: int,
        message: str,
        headers: Message[str, str],
        new_url: str,
    ) -> Request | None:
        return None


class _StorageResponse(Protocol):
    status: int
    headers: Message[str, str]

    def read(self, amount: int | None = -1) -> bytes: ...

    def __enter__(self) -> _StorageResponse: ...

    def __exit__(
        self,
        exception_type: object,
        exception: object,
        traceback: object,
    ) -> bool | None: ...


def _open_storage_request(request: Request, timeout: int) -> _StorageResponse:
    return cast(
        _StorageResponse,
        build_opener(_RejectRedirectHandler()).open(request, timeout=timeout),
    )


def _storage_request_error(error: HTTPError, operation: str, object_path: str) -> ProvisioningError:
    if error.code in (401, 403):
        return ProvisioningError(
            f"Supabase Storage {operation} was unauthorized (HTTP {error.code}); "
            "check the server-side secret key and private bucket access"
        )
    if error.code == 404 and operation == "download":
        return ProvisioningError(
            f"Private deployment bundle object was not found (HTTP 404): {object_path}"
        )
    if error.code == 409 and operation == "upload":
        return ProvisioningError(
            "Supabase Storage upload conflict (HTTP 409); the immutable object may "
            f"already exist: {object_path}"
        )
    return ProvisioningError(
        f"Supabase Storage {operation} failed with HTTP {error.code}"
    )


def upload_bundle_to_supabase(bundle_path: Path, expected_sha256: str) -> str:
    """Upload a locally verified bundle to its immutable private Storage object."""
    object_path = _storage_object_path(expected_sha256)
    if not bundle_path.is_file():
        raise ProvisioningError(f"Deployment data bundle is missing: {bundle_path}")
    bundle_bytes = bundle_path.read_bytes()
    if len(bundle_bytes) > MAX_BUNDLE_BYTES:
        raise ProvisioningError(
            f"Deployment data bundle exceeds the {MAX_BUNDLE_BYTES}-byte Storage limit"
        )
    actual_sha256 = hashlib.sha256(bundle_bytes).hexdigest()
    if actual_sha256 != expected_sha256:
        raise ProvisioningError(
            f"Bundle checksum mismatch: expected {expected_sha256}, got {actual_sha256}"
        )

    project_url, secret_key = _supabase_config()
    parsed_project_url = urlparse(project_url)
    project_host = parsed_project_url.hostname
    if project_host is None or not project_host.endswith(".supabase.co"):
        raise ProvisioningError(
            "Resumable uploads require the hosted Supabase project URL ending in .supabase.co"
        )
    project_ref = project_host.removesuffix(".supabase.co")
    upload_endpoint = (
        f"https://{project_ref}.storage.supabase.co/storage/v1/upload/resumable"
    )
    metadata_values = {
        "bucketName": SUPABASE_STORAGE_BUCKET,
        "objectName": object_path,
        "contentType": "application/zip",
        "cacheControl": "3600",
    }
    upload_metadata = ",".join(
        f"{key} {base64.b64encode(value.encode('utf-8')).decode('ascii')}"
        for key, value in metadata_values.items()
    )
    create_request = Request(
        upload_endpoint,
        headers={
            "apikey": secret_key,
            "Tus-Resumable": "1.0.0",
            "Upload-Length": str(len(bundle_bytes)),
            "Upload-Metadata": upload_metadata,
            "x-upsert": "false",
        },
        method="POST",
    )
    try:
        with _open_storage_request(
            create_request, timeout=STORAGE_REQUEST_TIMEOUT_SECONDS
        ) as response:
            if response.status != 201:
                raise ProvisioningError(
                    "Supabase Storage resumable upload initialization returned an "
                    f"unexpected HTTP status ({response.status})"
                )
            location = response.headers.get("Location")
            if not location:
                raise ProvisioningError(
                    "Supabase Storage resumable upload did not return an upload location"
                )
        upload_url = urljoin(upload_endpoint, location)
        parsed_endpoint = urlparse(upload_endpoint)
        parsed_upload_url = urlparse(upload_url)
        if (
            parsed_upload_url.scheme != "https"
            or parsed_upload_url.netloc != parsed_endpoint.netloc
        ):
            raise ProvisioningError(
                "Supabase Storage returned an unsafe resumable upload location"
            )

        offset = 0
        while offset < len(bundle_bytes):
            chunk = bundle_bytes[offset : offset + TUS_CHUNK_BYTES]
            patch_request = Request(
                upload_url,
                data=chunk,
                headers={
                    "apikey": secret_key,
                    "Tus-Resumable": "1.0.0",
                    "Upload-Offset": str(offset),
                    "Content-Type": "application/offset+octet-stream",
                },
                method="PATCH",
            )
            with _open_storage_request(
                patch_request, timeout=STORAGE_REQUEST_TIMEOUT_SECONDS
            ) as response:
                if response.status != 204:
                    raise ProvisioningError(
                        "Supabase Storage resumable upload chunk returned an "
                        f"unexpected HTTP status ({response.status})"
                    )
                response_offset = response.headers.get("Upload-Offset", "")
                expected_offset = offset + len(chunk)
                if not response_offset.isdecimal() or int(response_offset) != expected_offset:
                    raise ProvisioningError(
                        "Supabase Storage returned an unexpected resumable upload offset"
                    )
            offset = expected_offset
        if offset != len(bundle_bytes):
            raise ProvisioningError(
                "Supabase Storage resumable upload finished before all bundle bytes were sent"
            )
    except HTTPError as error:
        raise _storage_request_error(error, "upload", object_path) from error
    except URLError as error:
        raise ProvisioningError(
            f"Supabase Storage upload request failed: {error.reason}"
        ) from error
    return object_path


def _download_bundle_from_supabase(
    bundle_path: Path, expected_sha256: str
) -> str:
    if bundle_path.exists():
        raise ProvisioningError(
            f"Refusing to overwrite existing downloaded bundle: {bundle_path}"
        )
    object_path = _storage_object_path(expected_sha256)
    project_url, secret_key = _supabase_config()
    request = Request(
        _storage_url(project_url, object_path, download=True),
        headers={"apikey": secret_key, "Accept": "application/zip"},
    )
    digest = hashlib.sha256()
    size = 0
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{bundle_path.name}.", suffix=".part", dir=bundle_path.parent
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        try:
            with _open_storage_request(
                request, timeout=STORAGE_REQUEST_TIMEOUT_SECONDS
            ) as response:
                with temporary_path.open("wb") as output:
                    for chunk in iter(lambda: response.read(DOWNLOAD_CHUNK_BYTES), b""):
                        size += len(chunk)
                        if size > MAX_BUNDLE_BYTES:
                            raise ProvisioningError(
                                "Downloaded deployment bundle exceeds the Storage size limit"
                            )
                        digest.update(chunk)
                        output.write(chunk)
        except HTTPError as error:
            raise _storage_request_error(error, "download", object_path) from error
        except URLError as error:
            raise ProvisioningError(
                f"Supabase Storage download request failed: {error.reason}"
            ) from error
        actual_sha256 = digest.hexdigest()
        if actual_sha256 != expected_sha256:
            raise ProvisioningError(
                "Downloaded bundle checksum mismatch: "
                f"expected {expected_sha256}, got {actual_sha256}"
            )
        try:
            os.link(temporary_path, bundle_path)
        except FileExistsError as error:
            raise ProvisioningError(
                f"Refusing to overwrite existing downloaded bundle: {bundle_path}"
            ) from error
        return object_path
    finally:
        temporary_path.unlink(missing_ok=True)


def fetch_and_install(project_root: Path = PROJECT_ROOT) -> None:
    """Download a private, checksum-pinned Storage object and install it."""
    expected_sha256 = os.getenv("HEATADAPT_DATA_BUNDLE_SHA256", "").strip()
    if not expected_sha256:
        raise ProvisioningError(
            "Required environment variable HEATADAPT_DATA_BUNDLE_SHA256 is unset"
        )
    _storage_object_path(expected_sha256)
    with tempfile.TemporaryDirectory(prefix="uhi-data-download-") as workdir:
        bundle_path = Path(workdir) / "deployment-data.zip"
        _download_bundle_from_supabase(bundle_path, expected_sha256)
        install_bundle(bundle_path, expected_sha256, project_root)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Provision checksum-pinned UHI deployment data")
    subparsers = parser.add_subparsers(dest="command", required=True)
    build_parser = subparsers.add_parser("build", help="recompute CSVs and build a ZIP bundle")
    build_parser.add_argument("--output", type=Path, required=True)
    install_parser = subparsers.add_parser("install", help="install a local checksum-pinned bundle")
    install_parser.add_argument("--bundle", type=Path, required=True)
    install_parser.add_argument("--sha256", required=True)
    upload_parser = subparsers.add_parser(
        "upload", help="upload a verified bundle to the private Supabase Storage bucket"
    )
    upload_parser.add_argument("--bundle", type=Path, required=True)
    upload_parser.add_argument("--sha256", required=True)
    fetch_parser = subparsers.add_parser(
        "fetch-and-install", help="fetch and install the configured private Storage bundle"
    )
    for command_parser in (install_parser, fetch_parser):
        command_parser.add_argument("--project-root", type=Path, default=PROJECT_ROOT)
    verify_parser = subparsers.add_parser("verify", help="verify installed deployment data")
    verify_parser.add_argument("--project-root", type=Path, default=PROJECT_ROOT)
    return parser


def main() -> None:
    args = _parser().parse_args()
    try:
        if args.command == "build":
            digest = build_bundle(args.output)
            print(f"Built {args.output}; bundle_sha256={digest}")
        elif args.command == "install":
            install_bundle(args.bundle, args.sha256, args.project_root)
            print("Deployment data bundle installed and verified")
        elif args.command == "upload":
            object_path = upload_bundle_to_supabase(args.bundle, args.sha256)
            print(f"Uploaded verified deployment bundle to {SUPABASE_STORAGE_BUCKET}/{object_path}")
        elif args.command == "fetch-and-install":
            fetch_and_install(args.project_root)
            print("Deployment data bundle fetched, installed and verified")
        else:
            verify_deployment_data(args.project_root)
            print("All pinned deployment data and OSM provenance verified")
    except (ProvisioningError, OSError, subprocess.CalledProcessError) as error:
        print(f"Deployment data provisioning failed: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
