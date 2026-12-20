"""Run a provenance-checked city-wide population-weighted Landsat LST screen."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd  # type: ignore[import-untyped]

from heatadapt.analysis_grid import create_analysis_grid
from heatadapt.lst_alignment import aggregate_landsat_lst_to_grid
from heatadapt.population_alignment import align_population_raster_to_grid
from heatadapt.population_weighted_lst import summarise_population_weighted_lst_by_area


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json(path: Path, label: str) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"{label} not found: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} must contain a JSON object")
    return value


def run_citywide_population_weighted_lst(
    boundary_path: str | Path,
    population_raster_path: str | Path,
    population_metadata_path: str | Path,
    composite_report_path: str | Path,
    composite_raster_path: str | Path,
    output_dir: str | Path,
    report_path: str | Path,
    *,
    minimum_lst_valid_fraction: float,
    minimum_population_support_fraction: float,
    target_crs: str = "EPSG:32736",
    resolution_m: float = 100.0,
    buffer_m: float = 200.0,
    force: bool = False,
) -> dict[str, Any]:
    """Align WorldPop and reviewed LST to a 100 m grid and compute one city result.

    The input boundary must be explicitly labelled provisional. This command
    produces a city-wide screening statistic only. It does not create ward
    results because the available 26-polygon boundary is not reconciled with
    the 23 NSO 2018 census wards.
    """
    boundary = Path(boundary_path)
    population = Path(population_raster_path)
    population_metadata = Path(population_metadata_path)
    composite_report_file = Path(composite_report_path)
    composite_raster = Path(composite_raster_path)
    output_root = Path(output_dir)
    report_output = Path(report_path)
    if not math.isfinite(minimum_lst_valid_fraction) or not 0 < minimum_lst_valid_fraction <= 1:
        raise ValueError("minimum_lst_valid_fraction must be greater than 0 and at most 1")
    if (
        not math.isfinite(minimum_population_support_fraction)
        or not 0 < minimum_population_support_fraction <= 1
    ):
        raise ValueError("minimum_population_support_fraction must be greater than 0 and at most 1")
    if not math.isfinite(resolution_m) or resolution_m <= 0:
        raise ValueError("resolution_m must be finite and positive")
    if not math.isfinite(buffer_m) or buffer_m < 0:
        raise ValueError("buffer_m must be finite and non-negative")
    paths = [
        boundary,
        population,
        population_metadata,
        composite_report_file,
        composite_raster,
    ]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    if report_output.resolve() in {path.resolve() for path in paths}:
        raise ValueError("Report output must differ from every input file")
    if report_output.exists() and not force:
        raise FileExistsError(f"Output report already exists: {report_output}")

    boundary_metadata = _load_json(
        boundary.with_suffix(boundary.suffix + ".json"),
        "Provisional boundary metadata",
    )
    if not str(boundary_metadata.get("status", "")).startswith("provisional"):
        raise ValueError("Boundary metadata must explicitly identify a provisional boundary")

    population_sidecar = _load_json(population_metadata, "Population metadata")
    population_info = population_sidecar.get("metadata")
    population_request = population_sidecar.get("request")
    if (
        not isinstance(population_info, dict)
        or population_info.get("file_sha256") != _sha256(population)
    ):
        raise ValueError("Population metadata checksum does not match population raster")
    if not isinstance(population_request, dict) or population_request.get("layer") != "population":
        raise ValueError("Population sidecar must identify a population layer")
    boundary_source = boundary_metadata.get("source")
    if not isinstance(boundary_source, dict):
        raise ValueError("Boundary metadata must identify its source")
    source_boundary = population_sidecar.get("source_boundary")
    if (
        not isinstance(source_boundary, dict)
        or source_boundary.get("sha256") != _sha256(boundary)
    ):
        raise ValueError("Population sidecar boundary checksum does not match selected boundary")

    composite_report = _load_json(composite_report_file, "Reviewed Landsat composite report")
    if (
        composite_report.get("record_type") != "manually_reviewed_landsat_median_composite"
        or composite_report.get("status") != "review_required"
        or composite_report.get("manual_review_confirmed") is not True
    ):
        raise ValueError("Input composite report is not a manually reviewed Landsat composite")
    composite_info = composite_report.get("composite")
    if (
        not isinstance(composite_info, dict)
        or composite_info.get("median_sha256") != _sha256(composite_raster)
    ):
        raise ValueError("Composite report checksum does not match median LST raster")

    output_root.mkdir(parents=True, exist_ok=True)
    resolution_label = f"{resolution_m:g}".replace(".", "p")
    grid_path = output_root / f"blantyre_analysis_grid_{resolution_label}m.tif"
    aligned_population_path = output_root / f"worldpop_aligned_{resolution_label}m.tif"
    aligned_lst_path = output_root / f"landsat_lst_aligned_{resolution_label}m.tif"
    generated_paths = {
        grid_path.resolve(),
        grid_path.with_suffix(grid_path.suffix + ".json").resolve(),
        aligned_population_path.resolve(),
        aligned_population_path.with_suffix(aligned_population_path.suffix + ".json").resolve(),
        aligned_lst_path.resolve(),
        aligned_lst_path.with_name(f"{aligned_lst_path.stem}_valid_fraction{aligned_lst_path.suffix}").resolve(),
        aligned_lst_path.with_suffix(aligned_lst_path.suffix + ".json").resolve(),
    }
    if report_output.resolve() in generated_paths:
        raise ValueError("Report output must differ from all generated raster and sidecar paths")

    grid_report = create_analysis_grid(
        boundary,
        grid_path,
        target_crs=target_crs,
        resolution_m=resolution_m,
        buffer_m=buffer_m,
        force=force,
    )
    population_alignment = align_population_raster_to_grid(
        population,
        grid_path,
        aligned_population_path,
        population_metadata_path=population_metadata,
        boundary_file=boundary,
        force=force,
    )
    lst_alignment = aggregate_landsat_lst_to_grid(
        composite_raster,
        grid_path,
        aligned_lst_path,
        minimum_valid_fraction=minimum_lst_valid_fraction,
        force=force,
    )

    areas = gpd.read_file(boundary)
    if areas.empty or areas.crs is None:
        raise ValueError("Provisional boundary must contain features and declare a CRS")
    areas = areas.loc[areas.geometry.notna() & ~areas.geometry.is_empty].copy()
    if areas.empty:
        raise ValueError("Provisional boundary has no usable polygon geometry")
    areas = areas.dissolve().reset_index(drop=True)
    areas["study_area_id"] = "blantyre_city_2018_provisional"
    aligned_population_metadata = aligned_population_path.with_suffix(
        aligned_population_path.suffix + ".json"
    )
    area_results = summarise_population_weighted_lst_by_area(
        aligned_population_path,
        aligned_lst_path,
        areas,
        "study_area_id",
        population_metadata_path=aligned_population_metadata,
        boundary_file=boundary,
    )
    area_result = area_results[0] if area_results else None
    population_support = (
        area_result.get("population_support_fraction")
        if isinstance(area_result, dict)
        else None
    )
    if not isinstance(population_support, (int, float)) or not math.isfinite(population_support):
        final_status = "hold_no_valid_citywide_weighted_result"
    elif population_support < minimum_population_support_fraction:
        final_status = "hold_insufficient_population_support"
    elif area_result.get("status") == "review_required":
        final_status = "review_required"
    else:
        final_status = "hold_no_valid_citywide_weighted_result"
    report: dict[str, Any] = {
        "record_type": "provisional_citywide_population_weighted_lst_screen",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "status": final_status,
        "study_area": "Blantyre city-wide provisional extent",
        "boundary": {
            "file": boundary.name,
            "sha256": _sha256(boundary),
            "source": boundary_metadata.get("source"),
            "status": boundary_metadata.get("status"),
            "feature_count": boundary_source.get("feature_count"),
        },
        "population": {
            "file": population.name,
            "sha256": _sha256(population),
            "metadata_file": population_metadata.name,
            "data_source": population_info.get("data_source"),
            "year": population_request.get("year"),
            "interpretation": "modelled population estimates, not census counts",
        },
        "temperature": {
            "file": composite_raster.name,
            "sha256": _sha256(composite_raster),
            "composite_report": composite_report_file.name,
            "composite_report_sha256": _sha256(composite_report_file),
            "quantity": "satellite_land_surface_temperature",
            "units": "degrees_Celsius",
        },
        "grid": {
            "file": grid_path.name,
            "sha256": _sha256(grid_path),
            "crs": target_crs,
            "resolution_m": resolution_m,
            "buffer_m": buffer_m,
            "report": grid_report,
        },
        "population_alignment": population_alignment,
        "temperature_alignment": lst_alignment,
        "minimum_lst_valid_fraction": minimum_lst_valid_fraction,
        "minimum_population_support_fraction": minimum_population_support_fraction,
        "citywide_result": area_result,
        "limitations": [
            "The 2018 World Bank boundary is provisional and is not confirmed as the current legal or planning boundary.",
            "The source has 26 polygons; correspondence with the 23 NSO 2018 census wards is unresolved.",
            "No ward-level join, ranking or allocation is produced.",
            "WorldPop values are modelled estimates, not census counts.",
            "Population-weighted satellite LST is a spatial screening indicator, not personal, indoor or air-temperature exposure.",
            "This result is not a clinical heat-risk estimate, intervention cooling effect or causal impact.",
            "The selected LST composite still requires scientific and geographic approval before policy-facing use.",
        ],
    }
    report_output.parent.mkdir(parents=True, exist_ok=True)
    temporary = report_output.with_suffix(report_output.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(report_output)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="heatadapt-run-citywide-lst-screen",
        description="Align reviewed Landsat LST and WorldPop, then compute a city-wide screening statistic.",
    )
    parser.add_argument("--boundary", required=True, type=Path)
    parser.add_argument("--population", required=True, type=Path)
    parser.add_argument("--population-metadata", required=True, type=Path)
    parser.add_argument("--composite-report", required=True, type=Path)
    parser.add_argument("--composite-raster", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--report-output", required=True, type=Path)
    parser.add_argument("--minimum-lst-valid-fraction", type=float, required=True)
    parser.add_argument("--minimum-population-support-fraction", type=float, required=True)
    parser.add_argument("--target-crs", default="EPSG:32736")
    parser.add_argument("--resolution-m", type=float, default=100.0)
    parser.add_argument("--buffer-m", type=float, default=200.0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = run_citywide_population_weighted_lst(
            args.boundary,
            args.population,
            args.population_metadata,
            args.composite_report,
            args.composite_raster,
            args.output_dir,
            args.report_output,
            minimum_lst_valid_fraction=args.minimum_lst_valid_fraction,
            minimum_population_support_fraction=args.minimum_population_support_fraction,
            target_crs=args.target_crs,
            resolution_m=args.resolution_m,
            buffer_m=args.buffer_m,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"City-wide LST screening failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "success": True,
        "status": result["status"],
        "study_area": result["study_area"],
        "citywide_result": result["citywide_result"],
        "report": str(args.report_output),
    }, indent=2))
    return 0 if result["status"] == "review_required" else 2


if __name__ == "__main__":
    raise SystemExit(main())
