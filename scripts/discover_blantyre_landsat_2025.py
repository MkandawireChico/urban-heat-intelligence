"""Discover Blantyre Landsat 8/9 Collection 2 Level-2 scenes via STAC.

Search uses the provisional World Bank 2018 Blantyre bounding box recorded in
data/boundaries/world_bank/blantyre_city_2018.json. It does not assert current
legal boundary status or exact city-polygon intersection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from heatadapt.stac import DEFAULT_STAC_ENDPOINT, search_stac_scenes

BOUNDARY_METADATA = Path("data/boundaries/world_bank/blantyre_city_2018.json")
COLLECTION_ID = "landsat-c2-l2"
START = "2025-09-01T00:00:00Z"
END = "2025-11-30T23:59:59Z"
BOUNDS = (34.963576, -15.891652, 35.125586, -15.697246)


def _bbox_polygon(bounds: tuple[float, float, float, float]) -> dict[str, Any]:
    west, south, east, north = bounds
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [west, south],
                [east, south],
                [east, north],
                [west, north],
                [west, south],
            ]
        ],
    }


def discover(output: Path, *, limit: int, endpoint: str, force: bool) -> dict[str, Any]:
    if output.exists() and not force:
        raise FileExistsError(f"{output} already exists; pass --force to replace it")
    if not BOUNDARY_METADATA.is_file():
        raise FileNotFoundError(f"Boundary metadata not found: {BOUNDARY_METADATA}")
    boundary = json.loads(BOUNDARY_METADATA.read_text(encoding="utf-8"))
    if boundary.get("boundary_id") != "blantyre-city-world-bank-2018-provisional":
        raise ValueError("Unexpected Blantyre boundary metadata identity")
    recorded_bounds = tuple(boundary.get("validation_summary", {}).get("wgs84_bounds", []))
    if recorded_bounds != BOUNDS:
        raise ValueError("Provisional Blantyre bounds differ from the recorded boundary metadata")

    scenes = search_stac_scenes(
        collection_ids=(COLLECTION_ID,),
        intersects=_bbox_polygon(BOUNDS),
        datetime_range=f"{START}/{END}",
        max_cloud_cover=20.0,
        limit=limit,
        endpoint=endpoint,
    )
    scene_records = [scene.to_dict() for scene in scenes]
    output_document = {
        "record_type": "landsat_stac_scene_discovery",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "provider": "Microsoft Planetary Computer STAC; source data USGS Landsat",
        "stac_endpoint": endpoint,
        "collection_id": COLLECTION_ID,
        "study_area": {
            "name": "Blantyre City provisional extent",
            "boundary_id": boundary["boundary_id"],
            "boundary_source": boundary.get("source_page"),
            "boundary_source_last_updated": boundary.get("source_last_updated"),
            "bounds_epsg4326": list(BOUNDS),
            "search_geometry": "bounding_box_polygon",
            "warning": (
                "Search uses the bounding box of the provisional 2018 World Bank "
                "boundary, not a confirmed current legal/planning boundary or an "
                "exact city polygon. Returned scene footprints still require review."
            ),
        },
        "criteria": {
            "start_datetime_utc": START,
            "end_datetime_utc": END,
            "platforms_expected": ["landsat-8", "landsat-9"],
            "collection": COLLECTION_ID,
            "required_processing_level_for_selection": "L2SP",
            "maximum_scene_cloud_cover_percent": 20.0,
            "cloud_cover_scope": "whole scene metadata, not Blantyre-only pixel cloud fraction",
            "required_asset_keys_for_temperature_processing": [
                "lwir11",
                "qa_pixel",
                "qa_radsat",
                "qa",
            ],
            "maximum_items": limit,
        },
        "scene_count": len(scene_records),
        "scenes": scene_records,
        "limitations": [
            "Discovery metadata does not establish pixel-level quality.",
            "Scene cloud cover is not the cloud fraction over Blantyre.",
            "The bounding-box query can return scenes whose footprint intersects only part of the box.",
            "Only L2SP scenes with a valid ST_B10 product are eligible for the existing temperature workflow.",
            "Surface temperature is land-surface temperature, not near-surface air temperature or personal heat exposure.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(
        json.dumps(output_document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(output)
    return output_document


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Discover Blantyre Landsat 8/9 Collection 2 Level-2 scenes."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/raw/landsat_scene_discovery_2025-09-01_2025-11-30.json"),
    )
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--endpoint", default=DEFAULT_STAC_ENDPOINT)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.limit <= 1000:
        parser.error("--limit must be between 1 and 1000")
    try:
        result = discover(args.output, limit=args.limit, endpoint=args.endpoint, force=args.force)
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Landsat discovery failed: {error}", file=sys.stderr)
        return 1
    digest = hashlib.sha256(args.output.read_bytes()).hexdigest()
    print(
        json.dumps(
            {
                "success": True,
                "output": str(args.output),
                "scene_count": result["scene_count"],
                "sha256": digest,
                "date_window": [START, END],
                "maximum_scene_cloud_cover_percent": 20.0,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
