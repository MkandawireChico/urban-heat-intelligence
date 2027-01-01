#!/usr/bin/env python3
"""Catalogue-level screening of non-Landsat thermal sources for Blantyre. Version 1.1."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from shapely.geometry import shape, box

CMR = "https://cmr.earthdata.nasa.gov/search"
PC_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
BBOX = (34.90, -15.90, 35.20, -15.60)
START = "2025-09-01T00:00:00Z"
END = "2025-11-30T23:59:59Z"
CMR_PRODUCTS = (
    ("ECOSTRESS L2T Land Surface Temperature and Emissivity", "ECO_L2T_LSTE", "002"),
    ("MODIS Terra daily LST", "MOD11A1", "061"),
    ("VIIRS Suomi-NPP daily LST", "VNP21A1D", "002"),
)
SLSTR_COLLECTION = "sentinel-3-slstr-lst-l2-netcdf"


def request_json(session: requests.Session, url: str, params: dict[str, Any]) -> dict:
    response = session.get(url, params=params, timeout=90, headers={"Accept": "application/json"})
    response.raise_for_status()
    return response.json()


def cmr_product(session: requests.Session, label: str, short_name: str, version: str) -> dict:
    collection_payload = request_json(session, f"{CMR}/collections.json", {
        "short_name": short_name, "version": version, "page_size": 10,
    })
    entries = collection_payload.get("feed", {}).get("entry", [])
    if not entries:
        return {
            "label": label, "provider": "NASA CMR", "short_name": short_name,
            "version_requested": version, "status": "collection_not_found",
            "granules": [], "granule_count": 0,
        }
    collection = entries[0]
    granule_payload = request_json(session, f"{CMR}/granules.json", {
        "short_name": short_name,
        "version": version,
        "temporal": f"{START},{END}",
        "bounding_box": ",".join(str(v) for v in BBOX),
        "page_size": 200,
        "sort_key": "-start_date",
    })
    granules = granule_payload.get("feed", {}).get("entry", [])
    rows = []
    for g in granules:
        links = g.get("links", [])
        data_links = [x.get("href") for x in links
                      if x.get("rel") in ("http://esipfed.org/ns/fedsearch/1.1/data#",
                                          "http://esipfed.org/ns/fedsearch/1.1/service#")]
        rows.append({
            "granule_id": g.get("id"),
            "producer_granule_id": g.get("producer_granule_id"),
            "start_date": g.get("time_start"),
            "end_date": g.get("time_end"),
            "cloud_cover": g.get("cloud_cover"),
            "day_night": g.get("day_night_flag"),
            "orbit": g.get("orbit_number"),
            "data_link_count": len(data_links),
            "has_data_link": bool(data_links),
        })
    return {
        "label": label, "provider": "NASA CMR",
        "short_name": short_name, "version": collection.get("version_id"),
        "collection_concept_id": collection.get("id"),
        "collection_title": collection.get("dataset_id") or collection.get("entry_title"),
        "granule_count": len(rows), "granules": rows,
        "status": "granules_found" if rows else "no_granules_in_window_and_bbox",
        "cmr_search_url": granule_payload.get("feed", {}).get("id"),
    }


def slstr_product(session: requests.Session) -> dict:
    collection_url = f"{PC_STAC}/collections/{SLSTR_COLLECTION}"
    response = session.get(collection_url, timeout=90, headers={"Accept": "application/json"})
    if response.status_code == 404:
        return {"label": "Sentinel-3 SLSTR L2 LST", "provider": "Microsoft Planetary Computer",
                "collection_id": SLSTR_COLLECTION, "status": "collection_not_found"}
    response.raise_for_status()
    collection = response.json()
    search = request_json(session, f"{PC_STAC}/search", {
        "collections": SLSTR_COLLECTION,
        "bbox": ",".join(str(v) for v in BBOX),
        "datetime": f"{START}/{END}",
        "limit": 100,
    })
    items = search.get("features", [])
    return {
        "label": "Sentinel-3 SLSTR L2 LST",
        "provider": "Copernicus via Microsoft Planetary Computer",
        "collection_id": SLSTR_COLLECTION,
        "title": collection.get("title"),
        "description": collection.get("description"),
        "license": collection.get("license"),
        "spatial_resolution": collection.get("summaries", {}).get("gsd"),
        "granule_count": len(items),
        "granules": [{
            "item_id": x.get("id"),
            "datetime": x.get("properties", {}).get("datetime"),
            "platform": x.get("properties", {}).get("platform"),
            "cloud_cover": x.get("properties", {}).get("eo:cloud_cover"),
            "asset_keys": sorted(x.get("assets", {}).keys()),
        } for x in items],
        "status": "granules_found" if items else "no_granules_in_window_and_bbox",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="reports/phase4_prompt4_thermal_sources/source_inventory.json")
    args = parser.parse_args()
    session = requests.Session()
    session.headers["User-Agent"] = "urban-heat-intelligence-phase4-prompt4/1.0"
    results = []
    errors = []
    for label, short_name, version in CMR_PRODUCTS:
        try:
            results.append(cmr_product(session, label, short_name, version))
        except Exception as exc:
            errors.append({"source": short_name, "error": f"{type(exc).__name__}: {exc}"})
            results.append({"label": label, "short_name": short_name, "version_requested": version,
                            "status": "catalogue_query_failed", "granule_count": None, "granules": []})
    try:
        results.append(slstr_product(session))
    except Exception as exc:
        errors.append({"source": SLSTR_COLLECTION, "error": f"{type(exc).__name__}: {exc}"})
        results.append({"label": "Sentinel-3 SLSTR L2 LST", "collection_id": SLSTR_COLLECTION,
                        "status": "catalogue_query_failed", "granule_count": None, "granules": []})
    payload = {
        "schema_version": "1.0.0",
        "record_type": "phase4_prompt4_alternative_thermal_source_catalogue_inventory",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_area": "Blantyre, Malawi",
        "spatial_query_bbox_wgs84": list(BBOX),
        "temporal_window_utc": [START, END],
        "sources": results,
        "query_errors": errors,
        "interpretation": {
            "catalogue_discovery_only": True,
            "pixel_level_qa_performed": False,
            "native_raster_downloaded": False,
            "coverage_or_representativeness_established": False,
            "publication_status": "hold",
        },
        "screening_notes": [
            "Granule discovery does not prove usable pixels inside the study boundary.",
            "Temporal, spatial, cloud, quality-flag and geolocation support must be assessed from source rasters.",
            "ECOSTRESS observations are irregular orbital snapshots and require day/night and overpass-time separation.",
            "MODIS and VIIRS thermal products have kilometre-scale support and are contextual, not neighbourhood-scale substitutes.",
            "Sentinel-3 SLSTR LST has approximately 1 km support and cannot replace the held Landsat 30 m analysis.",
            "ASTER GED is historical emissivity climatology, not contemporaneous LST.",
            "LST is not air temperature, indoor temperature, personal exposure or clinical heat risk.",
        ],
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = [{"source": x.get("short_name", x.get("collection_id")),
                "status": x.get("status"), "granule_count": x.get("granule_count")}
               for x in results]
    print(json.dumps({"success": not errors, "summary": summary, "query_errors": errors,
                      "output": str(output)}, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
