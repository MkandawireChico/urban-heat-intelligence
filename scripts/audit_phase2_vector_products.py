#!/usr/bin/env python3
"""Independent structural QA for Blantyre vector products and NSO reference table."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

EXPECTED_WARD_SHA256 = "16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291"
EXPECTED_CITY_SHA256 = "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"
EXPECTED_SOURCE_ARCHIVE_SHA256 = "8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7"
EXPECTED_AREA_KM2 = 236.38043882812428


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def load_features(path: Path):
    from shapely.geometry import shape

    document = load_json(path)
    if document.get("type") != "FeatureCollection":
        raise ValueError(f"{path} is not a GeoJSON FeatureCollection")
    crs = document.get("crs", {}).get("properties", {}).get("name", "")
    if crs not in {"urn:ogc:def:crs:OGC:1.3:CRS84", "urn:ogc:def:crs:EPSG::4326", "EPSG:4326"}:
        raise ValueError(f"Unexpected or missing GeoJSON CRS declaration: {crs!r}")
    features = document.get("features")
    if not isinstance(features, list) or not features:
        raise ValueError(f"No GeoJSON features in {path}")
    parsed = []
    for index, feature in enumerate(features):
        geometry_data = feature.get("geometry")
        if not geometry_data:
            raise ValueError(f"Feature {index} has null geometry in {path}")
        geometry = shape(geometry_data)
        if geometry.is_empty:
            raise ValueError(f"Feature {index} has empty geometry in {path}")
        if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Feature {index} is not polygonal: {geometry.geom_type}")
        if not geometry.is_valid:
            raise ValueError(f"Feature {index} has invalid geometry: {geometry.is_valid}")
        parsed.append((feature.get("properties") or {}, geometry))
    return crs, parsed


def project_geometry(geometry, transformer):
    from shapely import transform

    return transform(geometry, transformer.transform, interleaved=False)


def audit_vectors(root: Path) -> dict[str, Any]:
    from pyproj import Transformer
    from shapely.ops import unary_union

    ward_path = root / "data/boundaries/processed/blantyre_wards_2018.geojson"
    city_path = root / "data/boundaries/processed/blantyre_city_2018.geojson"
    ward_meta_path = ward_path.with_suffix(ward_path.suffix + ".json")
    city_meta_path = city_path.with_suffix(city_path.suffix + ".json")
    qa_path = root / "data/boundaries/BOUNDARY_QA_REPORT.json"
    nso_path = root / "data/boundaries/NSO_2018_WARD_REFERENCE.json"
    population_path = root / "data/reference/blantyre_city_2018_ward_population.csv"
    freeze_path = root / "data/reference/phase2_prompt6_analysis_geography_grid_freeze.json"

    for path in (ward_path, city_path, ward_meta_path, city_meta_path, qa_path, nso_path, population_path, freeze_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    ward_hash, city_hash = sha256_file(ward_path), sha256_file(city_path)
    if ward_hash != EXPECTED_WARD_SHA256:
        raise ValueError(f"World Bank planning-area GeoJSON checksum mismatch: {ward_hash}")
    if city_hash != EXPECTED_CITY_SHA256:
        raise ValueError(f"Derived city outline GeoJSON checksum mismatch: {city_hash}")

    qa, ward_meta, city_meta = load_json(qa_path), load_json(ward_meta_path), load_json(city_meta_path)
    nso, freeze = load_json(nso_path), load_json(freeze_path)
    ward_crs, ward_features = load_features(ward_path)
    city_crs, city_features = load_features(city_path)
    if len(ward_features) != 26:
        raise ValueError(f"Expected 26 World Bank planning areas, got {len(ward_features)}")
    if len(city_features) != 1:
        raise ValueError(f"Expected one dissolved city outline, got {len(city_features)}")

    properties = [item[0] for item in ward_features]
    for field in ("CODE", "ID_", "TA_NAME"):
        values = [item.get(field) for item in properties]
        if any(value in (None, "") for value in values):
            raise ValueError(f"Missing required {field} value")
        if len(set(values)) != len(values):
            raise ValueError(f"Duplicate {field} values in planning-area layer")

    if any(float(item.get("TOTAL", 0) or 0) != 0 for item in properties):
        raise ValueError("Source TOTAL field changed; re-review its meaning before use")

    transformer = Transformer.from_crs("EPSG:4326", "EPSG:32736", always_xy=True)
    projected = [project_geometry(geometry, transformer) for _, geometry in ward_features]
    city_geometry = project_geometry(city_features[0][1], transformer)
    dissolved = unary_union(projected)
    if not dissolved.is_valid or not city_geometry.is_valid:
        raise ValueError("Projected dissolved geometry or city outline is invalid")

    overlap_pairs = []
    for left in range(len(projected)):
        for right in range(left + 1, len(projected)):
            area = projected[left].intersection(projected[right]).area
            if area > 0.01:
                overlap_pairs.append({"left_code": properties[left]["CODE"], "right_code": properties[right]["CODE"], "overlap_m2": round(area, 4)})
    if overlap_pairs:
        raise ValueError(f"Positive-area overlaps found between planning areas: {len(overlap_pairs)}")

    symmetric_difference_m2 = dissolved.symmetric_difference(city_geometry).area
    if symmetric_difference_m2 > 0.01:
        raise ValueError(f"City outline differs from dissolved planning areas by {symmetric_difference_m2:.4f} m2")

    area_km2 = dissolved.area / 1_000_000
    if abs(area_km2 - EXPECTED_AREA_KM2) > 0.002:
        raise ValueError(f"Unexpected dissolved area: {area_km2:.8f} km2")

    names = nso.get("wards", [])
    nso_names = [name for name in names if isinstance(name, str)]
    with population_path.open(encoding="utf-8", newline="") as stream:
        population_rows = list(csv.DictReader(stream))
    population_names = [row["ward_name"] for row in population_rows]
    if nso.get("ward_count") != 23 or len(nso_names) != 23 or len(set(nso_names)) != 23:
        raise ValueError("NSO reference must contain 23 unique ward names")
    if len(population_rows) != 23 or set(population_names) != set(nso_names) or len(set(population_names)) != 23:
        raise ValueError("NSO population CSV names/row count do not match the 23-ward register")
    totals = {
        "population": sum(int(row["total_population_2018"]) for row in population_rows),
        "male": sum(int(row["male_population_2018"]) for row in population_rows),
        "female": sum(int(row["female_population_2018"]) for row in population_rows),
    }
    if totals != {"population": 800264, "male": 401172, "female": 399092}:
        raise ValueError(f"NSO population totals do not reconcile: {totals}")
    if nso.get("geometry_status") != "not_obtained":
        raise ValueError("NSO geometry status changed; re-review source evidence")

    bounds = list(dissolved.bounds)
    source_archive_hash = qa.get("acquisition_verification", {}).get("observed_checks", {}).get("source_archive_sha256")
    if source_archive_hash != EXPECTED_SOURCE_ARCHIVE_SHA256:
        raise ValueError("Boundary QA report does not retain the verified World Bank source archive hash")
    grid = freeze.get("grid", {})
    if grid.get("crs") != "EPSG:32736" or grid.get("resolution_m") != 100:
        raise ValueError("Frozen analysis grid contract does not match EPSG:32736 / 100 m")

    return {
        "schema_version": "1.0.0",
        "record_type": "phase2_prompt8_vector_product_qa",
        "status": "structural_vector_checks_passed_authority_and_nso_geometry_pending",
        "review_date": "2026-12-31",
        "products": {
            "world_bank_planning_areas": {
                "source": "World Bank Data Catalog, Malawi City Extents, dataset 0042046",
                "source_archive_sha256": source_archive_hash,
                "geojson_sha256": ward_hash,
                "feature_count": len(ward_features),
                "crs": ward_crs,
                "geometry_types": sorted({geometry.geom_type for _, geometry in ward_features}),
                "valid_features": len(ward_features),
                "empty_or_null_geometries": 0,
                "unique_CODE": len({item["CODE"] for item in properties}),
                "unique_ID": len({item["ID_"] for item in properties}),
                "unique_TA_NAME": len({item["TA_NAME"] for item in properties}),
                "positive_area_overlap_pairs_above_0_01_m2": len(overlap_pairs),
                "dissolved_area_km2_epsg32736": round(area_km2, 8),
                "dissolved_bounds_epsg32736": [round(value, 3) for value in bounds],
                "source_TOTAL_all_zero": True,
                "classification": "provisional planning areas, not confirmed legal wards",
            },
            "derived_city_outline": {
                "geojson_sha256": city_hash,
                "feature_count": len(city_features),
                "crs": city_crs,
                "geometry_type": city_features[0][1].geom_type,
                "valid": city_geometry.is_valid,
                "symmetric_difference_from_planning_area_union_m2": round(symmetric_difference_m2, 6),
                "derivation": "dissolved union of the 26 World Bank planning areas",
            },
            "nso_2018_statistical_reference": {
                "ward_count": len(nso_names),
                "geometry_status": nso.get("geometry_status"),
                "population_csv_rows": len(population_rows),
                "name_set_matches_reference": True,
                "population_totals": totals,
                "polygon_product_available": False,
                "crosswalk_approved": False,
                "population_join_to_world_bank_areas_approved": False,
            },
        },
        "analysis_grid_context": {
            "crs": grid["crs"],
            "resolution_m": grid["resolution_m"],
            "inside_mask_cells": grid.get("mask_inside_cells"),
            "planning_area_union_area_km2": round(area_km2, 8),
            "mask_cell_centre_area_km2": round(grid.get("mask_inside_cells", 0) * grid["resolution_m"] ** 2 / 1_000_000, 4),
            "interpretation": "The mask area is a cell-centre approximation. It is not an independent boundary validation.",
        },
        "findings": [
            {"severity": "high", "topic": "Legal and current boundary authority", "detail": "World Bank geometry is structurally consistent but dates from 2018; current legal/planning authority and positional accuracy are not established."},
            {"severity": "high", "topic": "NSO 23-ward geometry", "detail": "The NSO report and population table establish 23 statistical ward names, but no official downloadable polygon geometry is recorded in the project."},
            {"severity": "high", "topic": "No authoritative crosswalk", "detail": "The 26 World Bank planning areas and 23 NSO statistical wards remain separate. No population join or allocation is approved."},
            {"severity": "medium", "topic": "Internal gaps and external completeness", "detail": "No positive-area overlap was found and the city outline equals the polygon union. Without an independent authoritative outer boundary, these checks do not prove absence of internal gaps or boundary completeness."},
            {"severity": "medium", "topic": "World Bank source TOTAL attribute", "detail": "TOTAL is zero for all 26 features and must not be interpreted as population."},
            {"severity": "medium", "topic": "Filename ambiguity", "detail": "The historical file basename contains 'wards'; the layer is classified as 26 provisional planning areas in all project-facing descriptions."},
        ],
        "decisions": {
            "preserve_world_bank_26_feature_geometry_unchanged": True,
            "preserve_separate_nso_23_ward_reference": True,
            "do_not_create_crosswalk_or_population_allocation": True,
            "do_not_label_world_bank_polygons_as_nso_census_wards": True,
            "do_not_claim_current_legal_boundary_authority": True,
            "do_not_infer_gap_free_completeness_from_no_overlap_test": True,
        },
        "limitations": [
            "This audit verifies the committed GeoJSON bytes and geometry structure, not the positional accuracy or legal status of the source.",
            "NSO ward polygons were not available for direct vector QA.",
            "The 23-feature third-party census-mapping-derived candidate remains a separate unconfirmed reference and is not silently substituted.",
            "The city outline is derived from the 26 planning areas, not an independent city boundary.",
            "The 100 m mask uses cell-centre inclusion and does not confer legal authority or 100 m positional accuracy.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("data/reference/phase2_prompt8_vector_product_qa.json"))
    args = parser.parse_args()
    report = audit_vectors(args.root)
    output = args.output if args.output.is_absolute() else args.root / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Vector QA status: {report['status']}")
    print(f"Planning areas: {report['products']['world_bank_planning_areas']['feature_count']}; NSO wards: {report['products']['nso_2018_statistical_reference']['ward_count']}")
    print(f"Output: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
