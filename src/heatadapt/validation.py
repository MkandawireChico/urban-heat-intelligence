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
            summary = inspect_boundary_geojson(
                args.path, id_field=args.id_field, name_field=args.name_field
            )
            result = {
                "valid_geojson_structure": True,
                "file_size_bytes": summary.file_size_bytes,
                "sha256": summary.sha256,
                "feature_count": summary.feature_count,
                "geometry_types": list(summary.geometry_types),
                "bounds_wgs84": summary.bounds_wgs84,
                "unique_id_count": summary.unique_id_count,
                "missing_id_count": summary.missing_id_count,
                "missing_name_count": summary.missing_name_count,
                "duplicate_ids": list(summary.duplicate_ids),
                "limitations": [
                    "Structural validation does not establish topology, positional accuracy "
                    "or administrative authority.",
                    "Identifier and name checks use the selected fields only.",
                ],
            }
        else:
            summary = validate_boundary_geojson(args.path)
            result = {
                "valid": True,
                "feature_count": summary.feature_count,
                "geometry_types": list(summary.geometry_types),
                "bounds_wgs84": summary.bounds,
            }
    except (OSError, ValueError) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
