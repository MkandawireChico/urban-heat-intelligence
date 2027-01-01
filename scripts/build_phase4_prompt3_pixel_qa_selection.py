#!/usr/bin/env python3
"""Build a fixed, auditable six-scene selection for Prompt 3 pixel-level QA."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import requests
from shapely.geometry import shape
from shapely.ops import unary_union

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "landsat-c2-l2"
CANDIDATE_IDS = (
    "LC08_L2SP_167071_20240919_02_T1",
    "LC09_L2SP_167071_20240927_02_T1",
    "LC08_L2SP_167071_20241106_02_T1",
    "LC09_L2SP_167071_20260901_02_T1",
    "LC09_L2SP_167071_20261019_02_T1",
    "LC08_L2SP_167071_20261128_02_T1",
)
REQUIRED_ASSETS = ("lwir11", "qa_pixel", "qa_radsat", "qa", "mtl.json")


def load_aoi(path: Path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    geometries = [shape(row["geometry"]) for row in payload["features"] if row.get("geometry")]
    if not geometries:
        raise ValueError("Study boundary contains no geometry")
    geometry = unary_union(geometries)
    if not geometry.is_valid:
        geometry = geometry.buffer(0)
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("Study boundary geometry is invalid")
    return geometry


def build_selection(items: list[dict[str, Any]], aoi) -> dict[str, Any]:
    by_id = {str(item.get("id")): item for item in items}
    missing = [scene_id for scene_id in CANDIDATE_IDS if scene_id not in by_id]
    if missing:
        raise ValueError(f"STAC did not return all fixed candidates: {missing}")
    selected = []
    for scene_id in CANDIDATE_IDS:
        item = by_id[scene_id]
        props = item.get("properties", {})
        assets = item.get("assets", {})
        level = props.get("landsat:processing_level") or props.get("processing_level")
        if not level and "_L2SP_" in scene_id:
            level = "L2SP"
        platform = str(props.get("platform", "")).lower().replace("_", "-")
        if not platform:
            platform = "landsat-8" if scene_id.startswith("LC08_") else "landsat-9"
        if level != "L2SP" or platform not in {"landsat-8", "landsat-9"}:
            raise ValueError(f"Candidate {scene_id} is not Landsat 8/9 L2SP")
        if not item.get("geometry") or not shape(item["geometry"]).intersects(aoi):
            raise ValueError(f"Candidate {scene_id} does not intersect the study boundary")
        missing_assets = [key for key in REQUIRED_ASSETS if not isinstance(assets.get(key), dict)
                          or not str(assets[key].get("href", "")).startswith("https://")]
        if missing_assets:
            raise ValueError(f"Candidate {scene_id} is missing required assets: {missing_assets}")
        path = props.get("landsat:wrs_path")
        row = props.get("landsat:wrs_row")
        try:
            path_number = int(path)
            row_number = int(row)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Candidate {scene_id} has invalid WRS path/row {path}/{row}") from exc
        if path_number != 167 or row_number != 71:
            raise ValueError(f"Candidate {scene_id} has unexpected WRS path/row {path}/{row}")
        path, row = path_number, row_number
        selected.append({
            "item_id": scene_id,
            "collection_id": COLLECTION,
            "geometry": item["geometry"],
            "bbox": item.get("bbox"),
            "acquired_at": props.get("datetime"),
            "cloud_cover_percent": props.get("eo:cloud_cover"),
            "platform": platform,
            "processing_level": level,
            "wrs_path": path,
            "wrs_row": row,
            "epsg": props.get("proj:epsg"),
            "ground_sample_distance_meters": props.get("gsd"),
            "assets": {key: assets[key]["href"].split("?")[0] for key in REQUIRED_ASSETS},
            "asset_metadata": {
                key: {k: v for k, v in assets[key].items() if k != "href"}
                for key in REQUIRED_ASSETS
            },
        })
    return {
        "record_type": "landsat_scene_selection",
        "selection_status": "candidate_set_meets_minimum_count",
        "created_at_utc": None,
        "criteria": {
            "selection_type": "fixed candidate shortlist for pixel-level QA",
            "years": [2024, 2026],
            "months": [9, 10, 11],
            "wrs_path_row": "167/071",
            "scene_cloud_cover_used_as_acceptance_test": False,
            "required_processing_level": "L2SP",
            "required_assets": list(REQUIRED_ASSETS),
        },
        "selected_scene_count": len(selected),
        "minimum_scenes_for_comparison": 2,
        "selected_scenes": selected,
        "limitations": [
            "The fixed shortlist prioritises low scene-level cloud metadata for efficient QA; cloud metadata is not pixel-level QA.",
            "All candidate scenes require pixel QA and fixed-grid support evaluation.",
            "Passing a scene-level or union coverage screen does not approve a composite or seasonal comparison.",
            "Landsat LST is not air temperature, indoor temperature, personal exposure or clinical heat risk.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aoi", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    aoi = load_aoi(args.aoi)
    session = requests.Session()
    session.headers["User-Agent"] = "urban-heat-intelligence-phase4-prompt3/1.1"
    items = []
    for scene_id in CANDIDATE_IDS:
        response = session.get(
            f"{STAC}/collections/{COLLECTION}/items/{scene_id}",
            headers={"Accept": "application/geo+json"},
            timeout=90,
        )
        response.raise_for_status()
        items.append(response.json())
    report = build_selection(items, aoi)
    from datetime import datetime, timezone
    report["created_at_utc"] = datetime.now(timezone.utc).isoformat()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"success": True, "selected_scene_count": len(items),
                      "scene_ids": [row["item_id"] for row in report["selected_scenes"]]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
