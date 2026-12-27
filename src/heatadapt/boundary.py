"""Prepare a selected source layer as validated WGS84 GeoJSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from heatadapt.geojson import validate_boundary_geojson


def prepare_boundary_frame(frame: Any) -> Any:
    """Validate polygon features and convert a geospatial frame to EPSG:4326."""
    if frame.empty:
        raise ValueError("Selected boundary layer contains no features")
    if frame.crs is None:
        raise ValueError("Source layer has no CRS; do not guess its coordinate system")
    if frame.geometry.isna().any():
        raise ValueError("Selected boundary layer contains null geometries")
    if frame.geometry.is_empty.any():
        raise ValueError("Selected boundary layer contains empty geometries")
    if not frame.geometry.is_valid.all():
        raise ValueError("Selected boundary layer contains invalid geometries")
    allowed = {"Polygon", "MultiPolygon"}
    found = set(frame.geometry.geom_type.unique())
    if not found.issubset(allowed):
        raise ValueError(f"Only polygon geometries are supported; found {sorted(found)}")
    return frame.to_crs("EPSG:4326")


def convert_boundary_archive(
    source: str | Path,
    output: str | Path,
    layer: str,
) -> dict[str, object]:
    """Convert one explicitly selected vector layer from an archive to GeoJSON."""
    import geopandas as gpd  # type: ignore[import-untyped]

    source_path = Path(source)
    output_path = Path(output)
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    if not layer.strip():
        raise ValueError("An explicit source layer name is required")

    frame = gpd.read_file(source_path, layer=layer)
    prepared = prepare_boundary_frame(frame)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    prepared.to_file(output_path, driver="GeoJSON", index=False)
    summary = validate_boundary_geojson(output_path)
    return {
        "source": str(source_path),
        "source_layer": layer,
        "output": str(output_path),
        "source_crs": str(frame.crs),
        "output_crs": "EPSG:4326",
        "feature_count": summary.feature_count,
        "geometry_types": list(summary.geometry_types),
        "bounds": list(summary.bounds),
    }


def main() -> None:
    """List source archive layers or convert one explicitly selected layer."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Source ZIP archive or vector file")
    parser.add_argument("--list-layers", action="store_true")
    parser.add_argument("--layer", help="Exact source layer name to convert")
    parser.add_argument("--output", help="Destination GeoJSON path")
    args = parser.parse_args()

    import geopandas as gpd

    if args.list_layers:
        for name in gpd.list_layers(args.source)["name"].tolist():
            print(name)
        return
    if not args.layer or not args.output:
        parser.error("--layer and --output are required unless --list-layers is used")
    print(json.dumps(convert_boundary_archive(args.source, args.output, args.layer), indent=2))


if __name__ == "__main__":
    main()


def inspect_polygon_partition(
    frame: Any,
    id_field: str,
    *,
    study_area: Any | None = None,
) -> dict[str, object]:
    """Measure polygon overlaps and, when supplied, gaps against a study-area extent.

    Areas are measured in the global equal-area CRS EPSG:6933. This is a
    structural diagnostic only; it does not establish legal authority or
    positional accuracy.
    """
    if frame.empty:
        raise ValueError("Boundary layer contains no features")
    if frame.crs is None:
        raise ValueError("Boundary layer must declare a CRS")
    if id_field not in frame.columns:
        raise ValueError(f"ID field {id_field!r} is missing")
    identifiers = frame[id_field]
    if identifiers.isna().any():
        raise ValueError("Boundary identifiers must not be null")
    if identifiers.astype(str).duplicated().any():
        raise ValueError("Boundary identifiers must be unique")
    if frame.geometry.isna().any() or frame.geometry.is_empty.any():
        raise ValueError("Boundary layer contains null or empty geometries")
    if not frame.geometry.is_valid.all():
        raise ValueError("Boundary layer contains invalid geometries")
    if not set(frame.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Boundary layer must contain only Polygon or MultiPolygon features")

    equal_area = frame.to_crs("EPSG:6933")
    geometries = equal_area.geometry.tolist()
    names = identifiers.astype(str).tolist()
    overlaps: list[dict[str, str | float]] = []
    for left_index, left in enumerate(geometries):
        for right_index in range(left_index + 1, len(geometries)):
            intersection_area = float(left.intersection(geometries[right_index]).area)
            if intersection_area > 0:
                overlaps.append(
                    {
                        "left_id": names[left_index],
                        "right_id": names[right_index],
                        "overlap_area_m2": intersection_area,
                    }
                )

    union = equal_area.geometry.union_all()
    summed_area = float(sum(geometry.area for geometry in geometries))
    union_area = float(union.area)
    result: dict[str, object] = {
        "record_type": "polygon_partition_diagnostics",
        "feature_count": len(geometries),
        "measurement_crs": "EPSG:6933",
        "measurement_method": "Planar area after transformation to global equal-area CRS.",
        "feature_area_sum_m2": summed_area,
        "union_area_m2": union_area,
        "overlap_area_excess_m2": max(0.0, summed_area - union_area),
        "overlap_pair_count": len(overlaps),
        "overlap_pairs": overlaps,
        "study_area_comparison": None,
        "limitations": [
            "Positive-area intersections are reported; shared boundaries are not overlaps.",
            "Gaps cannot be inferred without an independently supplied study-area extent.",
            "Area measurements do not establish boundary authority or positional accuracy.",
            "Small slivers can arise from source precision and digitising differences.",
        ],
    }
    if study_area is not None:
        if study_area.crs is None:
            raise ValueError("Study-area extent must declare a CRS")
        if study_area.empty or study_area.geometry.isna().any():
            raise ValueError("Study-area extent must contain non-null geometries")
        if study_area.geometry.is_empty.any() or not study_area.geometry.is_valid.all():
            raise ValueError("Study-area extent contains empty or invalid geometries")
        extent = study_area.to_crs("EPSG:6933").geometry.union_all()
        gap_area = float(extent.difference(union).area)
        outside_area = float(union.difference(extent).area)
        extent_area = float(extent.area)
        result["study_area_comparison"] = {
            "extent_area_m2": extent_area,
            "covered_area_within_extent_m2": float(union.intersection(extent).area),
            "gap_area_m2": gap_area,
            "outside_area_m2": outside_area,
            "coverage_fraction": (
                float(union.intersection(extent).area / extent_area) if extent_area > 0 else None
            ),
            "extent_feature_count": len(study_area),
        }
    return result
