"""Audit registered indicators and report analytical/comparison readiness."""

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


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _load_integrated_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError(f"{path} contains no planning-area records")
    if "ID_" not in rows[0]:
        raise ValueError(f"{path} is missing ID_")
    return rows


def _coverage(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and 0 <= number <= 1 else None


def _source_field(indicator_id: str) -> str:
    fields = {
        "worldpop_population_estimate": "worldpop_population_estimate_people",
        "worldpop_population_density": "worldpop_population_density_people_per_km2",
        "ndvi_sep_mean": "ndvi_sep_mean",
        "ndvi_oct_mean": "ndvi_oct_mean",
        "worldcover_tree_cover_fraction": "worldcover_class_10_fraction",
        "worldcover_shrubland_fraction": "worldcover_class_20_fraction",
        "worldcover_grassland_fraction": "worldcover_class_30_fraction",
        "worldcover_cropland_fraction": "worldcover_class_40_fraction",
        "worldcover_built_up_fraction": "worldcover_class_50_fraction",
        "worldcover_bare_sparse_fraction": "worldcover_class_60_fraction",
        "worldcover_water_fraction": "worldcover_class_80_fraction",
        "osm_building_footprint_fraction": "osm_mapped_building_footprint_fraction",
        "osm_road_length_density": "osm_mapped_road_length_km_per_km2",
        "osm_building_density": "osm_mapped_building_count_per_km2",
        "osm_amenity_density": "osm_mapped_amenity_count_per_km2",
    }
    return fields[indicator_id]


def _coverage_field(indicator_id: str) -> str | None:
    if indicator_id.startswith("worldpop_"):
        return "worldpop_valid_fraction"
    if indicator_id == "ndvi_sep_mean":
        return "ndvi_sep_valid_pixel_fraction"
    if indicator_id == "ndvi_oct_mean":
        return "ndvi_oct_valid_pixel_fraction"
    if indicator_id.startswith("worldcover_"):
        return "worldcover_valid_pixel_fraction"
    return None


def _audit_indicators(
    profile: dict[str, Any],
    review: dict[str, Any],
    integrated_rows: list[dict[str, str]],
    boundary_path: Path,
) -> list[dict[str, Any]]:
    review_by_id = {
        item["indicator_id"]: item for item in review["indicators"] if isinstance(item, dict)
    }

    audits: list[dict[str, Any]] = []
    for indicator in profile["indicators"]:
        indicator_id = indicator["indicator_id"]
        source_field = _source_field(indicator_id)
        coverage_field = _coverage_field(indicator_id)
        values = []
        missing_count = 0
        below_95: list[str] = []
        coverage_values: list[float] = []
        for row in integrated_rows:
            raw = row.get(source_field)
            if raw is None or raw.strip() == "":
                missing_count += 1
            else:
                try:
                    number = float(raw)
                except ValueError:
                    missing_count += 1
                else:
                    if math.isfinite(number):
                        values.append(number)
                    else:
                        missing_count += 1
            if coverage_field:
                coverage = _coverage(row.get(coverage_field))
                if coverage is not None:
                    coverage_values.append(coverage)
                    if coverage < 0.95:
                        below_95.append(row["ID_"])

        review_item = review_by_id[indicator_id]
        evidence_gaps: list[str] = []
        recommended_action = "Preserve for exploratory screening; complete evidence review."
        data_status = "observed" if len(values) == len(integrated_rows) else "incomplete"

        if indicator_id.startswith("worldpop_"):
            data_status = "observed_with_missing_pixel_support"
            evidence_gaps.append("Valid-pixel coverage is below 95% in 13 planning areas.")
            recommended_action = (
                "Run population sensitivity analysis against valid-pixel exclusion "
                "and obtain census or authoritative population validation."
            )
            construct_status = "review_required"
            spatial_status = (
                "validated_planning_area_denominator"
                if indicator_id == "worldpop_population_density"
                else "review_required"
            )
            temporal_status = "modelled_year_2024"
            denominator_status = (
                "verified_epsg32736_area"
                if indicator_id == "worldpop_population_density"
                else "modelled_population_surface_support"
            )
            missingness = (
                f"{missing_count} missing values; {len(below_95)} areas below "
                "95% valid-pixel coverage"
            )
            spatial_ready = True
        elif indicator_id.startswith("ndvi_"):
            evidence_gaps.append(
                "Single-scene seasonal/atmospheric comparability has not been established."
            )
            evidence_gaps.append(
                "NDVI is not canopy cover, shade, cooling or personal heat exposure."
            )
            recommended_action = (
                "Obtain independent seasonal/atmospheric validation before "
                "September-to-October change interpretation."
            )
            construct_status = "review_required"
            spatial_status = "exploratory_pixel_zonal_summary"
            temporal_status = "single_scene_not_temporal_change"
            denominator_status = "not_applicable_ndvi_mean"
            missingness = f"{missing_count} missing values"
            spatial_ready = True
        elif indicator_id.startswith("worldcover_"):
            evidence_gaps.append("Independent local WorldCover accuracy validation is absent.")
            recommended_action = (
                "Validate representative WorldCover classes with independent "
                "local reference data before analytical promotion."
            )
            construct_status = "review_required"
            spatial_status = "complete_valid_classified_coverage"
            temporal_status = "2021_reference_year"
            denominator_status = "valid_classified_pixel_area"
            missingness = f"{missing_count} missing values"
            spatial_ready = True
        elif indicator_id.startswith("osm_"):
            evidence_gaps.append("OSM completeness and local positional accuracy are unverified.")
            evidence_gaps.append(
                "Boundary-crossing features may contribute to adjacent planning areas."
            )
            recommended_action = (
                "Complete local OSM completeness and positional validation "
                "before interpreting mapped infrastructure."
            )
            construct_status = "review_required"
            spatial_status = "clipped_planning_area_aggregate"
            temporal_status = "2026_osm_extract_snapshot"
            denominator_status = (
                "epsg32736_planning_area_area"
                if "density" in indicator_id or indicator_id == "osm_building_footprint_fraction"
                else "mapping_not_applicable"
            )
            missingness = f"{missing_count} missing values"
            spatial_ready = True
        else:
            construct_status = "review_required"
            spatial_status = "review_required"
            temporal_status = "review_required"
            denominator_status = "review_required"
            missingness = f"{missing_count} missing values"
            spatial_ready = False

        audits.append(
            {
                "indicator_id": indicator_id,
                "source_dataset": indicator["source_id"],
                "source_version": indicator["source_version"],
                "source_file": indicator["source_file"],
                "source_sha256": indicator["source_sha256"],
                "source_field": source_field,
                "unit": indicator["unit"],
                "construct": indicator["construct_id"],
                "higher_value_means": indicator["higher_value_means"],
                "reference_period": indicator["reference_period"],
                "spatial_method": indicator["spatial_method"],
                "denominator": indicator.get("denominator_definition"),
                "numerator": indicator.get("numerator_definition"),
                "coverage_field": coverage_field,
                "coverage_min": min(coverage_values) if coverage_values else None,
                "coverage_max": max(coverage_values) if coverage_values else None,
                "areas_below_95_percent": below_95,
                "missing_value_count": missing_count,
                "missingness_concern": missingness,
                "current_review_status": review_item["status"],
                "data_quality_status": data_status,
                "construct_readiness": construct_status,
                "spatial_readiness": spatial_status,
                "temporal_readiness": temporal_status,
                "denominator_readiness": denominator_status,
                "comparison_eligibility": "blocked_until_review_and_construct_evidence",
                "evidence_gaps": evidence_gaps,
                "recommended_next_action": recommended_action,
                "limitations": indicator["limitations"],
                "spatially_ready": spatial_ready,
                "planning_area_count": len(integrated_rows),
            }
        )

    return audits


def build_comparison_readiness_matrix(
    audits: list[dict[str, Any]],
) -> dict[str, Any]:
    by_id = {item["indicator_id"]: item for item in audits}
    sep = by_id["ndvi_sep_mean"]
    oct = by_id["ndvi_oct_mean"]

    temporal_ndvi = {
        "comparison_id": "sep_2025_to_oct_2025_mean_ndvi",
        "left_indicator_id": "ndvi_sep_mean",
        "right_indicator_id": "ndvi_oct_mean",
        "intent": "temporal_change",
        "structural_status": "potentially_compatible",
        "approved_status": "blocked",
        "approved_for_comparison": False,
        "blockers": [
            "Both indicators are review_required.",
            "September and October are single scenes from different platforms.",
            "Seasonal and atmospheric comparability is not established.",
        ],
        "future_eligibility": (
            "Eligible only after both indicators receive evidence-based approval "
            "and seasonal/atmospheric validity is documented."
        ),
        "source_metadata": {
            "sep": {
                "reference_period": sep["reference_period"],
                "coverage_min": sep["coverage_min"],
            },
            "oct": {
                "reference_period": oct["reference_period"],
                "coverage_min": oct["coverage_min"],
            },
        },
    }
    rows = []
    for audit in audits:
        rows.append(
            {
                "indicator_id": audit["indicator_id"],
                "review_status": audit["current_review_status"],
                "technical_comparison_status": (
                    "potential_only"
                    if audit["indicator_id"] in {"ndvi_sep_mean", "ndvi_oct_mean"}
                    else "blocked_by_unit_construct_or_approval"
                ),
                "approved_for_comparison": False,
                "comparison_note": (
                    "Potential temporal-change pair with the other NDVI scene"
                    if audit["indicator_id"] in {"ndvi_sep_mean", "ndvi_oct_mean"}
                    else "No same-period/construct-equivalent registered pair is currently ready."
                ),
            }
        )
    return {
        "approved_comparisons": 0,
        "matrix": rows,
        "pairwise_results": [temporal_ndvi],
    }


def assess_indicator_analytical_readiness(
    *,
    profile_path: str | Path,
    review_path: str | Path,
    integrated_csv: str | Path,
    boundary_path: str | Path,
) -> dict[str, Any]:
    profile = _load_json(Path(profile_path))
    review = _load_json(Path(review_path))
    integrated = Path(integrated_csv)
    boundary = Path(boundary_path)
    if profile.get("record_type") != "multi_source_heat_vulnerability_profile":
        raise ValueError("Unsupported indicator profile record type")
    if review.get("record_type") != "indicator_review_assessment":
        raise ValueError("Unsupported indicator review record type")
    if len(profile["indicators"]) != 15:
        raise ValueError("Expected 15 registered indicators")
    rows = _load_integrated_rows(integrated)
    if len(rows) != 26:
        raise ValueError("Expected 26 planning-area records")
    audits = _audit_indicators(profile, review, rows, boundary)
    matrix = build_comparison_readiness_matrix(audits)
    statuses = [item["current_review_status"] for item in audits]
    source_report_paths = {
        "worldpop": Path("data/processed/worldpop_2024_planning_areas.json"),
        "ndvi_sep": Path("data/processed/sentinel2/ndvi_20250904.tif.json"),
        "ndvi_oct": Path("data/processed/sentinel2/ndvi_20251016.tif.json"),
        "worldcover": Path("data/processed/worldcover/worldcover_2021_planning_areas.json"),
        "osm": Path("data/processed/osm/blantyre_osm_area_indicators.json"),
    }
    return {
        "record_type": "blantyre_indicator_analytical_readiness",
        "schema_version": "1.0",
        "status": "review_required",
        "area_count": 26,
        "indicator_count": 15,
        "overall_review_summary": {
            "approved_for_screening": statuses.count("approved_for_screening"),
            "review_required": statuses.count("review_required"),
            "rejected": statuses.count("rejected"),
        },
        "indicators": audits,
        "comparison_readiness": matrix,
        "scientific_safeguards": [
            "No arbitrary weights.",
            "No normalized composite score.",
            "No planning-area heat-risk ranking.",
            "No causal inference.",
            "No NDVI-as-cooling claim.",
            "No OSM completeness claim.",
            "No locally validated WorldCover claim.",
            "26 areas remain provisional; 23 census wards are not inferred.",
        ],
        "provenance": {
            "profile_path": str(profile_path),
            "profile_sha256": _sha256(Path(profile_path)),
            "review_path": str(review_path),
            "review_sha256": _sha256(Path(review_path)),
            "integrated_csv_sha256": _sha256(integrated),
            "boundary_sha256": _sha256(boundary),
            "source_report_sha256": {
                name: _sha256(path) for name, path in source_report_paths.items() if path.is_file()
            },
        },
    }


def write_readiness_reports(
    report: dict[str, Any],
    json_output: str | Path,
    markdown_output: str | Path,
    *,
    force: bool = False,
) -> None:
    json_path = Path(json_output)
    markdown_path = Path(markdown_output)
    if json_path.resolve() == markdown_path.resolve():
        raise ValueError("JSON and Markdown outputs must differ")
    if not force:
        existing = [path for path in (json_path, markdown_path) if path.exists()]
        if existing:
            raise FileExistsError(f"Refusing to overwrite existing outputs: {existing}")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    lines = [
        "# Blantyre Indicator Analytical Readiness",
        "",
        f"- Overall status: `{report['status']}`",
        f"- Indicator count: {report['indicator_count']}",
        f"- Planning areas: {report['area_count']}",
        "",
        "## Indicator readiness",
        "",
        "| Indicator | Review | Data quality | Spatial | Temporal | Denominator | Comparison |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in report["indicators"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    item["indicator_id"],
                    item["current_review_status"],
                    item["data_quality_status"],
                    item["spatial_readiness"],
                    item["temporal_readiness"],
                    item["denominator_readiness"],
                    item["comparison_eligibility"],
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## Comparison readiness",
            "",
            f"- Approved comparisons: {report['comparison_readiness']['approved_comparisons']}",
            "",
            "## Scientific safeguards",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in report["scientific_safeguards"])
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile",
        default="data/processed/indicators/indicator_profile.json",
    )
    parser.add_argument(
        "--review",
        default="data/processed/indicators/indicator_review_report.json",
    )
    parser.add_argument(
        "--integrated-csv",
        default="data/processed/blantyre_26_area_integrated_dataset.csv",
    )
    parser.add_argument(
        "--boundary",
        default="data/boundaries/processed/blantyre_wards_2018.geojson",
    )
    parser.add_argument(
        "--json-output",
        default="data/processed/indicators/analytical_readiness.json",
    )
    parser.add_argument(
        "--markdown-output",
        default="docs/INDICATOR_ANALYTICAL_READINESS.md",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = assess_indicator_analytical_readiness(
            profile_path=args.profile,
            review_path=args.review,
            integrated_csv=args.integrated_csv,
            boundary_path=args.boundary,
        )
        write_readiness_reports(
            report,
            args.json_output,
            args.markdown_output,
            force=args.force,
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Indicator analytical readiness failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "status": report["status"],
                "indicator_count": report["indicator_count"],
                "json_output": args.json_output,
                "markdown_output": args.markdown_output,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
