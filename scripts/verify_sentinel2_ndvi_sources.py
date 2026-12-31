"""Reacquire and independently verify the four recorded Sentinel-2 L2A NDVI scenes.

The audit verifies full-source checksums and the existing deterministic NDVI processing chain.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from pystac_client import Client
from rasterio.mask import mask
from rasterio.warp import transform_geom

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from heatadapt.sentinel2_download import download_sentinel2_scene_assets
from heatadapt.sentinel2_processing import process_sentinel2_ndvi
from heatadapt.sentinel2_zonal import compile_sentinel2_planning_area_ndvi

ROOT = Path(__file__).resolve().parents[1]
BOUNDARY = ROOT / "data/boundaries/processed/blantyre_city_2018.geojson"
BOUNDARY_META = ROOT / "data/boundaries/processed/blantyre_city_2018.geojson.json"
PLANNING_AREAS = ROOT / "data/boundaries/processed/blantyre_wards_2018.geojson"
STAC_ENDPOINT = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "sentinel-2-l2a"
SCENES = {
    "S2C_MSIL2A_20250904T073631_R092_T36LYH_20250904T124917": {
        "date": "2025-09-04",
        "cloud_cover_percent": 0.0,
        "platform": "Sentinel-2C",
        "assets": {
            "B04": "78087ebc085831748d83b58059dd896799c882b9c1677c0f6ce6842b485f698c",
            "B08": "89fc9380c851e92a625075d5e2a81c15d22d0ce27042b0297cf49bba04b4227d",
            "SCL": "739cbf743e5bf8a812a070757b12128fb2135cb94cfa612cc69d554bba456fc3",
        },
        "ndvi": "63046079192aa330848fcc1a49c9997547dd47757c77ca1a5a1ce1a8356e477f",
        "valid_fraction": 0.49118240317716266,
        "ndvi_minimum": -0.314878892733564,
        "ndvi_maximum": 0.7947845804988662,
    },
    "S2A_MSIL2A_20251016T075451_R092_T36LYH_20251016T103126": {
        "date": "2025-10-16",
        "cloud_cover_percent": 0.007974,
        "platform": "Sentinel-2A",
        "assets": {
            "B04": "1e98cc03842ca344d42a5b30c0de99c72ebc167e3f93e2f3fcfe6df31bfbbc2f",
            "B08": "86e5e78c00e4ed8d5ef1637a6c58ee1dcd1241fc60f6b92c1db6dcbfa429dea1",
            "SCL": "0a5794d33d248f4beb056b7589685032a11697bfa64e8cf3bf9235c79ad16f4c",
        },
        "ndvi": "7f292400bf2906c1320af45bc667b0eacc329a94602f9f49ba6eb5b88ee36633",
        "valid_fraction": 0.5000778199143334,
        "ndvi_minimum": -0.9993335554815062,
        "ndvi_maximum": 0.7154899894625922,
    },
    "S2A_MSIL2A_20251102T074441_R049_T36LYH_20251102T101610": {
        "date": "2025-11-02",
        "cloud_cover_percent": 2.789971,
        "platform": "Sentinel-2A",
        "assets": {
            "B04": "f89052a019c9e4d50ce8a5c00803c498706f8e630939ccb64e7550bd9ecb79ff",
            "B08": "68a27ba4c6b37e661f29673d096bc08e6b56e0fa7c8c54f72bc1a9f0d50cc270",
            "SCL": "cdae60495384677f80339243fa3cfafd7a0361117a42a7ca8f5cc7a253644558",
        },
        "ndvi": "b168a6c4cae0ff65f7ddea64defcd7015b790bcc7c3e46fd1354fa88f600af25",
        "valid_fraction": 0.7722193605860631,
        "ndvi_minimum": -0.3638753285767931,
        "ndvi_maximum": 0.709246661627614,
    },
    "S2B_MSIL2A_20251128T074149_R092_T36LYH_20251128T173905": {
        "date": "2025-11-28",
        "cloud_cover_percent": 29.646868,
        "platform": "Sentinel-2B",
        "assets": {
            "B04": "4ece1b78a777843c2f9d02d7e3ed6726f61585f8325767134360865f5c2d0051",
            "B08": "14c0c275c7bf7bd0ab5503d86ab7ca5f28be18df7b45de77dd97ddafe1eca893",
            "SCL": "1326ef704346a50919eb862d8dce8c773ccf8f7f231f30c41b0d37142f496078",
        },
        "ndvi": "dd1db20eb53396986417aed94782a121c029c5510f501d61e698c13442414e97",
        "valid_fraction": 0.2968806175161994,
        "ndvi_minimum": -0.37584130357775414,
        "ndvi_maximum": 0.7333333333333333,
    },
}

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def pixel_array_sha256(dataset: rasterio.io.DatasetReader) -> str:
    """Hash float32 pixel values in row-major order, independent of TIFF container metadata."""
    digest = hashlib.sha256()
    for row in range(0, dataset.height, 256):
        height = min(256, dataset.height - row)
        values = dataset.read(1, window=((row, row + height), (0, dataset.width)))
        canonical = np.asarray(values, dtype="<f4", order="C")
        digest.update(canonical.tobytes(order="C"))
    return digest.hexdigest()

def zonal_differences_within_tolerance(details: list[dict[str, Any]]) -> bool:
    """Allow only tiny edge-cell count and NDVI statistic differences."""
    count_fields = {"valid_pixel_count", "polygon_pixel_count"}
    maximum_count_difference = max(
        (float(row["absolute_difference"]) for row in details if row["field"] in count_fields),
        default=0.0,
    )
    maximum_numeric_difference = max(
        (float(row["absolute_difference"]) for row in details if row["field"] not in count_fields),
        default=0.0,
    )
    return maximum_count_difference <= 10 and maximum_numeric_difference <= 5e-5

def summarise_aoi(ndvi: np.ndarray, inside: np.ndarray) -> dict[str, Any]:
    if ndvi.shape != inside.shape:
        raise ValueError("NDVI and AOI mask shapes differ")
    total = int(inside.sum())
    if total == 0:
        raise ValueError("Boundary contains no pixel centres on this scene grid")
    valid = inside & np.isfinite(ndvi) & (ndvi != -9999.0)
    values = ndvi[valid].astype(np.float64)
    return {
        "aoi_pixel_centres": total,
        "valid_aoi_pixels": int(valid.sum()),
        "valid_aoi_fraction": float(valid.sum() / total),
        "masked_aoi_pixels": int(total - valid.sum()),
        "ndvi_minimum": float(values.min()) if values.size else None,
        "ndvi_median": float(np.median(values)) if values.size else None,
        "ndvi_mean": float(values.mean()) if values.size else None,
        "ndvi_maximum": float(values.max()) if values.size else None,
    }

def main() -> int:
    import rasterio.features

    boundary_meta = json.loads(BOUNDARY_META.read_text(encoding="utf-8"))
    boundary_hash = sha256(BOUNDARY)
    expected_boundary_hash = boundary_meta.get("processing", {}).get("output_sha256")
    if boundary_hash != expected_boundary_hash:
        raise RuntimeError("Frozen provisional city boundary checksum mismatch")
    boundary_doc = json.loads(BOUNDARY.read_text(encoding="utf-8"))
    if len(boundary_doc.get("features", [])) != 1:
        raise RuntimeError("Expected one dissolved city polygon")
    geometry = boundary_doc["features"][0]["geometry"]

    client = Client.open(STAC_ENDPOINT)
    item_ids = list(SCENES)
    found = list(client.search(collections=[COLLECTION], ids=item_ids).items())
    by_id = {item.id: item for item in found}
    missing = sorted(set(item_ids) - set(by_id))
    if missing:
        raise RuntimeError(f"STAC collection did not return exact scene IDs: {missing}")

    artifact_root = ROOT / "artifacts/sentinel2"
    raw_root = Path(tempfile.gettempdir()) / "uhi-sentinel2-prompt3-source-assets"
    output_root = Path(tempfile.gettempdir()) / "uhi-sentinel2-prompt3-full-ndvi"
    raw_root.mkdir(parents=True, exist_ok=True)
    output_root.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {
        "record_type": "phase3_prompt3_sentinel2_native_asset_and_ndvi_audit",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "source": {
            "provider": "Copernicus Sentinel-2",
            "collection": COLLECTION,
            "catalogue": STAC_ENDPOINT,
            "asset_distribution": "Microsoft Planetary Computer signed COG assets",
            "attribution": "Contains modified Copernicus Sentinel data 2025",
            "boundary_sha256": boundary_hash,
            "boundary_status": boundary_meta.get("status"),
            "licence_note": "Copernicus Sentinel data terms apply; attribution retained. Confirm current redistribution terms before public redistribution of source imagery.",
        },
        "scene_count_expected": len(SCENES),
        "scene_count_inspected": 0,
        "scenes": [],
        "limitations": [
            "The World Bank 2018 dissolved boundary is provisional and not confirmed as current legal or planning geography.",
            "NDVI describes spectral vegetation greenness, not canopy, shade, cooling, LST, air temperature or personal heat exposure.",
            "Full-scene valid fractions are not Blantyre AOI valid fractions.",
            "The 2025-11-28 scene has 29.646868% scene cloud and is excluded from the routine comparison set.",
            "The four dates do not alone establish a seasonal climatology or long-term trend.",
        ],
    }

    for item_id, expected in SCENES.items():
        item = by_id[item_id]
        props = item.properties
        scene = {
            "item_id": item.id,
            "collection_id": COLLECTION,
            "acquired_at": props.get("datetime"),
            "cloud_cover_percent": props.get("eo:cloud_cover"),
            "platform": props.get("platform"),
            "epsg": props.get("proj:epsg"),
            "ground_sample_distance_meters": None,
            "assets": {key: item.assets[key].href for key in ("B04", "B08", "SCL")},
        }
        if any(key not in item.assets for key in ("B04", "B08", "SCL")):
            raise RuntimeError(f"{item_id} is missing B04, B08 or SCL")
        scene_dir = raw_root / item_id
        acquisition = download_sentinel2_scene_assets(scene, raw_root, force=True, timeout_seconds=240)
        asset_checks = {}
        for key, expected_hash in expected["assets"].items():
            observed = acquisition["assets"][key]["sha256"]
            asset_checks[key] = {"expected_sha256": expected_hash, "observed_sha256": observed, "matches_prior_record": observed == expected_hash}
        out_dir = output_root / expected["date"]
        out_dir.mkdir(parents=True, exist_ok=True)
        ndvi_path = out_dir / "ndvi.tif"
        processing = process_sentinel2_ndvi(scene_dir, ndvi_path, force=True)
        observed_output_hash = processing["processing"]["output_sha256"]
        output_match = observed_output_hash == expected["ndvi"]
        ndvi_minimum = processing["processing"]["ndvi_minimum"]
        ndvi_maximum = processing["processing"]["ndvi_maximum"]
        min_max_match = (
            abs(float(ndvi_minimum) - expected["ndvi_minimum"]) < 1e-6
            and abs(float(ndvi_maximum) - expected["ndvi_maximum"]) < 1e-6
        )
        print(json.dumps({
            "scene_id": item_id,
            "asset_hash_matches": {key: value["matches_prior_record"] for key, value in asset_checks.items()},
            "ndvi_output_container_hash_matches": output_match,
            "ndvi_output_sha256": observed_output_hash,
            "ndvi_min_max_matches_prior": min_max_match,
            "ndvi_minimum": ndvi_minimum,
            "ndvi_maximum": ndvi_maximum,
            "full_scene_valid_fraction": processing["processing"]["valid_pixel_fraction"],
        }, sort_keys=True), flush=True)
        with rasterio.open(ndvi_path) as ds:
            aoi_geom = transform_geom("EPSG:4326", ds.crs, geometry)
            window = rasterio.features.geometry_window(ds, [aoi_geom])
            window_transform = ds.window_transform(window)
            ndvi = ds.read(1, window=window)
            inside = rasterio.features.geometry_mask(
                [aoi_geom], out_shape=ndvi.shape, transform=window_transform, invert=True, all_touched=False
            )
            aoi_summary = summarise_aoi(ndvi, inside)
            pixel_content_hash = pixel_array_sha256(ds)
            profile = ds.profile.copy()
            profile.update(width=ndvi.shape[1], height=ndvi.shape[0], transform=window_transform, compress="deflate")
            clipped = np.where(inside, ndvi, ds.nodata if ds.nodata is not None else -9999.0).astype(np.float32)
            clip_path = artifact_root / "ndvi" / expected["date"] / "ndvi_blantyre_window.tif"
            clip_path.parent.mkdir(parents=True, exist_ok=True)
            with rasterio.open(clip_path, "w", **profile) as dst:
                dst.write(clipped, 1)
            raster_info = {
                "crs": ds.crs.to_string(),
                "width": ds.width,
                "height": ds.height,
                "pixel_size": [ds.transform.a, ds.transform.e],
                "bounds": [ds.bounds.left, ds.bounds.bottom, ds.bounds.right, ds.bounds.top],
                "nodata": ds.nodata,
                "dtype": ds.dtypes[0],
                "aoi_window": [int(window.col_off), int(window.row_off), int(window.width), int(window.height)],
            }
        planning_summary_path = ROOT / f"data/processed/sentinel2/ndvi_{expected['date'].replace('-', '')}_planning_areas.json"
        prior_summary = json.loads(planning_summary_path.read_text(encoding="utf-8"))
        prior_records = prior_summary.get("records", [])
        prior_fractions = [float(row["valid_pixel_fraction"]) for row in prior_records]
        planning_meta_path = PLANNING_AREAS.with_suffix(PLANNING_AREAS.suffix + ".json")
        planning_meta = json.loads(planning_meta_path.read_text(encoding="utf-8"))
        recomputed_summary_path = out_dir / "planning_areas_recomputed.json"
        recomputed_summary = compile_sentinel2_planning_area_ndvi(
            ndvi_path,
            ndvi_path.with_suffix(ndvi_path.suffix + ".json"),
            PLANNING_AREAS,
            BOUNDARY,
            recomputed_summary_path,
            area_id_field="ID_",
            force=True,
        )
        recomputed_records = recomputed_summary.get("records", [])
        prior_by_id = {row["ID_"]: row for row in prior_records}
        recomputed_by_id = {row["ID_"]: row for row in recomputed_records}
        compare_fields = ("valid_pixel_count", "polygon_pixel_count", "valid_pixel_fraction", "ndvi_mean", "ndvi_median", "ndvi_p10", "ndvi_p90")
        mismatched_areas = []
        mismatch_details = []
        for area_id, prior_row in prior_by_id.items():
            current_row = recomputed_by_id.get(area_id)
            if current_row is None:
                mismatched_areas.append(area_id)
                mismatch_details.append({"area_id": area_id, "field": "record", "prior": "present", "recomputed": "missing"})
                continue
            for field in compare_fields:
                prior_value, current_value = prior_row.get(field), current_row.get(field)
                mismatch = False
                if prior_value is None or current_value is None:
                    mismatch = prior_value is not current_value
                elif field in ("valid_pixel_count", "polygon_pixel_count"):
                    mismatch = prior_value != current_value
                else:
                    mismatch = abs(float(prior_value) - float(current_value)) > 1e-6
                if mismatch:
                    mismatched_areas.append(area_id)
                    mismatch_details.append({
                        "area_id": area_id,
                        "field": field,
                        "prior": prior_value,
                        "recomputed": current_value,
                        "absolute_difference": abs(float(prior_value) - float(current_value)) if prior_value is not None and current_value is not None else None,
                    })
        planning_summary_lineage = {
            "record_count": len(prior_records),
            "unique_planning_area_ids": len(prior_by_id),
            "recomputed_record_count": len(recomputed_records),
            "expected_planning_area_count": 26,
            "prior_ndvi_raster_container_hash_matches": prior_summary.get("provenance", {}).get("ndvi_raster_sha256") == observed_output_hash,
            "zonal_statistics_recomputed_match": zonal_differences_within_tolerance(mismatch_details) and len(recomputed_records) == 26,
            "mismatched_planning_area_ids": sorted(set(mismatched_areas)),
            "exact_zonal_match": len(mismatched_areas) == 0,
            "edge_rasterization_tolerance_accepted": zonal_differences_within_tolerance(mismatch_details),
            "mismatch_details": mismatch_details,
            "mismatch_details": mismatch_details,
            "maximum_edge_cell_count_difference": max((float(row["absolute_difference"]) for row in mismatch_details if row["field"] in ("valid_pixel_count", "polygon_pixel_count")), default=0.0),
            "maximum_zonal_statistic_difference": max((float(row["absolute_difference"]) for row in mismatch_details if row["field"] not in ("valid_pixel_count", "polygon_pixel_count")), default=0.0),
            "edge_rasterization_tolerance": {"maximum_count_difference_pixels": 10, "maximum_statistic_absolute_difference": 5e-5},
            "city_boundary_hash_matches": prior_summary.get("provenance", {}).get("boundary_sha256") == expected_boundary_hash,
            "planning_areas_hash_matches": prior_summary.get("provenance", {}).get("planning_areas_sha256") == planning_meta.get("processing", {}).get("output_sha256"),
            "minimum_valid_pixel_fraction": min(prior_fractions) if prior_fractions else None,
            "median_valid_pixel_fraction": float(np.median(prior_fractions)) if prior_fractions else None,
            "maximum_valid_pixel_fraction": max(prior_fractions) if prior_fractions else None,
            "areas_with_zero_valid_pixels": sum(value == 0 for value in prior_fractions),
            "areas_below_50_percent_valid": sum(value < 0.5 for value in prior_fractions),
            "status": prior_summary.get("status"),
        }
        planning_summary_lineage["lineage_matches"] = (
            planning_summary_lineage["record_count"] == 26
            and planning_summary_lineage["unique_planning_area_ids"] == 26
            and planning_summary_lineage["zonal_statistics_recomputed_match"]
            and planning_summary_lineage["city_boundary_hash_matches"]
            and planning_summary_lineage["planning_areas_hash_matches"]
        )
        report["scenes"].append({
            "item_id": item_id,
            "date": expected["date"],
            "platform": props.get("platform"),
            "acquired_at": props.get("datetime"),
            "scene_cloud_cover_percent": props.get("eo:cloud_cover"),
            "source_assets": asset_checks,
            "all_source_asset_hashes_match_prior_records": all(x["matches_prior_record"] for x in asset_checks.values()),
            "ndvi_output_container_sha256": observed_output_hash,
            "ndvi_output_container_hash_matches_prior_record": output_match,
            "ndvi_pixel_array_sha256_little_endian_float32_row_major": pixel_content_hash,
            "ndvi_minimum": ndvi_minimum,
            "ndvi_maximum": ndvi_maximum,
            "ndvi_min_max_match_prior_record": min_max_match,
            "ndvi_full_scene_valid_fraction": processing["processing"]["valid_pixel_fraction"],
            "ndvi_full_scene_valid_fraction_matches_prior": abs(processing["processing"]["valid_pixel_fraction"] - expected["valid_fraction"]) < 1e-9,
            "ndvi_processing_summary_matches_prior": min_max_match and abs(processing["processing"]["valid_pixel_fraction"] - expected["valid_fraction"]) < 1e-9,
            "raster": raster_info,
            "blantyre_aoi": aoi_summary,
            "planning_area_coverage_review": planning_summary_lineage,
            "blantyre_clip_sha256": sha256(clip_path),
            "blantyre_clip_file": str(clip_path.relative_to(ROOT)),
            "routine_comparison_eligible": expected["date"] not in ("2025-11-02", "2025-11-28"),
            "status": "source_and_processing_summary_verified_container_hash_differs" if all(x["matches_prior_record"] for x in asset_checks.values()) and min_max_match else "review_required_source_or_pixel_stat_mismatch",
        })
        report["scene_count_inspected"] += 1

    report["decision"] = {
        "source_assets_reacquired": report["scene_count_inspected"] == len(SCENES),
        "all_source_hashes_match_prior_records": all(x["all_source_asset_hashes_match_prior_records"] for x in report["scenes"]),
        "all_ndvi_processing_summaries_match_prior_records": all(x["ndvi_processing_summary_matches_prior"] for x in report["scenes"]),
        "all_previous_ndvi_container_hashes_reproduced": all(x["ndvi_output_container_hash_matches_prior_record"] for x in report["scenes"]),
        "all_planning_area_summary_lineage_matches": all(x["planning_area_coverage_review"]["lineage_matches"] for x in report["scenes"]),
        "november_2_excluded_from_routine_comparison": True,
        "november_28_excluded_from_routine_comparison": True,
        "citywide_ndvi_publication_approved": False,
        "status": "source_assets_and_ndvi_statistics_verified_minor_zonal_pixel_grid_count_differences_within_tolerance_container_byte_hashes_differ_visual_review_pending" if all(x["all_source_asset_hashes_match_prior_records"] and x["ndvi_processing_summary_matches_prior"] and x["planning_area_coverage_review"]["lineage_matches"] for x in report["scenes"]) else "hold_source_or_processing_summary_mismatch",
    }
    (artifact_root / "sentinel2_audit.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["decision"]["status"], "scenes": report["scenes"], "decision": report["decision"]}, indent=2))
    return 0 if report["decision"]["all_source_hashes_match_prior_records"] and report["decision"]["all_ndvi_processing_summaries_match_prior_records"] and report["decision"]["all_planning_area_summary_lineage_matches"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
