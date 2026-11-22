from __future__ import annotations

from typing import Any

import pytest

from heatadapt import stac


class FakeSearch:
    def items_as_dicts(self):
        return [
            {
                "id": "S2A_TEST_SCENE",
                "collection": "sentinel-2-l2a",
                "geometry": {"type": "Polygon", "coordinates": []},
                "bbox": [33.7, -15.9, 35.0, -14.5],
                "properties": {
                    "datetime": "2025-10-15T08:12:00Z",
                    "eo:cloud_cover": 7.5,
                    "platform": "sentinel-2a",
                    "instruments": ["msi"],
                    "processing:level": "L2A",
                    "proj:epsg": 32736,
                    "gsd": 10,
                },
                "assets": {
                    "B04": {
                        "href": "https://example.test/B04.jp2",
                        "type": "image/jp2",
                        "roles": ["data"],
                    },
                    "thumbnail": {"href": "https://example.test/preview.jpg"},
                    "metadata": {"title": "metadata without href"},
                },
            }
        ]


class FakeCatalog:
    def __init__(self):
        self.arguments: dict[str, Any] | None = None

    def search(self, **kwargs):
        self.arguments = kwargs
        return FakeSearch()


def test_search_stac_scenes_returns_auditable_metadata(monkeypatch):
    catalog = FakeCatalog()
    monkeypatch.setattr(stac.Client, "open", lambda endpoint: catalog)

    scenes = stac.search_stac_scenes(
        collection_ids=["sentinel-2-l2a"],
        intersects={
            "type": "Polygon",
            "coordinates": [[[33.7, -15.9], [35.0, -15.9], [35.0, -14.5], [33.7, -15.9]]],
        },
        datetime_range="2025-10-01/2025-11-01",
        max_cloud_cover=20,
        limit=25,
    )

    assert len(scenes) == 1
    assert scenes[0].item_id == "S2A_TEST_SCENE"
    assert scenes[0].cloud_cover_percent == 7.5
    assert scenes[0].processing_level == "L2A"
    assert scenes[0].epsg == 32736
    assert scenes[0].ground_sample_distance_meters == 10
    assert scenes[0].bbox == (33.7, -15.9, 35.0, -14.5)
    assert scenes[0].asset_metadata["B04"]["roles"] == ["data"]
    assert scenes[0].assets == {
        "B04": "https://example.test/B04.jp2",
        "thumbnail": "https://example.test/preview.jpg",
    }
    assert catalog.arguments is not None
    assert catalog.arguments["collections"] == ["sentinel-2-l2a"]
    assert catalog.arguments["max_items"] == 25
    assert catalog.arguments["query"] == {"eo:cloud_cover": {"lte": 20}}


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"collection_ids": []}, "collection ID"),
        ({"datetime_range": ""}, "datetime_range"),
        ({"limit": 0}, "limit"),
        ({"max_cloud_cover": 101}, "max_cloud_cover"),
        ({"intersects": {"type": "Point", "coordinates": [0, 0]}}, "Polygon"),
    ],
)
def test_rejects_invalid_search_parameters(overrides, message):
    arguments = {
        "collection_ids": ["sentinel-2-l2a"],
        "intersects": {"type": "Polygon", "coordinates": []},
        "datetime_range": "2025-01-01/2025-02-01",
    }
    arguments.update(overrides)

    with pytest.raises(ValueError, match=message):
        stac.search_stac_scenes(**arguments)


def test_select_comparable_scenes_applies_explicit_temporal_and_sensor_rules():
    from heatadapt.stac import SceneRecord, select_comparable_scenes

    def scene(scene_id, acquired, cloud, platform="landsat-8", level="L2SP"):
        return SceneRecord(
            item_id=scene_id,
            collection_id="landsat-c2-l2",
            acquired_at=acquired,
            cloud_cover_percent=cloud,
            platform=platform,
            instruments=("OLI", "TIRS"),
            assets={},
            geometry=None,
            processing_level=level,
        )

    candidates = [
        scene("scene-b", "2025-11-15T07:40:00Z", 18),
        scene("scene-a", "2025-10-15T07:40:00Z", 12),
        scene("cloudy", "2025-10-25T07:40:00Z", 65),
        scene("other-platform", "2025-10-20T07:40:00Z", 10, platform="landsat-9"),
        scene("wrong-level", "2025-10-22T07:40:00Z", 10, level="L1TP"),
        scene("outside-window", "2025-12-15T07:40:00Z", 10),
    ]
    selection = select_comparable_scenes(
        candidates,
        start_date="2025-10-01",
        end_date="2025-11-30",
        max_cloud_cover=30,
        allowed_platforms=["landsat-8"],
        required_processing_level="L2SP",
        target_months=[10, 11],
    )

    assert [item.item_id for item in selection.selected] == ["scene-a", "scene-b"]
    assert {item["reason"] for item in selection.rejected} == {
        "cloud_cover_above_limit",
        "platform_not_allowed",
        "processing_level_mismatch",
        "outside_date_window",
    }
    assert selection.criteria["timezone"] == "UTC"


def test_select_comparable_scenes_rejects_missing_metadata_and_invalid_window():
    from heatadapt.stac import SceneRecord, select_comparable_scenes

    missing = SceneRecord(
        item_id="missing",
        collection_id="landsat-c2-l2",
        acquired_at=None,
        cloud_cover_percent=None,
        platform=None,
        instruments=(),
        assets={},
        geometry=None,
        processing_level=None,
    )
    with pytest.raises(ValueError, match="Only 0 scenes"):
        select_comparable_scenes(
            [missing],
            start_date="2025-10-01",
            end_date="2025-11-30",
            max_cloud_cover=30,
            allowed_platforms=["landsat-8"],
            required_processing_level="L2SP",
        )
    with pytest.raises(ValueError, match="must not precede"):
        select_comparable_scenes(
            [],
            start_date="2025-11-30",
            end_date="2025-10-01",
            max_cloud_cover=30,
            allowed_platforms=["landsat-8"],
            required_processing_level="L2SP",
        )
