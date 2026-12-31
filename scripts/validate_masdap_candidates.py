#!/usr/bin/env python3
"""Validate four previously identified MASDAP candidates without promoting unverified data."""
from __future__ import annotations

import argparse
import hashlib
import json
import socket
import ssl
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

USER_AGENT = "UrbanHeatIntelligence/1.0 (MASDAP candidate source validation)"
TIMEOUT = 25
CANDIDATES: list[dict[str, Any]] = [
    {
        "key": "blantyre_boundary",
        "title": "blantyre_boundary",
        "resource_id": "c874a25e-52a1-4fd0-b1a3-49dee9031ce7",
        "metadata_url": "https://www.masdap.mw/catalogue/csw_to_extra_format/c874a25e-52a1-4fd0-b1a3-49dee9031ce7/blantyre_boundary.html",
        "published": "2019-01-16",
        "crs": "EPSG:32736",
        "extent": [684256.0625, 8228404.0, 729506.0625, 8302343.5],
        "licence": "Not Specified",
        "decision": "reject_for_geometry_adoption",
        "reason": "No licence, custodian confirmation, temporal validity or legal authority is established. A 2019 catalogue publication date does not establish a current authoritative city boundary. Existing provisional World Bank geometry remains unchanged.",
    },
    {
        "key": "srtm_color_relief",
        "title": "SRTM Color Relief",
        "resource_id": "4bf92f18-584a-11e3-b58b-12313d0244c1",
        "metadata_url": "https://www.masdap.mw/catalogue/csw_to_extra_format/4bf92f18-584a-11e3-b58b-12313d0244c1/SRTM%20Color%20Relief.html",
        "published": "2013-11-28",
        "crs": "EPSG:4326",
        "extent": [32.0, -18.0, 36.0, -8.0],
        "licence": "Not Specified",
        "decision": "reject_as_terrain_input",
        "reason": "The catalogue describes a processed SRTM 90 m product and a Malawi clip distributed by Mapbox, but does not establish a numerical elevation raster, exact source version, vertical units or usable resource endpoint. A colour-relief visual is not a defensible substitute for an elevation DEM.",
    },
    {
        "key": "malawi_landcover_2010_scheme_i",
        "title": "Malawi Landcover 2010 Scheme I",
        "resource_id": "acf10dec-b97d-11e3-95bc-12313d0244c1",
        "metadata_url": "https://www.masdap.mw/catalogue/csw_to_extra_format/acf10dec-b97d-11e3-95bc-12313d0244c1/Malawi%20Landcover%202010%20Scheme%20I.html",
        "published": "2014-04-01",
        "crs": "EPSG:32736",
        "extent": [52560.0, 8094385.0, 1226400.0, 8974765.0],
        "licence": "Not Specified",
        "decision": "retain_as_historical_candidate_not_acquired",
        "reason": "The metadata describes 30 m Landsat-derived 2010-epoch land cover and reports Malawi-wide overall accuracy 83.0937% and kappa 0.7744. These are not Blantyre-specific accuracy measures. The historical layer overlaps the existing WorldCover 2021 baseline in theme but has a different epoch and scheme. No licence is specified and no validated download resource is established; do not acquire or publish until permissions, class definitions and resource bytes are verified.",
    },
    {
        "key": "land_use_land_cover_2016",
        "title": "Land Use, Land Cover 2016",
        "resource_id": "cd395340-ae21-11e9-a1cd-0242ac160003",
        "metadata_url": "https://www.masdap.mw/catalogue/csw_to_extra_format/cd395340-ae21-11e9-a1cd-0242ac160003/Land%20Use%2C%20Land%20Cover%202016.html",
        "published": "2019-07-24",
        "crs": "EPSG:4326",
        "extent": [32.671499962487, -17.127509988741, 35.915019651266995, -9.363618298641],
        "licence": "Not Specified",
        "decision": "reject_pending_provenance_and_licence",
        "reason": "The record describes a 2016 map clipped from Sentinel-2 global land-cover data but does not identify an exact source product/version, class schema, local validation or redistribution terms. The temporal and methodological lineage is insufficient for a defensible comparison with WorldCover 2021.",
    },
]

ENDPOINTS = [
    {"name": "legacy_catalogue_api", "url": "https://www.masdap.mw/api/datasets/"},
    {"name": "legacy_wfs_capabilities", "url": "https://www.masdap.mw/geoserver/ows?service=WFS&version=2.0.0&request=GetCapabilities"},
    {"name": "legacy_wcs_capabilities", "url": "https://www.masdap.mw/geoserver/ows?service=WCS&version=2.0.1&request=GetCapabilities"},
    {"name": "legacy_csw_capabilities", "url": "https://www.masdap.mw/catalogue/csw?service=CSW&version=2.0.2&request=GetCapabilities"},
    {"name": "current_portal", "url": "https://masdap.gov.mw/"},
    {"name": "current_portal_catalogue_api", "url": "https://masdap.gov.mw/api/datasets/"},
    {"name": "current_portal_wfs_capabilities", "url": "https://masdap.gov.mw/geoserver/ows?service=WFS&version=2.0.0&request=GetCapabilities"},
]

