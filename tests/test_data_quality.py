"""Tests for metadata-led data quality screening."""

from datetime import date

from heatadapt.data_quality import assess_metadata


def assess(**overrides: object):
    values: dict[str, object] = {
        "dataset_id": "landsat-test",
        "file_name": "scene.tif",
        "file_size_bytes": 1024,
        "sha256": "a" * 64,
        "retrieved_date": date(2026, 11, 22),
        "data_start": date(2024, 1, 1),
        "data_end": date(2024, 12, 31),
        "declared_crs": "EPSG:4326",
        "expected_crs": "EPSG:4326",
        "feature_count": 26,
        "invalid_geometry_count": 0,
        "missing_required_count": 0,
        "required_value_count": 100,
        "nodata_cell_count": 0,
        "total_cell_count": 1000,
    }
    values.update(overrides)
    return assess_metadata(**values)  # type: ignore[arg-type]


def test_metadata_assessment_never_claims_file_checksum_verified() -> None:
    result = assess()

    assert result.assessment_status == "metadata_assessment"
    assert result.decision_gate == "review_required"
    assert result.checksum_verified is False
    assert any("did not read or inspect" in item for item in result.limitations)


def test_crs_mismatch_places_dataset_on_hold() -> None:
    result = assess(declared_crs="EPSG:32736")

    assert result.decision_gate == "hold"
    check = next(item for item in result.checks if item.check_id == "coordinate_reference_system")
    assert check.status == "fail"


def test_invalid_geometries_place_dataset_on_hold() -> None:
    result = assess(invalid_geometry_count=2)

    assert result.decision_gate == "hold"
    check = next(item for item in result.checks if item.check_id == "invalid_geometries")
    assert check.status == "fail"


def test_missing_values_are_reported_as_warning_not_silently_ignored() -> None:
    result = assess(missing_required_count=15, required_value_count=100)

    check = next(item for item in result.checks if item.check_id == "required_attributes")
    assert check.status == "warning"
    assert "15.0%" in check.detail
    assert result.decision_gate == "review_required"


def test_temporal_range_after_retrieval_is_rejected() -> None:
    result = assess(data_end=date(2027, 1, 1))

    check = next(item for item in result.checks if item.check_id == "temporal_coverage")
    assert check.status == "fail"
    assert result.decision_gate == "hold"


def test_missing_quality_inputs_are_marked_not_assessed() -> None:
    result = assess(
        declared_crs=None,
        expected_crs=None,
        feature_count=None,
        invalid_geometry_count=None,
        missing_required_count=None,
        required_value_count=None,
        nodata_cell_count=None,
        total_cell_count=None,
        data_start=None,
        data_end=None,
    )

    assert all(
        item.status == "not_assessed"
        for item in result.checks
        if item.check_id
        in {
            "temporal_coverage",
            "coordinate_reference_system",
            "feature_count",
            "invalid_geometries",
            "required_attributes",
            "raster_nodata",
        }
    )


def test_invalid_geometry_count_cannot_exceed_feature_count() -> None:
    result = assess(feature_count=5, invalid_geometry_count=6)

    check = next(item for item in result.checks if item.check_id == "invalid_geometries")
    assert check.status == "fail"
    assert result.decision_gate == "hold"


def test_reported_positive_feature_count_is_not_treated_as_complete() -> None:
    result = assess(feature_count=26, invalid_geometry_count=0)

    check = next(item for item in result.checks if item.check_id == "feature_count")
    assert check.status == "warning"
    assert "completeness are not established" in check.detail


def test_direct_assessment_rejects_invalid_digest_format() -> None:
    result = assess(sha256="not-a-sha256")

    check = next(item for item in result.checks if item.check_id == "checksum_format")
    assert check.status == "fail"
    assert result.decision_gate == "hold"
