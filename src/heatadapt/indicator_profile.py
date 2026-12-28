"""Provenance-aware integration of separate heat and vulnerability indicators.

This module creates a transparent area profile. It deliberately does not
normalise indicators, infer missing values, or calculate a composite risk score.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import geopandas as gpd  # type: ignore[import-untyped]

DOMAINS = {
    "heat_hazard",
    "population_exposure",
    "social_vulnerability",
    "adaptive_capacity",
    "access",
}
VALUE_DIRECTIONS = {"higher", "lower", "not_interpretable"}
ROW_STATUSES = {"observed", "missing", "not_calculable", "quality_hold", "suppressed"}


class IndicatorIntegrationError(ValueError):
    """Raised when indicator inputs are structurally or provenance-incompatible."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _required_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IndicatorIntegrationError(f"{label} must be a non-empty string")
    return value.strip()


def compile_indicator_profile(
    manifest_path: str | Path,
    boundary_path: str | Path,
    *,
    id_field: str,
) -> dict[str, Any]:
    """Compile source-backed indicators into a long-form, non-composite profile."""
    manifest_file = Path(manifest_path).resolve()
    boundary_file = Path(boundary_path).resolve()
    try:
        raw_bytes = manifest_file.read_bytes()
        manifest = json.loads(raw_bytes)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise IndicatorIntegrationError(f"Cannot read indicator manifest: {error}") from error
    if not isinstance(manifest, dict):
        raise IndicatorIntegrationError("Manifest must be a JSON object")
    if manifest.get("schema_version") != "1.0":
        raise IndicatorIntegrationError("Manifest schema_version must be 1.0")
    geography = _required_text(manifest.get("geography"), "geography")
    boundary_version = _required_text(manifest.get("boundary_version"), "boundary_version")
    expected_boundary_hash = _required_text(manifest.get("boundary_sha256"), "boundary_sha256")
    if len(expected_boundary_hash) != 64 or any(
        char not in "0123456789abcdef" for char in expected_boundary_hash
    ):
        raise IndicatorIntegrationError("boundary_sha256 must be lowercase SHA-256")
    actual_boundary_hash = _sha256(boundary_file)
    if actual_boundary_hash != expected_boundary_hash:
        raise IndicatorIntegrationError("Boundary checksum does not match manifest")

    areas = gpd.read_file(boundary_file)
    if areas.empty or areas.crs is None:
        raise IndicatorIntegrationError("Boundary must be non-empty and declare a CRS")
    if id_field not in areas.columns:
        raise IndicatorIntegrationError(f"Boundary is missing ID field {id_field!r}")
    if areas[id_field].isna().any():
        raise IndicatorIntegrationError("Boundary IDs must not be null")
    area_ids = [str(value) for value in areas[id_field].tolist()]
    if len(area_ids) != len(set(area_ids)):
        raise IndicatorIntegrationError("Boundary IDs must be unique")
    if (
        areas.geometry.isna().any()
        or areas.geometry.is_empty.any()
        or not areas.geometry.is_valid.all()
    ):
        raise IndicatorIntegrationError("Boundary geometries must be valid and non-empty")
    if not set(areas.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise IndicatorIntegrationError("Boundary must contain Polygon or MultiPolygon geometries")

    raw_indicators = manifest.get("indicators")
    if not isinstance(raw_indicators, list) or not raw_indicators:
        raise IndicatorIntegrationError("Manifest requires a non-empty indicators array")

    indicator_ids: set[str] = set()
    indicators: list[dict[str, Any]] = []
    values_by_area: dict[str, dict[str, Any]] = {area_id: {} for area_id in area_ids}
    domain_metadata: dict[str, dict[str, int]] = {
        domain: {
            "declared_indicators": 0,
            "observed": 0,
            "missing": 0,
            "not_calculable": 0,
            "quality_hold": 0,
            "suppressed": 0,
        }
        for domain in sorted(DOMAINS)
    }

    for index, item in enumerate(raw_indicators):
        if not isinstance(item, dict):
            raise IndicatorIntegrationError(f"Indicator {index + 1} must be an object")
        indicator_id = _required_text(item.get("indicator_id"), "indicator_id")
        if indicator_id in indicator_ids:
            raise IndicatorIntegrationError(f"Duplicate indicator_id: {indicator_id}")
        indicator_ids.add(indicator_id)
        domain = _required_text(item.get("domain"), f"{indicator_id}.domain")
        if domain not in DOMAINS:
            raise IndicatorIntegrationError(f"Unsupported domain {domain!r}")
        name = _required_text(item.get("name"), f"{indicator_id}.name")
        unit = _required_text(item.get("unit"), f"{indicator_id}.unit")
        source_id = _required_text(item.get("source_id"), f"{indicator_id}.source_id")
        source_version = _required_text(
            item.get("source_version"), f"{indicator_id}.source_version"
        )
        reference_period = _required_text(
            item.get("reference_period"), f"{indicator_id}.reference_period"
        )
        spatial_method = _required_text(
            item.get("spatial_method"), f"{indicator_id}.spatial_method"
        )
        direction = item.get("higher_value_means")
        if direction not in VALUE_DIRECTIONS:
            raise IndicatorIntegrationError(
                f"{indicator_id}.higher_value_means must be one of {sorted(VALUE_DIRECTIONS)}"
            )
        item_boundary_version = _required_text(
            item.get("boundary_version"), f"{indicator_id}.boundary_version"
        )
        if item_boundary_version != boundary_version:
            raise IndicatorIntegrationError(
                f"{indicator_id} uses boundary version {item_boundary_version!r}, "
                f"not manifest boundary version {boundary_version!r}"
            )
        source_name = _required_text(item.get("source_file"), f"{indicator_id}.source_file")
        source_file = (manifest_file.parent / source_name).resolve()
        if not source_file.is_file():
            raise IndicatorIntegrationError(f"Source file does not exist: {source_name}")
        source_hash = _sha256(source_file)
        declared_hash = _required_text(item.get("source_sha256"), f"{indicator_id}.source_sha256")
        if source_hash != declared_hash:
            raise IndicatorIntegrationError(f"Source checksum mismatch for {indicator_id}")

        id_column = _required_text(item.get("id_field"), f"{indicator_id}.id_field")
        value_column = _required_text(item.get("value_field"), f"{indicator_id}.value_field")
        status_column = item.get("status_field")
        coverage_column = item.get("coverage_field")
        with source_file.open("r", newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            headers = set(reader.fieldnames or [])
            required = {id_column, value_column}
            if status_column:
                required.add(status_column)
            if coverage_column:
                required.add(coverage_column)
            if not required.issubset(headers):
                raise IndicatorIntegrationError(
                    f"{indicator_id} source CSV is missing columns: {sorted(required - headers)}"
                )
            source_rows: dict[str, dict[str, Any]] = {}
            for line_number, row in enumerate(reader, start=2):
                area_id = str(row[id_column]).strip()
                if not area_id:
                    raise IndicatorIntegrationError(
                        f"{indicator_id} has a blank area ID at line {line_number}"
                    )
                if area_id in source_rows:
                    raise IndicatorIntegrationError(
                        f"{indicator_id} has duplicate area ID {area_id!r}"
                    )
                source_rows[area_id] = row
        unknown_ids = sorted(set(source_rows) - set(area_ids))
        if unknown_ids:
            raise IndicatorIntegrationError(
                f"{indicator_id} contains IDs absent from the boundary: {unknown_ids[:5]}"
            )

        domain_metadata[domain]["declared_indicators"] += 1
        counts = {
            "observed": 0,
            "missing": 0,
            "not_calculable": 0,
            "quality_hold": 0,
            "suppressed": 0,
        }
        indicator_values: dict[str, Any] = {}
        for area_id in area_ids:
            source_row: dict[str, Any] | None = source_rows.get(area_id)
            if source_row is None:
                status, value, coverage = "missing", None, None
            else:
                status = str(source_row.get(status_column, "")).strip() if status_column else ""
                raw_value = str(source_row.get(value_column, "")).strip()
                if not status:
                    status = "missing" if not raw_value else "observed"
                if status not in ROW_STATUSES:
                    raise IndicatorIntegrationError(
                        f"{indicator_id} has unsupported status {status!r} for {area_id}"
                    )
                if status == "observed":
                    if not raw_value:
                        raise IndicatorIntegrationError(
                            f"{indicator_id} marks {area_id} observed but value is blank"
                        )
                    try:
                        value = float(raw_value)
                    except ValueError as error:
                        raise IndicatorIntegrationError(
                            f"{indicator_id} has non-numeric value for {area_id}"
                        ) from error
                    if not math.isfinite(value):
                        raise IndicatorIntegrationError(
                            f"{indicator_id} has non-finite value for {area_id}"
                        )
                else:
                    if raw_value:
                        raise IndicatorIntegrationError(
                            f"{indicator_id} has a numeric value for {area_id} but status is {status!r}"
                        )
                    value = None
                coverage = None
                if coverage_column and str(source_row.get(coverage_column, "")).strip():
                    try:
                        coverage = float(source_row[coverage_column])
                    except ValueError as error:
                        raise IndicatorIntegrationError(
                            f"{indicator_id} has invalid coverage for {area_id}"
                        ) from error
                    if not math.isfinite(coverage) or not 0 <= coverage <= 1:
                        raise IndicatorIntegrationError(
                            f"{indicator_id} coverage must be between zero and one"
                        )
            counts[status] += 1
            domain_metadata[domain][status] += 1
            indicator_values[area_id] = {
                "value": value,
                "status": status,
                "coverage_fraction": coverage,
            }
            values_by_area[area_id][indicator_id] = value

        optional_definitions = {
            key: item.get(key)
            for key in (
                "construct_id",
                "numerator_definition",
                "denominator_definition",
                "spatial_resolution",
                "aggregation_method",
                "temporal_granularity",
            )
        }
        for key, value in optional_definitions.items():
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise IndicatorIntegrationError(
                    f"{indicator_id}.{key} must be non-empty text when supplied"
                )

        indicators.append(
            {
                "indicator_id": indicator_id,
                "name": name,
                "domain": domain,
                "unit": unit,
                "higher_value_means": direction,
                "source_id": source_id,
                "source_version": source_version,
                "source_file": source_name,
                "source_sha256": source_hash,
                "reference_period": reference_period,
                "spatial_method": spatial_method,
                "boundary_version": item_boundary_version,
                "coverage_field": coverage_column,
                **optional_definitions,
                "status_counts": counts,
                "records": indicator_values,
                "limitations": item.get("limitations", []),
            }
        )

    records = []
    for area_id in area_ids:
        record: dict[str, Any] = {id_field: area_id}
        record.update(values_by_area[area_id])
        record["indicator_statuses"] = {
            indicator["indicator_id"]: indicator["records"][area_id]["status"]
            for indicator in indicators
        }
        record["indicator_coverage"] = {
            indicator["indicator_id"]: indicator["records"][area_id]["coverage_fraction"]
            for indicator in indicators
        }
        records.append(record)

    return {
        "record_type": "multi_source_heat_vulnerability_profile",
        "schema_version": "1.0",
        "status": "review_required",
        "geography": geography,
        "boundary": {
            "file": boundary_file.name,
            "version": boundary_version,
            "sha256": actual_boundary_hash,
            "id_field": id_field,
            "area_count": len(area_ids),
            "crs": str(areas.crs),
        },
        "manifest_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "indicator_count": len(indicators),
        "domain_summary": domain_metadata,
        "indicators": indicators,
        "records": records,
        "composite_score": None,
        "composite_score_status": "not_calculated_by_design",
        "limitations": [
            "Indicators remain in separate domains and retain their original units.",
            "No normalisation, imputation, weighting, composite index or area ranking is performed.",
            "Different reference periods are retained and are not assumed temporally comparable.",
            "Area-level indicators do not identify individual exposure or vulnerability.",
            "Population-weighted satellite LST is not personal heat exposure or health risk.",
            "Higher-value direction is descriptive metadata, not a validated desirability judgement.",
            "Missing, not-calculable, quality-hold and suppressed values remain distinct.",
            "Spatial coverage is not population coverage; indicator completeness does not prove data quality.",
            "The output is a screening profile requiring substantive review, not a policy recommendation.",
        ],
    }


def write_indicator_profile(
    profile: dict[str, Any],
    json_output: str | Path,
    csv_output: str | Path,
    *,
    force: bool = False,
) -> None:
    json_path, csv_path = Path(json_output), Path(csv_output)
    if json_path.resolve() == csv_path.resolve():
        raise IndicatorIntegrationError("JSON and CSV outputs must be different files")
    existing = [path for path in (json_path, csv_path) if path.exists()]
    if existing and not force:
        raise FileExistsError(f"Refusing to overwrite existing outputs: {existing}")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    records = profile["records"]
    indicator_ids = [item["indicator_id"] for item in profile["indicators"]]
    fields = [profile["boundary"]["id_field"], *indicator_ids]
    json_temp = json_path.with_name(f".{json_path.name}.tmp")
    csv_temp = csv_path.with_name(f".{csv_path.name}.tmp")
    try:
        json_temp.write_text(json.dumps(profile, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        with csv_temp.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for record in records:
                writer.writerow(
                    {
                        profile["boundary"]["id_field"]: record[profile["boundary"]["id_field"]],
                        **{indicator_id: record[indicator_id] for indicator_id in indicator_ids},
                    }
                )
        json_temp.replace(json_path)
        csv_temp.replace(csv_path)
    finally:
        json_temp.unlink(missing_ok=True)
        csv_temp.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest")
    parser.add_argument("boundary")
    parser.add_argument("--id-field", required=True)
    parser.add_argument("--json-output", required=True)
    parser.add_argument("--csv-output", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        profile = compile_indicator_profile(args.manifest, args.boundary, id_field=args.id_field)
        write_indicator_profile(profile, args.json_output, args.csv_output, force=args.force)
    except (OSError, IndicatorIntegrationError) as error:
        parser.exit(1, f"Indicator profile compilation failed: {error}\n")
    print(
        json.dumps(
            {
                "record_type": profile["record_type"],
                "status": profile["status"],
                "area_count": profile["boundary"]["area_count"],
                "indicator_count": profile["indicator_count"],
                "json_output": args.json_output,
                "csv_output": args.csv_output,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
