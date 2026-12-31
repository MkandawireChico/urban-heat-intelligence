#!/usr/bin/env python3
"""Inspect SALB Malawi download links and MASDAP Blantyre WFS candidates.

The script records metadata and geometry checks only. It does not promote any
source to the project's accepted boundary set.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import geopandas as gpd
import requests
from bs4 import BeautifulSoup
from shapely.geometry import shape
from shapely.ops import transform
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/reference/salb_masdap_source_inspection.json"
SALB_URL = "https://salb.un.org/en/data/mwi"
MASDAP_WFS = "https://www.masdap.mw/geoserver/wfs"
WORLD_BANK = ROOT / "data/boundaries/processed/blantyre_city_2018.geojson"
TIMEOUT = 45
HEADERS = {"User-Agent": "UrbanHeatIntelligence/1.0 (research source inspection)"}


def get(url: str, params: dict | None = None):
    response = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    return response


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspect_salb() -> dict:
    result = {
        "page_url": SALB_URL,
        "page_retrieved": False,
        "links": [],
        "geojson_or_shapefile_links": [],
        "rest_api_links": [],
        "error": None,
    }
    try:
        response = get(SALB_URL)
        result["page_retrieved"] = True
        soup = BeautifulSoup(response.text, "html.parser")
        links = []
        for anchor in soup.find_all("a", href=True):
            label = " ".join(anchor.get_text(" ", strip=True).split())
            href = urljoin(response.url, anchor["href"])
            if any(word in (label + " " + href).lower()
                   for word in ("geojson", "shapefile", "rest api", "download", "administrative units")):
                links.append({"label": label, "url": href})
        # Deduplicate without losing order.
        seen = set()
        result["links"] = [x for x in links if not (x["url"] in seen or seen.add(x["url"]))]
        result["geojson_or_shapefile_links"] = [
            x for x in result["links"]
            if re.search(r"geojson|\.zip(?:$|\?)|\.shp(?:$|\?)|shapefile", x["url"] + " " + x["label"], re.I)
        ]
        result["rest_api_links"] = [x for x in result["links"] if "rest api" in x["label"].lower()]
        result["page_sha256"] = sha256(response.content)
        result["page_final_url"] = response.url
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def get_world_bank():
    frame = gpd.read_file(WORLD_BANK)
    if frame.crs is None:
        raise RuntimeError("World Bank baseline has no declared CRS")
    return frame.to_crs("EPSG:32736").geometry.union_all()


def inspect_masdap() -> dict:
    result = {
        "wfs_url": MASDAP_WFS,
        "capabilities_retrieved": False,
        "candidate_layers": [],
        "feature_inspections": [],
        "errors": [],
    }
    try:
        response = get(MASDAP_WFS, {
            "service": "WFS", "version": "2.0.0", "request": "GetCapabilities"
        })
        result["capabilities_retrieved"] = True
        soup = BeautifulSoup(response.content, "xml")
        names = [x.get_text(strip=True) for x in soup.find_all("Name")]
        titles = [x.get_text(" ", strip=True) for x in soup.find_all("Title")]
        candidates = []
        for name in names:
            if any(term in name.lower() for term in ("blantyre_boundary", "geonode:blantyre")):
                candidates.append(name)
        result["candidate_layers"] = sorted(set(candidates))
        result["capabilities_sha256"] = sha256(response.content)
        baseline = get_world_bank()
        transformer = Transformer.from_crs("EPSG:4326", "EPSG:32736", always_xy=True).transform
        for layer in result["candidate_layers"]:
            try:
                feature_response = get(MASDAP_WFS, {
                    "service": "WFS",
                    "version": "1.0.0",
                    "request": "GetFeature",
                    "typeName": layer,
                    "outputFormat": "application/json",
                })
                payload = feature_response.json()
                features = payload.get("features", [])
                records = []
                geoms = []
                for feature in features:
                    props = feature.get("properties") or {}
                    geom_json = feature.get("geometry")
                    geom = shape(geom_json) if geom_json else None
                    if geom is None:
                        continue
                    projected = transform(transformer, geom)
                    geoms.append(projected)
                    records.append({
                        "properties": props,
                        "geometry_type": geom.geom_type,
                        "is_valid": bool(geom.is_valid),
                        "is_empty": bool(geom.is_empty),
                    })
                inspection = {
                    "layer": layer,
                    "http_status": feature_response.status_code,
                    "feature_count": len(features),
                    "crs": (payload.get("crs") or {}).get("properties", {}).get("name"),
                    "response_bytes": len(feature_response.content),
                    "response_sha256": sha256(feature_response.content),
                    "features": records[:20],
                }
                if geoms:
                    merged = gpd.GeoSeries(geoms, crs="EPSG:32736").union_all()
                    inspection["merged_area_km2"] = round(merged.area / 1_000_000, 6)
                    inspection["world_bank_iou"] = round(
                        merged.intersection(baseline).area / merged.union(baseline).area, 8
                    )
                    inspection["world_bank_symmetric_difference_km2"] = round(
                        merged.symmetric_difference(baseline).area / 1_000_000, 6
                    )
                    inspection["all_geometries_valid"] = all(g.is_valid for g in geoms)
                result["feature_inspections"].append(inspection)
            except Exception as exc:
                result["errors"].append(f"{layer}: {type(exc).__name__}: {exc}")
    except Exception as exc:
        result["errors"].append(f"GetCapabilities: {type(exc).__name__}: {exc}")
    return result


def main() -> int:
    report = {
        "schema_version": "1.0.0",
        "record_type": "salb_masdap_source_inspection",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_area": "Blantyre City, Malawi",
        "salb": inspect_salb(),
        "masdap": inspect_masdap(),
        "decision": {
            "salb_geometry_accepted": False,
            "masdap_geometry_accepted": False,
            "ward_crosswalk_authorised": False,
            "world_bank_baseline_replaced": False,
            "reason": "Source discovery and geometric comparison do not establish legal authority, suitable scale, licence compatibility or equivalence to the 23 NSO census wards."
        }
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
