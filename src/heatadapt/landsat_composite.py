"""Build a Landsat median composite from a manually reviewed scene-quality report."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import rasterio  # type: ignore[import-untyped]

from heatadapt.composite import median_composite


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_reviewed_landsat_composite(
    quality_report_path: str | Path,
    median_output_path: str | Path,
    observation_count_path: str | Path,
    report_output_path: str | Path,
    *,
    minimum_observations: int,
    manual_review_confirmed: bool,
    force: bool = False,
) -> dict[str, Any]:
    """Build a composite only after explicit human review of quality-gate results."""
    quality_path = Path(quality_report_path)
    median_path = Path(median_output_path)
    count_path = Path(observation_count_path)
    report_path = Path(report_output_path)
    if not quality_path.is_file():
        raise FileNotFoundError(quality_path)
    if not manual_review_confirmed:
        raise ValueError("Manual review confirmation is required before building a composite")
    if minimum_observations < 1:
        raise ValueError("minimum_observations must be positive")
    outputs = {median_path.resolve(), count_path.resolve(), report_path.resolve()}
    if len(outputs) != 3 or quality_path.resolve() in outputs:
        raise ValueError("Quality report and all three output paths must be different")
    if not force and any(path.exists() for path in (median_path, count_path, report_path)):
        raise FileExistsError("Composite output already exists. Pass --force to replace it.")

    quality = json.loads(quality_path.read_text(encoding="utf-8"))
    if (
        not isinstance(quality, dict)
        or quality.get("record_type") != "landsat_scene_quality_assessment"
    ):
        raise ValueError("Input is not a Landsat scene-quality assessment")
    if quality.get("status") != "candidate_set_ready_for_manual_review":
        raise ValueError("Scene-quality assessment is not ready for manual review")
    if quality.get("exact_grid_compatibility") is not True:
        raise ValueError("Scene-quality report does not confirm exact grid compatibility")

    scenes = quality.get("scenes")
    eligible_count = quality.get("eligible_scene_count")
    if not isinstance(scenes, list) or not isinstance(eligible_count, int):
        raise ValueError("Scene-quality report is missing its scene list or eligible count")
    eligible = [
        scene
        for scene in scenes
        if isinstance(scene, dict)
        and scene.get("status") == "candidate_for_composite_review"
        and not scene.get("rejection_reasons")
    ]
    if len(eligible) != eligible_count or len(eligible) < 2:
        raise ValueError("Scene-quality report has inconsistent or insufficient eligible scenes")
    if minimum_observations > len(eligible):
        raise ValueError("minimum_observations exceeds the eligible scene count")

    scene_ids: set[str] = set()
    input_paths: list[Path] = []
    provenance: list[dict[str, Any]] = []
    for scene in eligible:
        scene_id = scene.get("scene_id")
        raster_value = scene.get("processed_raster")
        expected_hash = scene.get("processed_raster_sha256")
        if not isinstance(scene_id, str) or not scene_id.strip() or scene_id in scene_ids:
            raise ValueError("Eligible scene IDs must be non-empty and unique")
        scene_ids.add(scene_id)
        if not isinstance(raster_value, str) or not raster_value.strip():
            raise ValueError(f"Scene {scene_id} is missing its processed raster path")
        raster_path = Path(raster_value)
        if not raster_path.is_file():
            raise FileNotFoundError(
                f"Processed raster is missing for scene {scene_id}: {raster_path}"
            )
        actual_hash = _sha256(raster_path)
        if not isinstance(expected_hash, str) or actual_hash != expected_hash:
            raise ValueError(f"Processed raster checksum mismatch for scene {scene_id}")
        with rasterio.open(raster_path) as dataset:
            tags = dataset.tags(1)
            if (
                dataset.count != 1
                or dataset.crs is None
                or dataset.nodata is None
                or tags.get("units") != "degrees_Celsius"
                or tags.get("quantity") != "satellite_land_surface_temperature"
                or tags.get("source_scene_id") != scene_id
            ):
                raise ValueError(f"Processed raster metadata is invalid for scene {scene_id}")
        input_paths.append(raster_path)
        provenance.append(
            {
                "scene_id": scene_id,
                "acquired_at": scene.get("acquired_at"),
                "platform": scene.get("platform"),
                "scene_cloud_cover_percent": scene.get("scene_cloud_cover_percent"),
                "valid_pixel_fraction": scene.get("valid_pixel_fraction"),
                "raster": str(raster_path.resolve()),
                "raster_sha256": actual_hash,
            }
        )

    composite_result = median_composite(
        input_paths,
        median_path,
        count_path,
        minimum_observations=minimum_observations,
    )
    composite_result["minimum_median"] = (
        composite_result["minimum_median"]
        if math.isfinite(composite_result["minimum_median"])
        else None
    )
    composite_result["maximum_median"] = (
        composite_result["maximum_median"]
        if math.isfinite(composite_result["maximum_median"])
        else None
    )
    report: dict[str, Any] = {
        "record_type": "manually_reviewed_landsat_median_composite",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "status": "review_required"
        if composite_result["valid_pixels"]
        else "hold_no_valid_composite_pixels",
        "manual_review_confirmed": True,
        "quality_report_file": str(quality_path.resolve()),
        "quality_report_sha256": _sha256(quality_path),
        "input_scene_count": len(input_paths),
        "minimum_observations_per_pixel": minimum_observations,
        "input_scenes": provenance,
        "composite": {
            **composite_result,
            "median_sha256": _sha256(median_path),
            "observation_count_sha256": _sha256(count_path),
        },
        "limitations": [
            "The composite is the per-pixel median of manually reviewed, QA-masked satellite LST scenes.",
            "Minimum observations is an explicit support rule; pixels below it remain NoData.",
            "The composite is not a seasonal climatology unless acquisition dates and seasonal windows support that interpretation.",
            "The composite is not air temperature, indoor temperature or personal heat exposure.",
            "The composite does not estimate intervention cooling, causal effects or clinical heat risk.",
            "A review-required output still needs scientific and geographic approval before policy-facing use.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = report_path.with_suffix(report_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(report_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="heatadapt-build-reviewed-landsat-composite",
        description="Build a median LST composite after manual scene-quality review.",
    )
    parser.add_argument("--quality-report", required=True, type=Path)
    parser.add_argument("--median-output", required=True, type=Path)
    parser.add_argument("--observation-count-output", required=True, type=Path)
    parser.add_argument("--report-output", required=True, type=Path)
    parser.add_argument("--minimum-observations", type=int, required=True)
    parser.add_argument(
        "--confirm-manual-review",
        action="store_true",
        help="Confirm that a person reviewed scene dates, QA, coverage and comparability.",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = build_reviewed_landsat_composite(
            args.quality_report,
            args.median_output,
            args.observation_count_output,
            args.report_output,
            minimum_observations=args.minimum_observations,
            manual_review_confirmed=args.confirm_manual_review,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Landsat composite build failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "status": result["status"],
                "input_scene_count": result["input_scene_count"],
                "valid_fraction": result["composite"]["valid_fraction"],
                "report": str(args.report_output),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
