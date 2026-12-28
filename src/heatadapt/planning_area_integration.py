"""Compile one provenance-linked planning-area table from reviewed source summaries."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_records(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    records = payload.get("areas", payload.get("records"))
    if not isinstance(records, list):
        raise ValueError(f"{path} does not contain an areas or records array")
    if not all(isinstance(record, dict) for record in records):
        raise ValueError(f"{path} contains a non-object record")
    metadata = {key: value for key, value in payload.items() if key not in {"areas", "records"}}
    return records, metadata


def _csv_records(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    if not fields:
        raise ValueError(f"{path} has no CSV header")
    if "ID_" not in fields:
        raise ValueError(f"{path} is missing the ID_ join field")

    nested_fields = {
        "class_area_km2",
        "class_fraction",
        "mapped_amenity_counts_by_type",
        "mapped_landuse_polygon_area_m2_by_type",
        "mapped_natural_polygon_area_m2_by_type",
        "mapped_landuse_polygon_area_percent_by_type",
        "mapped_natural_polygon_area_percent_by_type",
    }
    records: list[dict[str, Any]] = []
    for row in rows:
        record = dict(row)
        for field in nested_fields:
            if field not in record:
                continue
            value = record[field].strip()
            record[field] = json.loads(value) if value else {}
        record["ID_"] = str(record["ID_"]).strip()
        records.append(record)
    return records, {}


def _read_records(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    if text.lstrip().startswith(("{", "[")):
        return _json_records(path)
    return _csv_records(path)


def _finite_number(value: Any) -> int | float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        number = float(value)
        return value if math.isfinite(number) else None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _index_records(
    name: str,
    records: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for record in records:
        value = record.get("ID_")
        if value is None or str(value).strip() == "":
            raise ValueError(f"{name} contains a record without ID_")
        identifier = str(value).strip()
        if identifier in indexed:
            raise ValueError(f"{name} contains duplicate ID_: {identifier}")
        indexed[identifier] = record
    return indexed


def compile_planning_area_integrated_dataset(
    *,
    worldpop_path: str | Path,
    september_ndvi_path: str | Path,
    october_ndvi_path: str | Path,
    worldcover_path: str | Path,
    osm_path: str | Path,
    osm_metadata_path: str | Path | None = None,
) -> dict[str, Any]:
    """Join five planning-area summaries by exact ID_ membership."""
    paths = {
        "worldpop": Path(worldpop_path),
        "ndvi_sep": Path(september_ndvi_path),
        "ndvi_oct": Path(october_ndvi_path),
        "worldcover": Path(worldcover_path),
        "osm": Path(osm_path),
    }
    if any(not path.is_file() for path in paths.values()):
        missing = [str(path) for path in paths.values() if not path.is_file()]
        raise FileNotFoundError(f"Missing integration inputs: {missing}")

    sources: dict[str, dict[str, Any]] = {}
    indexed: dict[str, dict[str, dict[str, Any]]] = {}
    for name, path in paths.items():
        source_records, metadata = _read_records(path)
        sources[name] = metadata
        indexed[name] = _index_records(name, source_records)
    if osm_metadata_path is None:
        osm_metadata_path = Path("data/processed/osm/blantyre_osm_area_indicators.json")
    osm_metadata = Path(osm_metadata_path)
    if not osm_metadata.is_file():
        raise FileNotFoundError(f"Missing OSM metadata report: {osm_metadata}")
    osm_report = json.loads(osm_metadata.read_text(encoding="utf-8"))
    if not isinstance(osm_report, dict):
        raise ValueError("OSM metadata report must contain a JSON object")
    if osm_report.get("record_type") != "planning_area_osm_context_indicators":
        raise ValueError("OSM metadata report is not the planning-area OSM report")
    sources["osm"] = {
        "report": osm_report,
    }

    reference = set(indexed["worldpop"])
    for name, area_records in indexed.items():
        identifiers = set(area_records)
        if identifiers != reference:
            missing = sorted(reference - identifiers)
            unexpected = sorted(identifiers - reference)
            raise ValueError(f"{name} ID_ mismatch: missing={missing}, unexpected={unexpected}")

    worldcover_ids = sorted(
        {
            str(class_code)
            for record in indexed["worldcover"].values()
            for class_code in (record.get("class_area_km2") or {})
        }
    )
    amenity_ids = sorted(
        {
            str(category)
            for record in indexed["osm"].values()
            for category in (record.get("mapped_amenity_counts_by_type") or {})
        }
    )
    osm_landuse_fields = (
        "mapped_landuse_polygon_area_m2_by_type",
        "mapped_landuse_polygon_area_percent_by_type",
    )
    osm_natural_fields = (
        "mapped_natural_polygon_area_m2_by_type",
        "mapped_natural_polygon_area_percent_by_type",
    )
    osm_landuse_ids = sorted(
        {
            str(category)
            for record in indexed["osm"].values()
            for field in osm_landuse_fields
            for category in (record.get(field) or {})
        }
    )
    osm_natural_ids = sorted(
        {
            str(category)
            for record in indexed["osm"].values()
            for field in osm_natural_fields
            for category in (record.get(field) or {})
        }
    )

    records: list[dict[str, Any]] = []
    for identifier in sorted(reference):
        worldpop = indexed["worldpop"][identifier]
        sep = indexed["ndvi_sep"][identifier]
        oct = indexed["ndvi_oct"][identifier]
        worldcover = indexed["worldcover"][identifier]
        osm = indexed["osm"][identifier]

        record: dict[str, Any] = {"ID_": identifier}
        record.update(
            {
                "worldpop_population_estimate_people": _finite_number(
                    worldpop.get("population_estimate_people")
                ),
                "worldpop_valid_fraction": _finite_number(worldpop.get("valid_fraction")),
                "worldpop_valid_pixels": _finite_number(worldpop.get("valid_pixels")),
                "worldpop_pixels_in_area": _finite_number(worldpop.get("pixels_in_area")),
                "worldpop_nodata_pixels": _finite_number(worldpop.get("nodata_pixels")),
                "worldpop_zero_population_pixels": _finite_number(
                    worldpop.get("zero_population_pixels")
                ),
                "worldpop_below_95_percent_valid": (
                    worldpop.get("valid_fraction") is not None
                    and float(worldpop["valid_fraction"]) < 0.95
                ),
                "worldpop_data_year": _finite_number(worldpop.get("data_year")),
                "worldpop_resolution": worldpop.get("resolution"),
                "worldpop_status": worldpop.get("status"),
                "ndvi_sep_mean": _finite_number(sep.get("ndvi_mean")),
                "ndvi_sep_median": _finite_number(sep.get("ndvi_median")),
                "ndvi_sep_p10": _finite_number(sep.get("ndvi_p10")),
                "ndvi_sep_p90": _finite_number(sep.get("ndvi_p90")),
                "ndvi_sep_valid_pixel_fraction": _finite_number(sep.get("valid_pixel_fraction")),
                "ndvi_sep_valid_pixel_count": _finite_number(sep.get("valid_pixel_count")),
                "ndvi_sep_status": sep.get("status"),
                "ndvi_oct_mean": _finite_number(oct.get("ndvi_mean")),
                "ndvi_oct_median": _finite_number(oct.get("ndvi_median")),
                "ndvi_oct_p10": _finite_number(oct.get("ndvi_p10")),
                "ndvi_oct_p90": _finite_number(oct.get("ndvi_p90")),
                "ndvi_oct_valid_pixel_fraction": _finite_number(oct.get("valid_pixel_fraction")),
                "ndvi_oct_valid_pixel_count": _finite_number(oct.get("valid_pixel_count")),
                "ndvi_oct_status": oct.get("status"),
                "worldcover_valid_classified_area_km2": _finite_number(
                    worldcover.get("valid_classified_area_km2")
                ),
                "worldcover_valid_pixel_fraction": _finite_number(
                    worldcover.get("valid_pixel_fraction")
                ),
                "worldcover_status": worldcover.get("status"),
            }
        )

        class_area = worldcover.get("class_area_km2") or {}
        class_fraction = worldcover.get("class_fraction") or {}
        for class_code in worldcover_ids:
            record[f"worldcover_class_{class_code}_area_km2"] = _finite_number(
                class_area.get(class_code)
            )
            record[f"worldcover_class_{class_code}_fraction"] = _finite_number(
                class_fraction.get(class_code)
            )

        record.update(
            {
                "osm_planning_area_km2": _finite_number(osm.get("planning_area_km2")),
                "osm_mapped_feature_count": _finite_number(osm.get("mapped_osm_feature_count")),
                "osm_mapped_feature_count_per_km2": _finite_number(
                    osm.get("mapped_osm_feature_count_per_km2")
                ),
                "osm_mapped_building_count": _finite_number(osm.get("mapped_building_count")),
                "osm_mapped_building_count_per_km2": _finite_number(
                    osm.get("mapped_building_count_per_km2")
                ),
                "osm_mapped_building_footprint_m2": _finite_number(
                    osm.get("mapped_building_footprint_m2")
                ),
                "osm_mapped_building_footprint_fraction": _finite_number(
                    osm.get("mapped_building_footprint_fraction")
                ),
                "osm_mapped_building_footprint_percent": _finite_number(
                    osm.get("mapped_building_footprint_percent")
                ),
                "osm_mapped_road_way_count": _finite_number(osm.get("mapped_road_way_count")),
                "osm_mapped_road_length_km": _finite_number(osm.get("mapped_road_length_km")),
                "osm_mapped_road_length_km_per_km2": _finite_number(
                    osm.get("mapped_road_length_km_per_km2")
                ),
                "osm_mapped_amenity_count": _finite_number(osm.get("mapped_amenity_count")),
                "osm_mapped_amenity_count_per_km2": _finite_number(
                    osm.get("mapped_amenity_count_per_km2")
                ),
                "osm_completeness_status": osm.get("osm_completeness_status"),
                "osm_record_status": osm.get("record_status"),
            }
        )

        amenity_counts = osm.get("mapped_amenity_counts_by_type") or {}
        landuse_area = osm.get("mapped_landuse_polygon_area_m2_by_type") or {}
        landuse_percent = osm.get("mapped_landuse_polygon_area_percent_by_type") or {}
        natural_area = osm.get("mapped_natural_polygon_area_m2_by_type") or {}
        natural_percent = osm.get("mapped_natural_polygon_area_percent_by_type") or {}
        for category in amenity_ids:
            record[f"osm_amenity_{category}_count"] = _finite_number(amenity_counts.get(category))
        for category in osm_landuse_ids:
            record[f"osm_landuse_{category}_area_m2"] = _finite_number(landuse_area.get(category))
            record[f"osm_landuse_{category}_percent"] = _finite_number(
                landuse_percent.get(category)
            )
        for category in osm_natural_ids:
            record[f"osm_natural_{category}_area_m2"] = _finite_number(natural_area.get(category))
            record[f"osm_natural_{category}_percent"] = _finite_number(
                natural_percent.get(category)
            )

        population = record["worldpop_population_estimate_people"]
        area_km2 = record["osm_planning_area_km2"]
        record["worldpop_population_density_people_per_km2"] = (
            population / area_km2
            if population is not None and area_km2 is not None and area_km2 > 0
            else None
        )
        record["overall_status"] = "review_required"
        records.append(record)

    return {
        "record_type": "blantyre_planning_area_integrated_dataset",
        "schema_version": "1.0",
        "geographic_unit": "planning_area",
        "area_id_field": "ID_",
        "area_count": len(records),
        "overall_status": "review_required",
        "records": records,
        "sources": {
            name: {
                "path": str(paths[name]),
                "sha256": _sha256(paths[name]),
                "metadata": sources[name],
            }
            for name in ("worldpop", "ndvi_sep", "ndvi_oct", "worldcover", "osm")
        },
        "expanded_categories": {
            "worldcover_class_codes": worldcover_ids,
            "osm_amenity_types": amenity_ids,
            "osm_landuse_types": osm_landuse_ids,
            "osm_natural_types": osm_natural_ids,
        },
        "limitations": [
            "This is a cross-source analytical join, not a common temporal or scientific baseline.",
            "WorldPop values are modelled 2024 estimates, not census counts.",
            "September and October Sentinel-2 NDVI are single-scene greenness summaries.",
            "ESA WorldCover 2021 is modelled land cover with no local accuracy assessment.",
            (
                "OSM indicators describe mapped volunteered features, "
                "not authoritative infrastructure."
            ),
            "Missing observations remain null and are never coerced to zero.",
            "Planning areas are provisional 2018 geography and are not confirmed census wards.",
        ],
    }


def write_planning_area_integrated_dataset(
    dataset: dict[str, Any],
    json_output: str | Path,
    csv_output: str | Path,
    *,
    force: bool = False,
) -> None:
    json_path, csv_path = Path(json_output), Path(csv_output)
    if json_path.resolve() == csv_path.resolve():
        raise ValueError("JSON and CSV outputs must be different files")
    if not force:
        existing = [path for path in (json_path, csv_path) if path.exists()]
        if existing:
            raise FileExistsError(f"Refusing to overwrite existing outputs: {existing}")

    records = dataset["records"]
    fields = list(records[0].keys()) if records else []
    json_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_temp = json_path.with_name(f".{json_path.name}.tmp")
    csv_temp = csv_path.with_name(f".{csv_path.name}.tmp")
    try:
        json_temp.write_text(
            json.dumps(dataset, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        with csv_temp.open("w", newline="", encoding="utf-8") as stream:
            if fields:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(records)
        json_temp.replace(json_path)
        csv_temp.replace(csv_path)
    finally:
        json_temp.unlink(missing_ok=True)
        csv_temp.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worldpop", required=True)
    parser.add_argument("--ndvi-september", required=True)
    parser.add_argument("--ndvi-october", required=True)
    parser.add_argument("--worldcover", required=True)
    parser.add_argument("--osm", required=True)
    parser.add_argument(
        "--osm-metadata",
        default="data/processed/osm/blantyre_osm_area_indicators.json",
    )
    parser.add_argument("--json-output", required=True)
    parser.add_argument("--csv-output", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        dataset = compile_planning_area_integrated_dataset(
            worldpop_path=args.worldpop,
            september_ndvi_path=args.ndvi_september,
            october_ndvi_path=args.ndvi_october,
            worldcover_path=args.worldcover,
            osm_path=args.osm,
            osm_metadata_path=args.osm_metadata,
        )
        write_planning_area_integrated_dataset(
            dataset,
            args.json_output,
            args.csv_output,
            force=args.force,
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Planning-area integration failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "record_type": dataset["record_type"],
                "area_count": dataset["area_count"],
                "overall_status": dataset["overall_status"],
                "json_output": args.json_output,
                "csv_output": args.csv_output,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
