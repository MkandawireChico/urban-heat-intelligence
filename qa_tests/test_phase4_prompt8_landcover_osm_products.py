from __future__ import annotations

import pytest

from scripts.build_phase4_prompt8_landcover_osm_products import (
    summarise_worldcover,
    validate_osm_snapshot,
)


def worldcover_fixture() -> dict:
    legend = {"10": "tree_cover", "50": "built_up"}
    return {
        "area_id_field": "ID_",
        "class_legend": legend,
        "records": [
            {
                "ID_": "A",
                "valid_classified_area_km2": 2.0,
                "class_area_km2": {"10": 1.25, "50": 0.75},
                "class_fraction": {"10": 0.625, "50": 0.375},
                "valid_pixel_count": 200,
                "nodata_pixel_count": 0,
                "unsupported_class_pixel_count": 0,
            },
            {
                "ID_": "B",
                "valid_classified_area_km2": 1.0,
                "class_area_km2": {"10": 0.5, "50": 0.5},
                "class_fraction": {"10": 0.5, "50": 0.5},
                "valid_pixel_count": 100,
                "nodata_pixel_count": 0,
                "unsupported_class_pixel_count": 0,
            },
        ],
    }


def test_worldcover_class_areas_and_fractions_reconcile() -> None:
    result = summarise_worldcover(worldcover_fixture(), expected_area_count=2)
    assert result["class_area_km2"] == {"10": 1.75, "50": 1.25}
    assert result["valid_classified_area_km2"] == 3.0
    assert result["valid_pixel_count"] == 300


def test_worldcover_rejects_unrecognised_class_code() -> None:
    data = worldcover_fixture()
    data["class_legend"]["999"] = "unknown"
    with pytest.raises(ValueError, match="unsupported class codes"):
        summarise_worldcover(data, expected_area_count=2)


def test_worldcover_rejects_area_or_fraction_mismatch() -> None:
    data = worldcover_fixture()
    data["records"][0]["class_fraction"]["10"] = 0.7
    with pytest.raises(ValueError, match="fractions do not sum"):
        summarise_worldcover(data, expected_area_count=2)


def test_osm_snapshot_requires_timestamp_odbl_and_healthcare_fields() -> None:
    metadata = {
        "retrieved_at_utc": "2027-01-01T06:00:00+00:00",
        "source": {
            "licence": "Open Database License (ODbL)",
            "attribution": "© OpenStreetMap contributors",
            "osm_base_timestamp": "2027-01-01T05:41:48Z",
            "batch_count": 16,
            "acquisition_method": "16 spatial batches",
            "boundary_status": "provisional_not_authoritative",
        },
        "results": {"features_written": 100},
    }
    records = [{
        "mapped_healthcare_facility_count": 2,
        "mapped_building_count_per_km2": 10.0,
        "mapped_road_length_km_per_km2": 4.0,
    } for _ in range(2)]
    report = {
        "provenance": {
            "osm_base_timestamp": "2027-01-01T05:41:48Z",
            "osm_licence": "Open Database License (ODbL)",
            "osm_attribution": "© OpenStreetMap contributors",
        },
        "records": records,
    }
    result = validate_osm_snapshot(metadata, report, expected_area_count=2)
    assert result["relations_included"] is False
    assert result["osm_feature_count"] == 100


def test_osm_snapshot_rejects_missing_healthcare_metrics() -> None:
    metadata = {
        "retrieved_at_utc": "2027-01-01T06:00:00+00:00",
        "source": {
            "licence": "Open Database License (ODbL)",
            "attribution": "© OpenStreetMap contributors",
            "osm_base_timestamp": "2027-01-01T05:41:48Z",
            "batch_count": 16,
            "acquisition_method": "16 spatial batches",
            "boundary_status": "provisional_not_authoritative",
        },
        "results": {"features_written": 10},
    }
    report = {
        "provenance": {
            "osm_base_timestamp": "2027-01-01T05:41:48Z",
            "osm_licence": "Open Database License (ODbL)",
            "osm_attribution": "© OpenStreetMap contributors",
        },
        "records": [{
            "mapped_building_count_per_km2": 10,
            "mapped_road_length_km_per_km2": 4,
        }],
    }
    with pytest.raises(ValueError, match="healthcare counts"):
        validate_osm_snapshot(metadata, report, expected_area_count=1)
