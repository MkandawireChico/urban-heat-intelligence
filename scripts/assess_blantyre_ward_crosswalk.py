#!/usr/bin/env python3
"""Compare a 2018 census-mapping-derived candidate with provisional World Bank areas.

This script deliberately produces an exploratory overlay matrix. It never joins
NSO population values to the World Bank polygons and never approves a crosswalk.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import urllib.request
from pathlib import Path
from typing import Any

SOURCE_REPO = "openwashdata/wasteskipsblantyre"
SOURCE_COMMIT = "cc4dc66ff472880f71c17f3a3b15af738a96cec0"
SOURCE_DIR = "vignettes/articles/traditional-authorities"
SOURCE_STEM = "Malawi_TA_2018"
SOURCE_COMPONENTS = (".shp", ".shx", ".dbf", ".prj", ".cpg", ".shp.xml")
EXPECTED_EPSG = 20936


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_source(destination: Path) -> dict[str, dict[str, Any]]:
    destination.mkdir(parents=True, exist_ok=True)
    inventory: dict[str, dict[str, Any]] = {}
    for suffix in SOURCE_COMPONENTS:
        filename = SOURCE_STEM + suffix
        url = (
            f"https://raw.githubusercontent.com/{SOURCE_REPO}/"
            f"{SOURCE_COMMIT}/{SOURCE_DIR}/{filename}"
        )
        target = destination / filename
        request = urllib.request.Request(url, headers={"User-Agent": "urban-heat-intelligence/1.0"})
        with urllib.request.urlopen(request, timeout=90) as response, target.open("wb") as output:
            output.write(response.read())
        inventory[filename] = {"url": url, "bytes": target.stat().st_size, "sha256": sha256(target)}
    return inventory


def normalize_name(value: str) -> str:
    return " ".join(value.casefold().replace("ward", "").split())


def assess(source_dir: Path, repo_root: Path, output: Path) -> dict[str, Any]:
    import geopandas as gpd

    source_inventory = download_source(source_dir)
    source_path = source_dir / f"{SOURCE_STEM}.shp"
    candidate = gpd.read_file(source_path)
    if candidate.crs is None or candidate.crs.name != "Arc 1950 / UTM zone 36S":
        raise ValueError(f"Expected Arc 1950 / UTM zone 36S source CRS; received {candidate.crs}")
    # The supplied PRJ WKT omits an EPSG authority node. The companion ArcGIS
    # metadata explicitly records EPSG:20936, so assign that declared identifier
    # only after validating the descriptive CRS name above.
    candidate = candidate.set_crs(EXPECTED_EPSG, allow_override=True)
    required = {"DIST_NAME", "TA_CODE", "TA_NAME", "geometry"}
    if not required.issubset(candidate.columns):
        raise ValueError(f"Candidate is missing fields: {sorted(required - set(candidate.columns))}")

    nso_register_path = repo_root / "data/boundaries/NSO_2018_WARD_REFERENCE.json"
    nso_register = json.loads(nso_register_path.read_text(encoding="utf-8"))
    nso_names = [item for item in nso_register["wards"]]
    if len(nso_names) != 23 or len(set(nso_names)) != 23:
        raise ValueError("NSO register must contain 23 unique ward names")

    candidate_city = candidate.loc[candidate["DIST_NAME"] == "Blantyre City"].copy()
    if len(candidate_city) != 23:
        raise ValueError(f"Expected 23 Blantyre candidate features; received {len(candidate_city)}")
    if candidate_city["TA_CODE"].astype(str).duplicated().any():
        raise ValueError("Candidate Blantyre TA_CODE values are not unique")
    if candidate_city["TA_NAME"].duplicated().any():
        raise ValueError("Candidate Blantyre names are not unique")
    if candidate_city.geometry.is_empty.any() or (~candidate_city.geometry.is_valid).any():
        raise ValueError("Candidate Blantyre geometry contains empty or invalid features")

    candidate_names = sorted(candidate_city["TA_NAME"].astype(str).tolist())
    if set(candidate_names) != set(nso_names):
        missing = sorted(set(nso_names) - set(candidate_names))
        extra = sorted(set(candidate_names) - set(nso_names))
        raise ValueError(f"Candidate names do not match NSO register; missing={missing}, extra={extra}")

    wb_path = repo_root / "data/boundaries/processed/blantyre_wards_2018.geojson"
    wb_meta_path = repo_root / "data/boundaries/processed/blantyre_wards_2018.geojson.json"
    wb_meta = json.loads(wb_meta_path.read_text(encoding="utf-8"))
    wb_hash = sha256(wb_path)
    if wb_hash != wb_meta["processing"]["output_sha256"]:
        raise ValueError("World Bank GeoJSON checksum does not match its metadata sidecar")
    world_bank = gpd.read_file(wb_path)
    if len(world_bank) != 26:
        raise ValueError(f"Expected 26 World Bank planning areas; received {len(world_bank)}")
    if world_bank.crs is None or world_bank.crs.to_epsg() != 4326:
        raise ValueError(f"Expected World Bank EPSG:4326; received {world_bank.crs}")
    if world_bank.geometry.is_empty.any() or (~world_bank.geometry.is_valid).any():
        raise ValueError("World Bank planning-area geometry contains empty or invalid features")

    # Use the same projected CRS used in the Prompt 4 outer-boundary comparisons.
    candidate_city = candidate_city.to_crs(32736).reset_index(drop=True)
    world_bank = world_bank.to_crs(32736).reset_index(drop=True)
    intersections: list[dict[str, Any]] = []
    ward_rows: list[dict[str, Any]] = []
    planning_rows: list[dict[str, Any]] = []
    for wi, ward in candidate_city.iterrows():
        overlaps = []
        for pi, area in world_bank.iterrows():
            intersection_area = float(ward.geometry.intersection(area.geometry).area)
            if intersection_area <= 0:
                continue
            ward_area = float(ward.geometry.area)
            planning_area = float(area.geometry.area)
            record = {
                "candidate_ward_code": str(ward["TA_CODE"]),
                "candidate_ward_name": str(ward["TA_NAME"]),
                "planning_area_code": str(area.get("CODE", "")),
                "planning_area_name": str(area.get("TA_NAME", "")),
                "intersection_km2": intersection_area / 1_000_000,
                "candidate_ward_coverage_fraction": intersection_area / ward_area,
                "planning_area_coverage_fraction": intersection_area / planning_area,
            }
            intersections.append(record)
            overlaps.append(record)
        overlaps.sort(key=lambda item: item["intersection_km2"], reverse=True)
        ward_rows.append({
            "ward_code": str(ward["TA_CODE"]),
            "ward_name": str(ward["TA_NAME"]),
            "area_km2": float(ward.geometry.area) / 1_000_000,
            "intersecting_planning_area_count": len(overlaps),
            "overlaps": overlaps,
        })

    for pi, area in world_bank.iterrows():
        overlaps = [x for x in intersections if x["planning_area_code"] == str(area.get("CODE", ""))]
        overlaps.sort(key=lambda item: item["intersection_km2"], reverse=True)
        planning_rows.append({
            "planning_area_code": str(area.get("CODE", "")),
            "planning_area_name": str(area.get("TA_NAME", "")),
            "area_km2": float(area.geometry.area) / 1_000_000,
            "intersecting_candidate_ward_count": len(overlaps),
            "overlaps": overlaps,
        })

    candidate_total_area = sum(row["area_km2"] for row in ward_rows)
    planning_total_area = sum(row["area_km2"] for row in planning_rows)
    intersection_total_area = sum(row["intersection_km2"] for row in intersections)
    union_total_area = candidate_total_area + planning_total_area - intersection_total_area
    significant_1pct = [
        item for item in intersections
        if item["candidate_ward_coverage_fraction"] >= 0.01
        and item["planning_area_coverage_fraction"] >= 0.01
    ]
    significant_5pct = [
        item for item in intersections
        if item["candidate_ward_coverage_fraction"] >= 0.05
        and item["planning_area_coverage_fraction"] >= 0.05
    ]
    ward_counts_1pct = {
        row["ward_code"]: sum(
            item["candidate_ward_code"] == row["ward_code"] for item in significant_1pct
        )
        for row in ward_rows
    }
    planning_counts_1pct = {
        row["planning_area_code"]: sum(
            item["planning_area_code"] == row["planning_area_code"] for item in significant_1pct
        )
        for row in planning_rows
    }

    population_path = repo_root / "data/reference/blantyre_city_2018_ward_population.csv"
    with population_path.open(encoding="utf-8", newline="") as stream:
        population_rows = list(csv.DictReader(stream))
    population_total = sum(int(row["total_population_2018"]) for row in population_rows)
    male_total = sum(int(row["male_population_2018"]) for row in population_rows)
    female_total = sum(int(row["female_population_2018"]) for row in population_rows)
    if len(population_rows) != 23 or population_total != 800264 or male_total != 401172 or female_total != 399092:
        raise ValueError("NSO population transcription failed its 23-row and city-total reconciliation")

    report = {
        "schema_version": "1.0.0",
        "record_type": "phase2_prompt5_candidate_ward_geometry_comparison",
        "review_date": "2026-12-31",
        "status": "exploratory_geometry_comparison_not_approved_crosswalk",
        "candidate_source": {
            "repository": SOURCE_REPO,
            "commit": SOURCE_COMMIT,
            "path": f"{SOURCE_DIR}/{SOURCE_STEM}.shp",
            "package_license": "CC BY 4.0",
            "metadata_title": "c2018_MPHC_EAs_March_2018_Di6",
            "source_crs_epsg": EXPECTED_EPSG,
            "source_feature_count": int(len(candidate)),
            "blantyre_city_feature_count": int(len(candidate_city)),
            "source_lineage": "Embedded 2018 census-mapping-derived shapefile; metadata records a dissolve of census enumeration areas by region, district, type name and TA code. The package is a third-party redistribution, not an official NSO download endpoint.",
            "files": source_inventory,
        },
        "nso_reference": {
            "publisher": "National Statistical Office of Malawi",
            "report": "2018 Malawi Population and Housing Census: Blantyre City Report",
            "ward_count": len(nso_names),
            "population_rows": len(population_rows),
            "population_total": population_total,
            "male_total": male_total,
            "female_total": female_total,
            "candidate_name_set_matches_nso_register": set(candidate_names) == set(nso_names),
        },
        "world_bank_reference": {
            "source": "World Bank Malawi City Extents, 2018",
            "feature_count": len(world_bank),
            "status": "26 provisional planning areas",
            "geojson_sha256": wb_hash,
        },
        "comparison": {
            "crs_epsg": 32736,
            "intersection_pair_count": len(intersections),
            "coverage_summary": {
                "candidate_city_area_km2": candidate_total_area,
                "world_bank_planning_area_union_km2": planning_total_area,
                "intersection_area_km2": intersection_total_area,
                "union_area_km2": union_total_area,
                "candidate_city_covered_by_world_bank_pct": intersection_total_area / candidate_total_area * 100,
                "world_bank_covered_by_candidate_city_pct": intersection_total_area / planning_total_area * 100,
                "intersection_over_union": intersection_total_area / union_total_area,
                "symmetric_difference_km2": candidate_total_area + planning_total_area - 2 * intersection_total_area,
                "positive_intersection_pairs": len(intersections),
                "pairs_with_at_least_1pct_of_both_units": len(significant_1pct),
                "pairs_with_at_least_5pct_of_both_units": len(significant_5pct),
                "candidate_wards_with_multiple_planning_area_overlaps_at_1pct": sum(value > 1 for value in ward_counts_1pct.values()),
                "planning_areas_with_multiple_candidate_ward_overlaps_at_1pct": sum(value > 1 for value in planning_counts_1pct.values()),
                "candidate_wards_with_single_planning_area_overlap": sum(row["intersecting_planning_area_count"] == 1 for row in ward_rows),
                "planning_areas_with_single_candidate_ward_overlap": sum(row["intersecting_candidate_ward_count"] == 1 for row in planning_rows),
            },
            "candidate_wards": ward_rows,
            "planning_areas": planning_rows,
            "intersection_matrix": intersections,
        },
        "decision": {
            "crosswalk_matrix_status": "exploratory_many_to_many_area_overlap_matrix_created",
            "crosswalk_approved": False,
            "population_join_approved": False,
            "analysis_geography": "Retain 26 World Bank polygons as provisional planning areas.",
            "nso_geography": "Retain 23 NSO 2018 census wards as a separate statistical geography.",
            "reason": [
                "The candidate geometry has an unusually strong name and census-mapping lineage match, but it is redistributed through a third-party research package rather than obtained from an official NSO or national geospatial repository.",
                "The embedded shapefile metadata identifies a 2018 census enumeration-area dissolve and a 2018 file-geodatabase feature class; formal NSO confirmation of the boundary semantics, codes, release status and reuse terms is still required.",
                "The overlay is many-to-many: each candidate ward and each World Bank planning area intersects multiple units, including when a 1% minimum coverage threshold is applied to both sides.",
                "Area-overlap statistics are descriptive. They do not by themselves establish administrative identity or justify areal allocation of ward population.",
                "No population values are joined or allocated to the 26 planning areas."
            ],
            "next_evidence_required": [
                "Obtain NSO or National Spatial Data Centre confirmation that the candidate 23 polygons are the official 2018 Blantyre City census ward boundaries.",
                "Confirm the meaning and authority of TA_CODE and the relationship between TA_NAME, the report's ward labels and the map legend's TA Boundary label.",
                "Confirm reuse and redistribution terms for the embedded census-mapping geometry.",
                "Review the complete overlap matrix and boundary differences with an authoritative source custodian before considering any crosswalk."
            ],
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--source-dir", type=Path, default=Path("build/census-boundary-source"))
    parser.add_argument("--output", type=Path, default=Path("data/reference/phase2_prompt5_candidate_geometry_comparison.json"))
    args = parser.parse_args()
    report = assess(args.source_dir, args.repo_root, args.output)
    print(json.dumps({
        "status": report["status"],
        "candidate_features": report["candidate_source"]["blantyre_city_feature_count"],
        "nso_names_match": report["nso_reference"]["candidate_name_set_matches_nso_register"],
        "planning_areas": report["world_bank_reference"]["feature_count"],
        "intersection_pairs": report["comparison"]["intersection_pair_count"],
        "coverage_summary": report["comparison"]["coverage_summary"],
        "crosswalk_approved": report["decision"]["crosswalk_approved"],
        "output": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
