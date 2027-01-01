#!/usr/bin/env python3
"""Build a reproducible, licensed Blantyre Phase 3 source-data package."""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
PACKAGE = ARTIFACTS / "phase3_blantyre_source_package"
ARCHIVE = ARTIFACTS / "phase3_blantyre_source_package.zip"
BOUNDARY = ROOT / "data/boundaries/processed/blantyre_city_2018.geojson"
PLANNING = ROOT / "data/boundaries/processed/blantyre_wards_2018.geojson"
BOUNDARY_SHA = "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"

DEM_TILES = [
    ("S16_E034", "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S16_00_E034_00_DEM/Copernicus_DSM_COG_10_S16_00_E034_00_DEM.tif", "52e02aac261100a51e052a9e37b49dfdd00a1ac47caab85e2c76fc69a81c08ae"),
    ("S16_E035", "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S16_00_E035_00_DEM/Copernicus_DSM_COG_10_S16_00_E035_00_DEM.tif", "639ad27dd4207d1137d323178afd9e10b1dc9535c19db41e68fadc0c836332ca"),
    ("S15_E034", "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S15_00_E034_00_DEM/Copernicus_DSM_COG_10_S15_00_E034_00_DEM.tif", "cbc269218f8f92ea82104d9c1a0cc178a6355e2052b3ac23726e30daff4f5142"),
    ("S15_E035", "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_S15_00_E035_00_DEM/Copernicus_DSM_COG_10_S15_00_E035_00_DEM.tif", "0b44a841ce228f71a01756f6d3a8ecf7c9067baf37e5f934d2e0c0e15cc88f21"),
]

RECEIPTS = [
    "phase3_prompt1_worldpop_acquisition.json",
    "phase3_prompt2_landsat_investigation.json",
    "phase3_prompt3_sentinel2_ndvi_verification.json",
    "phase3_prompt4_worldcover_processing_verification.json",
    "phase3_prompt5_osm_extract_verification.json",
    "phase3_prompt6_masdap_candidate_validation.json",
    "phase3_prompt7_ghsl_cross_check_receipt.json",
    "phase3_prompt8_era5_land_receipt.json",
    "phase3_prompt9_evidence_gap_review.json",
]

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def copy_tree(source: Path, destination: Path) -> None:
    if not source.is_dir():
        raise FileNotFoundError(f"Required acquisition output is missing: {source}")
    shutil.copytree(source, destination, dirs_exist_ok=True)

def acquire_dem(destination: Path) -> list[dict[str, Any]]:
    destination.mkdir(parents=True, exist_ok=True)
    records = []
    for tile, url, expected_hash in DEM_TILES:
        path = destination / f"{tile.lower()}_copernicus_dem_glo30.tif"
        digest = hashlib.sha256()
        byte_count = 0
        request = urllib.request.Request(url, headers={"User-Agent": "UrbanHeatIntelligence/1.0"})
        with urllib.request.urlopen(request, timeout=180) as response, path.open("wb") as target:
            if response.status != 200:
                raise RuntimeError(f"{tile} returned HTTP {response.status}")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                target.write(chunk)
                digest.update(chunk)
                byte_count += len(chunk)
        actual_hash = digest.hexdigest()
        if actual_hash != expected_hash:
            raise RuntimeError(f"{tile} SHA256 mismatch: {actual_hash}")
        with rasterio.open(path) as dataset:
            if dataset.crs is None or dataset.crs.to_epsg() != 4326:
                raise RuntimeError(f"{tile} CRS mismatch")
            if (dataset.width, dataset.height, dataset.count, dataset.dtypes[0]) != (3600, 3600, 1, "float32"):
                raise RuntimeError(f"{tile} raster structure mismatch")
            band = dataset.read(1, masked=True)
            valid = int(np.ma.count(band))
            if valid != 12_960_000:
                raise RuntimeError(f"{tile} valid-pixel count mismatch: {valid}")
            records.append({
                "tile": tile, "path": str(path.relative_to(PACKAGE)),
                "source_url": url, "bytes": byte_count, "sha256": actual_hash,
                "width": dataset.width, "height": dataset.height, "bands": dataset.count,
                "dtype": dataset.dtypes[0], "crs": dataset.crs.to_string(),
                "nodata": dataset.nodata, "valid_pixels": valid,
                "bounds": [dataset.bounds.left, dataset.bounds.bottom, dataset.bounds.right, dataset.bounds.top],
            })
    return records