class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
    def handle_data(self, data: str) -> None:
        value = " ".join(data.split())
        if value:
            self.parts.append(value)


def _fetch(url: str) -> dict[str, Any]:
    started = time.monotonic()
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json,application/xml,*/*"})
    try:
        with urlopen(req, timeout=TIMEOUT) as response:
            body = response.read(2_000_001)
            elapsed = round(time.monotonic() - started, 3)
            return {
                "requested_url": url,
                "final_url": response.geturl(),
                "http_status": response.status,
                "content_type": response.headers.get("Content-Type"),
                "bytes_read": len(body),
                "truncated_at_2mb": len(body) > 2_000_000,
                "sha256": hashlib.sha256(body).hexdigest(),
                "elapsed_seconds": elapsed,
                "error": None,
            }
    except HTTPError as exc:
        return {"requested_url": url, "final_url": exc.geturl(), "http_status": exc.code,
                "content_type": exc.headers.get("Content-Type") if exc.headers else None,
                "bytes_read": 0, "sha256": None, "elapsed_seconds": round(time.monotonic()-started,3),
                "error": f"HTTPError: {exc.code}"}
    except (URLError, TimeoutError, socket.timeout, ssl.SSLError, OSError) as exc:
        return {"requested_url": url, "final_url": None, "http_status": None,
                "content_type": None, "bytes_read": 0, "sha256": None,
                "elapsed_seconds": round(time.monotonic()-started,3),
                "error": f"{type(exc).__name__}: {exc}"}


def _candidate_result(candidate: dict[str, Any]) -> dict[str, Any]:
    response = _fetch(candidate["metadata_url"])
    page_text = ""
    if response.get("http_status") == 200:
        # Re-fetch only after a successful bounded probe to extract readable metadata.
        req = Request(candidate["metadata_url"], headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        try:
            with urlopen(req, timeout=TIMEOUT) as stream:
                raw = stream.read(2_000_000)
            parser = _Text()
            parser.feed(raw.decode("utf-8", errors="replace"))
            page_text = " ".join(parser.parts).lower()
        except (URLError, TimeoutError, OSError):
            page_text = ""
    observed = {
        "title_present": candidate["title"].lower() in page_text if page_text else None,
        "licence_not_specified_present": ("not specified" in page_text or "not specified" in page_text) if page_text else None,
    }
    result = dict(candidate)
    result["live_metadata_probe"] = response
    result["metadata_text_checks"] = observed
    result["resource_bytes_acquired"] = False
    result["accepted_for_analysis"] = False
    return result


def build_report() -> dict[str, Any]:
    candidate_results = [_candidate_result(c) for c in CANDIDATES]
    endpoint_results = []
    for endpoint in ENDPOINTS:
        item = dict(endpoint)
        item["probe"] = _fetch(endpoint["url"])
        endpoint_results.append(item)
    return {
        "schema_version": "1.0.0",
        "record_type": "phase3_prompt6_masdap_candidate_validation",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_area": "Blantyre City, Malawi",
        "status": "completed_with_access_and_licensing_limitations",
        "candidate_count": len(candidate_results),
        "candidates": candidate_results,
        "service_endpoint_probes": endpoint_results,
        "decisions": {
            "accepted_datasets": [],
            "acquired_datasets": [],
            "boundary_replacement_authorised": False,
            "world_bank_boundary_preserved": True,
            "worldcover_2021_remains_primary_landcover_reference": True,
            "srtm_candidate_admitted_as_dem": False,
        },
        "limitations": [
            "A catalogue record is not proof of a downloadable resource or permission to redistribute.",
            "No candidate resource binary was downloaded; no source bytes, raster grid, vector geometries, class codes or numerical elevations were independently validated.",
            "MASDAP endpoint probes record this workflow runner's access outcome only. A network or TLS failure does not prove the service is offline.",
            "The 2010 land-cover accuracy statistics are metadata claims for Malawi overall, not a Blantyre accuracy assessment.",
            "The four records have unspecified licences in their catalogue metadata. Seek written custodian clarification before reuse or redistribution.",
            "No candidate is promoted to the accepted project source package."
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build_report()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {
        "status": report["status"],
        "candidate_count": report["candidate_count"],
        "accepted_datasets": report["decisions"]["accepted_datasets"],
        "acquired_datasets": report["decisions"]["acquired_datasets"],
        "metadata_http_statuses": {c["key"]: c["live_metadata_probe"]["http_status"] for c in report["candidates"]},
        "output": str(args.output),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
