"""Download selected Sentinel-2 L2A assets with signed Planetary Computer URLs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

REQUIRED_ASSETS = ("B04", "B08", "SCL")
FILENAMES = {"B04": "red_b04.tif", "B08": "nir_b08.tif", "SCL": "scene_classification_scl.tif"}
MAX_ASSET_BYTES = 2 * 1024 * 1024 * 1024


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _unsigned_href(href: str) -> str:
    parts = urlsplit(href)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _is_tiff(payload: bytes) -> bool:
    return payload.startswith((b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"))


def _head_asset(
    href: str,
    sign: Callable[[str], str],
    timeout_seconds: float,
) -> tuple[int | None, str | None, str | None]:
    """Inspect a freshly signed asset URL for size and ETag."""
    maximum_attempts = 3
    retryable = (403, 408, 429, 500, 502, 503, 504)

    for attempt in range(1, maximum_attempts + 1):
        signed_href = sign(href)
        request = Request(
            signed_href,
            headers={"User-Agent": "urban-heat-intelligence/0.1"},
            method="HEAD",
        )
        try:
            response = urlopen(request, timeout=timeout_seconds)
        except HTTPError as exc:
            if exc.code not in retryable or attempt == maximum_attempts:
                raise
            time.sleep(2**attempt)
            continue

        try:
            headers = getattr(response, "headers", None)
            content_length = None
            content_type = None
            etag = None

            if headers is not None:
                content_length = headers.get("Content-Length")
                content_type = headers.get("Content-Type")
                etag = headers.get("ETag")
                if etag is None:
                    etag = headers.get("etag")
            getheader = getattr(response, "getheader", None)
            if getheader is not None:
                content_length = content_length or getheader("Content-Length")
                content_type = content_type or getheader("Content-Type")
                etag = etag or getheader("ETag")

            if content_length:
                try:
                    source_size = int(content_length)
                except (TypeError, ValueError):
                    source_size = None
            else:
                source_size = None
            if source_size is not None and source_size < 0:
                source_size = None

            return source_size, etag or None, content_type
        finally:
            close = getattr(response, "close", None)
            if close is not None:
                close()

    raise RuntimeError("Asset HEAD failed after all retries")


def _validate_existing_tiff(path: Path) -> bool:
    """Validate a size-matched existing TIFF with a TIFF signature and Rasterio structure."""
    try:
        signature = path.read_bytes()[:4]
    except OSError:
        return False
    if not _is_tiff(signature):
        return False

    try:
        import rasterio  # type: ignore[import-untyped]

        with rasterio.open(path) as dataset:
            if dataset.count != 1:
                return False
            if dataset.width <= 0 or dataset.height <= 0:
                return False
            if dataset.crs is None:
                return False
    except Exception:
        return False
    return True


def download_sentinel2_scene_assets(
    scene: dict[str, Any],
    output_dir: str | Path,
    *,
    force: bool = False,
    timeout_seconds: float = 180.0,
) -> dict[str, Any]:
    """Stream B04, B08 and SCL assets with retries and checksum-backed provenance."""
    if not isinstance(scene, dict) or not isinstance(scene.get("item_id"), str):
        raise ValueError("scene must contain a non-empty item_id")
    scene_id = scene["item_id"].strip()
    if not scene_id or any(part in scene_id for part in ("/", "\\", "..")):
        raise ValueError("scene item_id is not a safe directory name")
    assets = scene.get("assets")
    if not isinstance(assets, dict):
        raise ValueError("scene assets must be an object")
    missing = [key for key in REQUIRED_ASSETS if not isinstance(assets.get(key), str)]
    if missing:
        raise ValueError(f"Scene is missing required asset hrefs: {', '.join(REQUIRED_ASSETS)}")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    try:
        import planetary_computer  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError("Install geo dependencies: pip install -e '.[geo]'") from exc

    destination = Path(output_dir) / scene_id
    destination.mkdir(parents=True, exist_ok=True)
    downloaded: dict[str, dict[str, Any]] = {}
    chunk_size = 1024 * 1024
    progress_interval = 10 * 1024 * 1024
    maximum_attempts = 3

    for key in REQUIRED_ASSETS:
        href = assets[key]
        parts = urlsplit(href)
        if parts.scheme != "https" or not parts.netloc:
            raise ValueError(f"Asset {key} must use HTTPS")
        target = destination / FILENAMES[key]

        try:
            source_size, source_etag, head_content_type = _head_asset(
                href,
                planetary_computer.sign,
                timeout_seconds,
            )
        except HTTPError as exc:
            raise RuntimeError(f"Asset {key} HEAD returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Asset {key} HEAD failed: {exc}") from exc

        if source_size is not None and source_size > MAX_ASSET_BYTES:
            raise ValueError(f"Asset {key} exceeds the 2 GiB limit")

        if not force and target.exists():
            local_size = target.stat().st_size
            if source_size is not None and local_size == source_size:
                if _validate_existing_tiff(target):
                    downloaded[key] = {
                        "file": target.name,
                        "bytes": local_size,
                        "sha256": _sha256(target),
                        "local_sha256": _sha256(target),
                        "content_type": head_content_type,
                        "source_url": _unsigned_href(href),
                        "source_size_bytes": source_size,
                        "source_etag": source_etag,
                        "validation_method": "rasterio_tiff_signature",
                    }
                    print(
                        f"[{key}] Existing valid asset; skipped",
                        file=sys.stderr,
                        flush=True,
                    )
                    continue

        success = False
        for attempt in range(1, maximum_attempts + 1):
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{key}.",
                suffix=".tmp",
                dir=destination,
            )
            temporary = Path(temporary_name)
            try:
                signed_href = planetary_computer.sign(href)
                request = Request(
                    signed_href,
                    headers={"User-Agent": "urban-heat-intelligence/0.1"},
                )
                digest = hashlib.sha256()
                downloaded_bytes = 0
                last_progress = 0
                first_bytes = b""

                print(
                    f"[{key}] Attempt {attempt}/{maximum_attempts}",
                    file=sys.stderr,
                    flush=True,
                )

                with os.fdopen(descriptor, "wb") as stream:
                    with urlopen(request, timeout=timeout_seconds) as response:
                        content_length = response.headers.get("Content-Length")
                        try:
                            expected_bytes = int(content_length) if content_length else None
                        except (TypeError, ValueError):
                            expected_bytes = None
                        if expected_bytes is None:
                            expected_bytes = source_size
                        content_type = response.headers.get("Content-Type")

                        if expected_bytes is not None and expected_bytes > MAX_ASSET_BYTES:
                            raise ValueError(f"Asset {key} exceeds the 2 GiB limit")

                        while True:
                            chunk = response.read(chunk_size)
                            if not chunk:
                                break
                            if not first_bytes:
                                first_bytes = chunk[:4]
                            downloaded_bytes += len(chunk)
                            if downloaded_bytes > MAX_ASSET_BYTES:
                                raise ValueError(f"Asset {key} exceeds the 2 GiB limit")
                            stream.write(chunk)
                            digest.update(chunk)

                            if downloaded_bytes - last_progress >= progress_interval:
                                if expected_bytes:
                                    percent = downloaded_bytes / expected_bytes * 100
                                    print(
                                        f"[{key}] {downloaded_bytes / 1048576:.1f} MiB / "
                                        f"{expected_bytes / 1048576:.1f} MiB "
                                        f"({percent:.1f}%)",
                                        file=sys.stderr,
                                        flush=True,
                                    )
                                else:
                                    print(
                                        f"[{key}] {downloaded_bytes / 1048576:.1f} MiB",
                                        file=sys.stderr,
                                        flush=True,
                                    )
                                last_progress = downloaded_bytes

                    stream.flush()
                    os.fsync(stream.fileno())

                if expected_bytes is not None and downloaded_bytes != expected_bytes:
                    raise RuntimeError(
                        f"Asset {key} incomplete: received {downloaded_bytes} "
                        f"of {expected_bytes} bytes"
                    )
                if not _is_tiff(first_bytes):
                    raise ValueError(f"Asset {key} is not a valid TIFF")

                os.replace(temporary, target)
                final_sha256 = digest.hexdigest()
                downloaded[key] = {
                    "file": target.name,
                    "bytes": downloaded_bytes,
                    "sha256": final_sha256,
                    "local_sha256": final_sha256,
                    "content_type": content_type,
                    "source_url": _unsigned_href(href),
                    "source_size_bytes": source_size if source_size is not None else expected_bytes,
                    "source_etag": source_etag,
                    "validation_method": "downloaded_tiff_signature",
                }
                print(
                    f"[{key}] Complete: {downloaded_bytes / 1048576:.1f} MiB",
                    file=sys.stderr,
                    flush=True,
                )
                success = True
                break
            except HTTPError as exc:
                temporary.unlink(missing_ok=True)
                retryable = exc.code in (403, 408, 429, 500, 502, 503, 504)
                if not retryable or attempt == maximum_attempts:
                    raise RuntimeError(f"Asset {key} returned HTTP {exc.code}") from exc
            except (URLError, TimeoutError, OSError) as exc:
                temporary.unlink(missing_ok=True)
                if attempt == maximum_attempts:
                    raise RuntimeError(f"Asset {key} download failed: {exc}") from exc
            except Exception:
                temporary.unlink(missing_ok=True)
                raise

            delay = 2**attempt
            print(
                f"[{key}] Retrying in {delay} seconds...",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)

        if not success:
            raise RuntimeError(f"Asset {key} failed after all retries")

    metadata = {
        "record_type": "sentinel2_scene_asset_download",
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "scene": {
            "item_id": scene_id,
            "collection_id": scene.get("collection_id"),
            "acquired_at": scene.get("acquired_at"),
            "cloud_cover_percent": scene.get("cloud_cover_percent"),
            "platform": scene.get("platform"),
            "epsg": scene.get("epsg"),
            "ground_sample_distance_meters": scene.get("ground_sample_distance_meters"),
        },
        "assets": downloaded,
        "interpretation": [
            "B04 is Sentinel-2 red surface reflectance; B08 is near-infrared surface reflectance.",
            "SCL is the Sentinel-2 Level-2A scene classification layer used for pixel masking.",
            "No vegetation index or land-cover class is produced by acquisition.",
            "Signed asset query parameters are not stored.",
            "SHA-256 values are calculated from local bytes and are not source-attestation.",
            "Source ETag values are copied from HTTP HEAD.",
        ],
    }
    metadata_path = destination / "scene_metadata.json"
    temporary_metadata = metadata_path.with_suffix(".json.tmp")
    temporary_metadata.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary_metadata, metadata_path)
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenes", required=True, type=Path)
    parser.add_argument("--scene-id", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        discovery = json.loads(args.scenes.read_text(encoding="utf-8"))
        if discovery.get("record_type") != "sentinel2_l2a_stac_scene_discovery":
            raise ValueError("Input is not a Sentinel-2 scene discovery report")
        matches = [
            row for row in discovery.get("scenes", []) if row.get("item_id") == args.scene_id
        ]
        if len(matches) != 1 or matches[0].get("ndvi_processing_assets_available") is not True:
            raise ValueError("Expected one scene with both B04 and B08 NDVI assets")
        result = download_sentinel2_scene_assets(
            matches[0], args.output_dir, force=args.force, timeout_seconds=args.timeout
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Sentinel-2 download failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "scene_id": result["scene"]["item_id"],
                "output_dir": str(args.output_dir),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
