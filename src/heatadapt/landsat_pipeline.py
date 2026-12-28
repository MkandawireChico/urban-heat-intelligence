"""Run the reviewed Landsat download, LST processing and quality-gate workflow."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from heatadapt.landsat_download import download_landsat_scene_assets
from heatadapt.landsat_processing import process_landsat_surface_temperature
from heatadapt.scene_quality import assess_landsat_scene_quality


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def run_selected_landsat_pipeline(
    selection_path: str | Path,
    scene_root: str | Path,
    output_dir: str | Path,
    quality_report_path: str | Path,
    run_report_path: str | Path,
    *,
    minimum_valid_pixel_fraction: float,
    maximum_uncertainty_kelvin: float = 2.0,
    minimum_scenes: int = 2,
    force: bool = False,
) -> dict[str, Any]:
    """Download, process and assess only scenes in an accepted selection report.

    This command is an explicit post-review action. It does not discover or
    select scenes. A selection report below its own minimum-count gate is
    rejected before any remote asset is downloaded.
    """
    selection_file = Path(selection_path)
    root = Path(scene_root)
    processed_dir = Path(output_dir)
    quality_file = Path(quality_report_path)
    run_file = Path(run_report_path)
    if not selection_file.is_file():
        raise FileNotFoundError(selection_file)
    if not 0 <= minimum_valid_pixel_fraction <= 1:
        raise ValueError("minimum_valid_pixel_fraction must be between 0 and 1")
    if not math.isfinite(maximum_uncertainty_kelvin) or maximum_uncertainty_kelvin <= 0:
        raise ValueError("maximum_uncertainty_kelvin must be finite and positive")
    if len({quality_file.resolve(), run_file.resolve(), selection_file.resolve()}) != 3:
        raise ValueError("Selection, quality and run report paths must be different")
    if minimum_scenes < 2:
        raise ValueError("minimum_scenes must be at least 2")
    if not force and (quality_file.exists() or run_file.exists()):
        raise FileExistsError("Pipeline report already exists. Pass --force to replace it.")

    selection = json.loads(selection_file.read_text(encoding="utf-8"))
    if not isinstance(selection, dict) or selection.get("record_type") != "landsat_scene_selection":
        raise ValueError("Input is not a Landsat scene-selection report")
    if selection.get("selection_status") != "candidate_set_meets_minimum_count":
        raise ValueError(
            "Scene selection has not met its minimum-count gate. Review or revise selection criteria first."
        )
    selected = selection.get("selected_scenes")
    if not isinstance(selected, list) or len(selected) < minimum_scenes:
        raise ValueError(f"Selection report must contain at least {minimum_scenes} selected scenes")

    scene_ids: set[str] = set()
    for index, scene in enumerate(selected):
        if not isinstance(scene, dict):
            raise ValueError(f"Selected scene {index} must be an object")
        scene_id = scene.get("item_id")
        if (
            not isinstance(scene_id, str)
            or not scene_id.strip()
            or any(part in scene_id for part in ("/", "\\", ".."))
        ):
            raise ValueError(f"Selected scene {index} has an unsafe item_id")
        if scene_id in scene_ids:
            raise ValueError(f"Duplicate selected scene ID: {scene_id}")
        scene_ids.add(scene_id)
        if not isinstance(scene.get("assets"), dict):
            raise ValueError(f"Selected scene {scene_id} has no asset map")

    root.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    scene_results: list[dict[str, Any]] = []
    metadata_paths: list[Path] = []

    for scene in selected:
        scene_id = scene["item_id"]
        scene_result: dict[str, Any] = {
            "scene_id": scene_id,
            "acquired_at": scene.get("acquired_at"),
            "status": "pending",
        }
        try:
            download_result = download_landsat_scene_assets(
                scene,
                root,
                timeout_seconds=240.0,
                force=force,
            )
            scene_dir = root / scene_id
            output_raster = processed_dir / f"{scene_id}_lst_celsius.tif"
            process_result = process_landsat_surface_temperature(
                scene_dir,
                output_raster,
                maximum_uncertainty_kelvin=maximum_uncertainty_kelvin,
                force=force,
            )
            metadata_path = output_raster.with_suffix(output_raster.suffix + ".json")
            metadata_paths.append(metadata_path)
            scene_result.update(
                {
                    "status": "processed",
                    "downloaded_assets": list(download_result["assets"]),
                    "processed_raster": str(output_raster),
                    "processed_raster_sha256": process_result["output"]["sha256"],
                    "valid_pixel_fraction": process_result["output"]["valid_pixel_fraction"],
                    "processing_metadata": str(metadata_path),
                }
            )
        except (OSError, RuntimeError, ValueError) as error:
            scene_result.update(
                {
                    "status": "failed",
                    "error": f"{type(error).__name__}: {error}",
                }
            )
        scene_results.append(scene_result)

    quality_assessment: dict[str, Any] | None = None
    if len(metadata_paths) >= minimum_scenes:
        quality_assessment = assess_landsat_scene_quality(
            [str(path) for path in metadata_paths],
            quality_file,
            minimum_valid_pixel_fraction=minimum_valid_pixel_fraction,
            minimum_scenes=minimum_scenes,
            force=force,
        )
        final_status = quality_assessment["status"]
    else:
        final_status = "hold_insufficient_processed_scenes"

    result: dict[str, Any] = {
        "record_type": "landsat_selected_scene_pipeline_run",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "status": final_status,
        "selection_file": selection_file.name,
        "selection_sha256": _sha256(selection_file),
        "selected_scene_count": len(selected),
        "processed_scene_count": len(metadata_paths),
        "failed_scene_count": sum(item["status"] == "failed" for item in scene_results),
        "minimum_valid_pixel_fraction": minimum_valid_pixel_fraction,
        "maximum_uncertainty_kelvin": maximum_uncertainty_kelvin,
        "minimum_scenes": minimum_scenes,
        "scene_results": scene_results,
        "quality_assessment_file": str(quality_file) if quality_assessment else None,
        "quality_assessment": quality_assessment,
        "limitations": [
            "This command runs only after a scene-selection report passes its minimum-count gate.",
            "A quality-gate pass identifies candidates for manual review, not approved analytical inputs.",
            "The operator-selected valid-pixel fraction and ST_QA threshold are screening parameters.",
            "Scene-level cloud cover does not replace pixel-level QA.",
            "Exact grid compatibility does not establish seasonal or sensor comparability.",
            "Landsat values are satellite land-surface temperature, not air temperature or personal exposure.",
            "No composite, trend, ward ranking, cooling effect or health-risk estimate is produced by this command.",
        ],
    }
    _write_json(run_file, result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="heatadapt-run-landsat-pipeline",
        description="Download, process and quality-check scenes from a reviewed selection report.",
    )
    parser.add_argument("--selection", required=True, type=Path)
    parser.add_argument("--scene-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--quality-output", required=True, type=Path)
    parser.add_argument("--run-output", required=True, type=Path)
    parser.add_argument("--minimum-valid-pixel-fraction", type=float, required=True)
    parser.add_argument("--maximum-uncertainty-kelvin", type=float, default=2.0)
    parser.add_argument("--minimum-scenes", type=int, default=2)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = run_selected_landsat_pipeline(
            args.selection,
            args.scene_root,
            args.output_dir,
            args.quality_output,
            args.run_output,
            minimum_valid_pixel_fraction=args.minimum_valid_pixel_fraction,
            maximum_uncertainty_kelvin=args.maximum_uncertainty_kelvin,
            minimum_scenes=args.minimum_scenes,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Landsat pipeline failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "status": result["status"],
                "selected_scene_count": result["selected_scene_count"],
                "processed_scene_count": result["processed_scene_count"],
                "failed_scene_count": result["failed_scene_count"],
                "run_report": str(args.run_output),
            },
            indent=2,
        )
    )
    return 0 if result["status"] == "candidate_set_ready_for_manual_review" else 2


if __name__ == "__main__":
    raise SystemExit(main())
