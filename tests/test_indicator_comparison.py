from __future__ import annotations

import json

import pytest

from heatadapt.indicator_comparison import (
    IndicatorComparisonError,
    compare_indicator_profiles,
)


def _write(path, data):
    path.write_text(json.dumps(data))
    return path


def _refresh_review(path, profile_path):
    import hashlib

    data = json.loads(path.read_text())
    data["profile_sha256"] = hashlib.sha256(profile_path.read_bytes()).hexdigest()
    path.write_text(json.dumps(data))


def _fixture(tmp_path):
    boundary = {"sha256": "a" * 64, "id_field": "ward_code"}
    left = {
        "record_type": "multi_source_heat_vulnerability_profile",
        "boundary": boundary,
        "indicators": [
            {
                "indicator_id": "heat",
                "domain": "heat_hazard",
                "unit": "degrees_Celsius",
                "spatial_method": "cell-centre mean",
                "boundary_version": "v1",
                "reference_period": "2020-JJA",
                "temporal_granularity": "season",
                "construct_id": "satellite_lst",
                "numerator_definition": "sum of valid pixel values",
                "denominator_definition": "valid pixels",
                "spatial_resolution": "30m",
                "aggregation_method": "arithmetic mean",
                "source_id": "landsat",
                "source_version": "C2",
            }
        ],
        "records": [
            {
                "ward_code": "W1",
                "heat": 30.0,
                "indicator_statuses": {"heat": "observed"},
                "indicator_coverage": {"heat": 0.9},
            },
            {
                "ward_code": "W2",
                "heat": 0.0,
                "indicator_statuses": {"heat": "observed"},
                "indicator_coverage": {"heat": 1.0},
            },
        ],
    }
    right = json.loads(json.dumps(left))
    right["indicators"][0]["indicator_id"] = "heat"
    right["indicators"][0]["reference_period"] = "2021-JJA"
    right["indicators"][0]["source_version"] = "C2"
    right["records"][0]["heat"] = 31.5
    right["records"][1]["heat"] = 0.0
    for row in right["records"]:
        row["indicator_statuses"] = {"heat": "observed"}
        row["indicator_coverage"] = {"heat": 0.95}
    left_path = _write(tmp_path / "left.json", left)
    right_path = _write(tmp_path / "right.json", right)
    import hashlib

    left_review = _write(
        tmp_path / "left-review.json",
        {
            "record_type": "indicator_review_assessment",
            "profile_sha256": hashlib.sha256(left_path.read_bytes()).hexdigest(),
            "indicators": [{"indicator_id": "heat", "status": "approved_for_screening"}],
        },
    )
    right_review = _write(
        tmp_path / "right-review.json",
        {
            "record_type": "indicator_review_assessment",
            "profile_sha256": hashlib.sha256(right_path.read_bytes()).hexdigest(),
            "indicators": [{"indicator_id": "heat", "status": "approved_for_screening"}],
        },
    )
    request = _write(
        tmp_path / "request.json",
        {
            "schema_version": "1.0",
            "comparisons": [
                {
                    "comparison_id": "heat-year-change",
                    "intent": "temporal_change",
                    "left_indicator_id": "heat",
                    "right_indicator_id": "heat",
                    "minimum_coverage_fraction": 0.8,
                }
            ],
        },
    )
    return left_path, right_path, request, left_review, right_review


def test_compares_approved_temporally_compatible_indicators(tmp_path):
    paths = _fixture(tmp_path)
    result = compare_indicator_profiles(*paths)
    comparison = result["comparisons"][0]
    assert result["status"] == "comparable"
    assert comparison["areas"][0]["right_minus_left"] == pytest.approx(1.5)
    assert comparison["areas"][1]["right_minus_left"] == 0
    assert comparison["compared_area_count"] == 2


def test_missing_review_blocks_comparison(tmp_path):
    paths = list(_fixture(tmp_path))
    import hashlib

    paths[3] = _write(
        tmp_path / "left-review.json",
        {
            "record_type": "indicator_review_assessment",
            "profile_sha256": hashlib.sha256(paths[0].read_bytes()).hexdigest(),
            "indicators": [],
        },
    )
    result = compare_indicator_profiles(*paths)
    assert result["status"] == "not_comparable"
    assert any("left indicator" in reason for reason in result["comparisons"][0]["blockers"])


