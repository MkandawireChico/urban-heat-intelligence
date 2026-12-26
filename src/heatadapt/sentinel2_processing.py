"""Windowed Sentinel-2 L2A NDVI processing with SCL quality masking."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT  # type: ignore[import-untyped]

OUTPUT_NODATA = -9999.0
# Exclude no-data, saturated/defective, cloud shadow, unclassified, clouds,
# cirrus and snow/ice. Retain vegetation, bare-soil and water classes.
EXCLUDED_SCL_CLASSES = (0, 1, 2, 3, 7, 8, 9, 10, 11)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def process_sentinel2_ndvi(
    scene_dir: str | Path,
    output_path: str | Path,
    *,
    minimum_valid_pixel_fraction: float = 0.0,
    force: bool = False,
) -> dict[str, Any]:
    """Calculate NDVI from B08/B04 and mask invalid pixels using SCL classes."""
    source = Path(scene_dir)
    output = Path(output_path)
    report_path = output.with_suffix(output.suffix + ".json")
    if not 0 <= minimum_valid_pixel_fraction <= 1:
        raise ValueError("minimum_valid_pixel_fraction must be between 0 and 1")
    if not source.is_dir():
        raise FileNotFoundError(source)
    if not force and (output.exists() or report_path.exists()):
        raise FileExistsError(f"Output exists: {output}; pass --force to replace it")
    assets = {
        "B04": source / "red_b04.tif",
        "B08": source / "nir_b08.tif",
        "SCL": source / "scene_classification_scl.tif",
    }
    metadata_path = source / "scene_metadata.json"
    missing = [path.name for path in (*assets.values(), metadata_path) if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing Sentinel-2 inputs: {', '.join(missing)}")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("record_type") != "sentinel2_scene_asset_download" or not isinstance(
        metadata.get("scene"), dict
    ):
        raise ValueError("Scene metadata is not a Sentinel-2 asset-download record")
    scene_id = metadata["scene"].get("item_id")
    if not isinstance(scene_id, str) or not scene_id.strip():
        raise ValueError("Sentinel-2 metadata requires a scene item ID")
    input_hashes = {key: _sha256(path) for key, path in assets.items()}
    for key, path in assets.items():
        record = metadata.get("assets", {}).get(key)
        if (
            not isinstance(record, dict)
            or record.get("file") != path.name
            or record.get("sha256") != input_hashes[key]
        ):
            raise ValueError(f"Sentinel-2 metadata does not verify {path.name}")

    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.stem}.", suffix=".tmp.tif", dir=output.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    total = valid = masked = 0
    ndvi_min: float | None = None
    ndvi_max: float | None = None
    try:
        with (
            rasterio.open(assets["B04"]) as red,
            rasterio.open(assets["B08"]) as nir,
            rasterio.open(assets["SCL"]) as scl,
        ):
            if red.count != 1 or nir.count != 1 or scl.count != 1:
                raise ValueError("B04, B08 and SCL assets must each contain one band")
            if red.crs is None or nir.crs is None or scl.crs is None:
                raise ValueError("All Sentinel-2 assets must declare a CRS")
            if (
                red.crs != nir.crs
                or red.width != nir.width
                or red.height != nir.height
                or red.transform != nir.transform
            ):
                raise ValueError("B04 and B08 must share an identical grid")
            if red.dtypes[0] not in {"uint16", "int16"} or nir.dtypes[0] not in {"uint16", "int16"}:
                raise ValueError("B04 and B08 must use 16-bit integer reflectance values")
            if scl.dtypes[0] not in {"uint8", "uint16", "int16"}:
                raise ValueError("SCL must use an integer classification type")
            red_scale, nir_scale = float(red.scales[0]), float(nir.scales[0])
            red_offset, nir_offset = float(red.offsets[0]), float(nir.offsets[0])
            if (
                not all(
                    math.isfinite(value) for value in (red_scale, nir_scale, red_offset, nir_offset)
                )
                or red_scale <= 0
                or nir_scale <= 0
            ):
                raise ValueError(
                    "B04 and B08 reflectance scale/offset metadata must be finite "
                    "with positive scales"
                )
            profile = red.profile.copy()
            profile.update(
                driver="GTiff",
                count=1,
                dtype="float32",
                nodata=OUTPUT_NODATA,
                compress="deflate",
                predictor=3,
                tiled=(red.width >= 16 and red.height >= 16),
                BIGTIFF="IF_SAFER",
            )
            with WarpedVRT(
                scl,
                crs=red.crs,
                transform=red.transform,
                width=red.width,
                height=red.height,
                resampling=Resampling.nearest,
            ) as aligned_scl:
                with rasterio.open(temporary, "w", **profile) as destination:
                    for _, window in red.block_windows(1):
                        red_data = red.read(1, window=window, masked=True)
                        nir_data = nir.read(1, window=window, masked=True)
                        scl_data = aligned_scl.read(1, window=window, masked=True)
                        red_values = (
                            np.asarray(red_data.data, dtype=np.float64) * red_scale + red_offset
                        )
                        nir_values = (
                            np.asarray(nir_data.data, dtype=np.float64) * nir_scale + nir_offset
                        )
                        classes = np.asarray(scl_data.data, dtype=np.int16)
                        denominator = nir_values + red_values
                        invalid = (
                            np.ma.getmaskarray(red_data)
                            | np.ma.getmaskarray(nir_data)
                            | np.ma.getmaskarray(scl_data)
                            | np.isin(classes, EXCLUDED_SCL_CLASSES)
                            | ~np.isfinite(red_values)
                            | ~np.isfinite(nir_values)
                            | (red_values < 0)
                            | (nir_values < 0)
                            | (denominator <= 0)
                        )
                        values = np.zeros(red_values.shape, dtype=np.float64)
                        np.divide(nir_values - red_values, denominator, out=values, where=~invalid)
                        invalid |= ~np.isfinite(values) | (values < -1.0001) | (values > 1.0001)
                        values = np.clip(values, -1.0, 1.0)
                        output_values = np.where(invalid, OUTPUT_NODATA, values).astype(np.float32)
                        destination.write(output_values, 1, window=window)
                        count = int(output_values.size)
                        accepted = int((~invalid).sum())
                        total += count
                        valid += accepted
                        masked += count - accepted
                        if accepted:
                            chunk = values[~invalid]
                            low, high = float(chunk.min()), float(chunk.max())
                            ndvi_min = low if ndvi_min is None else min(ndvi_min, low)
                            ndvi_max = high if ndvi_max is None else max(ndvi_max, high)
            if total == 0:
                raise ValueError("Sentinel-2 scene contains no pixels")
            valid_fraction = valid / total
            if valid_fraction < minimum_valid_pixel_fraction:
                raise ValueError(
                    f"Valid-pixel fraction {valid_fraction:.4f} is below required "
                    f"{minimum_valid_pixel_fraction:.4f}"
                )
        with rasterio.open(temporary, "r+") as destination:
            destination.update_tags(
                1,
                quantity="sentinel2_ndvi",
                units="unitless",
                source_scene_id=scene_id,
                source_collection="sentinel-2-l2a",
                scl_mask="excluded classes: " + ",".join(map(str, EXCLUDED_SCL_CLASSES)),
                red_reflectance_scale=str(red_scale),
                red_reflectance_offset=str(red_offset),
                nir_reflectance_scale=str(nir_scale),
                nir_reflectance_offset=str(nir_offset),
            )
        temporary.replace(output)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    report: dict[str, Any] = {
        "record_type": "sentinel2_ndvi_processing",
        "schema_version": "1.0",
        "status": "review_required" if valid else "hold_no_valid_pixels",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "scene": metadata["scene"],
        "source": {
            "collection": "sentinel-2-l2a",
            "scene_metadata_sha256": _sha256(metadata_path),
            "asset_sha256": input_hashes,
            "red_band": "B04",
            "nir_band": "B08",
            "scene_classification_band": "SCL",
            "reflectance_metadata": {
                "B04": {"scale": red_scale, "offset": red_offset},
                "B08": {"scale": nir_scale, "offset": nir_offset},
            },
        },
        "processing": {
            "index": "(B08 - B04) / (B08 + B04)",
            "output_file": output.name,
            "output_sha256": _sha256(output),
            "total_pixels": total,
            "valid_pixels": valid,
            "masked_pixels": masked,
            "valid_pixel_fraction": valid / total,
            "ndvi_minimum": ndvi_min,
            "ndvi_maximum": ndvi_max,
            "output_nodata": OUTPUT_NODATA,
            "scl_excluded_classes": list(EXCLUDED_SCL_CLASSES),
            "scl_resampling": "nearest",
            "reflectance_scaling": (
                "GDAL per-band scale and offset metadata applied before NDVI calculation"
            ),
        },
        "limitations": [
            (
                "NDVI measures spectral vegetation greenness, not tree canopy, "
                "species, biomass, shade or cooling."
            ),
            (
                "SCL masking is not a substitute for independent visual review "
                "of cloud, haze, shadow and edge artefacts."
            ),
            "The output is a single-scene index, not a seasonal vegetation baseline.",
            (
                "NDVI is not land-surface temperature, air temperature, personal "
                "exposure or clinical heat risk."
            ),
            "No land-cover class is inferred from NDVI.",
            "A valid-pixel fraction does not establish geographic representativeness.",
        ],
    }
    temporary_report = report_path.with_suffix(report_path.suffix + ".tmp")
    temporary_report.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    temporary_report.replace(report_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--minimum-valid-pixel-fraction", type=float, default=0.0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = process_sentinel2_ndvi(
            args.scene_dir,
            args.output,
            minimum_valid_pixel_fraction=args.minimum_valid_pixel_fraction,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Sentinel-2 NDVI processing failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "output": str(args.output),
                "valid_pixel_fraction": result["processing"]["valid_pixel_fraction"],
                "status": result["status"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
