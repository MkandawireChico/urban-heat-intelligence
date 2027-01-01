"""Build and validate Phase 4 Prompt 8 land-cover and OSM QA products.

WorldCover class areas are mapped 2021 classifications, not ground truth.
OSM summaries describe mapped objects in a dated, focused node/way snapshot.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

EXPECTED_CLASS_CODES = {
    "10", "20", "30", "40", "50", "60", "70", "80", "90", "95", "100"
}
EXPECTED_OSM_ATTRIBUTION = "© OpenStreetMap contributors"
EXPECTED_OSM_LICENCE = "Open Database License (ODbL)"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return value


def summarise_worldcover(summary: dict[str, Any], expected_area_count: int = 26) -> dict[str, Any]:
    records = summary.get("records")
    legend = summary.get("class_legend")
    if not isinstance(records, list) or len(records) != expected_area_count:
        raise ValueError(f"Expected {expected_area_count} WorldCover planning-area records")
    if not isinstance(legend, dict):
        raise ValueError("WorldCover class legend is missing")
    codes = set(legend)
    if not codes or not codes.issubset(EXPECTED_CLASS_CODES):
        raise ValueError("WorldCover legend contains unsupported class codes")
    identifiers: set[str] = set()
    totals = {code: 0.0 for code in sorted(codes, key=int)}
    valid_area_total = 0.0
    valid_pixel_total = 0
    nodata_pixel_total = 0
    unsupported_pixel_total = 0
    for row in records:
        if not isinstance(row, dict):
            raise ValueError("WorldCover planning-area record is malformed")
        area_id = str(row.get(summary.get("area_id_field", "ID_"), "")).strip()
        if not area_id or area_id in identifiers:
            raise ValueError("WorldCover planning-area IDs must be unique and non-empty")
        identifiers.add(area_id)
        areas = row.get("class_area_km2")
        fractions = row.get("class_fraction")
        if not isinstance(areas, dict) or not isinstance(fractions, dict):
            raise ValueError(f"Class areas/fractions missing for planning area {area_id}")
        if set(areas) != codes or set(fractions) != codes:
            raise ValueError(f"Class code coverage differs from the legend for {area_id}")
        valid_area = float(row.get("valid_classified_area_km2", 0.0))
        if valid_area <= 0:
            raise ValueError(f"No valid classified area for planning area {area_id}")
        class_area_sum = sum(float(areas[code]) for code in codes)
        if abs(class_area_sum - valid_area) > max(1e-8, valid_area * 1e-8):
            raise ValueError(f"Class areas do not reconcile for planning area {area_id}")
        fraction_sum = sum(float(fractions[code]) for code in codes)
        if abs(fraction_sum - 1.0) > 1e-6:
            raise ValueError(f"Class fractions do not sum to one for planning area {area_id}")
        for code in codes:
            value = float(areas[code])
            if value < 0:
                raise ValueError("WorldCover class area cannot be negative")
            totals[code] += value
        valid_area_total += valid_area
        valid_pixel_total += int(row.get("valid_pixel_count", 0))
        nodata_pixel_total += int(row.get("nodata_pixel_count", 0))
        unsupported_pixel_total += int(row.get("unsupported_class_pixel_count", 0))
    if unsupported_pixel_total:
        raise ValueError("Unsupported WorldCover class pixels were detected")
    if abs(sum(totals.values()) - valid_area_total) > max(1e-7, valid_area_total * 1e-8):
        raise ValueError("Aggregate WorldCover class area does not reconcile")
    return {
        "class_area_km2": totals,
        "valid_classified_area_km2": valid_area_total,
        "valid_pixel_count": valid_pixel_total,
        "nodata_pixel_count": nodata_pixel_total,
        "unsupported_class_pixel_count": unsupported_pixel_total,
        "planning_area_count": len(records),
        "class_legend": legend,
    }


def validate_osm_snapshot(
    metadata: dict[str, Any], osm_report: dict[str, Any], expected_area_count: int = 26
) -> dict[str, Any]:
    source = metadata.get("source")
    results = metadata.get("results")
    if not isinstance(source, dict) or not isinstance(results, dict):
        raise ValueError("OSM snapshot sidecar is missing source/results")
    if source.get("licence") != EXPECTED_OSM_LICENCE:
        raise ValueError("OSM licence declaration is missing or incorrect")
    if source.get("attribution") != EXPECTED_OSM_ATTRIBUTION:
        raise ValueError("OSM attribution declaration is missing or incorrect")
    base_timestamp = source.get("osm_base_timestamp")
    retrieved_at = metadata.get("retrieved_at_utc")
    if not isinstance(base_timestamp, str) or not isinstance(retrieved_at, str):
        raise ValueError("OSM base timestamp and retrieval timestamp are required")
    datetime.fromisoformat(base_timestamp.replace("Z", "+00:00"))
    datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
    if int(source.get("batch_count", 0)) != 16:
        raise ValueError("Expected the documented 16-batch OSM acquisition")
    if source.get("acquisition_method") != "16 spatial batches":
        raise ValueError("Unexpected OSM acquisition method")
    if source.get("boundary_status") != "provisional_not_authoritative":
        raise ValueError("OSM boundary must retain provisional status")
    if results.get("features_written", 0) <= 0:
        raise ValueError("OSM snapshot contains no mapped features")
    provenance = osm_report.get("provenance")
    records = osm_report.get("records")
    if not isinstance(provenance, dict) or not isinstance(records, list):
        raise ValueError("OSM planning-area summary is malformed")
    if len(records) != expected_area_count:
        raise ValueError(f"Expected {expected_area_count} OSM planning-area records")
    if provenance.get("osm_base_timestamp") != base_timestamp:
        raise ValueError("OSM planning-area summary and snapshot timestamps differ")
    if provenance.get("osm_licence") != EXPECTED_OSM_LICENCE:
        raise ValueError("OSM planning-area summary omitted ODbL")
    if provenance.get("osm_attribution") != EXPECTED_OSM_ATTRIBUTION:
        raise ValueError("OSM planning-area summary omitted attribution")
    for record in records:
        if "mapped_healthcare_facility_count" not in record:
            raise ValueError("OSM planning-area summary lacks explicit healthcare counts")
        if "mapped_building_count_per_km2" not in record:
            raise ValueError("OSM building density is missing")
        if "mapped_road_length_km_per_km2" not in record:
            raise ValueError("OSM road density is missing")
    return {
        "osm_base_timestamp": base_timestamp,
        "retrieved_at_utc": retrieved_at,
        "osm_feature_count": int(results["features_written"]),
        "planning_area_count": len(records),
        "osm_batch_count": int(source["batch_count"]),
        "licence": EXPECTED_OSM_LICENCE,
        "attribution": EXPECTED_OSM_ATTRIBUTION,
        "relations_included": False,
        "relation_limitation": (
            "The focused acquisition queries nodes and ways only. Relations and "
            "relation-only multipolygons are not included."
        ),
    }


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def build(args: argparse.Namespace) -> dict[str, Any]:
    worldcover_report = read_json(args.worldcover_report)
    worldcover = read_json(args.worldcover_summary)
    osm_metadata = read_json(args.osm_metadata)
    osm_report = read_json(args.osm_summary)
    worldcover_totals = summarise_worldcover(worldcover)
    osm_audit = validate_osm_snapshot(osm_metadata, osm_report)

    legend = worldcover_totals["class_legend"]
    total_area = worldcover_totals["valid_classified_area_km2"]
    class_rows = []
    for code, area in worldcover_totals["class_area_km2"].items():
        class_rows.append({
            "class_code": code,
            "class_name": legend[code],
            "classified_area_km2": area,
            "share_of_valid_classified_area": area / total_area,
            "reference_year": 2021,
            "product_version": worldcover_report.get("product_version", "v200"),
        })
    write_csv(
        args.output_dir / "worldcover_class_area_totals.csv",
        class_rows,
        ["class_code", "class_name", "classified_area_km2",
         "share_of_valid_classified_area", "reference_year", "product_version"],
    )

    area_rows = []
    for record in worldcover["records"]:
        row = {
            "planning_area_id": record[worldcover.get("area_id_field", "ID_")],
            "valid_classified_area_km2": record["valid_classified_area_km2"],
            "valid_pixel_count": record["valid_pixel_count"],
            "nodata_pixel_count": record["nodata_pixel_count"],
        }
        for code, name in sorted(legend.items(), key=lambda item: int(item[0])):
            row[f"class_{code}_{name}_area_km2"] = record["class_area_km2"][code]
            row[f"class_{code}_{name}_fraction"] = record["class_fraction"][code]
        area_rows.append(row)
    area_fields = list(area_rows[0])
    write_csv(args.output_dir / "worldcover_planning_area_class_summary.csv", area_rows, area_fields)

    osm_csv = args.osm_csv
    with osm_csv.open("r", newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        osm_fields = reader.fieldnames or []
        osm_rows = list(reader)
    if len(osm_rows) != 26 or "mapped_healthcare_facility_count" not in osm_fields:
        raise ValueError("OSM CSV is missing 26 planning areas or healthcare fields")

    report = {
        "record_type": "phase4_prompt8_landcover_osm_processing_qa",
        "schema_version": "1.0.0",
        "status": "review_required_local_landcover_accuracy_and_osm_completeness_not_established",
        "sources": {
            "worldcover": {
                "provider": "European Space Agency WorldCover",
                "product": "ESA WorldCover 2021 v200",
                "doi": "https://doi.org/10.5281/zenodo.7254221",
                "licence": "CC BY 4.0",
                "attribution": worldcover_report.get("source", {}).get("attribution"),
                "reference_year": 2021,
                "raster_sha256": worldcover_report.get("raster", {}).get("sha256"),
                "planning_area_summary_sha256": sha256(args.worldcover_summary),
                "class_totals_csv_sha256": sha256(args.output_dir / "worldcover_class_area_totals.csv"),
                "planning_area_csv_sha256": sha256(args.output_dir / "worldcover_planning_area_class_summary.csv"),
                **{k: v for k, v in worldcover_totals.items() if k != "class_legend"},
                "local_validation": {
                    "status": "not_available_no_local_reference_sample_or_confusion_matrix",
                    "ground_truth_available": False,
                    "global_product_accuracy_not_substituted_for_local_validation": True,
                },
            },
            "openstreetmap": {
                "provider": "OpenStreetMap contributors",
                "endpoint": osm_metadata["source"].get("endpoint"),
                "licence": osm_audit["licence"],
                "attribution": osm_audit["attribution"],
                "snapshot_base_timestamp": osm_audit["osm_base_timestamp"],
                "retrieved_at_utc": osm_audit["retrieved_at_utc"],
                "payload_sha256": sha256(args.osm_geojson),
                "metadata_sha256": sha256(args.osm_metadata),
                "planning_area_summary_sha256": sha256(args.osm_summary),
                "planning_area_csv_sha256": sha256(args.osm_csv),
                "feature_count": osm_audit["osm_feature_count"],
                "batch_count": osm_audit["osm_batch_count"],
                "relations_included": False,
                "relation_limitation": osm_audit["relation_limitation"],
                "completeness_status": "unknown_volunteered_geographic_information",
            },
        },
        "geography": {
            "planning_area_count": 26,
            "classification": "provisional World Bank-derived planning areas",
            "not_equivalent_to": "the separate 23 NSO 2018 wards",
            "crs_for_osm_measurements": "EPSG:32736",
        },
        "checks": {
            "worldcover_class_codes_valid": True,
            "worldcover_class_areas_reconcile": True,
            "worldcover_class_fractions_sum_to_one": True,
            "worldcover_unsupported_class_count": 0,
            "worldcover_local_accuracy_assessed": False,
            "osm_snapshot_timestamp_present": True,
            "osm_odbl_and_attribution_present": True,
            "osm_26_planning_area_records": True,
            "osm_building_density_present": True,
            "osm_road_density_present": True,
            "osm_healthcare_counts_present": True,
            "osm_relations_included": False,
        },
        "limitations": [
            "WorldCover is a modelled 2021 classification, not measured ground truth or a current land-cover survey.",
            "No local reference sample, confusion matrix or field validation is available for Blantyre.",
            "A full classified-pixel coverage rate does not establish thematic accuracy.",
            "WorldCover built-up class is not a building-footprint, occupancy or condition measurement.",
            "WorldCover tree cover is not canopy height, shade access or measured cooling.",
            "OSM is volunteered geographic information. Mapping completeness and positional quality vary by place and feature type.",
            "The OSM extract is a focused tagged node/way snapshot. Relations and relation-only multipolygons are omitted.",
            "OSM counts do not establish the absence of unmapped features, facility capacity, service quality, opening status or accessibility.",
            "OSM land-use and natural polygon areas can overlap and are not mutually exclusive land-cover classes.",
            "Retain © OpenStreetMap contributors attribution and review ODbL share-alike obligations before redistribution.",
            "The 26 planning areas are provisional and are not the separate 23 NSO 2018 wards.",
            "These products do not establish heat exposure, health risk, intervention suitability or causal cooling effects.",
        ],
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "phase4_prompt8_validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worldcover-report", type=Path, required=True)
    parser.add_argument("--worldcover-summary", type=Path, required=True)
    parser.add_argument("--osm-geojson", type=Path, required=True)
    parser.add_argument("--osm-metadata", type=Path, required=True)
    parser.add_argument("--osm-summary", type=Path, required=True)
    parser.add_argument("--osm-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = build(args)
    print(json.dumps({
        "status": report["status"],
        "worldcover_area_km2": report["sources"]["worldcover"]["valid_classified_area_km2"],
        "osm_feature_count": report["sources"]["openstreetmap"]["feature_count"],
        "planning_areas": 26,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
