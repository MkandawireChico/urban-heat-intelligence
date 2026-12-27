"""Discover Sentinel-2 Level-2A scenes for the Blantyre study boundary.

Discovery records metadata and public asset references only. It does not
download imagery, calculate NDVI or certify pixel-level cloud-free coverage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from heatadapt.stac import DEFAULT_STAC_ENDPOINT, search_stac_scenes

COLLECTION = "sentinel-2-l2a"
REQUIRED_NDVI_ASSETS = ("B04", "B08")
REQUIRED_SCL_ASSET = "SCL"


def _safe_href(href: str) -> str:
    parts = urlsplit(href)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def discover_sentinel2_scenes(
    boundary_path: str | Path,
    output_path: str | Path,
    *,
    start_date: str,
    end_date: str,
    maximum_cloud_cover: float = 20.0,
    limit: int = 100,
    endpoint: str = DEFAULT_STAC_ENDPOINT,
    force: bool = False,
) -> dict[str, Any]:
    """Discover Sentinel-2 L2A scene metadata and identify NDVI asset availability."""
    boundary_file = Path(boundary_path)
    boundary_metadata_file = boundary_file.with_suffix(boundary_file.suffix + ".json")
    output = Path(output_path)
    if not boundary_file.is_file():
        raise FileNotFoundError(boundary_file)
    if output.exists() and not force:
        raise FileExistsError(f"Output already exists: {output}. Pass --force to replace it.")
    try:
        start = datetime.fromisoformat(start_date).date()
        end = datetime.fromisoformat(end_date).date()
    except ValueError as error:
        raise ValueError("Dates must use YYYY-MM-DD format") from error
    if end < start:
        raise ValueError("end_date must not precede start_date")
    if not 0 <= maximum_cloud_cover <= 100:
        raise ValueError("maximum_cloud_cover must be between 0 and 100")
    if limit < 1 or limit > 1000:
        raise ValueError("limit must be between 1 and 1000")

    if not boundary_metadata_file.is_file():
        raise FileNotFoundError(f"Boundary metadata sidecar is missing: {boundary_metadata_file}")
    raw_boundary = boundary_file.read_bytes()
    boundary_hash = hashlib.sha256(raw_boundary).hexdigest()
    metadata = json.loads(boundary_metadata_file.read_text(encoding="utf-8"))
    if (
        not isinstance(metadata, dict)
        or metadata.get("status")
        != "provisional_for_pipeline_development_and_initial_city_wide_screening"
    ):
        raise ValueError(
            "Boundary sidecar does not declare the expected provisional boundary status"
        )
    source = metadata.get("source")
    processing = metadata.get("processing")
    if (
        not isinstance(source, dict)
        or source.get("layer") != "MWI_BlantyreCity"
        or source.get("feature_count") != 26
    ):
        raise ValueError(
            "Boundary sidecar does not match the inspected World Bank 26-polygon layer"
        )
    if (
        not isinstance(processing, dict)
        or processing.get("output_crs") != "EPSG:4326"
        or processing.get("feature_count") != 1
    ):
        raise ValueError("Boundary sidecar must declare one dissolved EPSG:4326 feature")
    if processing.get("output_sha256") != boundary_hash:
        raise ValueError("Boundary GeoJSON checksum does not match its metadata sidecar")
    document = json.loads(raw_boundary)
    if not isinstance(document, dict) or document.get("type") != "FeatureCollection":
        raise ValueError("Boundary must be a GeoJSON FeatureCollection")
    features = document.get("features")
    if not isinstance(features, list) or len(features) != 1:
        raise ValueError("Sentinel-2 discovery requires one dissolved city-boundary feature")
    geometry = features[0].get("geometry") if isinstance(features[0], dict) else None
    if not isinstance(geometry, dict) or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Boundary feature must contain Polygon or MultiPolygon geometry")

    scenes = search_stac_scenes(
        collection_ids=[COLLECTION],
        intersects=geometry,
        datetime_range=f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
        max_cloud_cover=maximum_cloud_cover,
        limit=limit,
        endpoint=endpoint,
    )
    output_scenes: list[dict[str, Any]] = []
    for scene in scenes:
        asset_names = sorted(scene.assets)
        available = [asset for asset in REQUIRED_NDVI_ASSETS if asset in scene.assets]
        output_scenes.append(
            {
                **scene.to_dict(),
                "assets": {name: _safe_href(href) for name, href in scene.assets.items()},
                "available_ndvi_assets": available,
                "ndvi_asset_pair_available": len(available) == len(REQUIRED_NDVI_ASSETS),
                "scl_asset_available": REQUIRED_SCL_ASSET in scene.assets,
                "ndvi_processing_assets_available": len(available) == len(REQUIRED_NDVI_ASSETS)
                and REQUIRED_SCL_ASSET in scene.assets,
                "missing_ndvi_assets": [
                    asset for asset in REQUIRED_NDVI_ASSETS if asset not in scene.assets
                ]
                + ([REQUIRED_SCL_ASSET] if REQUIRED_SCL_ASSET not in scene.assets else []),
                "asset_names": asset_names,
            }
        )

    result: dict[str, Any] = {
        "record_type": "sentinel2_l2a_stac_scene_discovery",
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "source": {
            "stac_endpoint": endpoint,
            "collection": COLLECTION,
            "boundary_file": boundary_file.name,
            "boundary_sha256": boundary_hash,
            "boundary_status": "provisional_not_authoritative",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "maximum_scene_cloud_cover_percent": maximum_cloud_cover,
            "limit": limit,
            "returned_scene_count": len(output_scenes),
        },
        "status": "scene_metadata_discovered_pending_asset_and_pixel_qa",
        "scenes": output_scenes,
        "limitations": [
            (
                "Scene-level cloud cover is not a substitute for pixel-level cloud, "
                "shadow and cirrus masking."
            ),
            (
                "B04, B08 and SCL availability indicates candidate NDVI inputs only; "
                "no index has been calculated."
            ),
            "Sentinel-2 surface reflectance does not provide land-surface temperature.",
            (
                "Asset URLs are recorded without query strings; re-resolve or sign "
                "assets when downloading."
            ),
            (
                "Scene discovery does not validate seasonal comparability, geometric "
                "alignment or valid-pixel coverage."
            ),
            "No Sentinel-2 imagery is downloaded by this command.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    try:
        temporary.write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, type=Path)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--maximum-cloud-cover", type=float, default=20.0)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--endpoint", default=DEFAULT_STAC_ENDPOINT)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = discover_sentinel2_scenes(
            args.boundary,
            args.output,
            start_date=args.start,
            end_date=args.end,
            maximum_cloud_cover=args.maximum_cloud_cover,
            limit=args.limit,
            endpoint=args.endpoint,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Sentinel-2 scene discovery failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "output": str(args.output),
                "scene_count": result["source"]["returned_scene_count"],
                "ndvi_asset_pairs": sum(
                    1 for scene in result["scenes"] if scene["ndvi_asset_pair_available"]
                ),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
