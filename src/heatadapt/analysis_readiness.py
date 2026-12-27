"""Conservative pre-analysis compatibility and spatial-support assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.errors import WindowError  # type: ignore[import-untyped]
from rasterio.features import geometry_mask
from rasterio.windows import Window, from_bounds
from shapely.geometry import mapping


def _sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _same_grid(reference: Any, candidate: Any) -> bool:
    return (
        reference.crs == candidate.crs
        and reference.width == candidate.width
        and reference.height == candidate.height
        and reference.transform == candidate.transform
    )


def assess_analysis_readiness(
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
    """Assess exact grid compatibility, provenance and per-area valid support.

    This is a screening report. It does not approve source authority or fitness.
    """
    import geopandas as gpd  # type: ignore[import-untyped]

    paths = [
        grid_path,
        boundary_path,
        population_path,
        population_sidecar_path,
        lst_path,
        lst_sidecar_path,
        lst_coverage_path,
    ]
    missing = [str(path) for path in paths if not Path(path).is_file()]
    if missing:
        raise FileNotFoundError(f"Required readiness inputs are missing: {missing}")

    with Path(population_sidecar_path).open(encoding="utf-8") as stream:
        population_sidecar = json.load(stream)
    with Path(lst_sidecar_path).open(encoding="utf-8") as stream:
        lst_sidecar = json.load(stream)
    if not isinstance(population_sidecar, dict) or not isinstance(lst_sidecar, dict):
        raise ValueError("Population and LST sidecars must contain JSON objects")

    population_metadata = population_sidecar.get("metadata")
    population_alignment = population_sidecar.get("alignment")
    if not isinstance(population_metadata, dict) or not isinstance(population_alignment, dict):
        raise ValueError("Aligned population sidecar lacks metadata/alignment records")
    if population_metadata.get("file_sha256") != _sha256(population_path):
        raise ValueError("Population sidecar checksum does not match aligned population raster")
    if population_alignment.get("output_sha256") != _sha256(population_path):
        raise ValueError("Population alignment output checksum is stale")
    if population_alignment.get("target_grid_sha256") != _sha256(grid_path):
        raise ValueError("Population alignment was prepared against a different grid")
    if lst_sidecar.get("target_grid_sha256") != _sha256(grid_path):
        raise ValueError("LST aggregation was prepared against a different grid")
    if lst_sidecar.get("output_lst_sha256") != _sha256(lst_path):
        raise ValueError("LST sidecar checksum does not match aggregated LST")
    if lst_sidecar.get("output_coverage_sha256") != _sha256(lst_coverage_path):
        raise ValueError("LST coverage sidecar checksum does not match coverage raster")

    areas = gpd.read_file(boundary_path)
    if areas.empty or areas.crs is None:
        raise ValueError("Boundary must be non-empty and declare a CRS")
    if id_field not in areas.columns:
        raise ValueError(f"Boundary ID field is missing: {id_field}")
    if areas[id_field].isna().any() or areas[id_field].astype(str).duplicated().any():
        raise ValueError("Boundary IDs must be non-null and unique")
    if (
        areas.geometry.isna().any()
        or areas.geometry.is_empty.any()
        or not areas.geometry.is_valid.all()
    ):
        raise ValueError("Boundary contains null, empty or invalid geometries")
    if not set(areas.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Boundary must contain Polygon or MultiPolygon features")

    with (
        rasterio.open(grid_path) as grid,
        rasterio.open(population_path) as population,
        rasterio.open(lst_path) as lst,
        rasterio.open(lst_coverage_path) as coverage,
    ):
        if any(dataset.crs is None for dataset in (grid, population, lst, coverage)):
            raise ValueError("Grid and all analysis rasters must declare CRS")
        compatibility = {
            "population": _same_grid(grid, population),
            "landsat_lst": _same_grid(grid, lst),
            "landsat_valid_fraction": _same_grid(grid, coverage),
        }
        if not all(compatibility.values()):
            raise ValueError(f"Raster grids do not exactly match the template: {compatibility}")
        if population.count != 1 or lst.count != 1 or coverage.count != 1:
            raise ValueError("Population, LST and coverage rasters must each be single-band")
        if population.tags(1).get("units") != "people_per_cell":
            raise ValueError("Population raster must declare units=people_per_cell")
        lst_tags = lst.tags(1)
        if (
            lst_tags.get("units") != "degrees_Celsius"
            or lst_tags.get("quantity") != "satellite_land_surface_temperature"
        ):
            raise ValueError("LST raster must declare Celsius satellite surface temperature")
        if coverage.tags(1).get("units") != "fraction":
            raise ValueError("LST coverage raster must declare units=fraction")

        projected_areas = areas.to_crs(grid.crs)
        reports: list[dict[str, Any]] = []
        for _, area in projected_areas.iterrows():
            geometry = area.geometry
            minx, miny, maxx, maxy = geometry.bounds
            window = from_bounds(minx, miny, maxx, maxy, transform=grid.transform)
            window = window.round_offsets().round_lengths()
            try:
                window = window.intersection(Window(0, 0, grid.width, grid.height))
            except WindowError:
                window = Window(0, 0, 0, 0)
            if window.width <= 0 or window.height <= 0:
                reports.append(
                    {
                        "area_id": str(area[id_field]),
                        "status": "hold",
                        "reason": "outside_analysis_grid",
                        "grid_cells": 0,
                        "population_valid_cells": 0,
                        "lst_valid_cells": 0,
                        "lst_mean_valid_fraction": None,
                    }
                )
                continue
            shape = (int(window.height), int(window.width))
            inside = geometry_mask(
                [mapping(geometry)],
                out_shape=shape,
                transform=grid.window_transform(window),
                invert=True,
                all_touched=False,
            )
            pop_values = population.read(1, window=window, masked=True)
            lst_values = lst.read(1, window=window, masked=True)
            coverage_values = coverage.read(1, window=window, masked=True)
            pop_data = np.asarray(pop_values.data, dtype=np.float64)
            lst_data = np.asarray(lst_values.data, dtype=np.float64)
            coverage_data = np.asarray(coverage_values.data, dtype=np.float64)
            pop_valid = inside & ~np.ma.getmaskarray(pop_values) & np.isfinite(pop_data)
            lst_valid = inside & ~np.ma.getmaskarray(lst_values) & np.isfinite(lst_data)
            fraction_valid = (
                inside & ~np.ma.getmaskarray(coverage_values) & np.isfinite(coverage_data)
            )
            fraction_valid &= (coverage_data > 0) & (coverage_data <= 1)
            cell_count = int(inside.sum())
            pop_count = int(pop_valid.sum())
            lst_count = int(lst_valid.sum())
            fraction_count = int(fraction_valid.sum())
            status = "ready_for_review" if cell_count and pop_count and lst_count else "hold"
            if status != "hold" and (
                pop_count < cell_count or lst_count < cell_count or fraction_count < cell_count
            ):
                status = "review_required"
            reports.append(
                {
                    "area_id": str(area[id_field]),
                    "status": status,
                    "grid_cells": cell_count,
                    "population_valid_cells": pop_count,
                    "population_valid_cell_fraction": pop_count / cell_count
                    if cell_count
                    else None,
                    "lst_valid_cells": lst_count,
                    "lst_valid_cell_fraction": lst_count / cell_count if cell_count else None,
                    "lst_cells_with_valid_source_support": fraction_count,
                    "mean_lst_source_valid_fraction": (
                        float(coverage_data[fraction_valid].mean()) if fraction_count else None
                    ),
                    "zero_population_cells": int(np.count_nonzero(pop_valid & (pop_data == 0))),
                    "interpretation": "Cell-centre inclusion; support counts are not population coverage or representativeness.",
                }
            )

        statuses = [item["status"] for item in reports]
        overall = (
            "hold"
            if not statuses or all(status == "hold" for status in statuses)
            else "review_required"
            if any(status != "ready_for_review" for status in statuses)
            else "ready_for_review"
        )
        return {
            "record_type": "analysis_grid_readiness_assessment",
            "overall_status": overall,
            "grid_sha256": _sha256(grid_path),
            "boundary_sha256": _sha256(boundary_path),
            "population_sha256": _sha256(population_path),
            "lst_sha256": _sha256(lst_path),
            "lst_coverage_sha256": _sha256(lst_coverage_path),
            "grid": {
                "crs": grid.crs.to_string(),
                "width": grid.width,
                "height": grid.height,
                "transform": list(grid.transform)[:6],
                "bounds": [
                    grid.bounds.left,
                    grid.bounds.bottom,
                    grid.bounds.right,
                    grid.bounds.top,
                ],
            },
            "exact_grid_compatibility": compatibility,
            "boundary_crs": str(areas.crs),
            "area_count": len(reports),
            "areas": reports,
            "limitations": [
                "This is a spatial compatibility and data-support screen, not approval for analysis.",
                "Valid cells use cell-centre inclusion and do not establish population coverage or representativeness.",
                "NoData is not interpreted as zero population or zero temperature.",
                "WorldPop values are modelled estimates, not census counts.",
                "Landsat values are satellite land-surface temperature, not air temperature or personal exposure.",
                "Boundary authority, positional accuracy, temporal comparability, units and analytical fitness require independent review.",
                "The report does not calculate equity, heat risk, health outcomes or intervention effects.",
            ],
        }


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
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    try:
        result = assess_analysis_readiness(
            args.grid,
            args.boundary,
            args.population,
            args.population_sidecar,
            args.lst,
            args.lst_sidecar,
            args.lst_coverage,
            id_field=args.id_field,
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        parser.exit(1, f"Analysis readiness assessment failed: {error}\n")
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 1 if result["overall_status"] in {"hold", "review_required"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