def validate_osm(osm_path: Path, sidecar_path: Path) -> dict[str, Any]:
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    source = sidecar.get("source", {})
    result = sidecar.get("results", {})
    if source.get("endpoint") != "https://overpass-api.de/api/interpreter":
        raise RuntimeError("Unexpected OSM endpoint")
    if source.get("licence") != "Open Database License (ODbL)" or source.get("attribution") != "© OpenStreetMap contributors":
        raise RuntimeError("OSM attribution/licence missing")
    if source.get("batch_count") != 16 or source.get("acquisition_method") != "16 spatial batches":
        raise RuntimeError("OSM batch acquisition lineage mismatch")
    if source.get("boundary_sha256") != BOUNDARY_SHA or source.get("boundary_status") != "provisional_not_authoritative":
        raise RuntimeError("OSM boundary lineage mismatch")
    if not source.get("osm_base_timestamp"):
        raise RuntimeError("OSM snapshot timestamp missing")
    boundary_doc = json.loads(BOUNDARY.read_text(encoding="utf-8"))
    boundary = shape(boundary_doc["features"][0]["geometry"])
    doc = json.loads(osm_path.read_text(encoding="utf-8"))
    if doc.get("type") != "FeatureCollection" or not isinstance(doc.get("features"), list):
        raise RuntimeError("OSM output is not a GeoJSON FeatureCollection")
    features = doc["features"]
    seen: set[str] = set()
    categories: dict[str, int] = {}
    geometry_types: dict[str, int] = {}
    for index, feature in enumerate(features):
        props = feature.get("properties", {})
        ref = props.get("osm_reference")
        if not isinstance(ref, str) or ref in seen or feature.get("id") != ref:
            raise RuntimeError(f"OSM identity error at feature {index}")
        seen.add(ref)
        if props.get("osm_type") not in ("node", "way") or not isinstance(props.get("osm_id"), int):
            raise RuntimeError(f"OSM type/id error at feature {index}")
        geometry = shape(feature["geometry"])
        if geometry.is_empty or not geometry.is_valid or not boundary.buffer(1e-9).covers(geometry):
            raise RuntimeError(f"OSM geometry QA failed at feature {index}")
        geometry_types[geometry.geom_type] = geometry_types.get(geometry.geom_type, 0) + 1
        for category in props.get("categories", []):
            categories[category] = categories.get(category, 0) + 1
    if len(features) != result.get("features_written"):
        raise RuntimeError("OSM feature count differs from sidecar")
    if dict(sorted(categories.items())) != dict(sorted(result.get("category_feature_counts", {}).items())):
        raise RuntimeError("OSM category counts differ from sidecar")
    return {
        "path": str(osm_path.relative_to(PACKAGE)),
        "sidecar_path": str(sidecar_path.relative_to(PACKAGE)),
        "bytes": osm_path.stat().st_size,
        "sha256": sha256_file(osm_path),
        "feature_count": len(features),
        "geometry_type_counts": dict(sorted(geometry_types.items())),
        "category_feature_counts": dict(sorted(categories.items())),
        "osm_base_timestamp": source["osm_base_timestamp"],
        "batch_count": source["batch_count"],
        "licence": source["licence"],
        "attribution": source["attribution"],
        "geometry_validation": "all_features_valid_unique_and_within_provisional_boundary",
    }

def copy_provenance() -> None:
    target = PACKAGE / "provenance"
    target.mkdir(parents=True, exist_ok=True)
    for name in RECEIPTS:
        source = ROOT / "data/reference" / name
        if source.is_file():
            shutil.copy2(source, target / name)
    for name in ("blantyre_city_2018.geojson", "blantyre_city_2018.geojson.json",
                 "blantyre_wards_2018.geojson", "blantyre_wards_2018.geojson.json"):
        source = ROOT / "data/boundaries/processed" / name
        if source.is_file():
            shutil.copy2(source, target / name)
    for name in ("source_provenance.json", "source_provenance_current.json", "deployment_data_manifest.json"):
        source = ROOT / "data" / name
        if source.is_file():
            shutil.copy2(source, target / name)

