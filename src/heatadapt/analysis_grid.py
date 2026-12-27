"""Create reproducible projected analysis-grid templates from approved polygons."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any

import rasterio
from affine import Affine
from pyproj import CRS
from rasterio.crs import CRS as RioCRS


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_analysis_grid(
    boundary_path: str | Path,
    output_path: str | Path,
    *,
    target_crs: str,
    resolution_m: float,
    origin_x: float = 0.0,
    origin_y: float = 0.0,
    buffer_m: float = 0.0,
    force: bool = False,
) -> dict[str, object]:
    """Create a north-up grid snapped to a declared origin and resolution.

    The output is a grid template only. Its pixel values are not measurements.
    """
    import geopandas as gpd  # type: ignore[import-untyped]
    import numpy as np

    source = Path(boundary_path)
    output = Path(output_path)
    if not source.is_file():
        raise FileNotFoundError(source)
    if output.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite existing grid: {output}")
    if not math.isfinite(resolution_m) or resolution_m <= 0:
        raise ValueError("Grid resolution must be a finite positive number")
    if not math.isfinite(buffer_m) or buffer_m < 0:
        raise ValueError("Boundary buffer must be finite and non-negative")
    if not math.isfinite(origin_x) or not math.isfinite(origin_y):
        raise ValueError("Grid origin coordinates must be finite")

    crs = CRS.from_user_input(target_crs)
    if not crs.is_projected:
        raise ValueError("Analysis grid CRS must be projected")
    axes = crs.axis_info
    if len(axes) < 2 or any(
        axis.unit_conversion_factor is None
        or not math.isclose(axis.unit_conversion_factor, 1.0, rel_tol=0, abs_tol=1e-12)
        for axis in axes[:2]
    ):
        raise ValueError("Analysis grid CRS axes must use metres")

    frame = gpd.read_file(source)
    if frame.empty or frame.crs is None:
        raise ValueError("Boundary must be non-empty and declare its source CRS")
    if frame.geometry.isna().any() or frame.geometry.is_empty.any():
        raise ValueError("Boundary contains null or empty geometries")
    if not frame.geometry.is_valid.all():
        raise ValueError("Boundary contains invalid geometries")
    if not set(frame.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Boundary must contain Polygon or MultiPolygon features")

    projected = frame.to_crs(crs)
    geometry = projected.geometry.union_all()
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("Dissolved study-area geometry is empty or invalid")
    if buffer_m:
        geometry = geometry.buffer(buffer_m)
    min_x, min_y, max_x, max_y = geometry.bounds
    west = origin_x + math.floor((min_x - origin_x) / resolution_m) * resolution_m
    south = origin_y + math.floor((min_y - origin_y) / resolution_m) * resolution_m
    east = origin_x + math.ceil((max_x - origin_x) / resolution_m) * resolution_m
    north = origin_y + math.ceil((max_y - origin_y) / resolution_m) * resolution_m
    width = int(round((east - west) / resolution_m))
    height = int(round((north - south) / resolution_m))
    if width < 1 or height < 1:
        raise ValueError("Computed grid has zero width or height")

    transform = Affine(resolution_m, 0.0, west, 0.0, -resolution_m, north)
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.name}.", suffix=".tmp.tif", dir=output.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        profile: dict[str, Any] = {
            "driver": "GTiff",
            "height": height,
            "width": width,
            "count": 1,
            "dtype": "uint8",
            "crs": RioCRS.from_user_input(crs.to_string()),
            "transform": transform,
            "compress": "deflate",
        }
        with rasterio.open(temporary, "w", **profile) as dataset:
            dataset.write(np.ones((height, width), dtype="uint8"), 1)
            dataset.update_tags(
                role="analysis_grid_template_only",
                pixel_values="constant template marker; not an observation",
                boundary_sha256=_sha256(source),
                boundary_crs=str(frame.crs),
                target_crs=crs.to_string(),
                resolution_m=str(resolution_m),
                origin_x=str(origin_x),
                origin_y=str(origin_y),
                buffer_m=str(buffer_m),
                grid_alignment="floor/ceil snapped to declared origin",
            )
        os.replace(temporary, output)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    output_hash = _sha256(output)
    sidecar = output.with_suffix(output.suffix + ".json")
    report: dict[str, object] = {
        "record_type": "analysis_grid_template",
        "status": "created",
        "boundary_file": source.name,
        "boundary_sha256": _sha256(source),
        "output_file": output.name,
        "output_sha256": output_hash,
        "target_crs": crs.to_string(),
        "linear_units": "metres",
        "resolution_m": resolution_m,
        "origin": {"x": origin_x, "y": origin_y},
        "buffer_m": buffer_m,
        "bounds": {"west": west, "south": south, "east": east, "north": north},
        "width": width,
        "height": height,
        "pixel_count": width * height,
        "transform": list(transform)[:6],
        "grid_alignment": "floor/ceil snapped to declared origin",
        "boundary_feature_count": len(frame),
        "dissolved_boundary_sha256": hashlib.sha256(geometry.wkb).hexdigest(),
        "limitations": [
            "The raster is a grid template, not an analytical measurement.",
            "All template cells contain a constant marker value of 1.",
            "The boundary is used as a grid extent only; pixels are not clipped to the polygon.",
            "CRS suitability and resolution require documented study-specific justification.",
            "A buffer changes the processing extent and must be justified by the analyst.",
            "Grid creation does not establish boundary legal authority or positional accuracy.",
        ],
    }
    sidecar.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boundary", help="Approved polygon boundary dataset")
    parser.add_argument("output", help="Output analysis-grid template GeoTIFF")
    parser.add_argument(
        "--crs", required=True, help="Explicit projected metre-based CRS, e.g. EPSG:32736"
    )
    parser.add_argument("--resolution-m", required=True, type=float)
    parser.add_argument("--origin-x", type=float, default=0.0)
    parser.add_argument("--origin-y", type=float, default=0.0)
    parser.add_argument("--buffer-m", type=float, default=0.0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = create_analysis_grid(
            args.boundary,
            args.output,
            target_crs=args.crs,
            resolution_m=args.resolution_m,
            origin_x=args.origin_x,
            origin_y=args.origin_y,
            buffer_m=args.buffer_m,
            force=args.force,
        )
    except (OSError, ValueError) as error:
        parser.exit(1, f"Grid creation failed: {error}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
