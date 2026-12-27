"""Create an auditable, conservative selection from Landsat STAC discovery results."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from heatadapt.stac import (
    SceneRecord,
    infer_landsat_processing_level,
    select_comparable_scenes,
)


def _scene_record(value: Any, index: int) -> SceneRecord:
    if not isinstance(value, dict):
        raise ValueError(f"Scene at index {index} must be a JSON object")
    required = ("item_id", "assets")
    if any(key not in value for key in required):
        raise ValueError(f"Scene at index {index} is missing required fields")
    assets = value["assets"]
    if not isinstance(assets, dict):
        raise ValueError(f"Scene at index {index} assets must be an object")
    return SceneRecord(
        item_id=str(value["item_id"]),
        collection_id=value.get("collection_id"),
        acquired_at=value.get("acquired_at"),
        cloud_cover_percent=value.get("cloud_cover_percent"),
        platform=value.get("platform"),
        instruments=tuple(value.get("instruments") or ()),
        assets={str(key): str(href) for key, href in assets.items()},
        geometry=value.get("geometry"),
        processing_level=(
            value.get("processing_level") or infer_landsat_processing_level(str(value["item_id"]))
        ),
        epsg=value.get("epsg"),
        ground_sample_distance_meters=value.get("ground_sample_distance_meters"),
        bbox=tuple(value["bbox"]) if isinstance(value.get("bbox"), list) else None,
        asset_metadata=value.get("asset_metadata") or {},
    )


def select_landsat_scenes(
    discovery_path: str | Path,
    output_path: str | Path,
    *,
    start_date: str,
    end_date: str,
    maximum_cloud_cover: float = 20.0,
    allowed_platforms: tuple[str, ...] = ("landsat-8", "landsat-9"),
    processing_level: str = "L2SP",
    target_months: tuple[int, ...] = (9, 10, 11),
    minimum_scenes_for_comparison: int = 2,
    force: bool = False,
) -> dict[str, Any]:
    """Filter scene candidates without downloading or ranking by temperature."""
    source = Path(discovery_path)
    output = Path(output_path)
    if not source.is_file():
        raise FileNotFoundError(source)
    if minimum_scenes_for_comparison < 2:
        raise ValueError("minimum_scenes_for_comparison must be at least 2")
    if not force and output.exists():
        raise FileExistsError(f"Output already exists: {output}. Pass --force to replace it.")

    document = json.loads(source.read_text(encoding="utf-8"))
    if (
        not isinstance(document, dict)
        or document.get("record_type") != "landsat_stac_scene_discovery"
    ):
        raise ValueError("Input is not a Landsat STAC scene-discovery document")
    raw_scenes = document.get("scenes")
    if not isinstance(raw_scenes, list):
        raise ValueError("Discovery document scenes must be an array")
    scenes = [_scene_record(item, index) for index, item in enumerate(raw_scenes)]

    selection = select_comparable_scenes(
        scenes,
        start_date=start_date,
        end_date=end_date,
        max_cloud_cover=maximum_cloud_cover,
        allowed_platforms=allowed_platforms,
        required_processing_level=processing_level,
        target_months=target_months,
        minimum_scenes=0,
    )
    selected = [scene.to_dict() for scene in selection.selected]
    enough_scenes = len(selected) >= minimum_scenes_for_comparison
    result: dict[str, Any] = {
        "record_type": "landsat_scene_selection",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "source_discovery_file": source.name,
        "source_discovery_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "source_discovery_retrieved_at_utc": document.get("retrieved_at_utc"),
        "selection_status": (
            "candidate_set_meets_minimum_count"
            if enough_scenes
            else "insufficient_scene_count_for_comparison"
        ),
        "selected_scene_count": len(selected),
        "minimum_scenes_for_comparison": minimum_scenes_for_comparison,
        "selected_scenes": selected,
        "rejected_scenes": list(selection.rejected),
        "criteria": selection.criteria,
        "limitations": [
            "Selection applies metadata rules only; it does not inspect pixel-level QA.",
            "Scene cloud cover does not guarantee cloud-free pixels over Blantyre.",
            "Selected scenes still require asset checks, pixel QA and valid-pixel coverage review.",
            "The selection does not harmonise sensors, atmospheric conditions or acquisition geometry.",
            "The selection does not establish seasonal comparability or analytical fitness.",
            "A minimum scene count is a workflow gate, not evidence of a reliable trend.",
            "Landsat surface temperature is not air temperature or personal heat exposure.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(output)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="heatadapt-select-landsat-scenes",
        description="Select comparable Landsat candidates using explicit metadata rules.",
    )
    parser.add_argument("--discovery", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--start-date", default="2025-09-01")
    parser.add_argument("--end-date", default="2025-11-30")
    parser.add_argument("--maximum-cloud-cover", type=float, default=20.0)
    parser.add_argument("--platforms", nargs="+", default=["landsat-8", "landsat-9"])
    parser.add_argument("--processing-level", default="L2SP")
    parser.add_argument("--target-months", nargs="+", type=int, default=[9, 10, 11])
    parser.add_argument("--minimum-scenes", type=int, default=2)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = select_landsat_scenes(
            args.discovery,
            args.output,
            start_date=args.start_date,
            end_date=args.end_date,
            maximum_cloud_cover=args.maximum_cloud_cover,
            allowed_platforms=tuple(args.platforms),
            processing_level=args.processing_level,
            target_months=tuple(args.target_months),
            minimum_scenes_for_comparison=args.minimum_scenes,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Landsat scene selection failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "output": str(args.output),
                "selection_status": result["selection_status"],
                "selected_scene_count": result["selected_scene_count"],
                "rejected_scene_count": len(result["rejected_scenes"]),
            },
            indent=2,
        )
    )
    return 0 if result["selection_status"] == "candidate_set_meets_minimum_count" else 2


if __name__ == "__main__":
    raise SystemExit(main())
