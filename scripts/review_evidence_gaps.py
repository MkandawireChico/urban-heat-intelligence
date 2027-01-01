#!/usr/bin/env python3
"""Review remaining Blantyre urban-heat evidence gaps and probe justified source candidates."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

UA = "UrbanHeatIntelligence/1.0 (Phase 3 evidence-gap review)"
TIMEOUT = 35
AOI_BBOX = "34.80,-16.00,35.20,-15.50"

GAPS = [
    {
        "domain": "Population distribution",
        "current_evidence": "WorldPop 2024 constrained population counts, 100 m; national source verified in Prompt 1.",
        "gap": "Local age, health, income, disability and household-level vulnerability are not represented.",
        "candidate": "NSO census small-area tables or validated local administrative statistics.",
        "decision": "Do not infer social vulnerability from population counts. Require public, documented geography, date, definitions and disclosure-safe licence.",
        "priority": "high",
        "status": "unfilled; data access and privacy review required",
    },
    {
        "domain": "Land cover and vegetation",
        "current_evidence": "WorldCover 2021 classes; Sentinel-2 NDVI for two high-coverage 2025 dates; OSM natural/leisure/landuse features.",
        "gap": "No direct canopy height, shade, street-tree inventory or current tree-cover reference.",
        "candidate": "Local tree inventory or independently validated canopy-height/tree-cover product.",
        "decision": "Do not treat NDVI, WorldCover tree class or OSM tags as measured shade or canopy height. Avoid duplicating existing vegetation proxies without a distinct use.",
        "priority": "medium",
        "status": "unfilled; no sufficiently validated city-wide candidate accepted",
    },
    {
        "domain": "Urban form and building morphology",
        "current_evidence": "OSM building footprints and roads; WorldCover built-up class.",
        "gap": "Building height, floor count, roof material, street-canyon geometry and footprint completeness are unknown.",
        "candidate": "Validated building-height or building-morphology dataset; local building inventory if licensed.",
        "decision": "OSM footprints do not establish complete building coverage or building heights. GHSL built-up surface is a coarse built-up proxy, not a substitute for building-level morphology.",
        "priority": "high",
        "status": "unfilled; no local height source verified",
    },
    {
        "domain": "Terrain and elevation",
        "current_evidence": "No accepted elevation raster or terrain derivatives in the source inventory.",
        "gap": "Elevation, slope and aspect are absent. These support terrain context and drainage/topographic interpretation.",
        "candidate": "Copernicus DEM GLO-30 Public, with GLO-90 as fallback if 30 m Malawi tile is unavailable.",
        "decision": "Justified distinct source gap. GLO-30 is a DSM, not bare-earth terrain; inspect exact tile availability, quality layers, vertical datum and edge coverage before accepting. Do not use coloured relief products as elevation data.",
        "priority": "medium",
        "status": "candidate; exact Blantyre tile availability must be confirmed",
    },
    {
        "domain": "Meteorological background",
        "current_evidence": "ERA5-Land catalogue and methodology reviewed in Prompt 8; no Blantyre values downloaded.",
        "gap": "No local station-validated time series or local observations.",
        "candidate": "ERA5-Land monthly means for regional context; Malawi Department of Climate Change and Meteorological Services station observations if obtainable with provenance and permission.",
        "decision": "ERA5-Land remains a coarse regional candidate. It does not resolve neighbourhood conditions. Station data require station metadata, completeness, units, quality flags and reuse terms.",
        "priority": "high",
        "status": "candidate only; no new source accepted",
    },
    {
        "domain": "Thermal observations",
        "current_evidence": "Landsat 8/9 L2 surface temperature has extremely sparse QA-valid Blantyre coverage; Prompt 2 found 2.846% union coverage for path/row 167/071 across 278 scenes and zero pixels valid across all scenes.",
        "gap": "No defensible city-wide, temporally consistent LST surface.",
        "candidate": "NASA ECOSTRESS tiled L2 LST&E V003, 70 m, as opportunistic supplementary snapshots.",
        "decision": "A distinct thermal source is justified for investigation. ISS sampling, cloud/QC masks, historical data gaps and variable overpass times prevent assuming regular coverage. Inspect actual CMR granules and per-scene AOI coverage before any acquisition or city-wide claim.",
        "priority": "high",
        "status": "candidate; actual granule coverage probe required",
    },
    {
        "domain": "Health and heat vulnerability",
        "current_evidence": "Population counts and healthcare OSM features only.",
        "gap": "No validated heat-health outcomes, age-specific population, clinical risk or household exposure.",
        "candidate": "Public, aggregated health or census indicators with documented definitions and governance.",
        "decision": "Do not construct clinical risk or social vulnerability scores from proxies. Require ethical, legal, spatial and temporal suitability review.",
        "priority": "high",
        "status": "unfilled; no approved dataset",
    },
]

PROBES = [
    {"name": "Copernicus DEM product and licensing", "url": "https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM"},
    {"name": "Copernicus DEM public AWS registry", "url": "https://registry.opendata.aws/copernicus-dem/"},
    {"name": "Copernicus DEM 30 m public bucket readme", "url": "https://copernicus-dem-30m.s3.amazonaws.com/readme.html"},
    {"name": "Copernicus DEM 30 m tile index", "url": "https://copernicus-dem-30m.s3.amazonaws.com/tileList.txt"},
    {"name": "Copernicus GLO-30 tile S16 E034", "url": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S16_00_E034_00_DEM/Copernicus_DSM_COG_10_S16_00_E034_00_DEM.tif", "method": "HEAD"},
    {"name": "Copernicus GLO-30 tile S16 E035", "url": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S16_00_E035_00_DEM/Copernicus_DSM_COG_10_S16_00_E035_00_DEM.tif", "method": "HEAD"},
    {"name": "Copernicus GLO-30 tile S15 E034", "url": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S15_00_E034_00_DEM/Copernicus_DSM_COG_10_S15_00_E034_00_DEM.tif", "method": "HEAD"},
    {"name": "Copernicus GLO-30 tile S15 E035", "url": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S15_00_E035_00_DEM/Copernicus_DSM_COG_10_S15_00_E035_00_DEM.tif", "method": "HEAD"},
    {"name": "Copernicus GLO-90 tile S16 E034", "url": "https://copernicus-dem-90m.s3.amazonaws.com/Copernicus_DSM_COG_30_S16_00_E034_00_DEM/Copernicus_DSM_COG_30_S16_00_E034_00_DEM.tif", "method": "HEAD"},
    {"name": "Copernicus GLO-90 tile S16 E035", "url": "https://copernicus-dem-90m.s3.amazonaws.com/Copernicus_DSM_COG_30_S16_00_E035_00_DEM/Copernicus_DSM_COG_30_S16_00_E035_00_DEM.tif", "method": "HEAD"},
    {"name": "Copernicus GLO-90 tile S15 E034", "url": "https://copernicus-dem-90m.s3.amazonaws.com/Copernicus_DSM_COG_30_S15_00_E034_00_DEM/Copernicus_DSM_COG_30_S15_00_E034_00_DEM.tif", "method": "HEAD"},
    {"name": "Copernicus GLO-90 tile S15 E035", "url": "https://copernicus-dem-90m.s3.amazonaws.com/Copernicus_DSM_COG_30_S15_00_E035_00_DEM/Copernicus_DSM_COG_30_S15_00_E035_00_DEM.tif", "method": "HEAD"},
    {"name": "NASA ECOSTRESS tiled LST&E V003 catalogue", "url": "https://data.nasa.gov/dataset/ecostress-tiled-land-surface-temperature-and-emissivity-instantaneous-l2-global-70-m-v003"},
    {"name": "NASA CMR ECOSTRESS Blantyre granule search", "url": "https://cmr.earthdata.nasa.gov/search/granules.json?" + urllib.parse.urlencode({"short_name": "ECO_L2T_LSTE", "version": "003", "bounding_box": AOI_BBOX, "page_size": "10", "sort_key": "-start_date"})},
]

def probe(item: dict[str, str]) -> dict[str, Any]:
    started = time.monotonic()
    request = urllib.request.Request(item["url"], headers={"User-Agent": UA, "Accept": "application/json, text/html, */*"}, method=item.get("method", "GET"))
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read(5_000_001) if item.get("method") != "HEAD" else b""
            decoded = body.decode("utf-8", errors="replace")
            result: dict[str, Any] = {
                **item,
                "http_status": response.status,
                "final_url": response.geturl(),
                "content_type": response.headers.get("Content-Type"),
                "bytes_read": len(body),
                "content_length": response.headers.get("Content-Length"),
                "sha256": hashlib.sha256(body).hexdigest() if body else None,
                "truncated": len(body) > 5_000_000,
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "error": None,
            }
            if item["name"] == "Copernicus DEM 30 m tile index":
                result["contains_blantyre_30m_tiles"] = all(token in decoded for token in ("S16_00_E034_00", "S16_00_E035_00", "S15_00_E034_00", "S15_00_E035_00"))
                result["blantyre_tile_tokens_found"] = [token for token in ("S16_00_E034_00", "S16_00_E035_00", "S15_00_E034_00", "S15_00_E035_00") if token in decoded]
            elif "cmr.earthdata.nasa.gov" in item["url"]:
                try:
                    payload = json.loads(decoded)
                    entries = payload.get("feed", {}).get("entry", [])
                    result["granule_count_returned"] = len(entries)
                    result["granule_samples"] = [
                        {
                            "id": entry.get("id"),
                            "title": entry.get("title"),
                            "time_start": entry.get("time_start"),
                            "time_end": entry.get("time_end"),
                            "granule_size": entry.get("granule_size"),
                            "links": [
                                link.get("href") for link in entry.get("links", [])
                                if link.get("rel", "").endswith("/data#")
                            ][:3],
                        }
                        for entry in entries[:20]
                    ]
                    result["hits"] = payload.get("feed", {}).get("hits")
                    result["cmr_parse_error"] = None
                except (json.JSONDecodeError, AttributeError, TypeError) as exc:
                    result["granule_count_returned"] = None
                    result["granule_samples"] = []
                    result["hits"] = None
                    result["cmr_parse_error"] = f"{type(exc).__name__}: {exc}"
            else:
                lower = decoded.lower()
                result["copernicus_dem_mention"] = "copernicus dem" in lower or "copernicus_dem" in lower
                result["global_coverage_mention"] = "global" in lower or "worldwide" in lower
                result["dsm_mention"] = "digital surface model" in lower or "dsm" in lower
                result["ecostress_mention"] = "ecostress" in lower
                result["v003_mention"] = "v003" in lower or "version 3" in lower
            return result
    except urllib.error.HTTPError as exc:
        return {
            **item, "http_status": exc.code, "final_url": exc.geturl(),
            "content_type": exc.headers.get("Content-Type"),
            "content_length": exc.headers.get("Content-Length"),
            "bytes_read": 0, "sha256": None, "truncated": False,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "error": f"HTTPError: {exc.code} {exc.reason}",
        }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {
            **item, "http_status": None, "final_url": None, "content_type": None,
            "bytes_read": 0, "content_length": None, "sha256": None, "truncated": False,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }

DEM_TILE_OBJECTS = [
    {"name": "S16_E034", "url": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S16_00_E034_00_DEM/Copernicus_DSM_COG_10_S16_00_E034_00_DEM.tif"},
    {"name": "S16_E035", "url": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S16_00_E035_00_DEM/Copernicus_DSM_COG_10_S16_00_E035_00_DEM.tif"},
    {"name": "S15_E034", "url": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S15_00_E034_00_DEM/Copernicus_DSM_COG_10_S15_00_E034_00_DEM.tif"},
    {"name": "S15_E035", "url": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S15_00_E035_00_DEM/Copernicus_DSM_COG_10_S15_00_E035_00_DEM.tif"},
]

def download_and_validate_dem_tiles(output_dir: Path) -> dict[str, Any]:
    """Download the four public GLO-30 COG tiles and validate their raster metadata."""
    try:
        import numpy as np
        import rasterio
    except ImportError as exc:
        raise RuntimeError("rasterio and numpy are required for DEM validation") from exc

    output_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for tile in DEM_TILE_OBJECTS:
        filename = tile["name"].lower() + "_copernicus_dem_glo30.tif"
        destination = output_dir / filename
        temporary = output_dir / (filename + ".part")
        digest = hashlib.sha256()
        byte_count = 0
        request = urllib.request.Request(tile["url"], headers={"User-Agent": UA})
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response, temporary.open("wb") as target:
            if response.status != 200:
                raise RuntimeError(f"{tile['name']} download returned HTTP {response.status}")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                target.write(chunk)
                digest.update(chunk)
                byte_count += len(chunk)
        os.replace(temporary, destination)

        with rasterio.open(destination) as dataset:
            if dataset.driver != "GTiff" or dataset.count != 1:
                raise RuntimeError(f"{tile['name']} is not a single-band GeoTIFF")
            if dataset.crs is None or dataset.crs.to_epsg() != 4326:
                raise RuntimeError(f"{tile['name']} CRS is not EPSG:4326")
            if dataset.width <= 0 or dataset.height <= 0:
                raise RuntimeError(f"{tile['name']} has invalid raster dimensions")
            band = dataset.read(1, masked=True)
            valid_count = int(np.ma.count(band))
            if valid_count == 0:
                raise RuntimeError(f"{tile['name']} contains no valid elevation pixels")
            minimum = float(band.min())
            maximum = float(band.max())
            records.append({
                "tile": tile["name"],
                "source_url": tile["url"],
                "filename": filename,
                "bytes": byte_count,
                "sha256": digest.hexdigest(),
                "driver": dataset.driver,
                "crs": dataset.crs.to_string(),
                "width": dataset.width,
                "height": dataset.height,
                "band_count": dataset.count,
                "dtype": dataset.dtypes[0],
                "nodata": dataset.nodata,
                "transform": list(dataset.transform)[:6],
                "bounds": [dataset.bounds.left, dataset.bounds.bottom, dataset.bounds.right, dataset.bounds.top],
                "valid_pixel_count": valid_count,
                "elevation_min": minimum,
                "elevation_max": maximum,
                "units": "metres, subject to product vertical datum metadata",
            })
    return {
        "product": "Copernicus DEM GLO-30 Public",
        "acquisition_method": "Direct HTTPS download from public AWS S3 COG object URLs",
        "source_tile_count": len(records),
        "all_tiles_downloaded_and_validated": len(records) == 4,
        "licence": "Copernicus DEM GLO-30 Public licence; retain required attribution and conditions",
        "attribution": "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved",
        "doi": "10.5270/ESA-c5d3d65",
        "tiles": records,
    }

def build_report(*, include_probes: bool = True, download_dem_dir: Path | None = None) -> dict[str, Any]:
    results = [probe(item) for item in PROBES] if include_probes else []
    dem_acquisition = download_and_validate_dem_tiles(download_dem_dir) if download_dem_dir else None
    cmr = next((item for item in results if "cmr.earthdata.nasa.gov" in item["url"]), {})
    dem_registry = next((item for item in results if "registry.opendata.aws" in item["url"]), {})
    dem_tile_index = next((item for item in results if item["name"] == "Copernicus DEM 30 m tile index"), {})
    dem_30m_tiles = [item for item in results if item["name"].startswith("Copernicus GLO-30 tile")]
    dem_90m_tiles = [item for item in results if item["name"].startswith("Copernicus GLO-90 tile")]
    return {
        "schema_version": "1.0.0",
        "record_type": "phase3_prompt9_evidence_gap_review",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_area": "Blantyre City, Malawi",
        "baseline_commit": "83a69c96e394aa1fd1f85d838e518294f5304c2a",
        "evidence_gap_matrix": GAPS,
        "candidate_evaluations": {
            "copernicus_dem_glo30": {
                "provider": "Copernicus / DLR / Airbus; public AWS distribution via Sinergise",
                "product": "Copernicus DEM GLO-30 Public",
                "doi": "10.5270/ESA-c5d3d65",
                "resolution": "1 arc-second, approximately 30 m",
                "coverage": "Global only for tiles released in the public GLO-30 subset; verify Malawi tile presence.",
                "format": "Cloud Optimized GeoTIFF",
                "licence": "Free public use under the Copernicus DEM GLO-30 Public licence; preserve required attribution and conditions.",
                "aws_bucket": "s3://copernicus-dem-30m",
                "blantyre_tile_query": "Four 1x1 degree tiles are needed for the 34.8–35.2 E, 16.0–15.5 S bounding box: S16/E034, S16/E035, S15/E034 and S15/E035.",
                "tile_index_http_status": dem_tile_index.get("http_status"),
                "tile_index_contains_all_four": dem_tile_index.get("contains_blantyre_30m_tiles"),
                "tile_head_checks": [{"name": item["name"], "http_status": item["http_status"], "content_length": item.get("content_length")} for item in dem_30m_tiles],
                "all_four_tile_objects_available": len(dem_30m_tiles) == 4 and all(item["http_status"] == 200 for item in dem_30m_tiles),
                "glo90_tile_head_checks": [{"name": item["name"], "http_status": item["http_status"], "content_length": item.get("content_length")} for item in dem_90m_tiles],
                "known_semantics": "Digital Surface Model including buildings and vegetation, not bare-earth DTM.",
                "probe_status": dem_registry.get("http_status"),
                "accepted": bool(dem_acquisition and dem_acquisition["all_tiles_downloaded_and_validated"]),
                "reason": ("All four Malawi GLO-30 tiles were downloaded and their raster metadata validated." if dem_acquisition and dem_acquisition["all_tiles_downloaded_and_validated"] else "Terrain is a distinct gap; source tiles require download and raster validation."),
            },
            "ecostress_l2t_lste_v003": {
                "provider": "NASA / JPL ECOSTRESS; LP DAAC distribution",
                "product": "ECO_L2T_LSTE Version 3",
                "doi": "10.5067/ECOSTRESS/ECO_L2T_LSTE.003",
                "resolution": "70 m; tiled MGRS COGs",
                "coverage": "Mission latitude range includes Malawi; actual Blantyre granules depend on orbital sampling and cloud/QC.",
                "licence": "NASA government work; catalogue identifies USA.gov government-works terms.",
                "cmr_query_bbox": AOI_BBOX,
                "cmr_http_status": cmr.get("http_status"),
                "cmr_granules_returned": cmr.get("granule_count_returned"),
                "cmr_total_hits": cmr.get("cmr_total_hits_header") or cmr.get("hits"),
                "granule_samples": cmr.get("granule_samples", []),
                "known_semantics": "Instantaneous LST and emissivity; not air temperature or personal exposure. Cloud and quality flags must be applied.",
                "accepted": False,
                "reason": "Catalogue and granule search do not replace AOI pixel-level QA, temporal representativeness and coverage assessment.",
            },
        },
        "overall_decision": {
            "new_sources_accepted": (["Copernicus DEM GLO-30 Public"] if dem_acquisition and dem_acquisition["all_tiles_downloaded_and_validated"] else []),
            "new_source_bytes_acquired": bool(dem_acquisition and dem_acquisition["all_tiles_downloaded_and_validated"]),
            "dem_acquisition": dem_acquisition,
            "terrain_candidate_retained": True,
            "ecostress_candidate_retained": True,
            "existing_sources_replaced": [],
            "citywide_landsat_lst_authorised": False,
            "neighbourhood_air_temperature_or_clinical_risk_authorised": False,
            "next_required_work": [
                "Confirm Copernicus DEM GLO-30 Malawi tile availability; if unavailable, assess GLO-90 and NASADEM/SRTM alternatives before selection.",
                "For ECOSTRESS, inspect all matching granules, download only justified Blantyre tiles, apply QC/cloud/obstruction masks, calculate valid coverage within the city boundary and compare observation times.",
                "Seek official local station metadata and permitted observations before any local meteorological calibration.",
                "Keep age, health, income and household vulnerability claims out of the analysis until suitable public and governed data are available.",
            ],
        },
        "probes": results,
        "limitations": [
            "A catalogue hit is not evidence of valid AOI pixel coverage.",
            "No DEM or ECOSTRESS raster was downloaded in this review.",
            "No terrain derivatives, thermal statistics, station comparison or vulnerability model were produced.",
            "The NASA CMR bounding box is a discovery filter and includes area outside the city polygon; every granule still requires exact AOI intersection and pixel QA.",
            "The Copernicus GLO-30 public collection has incomplete global tile release; global product naming does not guarantee Malawi availability.",
        ],
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--download-dem-dir", type=Path)
    args = parser.parse_args()
    report = build_report(download_dem_dir=args.download_dem_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "record_type": report["record_type"],
        "probes": [{"name": p["name"], "http_status": p["http_status"], "error": p["error"]} for p in report["probes"]],
        "ecostress_granules_returned": report["candidate_evaluations"]["ecostress_l2t_lste_v003"]["cmr_granules_returned"],
        "new_sources_accepted": report["overall_decision"]["new_sources_accepted"],
        "dem_tiles_acquired": report["overall_decision"]["dem_acquisition"]["source_tile_count"] if report["overall_decision"]["dem_acquisition"] else 0,
        "output": str(args.output),
    }, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
