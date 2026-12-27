from __future__ import annotations

import json

import pytest

from heatadapt.scene_selection import select_landsat_scenes


def _scene(scene_id, acquired, cloud, *, platform="landsat-8", level="L2SP"):
    return {
        "item_id": scene_id,
        "collection_id": "landsat-c2-l2",
        "acquired_at": acquired,
        "cloud_cover_percent": cloud,
        "platform": platform,
        "instruments": ["OLI", "TIRS"],
        "assets": {
            "lwir11": "https://example.test/lwir11.tif",
            "qa_pixel": "https://example.test/qa_pixel.tif",
            "qa_radsat": "https://example.test/qa_radsat.tif",
            "qa": "https://example.test/qa.tif",
        },
        "processing_level": level,
    }


def _discovery(path, scenes):
    path.write_text(
        json.dumps(
            {
                "record_type": "landsat_stac_scene_discovery",
                "retrieved_at_utc": "2026-12-20T00:00:00+00:00",
                "scenes": scenes,
            }
        ),
        encoding="utf-8",
    )


def test_selection_applies_platform_cloud_level_and_season_rules(tmp_path):
    discovery = tmp_path / "scenes.json"
    output = tmp_path / "selection.json"
    _discovery(
        discovery,
        [
            _scene("scene-b", "2025-11-15T07:40:00Z", 18),
            _scene("scene-a", "2025-10-15T07:40:00Z", 12),
            _scene("cloudy", "2025-10-25T07:40:00Z", 65),
            _scene("wrong-platform", "2025-10-20T07:40:00Z", 10, platform="landsat-7"),
            _scene("wrong-level", "2025-10-22T07:40:00Z", 10, level="L1TP"),
            _scene("outside-window", "2025-12-15T07:40:00Z", 10),
        ],
    )

    result = select_landsat_scenes(
        discovery,
        output,
        start_date="2025-09-01",
        end_date="2025-11-30",
    )

    assert [scene["item_id"] for scene in result["selected_scenes"]] == [
        "scene-a",
        "scene-b",
    ]
    assert result["selection_status"] == "candidate_set_meets_minimum_count"
    assert {item["reason"] for item in result["rejected_scenes"]} == {
        "cloud_cover_above_limit",
        "platform_not_allowed",
        "processing_level_mismatch",
        "outside_date_window",
    }
    assert result["criteria"]["target_months"] == [9, 10, 11]
    assert json.loads(output.read_text())["source_discovery_sha256"]


def test_selection_records_insufficient_candidate_count_without_inventing_scenes(tmp_path):
    discovery = tmp_path / "scenes.json"
    output = tmp_path / "selection.json"
    _discovery(discovery, [_scene("only-one", "2025-10-15T07:40:00Z", 10)])

    result = select_landsat_scenes(
        discovery,
        output,
        start_date="2025-09-01",
        end_date="2025-11-30",
    )

    assert result["selected_scene_count"] == 1
    assert result["selection_status"] == "insufficient_scene_count_for_comparison"
    assert output.is_file()


def test_selection_rejects_non_discovery_input(tmp_path):
    discovery = tmp_path / "wrong.json"
    discovery.write_text('{"record_type":"other","scenes":[]}', encoding="utf-8")

    with pytest.raises(ValueError, match="not a Landsat STAC"):
        select_landsat_scenes(
            discovery,
            tmp_path / "selection.json",
            start_date="2025-09-01",
            end_date="2025-11-30",
        )


def test_selection_refuses_to_overwrite_existing_report(tmp_path):
    discovery = tmp_path / "scenes.json"
    output = tmp_path / "selection.json"
    _discovery(discovery, [_scene("only-one", "2025-10-15T07:40:00Z", 10)])
    output.write_text("existing", encoding="utf-8")

    with pytest.raises(FileExistsError):
        select_landsat_scenes(
            discovery,
            output,
            start_date="2025-09-01",
            end_date="2025-11-30",
        )


def test_selection_writes_empty_report_when_no_scenes_meet_criteria(tmp_path):
    discovery = tmp_path / "scenes.json"
    output = tmp_path / "selection.json"
    _discovery(
        discovery,
        [
            _scene("too-cloudy", "2025-10-15T07:40:00Z", 80),
        ],
    )

    result = select_landsat_scenes(
        discovery,
        output,
        start_date="2025-09-01",
        end_date="2025-11-30",
    )

    assert result["selected_scenes"] == []
    assert result["selected_scene_count"] == 0
    assert result["selection_status"] == "insufficient_scene_count_for_comparison"
    assert result["rejected_scenes"][0]["reason"] == "cloud_cover_above_limit"
    assert output.is_file()
