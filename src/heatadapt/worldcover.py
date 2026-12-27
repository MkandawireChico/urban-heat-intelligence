"""Discover ESA WorldCover 2021 land-cover tiles intersecting the provisional study area."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from heatadapt.stac import DEFAULT_STAC_ENDPOINT, search_stac_scenes

COLLECTION = "esa-worldcover"
SUPPORTED_YEARS = {2021}
CLASS_LEGEND = {
    10: "tree_cover",
    20: "shrubland",
    30: "grassland",
    40: "cropland",
    50: "built_up",
    60: "bare_or_sparse_vegetation",
    70: "snow_and_ice",
    80: "permanent_water_bodies",
    90: "herbaceous_wetland",
    95: "mangroves",
    100: "moss_and_lichen",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _unsigned_href(href: str) -> str:
    parts = urlsplit(href)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def discover_worldcover_tiles(
    boundary_path: str | Path,
    output_path: str | Path,
    *,
    year: int = 2021,
    endpoint: str = DEFAULT_STAC_ENDPOINT,
    limit: int = 100,
    force: bool = False,
) -> dict[str, Any]:
    """Discover ESA WorldCover tile metadata; does not download or classify imagery."""
    boundary_file, output = Path(boundary_path), Path(output_path)
    sidecar = boundary_file.with_suffix(boundary_file.suffix + ".json")
    if not boundary_file.is_file() or not sidecar.is_file():
        raise FileNotFoundError("Boundary GeoJSON and metadata sidecar are required")
    if output.exists() and not force:
        raise FileExistsError(f"Output exists: {output}; pass --force to replace")
    if year not in SUPPORTED_YEARS:
        raise ValueError(
            "The integrated acquisition workflow supports ESA WorldCover 2021 v200 only"
        )
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    boundary_hash = _sha256(boundary_file)
    metadata = json.loads(sidecar.read_text(encoding="utf-8"))
    if (
        metadata.get("status")
        != "provisional_for_pipeline_development_and_initial_city_wide_screening"
        or metadata.get("processing", {}).get("output_crs") != "EPSG:4326"
        or metadata.get("processing", {}).get("output_sha256") != boundary_hash
    ):
        raise ValueError(
            "Boundary sidecar or checksum is not the expected provisional WGS84 version"
        )
    document = json.loads(boundary_file.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("type") != "FeatureCollection":
        raise ValueError("Boundary must be a GeoJSON FeatureCollection")
    features = document.get("features")
    if not isinstance(features, list) or len(features) != 1 or not isinstance(features[0], dict):
        raise ValueError("WorldCover discovery requires one dissolved boundary feature")
    geometry = features[0].get("geometry")
    if not isinstance(geometry, dict) or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Boundary geometry must be Polygon or MultiPolygon")

    scenes = search_stac_scenes(
        collection_ids=[COLLECTION],
        intersects=geometry,
        datetime_range=f"{year}-01-01T00:00:00Z/{year}-12-31T23:59:59Z",
        max_cloud_cover=None,
        limit=limit,
        endpoint=endpoint,
    )
    tiles: list[dict[str, Any]] = []
    for scene in scenes:
        tile_match = re.fullmatch(
            r"ESA_WorldCover_10m_2021_v200_([NS]\d{2}[EW]\d{3})",
            scene.item_id,
        )
        if tile_match is None:
            continue
        tile_code = tile_match.group(1)
        href = (
            "https://esa-worldcover.s3.eu-central-1.amazonaws.com/"
            f"v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile_code}_Map.tif"
        )
        tiles.append(
            {
                "item_id": scene.item_id,
                "tile_code": tile_code,
                "collection_id": scene.collection_id,
                "acquired_at": scene.acquired_at,
                "epsg": scene.epsg,
                "ground_sample_distance_meters": scene.ground_sample_distance_meters,
                "bbox": list(scene.bbox) if scene.bbox else None,
                "map_asset": _unsigned_href(href),
                "asset_metadata": scene.asset_metadata.get("map", {}),
            }
        )
    result: dict[str, Any] = {
        "record_type": "esa_worldcover_stac_tile_discovery",
        "schema_version": "1.0",
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "status": "tile_metadata_discovered_pending_download_and_pixel_review"
        if tiles
        else "hold_no_intersecting_tiles",
        "source": {
            "provider": "European Space Agency WorldCover",
            "collection": COLLECTION,
            "reference_year": year,
            "product_version": "v100" if year == 2020 else "v200",
            "resolution_meters": 10,
            "stac_endpoint": endpoint,
            "boundary_sha256": boundary_hash,
            "boundary_status": "provisional_not_authoritative",
            "tile_count": len(tiles),
            "licence": "CC BY 4.0",
            "attribution": f"© ESA WorldCover project {year} / Contains modified Copernicus Sentinel data ({year}) processed by ESA WorldCover consortium",
            "doi": "https://doi.org/10.5281/zenodo.5571936"
            if year == 2020
            else "https://doi.org/10.5281/zenodo.7254221",
        },
        "class_legend": {str(key): value for key, value in CLASS_LEGEND.items()},
        "tiles": tiles,
        "limitations": [
            "WorldCover is a modelled global land-cover product, not a current field inventory.",
            "The reference year 2021 is not a current 2026 land-cover observation.",
            "The product's global validation accuracy does not establish local Blantyre accuracy.",
            "Class 50 built-up does not describe building condition, occupancy or informal settlement status.",
            "The provisional 2018 Blantyre boundary is not an authoritative current boundary.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(output)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, type=Path)
    parser.add_argument("--year", type=int, default=2021)
    parser.add_argument("--endpoint", default=DEFAULT_STAC_ENDPOINT)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = discover_worldcover_tiles(
            args.boundary,
            args.output,
            year=args.year,
            endpoint=args.endpoint,
            limit=args.limit,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"ESA WorldCover discovery failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "tile_count": result["source"]["tile_count"],
                "status": result["status"],
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
