#!/usr/bin/env python3
"""Consolidated provenance and metadata gate for the Blantyre analysis boundary."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

EXPECTED_ARCHIVE = "8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7"
EXPECTED_PLANNING = "16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291"
EXPECTED_CITY = "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"


def read_json(root: Path, relative: str) -> dict[str, Any]:
    path = root / relative
    if not path.is_file():
        raise FileNotFoundError(path)
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {relative}")
    return value


def validate_boundary_metadata(boundary: dict[str, Any], planning: dict[str, Any],
                               city: dict[str, Any], nso: dict[str, Any],
                               freeze: dict[str, Any]) -> dict[str, Any]:
    source = boundary.get("source", {})
    observed = boundary.get("acquisition_verification", {}).get("observed_checks", {})
    planning_source = planning.get("source", {})
    planning_processing = planning.get("processing", {})
    city_source = city.get("source", {})
    city_processing = city.get("processing", {})
    grid = freeze.get("grid", {})
    errors: list[str] = []

    if source.get("provider") != "World Bank Data Catalog" or source.get("dataset") != "Malawi City Extents, dataset 0042046":
        errors.append("World Bank provider/dataset identity is inconsistent")
    if source.get("licence") != "CC BY 4.0":
        errors.append("Expected recorded source licence CC BY 4.0")
    if source.get("source_last_updated") != "2018-02-24":
        errors.append("Unexpected source last-updated date")
    if source.get("source_archive_sha256") != EXPECTED_ARCHIVE or observed.get("source_archive_sha256") != EXPECTED_ARCHIVE:
        errors.append("Source archive SHA-256 does not reconcile")
    if planning_source.get("archive_sha256") != EXPECTED_ARCHIVE or city_source.get("archive_sha256") != EXPECTED_ARCHIVE:
        errors.append("Processed sidecars do not point to the verified source archive")
    if planning_processing.get("output_sha256") != EXPECTED_PLANNING:
        errors.append("Planning-area sidecar checksum mismatch")
    if city_processing.get("output_sha256") != EXPECTED_CITY:
        errors.append("City-outline sidecar checksum mismatch")
    if planning_processing.get("feature_count") != 26 or boundary.get("processing", {}).get("source_feature_count") != 26:
        errors.append("Expected 26 World Bank planning areas")
    if city_processing.get("feature_count") != 1:
        errors.append("Expected one derived city outline")
    if planning_processing.get("output_crs") != "EPSG:4326" or city_processing.get("output_crs") != "EPSG:4326":
        errors.append("Processed GeoJSON CRS metadata is inconsistent")
    if planning.get("record_type") != "provisional_planning_area_boundary_preparation":
        errors.append("Planning-area record classification is missing or inconsistent")
    if nso.get("ward_count") != 23 or nso.get("geometry_status") != "not_obtained":
        errors.append("NSO reference must remain 23 wards with geometry not obtained")
    if nso.get("comparison", {}).get("crosswalk_status") != "unresolved":
        errors.append("NSO/World Bank crosswalk status must remain unresolved")
    if grid.get("crs") != "EPSG:32736" or grid.get("resolution_m") != 100:
        errors.append("Frozen analysis grid must remain EPSG:32736 at 100 m")
    analysis = freeze.get("analysis_geography", {})
    if analysis.get("feature_count") != 26 or analysis.get("classification") != "provisional planning areas":
        errors.append("Frozen analysis geography classification/count mismatch")
    if analysis.get("boundary_sha256") != EXPECTED_PLANNING or analysis.get("archive_sha256") != EXPECTED_ARCHIVE:
        errors.append("Frozen grid boundary provenance does not reconcile")
    if freeze.get("separate_nso_geography", {}).get("crosswalk_approved") is not False:
        errors.append("Frozen geography unexpectedly approves an NSO crosswalk")
    if errors:
        raise ValueError("; ".join(errors))

    return {
        "provider": source["provider"],
        "dataset": source["dataset"],
        "dataset_id": "0042046",
        "source_page": source.get("source_page"),
        "source_download_url": planning_source.get("url"),
        "licence": source["licence"],
        "source_last_updated": source["source_last_updated"],
        "shapefile_metadata_creation_date": source.get("shapefile_metadata_creation_date"),
        "source_archive_sha256": EXPECTED_ARCHIVE,
        "source_layer": boundary.get("processing", {}).get("source_layer"),
        "source_crs": boundary.get("processing", {}).get("source_crs"),
        "processed_products": {
            "planning_areas": {
                "path": "data/boundaries/processed/blantyre_wards_2018.geojson",
                "metadata_path": "data/boundaries/processed/blantyre_wards_2018.geojson.json",
                "sha256": EXPECTED_PLANNING,
                "feature_count": 26,
                "crs": "EPSG:4326",
                "classification": "provisional planning areas, not confirmed legal wards"
            },
            "derived_city_outline": {
                "path": "data/boundaries/processed/blantyre_city_2018.geojson",
                "metadata_path": "data/boundaries/processed/blantyre_city_2018.geojson.json",
                "sha256": EXPECTED_CITY,
                "feature_count": 1,
                "crs": "EPSG:4326",
                "derivation": "Dissolved union of the 26 World Bank planning areas; not an independent boundary source"
            }
        },
        "nso_reference": {
            "reference_path": "data/boundaries/NSO_2018_WARD_REFERENCE.json",
            "ward_count": 23,
            "geometry_status": "not_obtained",
            "crosswalk_status": "unresolved",
            "population_join_approved": False
        },
        "analysis_grid": {
            "freeze_path": "data/reference/phase2_prompt6_analysis_geography_grid_freeze.json",
            "crs": grid["crs"],
            "resolution_m": grid["resolution_m"],
            "width": grid.get("width"),
            "height": grid.get("height"),
            "inside_mask_cells": grid.get("mask_inside_cells"),
            "template_sha256": grid.get("template_sha256"),
            "mask_sha256": grid.get("mask_sha256")
        },
        "source_geometry_evidence": {
            "source_features": observed.get("source_shapefile_features"),
            "processed_planning_features": observed.get("processed_wards_features"),
            "processed_city_features": observed.get("processed_city_features"),
            "all_source_and_processed_geometries_valid": observed.get("all_source_and_processed_geometries_valid"),
            "source_ids_match_processed_ids": observed.get("source_ids_match_processed_ids"),
            "union_equals_derived_outline": observed.get("ward_union_equals_city_outline"),
            "union_outline_symmetric_difference_m2": observed.get("ward_union_city_symmetric_difference_area_m2")
        },
        "status": "metadata_and_provenance_reconciled_structural_geometry_checks_inherited_from_prompt8_authority_pending",
        "decisions": {
            "preserve_source_geometry_unchanged": True,
            "retain_26_planning_areas_separate_from_23_nso_wards": True,
            "crosswalk_or_population_allocation_approved": False,
            "current_legal_boundary_authority_confirmed": False,
            "independent_outer_boundary_validation_completed": False
        },
        "unresolved_gates": [
            "Obtain current authoritative Blantyre administrative/planning boundary and effective date.",
            "Obtain official NSO 2018 ward polygon geometry or a documented NSO confirmation of the census map source.",
            "Confirm the custodian and reuse terms of the third-party 23-feature candidate geometry.",
            "Obtain an authoritative crosswalk before joining NSO ward population to the 26 planning areas.",
            "Use an independent authoritative outer boundary to assess external completeness and internal gaps.",
            "Confirm positional accuracy against suitable authoritative control data."
        ],
        "limitations": [
            "The historical filename includes 'wards'; the project classification is 26 provisional planning areas.",
            "The derived city outline is a dissolve of the same 26 features and is not independent validation.",
            "A no-overlap result does not establish absence of gaps.",
            "The source TOTAL attribute is zero for every feature and is not population data.",
            "The 100 m grid and cell-centre mask do not establish 100 m positional accuracy.",
            "Landsat land-surface temperature is not air, indoor, personal or clinical heat risk."
        ]
    }


def build_register(root: Path) -> dict[str, Any]:
    boundary = read_json(root, "data/boundaries/BOUNDARY_QA_REPORT.json")
    planning = read_json(root, "data/boundaries/processed/blantyre_wards_2018.geojson.json")
    city = read_json(root, "data/boundaries/processed/blantyre_city_2018.geojson.json")
    nso = read_json(root, "data/boundaries/NSO_2018_WARD_REFERENCE.json")
    freeze = read_json(root, "data/reference/phase2_prompt6_analysis_geography_grid_freeze.json")
    report = validate_boundary_metadata(boundary, planning, city, nso, freeze)
    report.update({
        "schema_version": "1.0.0",
        "record_type": "phase2_prompt9_final_boundary_metadata_register",
        "review_date": "2026-12-31",
        "baseline_prompt8_report": "data/reference/phase2_prompt8_vector_product_qa.json"
    })
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("data/reference/phase2_prompt9_final_boundary_metadata_register.json"))
    args = parser.parse_args()
    report = build_register(args.root)
    output = args.output if args.output.is_absolute() else args.root / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Boundary metadata status: {report['status']}")
    print(f"World Bank planning areas: {report['processed_products']['planning_areas']['feature_count']}; NSO wards: {report['nso_reference']['ward_count']}")
    print(f"Output: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
