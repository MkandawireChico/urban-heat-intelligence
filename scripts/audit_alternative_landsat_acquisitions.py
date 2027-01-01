#!/usr/bin/env python3
"""Inventory alternative Landsat 8/9 L2SP acquisitions for Blantyre.

This is a catalogue-level discovery audit. It does not infer pixel-level thermal
coverage from scene cloud metadata and does not approve a surface-temperature
composite.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from shapely.geometry import shape
from shapely.ops import unary_union

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "landsat-c2-l2"
START = "2018-01-01T00:00:00Z"
END = "2026-12-31T23:59:59Z"
BASELINE = {
    "LC09_L2SP_167071_20250914_02_T1",
    "LC08_L2SP_167071_20250922_02_T1",
    "LC09_L2SP_167071_20251016_02_T1",
    "LC08_L2SP_167071_20251024_02_T1",
    "LC09_L2SP_167071_20251101_02_T1",
}
AOI_PATH = "data/boundaries/processed/blantyre_city_2018.geojson"


def load_aoi(path: Path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    geometries = [shape(feature["geometry"]) for feature in payload["features"] if feature.get("geometry")]
    if not geometries:
        raise ValueError("Study boundary contains no geometry")
    aoi = unary_union(geometries)
    if not aoi.is_valid:
        aoi = aoi.buffer(0)
    if aoi.is_empty or not aoi.is_valid:
        raise ValueError("Study boundary is empty or invalid")
    return aoi


def search_catalogue(aoi, session: requests.Session) -> list[dict]:
    west, south, east, north = aoi.bounds
    params = {
        "collections": COLLECTION,
        "bbox": f"{west},{south},{east},{north}",
        "datetime": f"{START}/{END}",
        "limit": 100,
    }
    url = f"{STAC}/search"
    records: list[dict] = []
    page = 0
    while url:
        response = session.get(url, params=params if page == 0 else None, timeout=90,
                               headers={"Accept": "application/geo+json"})
        response.raise_for_status()
        document = response.json()
        records.extend(document.get("features", []))
        link = next((item for item in document.get("links", []) if item.get("rel") == "next"), None)
        url = urljoin(url, link["href"]) if link else None
        page += 1
        if page > 30 and url:
            raise RuntimeError("STAC pagination exceeded 30 pages; inventory is incomplete")
    return records


def classify(items: list[dict], aoi) -> dict:
    all_items = []
    eligible = []
    for item in items:
        props = item.get("properties", {})
        item_id = str(item.get("id", ""))
        platform = props.get("platform")
        if not platform:
            platform = "landsat-8" if item_id.startswith("LC08_") else "landsat-9" if item_id.startswith("LC09_") else None
        platform = str(platform).lower().replace("_", "-") if platform else None
        level = props.get("landsat:processing_level") or props.get("processing_level")
        if not level and "_L2SP_" in item_id:
            level = "L2SP"
        assets = item.get("assets", {})
        asset_keys = {key.lower() for key in assets}
        has_thermal = "lwir11" in asset_keys or "st_b10" in asset_keys
        geometry = item.get("geometry")
        intersects = bool(geometry and shape(geometry).intersects(aoi))
        record = {
            "item_id": item_id,
            "datetime": props.get("datetime"),
            "date": str(props.get("datetime", ""))[:10],
            "year": str(props.get("datetime", ""))[:4],
            "month": str(props.get("datetime", ""))[5:7],
            "platform": platform,
            "processing_level": level,
            "wrs_path": props.get("landsat:wrs_path"),
            "wrs_row": props.get("landsat:wrs_row"),
            "cloud_cover_percent": props.get("eo:cloud_cover"),
            "has_st_b10_asset": has_thermal,
            "has_qa_pixel": "qa_pixel" in asset_keys,
            "has_qa_radsat": "qa_radsat" in asset_keys,
            "has_st_qa": "qa" in asset_keys or "st_qa" in asset_keys,
            "geometry_intersects_study_area": intersects,
            "baseline_2025_scene": item_id in BASELINE,
        }
        all_items.append(record)
        if (level == "L2SP" and platform in {"landsat-8", "landsat-9"}
                and has_thermal and intersects):
            eligible.append(record)

    annual = Counter(row["year"] for row in eligible)
    monthly = Counter(row["month"] for row in eligible)
    path_rows = Counter(f'{row["wrs_path"]}/{row["wrs_row"]}' for row in eligible)
    by_year_path = Counter(f'{row["year"]}:{row["wrs_path"]}/{row["wrs_row"]}' for row in eligible)
    nonbaseline = [row for row in eligible if not row["baseline_2025_scene"]]
    complete_assets = [
        row for row in eligible
        if row["has_qa_pixel"] and row["has_qa_radsat"] and row["has_st_qa"]
    ]
    return {
        "catalogue_record_count": len(items),
        "eligible_l2sp_scene_count": len(eligible),
        "eligible_nonbaseline_scene_count": len(nonbaseline),
        "baseline_scene_count_found": sum(row["baseline_2025_scene"] for row in eligible),
        "eligible_with_required_qa_asset_metadata_count": len(complete_assets),
        "eligible_missing_required_qa_asset_metadata_count": len(eligible) - len(complete_assets),
        "annual_scene_counts": dict(sorted(annual.items())),
        "monthly_scene_counts": dict(sorted(monthly.items())),
        "wrs_path_row_counts": dict(sorted(path_rows.items())),
        "year_path_row_counts": dict(sorted(by_year_path.items())),
        "eligible_scenes": sorted(eligible, key=lambda row: (row["date"], row["item_id"])),
        "catalogue_records": sorted(all_items, key=lambda row: (row["date"], row["item_id"])),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--aoi", type=Path, default=Path(AOI_PATH))
    parser.add_argument("--output", type=Path, default=Path("artifacts/phase4_prompt3/alternative_landsat_inventory.json"))
    args = parser.parse_args()
    aoi = load_aoi(args.aoi)
    session = requests.Session()
    session.headers["User-Agent"] = "urban-heat-intelligence-phase4-prompt3/1.0"
    items = search_catalogue(aoi, session)
    summary = classify(items, aoi)
    report = {
        "schema_version": "1.0.0",
        "record_type": "phase4_prompt3_alternative_landsat_acquisition_inventory",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_area": "Blantyre City, Malawi",
        "study_boundary": args.aoi.as_posix(),
        "boundary_status": "provisional World Bank 2018 study extent; not confirmed legal ward geography",
        "catalogue": STAC,
        "collection": COLLECTION,
        "source_authority": "USGS Landsat Collection 2 Level-2; Microsoft Planetary Computer used as STAC distribution catalogue",
        "search_window_utc": [START, END],
        "search_geometry": "bounding box query followed by exact feature-geometry intersection",
        "eligibility": {
            "platforms": ["landsat-8", "landsat-9"],
            "processing_level": "L2SP",
            "thermal_asset": "lwir11 / ST_B10",
            "required_qa_assets": ["qa_pixel", "qa_radsat", "qa / st_qa"],
            "scene_cloud_filter": "none at inventory stage; cloud percentage retained as metadata",
        },
        "summary": {key: value for key, value in summary.items()
                    if key not in {"eligible_scenes", "catalogue_records"}},
        "eligible_scenes": summary["eligible_scenes"],
        "catalogue_records": summary["catalogue_records"],
        "interpretation": {
            "pixel_level_qa_performed": False,
            "native_pixel_coverage_recomputed_on_epsg32736_grid": False,
            "composite_approved": False,
            "publication_status": "hold",
            "limitations": [
                "Catalogue intersection and scene metadata do not establish valid thermal pixels within the study area.",
                "Scene cloud percentage is not a substitute for pixel-level QA.",
                "This inventory does not reproduce the 0.99 percent temporal-union screen on the frozen EPSG:32736 grid.",
                "No new thermal observations are created by reprojecting or combining scenes.",
                "Landsat surface temperature is not air temperature, indoor temperature, personal exposure or clinical risk.",
            ],
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(report, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    args.output.write_bytes(encoded)
    print(json.dumps({
        "success": True,
        "output": args.output.as_posix(),
        "sha256": hashlib.sha256(encoded).hexdigest(),
        **report["summary"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
