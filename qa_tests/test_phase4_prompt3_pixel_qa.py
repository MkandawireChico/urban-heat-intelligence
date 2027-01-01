from __future__ import annotations

import pytest
from shapely.geometry import box, mapping

from scripts.build_phase4_prompt3_pixel_qa_selection import (
    CANDIDATE_IDS,
    REQUIRED_ASSETS,
    build_selection,
)



def make_item(scene_id: str) -> dict:
    platform = "landsat-8" if scene_id.startswith("LC08_") else "landsat-9"
    return {
        "id": scene_id,
        "geometry": mapping(box(34.98, -15.82, 35.02, -15.78)),
        "bbox": [34.98, -15.82, 35.02, -15.78],
        "properties": {
            "datetime": "2024-09-19T07:40:00Z",
            "platform": platform,
            "landsat:processing_level": "L2SP",
            "landsat:wrs_path": 167,
            "landsat:wrs_row": 71,
            "eo:cloud_cover": 0.03,
        },
        "assets": {
            key: {"href": f"https://example.test/{scene_id}/{key}.tif?token=secret",
                  "type": "image/tiff"}
            for key in REQUIRED_ASSETS
        },
    }


def test_fixed_shortlist_requires_all_six_scenes_and_qa_assets():
    items = [make_item(scene_id) for scene_id in CANDIDATE_IDS]
    report = build_selection(items, box(34.97, -15.83, 35.03, -15.77))
    assert report["selected_scene_count"] == 6
    assert [row["item_id"] for row in report["selected_scenes"]] == list(CANDIDATE_IDS)
    assert all(set(row["assets"]) == set(REQUIRED_ASSETS) for row in report["selected_scenes"])
    assert all("token=" not in href for row in report["selected_scenes"]
               for href in row["assets"].values())


def test_selection_rejects_missing_candidate():
    with pytest.raises(ValueError, match="all fixed candidates"):
        build_selection([make_item(scene_id) for scene_id in CANDIDATE_IDS[:-1]],
                        box(34.97, -15.83, 35.03, -15.77))


def test_selection_rejects_wrong_wrs_path_row():
    items = [make_item(scene_id) for scene_id in CANDIDATE_IDS]
    items[0]["properties"]["landsat:wrs_path"] = 168
    with pytest.raises(ValueError, match="unexpected WRS"):
        build_selection(items, box(34.97, -15.83, 35.03, -15.77))


def test_selection_rejects_missing_pixel_qa_asset():
    items = [make_item(scene_id) for scene_id in CANDIDATE_IDS]
    del items[0]["assets"]["qa_pixel"]
    with pytest.raises(ValueError, match="missing required assets"):
        build_selection(items, box(34.97, -15.83, 35.03, -15.77))


def test_l2sp_level_is_inferred_from_canonical_scene_id_when_stac_property_is_absent():
    items = [make_item(scene_id) for scene_id in CANDIDATE_IDS]
    for item in items:
        item["properties"].pop("landsat:processing_level", None)
    report = build_selection(items, box(34.98, -15.82, 35.02, -15.78))
    assert report["selected_scene_count"] == 6
    assert all(row["processing_level"] == "L2SP" for row in report["selected_scenes"])


def test_wrs_path_and_row_accept_stac_zero_padded_string_values():
    items = [make_item(scene_id) for scene_id in CANDIDATE_IDS]
    for item in items:
        item["properties"]["landsat:wrs_row"] = "071"
    report = build_selection(items, box(34.98, -15.82, 35.02, -15.78))
    assert report["selected_scene_count"] == 6
    assert all(row["wrs_path"] == 167 and row["wrs_row"] == 71 for row in report["selected_scenes"])
