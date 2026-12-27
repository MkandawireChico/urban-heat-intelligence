"""Review processed Landsat scenes before composite construction."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import rasterio  # type: ignore[import-untyped]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _grid_signature(path: Path) -> tuple[Any, ...]:
    with rasterio.open(path) as dataset:
        return (
            dataset.crs.to_string() if dataset.crs else None,
            dataset.width,
            dataset.height,
            tuple(dataset.transform),
        )


def assess_landsat_scene_quality(
    metadata_paths: list[str | Path],
    output_path: str | Path,
    *,
    minimum_valid_pixel_fraction: float,
    minimum_scenes: int = 2,
    force: bool = False,
) -> dict[str, Any]:
    """Verify scene outputs and flag candidates for manual composite review."""
    if not 0 <= minimum_valid_pixel_fraction <= 1:
        raise ValueError("minimum_valid_pixel_fraction must be between 0 and 1")
    if minimum_scenes < 2:
        raise ValueError("minimum_scenes must be at least 2")
    if len(metadata_paths) < minimum_scenes:
        raise ValueError("Provide at least the minimum number of scene metadata sidecars")

    output = Path(output_path)
    if output.exists() and not force:
        raise FileExistsError(f"Output already exists: {output}. Pass --force to replace it.")

    reports: list[dict[str, Any]] = []
    valid_records: list[tuple[dict[str, Any], Path, tuple[Any, ...]]] = []
    seen_scene_ids: set[str] = set()

    for metadata_input in metadata_paths:
        sidecar_path = Path(metadata_input)
        reasons: list[str] = []
        record: dict[str, Any] = {
            "metadata_file": str(sidecar_path),
            "status": "rejected",
            "rejection_reasons": reasons,
        }
        try:
            sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
            if (
                not isinstance(sidecar, dict)
                or sidecar.get("record_type") != "landsat_surface_temperature_processing"
            ):
                raise ValueError("not a Landsat surface-temperature processing sidecar")
            scene = sidecar.get("scene")
            result = sidecar.get("output")
            inputs = sidecar.get("inputs")
            if (
                not isinstance(scene, dict)
                or not isinstance(result, dict)
                or not isinstance(inputs, dict)
            ):
                raise ValueError("sidecar is missing scene, output or input provenance objects")

            scene_id = scene.get("item_id")
            acquired_at = scene.get("acquired_at")
            platform = scene.get("platform")
            processing_level = scene.get("processing_level")
            cloud_cover = scene.get("cloud_cover_percent")
            if not isinstance(scene_id, str) or not scene_id.strip():
                reasons.append("missing_scene_id")
            elif scene_id in seen_scene_ids:
                reasons.append("duplicate_scene_id")
            else:
                seen_scene_ids.add(scene_id)
            if not isinstance(acquired_at, str) or not acquired_at.strip():
                reasons.append("missing_acquisition_timestamp")
            else:
                try:
                    datetime.fromisoformat(acquired_at.replace("Z", "+00:00"))
                except ValueError:
                    reasons.append("invalid_acquisition_timestamp")
            if platform not in {"landsat-8", "landsat-9"}:
                reasons.append("platform_not_landsat_8_or_9")
            if processing_level != "L2SP":
                reasons.append("processing_level_not_L2SP")
            if (
                isinstance(cloud_cover, bool)
                or not isinstance(cloud_cover, (int, float))
                or not 0 <= cloud_cover <= 100
            ):
                reasons.append("invalid_scene_cloud_cover")

            valid_fraction = result.get("valid_pixel_fraction")
            if (
                isinstance(valid_fraction, bool)
                or not isinstance(valid_fraction, (int, float))
                or not 0 <= valid_fraction <= 1
            ):
                reasons.append("invalid_valid_pixel_fraction")
            elif valid_fraction < minimum_valid_pixel_fraction:
                reasons.append("valid_pixel_fraction_below_threshold")

            output_file = result.get("file")
            output_hash = result.get("sha256")
            if not isinstance(output_file, str) or Path(output_file).name != output_file:
                reasons.append("invalid_output_filename")
                raster_path = sidecar_path.parent / "__invalid_output__"
            else:
                raster_path = (sidecar_path.parent / output_file).resolve()
                if not raster_path.is_file():
                    reasons.append("processed_raster_missing")
                elif not isinstance(output_hash, str) or _sha256(raster_path) != output_hash:
                    reasons.append("processed_raster_checksum_mismatch")

            for key in ("surface_temperature", "qa_pixel", "qa_radsat", "st_qa"):
                asset = inputs.get(key)
                if not isinstance(asset, dict) or not isinstance(asset.get("sha256"), str):
                    reasons.append(f"missing_input_checksum_{key}")
            grid: tuple[Any, ...] | None = None
            if raster_path.is_file() and "processed_raster_checksum_mismatch" not in reasons:
                with rasterio.open(raster_path) as dataset:
                    tags = dataset.tags(1)
                    if dataset.count != 1 or dataset.crs is None or dataset.nodata is None:
                        reasons.append("invalid_processed_raster_structure")
                    if tags.get("units") != "degrees_Celsius":
                        reasons.append("processed_raster_units_mismatch")
                    if tags.get("quantity") != "satellite_land_surface_temperature":
                        reasons.append("processed_raster_quantity_mismatch")
                    if tags.get("source_scene_id") != scene_id:
                        reasons.append("processed_raster_scene_id_mismatch")
                    if tags.get("acquired_at") != acquired_at:
                        reasons.append("processed_raster_acquisition_time_mismatch")
                    grid = (
                        dataset.crs.to_string() if dataset.crs else None,
                        dataset.width,
                        dataset.height,
                        tuple(dataset.transform),
                    )
            record.update(
                {
                    "scene_id": scene_id,
                    "acquired_at": acquired_at,
                    "platform": platform,
                    "processing_level": processing_level,
                    "scene_cloud_cover_percent": cloud_cover,
                    "valid_pixel_fraction": valid_fraction,
                    "minimum_valid_pixel_fraction": minimum_valid_pixel_fraction,
                    "processed_raster": str(raster_path),
                    "processed_raster_sha256": output_hash,
                }
            )
            if not reasons and grid is not None:
                record["status"] = "candidate_for_composite_review"
                valid_records.append((record, raster_path, grid))
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
            reasons.append(f"sidecar_read_or_validation_error: {error}")
        reports.append(record)

    grid_signatures = {item[2] for item in valid_records}
    grids_compatible = len(grid_signatures) == 1 and bool(valid_records)
    if len(grid_signatures) > 1:
        for record, _, _ in valid_records:
            record["status"] = "held_for_grid_alignment"
            record["rejection_reasons"].append("processed_scene_grids_do_not_match")
    eligible_count = len(valid_records) if grids_compatible else 0
    if not grids_compatible:
        eligible_count = 0
    enough = eligible_count >= minimum_scenes
    status = (
        "candidate_set_ready_for_manual_review"
        if enough
        else "hold_grid_alignment_required"
        if len(grid_signatures) > 1
        else "hold_insufficient_eligible_scenes"
    )
    ordered = sorted(
        reports,
        key=lambda item: (
            item.get("acquired_at") or "",
            item.get("scene_id") or "",
        ),
    )
    result = {
        "record_type": "landsat_scene_quality_assessment",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "status": status,
        "minimum_valid_pixel_fraction": minimum_valid_pixel_fraction,
        "minimum_scenes": minimum_scenes,
        "input_sidecar_count": len(metadata_paths),
        "candidate_scene_count": len(valid_records),
        "eligible_scene_count": eligible_count,
        "exact_grid_compatibility": grids_compatible,
        "scenes": ordered,
        "limitations": [
            "A passing scene-quality gate identifies candidates for manual review; it does not approve analytical use.",
            "The valid-pixel threshold is operator-selected and does not guarantee spatial representativeness.",
            "Scene cloud cover is metadata and does not replace pixel-level quality masks.",
            "Exact grid compatibility does not establish sensor, atmospheric or seasonal comparability.",
            "Landsat surface temperature is not air temperature, indoor temperature or personal heat exposure.",
            "Do not interpret a composite as intervention cooling or a health outcome.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(output)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="heatadapt-assess-landsat-scenes",
        description="Verify processed scene provenance and pixel coverage before compositing.",
    )
    parser.add_argument("--metadata", nargs="+", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--minimum-valid-pixel-fraction", type=float, required=True)
    parser.add_argument("--minimum-scenes", type=int, default=2)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = assess_landsat_scene_quality(
            args.metadata,
            args.output,
            minimum_valid_pixel_fraction=args.minimum_valid_pixel_fraction,
            minimum_scenes=args.minimum_scenes,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Landsat scene quality assessment failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "output": str(args.output),
                "status": result["status"],
                "candidate_scene_count": result["candidate_scene_count"],
                "eligible_scene_count": result["eligible_scene_count"],
            },
            indent=2,
        )
    )
    return 0 if result["status"] == "candidate_set_ready_for_manual_review" else 2


if __name__ == "__main__":
    raise SystemExit(main())
