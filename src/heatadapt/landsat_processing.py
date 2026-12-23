"""Windowed Landsat Collection 2 Level-2 surface-temperature processing."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]

ST_SCALE = 0.00341802
ST_OFFSET_K = 149.0
KELVIN_TO_CELSIUS = 273.15
ST_QA_SCALE_K = 0.01
QA_PIXEL_EXCLUDED_BITS = sum(1 << bit for bit in range(6))
QA_RADSAT_DROPPED_PIXEL_BIT = 1 << 9
QA_RADSAT_TERRAIN_OCCLUSION_BIT = 1 << 11
FILL_VALUE = 0
OUTPUT_NODATA = -9999.0


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def process_landsat_surface_temperature(
    scene_dir: str | Path,
    output_path: str | Path,
    *,
    maximum_uncertainty_kelvin: float = 2.0,
    force: bool = False,
) -> dict[str, Any]:
    """Convert ST_B10 to Celsius and apply pixel, dropped-pixel, terrain and uncertainty QA.

    Required files are lwir11.tif, qa_pixel.tif, qa_radsat.tif and st_qa.tif.
    The Planetary Computer STAC asset named lwir11 represents the Level-2
    surface-temperature band. For Landsat 8/9 Collection 2, QA_RADSAT bit 9
    flags dropped pixels and bit 11 flags terrain occlusion. Neither is a
    Band 10 saturation flag.
    ST_QA values are scaled by 0.01 K. Pixel-level QA is applied before output.
    """
    if not np.isfinite(maximum_uncertainty_kelvin) or maximum_uncertainty_kelvin <= 0:
        raise ValueError("maximum_uncertainty_kelvin must be a finite positive number")

    source_dir = Path(scene_dir)
    output = Path(output_path)
    metadata_path = output.with_suffix(output.suffix + ".json")
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Scene directory does not exist: {source_dir}")
    if not force and (output.exists() or metadata_path.exists()):
        raise FileExistsError(f"Output already exists: {output}. Pass --force to replace it.")

    assets = {
        "surface_temperature": source_dir / "lwir11.tif",
        "qa_pixel": source_dir / "qa_pixel.tif",
        "qa_radsat": source_dir / "qa_radsat.tif",
        "st_qa": source_dir / "st_qa.tif",
    }
    missing = [str(path.name) for path in assets.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Scene is missing required assets: {', '.join(missing)}")

    scene_metadata_path = source_dir / "scene_metadata.json"
    if not scene_metadata_path.is_file():
        raise FileNotFoundError(
            "scene_metadata.json is required to verify downloaded asset provenance"
        )
    scene_metadata = json.loads(scene_metadata_path.read_text(encoding="utf-8"))
    if (
        not isinstance(scene_metadata, dict)
        or scene_metadata.get("record_type") != "landsat_scene_asset_download"
        or not isinstance(scene_metadata.get("scene"), dict)
        or not isinstance(scene_metadata.get("assets"), dict)
    ):
        raise ValueError("scene_metadata.json is not a valid Landsat asset-download record")
    scene_record = scene_metadata["scene"]
    scene_id = scene_record.get("item_id")
    if not isinstance(scene_id, str) or not scene_id.strip():
        raise ValueError("scene metadata must contain a non-empty item_id")
    stac_asset_keys = {
        "surface_temperature": "lwir11",
        "qa_pixel": "qa_pixel",
        "qa_radsat": "qa_radsat",
        "st_qa": "qa",
    }
    source_hashes = {name: _sha256(path) for name, path in assets.items()}
    for name, asset_key in stac_asset_keys.items():
        record = scene_metadata["assets"].get(asset_key)
        if (
            not isinstance(record, dict)
            or record.get("file") != assets[name].name
            or record.get("sha256") != source_hashes[name]
        ):
            raise ValueError(
                f"scene metadata does not verify downloaded asset {assets[name].name}"
            )
    scene_metadata_hash = _sha256(scene_metadata_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output.stem}.", suffix=".tmp.tif", dir=output.parent
    )
    os.close(descriptor)
    temporary_output = Path(temporary_name)
    total_pixels = 0
    valid_pixels = 0
    masked_fill = 0
    masked_cloud_or_shadow = 0
    masked_saturation = 0
    masked_uncertainty = 0
    minimum_celsius: float | None = None
    maximum_celsius: float | None = None

    try:
        with (
            rasterio.open(assets["surface_temperature"]) as temperature,
            rasterio.open(assets["qa_pixel"]) as qa_pixel,
            rasterio.open(assets["qa_radsat"]) as qa_radsat,
            rasterio.open(assets["st_qa"]) as st_qa,
        ):
            datasets = (qa_pixel, qa_radsat, st_qa)
            if temperature.count != 1 or any(dataset.count != 1 for dataset in datasets):
                raise ValueError("All Landsat input assets must contain exactly one band")
            if temperature.crs is None:
                raise ValueError("Surface-temperature asset must declare a CRS")
            for name, dataset in zip(
                ("qa_pixel", "qa_radsat", "st_qa"), datasets, strict=True
            ):
                if (
                    dataset.crs != temperature.crs
                    or dataset.width != temperature.width
                    or dataset.height != temperature.height
                    or dataset.transform != temperature.transform
                ):
                    raise ValueError(f"{name} grid does not exactly match surface temperature")
            if temperature.dtypes[0] not in {"uint16", "int16"}:
                raise ValueError("Surface-temperature DN asset must use a 16-bit integer type")
            if any(dataset.dtypes[0] not in {"uint16", "int16"} for dataset in datasets):
                raise ValueError("QA assets must use 16-bit integer types")

            profile = temperature.profile.copy()
            profile.update(
                driver="GTiff",
                count=1,
                dtype="float32",
                nodata=OUTPUT_NODATA,
                compress="deflate",
                predictor=3,
                tiled=True,
                BIGTIFF="IF_SAFER",
            )
            with rasterio.open(temporary_output, "w", **profile) as destination:
                for _, window in temperature.block_windows(1):
                    raw = temperature.read(1, window=window, masked=True)
                    pixel_qa = qa_pixel.read(1, window=window, masked=True)
                    saturation_qa = qa_radsat.read(1, window=window, masked=True)
                    uncertainty_qa = st_qa.read(1, window=window, masked=True)

                    raw_values = np.asarray(raw.data, dtype=np.float64)
                    pixel_values = np.asarray(pixel_qa.data, dtype=np.uint16)
                    saturation_values = np.asarray(saturation_qa.data, dtype=np.uint16)
                    uncertainty_values = np.asarray(uncertainty_qa.data, dtype=np.float64)

                    fill = (
                        np.ma.getmaskarray(raw)
                        | (raw_values == FILL_VALUE)
                        | np.ma.getmaskarray(pixel_qa)
                        | ((pixel_values & 1) != 0)
                    )
                    contaminated = (
                        np.ma.getmaskarray(pixel_qa)
                        | ((pixel_values & QA_PIXEL_EXCLUDED_BITS) != 0)
                    )
                    radsat_invalid = (
                        np.ma.getmaskarray(saturation_qa)
                        | ((saturation_values & QA_RADSAT_DROPPED_PIXEL_BIT) != 0)
                        | ((saturation_values & QA_RADSAT_TERRAIN_OCCLUSION_BIT) != 0)
                    )
                    uncertainty = (
                        np.ma.getmaskarray(uncertainty_qa)
                        | ~np.isfinite(uncertainty_values)
                        | (uncertainty_values * ST_QA_SCALE_K > maximum_uncertainty_kelvin)
                    )
                    invalid = (
                        fill
                        | contaminated
                        | radsat_invalid
                        | uncertainty
                        | ~np.isfinite(raw_values)
                    )
                    kelvin = raw_values * ST_SCALE + ST_OFFSET_K
                    celsius = kelvin - KELVIN_TO_CELSIUS
                    invalid |= ~np.isfinite(celsius)
                    valid_celsius = celsius[~invalid]
                    if valid_celsius.size:
                        current_minimum = float(valid_celsius.min())
                        current_maximum = float(valid_celsius.max())
                        minimum_celsius = (
                            current_minimum
                            if minimum_celsius is None
                            else min(minimum_celsius, current_minimum)
                        )
                        maximum_celsius = (
                            current_maximum
                            if maximum_celsius is None
                            else max(maximum_celsius, current_maximum)
                        )
                    output_values = np.where(invalid, OUTPUT_NODATA, celsius).astype(
                        np.float32
                    )
                    destination.write(output_values, 1, window=window)

                    total_pixels += int(raw_values.size)
                    valid_pixels += int((~invalid).sum())
                    masked_fill += int(fill.sum())
                    masked_cloud_or_shadow += int((contaminated & ~fill).sum())
                    masked_saturation += int((radsat_invalid & ~fill & ~contaminated).sum())
                    masked_uncertainty += int(
                        (uncertainty & ~fill & ~contaminated & ~radsat_invalid).sum()
                    )
                destination.update_tags(
                    1,
                    units="degrees_Celsius",
                    quantity="satellite_land_surface_temperature",
                    source_product="Landsat Collection 2 Level-2 ST_B10",
                    scale_factor=str(ST_SCALE),
                    add_offset_kelvin=str(ST_OFFSET_K),
                    qa_pixel_excluded_bits="0,1,2,3,4,5",
                    qa_radsat_excluded_bits="9 (dropped pixel),11 (terrain occlusion)",
                    st_qa_scale_kelvin=str(ST_QA_SCALE_K),
                    maximum_st_qa_uncertainty_kelvin=str(maximum_uncertainty_kelvin),
                    nodata_value=str(OUTPUT_NODATA),
                    acquired_at=str(scene_record.get("acquired_at") or "not_recorded"),
                    source_scene_id=scene_id,
                    source_platform=str(scene_record.get("platform") or "not_recorded"),
                    source_cloud_cover_percent=str(
                        scene_record.get("cloud_cover_percent")
                        if scene_record.get("cloud_cover_percent") is not None
                        else "not_recorded"
                    ),
                )
                destination.update_tags(
                    processing="Landsat C2 L2 ST_B10 conversion with pixel-level QA",
                    source_assets_sha256=json.dumps(source_hashes, sort_keys=True),
                )

        output_hash = _sha256(temporary_output)
        os.replace(temporary_output, output)
        metadata: dict[str, Any] = {
            "record_type": "landsat_surface_temperature_processing",
            "processed_at_utc": datetime.now(UTC).isoformat(),
            "scene": {
                "item_id": scene_id,
                "acquired_at": scene_record.get("acquired_at"),
                "platform": scene_record.get("platform"),
                "cloud_cover_percent": scene_record.get("cloud_cover_percent"),
                "processing_level": scene_record.get("processing_level"),
                "scene_metadata_file": scene_metadata_path.name,
                "scene_metadata_sha256": scene_metadata_hash,
            },
            "output": {
                "file": output.name,
                "sha256": output_hash,
                "units": "degrees_Celsius",
                "quantity": "satellite_land_surface_temperature",
                "nodata": OUTPUT_NODATA,
                "valid_pixels": valid_pixels,
                "total_pixels": total_pixels,
                "valid_pixel_fraction": valid_pixels / total_pixels if total_pixels else None,
                "minimum_celsius": minimum_celsius,
                "maximum_celsius": maximum_celsius,
            },
            "inputs": {
                name: {"file": path.name, "sha256": source_hashes[name]}
                for name, path in assets.items()
            },
            "quality_control": {
                "qa_pixel_excluded_bits": [0, 1, 2, 3, 4, 5],
                "qa_radsat_excluded_bits": [9, 11],
                "qa_radsat_bit_9_meaning": "dropped_pixel",
                "qa_radsat_bit_11_meaning": "terrain_occlusion",
                "st_qa_scale_kelvin": ST_QA_SCALE_K,
                "maximum_uncertainty_kelvin": maximum_uncertainty_kelvin,
                "masked_fill_or_invalid_qa_pixels": masked_fill,
                "masked_cloud_shadow_cirrus_or_snow_pixels": masked_cloud_or_shadow,
                "masked_dropped_pixel_or_terrain_occlusion_pixels": masked_saturation,
                "masked_uncertainty_pixels": masked_uncertainty,
            },
            "limitations": [
                "Output is satellite land-surface temperature, not air or indoor temperature.",
                "Output is not personal heat exposure or a clinical heat-risk estimate.",
                "Scene-level cloud cover does not replace pixel-level QA.",
                "The uncertainty threshold is an explicit screening setting, not a universal accuracy guarantee.",
                "Valid-pixel coverage and seasonal comparability require separate review.",
            ],
        }
        temporary_metadata = metadata_path.with_suffix(metadata_path.suffix + ".tmp")
        temporary_metadata.write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        os.replace(temporary_metadata, metadata_path)
        return metadata
    finally:
        temporary_output.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="heatadapt-process-landsat",
        description="Convert one downloaded Landsat scene to QA-masked Celsius LST.",
    )
    parser.add_argument("--scene-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--maximum-uncertainty-kelvin", type=float, default=2.0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = process_landsat_surface_temperature(
            args.scene_dir,
            args.output,
            maximum_uncertainty_kelvin=args.maximum_uncertainty_kelvin,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Landsat processing failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "output": str(args.output),
                "metadata_output": str(args.output.with_suffix(args.output.suffix + ".json")),
                "valid_pixel_fraction": result["output"]["valid_pixel_fraction"],
                "valid_pixels": result["output"]["valid_pixels"],
                "total_pixels": result["output"]["total_pixels"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