def create_manifest(dem_records: list[dict[str, Any]], osm_record: dict[str, Any]) -> dict[str, Any]:
    files = []
    for path in sorted(PACKAGE.rglob("*")):
        if path.is_file() and path.name not in {"source_package_manifest.json", "SHA256SUMS.txt"}:
            files.append({
                "path": str(path.relative_to(PACKAGE)),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            })
    source_records = [
        {
            "dataset_id": "worldpop-malawi-2024-constrained-100m-r2025a-v1",
            "status": "accepted_source",
            "provider": "WorldPop, University of Southampton",
            "doi": "10.5258/SOTON/WP00839",
            "licence": "CC BY 4.0",
            "attribution": "WorldPop, University of Southampton",
            "source_files": ["worldpop/mwi_pop_2024_CN_100m_R2025A_v1.tif"],
            "limitations": ["R2025A v1 is an alpha release; modelled population counts are not census observations."]
        },
        {
            "dataset_id": "sentinel-2-l2a-blantyre-2025",
            "status": "accepted_with_scene_level_quality_eligibility",
            "provider": "Copernicus Sentinel-2 via Microsoft Planetary Computer",
            "licence": "Copernicus Sentinel data terms",
            "attribution": "Contains modified Copernicus Sentinel data 2025",
            "source_files": ["sentinel2/source_assets/"],
            "derived_files": ["sentinel2/ndvi/"],
            "eligible_dates_for_routine_comparison": ["2025-09-04", "2025-10-16"],
            "excluded_dates": {"2025-11-02": "poor Blantyre AOI coverage", "2025-11-28": "poor Blantyre AOI coverage"},
            "limitations": ["NDVI is greenness, not canopy height, shade, cooling, LST or personal exposure.", "Visual cloud, haze, shadow and edge review remains required."]
        },
        {
            "dataset_id": "esa-worldcover-2021-blantyre",
            "status": "accepted_as_historical_land_cover_reference",
            "provider": "ESA WorldCover consortium",
            "doi": "10.5281/zenodo.7254221",
            "licence": "CC BY 4.0",
            "attribution": "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium",
            "source_files": ["worldcover/tiles/ESA_WorldCover_10m_2021_v200_S18E033.tif"],
            "derived_files": ["worldcover/blantyre_worldcover_2021_v200.tif", "worldcover/worldcover_planning_area_summary.json"],
            "limitations": ["No Blantyre local accuracy assessment exists; coverage does not establish thematic accuracy.", "2021 is not a 2026 land-cover survey."]
        },
        {
            "dataset_id": "openstreetmap-blantyre-context",
            "status": "accepted_as_limited_contextual_extract",
            "provider": "OpenStreetMap contributors via Overpass API",
            "licence": "Open Database License (ODbL)",
            "attribution": "© OpenStreetMap contributors",
            "source_files": [osm_record["path"], osm_record["compressed_path"], osm_record["sidecar_path"]],
            "snapshot_timestamp": osm_record["osm_base_timestamp"],
            "limitations": ["Focused tagged node/way extract; relations are omitted.", "Mapping completeness and positional accuracy are not established.", "Review ODbL share-alike obligations before redistribution."]
        },
        {
            "dataset_id": "copernicus-dem-glo30-blantyre",
            "status": "accepted_as_surface_elevation_context",
            "provider": "Copernicus / DLR / Airbus",
            "doi": "10.5270/ESA-c5d3d65",
            "licence": "Copernicus DEM GLO-30 Public licence",
            "attribution": "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved",
            "source_files": [record["path"] for record in dem_records],
            "tiles": dem_records,
            "limitations": ["DSM, not bare-earth DTM.", "No city-polygon clipping, analysis-grid alignment, slope/aspect derivatives or terrain-based heat interpretation is included in this package."]
        }
    ]
    return {
        "schema_version": "1.0.0",
        "record_type": "blantyre_phase3_source_package_manifest",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "study_area": "Blantyre City, Malawi",
        "boundary": {
            "file": "provenance/blantyre_city_2018.geojson",
            "sha256": sha256_file(PACKAGE / "provenance/blantyre_city_2018.geojson"),
            "status": "provisional World Bank 2018 geometry; not an authoritative current city boundary",
            "planning_area_count": 26,
            "planning_areas_are_legal_wards": False,
            "separate_nso_2018_ward_count": 23,
            "no_crosswalk_or_population_join_approved": True
        },
        "accepted_sources": source_records,
        "held_or_candidate_sources": [
            {"dataset": "Landsat 8/9 Collection 2 Level-2 Surface Temperature", "status": "held", "reason": "Sparse QA-valid spatial coverage; no city-wide LST publication."},
            {"dataset": "ECOSTRESS ECO_L2T_LSTE V003", "status": "candidate_only", "reason": "Catalogue granules found; no authenticated raster download or pixel-level QA."},
            {"dataset": "GHSL GHS-POP and GHS-BUILT-S", "status": "candidate_only", "reason": "Global files identified but no Blantyre raster acquired or pixel-level comparison completed."},
            {"dataset": "ERA5-Land", "status": "regional_context_candidate_only", "reason": "Catalogue and licence reviewed; no Blantyre extraction or station validation."},
            {"dataset": "MASDAP candidate records", "status": "rejected_or_retained_candidate_only", "reason": "No source with sufficient licence, provenance and data-access validation."}
        ],
        "not_included": [
            "Landsat raw scenes and LST rasters",
            "ECOSTRESS rasters",
            "GHSL rasters",
            "ERA5-Land time series",
            "MASDAP candidate rasters",
            "Unverified building-height, canopy-height, household-vulnerability or heat-health datasets"
        ],
        "openstreetmap_verification": osm_record,
        "copernicus_dem_tiles": dem_records,
        "file_count": len(files),
        "total_file_bytes": sum(row["bytes"] for row in files),
        "files": files,
        "scientific_notice": "Landsat LST is not air temperature, indoor temperature, personal exposure or clinical risk. NDVI is not shade or cooling. Terrain and population context do not establish heat exposure or intervention suitability."
    }

