"""Compile a provenance-linked planning-area analytical screening dataset."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any


def _sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compile_planning_area_dataset(
    grid_path: str | Path,
    boundary_path: str | Path,
    population_path: str | Path,
    population_sidecar_path: str | Path,
    lst_path: str | Path,
    lst_sidecar_path: str | Path,
    lst_coverage_path: str | Path,
    *,
    id_field: str,
) -> dict[str, Any]:
    """Join planning-area summaries only after spatial/provenance readiness checks.

    The output contains descriptive spatial indicators, not heat-risk or
    intervention-effect estimates. Missing metrics remain null.
    """
    import geopandas as gpd  # type: ignore[import-untyped]

    from heatadapt.analysis_readiness import assess_analysis_readiness
    from heatadapt.population_weighted_lst import (
        summarise_population_weighted_lst_by_area,
    )
    from heatadapt.zonal import (
        summarise_landsat_temperature_by_area,
        summarise_worldpop_population_by_area,
    )

    readiness = assess_analysis_readiness(
        grid_path,
        boundary_path,
        population_path,
        population_sidecar_path,
        lst_path,
        lst_sidecar_path,
        lst_coverage_path,
        id_field=id_field,
    )
    if readiness["overall_status"] == "hold":
        raise ValueError(
            "Spatial readiness returned hold; planning-area dataset compilation stopped"
        )

    areas = gpd.read_file(boundary_path)
    population = summarise_worldpop_population_by_area(
        population_path,
        areas,
        id_field,
        boundary_file=boundary_path,
        metadata_path=population_sidecar_path,
    )
    temperature = summarise_landsat_temperature_by_area(
        lst_path,
        areas,
        id_field,
        boundary_file=boundary_path,
    )
    weighted = summarise_population_weighted_lst_by_area(
        population_path,
        lst_path,
        areas,
        id_field,
        population_metadata_path=population_sidecar_path,
        boundary_file=boundary_path,
    )

    def index_rows(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        indexed: dict[str, dict[str, Any]] = {}
        for row in rows:
            key = str(row[id_field])
            if key in indexed:
                raise ValueError(f"Duplicate summary identifier: {key}")
            indexed[key] = row
        return indexed

    pop_by_id = index_rows(population)
    lst_by_id = index_rows(temperature)
    weighted_by_id = index_rows(weighted)
    readiness_by_id = {str(row["area_id"]): row for row in readiness["areas"]}
    identifiers = [str(value) for value in areas[id_field].tolist()]
    if not (
        set(identifiers)
        == set(pop_by_id)
        == set(lst_by_id)
        == set(weighted_by_id)
        == set(readiness_by_id)
    ):
        raise ValueError("Summary outputs do not contain exactly the boundary's unique area IDs")

    records: list[dict[str, Any]] = []
    for identifier in identifiers:
        pop = pop_by_id[identifier]
        lst = lst_by_id[identifier]
        weighted_lst = weighted_by_id[identifier]
        support = readiness_by_id[identifier]
        status = support["status"]
        if pop.get("status") in {"outside_raster", "no_valid_pixels", "no_raster_pixels"}:
            status = "hold"
        elif lst.get("status") in {"outside_raster", "no_valid_pixels", "no_raster_pixels"}:
            status = "hold"
        elif weighted_lst.get("status") in {
            "no_valid_population",
            "no_joint_valid_pixels",
            "zero_population_support",
            "no_raster_pixels",
        }:
            status = "hold"
        elif status != "hold" and (
            pop.get("status") != "review_required"
            or lst.get("status") != "review_required"
            or weighted_lst.get("status") != "review_required"
        ):
            status = "review_required"

        records.append(
            {
                id_field: identifier,
                "record_status": status,
                "population_estimate_people": pop.get("population_estimate_people"),
                "population_valid_pixels": pop.get("valid_pixels"),
                "population_valid_fraction": pop.get("valid_fraction"),
                "population_zero_pixels": pop.get("zero_population_pixels"),
                "lst_mean_celsius": lst.get("mean_celsius"),
                "lst_median_celsius": lst.get("median_celsius"),
                "lst_p10_celsius": lst.get("p10_celsius"),
                "lst_p90_celsius": lst.get("p90_celsius"),
                "lst_valid_pixels": lst.get("valid_pixels"),
                "lst_valid_fraction": lst.get("valid_fraction"),
                "lst_source_support_fraction": support.get("mean_lst_source_valid_fraction"),
                "population_weighted_lst_celsius": weighted_lst.get(
                    "population_weighted_lst_celsius"
                ),
                "represented_population_people": weighted_lst.get("represented_population_people"),
                "population_support_fraction": weighted_lst.get("population_support_fraction"),
                "joint_valid_pixels": weighted_lst.get("joint_valid_pixels"),
                "population_data_year": pop.get("data_year"),
                "population_source_product": pop.get("source_product"),
                "population_unit": "people_per_cell",
                "temperature_unit": "degrees_Celsius",
                "temperature_quantity": "satellite_land_surface_temperature",
                "population_missingness_status": pop.get("status"),
                "temperature_missingness_status": lst.get("status"),
                "weighted_temperature_status": weighted_lst.get("status"),
                "grid_support_status": support.get("status"),
            }
        )

    return {
        "record_type": "planning_area_analytical_screening_dataset",
        "geographic_unit": "planning_area",
        "ward_equivalence_confirmed": False,
        "schema_version": "1.0",
        "overall_status": readiness["overall_status"],
        "area_count": len(records),
        "area_id_field": id_field,
        "grid": readiness["grid"],
        "provenance": {
            "grid_sha256": _sha256(grid_path),
            "boundary_sha256": _sha256(boundary_path),
            "population_sha256": _sha256(population_path),
            "population_sidecar_sha256": _sha256(population_sidecar_path),
            "lst_sha256": _sha256(lst_path),
            "lst_sidecar_sha256": _sha256(lst_sidecar_path),
            "lst_coverage_sha256": _sha256(lst_coverage_path),
        },
        "records": records,
        "readiness_assessment": readiness,
        "limitations": [
            "Population values are modelled estimates, not census counts.",
            "Landsat values are satellite land-surface temperature, not air temperature, indoor temperature or personal exposure.",
            "Population-weighted LST is a spatial screening indicator, not an individual exposure or health-risk estimate.",
            "Planning-area summaries use cell-centre inclusion and do not allocate partial cells.",
            "NoData remains distinct from valid zero population; unavailable values remain null.",
            "Missingness and raster support can be spatially uneven and require review.",
            "Supplied polygons are treated as planning areas; ward status is not inferred from labels or feature count.",
            "A ready_for_review status is not scientific approval or policy endorsement.",
            "No causal cooling, intervention effectiveness, health outcome or equity conclusion is calculated.",
        ],
    }


def write_dataset(
    dataset: dict[str, Any],
    json_path: str | Path,
    csv_path: str | Path,
    *,
    force: bool = False,
) -> None:
    json_output, csv_output = Path(json_path), Path(csv_path)
    if json_output.resolve() == csv_output.resolve():
        raise ValueError("JSON and CSV outputs must be different files")
    existing = [path for path in (json_output, csv_output) if path.exists()]
    if existing and not force:
        raise FileExistsError(f"Refusing to overwrite existing outputs: {existing}")
    json_output.parent.mkdir(parents=True, exist_ok=True)
    csv_output.parent.mkdir(parents=True, exist_ok=True)
    records = dataset["records"]
    fields = list(records[0].keys()) if records else []
    json_temp = json_output.with_name(f".{json_output.name}.tmp")
    csv_temp = csv_output.with_name(f".{csv_output.name}.tmp")
    try:
        json_temp.write_text(json.dumps(dataset, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        with csv_temp.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            if fields:
                writer.writeheader()
                writer.writerows(records)
        json_temp.replace(json_output)
        csv_temp.replace(csv_output)
    finally:
        json_temp.unlink(missing_ok=True)
        csv_temp.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("grid")
    parser.add_argument("boundary")
    parser.add_argument("population")
    parser.add_argument("population_sidecar")
    parser.add_argument("lst")
    parser.add_argument("lst_sidecar")
    parser.add_argument("lst_coverage")
    parser.add_argument("--id-field", required=True)
    parser.add_argument("--json-output", required=True)
    parser.add_argument("--csv-output", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        dataset = compile_planning_area_dataset(
            args.grid,
            args.boundary,
            args.population,
            args.population_sidecar,
            args.lst,
            args.lst_sidecar,
            args.lst_coverage,
            id_field=args.id_field,
        )
        write_dataset(dataset, args.json_output, args.csv_output, force=args.force)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        parser.exit(1, f"Planning-area dataset compilation failed: {error}\n")
    print(
        json.dumps(
            {
                "record_type": dataset["record_type"],
                "overall_status": dataset["overall_status"],
                "area_count": dataset["area_count"],
                "json_output": args.json_output,
                "csv_output": args.csv_output,
            },
            indent=2,
        )
    )
    return 0 if dataset["overall_status"] == "ready_for_review" else 1


if __name__ == "__main__":
    raise SystemExit(main())
