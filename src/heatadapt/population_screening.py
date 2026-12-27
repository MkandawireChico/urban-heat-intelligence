"""Create an auditable population-weighted satellite LST screening table by area."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd  # type: ignore[import-untyped]

from heatadapt.population_weighted_lst import summarise_population_weighted_lst_by_area


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_json(path: Path, payload: dict[str, Any], *, force: bool) -> None:
    if path.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite existing report: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
        os.replace(temporary_name, path)
    except Exception:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def _atomic_csv(path: Path, rows: list[dict[str, Any]], *, force: bool) -> None:
    if path.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite existing table: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = list(rows[0]) if rows else []
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="raise")
            if columns:
                writer.writeheader()
                writer.writerows(rows)
        os.replace(temporary_name, path)
    except Exception:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def run_population_weighted_lst_screening(
    population_raster_path: str | Path,
    lst_raster_path: str | Path,
    area_boundary_path: str | Path,
    population_metadata_path: str | Path,
    csv_output_path: str | Path,
    report_output_path: str | Path,
    *,
    id_field: str,
    minimum_population_support_fraction: float,
    confirm_area_boundary_review: bool,
    source_boundary_path: str | Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Calculate area-level weighted LST with explicit support and provenance checks.

    The operator must confirm the planning-area boundary review. This is not a
    claim of legal authority or census-ward equivalence. Outputs remain
    screening-only and are not sorted into priority rankings.
    """
    population_path = Path(population_raster_path)
    lst_path = Path(lst_raster_path)
    boundary_path = Path(area_boundary_path)
    metadata_path = Path(population_metadata_path)
    csv_path = Path(csv_output_path)
    report_path = Path(report_output_path)

    if not confirm_area_boundary_review:
        raise ValueError("Explicit area-boundary review confirmation is required before screening")
    if (
        not math.isfinite(minimum_population_support_fraction)
        or not 0 < minimum_population_support_fraction <= 1
    ):
        raise ValueError("Minimum population support fraction must be in (0, 1]")
    input_paths = {
        population_path.resolve(),
        lst_path.resolve(),
        boundary_path.resolve(),
        metadata_path.resolve(),
    }
    output_paths = {csv_path.resolve(), report_path.resolve()}
    if len(output_paths) != 2 or output_paths.intersection(input_paths):
        raise ValueError("Output paths must be distinct from each other and all inputs")
    if not all(
        path.is_file() for path in (population_path, lst_path, boundary_path, metadata_path)
    ):
        raise FileNotFoundError(
            "Population, LST, boundary and population metadata files are required"
        )
    if not force and any(path.exists() for path in (csv_path, report_path)):
        raise FileExistsError("Screening output exists. Pass --force to replace it.")

    areas = gpd.read_file(boundary_path)
    if areas.empty:
        raise ValueError("Planning-area boundary contains no features")
    if id_field not in areas.columns:
        raise ValueError(f"ID field {id_field!r} is absent from the planning-area boundary")
    boundary_hash = _sha256(boundary_path)
    results = summarise_population_weighted_lst_by_area(
        population_path,
        lst_path,
        areas,
        id_field,
        population_metadata_path=metadata_path,
        boundary_file=source_boundary_path,
    )

    reviewed_rows: list[dict[str, Any]] = []
    for result in results:
        row = dict(result)
        support = row.get("population_support_fraction")
        if support is not None:
            if not isinstance(support, (int, float)) or not math.isfinite(float(support)):
                raise ValueError("Population support fraction must be finite or null")
            row["support_gate"] = (
                "meets_operator_threshold"
                if float(support) >= minimum_population_support_fraction
                else "below_operator_threshold"
            )
        else:
            row["support_gate"] = "not_assessable"
        row["screening_interpretation"] = "review_required"
        reviewed_rows.append(row)

    reviewed_rows.sort(key=lambda row: str(row[id_field]))
    report: dict[str, Any] = {
        "record_type": "population_weighted_satellite_lst_area_screening",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "status": "screening_only_review_required",
        "manual_area_boundary_review_confirmed": True,
        "area_boundary_file": boundary_path.name,
        "area_boundary_sha256": boundary_hash,
        "area_boundary_feature_count": len(areas),
        "area_id_field": id_field,
        "population_raster_file": population_path.name,
        "population_raster_sha256": _sha256(population_path),
        "population_metadata_file": metadata_path.name,
        "lst_raster_file": lst_path.name,
        "lst_raster_sha256": _sha256(lst_path),
        "minimum_population_support_fraction": minimum_population_support_fraction,
        "area_count": len(reviewed_rows),
        "areas_meeting_support_threshold": sum(
            row["support_gate"] == "meets_operator_threshold" for row in reviewed_rows
        ),
        "areas_below_support_threshold": sum(
            row["support_gate"] == "below_operator_threshold" for row in reviewed_rows
        ),
        "areas_not_assessable": sum(
            row["support_gate"] == "not_assessable" for row in reviewed_rows
        ),
        "table_file": csv_path.name,
        "areas": reviewed_rows,
        "limitations": [
            "Population-weighted LST is a spatial screening indicator, not personal exposure.",
            "Satellite land-surface temperature is not air temperature, indoor temperature or clinical heat risk.",
            "Population values are modelled estimates, not census counts.",
            "Area boundary review confirmation does not establish legal authority or census-ward equivalence.",
            "No ward crosswalk is inferred from matching labels or feature counts.",
            "Population support is reported explicitly; missing values are never replaced with zero.",
            "The operator-selected support threshold is a screening rule, not a statistical confidence interval.",
            "No priority ranking, causal effect, intervention benefit or health outcome is estimated.",
            "Results require geographic, data and scientific review before policy-facing use.",
        ],
    }
    _atomic_csv(csv_path, reviewed_rows, force=force)
    _atomic_json(report_path, report, force=force)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--population-raster", required=True, type=Path)
    parser.add_argument("--lst-raster", required=True, type=Path)
    parser.add_argument("--area-boundary", required=True, type=Path)
    parser.add_argument("--population-metadata", required=True, type=Path)
    parser.add_argument("--id-field", required=True)
    parser.add_argument("--csv-output", required=True, type=Path)
    parser.add_argument("--report-output", required=True, type=Path)
    parser.add_argument("--minimum-population-support-fraction", required=True, type=float)
    parser.add_argument("--source-boundary", type=Path)
    parser.add_argument(
        "--confirm-area-boundary-review",
        action="store_true",
        help="Confirm manual review of the supplied planning-area boundary and its intended use.",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = run_population_weighted_lst_screening(
            args.population_raster,
            args.lst_raster,
            args.area_boundary,
            args.population_metadata,
            args.csv_output,
            args.report_output,
            id_field=args.id_field,
            minimum_population_support_fraction=args.minimum_population_support_fraction,
            confirm_area_boundary_review=args.confirm_area_boundary_review,
            source_boundary_path=args.source_boundary,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Population-weighted LST screening failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "status": result["status"],
                "area_count": result["area_count"],
                "areas_meeting_support_threshold": result["areas_meeting_support_threshold"],
                "areas_below_support_threshold": result["areas_below_support_threshold"],
                "areas_not_assessable": result["areas_not_assessable"],
                "csv_output": str(args.csv_output),
                "report_output": str(args.report_output),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
