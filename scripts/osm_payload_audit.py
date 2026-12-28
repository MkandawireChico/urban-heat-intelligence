#!/usr/bin/env python3
"""Measure the pinned OSM geometry payload without loading GeoJSON into memory."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GZIP_PATH = Path("data/raw/blantyre_osm_context.geojson.gz")
SIDECAR_PATH = Path("data/raw/blantyre_osm_context.geojson.json")
MANIFEST_PATH = Path("data/deployment_data_manifest.json")
BOUNDARY_PATH = Path("data/boundaries/processed/blantyre_city_2018.geojson")
CHUNK_BYTES = 1024 * 1024
PRODUCTION_LIMIT_BYTES = 512 * 1024 * 1024
DELIVERY_LIMIT_BYTES = 8 * 1024 * 1024
RENDER_MEMORY_BYTES = 512 * 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def measure_uncompressed(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    total = 0
    with gzip.open(path, "rb") as stream:
        while chunk := stream.read(CHUNK_BYTES):
            digest.update(chunk)
            total += len(chunk)
    return total, digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    gzip_path = ROOT / GZIP_PATH
    sidecar_path = ROOT / SIDECAR_PATH
    manifest_path = ROOT / MANIFEST_PATH
    boundary_path = ROOT / BOUNDARY_PATH
    for path in (gzip_path, sidecar_path, manifest_path, boundary_path):
        if not path.is_file():
            raise SystemExit(f"Required deployment file is missing: {path.relative_to(ROOT)}")

    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    sidecar: dict[str, Any] = json.loads(sidecar_path.read_text(encoding="utf-8"))
    runtime_files = manifest.get("runtime_files")
    source = sidecar.get("source")
    results = sidecar.get("results")
    if not isinstance(runtime_files, dict) or not isinstance(source, dict) or not isinstance(results, dict):
        raise SystemExit("OSM manifest or sidecar structure is invalid.")

    compressed_sha = sha256_file(gzip_path)
    sidecar_sha = sha256_file(sidecar_path)
    boundary_sha = sha256_file(boundary_path)
    uncompressed_bytes, uncompressed_sha = measure_uncompressed(gzip_path)

    expected_compressed_sha = runtime_files.get(GZIP_PATH.as_posix())
    expected_sidecar_sha = runtime_files.get(SIDECAR_PATH.as_posix())
    expected_boundary_sha = runtime_files.get(BOUNDARY_PATH.as_posix())
    expected_uncompressed_sha = manifest.get("osm_uncompressed_sha256")
    sidecar_uncompressed_sha = results.get("output_sha256")
    sidecar_boundary_sha = source.get("boundary_sha256")

    checks = {
        "compressed_hash_matches_manifest": compressed_sha == expected_compressed_sha,
        "sidecar_hash_matches_manifest": sidecar_sha == expected_sidecar_sha,
        "boundary_hash_matches_manifest": boundary_sha == expected_boundary_sha,
        "uncompressed_hash_matches_manifest": uncompressed_sha == expected_uncompressed_sha,
        "uncompressed_hash_matches_sidecar": uncompressed_sha == sidecar_uncompressed_sha,
        "sidecar_boundary_matches_manifest": sidecar_boundary_sha == expected_boundary_sha,
    }
    if not all(checks.values()):
        failed = [name for name, passed in checks.items() if not passed]
        raise SystemExit(f"OSM payload provenance check failed: {', '.join(failed)}")

    compressed_bytes = gzip_path.stat().st_size
    report = {
        "record_type": "osm_geometry_payload_audit",
        "status": "passed",
        "source": source.get("name"),
        "attribution": source.get("attribution"),
        "osm_base_timestamp": source.get("osm_base_timestamp"),
        "feature_count": results.get("features_written"),
        "elements_received": results.get("elements_received"),
        "category_feature_counts": results.get("category_feature_counts"),
        "compressed_bytes": compressed_bytes,
        "uncompressed_bytes": uncompressed_bytes,
        "compression_ratio": round(uncompressed_bytes / compressed_bytes, 3) if compressed_bytes else None,
        "compressed_sha256": compressed_sha,
        "uncompressed_sha256": uncompressed_sha,
        "boundary_sha256": boundary_sha,
        "checks": checks,
        "runtime_limits": {
            "delivery_branch_limit_bytes": DELIVERY_LIMIT_BYTES,
            "production_branch_limit_bytes": PRODUCTION_LIMIT_BYTES,
            "render_memory_limit_bytes": RENDER_MEMORY_BYTES,
            "uncompressed_payload_exceeds_delivery_limit": uncompressed_bytes > DELIVERY_LIMIT_BYTES,
            "uncompressed_payload_exceeds_production_limit": uncompressed_bytes > PRODUCTION_LIMIT_BYTES,
        },
        "limitations": [
            "Uncompressed byte size is a lower bound on process memory needed to parse GeoJSON.",
            "This audit streams the gzip file and does not load or modify the geometry.",
            "The map UI needs only building, highway and amenity features; other source categories may be removable from a separate simplified map payload.",
        ],
    }
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "compressed_bytes": compressed_bytes,
        "uncompressed_bytes": uncompressed_bytes,
        "feature_count": report["feature_count"],
        "compression_ratio": report["compression_ratio"],
        "exceeds_8_mib": report["runtime_limits"]["uncompressed_payload_exceeds_delivery_limit"],
        "exceeds_512_mib": report["runtime_limits"]["uncompressed_payload_exceeds_production_limit"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
