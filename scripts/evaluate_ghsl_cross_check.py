#!/usr/bin/env python3
"""Evaluate official GHSL R2023A population and built-up products for Blantyre."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

UA = "UrbanHeatIntelligence/1.0 (GHSL source evaluation)"
TIMEOUT = 25
S3_BASE = "https://jrc-ghsl.s3.eu-central-1.amazonaws.com/"
SOURCES = [
    {
        "product": "GHS-POP R2023A",
        "product_id": "GHS_POP_GLOBE_R2023A",
        "doi": "10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE",
        "official_url": "https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php",
        "aws_registry": "https://registry.opendata.aws/ghs-pop/",
        "bucket_prefix": "ghs-pop/",
        "epochs": list(range(1975, 2031, 5)),
        "resolutions": ["100 m", "1 km", "3 arcsec", "30 arcsec"],
        "crs": ["ESRI:54009", "EPSG:4326"],
        "units": "residential population count per cell (count layers); density in Mollweide variants",
        "encoding": "Float64",
        "nodata": -200,
        "license": "CC BY 4.0",
        "source_method": "CIESIN GPWv4.11 population totals disaggregated using GHSL built-up distribution, volume and residential classification; 2025 and 2030 are projections.",
        "recommended_epoch": 2020,
        "role": "secondary population-distribution sensitivity comparison only",
    },
    {
        "product": "GHS-BUILT-S R2023A",
        "product_id": "GHS_BUILT_S_GLOBE_R2023A",
        "doi": "10.2905/9F06F36F-4B11-47EC-ABB0-4F8B7B1D72EA",
        "official_url": "https://human-settlement.emergency.copernicus.eu/ghs_buS2023.php",
        "aws_registry": "https://registry.opendata.aws/ghs-built-s/",
        "bucket_prefix": "ghs-built-s/",
        "epochs": list(range(1975, 2031, 5)),
        "resolutions": ["100 m", "1 km", "3 arcsec", "30 arcsec", "10 m (2018 only)"],
        "crs": ["ESRI:54009", "EPSG:4326"],
        "units": "square metres of built-up surface per cell",
        "encoding": "UInt16 at 100 m; UInt32 at 1 km; Byte at 10 m (2018)",
        "nodata": "65535 at 100 m; 4294967295 at 1 km; 255 at 10 m",
        "license": "CC BY 4.0",
        "source_method": "Landsat-supported historical epochs and Sentinel-2 composite-supported 2018 anchor; other epochs spatial-temporal interpolations or extrapolations.",
        "recommended_epoch": 2020,
        "role": "secondary built-form comparison; not equivalent to land-cover class 50",
    },
]

def fetch(url: str) -> dict[str, Any]:
    started = time.monotonic()
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read(2_000_001)
            return {
                "url": url, "final_url": response.geturl(), "http_status": response.status,
                "content_type": response.headers.get("Content-Type"), "bytes_read": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
                "truncated": len(body) > 2_000_000,
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "error": None, "_body": body,
            }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"url": url, "final_url": None, "http_status": None, "content_type": None,
                "bytes_read": 0, "sha256": None, "truncated": False,
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "error": f"{type(exc).__name__}: {exc}", "_body": b""}

def list_bucket(prefix: str) -> dict[str, Any]:
    query = urllib.parse.urlencode({"list-type": "2", "prefix": prefix, "max-keys": "1000"})
    probe = fetch(S3_BASE + "?" + query)
    body = probe.pop("_body")
    keys: list[str] = []
    objects: list[dict[str, Any]] = []
    common_prefixes: list[str] = []
    truncated = False
    if probe["http_status"] == 200:
        try:
            root = ET.fromstring(body)
            ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
            for node in root.findall(".//s3:Contents", ns):
                key = node.findtext("s3:Key", default="", namespaces=ns)
                size = node.findtext("s3:Size", default="", namespaces=ns)
                etag = node.findtext("s3:ETag", default="", namespaces=ns)
                keys.append(key)
                objects.append({"key": key, "size_bytes": int(size) if size.isdigit() else None,
                                "etag": etag.strip('"')})
            common_prefixes = [node.text or "" for node in root.findall(".//s3:CommonPrefixes/s3:Prefix", ns)]
            truncated = (root.findtext("s3:IsTruncated", default="false", namespaces=ns).lower() == "true")
        except ET.ParseError as exc:
            probe["parse_error"] = str(exc)
    e2020_100m = [obj for obj in objects if "/54009/100m/2020/" in obj["key"]]
    e2020_3arcsec = [obj for obj in objects if "/4326/3asec/2020/" in obj["key"]]
    return {**probe, "prefix": prefix, "keys_returned": len(keys),
            "sample_keys": keys[:30], "common_prefixes": common_prefixes[:30],
            "e2020_100m_objects": e2020_100m, "e2020_3arcsec_objects": e2020_3arcsec,
            "listing_truncated": truncated,
            "note": "Object keys, sizes and ETags are catalogue evidence only; ETags are not asserted as SHA256. No raster bytes were acquired."}

def build_report() -> dict[str, Any]:
    products = []
    for source in SOURCES:
        page = fetch(source["official_url"])
        registry = fetch(source["aws_registry"])
        bucket = list_bucket(source["bucket_prefix"])
        page_body = page.pop("_body")
        registry_body = registry.pop("_body")
        page_text = page_body.decode("utf-8", errors="replace").lower()
        registry_text = registry_body.decode("utf-8", errors="replace").lower()
        products.append({
            **source,
            "official_page_probe": page,
            "official_page_product_name_present": source["product_id"].lower() in page_text,
            "aws_registry_probe": registry,
            "aws_registry_mentions_cc_by_4_0": "cc by 4.0" in registry_text or "creative commons attribution 4.0" in registry_text,
            "public_bucket_listing": bucket,
            "raster_acquired": False,
            "raster_checksum": None,
            "blantyre_clip_created": False,
        })
    return {
        "schema_version": "1.0.0",
        "record_type": "phase3_prompt7_ghsl_cross_check_evaluation",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_area": "Blantyre City, Malawi",
        "status": "catalogue_and_access_evaluation",
        "products": products,
        "comparison_design": {
            "population": {
                "primary": "WorldPop 2024 constrained population counts",
                "candidate": "GHS-POP R2023A E2020, preferably 100 m in a documented common projected grid",
                "comparison": "Compare spatial distribution and area aggregates after explicit reprojection, area-weighted resampling and AOI masking. Do not treat GHS-POP as 2024 truth or compare raw cell values across different grids.",
                "caveat": "GHS-POP uses GPWv4.11 census or administrative-unit totals and GHSL built-up layers. It is a modelled cross-check, not independent ground truth."
            },
            "built_up": {
                "primary": "ESA WorldCover 2021 v200 class 50 built-up",
                "candidate": "GHS-BUILT-S R2023A E2020 at 100 m; E2018 10 m is an observed Sentinel-2 anchor",
                "comparison": "Aggregate WorldCover built-up area to the GHSL grid and compare area estimates and spatial patterns. Do not equate binary class-50 area with GHSL built-up surface fraction.",
                "caveat": "GHS-BUILT-S 2020 is a temporal modelled epoch; 2018 10 m is a distinct observed anchor. Neither is a 2021 map."
            }
        },
        "decisions": {
            "ghsl_population_candidate": "retain_for_secondary_sensitivity_analysis_pending_raster_acquisition_and_grid_validation",
            "ghsl_built_surface_candidate": "retain_for_secondary_built_form_comparison_pending_raster_acquisition_and_grid_validation",
            "accepted_project_sources_added": [],
            "worldpop_2024_replaced": False,
            "worldcover_2021_replaced": False,
            "published_citywide_estimates_authorised": False,
            "raster_data_acquired": False
        },
        "limitations": [
            "No GHSL raster was downloaded, clipped, checksummed or numerically validated in this evaluation.",
            "S3 object listing is discovery evidence only. A returned key is not proof of a Blantyre tile or a successful raster read.",
            "GHSL population shares census-derived GPWv4.11 totals and built-up inputs; do not describe the product as independent population ground truth.",
            "GHS-POP E2025 and E2030 are projections and are not selected for historical comparison.",
            "GHS-BUILT-S built-up surface in square metres is not interchangeable with WorldCover class 50, impervious area, building footprints or heat exposure.",
            "World Bank planning areas remain provisional analytical zones, not legally confirmed wards."
        ]
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build_report()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "products": [{
            "product": p["product"],
            "official_http": p["official_page_probe"]["http_status"],
            "registry_http": p["aws_registry_probe"]["http_status"],
            "bucket_http": p["public_bucket_listing"]["http_status"],
            "bucket_keys_returned": p["public_bucket_listing"]["keys_returned"],
            "raster_acquired": p["raster_acquired"]
        } for p in report["products"]],
        "output": str(args.output)
    }, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
