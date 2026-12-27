from __future__ import annotations

import json
from pathlib import Path

import pytest

from heatadapt import landsat_pipeline


def _selection(path, *, status="candidate_set_meets_minimum_count"):
    scenes = [
        {
            "item_id": "LC08_SCENE_A",
            "acquired_at": "2025-10-15T07:40:00Z",
            "platform": "landsat-8",
            "processing_level": "L2SP",
            "cloud_cover_percent": 10.0,
            "assets": {"lwir11": "https://example.test/a.tif"},
        },
        {
            "item_id": "LC09_SCENE_B",
            "acquired_at": "2025-11-15T07:40:00Z",
            "platform": "landsat-9",
            "processing_level": "L2SP",
            "cloud_cover_percent": 12.0,
            "assets": {"lwir11": "https://example.test/b.tif"},
        },
    ]
    path.write_text(
        json.dumps(
            {
                "record_type": "landsat_scene_selection",
                "selection_status": status,
                "selected_scenes": scenes,
            }
        ),
        encoding="utf-8",
    )
    return scenes


def test_pipeline_downloads_processes_and_runs_quality_gate(tmp_path, monkeypatch):
    selection = tmp_path / "selection.json"
    _selection(selection)
    calls = []

    def fake_download(scene, scene_root, **kwargs):
        calls.append(("download", scene["item_id"], kwargs["force"]))
        return {"assets": {"lwir11": {}}}

    def fake_process(scene_dir, output_path, **kwargs):
        calls.append(("process", Path(scene_dir).name, kwargs["force"]))
        metadata = output_path.with_suffix(output_path.suffix + ".json")
        metadata.write_text("{}", encoding="utf-8")
        return {"output": {"sha256": "a" * 64, "valid_pixel_fraction": 0.9}}

    def fake_quality(metadata_paths, quality_path, **kwargs):
        calls.append(("quality", len(metadata_paths), kwargs["minimum_valid_pixel_fraction"]))
        quality_path.write_text("{}", encoding="utf-8")
        return {
            "status": "candidate_set_ready_for_manual_review",
            "eligible_scene_count": len(metadata_paths),
        }

    monkeypatch.setattr(landsat_pipeline, "download_landsat_scene_assets", fake_download)
    monkeypatch.setattr(landsat_pipeline, "process_landsat_surface_temperature", fake_process)
    monkeypatch.setattr(landsat_pipeline, "assess_landsat_scene_quality", fake_quality)

    result = landsat_pipeline.run_selected_landsat_pipeline(
        selection,
        tmp_path / "raw",
        tmp_path / "processed",
        tmp_path / "quality.json",
        tmp_path / "run.json",
        minimum_valid_pixel_fraction=0.6,
        force=True,
    )

    assert result["status"] == "candidate_set_ready_for_manual_review"
    assert result["processed_scene_count"] == 2
    assert result["failed_scene_count"] == 0
    assert [call[0] for call in calls] == ["download", "process", "download", "process", "quality"]
    assert json.loads((tmp_path / "run.json").read_text())["record_type"] == (
        "landsat_selected_scene_pipeline_run"
    )


def test_pipeline_holds_when_download_failures_leave_too_few_scenes(tmp_path, monkeypatch):
    selection = tmp_path / "selection.json"
    _selection(selection)

    def fake_download(scene, scene_root, **kwargs):
        if scene["item_id"] == "LC09_SCENE_B":
            raise RuntimeError("remote asset unavailable")
        return {"assets": {"lwir11": {}}}

    def fake_process(scene_dir, output_path, **kwargs):
        output_path.with_suffix(output_path.suffix + ".json").write_text("{}", encoding="utf-8")
        return {"output": {"sha256": "b" * 64, "valid_pixel_fraction": 0.8}}

    monkeypatch.setattr(landsat_pipeline, "download_landsat_scene_assets", fake_download)
    monkeypatch.setattr(landsat_pipeline, "process_landsat_surface_temperature", fake_process)
    monkeypatch.setattr(
        landsat_pipeline,
        "assess_landsat_scene_quality",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("quality gate should not run")
        ),
    )

    result = landsat_pipeline.run_selected_landsat_pipeline(
        selection,
        tmp_path / "raw",
        tmp_path / "processed",
        tmp_path / "quality.json",
        tmp_path / "run.json",
        minimum_valid_pixel_fraction=0.6,
    )

    assert result["status"] == "hold_insufficient_processed_scenes"
    assert result["processed_scene_count"] == 1
    assert result["failed_scene_count"] == 1


def test_pipeline_refuses_selection_below_scene_count_gate(tmp_path, monkeypatch):
    selection = tmp_path / "selection.json"
    _selection(selection, status="insufficient_scene_count_for_comparison")
    monkeypatch.setattr(
        landsat_pipeline,
        "download_landsat_scene_assets",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("download should not run")),
    )

    with pytest.raises(ValueError, match="has not met its minimum-count gate"):
        landsat_pipeline.run_selected_landsat_pipeline(
            selection,
            tmp_path / "raw",
            tmp_path / "processed",
            tmp_path / "quality.json",
            tmp_path / "run.json",
            minimum_valid_pixel_fraction=0.6,
        )


def test_pipeline_rejects_duplicate_scene_ids(tmp_path):
    selection = tmp_path / "selection.json"
    scenes = _selection(selection)
    scenes[1]["item_id"] = scenes[0]["item_id"]
    selection.write_text(
        json.dumps(
            {
                "record_type": "landsat_scene_selection",
                "selection_status": "candidate_set_meets_minimum_count",
                "selected_scenes": scenes,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate selected scene ID"):
        landsat_pipeline.run_selected_landsat_pipeline(
            selection,
            tmp_path / "raw",
            tmp_path / "processed",
            tmp_path / "quality.json",
            tmp_path / "run.json",
            minimum_valid_pixel_fraction=0.6,
        )


def test_pipeline_requires_distinct_report_paths(tmp_path):
    selection = tmp_path / "selection.json"
    _selection(selection)
    with pytest.raises(ValueError, match="paths must be different"):
        landsat_pipeline.run_selected_landsat_pipeline(
            selection,
            tmp_path / "raw",
            tmp_path / "processed",
            tmp_path / "same.json",
            tmp_path / "same.json",
            minimum_valid_pixel_fraction=0.6,
        )
