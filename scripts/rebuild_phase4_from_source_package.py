#!/usr/bin/env python3
"""Rebuild available Phase 4 products from the verified Blantyre source package."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from scripts.build_phase4_prompt6_vegetation_products import build_products as build_ndvi
from scripts.build_phase4_prompt7_population_products import build_population_products
from scripts.build_phase4_prompt8_landcover_osm_products import build as build_landcover_osm


EXPECTED_BOUNDARY_SHA256 = "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"
EXPECTED_WORLDPOP_SHA256 = "44a4f8a9ead22000bcfdf0df81861194cffe55757a02c1ebc5289f572bc06b88"
EXPECTED_WORLDCOVER_SHA256 = "10c42fbe66adeed913f2649ad0414e1f70382df46df616c5b7f89b98e5bca819"
EXPECTED_OSM_TIMESTAMP = "2027-01-01T05:41:48Z"
EXPECTED_PACKAGE_SHA256 = "238b28fd82b78b377899224ad252c6e29feefe638f557033bf9accd74927324c"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_package_manifest(package_root: Path, *, expected_file_count: int = 53) -> dict[str, Any]:
    manifest_path = package_root / "source_package_manifest.json"
    sums_path = package_root / "SHA256SUMS.txt"
    if not manifest_path.is_file() or not sums_path.is_file():
        raise FileNotFoundError("Source package manifest or SHA256SUMS.txt is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("record_type") != "blantyre_phase3_source_package_manifest":
        raise ValueError("Unexpected source package manifest record type")
    if manifest.get("file_count") != expected_file_count or len(manifest.get("files", [])) != expected_file_count:
        raise ValueError(f"Expected a {expected_file_count}-file verified Blantyre source package")
    if manifest.get("boundary", {}).get("sha256") != EXPECTED_BOUNDARY_SHA256:
        raise ValueError("Source package boundary checksum differs from the frozen boundary")
    osm = manifest.get("openstreetmap_verification", {})
    if osm.get("osm_base_timestamp") != EXPECTED_OSM_TIMESTAMP or osm.get("feature_count") != 198547:
        raise ValueError("Source package OSM snapshot does not match the verified 1 January 2027 extract")

    verified = []
    for row in manifest["files"]:
        relative = Path(str(row.get("path", "")))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Unsafe path in source package manifest")
        path = package_root / relative
        if not path.is_file():
            raise FileNotFoundError(f"Missing packaged source file: {relative}")
        observed = sha256(path)
        if observed != row.get("sha256"):
            raise ValueError(f"Source checksum mismatch: {relative}")
        if path.stat().st_size != row.get("bytes"):
            raise ValueError(f"Source byte-count mismatch: {relative}")
        verified.append({"path": relative.as_posix(), "sha256": observed, "bytes": path.stat().st_size})

    worldpop = package_root / "worldpop/mwi_pop_2024_CN_100m_R2025A_v1.tif"
    worldcover = package_root / "worldcover/tiles/ESA_WorldCover_10m_2021_v200_S18E033.tif"
    if sha256(worldpop) != EXPECTED_WORLDPOP_SHA256:
        raise ValueError("WorldPop source checksum differs from the verified source record")
    if sha256(worldcover) != EXPECTED_WORLDCOVER_SHA256:
        raise ValueError("WorldCover source checksum differs from the verified source record")
    return {
        "manifest_sha256": sha256(manifest_path),
        "source_file_count": len(verified),
        "source_file_bytes": sum(row["bytes"] for row in verified),
        "verified_sources": verified,
        "worldpop_sha256": sha256(worldpop),
        "worldcover_sha256": sha256(worldcover),
        "osm_snapshot_timestamp": osm["osm_base_timestamp"],
        "osm_feature_count": osm["feature_count"],
    }


def run_rebuild(repo_root: Path, package_root: Path, ndvi_manifest: Path, output_root: Path) -> dict[str, Any]:
    package = verify_package_manifest(package_root)
    boundary = repo_root / "data/boundaries/processed/blantyre_city_2018.geojson"
    grid_record = repo_root / "data/reference/phase2_prompt6_analysis_geography_grid_freeze.json"
    if sha256(boundary) != EXPECTED_BOUNDARY_SHA256:
        raise ValueError("Repository boundary does not match the verified source package")

    worldpop_dir = output_root / "worldpop"
    population = build_population_products(
        package_root / "worldpop/mwi_pop_2024_CN_100m_R2025A_v1.tif",
        boundary,
        grid_record,
        worldpop_dir,
        force=True,
    )

    osm_geojson = package_root / "osm/blantyre_osm_context.geojson"
    osm_metadata = osm_geojson.with_suffix(osm_geojson.suffix + ".json")
    osm_summary = repo_root / "data/processed/osm/blantyre_osm_area_indicators.json"
    osm_csv = repo_root / "data/processed/osm/blantyre_osm_area_indicators.csv"
    osm_payload = json.loads(osm_summary.read_text(encoding="utf-8"))
    if osm_payload.get("provenance", {}).get("osm_geojson_sha256") != sha256(osm_geojson):
        raise ValueError("Packaged OSM extract does not match the 26-area indicator summary")
    if osm_payload.get("provenance", {}).get("osm_base_timestamp") != EXPECTED_OSM_TIMESTAMP:
        raise ValueError("OSM indicator summary is not from the verified source package snapshot")

    landcover_osm_dir = output_root / "landcover_osm"
    import argparse
    landcover_osm = build_landcover_osm(argparse.Namespace(
        worldcover_report=package_root / "worldcover/verification.json",
        worldcover_summary=package_root / "worldcover/worldcover_planning_area_summary.json",
        osm_geojson=osm_geojson,
        osm_metadata=osm_metadata,
        osm_summary=osm_summary,
        osm_csv=osm_csv,
        output_dir=landcover_osm_dir,
    ))

    ndvi_dir = output_root / "sentinel2_ndvi"
    ndvi = build_ndvi(ndvi_manifest, ndvi_dir, force=True)

    product_dirs = {"worldpop": worldpop_dir, "landcover_osm": landcover_osm_dir, "sentinel2_ndvi": ndvi_dir}
    outputs = {}
    for key, folder in product_dirs.items():
        outputs[key] = {
            path.relative_to(output_root).as_posix(): {
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
            }
            for path in sorted(folder.rglob("*")) if path.is_file()
        }

    receipt = {
        "record_type": "phase4_source_package_rebuild_receipt",
        "status": "completed_with_review_required_products",
        "execution_mode": "verified_source_package_product_rebuild",
        "source_package": {
            "expected_archive_sha256": EXPECTED_PACKAGE_SHA256,
            **package,
        },
        "rebuilds": {
            "worldpop_2024": {
                "status": population["status"],
                "study_grid_cells": population["target_grid"]["study_grid_cells"],
                "supported_cells": population["support"]["supported_cells"],
                "missing_cells": population["support"]["missing_cells"],
                "population_sum_supported_cells": population["population_totals"]["observed_support_sum"],
            },
            "worldcover_and_osm": {
                "status": landcover_osm["status"],
                "worldcover_area_km2": landcover_osm["sources"]["worldcover"]["valid_classified_area_km2"],
                "osm_feature_count": landcover_osm["sources"]["openstreetmap"]["feature_count"],
                "osm_snapshot": landcover_osm["sources"]["openstreetmap"]["snapshot_base_timestamp"],
                "planning_area_count": 26,
            },
            "sentinel2_ndvi": {
                "status": ndvi["status"],
                "scene_count": ndvi["scene_count"],
                "date_range": ndvi["date_range"],
                "support": ndvi["support"],
                "interpretation_limit": "The union fraction is a rectangular raster-window fraction, not city-boundary coverage. NDVI is spectral greenness, not canopy, shade, cooling or heat risk.",
            },
        },
        "thermal_status": "analytically_held_no_corrected_grid_pixel_qa_or_citywide_thermal_product",
        "products": outputs,
        "limitations": [
            "This rebuild covers available WorldPop, WorldCover, OSM and Sentinel-2 sources in the verified source package.",
            "Landsat and ASTER GED thermal products are not rebuilt because their evidence gates remain held and verified native raster inputs are unavailable.",
            "WorldPop remains an alpha modelled estimate with missing spatial support.",
            "WorldCover 2021 lacks local Blantyre accuracy validation.",
            "OSM is a focused node/way extract with unknown completeness; relations are omitted and ODbL attribution applies.",
            "The two Sentinel-2 NDVI dates are not a seasonal baseline, trend or annual average.",
            "No NSO population join, heat-risk score, vulnerability ranking, intervention ranking or causal cooling claim is produced.",
        ],
        "merge_or_deployment_performed": False,
    }
    output_root.mkdir(parents=True, exist_ok=True)
    receipt_path = output_root / "phase4_source_package_rebuild_receipt.json"
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    receipt["receipt_sha256"] = sha256(receipt_path)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--ndvi-manifest", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()
    result = run_rebuild(args.repo_root.resolve(), args.package_root.resolve(), args.ndvi_manifest.resolve(), args.output_root.resolve())
    print(json.dumps({
        "status": result["status"],
        "source_files_verified": result["source_package"]["source_file_count"],
        "worldpop": result["rebuilds"]["worldpop_2024"],
        "worldcover_osm": result["rebuilds"]["worldcover_and_osm"],
        "sentinel2_ndvi": result["rebuilds"]["sentinel2_ndvi"],
        "receipt_sha256": result["receipt_sha256"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
