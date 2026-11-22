"""Command-line validation for source catalogues and GeoJSON boundaries."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from heatadapt.catalogue import load_catalogue
from heatadapt.geojson import inspect_boundary_geojson, validate_boundary_geojson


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run a validation command and return a process exit code."""
    args = _parser().parse_args(argv)
    result: dict[str, object]
    try:
        if args.command == "catalogue":
            records = load_catalogue(args.path)
            result = {"valid": True, "dataset_count": len(records)}
        elif args.command == "inspect-geojson":
            inspection = inspect_boundary_geojson(
                args.path, id_field=args.id_field, name_field=args.name_field
            )
            result = {
                "valid_geojson_structure": True,
                "file_size_bytes": inspection.file_size_bytes,
                "sha256": inspection.sha256,
                "feature_count": inspection.feature_count,
                "geometry_types": list(inspection.geometry_types),
                "bounds_wgs84": inspection.bounds_wgs84,
                "unique_id_count": inspection.unique_id_count,
                "missing_id_count": inspection.missing_id_count,
                "missing_name_count": inspection.missing_name_count,
                "duplicate_ids": list(inspection.duplicate_ids),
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
