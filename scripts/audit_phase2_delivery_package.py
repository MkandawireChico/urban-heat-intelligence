#!/usr/bin/env python3
"""Validate the Phase 2 delivery manifest and locally committed spatial files."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

MANIFEST = "data/reference/phase2_prompt10_delivery_manifest.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_json(root: Path, relative: str) -> dict[str, Any]:
    path = root / relative
    if not path.is_file():
        raise FileNotFoundError(f"Required package record missing: {relative}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {relative}")
    return value


def audit(root: Path) -> dict[str, Any]:
    manifest = load_json(root, MANIFEST)
    required_records = [
        "data/boundaries/BOUNDARY_QA_REPORT.json",
        "data/boundaries/source_package_preservation.json",
        "data/boundaries/processed/blantyre_wards_2018.geojson.json",
        "data/boundaries/processed/blantyre_city_2018.geojson.json",
        "data/boundaries/NSO_2018_WARD_REFERENCE.json",
        "data/reference/phase2_prompt6_analysis_geography_grid_freeze.json",
        "data/reference/phase2_prompt7_raster_product_qa.json",
        "data/reference/phase2_prompt8_vector_product_qa.json",
        "data/reference/phase2_prompt9_final_boundary_metadata_register.json",
    ]
    for relative in required_records:
        load_json(root, relative)

    geo = manifest["geography"]
    products = [
        ("planning_areas", geo["primary_layer"]),
        ("city_outline", geo["city_outline"]),
    ]
    checked = []
    for label, product in products:
        path = root / product["path"]
        if not path.is_file():
            raise FileNotFoundError(f"Required geometry missing: {product['path']}")
        observed = sha256(path)
        if observed != product["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {label}: {observed}")
        document = json.loads(path.read_text(encoding="utf-8"))
        features = document.get("features", [])
        if len(features) != product["features"]:
            raise ValueError(f"Feature count mismatch for {label}")
        if document.get("type") != "FeatureCollection":
            raise ValueError(f"Expected GeoJSON FeatureCollection for {label}")
        checked.append({"name": label, "path": product["path"], "sha256": observed, "feature_count": len(features)})

    nso = load_json(root, geo["nso_reference"]["path"])
    if nso.get("ward_count") != 23 or nso.get("geometry_status") != "not_obtained":
        raise ValueError("NSO reference status/count changed; review the release manifest")
    if geo["primary_layer"]["classification"] != "26 provisional planning areas; not confirmed legal wards":
        raise ValueError("Primary geography classification must remain explicit")
    if geo["nso_reference"]["crosswalk_status"] != "unresolved" or geo["nso_reference"]["population_join_approved"] is not False:
        raise ValueError("NSO crosswalk/population join must remain unapproved")

    prompt8 = load_json(root, "data/reference/phase2_prompt8_vector_product_qa.json")
    prompt7 = load_json(root, "data/reference/phase2_prompt7_raster_product_qa.json")
    if prompt8["products"]["world_bank_planning_areas"]["feature_count"] != 26:
        raise ValueError("Prompt 8 feature count does not match the package")
    if prompt7["products"]["landsat"]["publication_status"] != "held_insufficient_post_qa_coverage":
        raise ValueError("Landsat release gate changed; review before packaging")
    if manifest["raster_status"]["landsat"]["publication_allowed"] is not False:
        raise ValueError("Manifest must keep Landsat publication disabled")

    return {
        "record_type": "phase2_prompt10_delivery_package_audit",
        "status": "manifest_and_committed_geometry_verified_external_binary_delivery_incomplete",
        "manifest": MANIFEST,
        "required_metadata_records_verified": len(required_records),
        "geometry_files_verified": checked,
        "source_archive_present": (root / "data/boundaries/blantyre_boundary_package.zip").is_file(),
        "raster_binary_inventory": {
            "worldpop_present": False,
            "landsat_present": False,
            "sentinel2_present": False,
            "worldcover_present": False,
            "grid_template_and_mask_committed": False
        },
        "release_constraints_verified": [
            "26 provisional planning areas remain separate from 23 NSO census wards",
            "No NSO population crosswalk or allocation is approved",
            "Landsat city-wide thermal publication remains held",
            "Boundary authority and positional accuracy remain unconfirmed"
        ],
        "scientific_notice": manifest["scientific_notice"]
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("data/reference/phase2_prompt10_delivery_package_audit.json"))
    args = parser.parse_args()
    result = audit(args.root)
    output = args.output if args.output.is_absolute() else args.root / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(result["status"])
    print(f"Verified metadata records: {result['required_metadata_records_verified']}")
    print(f"Verified geometry products: {len(result['geometry_files_verified'])}")
    print(f"Original source archive present: {result['source_archive_present']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