def test_unit_mismatch_blocks_comparison(tmp_path):
    paths = list(_fixture(tmp_path))
    right = json.loads(paths[1].read_text())
    right["indicators"][0]["unit"] = "kelvin"
    paths[1].write_text(json.dumps(right))
    _refresh_review(paths[4], paths[1])
    result = compare_indicator_profiles(*paths)
    assert result["comparisons"][0]["compatibility"] == "not_comparable"
    assert "unit differs" in result["comparisons"][0]["blockers"]


def test_temporal_change_requires_denominator_metadata(tmp_path):
    paths = list(_fixture(tmp_path))
    right = json.loads(paths[1].read_text())
    right["indicators"][0]["denominator_definition"] = None
    paths[1].write_text(json.dumps(right))
    _refresh_review(paths[4], paths[1])
    result = compare_indicator_profiles(*paths)
    assert result["comparisons"][0]["compatibility"] == "not_comparable"
    assert any(
        "denominator_definition is required" in x for x in result["comparisons"][0]["blockers"]
    )


def test_same_period_requires_matching_reference_period(tmp_path):
    paths = list(_fixture(tmp_path))
    request = json.loads(paths[2].read_text())
    request["comparisons"][0]["intent"] = "same_period"
    paths[2].write_text(json.dumps(request))
    result = compare_indicator_profiles(*paths)
    assert result["comparisons"][0]["compatibility"] == "not_comparable"


def test_area_coverage_threshold_preserves_zero_and_excludes_missing(tmp_path):
    paths = list(_fixture(tmp_path))
    left = json.loads(paths[0].read_text())
    left["records"][0]["indicator_coverage"]["heat"] = 0.2
    left["records"][1]["indicator_statuses"]["heat"] = "missing"
    left["records"][1]["heat"] = None
    paths[0].write_text(json.dumps(left))
    _refresh_review(paths[3], paths[0])
    result = compare_indicator_profiles(*paths)
    areas = result["comparisons"][0]["areas"]
    assert areas[0]["status"] == "not_comparable_for_area"
    assert areas[1]["status"] == "not_comparable_for_area"
    assert areas[1]["right_minus_left"] is None


def test_rejects_different_boundary_versions(tmp_path):
    paths = list(_fixture(tmp_path))
    right = json.loads(paths[1].read_text())
    right["boundary"]["sha256"] = "b" * 64
    paths[1].write_text(json.dumps(right))
    _refresh_review(paths[4], paths[1])
    with pytest.raises(IndicatorComparisonError, match="different boundary"):
        compare_indicator_profiles(*paths)


def test_review_must_be_bound_to_exact_profile_snapshot(tmp_path):
    paths = list(_fixture(tmp_path))
    review = json.loads(paths[3].read_text())
    review["profile_sha256"] = "f" * 64
    paths[3].write_text(json.dumps(review))
    with pytest.raises(IndicatorComparisonError, match="not bound"):
        compare_indicator_profiles(*paths)


def test_missing_construct_metadata_blocks_same_period_comparison(tmp_path):
    paths = list(_fixture(tmp_path))
    right = json.loads(paths[1].read_text())
    right["indicators"][0]["construct_id"] = None
    paths[1].write_text(json.dumps(right))
    _refresh_review(paths[4], paths[1])
    result = compare_indicator_profiles(*paths)
    assert result["comparisons"][0]["compatibility"] == "not_comparable"
    assert "construct_id is required for comparison" in result["comparisons"][0]["blockers"]


def test_area_exclusions_raise_overall_review_status(tmp_path):
    paths = list(_fixture(tmp_path))
    left = json.loads(paths[0].read_text())
    left["records"][0]["indicator_coverage"]["heat"] = 0.1
    paths[0].write_text(json.dumps(left))
    _refresh_review(paths[3], paths[0])
    result = compare_indicator_profiles(*paths)
    assert result["status"] == "review_required"
    assert result["comparisons"][0]["comparison_status"] == "review_required"
