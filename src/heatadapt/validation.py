"""Command-line validation for source catalogues and GeoJSON boundaries."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from heatadapt.catalogue import load_catalogue
from heatadapt.geojson import inspect_boundary_geojson, validate_boundary_geojson
from heatadapt.tabular import inspect_csv


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="heatadapt-validate",
        description="Validate Urban Heat Intelligence project input files.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    catalogue_parser = subparsers.add_parser(
        "catalogue", help="Validate the JSON dataset catalogue"
    )
    catalogue_parser.add_argument("path", help="Path to catalogue.json")
    boundary_parser = subparsers.add_parser("boundary", help="Validate a GeoJSON boundary file")
    boundary_parser.add_argument("path", help="Path to a GeoJSON FeatureCollection")
    inspect_parser = subparsers.add_parser(
        "inspect-geojson", help="Inspect file hash, IDs, names and spatial structure"
    )
    inspect_parser.add_argument("path", help="Path to a GeoJSON FeatureCollection")
    inspect_parser.add_argument("--id-field", default="source_id")
    inspect_parser.add_argument("--name-field", default="ward_name")
    partition_parser = subparsers.add_parser(
        "inspect-boundary-partition",
        help="Measure polygon overlaps and optional gaps against a study-area extent",
    )
    partition_parser.add_argument("boundary", help="Polygon boundary dataset")
    partition_parser.add_argument("--id-field", default="source_id")
    partition_parser.add_argument(
        "--study-area",
        help="Optional independent polygon extent used to measure gaps and outside area",
    )
    partition_parser.add_argument("--output", help="Optional JSON report path")

    alignment_parser = subparsers.add_parser(
        "inspect-raster-boundary",
        help="Assess raster grid and planning-area spatial compatibility",
    )
    alignment_parser.add_argument("raster", help="Input raster path")
    alignment_parser.add_argument("boundary", help="Planning-area polygon dataset")
    alignment_parser.add_argument("--id-field", default="source_id")
    alignment_parser.add_argument("--output", help="Optional JSON report path")

    worldpop_parser = subparsers.add_parser(
        "inspect-worldpop-raster",
        help="Inspect WorldPop GeoTIFF bytes, grid, NoData and population values",
    )
    worldpop_parser.add_argument("path", help="Path to a WorldPop people-per-cell GeoTIFF")
    worldpop_parser.add_argument("--expected-total-population", type=float)
    worldpop_parser.add_argument(
        "--expected-bounds",
        nargs=4,
        type=float,
        metavar=("WEST", "SOUTH", "EAST", "NORTH"),
    )

    zonal_parser = subparsers.add_parser(
        "summarise-worldpop-by-area",
        help="Aggregate WorldPop people-per-cell estimates by polygon",
    )
    zonal_parser.add_argument("raster", help="WorldPop population GeoTIFF")
    zonal_parser.add_argument("boundary", help="Polygon GeoJSON or other GeoPandas-readable file")
    zonal_parser.add_argument("--id-field", default="source_id")
    zonal_parser.add_argument("--metadata-sidecar", help="Optional WorldPop raster JSON sidecar")
    zonal_parser.add_argument("--output", help="Optional JSON output path")
    composite_parser = subparsers.add_parser(
        "median-composite",
        help="Create a provenance-rich median composite from quality-masked rasters",
    )
    composite_parser.add_argument(
        "--inputs", nargs="+", required=True, help="At least two aligned single-band GeoTIFFs"
    )
    composite_parser.add_argument("--output", required=True, help="Median GeoTIFF output")
    composite_parser.add_argument(
        "--observation-count-output", required=True, help="Valid-observation count GeoTIFF"
    )
    composite_parser.add_argument(
        "--minimum-observations",
        type=int,
        default=1,
        help="Minimum valid scenes required per output pixel (default: 1)",
    )
    lst_zonal_parser = subparsers.add_parser(
        "summarise-lst-by-area",
        help="Summarise processed Landsat surface temperature by polygon",
    )
    lst_zonal_parser.add_argument("raster", help="Processed Celsius LST GeoTIFF")
    lst_zonal_parser.add_argument("boundary", help="Polygon GeoJSON or GeoPandas-readable file")
    lst_zonal_parser.add_argument("--id-field", default="source_id")
    lst_zonal_parser.add_argument(
        "--minimum-valid-fraction",
        type=float,
        help="Optional operator-selected coverage threshold between 0 and 1",
    )
    lst_zonal_parser.add_argument("--output", help="Optional JSON report path")
    weighted_lst_parser = subparsers.add_parser(
        "summarise-population-weighted-lst",
        help="Calculate population-weighted satellite LST on an exactly matched grid",
    )
    weighted_lst_parser.add_argument("population_raster", help="WorldPop people-per-cell GeoTIFF")
    weighted_lst_parser.add_argument("lst_raster", help="Processed Celsius Landsat LST GeoTIFF")
    weighted_lst_parser.add_argument("boundary", help="Planning-area polygon dataset")
    weighted_lst_parser.add_argument("--id-field", default="source_id")
    weighted_lst_parser.add_argument("--population-metadata-sidecar", required=True)
    weighted_lst_parser.add_argument("--output", help="Optional JSON report path")
    population_align_parser = subparsers.add_parser(
        "align-population-raster",
        help="Align WorldPop people-per-cell values to a projected target grid",
    )
    population_align_parser.add_argument("population_raster")
    population_align_parser.add_argument("target_grid", help="Raster providing the target grid")
    population_align_parser.add_argument("output", help="Aligned population GeoTIFF output")
    population_align_parser.add_argument("--population-metadata-sidecar", required=True)
    population_align_parser.add_argument(
        "--boundary", help="Optional source boundary file for checksum verification"
    )
    population_align_parser.add_argument("--force", action="store_true")
    lst_aggregate_parser = subparsers.add_parser(
        "aggregate-lst-to-grid",
        help="Aggregate quality-masked Landsat LST to a same-or-coarser analysis grid",
    )
    lst_aggregate_parser.add_argument("lst_raster", help="Processed Celsius Landsat LST GeoTIFF")
    lst_aggregate_parser.add_argument("target_grid", help="Projected analysis-grid GeoTIFF")
    lst_aggregate_parser.add_argument("output", help="Aggregated Celsius LST GeoTIFF")
    lst_aggregate_parser.add_argument(
        "--minimum-valid-fraction",
        type=float,
        help="Optional operator-selected minimum source-pixel support fraction",
    )
    lst_aggregate_parser.add_argument("--force", action="store_true")
    csv_parser = subparsers.add_parser(
        "inspect-csv", help="Inspect CSV structure, missingness and optional duplicate keys"
    )
    csv_parser.add_argument("path", help="Path to a CSV file")
    csv_parser.add_argument("--required-column", action="append", default=[])
    csv_parser.add_argument("--key-column", action="append", default=[])
    csv_parser.add_argument("--delimiter", choices=[",", ";", "tab", "|"])
    quality_parser = subparsers.add_parser(
        "compile-data-quality",
        help="Compile reviewed quality checks into one conservative assessment",
    )
    quality_parser.add_argument("manifest", help="JSON manifest containing reviewed checks")
    quality_parser.add_argument("--output", help="Optional JSON report path")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run a validation command and return a process exit code."""
    args = _parser().parse_args(argv)
    result: dict[str, object]
    exit_code = 0
    try:
        if args.command == "compile-data-quality":
            from heatadapt.data_quality import compile_assessment_file

            result = compile_assessment_file(args.manifest)
            if args.output:
                output_path = Path(args.output)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(
                    json.dumps(result, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
            if result["overall_status"] in {"hold", "review_required"}:
                exit_code = 1
        elif args.command == "catalogue":
            records = load_catalogue(args.path)
            result = {"valid": True, "dataset_count": len(records)}
        elif args.command == "inspect-boundary-partition":
            import geopandas as gpd  # type: ignore[import-untyped]

            from heatadapt.boundary import inspect_polygon_partition

            boundaries = gpd.read_file(args.boundary)
            extent = gpd.read_file(args.study_area) if args.study_area else None
            result = inspect_polygon_partition(
                boundaries,
                args.id_field,
                study_area=extent,
            )
            if args.output:
                output_path = Path(args.output)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(
                    json.dumps(result, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
        elif args.command == "inspect-csv":
            delimiters = {None: None, ",": ",", ";": ";", "tab": "\\t", "|": "|"}
            inspection = inspect_csv(
                args.path,
                required_columns=tuple(args.required_column),
                key_columns=tuple(args.key_column),
                delimiter=delimiters[args.delimiter],
            )
            result = {
                "valid_csv_structure": inspection.malformed_row_count == 0
                and not inspection.missing_required_columns
                and inspection.duplicate_key_count == 0,
                **inspection.to_dict(),
                "limitations": [
                    "Structural checks do not validate units, semantic correctness, "
                    "geographic identifiers or source authority.",
                    "Blank values are counted but are not imputed.",
                    "Duplicate-key checks apply only to rows with all selected "
                    "key fields populated.",
                ],
            }
            if result["valid_csv_structure"] is False:
                exit_code = 1


        elif args.command == "summarise-worldpop-by-area":
            import geopandas as gpd

            from heatadapt.zonal import summarise_worldpop_population_by_area

            areas = gpd.read_file(args.boundary)
            summaries = summarise_worldpop_population_by_area(
                args.raster,
                areas,
                args.id_field,
                boundary_file=args.boundary,
                metadata_path=args.metadata_sidecar,
            )
            result = {
                "record_type": "worldpop_population_by_area",
                "aggregation_method": (
                    "Sum of valid people-per-cell values whose cell centres fall "
                    "inside each polygon; no interpolation or partial-cell allocation."
                ),
                "area_count": len(summaries),
                "areas": summaries,
                "limitations": [
                    "Population values are modelled estimates, not census counts.",
                    "NoData is excluded and never imputed; zero-valued valid cells are retained.",
                    "A zero valid fraction does not mean zero population.",
                    "Overlapping polygons can count the same raster cells more than once.",
                    "The operation does not test boundary legal authority or positional accuracy.",
                    "Coverage is based on raster cell centres, not fractional polygon area.",
                    "Results require source, temporal, CRS and analytical fitness review.",
                ],
            }
            if args.output:
                output_path = Path(args.output)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(
                    json.dumps(result, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
        elif args.command == "aggregate-lst-to-grid":
            from heatadapt.lst_alignment import aggregate_landsat_lst_to_grid

            result = aggregate_landsat_lst_to_grid(
                args.lst_raster,
                args.target_grid,
                args.output,
                minimum_valid_fraction=args.minimum_valid_fraction,
                force=args.force,
            )
            if result["target_valid_pixels"] == 0:
                exit_code = 1
        elif args.command == "align-population-raster":
            from heatadapt.population_alignment import align_population_raster_to_grid

            result = align_population_raster_to_grid(
                args.population_raster,
                args.target_grid,
                args.output,
                population_metadata_path=args.population_metadata_sidecar,
                boundary_file=args.boundary,
                force=args.force,
            )
        elif args.command == "summarise-population-weighted-lst":
            import geopandas as gpd

            from heatadapt.population_weighted_lst import (
                summarise_population_weighted_lst_by_area,
            )

            areas = gpd.read_file(args.boundary)
            summaries = summarise_population_weighted_lst_by_area(
                args.population_raster,
                args.lst_raster,
                areas,
                args.id_field,
                population_metadata_path=args.population_metadata_sidecar,
                boundary_file=args.boundary,
            )
            result = {
                "record_type": "population_weighted_satellite_lst_screening",
                "weighting_method": (
                    "Sum of people-per-cell multiplied by Celsius LST divided by "
                    "the sum of represented people-per-cell values, over jointly valid "
                    "cell centres inside each polygon."
                ),
                "area_count": len(summaries),
                "areas": summaries,
                "limitations": [
                    "This is a population-weighted satellite surface-temperature indicator, "
                    "not personal exposure.",
                    "Satellite land-surface temperature is not air temperature or indoor "
                    "temperature.",
                    "The indicator is not a health-risk estimate or clinical outcome.",
                    "Population values are modelled people-per-cell estimates, not census counts.",
                    "Both rasters must have exactly matching CRS, dimensions and affine "
                    "transform.",
                    "NoData and non-finite cells are excluded; valid zero-population "
                    "cells are retained.",
                    "Population support fraction is based on modelled population in valid "
                    "raster cells, not measured population coverage.",
                    "No reprojection, resampling, interpolation, imputation or partial-cell "
                    "allocation is performed.",
                    "Cloud and QA masks can create spatially uneven missingness.",
                    "Source authority, temporal comparability, boundary fitness and "
                    "analytical suitability require review.",
                ],
            }
            if args.output:
                output_path = Path(args.output)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(
                    json.dumps(result, indent=2, sort_keys=True) + "\\n",
                    encoding="utf-8",
                )
            if any(
                area["status"] in {
                    "no_raster_pixels",
                    "no_valid_population",
                    "no_joint_valid_pixels",
                    "zero_population_support",
                }
                for area in summaries
            ):
                exit_code = 1
        elif args.command == "summarise-lst-by-area":
            import geopandas as gpd

            from heatadapt.zonal import summarise_landsat_temperature_by_area

            areas = gpd.read_file(args.boundary)
            summaries = summarise_landsat_temperature_by_area(
                args.raster,
                areas,
                args.id_field,
                boundary_file=args.boundary,
                minimum_valid_fraction=args.minimum_valid_fraction,
            )
            result = {
                "record_type": "landsat_lst_by_area",
                "summary_method": (
                    "Valid Celsius LST pixels whose cell centres fall inside each polygon; "
                    "no interpolation or partial-cell allocation."
                ),
                "area_count": len(summaries),
                "minimum_valid_fraction": args.minimum_valid_fraction,
                "areas": summaries,
                "limitations": [
                    (
                        "A coverage threshold is an operator-selected screening rule, "
                        "not a validation standard."
                    ),
                    (
                        "Satellite land-surface temperature is not air temperature "
                        "or personal exposure."
                    ),
                    "Valid pixel coverage describes raster support, not population coverage.",
                    "Cloud and QA masking can create spatially uneven missingness.",
                    (
                        "The operation does not validate boundary legal authority "
                        "or positional accuracy."
                    ),
                    "Area summaries require source, temporal, CRS and analytical fitness review.",
                ],
            }
            if args.output:
                output_path = Path(args.output)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(
                    json.dumps(result, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
        elif args.command == "median-composite":
            from heatadapt.composite import median_composite

            result = {
                "record_type": "landsat_median_composite",
                **median_composite(
                    args.inputs,
                    args.output,
                    args.observation_count_output,
                    minimum_observations=args.minimum_observations,
                ),
                "limitations": [
                    "Inputs must already be quality-masked and use the same grid and CRS.",
                    "The operation does not harmonise sensors or acquisition conditions.",
                    "Uneven acquisition dates and valid observation counts affect interpretation.",
                    "The result is satellite land-surface temperature, not air temperature "
                    "or personal exposure.",
                    "A median composite does not estimate intervention cooling effects.",
                ],
            }
        elif args.command == "inspect-raster-boundary":
            import geopandas as gpd  # type: ignore[import-untyped]

            from heatadapt.alignment import assess_raster_boundary_compatibility

            areas = gpd.read_file(args.boundary)
            result = assess_raster_boundary_compatibility(
                args.raster,
                areas,
                args.id_field,
            )
            if args.output:
                output_path = Path(args.output)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(
                    json.dumps(result, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
            if (
                result["alignment_status"] == "hold"
                or result["valid_data_assessment"] == "hold"
            ):
                exit_code = 1
        elif args.command == "inspect-worldpop-raster":
            from heatadapt.raster import inspect_worldpop_population_raster

            expected_bounds = (
                (
                    args.expected_bounds[0],
                    args.expected_bounds[1],
                    args.expected_bounds[2],
                    args.expected_bounds[3],
                )
                if args.expected_bounds is not None
                else None
            )
            raster_inspection = inspect_worldpop_population_raster(
                args.path,
                expected_total_population=args.expected_total_population,
                expected_bounds=expected_bounds,
            )
            result = {
                "valid_raster_structure": raster_inspection["valid_pixel_count"] > 0,
                "decision_gate": (
                    "review_required" if raster_inspection["valid_pixel_count"] > 0 else "hold"
                ),
                **raster_inspection,
                "limitations": [
                    "The checksum identifies file bytes; it does not authenticate the publisher.",
                    "EPSG:4326 metadata and coordinate bounds do not prove positional accuracy.",
                    "Population values are modelled people-per-cell estimates, not census counts.",
                    "NoData cells are excluded, not imputed. Valid zero cells remain in the sum.",
                    (
                        "No ward aggregation, reprojection, resampling or boundary "
                        "alignment was performed."
                    ),
                    (
                        "An expected-total difference is descriptive; no tolerance "
                        "threshold is assumed."
                    ),
                    (
                        "Source authority, licence compliance and fitness for a named "
                        "planning use require review."
                    ),
                ],
            }
            if result["valid_raster_structure"] is False:
                exit_code = 1
        elif args.command == "inspect-geojson":
            geojson_inspection = inspect_boundary_geojson(
                args.path, id_field=args.id_field, name_field=args.name_field
            )
            result = {
                "valid_geojson_structure": True,
                "file_size_bytes": geojson_inspection.file_size_bytes,
                "sha256": geojson_inspection.sha256,
                "feature_count": geojson_inspection.feature_count,
                "geometry_types": list(geojson_inspection.geometry_types),
                "bounds_wgs84": geojson_inspection.bounds_wgs84,
                "unique_id_count": geojson_inspection.unique_id_count,
                "missing_id_count": geojson_inspection.missing_id_count,
                "missing_name_count": geojson_inspection.missing_name_count,
                "duplicate_ids": list(geojson_inspection.duplicate_ids),
                "limitations": [
                    "Structural validation does not establish topology, positional accuracy "
                    "or administrative authority.",
                    "Identifier and name checks use the selected fields only.",
                ],
            }
        else:
            boundary_summary = validate_boundary_geojson(args.path)
            result = {
                "valid": True,
                "feature_count": boundary_summary.feature_count,
                "geometry_types": list(boundary_summary.geometry_types),
                "bounds_wgs84": boundary_summary.bounds,
            }
    except (OSError, ValueError) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
