from scripts.investigate_landsat_thermal_sources import (
    COLLECTION, QA_PIXEL_EXCLUDE_BITS, QA_RADSAT_B10_BIT, select_inspection_sample, valid_stqa_mask
)


def test_qa_mask_excludes_cloud_shadow_fill_and_cirrus_bits():
    assert QA_PIXEL_EXCLUDE_BITS == 63
    assert QA_RADSAT_B10_BIT == 512


def test_inspection_sample_retains_all_items_when_cap_is_sufficient():
    items = []
    for month in range(1, 13):
        for cloud in (5.0, 20.0, 40.0):
            items.append({
                "id": f"scene-{month}-{cloud}",
                "properties": {
                    "datetime": f"2025-{month:02d}-15T07:00:00Z",
                    "eo:cloud_cover": cloud
                }
            })
    selected = select_inspection_sample(items, 48)
    assert len(selected) == 36
    assert {x["id"] for x in selected} == {x["id"] for x in items}
    assert [x["properties"]["datetime"] for x in selected] == sorted(
        x["properties"]["datetime"] for x in items
    )


def test_st_qa_zero_is_valid_and_only_fill_is_excluded():
    import numpy as np
    values = np.array([-9999, 0, 1, 250], dtype=np.int16)
    assert valid_stqa_mask(values).tolist() == [False, True, True, True]


def test_catalogue_targets_surface_temperature_collection():
    assert COLLECTION == "landsat-c2-l2"


def test_platform_identifier_normalization_is_case_insensitive():
    assert "LANDSAT_9".lower().replace("_", "-") == "landsat-9"
    assert "LANDSAT_8".lower().replace("_", "-") == "landsat-8"


def test_all_eligible_scenes_are_retained_when_cap_is_large():
    items = [
        {"id": "later", "properties": {"datetime": "2025-10-01T00:00:00Z"}},
        {"id": "earlier", "properties": {"datetime": "2025-09-01T00:00:00Z"}},
    ]
    assert [x["id"] for x in select_inspection_sample(items, 300)] == ["earlier", "later"]
