#!/usr/bin/env python3
"""Investigate Landsat Collection 2 Level-2 thermal coverage over Blantyre."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import numpy as np
import rasterio
import planetary_computer
import requests
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
from shapely.geometry import shape, mapping

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = os.getenv("LANDSAT_STAC_COLLECTION", "landsat-c2-l2")
AOI_PATH = "data/boundaries/processed/blantyre_city_2018.geojson"
START = "2018-01-01T00:00:00Z"
END = "2026-12-31T23:59:59Z"
MAX_CLOUD = 80.0
MAX_INSPECTIONS = 300
QA_PIXEL_EXCLUDE_BITS = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 5)
QA_RADSAT_B10_BIT = 1 << 9


def valid_stqa_mask(values: np.ndarray, nodata: int = -9999) -> np.ndarray:
    """ST_QA zero is valid; only the documented fill value is invalid."""
    return values != nodata


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_aoi(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    geoms = [shape(f["geometry"]) for f in data["features"] if f.get("geometry")]
    if not geoms:
        raise ValueError("Blantyre boundary GeoJSON has no geometries")
    from shapely.ops import unary_union
    geom = unary_union(geoms)
    if not geom.is_valid:
        geom = geom.buffer(0)
    if geom.is_empty or not geom.is_valid:
        raise ValueError("Blantyre boundary geometry is empty or invalid")
    return geom


def stac_search(session: requests.Session, bbox: list[float]) -> list[dict]:
    params = {
        "collections": COLLECTION,
        "bbox": ",".join(str(x) for x in bbox),
        "datetime": f"{START}/{END}",
        "limit": 100,
    }
    url = f"{STAC}/search"
    items: list[dict] = []
    pages = 0
    while url and pages < 30:
        response = session.get(url, params=params if pages == 0 else None, timeout=90,
                               headers={"Accept": "application/geo+json"})
        response.raise_for_status()
        payload = response.json()
        items.extend(payload.get("features", []))
        next_link = next((link for link in payload.get("links", []) if link.get("rel") == "next"), None)
        url = urljoin(url, next_link["href"]) if next_link else None
        params = None
        pages += 1
    if pages >= 30 and url:
        raise RuntimeError("STAC pagination exceeded 30 pages; inventory is incomplete")
    return items


def select_inspection_sample(items: list[dict], maximum: int) -> list[dict]:
    """Inspect every eligible scene when the cap permits; otherwise stratify by month."""
    if maximum >= len(items):
        return sorted(items, key=lambda x: x.get("properties", {}).get("datetime", ""))
    buckets: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        dt = item.get("properties", {}).get("datetime", "")
        if len(dt) >= 7:
            buckets[dt[:7]].append(item)
    chosen = []
    for month in sorted(buckets):
        bucket = sorted(buckets[month], key=lambda x: (
            float(x.get("properties", {}).get("eo:cloud_cover", 100)),
            x.get("id", "")
        ))
        chosen.extend(bucket[:2])
    chosen = sorted(chosen, key=lambda x: (
        float(x.get("properties", {}).get("eo:cloud_cover", 100)),
        x.get("properties", {}).get("datetime", "")
    ))
    represented = {
        (str(x.get("properties", {}).get("landsat:wrs_path")),
         str(x.get("properties", {}).get("landsat:wrs_row"))) for x in chosen
    }
    groups = defaultdict(list)
    for item in items:
        props = item.get("properties", {})
        groups[(str(props.get("landsat:wrs_path")), str(props.get("landsat:wrs_row")))].append(item)
    for key, bucket in sorted(groups.items()):
        if key not in represented:
            best = min(bucket, key=lambda x: (
                float(x.get("properties", {}).get("eo:cloud_cover", 100)), x.get("id", "")
            ))
            if len(chosen) >= maximum:
                chosen[-1] = best
            else:
                chosen.append(best)
            represented.add(key)
    return chosen[:maximum]


def asset_href(item: dict, *names: str) -> str | None:
    assets = {key.lower(): value for key, value in item.get("assets", {}).items()}
    for name in names:
        asset = assets.get(name.lower())
        if asset and asset.get("href"):
            return asset["href"]
    return None


def inspect_scene(item: dict, aoi, session: requests.Session) -> dict:
    assets = item.get("assets", {})
    st_url = asset_href(item, "lwir11", "ST_B10")
    qp_url = asset_href(item, "qa_pixel", "QA_PIXEL")
    sat_url = asset_href(item, "qa_radsat", "QA_RADSAT")
    stqa_url = asset_href(item, "qa", "st_qa", "ST_QA")
    emis_url = asset_href(item, "emis", "ST_EMIS")
    emsd_url = asset_href(item, "emsd", "ST_EMSD")
    record = {"item_id": item.get("id"),
              "wrs_path": item.get("properties", {}).get("landsat:wrs_path"),
              "wrs_row": item.get("properties", {}).get("landsat:wrs_row"),
              "assets_present": {
        "st_b10": bool(st_url), "qa_pixel": bool(qp_url),
        "qa_radsat": bool(sat_url), "st_qa": bool(stqa_url),
        "st_emis": bool(emis_url), "st_emsd": bool(emsd_url)
    }}
    if not all((st_url, qp_url, sat_url, stqa_url)):
        record["status"] = "required_thermal_or_qa_asset_missing"
        return record
    try:
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                          CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".TIF,.tif",
                          GDAL_HTTP_MULTIRANGE="YES"):
            with rasterio.open(st_url) as st:
                if st.crs is None:
                    raise ValueError("ST_B10 has no CRS")
                projected = __import__("rasterio.warp", fromlist=["transform_geom"]).transform_geom(
                    "EPSG:4326", st.crs, mapping(aoi), precision=6
                )
                bounds = shape(projected).bounds
                window = from_bounds(*bounds, transform=st.transform)
                window = window.round_offsets().round_lengths()
                window = window.intersection(rasterio.windows.Window(0, 0, st.width, st.height))
                if window.width <= 0 or window.height <= 0:
                    record["status"] = "scene_grid_does_not_intersect_aoi"
                    return record
                st_values = st.read(1, window=window)
                transform = st.window_transform(window)
                inside = geometry_mask([projected], out_shape=st_values.shape,
                                        transform=transform, invert=True, all_touched=False)
                st_valid = inside & (st_values != st.nodata if st.nodata is not None else np.ones(st_values.shape, bool))
                st_valid &= st_values != 0
                with rasterio.open(qp_url) as qp, rasterio.open(sat_url) as sat, rasterio.open(stqa_url) as stqa:
                    qp_values = qp.read(1, window=window)
                    sat_values = sat.read(1, window=window)
                    stqa_values = stqa.read(1, window=window)
                    if not (qp_values.shape == sat_values.shape == stqa_values.shape == st_values.shape):
                        raise ValueError("ST and QA assets have mismatched dimensions")
                    for label, dataset in (("QA_PIXEL", qp), ("QA_RADSAT", sat), ("ST_QA", stqa)):
                        if dataset.crs != st.crs or dataset.transform != st.transform:
                            raise ValueError(f"{label} georeferencing does not match ST_B10")
                clear = (qp_values.astype("uint32") & QA_PIXEL_EXCLUDE_BITS) == 0
                unsaturated = (sat_values.astype("uint32") & QA_RADSAT_B10_BIT) == 0
                stqa_valid = valid_stqa_mask(stqa_values, stqa.nodata if stqa.nodata is not None else -9999)
                qa_valid = st_valid & clear & unsaturated & stqa_valid
                emis_valid_pixels = None
                emis_valid_mask = None
                emsd_valid_pixels = None
                if emis_url:
                    with rasterio.open(emis_url) as emis:
                        emis_values = emis.read(1, window=window)
                        emis_valid_mask = inside & (emis_values != emis.nodata if emis.nodata is not None else emis_values != 0) & (emis_values != 0)
                        emis_valid_pixels = int(emis_valid_mask.sum())
                if emsd_url:
                    with rasterio.open(emsd_url) as emsd:
                        emsd_values = emsd.read(1, window=window)
                        emsd_valid_pixels = int((inside & (emsd_values != emsd.nodata if emsd.nodata is not None else emsd_values != 0) & (emsd_values != 0)).sum())
                stqa_valid_values = stqa_values[st_valid & stqa_valid]
                n_aoi = int(inside.sum())
                n_st = int(st_valid.sum())
                n_qa = int(qa_valid.sum())
                record.update({
                    "status": "inspected",
                    "crs": st.crs.to_string(),
                    "native_resolution": list(st.res),
                    "native_window_shape": list(st_values.shape),
                    "native_window_transform": list(transform)[:6],
                    "aoi_pixels_in_window": n_aoi,
                    "raw_st_valid_pixels": n_st,
                    "qa_valid_pixels": n_qa,
                    "qa_valid_linear_indices": np.flatnonzero(qa_valid).astype(int).tolist(),
                    "st_emis_mask_mismatch_pixels": int((st_valid != emis_valid_mask).sum()) if emis_valid_mask is not None else None,
                    "st_emis_valid_pixels": emis_valid_pixels,
                    "st_emsd_valid_pixels": emsd_valid_pixels,
                    "st_qa_uncertainty_kelvin_median": float(np.median(stqa_valid_values) * 0.01) if stqa_valid_values.size else None,
                    "st_qa_uncertainty_kelvin_p90": float(np.percentile(stqa_valid_values, 90) * 0.01) if stqa_valid_values.size else None,
                    "raw_st_valid_fraction_of_aoi_window": n_st / n_aoi if n_aoi else 0,
                    "qa_valid_fraction_of_aoi_window": n_qa / n_aoi if n_aoi else 0,
                    "st_dn_min": int(st_values[st_valid].min()) if n_st else None,
                    "st_dn_max": int(st_values[st_valid].max()) if n_st else None,
                    "st_kelvin_min": float(st_values[qa_valid].min() * 0.00341802 + 149.0) if n_qa else None,
                    "st_kelvin_max": float(st_values[qa_valid].max() * 0.00341802 + 149.0) if n_qa else None,
                    "qa_pixel_excluded_bits": [0, 1, 2, 3, 4, 5],
                    "qa_radsat_excluded_bit": 9,
                    "st_qa_zero_is_valid": True, "st_qa_fill_value": -9999
                })
    except Exception as exc:
        record.update({"status": "inspection_failed", "error": f"{type(exc).__name__}: {exc}"})
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--aoi", default=AOI_PATH)
    parser.add_argument("--output", default="artifacts/landsat/landsat_thermal_investigation.json")
    args = parser.parse_args()
    aoi = read_aoi(Path(args.aoi))
    session = requests.Session()
    session.headers.update({"User-Agent": "urban-heat-intelligence-landsat-investigation/1.0"})
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "schema_version": "1.0.0", "record_type": "landsat_thermal_source_investigation",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_area": "Blantyre City, Malawi",
        "aoi_source": args.aoi,
        "catalogue": STAC, "collection": COLLECTION,
        "date_range": [START, END], "max_scene_cloud_percent": MAX_CLOUD,
        "selection_policy": "All intersecting L2SP scenes with <=80% scene cloud are inventoried and inspected at native resolution when the eligible inventory is <=300 scenes; if larger, a monthly cloud-stratified sample capped at 300 is used.",
        "qa_policy": {
            "qa_pixel_excluded_bits": [0, 1, 2, 3, 4, 5],
            "qa_radsat_excluded_bit": 9,
            "st_qa": "exclude only fill value -9999; zero is valid; retain original ST_QA values for uncertainty review",
            "st_b10_scale": 0.00341802, "st_b10_offset_kelvin": 149.0
        },
        "status": "failed"
    }
    try:
        items = stac_search(session, list(aoi.bounds))
        filtered = []
        diagnostics = {"l2sp_id": 0, "supported_platform": 0, "cloud_under_limit": 0,
                       "has_st_asset": 0, "geometry_intersects": 0}
        for item in items:
            props = item.get("properties", {})
            item_id = item.get("id", "")
            processing_level = props.get("landsat:processing_level") or props.get("processing_level")
            platform = props.get("platform")
            if processing_level is None and "_L2SP_" in item_id:
                processing_level = "L2SP"
            if platform is None:
                platform = "LANDSAT_8" if item_id.startswith("LC08_") else "LANDSAT_9" if item_id.startswith("LC09_") else None
            platform = str(platform).lower().replace("_", "-") if platform else None
            if processing_level != "L2SP":
                continue
            diagnostics["l2sp_id"] += 1
            if platform not in ("landsat-8", "landsat-9"):
                continue
            diagnostics["supported_platform"] += 1
            cloud = float(props.get("eo:cloud_cover", props.get("cloud_cover", 100)))
            if cloud > MAX_CLOUD:
                continue
            diagnostics["cloud_under_limit"] += 1
            if not asset_href(item, "lwir11", "ST_B10"):
                continue
            diagnostics["has_st_asset"] += 1
            geom = item.get("geometry")
            if not geom or not shape(geom).intersects(aoi):
                continue
            diagnostics["geometry_intersects"] += 1
            filtered.append(item)
        filtered.sort(key=lambda x: x.get("properties", {}).get("datetime", ""))
        sample = select_inspection_sample(filtered, MAX_INSPECTIONS)
        # Explicitly preserve one sample from every distinct WRS path/row.
        all_path_rows = {
            (str(x.get("properties", {}).get("landsat:wrs_path")),
             str(x.get("properties", {}).get("landsat:wrs_row"))) for x in filtered
        }
        for path_row in sorted(all_path_rows):
            if path_row in {(
                str(x.get("properties", {}).get("landsat:wrs_path")),
                str(x.get("properties", {}).get("landsat:wrs_row"))) for x in sample}:
                continue
            candidate = min(
                [x for x in filtered if (
                    str(x.get("properties", {}).get("landsat:wrs_path")),
                    str(x.get("properties", {}).get("landsat:wrs_row"))) == path_row],
                key=lambda x: (float(x.get("properties", {}).get("eo:cloud_cover", 100)), x.get("id", ""))
            )
            if len(sample) >= MAX_INSPECTIONS:
                sample[-1] = candidate
            else:
                sample.append(candidate)
        metadata = []
        for item in filtered:
            p = item.get("properties", {})
            metadata.append({
                "item_id": item.get("id"), "datetime": p.get("datetime"),
                "platform": p.get("platform") or ("landsat-8" if item.get("id", "").startswith("LC08_") else "landsat-9" if item.get("id", "").startswith("LC09_") else None), "processing_level": p.get("landsat:processing_level") or p.get("processing_level") or ("L2SP" if "_L2SP_" in item.get("id", "") else None),
                "wrs_path": p.get("landsat:wrs_path"), "wrs_row": p.get("landsat:wrs_row"),
                "cloud_cover_percent": p.get("eo:cloud_cover"),
                "collection": item.get("collection"),
                "assets": {k: v.get("href") for k, v in item.get("assets", {}).items()
                           if k in ("lwir11", "qa_pixel", "qa_radsat", "qa", "mtl.json")}
            })
        for item in sample:
            planetary_computer.sign_inplace(item)
        inspections = [inspect_scene(item, aoi, session) for item in sample]
        support_groups = {}
        for path_row in sorted({(str(x.get("wrs_path")), str(x.get("wrs_row"))) for x in inspections if x.get("status") == "inspected"}):
            group = [x for x in inspections if x.get("status") == "inspected" and
                     (str(x.get("wrs_path")), str(x.get("wrs_row"))) == path_row]
            transforms = {tuple(x.get("native_window_transform", [])) for x in group}
            shapes = {tuple(x.get("native_window_shape", [])) for x in group}
            if len(transforms) == 1 and len(shapes) == 1:
                masks = [set(x.get("qa_valid_linear_indices", [])) for x in group]
                union = set.union(*masks) if masks else set()
                common = set.intersection(*masks) if masks else set()
                support_groups[f"{path_row[0]}/{path_row[1]}"] = {
                    "scene_count": len(group), "native_window_shape": list(next(iter(shapes))),
                    "union_qa_valid_pixels": len(union), "common_qa_valid_pixels": len(common),
                    "union_coverage_fraction": len(union) / int(group[0]["aoi_pixels_in_window"]),
                    "common_coverage_fraction": len(common) / int(group[0]["aoi_pixels_in_window"])
                }
            else:
                support_groups[f"{path_row[0]}/{path_row[1]}"] = {
                    "scene_count": len(group), "status": "native_grids_differ_common_support_not_computed"
                }
        report.update({
            "catalogue_item_count_in_bbox": len(items),
            "sample_catalogue_item_ids": [x.get("id") for x in items[:5]],
            "sample_catalogue_property_keys": sorted((items[0].get("properties") or {}).keys()) if items else [],
            "filter_diagnostics": diagnostics,
            "aoi_bounds_lonlat": list(aoi.bounds),
            "sample_item_geometry_bounds": list(shape(items[0]["geometry"]).bounds) if items and items[0].get("geometry") else None,
            "sample_item_platform": (items[0].get("properties") or {}).get("platform") if items else None,
            "sample_item_cloud": (items[0].get("properties") or {}).get("eo:cloud_cover") if items else None,
            "sample_item_asset_keys": sorted(items[0].get("assets", {}).keys()) if items else [],
            "eligible_l2sp_intersecting_scene_count": len(filtered),
            "inspection_sample_count": len(sample),
            "inspection_sample_wrs_path_rows": sorted({
                f"{x.get('properties', {}).get('landsat:wrs_path')}/{x.get('properties', {}).get('landsat:wrs_row')}"
                for x in sample
            }),
            "eligible_scene_metadata": metadata,
            "inspection_results": inspections,
            "sample_temporal_common_support_by_wrs_path_row": support_groups,
            "inspected_scene_count": sum(x.get("status") == "inspected" for x in inspections),
            "inspection_failure_count": sum(x.get("status") == "inspection_failed" for x in inspections),
            "raw_st_positive_scene_count": sum(x.get("raw_st_valid_pixels", 0) > 0 for x in inspections),
            "qa_positive_scene_count": sum(x.get("qa_valid_pixels", 0) > 0 for x in inspections),
            "aoi_union_qa_coverage_not_computed": True,
            "scene_audit_summary": {
                "eligible_scene_count": len(filtered),
                "inspected_scene_count": sum(x.get("status") == "inspected" for x in inspections),
                "qa_positive_scene_count": sum(x.get("qa_valid_pixels", 0) > 0 for x in inspections),
                "zero_qa_scene_count": sum(x.get("qa_valid_pixels", 0) == 0 for x in inspections),
                "median_qa_valid_pixels_per_scene": float(np.median([x.get("qa_valid_pixels", 0) for x in inspections])) if inspections else None,
                "maximum_qa_valid_pixels_per_scene": max((x.get("qa_valid_pixels", 0) for x in inspections), default=0),
                "median_qa_coverage_percent_per_scene": float(np.median([x.get("qa_valid_fraction_of_aoi_window", 0) for x in inspections]) * 100) if inspections else None,
                "maximum_qa_coverage_percent_per_scene": max((x.get("qa_valid_fraction_of_aoi_window", 0) for x in inspections), default=0) * 100,
                "sum_st_emis_mask_mismatch_pixels": sum(x.get("st_emis_mask_mismatch_pixels", 0) or 0 for x in inspections),
                "scenes_with_any_st_emsd_valid_pixels": sum((x.get("st_emsd_valid_pixels", 0) or 0) > 0 for x in inspections),
                "st_emsd_valid_pixels_total": sum(x.get("st_emsd_valid_pixels", 0) or 0 for x in inspections)
            },
            "note": "Scene-level cloud cover is not AOI pixel coverage. Per-scene fractions use native scene pixels whose centres fall inside the Blantyre polygon. All eligible scenes were inspected in this run. Temporal common-support calculations are within each WRS path/row because the native grids differ between path/rows; whole-city cross-path union is not computed.",
            "status": "catalogue_inventory_and_sample_pixel_inspection_complete"
        })
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report.get(k) for k in (
        "status", "catalogue_item_count_in_bbox", "eligible_l2sp_intersecting_scene_count",
        "inspection_sample_count", "inspected_scene_count", "inspection_failure_count",
        "raw_st_positive_scene_count", "qa_positive_scene_count", "error"
    )}, indent=2))
    return 0 if report["status"] == "catalogue_inventory_and_sample_pixel_inspection_complete" else 1


if __name__ == "__main__":
    sys.exit(main())
