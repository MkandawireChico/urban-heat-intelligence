from __future__ import annotations

import hashlib
import json
from datetime import date

import pytest

from heatadapt.indicator_review import IndicatorReviewError, assess_indicator_reviews

CRITERIA = [
    "source_authority",
    "construct_validity",
    "geographic_allocation",
    "temporal_relevance",
    "denominator_integrity",
    "privacy_and_ethics",
    "uncertainty_and_missingness",
    "representativeness",
    "transferability",
    "decision_relevance",
]


def _inputs(tmp_path, overrides=None):
    profile_path = tmp_path / "profile.json"
    profile = {
        "record_type": "multi_source_heat_vulnerability_profile",
        "indicators": [{"indicator_id": "heat_mean"}],
    }
    profile_path.write_text(json.dumps(profile))
    criteria = {
        key: {
            "verdict": "pass",
            "evidence_reference": f"review-notes#{key}",
            "notes": f"Reviewed {key}.",
        }
        for key in CRITERIA
    }
    review = {
        "indicator_id": "heat_mean",
        "reviewer": "Independent reviewer",
        "review_date": date.today().isoformat(),
        "rationale": "Suitable for cautious screening.",
        "criteria": criteria,
    }
    if overrides:
        overrides(review)
    manifest_path = tmp_path / "review.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "profile_sha256": hashlib.sha256(profile_path.read_bytes()).hexdigest(),
                "reviews": [review],
            }
        )
    )
    return profile_path, manifest_path


def test_all_passes_approve_for_screening_only(tmp_path):
    profile, manifest = _inputs(tmp_path)
    result = assess_indicator_reviews(profile, manifest)
    assert result["status"] == "approved_for_screening"
    assert result["summary"]["approved_for_screening"] == 1
    assert "not scientifically validated" in result["limitations"][0]


def test_failed_critical_criterion_rejects_indicator(tmp_path):
    def change(review):
        review["criteria"]["privacy_and_ethics"] = {
            "verdict": "fail",
            "notes": "Disclosure risk is unresolved.",
        }

    profile, manifest = _inputs(tmp_path, change)
    result = assess_indicator_reviews(profile, manifest)
    assert result["indicators"][0]["status"] == "rejected"


def test_concern_blocks_approval(tmp_path):
    def change(review):
        review["criteria"]["transferability"] = {
            "verdict": "concern",
            "notes": "Evidence comes from a different climate context.",
        }

    profile, manifest = _inputs(tmp_path, change)
    result = assess_indicator_reviews(profile, manifest)
    assert result["status"] == "review_required"


def test_unassessed_criterion_blocks_approval(tmp_path):
    def change(review):
        review["criteria"].pop("representativeness")

    profile, manifest = _inputs(tmp_path, change)
    result = assess_indicator_reviews(profile, manifest)
    assert result["indicators"][0]["missing_criteria"] == ["representativeness"]
    assert result["status"] == "review_required"


def test_missing_review_is_explicit(tmp_path):
    profile_path = tmp_path / "profile.json"
    profile_path.write_text(
        json.dumps(
            {
                "record_type": "multi_source_heat_vulnerability_profile",
                "indicators": [{"indicator_id": "heat_mean"}],
            }
        )
    )
    manifest = tmp_path / "review.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "profile_sha256": hashlib.sha256(profile_path.read_bytes()).hexdigest(),
                "reviews": [],
            }
        )
    )
    result = assess_indicator_reviews(profile_path, manifest)
    assert result["status"] == "review_required"
    assert len(result["indicators"][0]["missing_criteria"]) == len(CRITERIA)


def test_rejects_stale_profile_checksum(tmp_path):
    profile, manifest = _inputs(tmp_path)
    profile.write_text(profile.read_text() + " ")
    with pytest.raises(IndicatorReviewError, match="checksum"):
        assess_indicator_reviews(profile, manifest)


def test_rejects_pass_without_evidence_reference(tmp_path):
    def change(review):
        review["criteria"]["source_authority"]["evidence_reference"] = ""

    profile, manifest = _inputs(tmp_path, change)
    with pytest.raises(IndicatorReviewError, match="requires an evidence_reference"):
        assess_indicator_reviews(profile, manifest)


def test_rejects_duplicate_review_ids(tmp_path):
    profile, manifest = _inputs(tmp_path)
    data = json.loads(manifest.read_text())
    data["reviews"].append(data["reviews"][0])
    manifest.write_text(json.dumps(data))
    with pytest.raises(IndicatorReviewError, match="Duplicate review"):
        assess_indicator_reviews(profile, manifest)


def test_rejects_future_review_date(tmp_path):
    def change(review):
        review["review_date"] = "2999-01-01"

    profile, manifest = _inputs(tmp_path, change)
    with pytest.raises(IndicatorReviewError, match="future"):
        assess_indicator_reviews(profile, manifest)


def test_missing_overall_rationale_withholds_approval(tmp_path):
    def change(review):
        review["rationale"] = " "

    profile, manifest = _inputs(tmp_path, change)
    result = assess_indicator_reviews(profile, manifest)
    assert result["status"] == "review_required"
