from __future__ import annotations

from scripts.audit_alternative_landsat_acquisitions import BASELINE, classify


def feature(item_id: str, date: str, *, level: str = "L2SP",
            platform: str = "landsat-8", path: int = 167, row: int = 71,
            assets: tuple[str, ...] = ("lwir11", "qa_pixel", "qa_radsat", "qa")) -> dict:
    return {
        "id": item_id,
        "geometry": {"type": "Polygon", "coordinates": [[[34.98, -15.82],
            [35.02, -15.82], [35.02, -15.78], [34.98, -15.78], [34.98, -15.82]]]},
        "properties": {
            "datetime": date, "platform": platform, "landsat:processing_level": level,
            "landsat:wrs_path": path, "landsat:wrs_row": row, "eo:cloud_cover": 2.5,
        },
        "assets": {name: {"href": f"https://example.test/{name}.tif"} for name in assets},
    }


def test_classify_keeps_only_intersecting_l2sp_landsat8_and9_with_thermal_asset():
    aoi = __import__("shapely.geometry", fromlist=["box"]).box(34.97, -15.83, 35.03, -15.77)
    items = [
        feature("LC09_L2SP_167071_20250914_02_T1", "2025-09-14T08:00:00Z", platform="landsat-9"),
        feature("LC09_L2SP_167071_20261001_02_T1", "2026-10-01T08:00:00Z", platform="landsat-9"),
        feature("LC08_L2SR_167071_20261010_02_T1", "2026-10-10T08:00:00Z", level="L2SR"),
        feature("LC08_L2SP_167071_20261011_02_T1", "2026-10-11T08:00:00Z",
                assets=("qa_pixel", "qa_radsat", "qa")),
        feature("LC08_L2SP_167071_20261012_02_T1", "2026-10-12T08:00:00Z",
                assets=("lwir11", "qa_pixel", "qa_radsat", "qa")),
    ]
    items[-1]["geometry"] = {"type": "Polygon", "coordinates": [[[36, -15.82],
        [36.1, -15.82], [36.1, -15.78], [36, -15.78], [36, -15.82]]]}
    result = classify(items, aoi)
    assert result["catalogue_record_count"] == 5
    assert result["eligible_l2sp_scene_count"] == 2
    assert result["eligible_nonbaseline_scene_count"] == 1
    assert result["baseline_scene_count_found"] == 1
    assert result["eligible_with_required_qa_asset_metadata_count"] == 2


def test_classify_counts_missing_qa_assets_without_dropping_scene():
    aoi = __import__("shapely.geometry", fromlist=["box"]).box(34.97, -15.83, 35.03, -15.77)
    item = feature("LC08_L2SP_167071_20261001_02_T1", "2026-10-01T08:00:00Z",
                   assets=("lwir11",))
    result = classify([item], aoi)
    assert result["eligible_l2sp_scene_count"] == 1
    assert result["eligible_missing_required_qa_asset_metadata_count"] == 1


def test_baseline_scene_ids_are_fixed_and_explicit():
    assert len(BASELINE) == 5