def main() -> int:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    if PACKAGE.exists():
        shutil.rmtree(PACKAGE)
    PACKAGE.mkdir(parents=True)
    copy_provenance()

    copy_tree(ARTIFACTS / "worldpop", PACKAGE / "worldpop")
    copy_tree(ARTIFACTS / "sentinel2", PACKAGE / "sentinel2")
    copy_tree(ARTIFACTS / "worldcover", PACKAGE / "worldcover")

    osm_dir = PACKAGE / "osm"
    osm_dir.mkdir(parents=True, exist_ok=True)
    osm_raw = osm_dir / "blantyre_osm_context.geojson"
    subprocess.run([
        sys.executable, str(ROOT / "scripts/acquire_blantyre_osm_context.py"),
        "--boundary", str(BOUNDARY), "--output", str(osm_raw), "--force",
    ], cwd=ROOT, check=True)
    osm_sidecar = osm_raw.with_suffix(osm_raw.suffix + ".json")
    osm_record = validate_osm(osm_raw, osm_sidecar)
    compressed = osm_dir / "blantyre_osm_context.geojson.gz"
    with osm_raw.open("rb") as source, compressed.open("wb") as raw_target:
        with gzip.GzipFile(fileobj=raw_target, mode="wb", mtime=0, compresslevel=6) as target:
            shutil.copyfileobj(source, target)
    osm_record["compressed_path"] = str(compressed.relative_to(PACKAGE))
    osm_record["compressed_bytes"] = compressed.stat().st_size
    osm_record["compressed_sha256"] = sha256_file(compressed)

    dem_records = acquire_dem(PACKAGE / "copernicus_dem_glo30")
    manifest = create_manifest(dem_records, osm_record)
    manifest_path = PACKAGE / "source_package_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    checksum_path = PACKAGE / "SHA256SUMS.txt"
    checksum_lines = [
        f"{row['sha256']}  {row['path']}"
        for row in manifest["files"]
    ]
    checksum_lines.append(f"{sha256_file(manifest_path)}  source_package_manifest.json")
    checksum_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
        for path in sorted(PACKAGE.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(PACKAGE.parent))
    archive_sha = sha256_file(ARCHIVE)
    summary = {
        "status": "success",
        "package_manifest": str(manifest_path),
        "package_archive": str(ARCHIVE),
        "package_archive_bytes": ARCHIVE.stat().st_size,
        "package_archive_sha256": archive_sha,
        "source_file_count": manifest["file_count"],
        "source_file_bytes": manifest["total_file_bytes"],
        "accepted_source_count": len(manifest["accepted_sources"]),
        "osm_feature_count": osm_record["feature_count"],
        "osm_snapshot_timestamp": osm_record["osm_base_timestamp"],
        "dem_tile_count": len(dem_records),
        "sentinel2_scene_count": 4,
        "worldpop_source_sha256": sha256_file(PACKAGE / "worldpop/mwi_pop_2024_CN_100m_R2025A_v1.tif"),
        "worldcover_source_sha256": sha256_file(PACKAGE / "worldcover/tiles/ESA_WorldCover_10m_2021_v200_S18E033.tif"),
    }
    (ARTIFACTS / "phase3_prompt10_source_package_receipt.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
