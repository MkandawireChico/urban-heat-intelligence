"""Download selected Sentinel-2 L2A assets with signed Planetary Computer URLs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen
from typing import Any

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


def download_sentinel2_scene_assets(
    scene: dict[str, Any], output_dir: str | Path, *, force: bool = False,
    timeout_seconds: float = 180.0,
) -> dict[str, Any]:
    """Download B04, B08 and SCL assets and write checksum-backed provenance."""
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
        raise ValueError(f"Scene is missing required asset hrefs: {', '.join(missing)}")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    try:
        import planetary_computer  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError("Install geo dependencies: pip install -e '.[geo]'") from exc

    destination = Path(output_dir) / scene_id
    if destination.exists() and not force:
        raise FileExistsError(f"Scene directory exists: {destination}; pass --force to replace")
    destination.mkdir(parents=True, exist_ok=True)
    downloaded: dict[str, dict[str, Any]] = {}
    for key in REQUIRED_ASSETS:
        href = assets[key]
        parts = urlsplit(href)
        if parts.scheme != "https" or not parts.netloc:
            raise ValueError(f"Asset {key} must use HTTPS")
        request = Request(
            planetary_computer.sign(href),
            headers={"User-Agent": "urban-heat-intelligence/0.1"},
        )
        try:
            with urlopen(request, timeout=timeout_seconds) as response:
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > MAX_ASSET_BYTES:
                    raise ValueError(f"Asset {key} exceeds the 2 GiB download limit")
                payload = response.read(MAX_ASSET_BYTES + 1)
                content_type = response.headers.get("Content-Type")
        except HTTPError as exc:
            raise RuntimeError(f"Sentinel-2 asset {key} returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Sentinel-2 asset {key} download failed: {exc}") from exc
        if len(payload) > MAX_ASSET_BYTES or not _is_tiff(payload):
            raise ValueError(f"Asset {key} is oversized or is not a valid TIFF")
        target = destination / FILENAMES[key]
        descriptor, temporary_name = tempfile.mkstemp(prefix=f".{key}.", suffix=".tmp", dir=destination)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, target)
        finally:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)
        downloaded[key] = {
            "file": target.name,
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "content_type": content_type,
            "source_url": _unsigned_href(href),
        }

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
        ],
    }
    metadata_path = destination / "scene_metadata.json"
    temporary_metadata = metadata_path.with_suffix(".json.tmp")
    temporary_metadata.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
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
        matches = [row for row in discovery.get("scenes", []) if row.get("item_id") == args.scene_id]
        if len(matches) != 1 or matches[0].get("ndvi_processing_assets_available") is not True:
            raise ValueError("Expected one scene with both B04 and B08 NDVI assets")
        result = download_sentinel2_scene_assets(matches[0], args.output_dir, force=args.force, timeout_seconds=args.timeout)
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Sentinel-2 download failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"success": True, "scene_id": result["scene"]["item_id"], "output_dir": str(args.output_dir)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
