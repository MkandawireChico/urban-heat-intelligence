"""Tests for the unified data-quality assessment compiler."""

import hashlib
import json

import pytest

from heatadapt.data_quality import (
    REQUIRED_REPORT_CATEGORIES,
    UnifiedAssessmentError,
    compile_assessment_file,
    compile_unified_assessment,
)


def _checks(status="passed"):
    return [
        {
            "check_id": f"check-{category}",
            "category": category,
            "status": status,
            "source_sha256": hashlib.sha256(category.encode()).hexdigest(),
            "summary": f"Reviewed {category} evidence.",
            "limitations": ["The check does not establish all forms of analytical fitness."],
            "reviewed_by": "independent-reviewer" if status == "passed" else None,
            "reviewed_at": "2026-11-23" if status == "passed" else None,
        }
        for category in REQUIRED_REPORT_CATEGORIES
    ]


def test_complete_reviewed_manifest_is_ready_but_not_catalogue_approval():
    report = compile_unified_assessment(_checks())

    assert report["overall_status"] == "ready_for_analysis"
    assert report["missing_categories"] == []
    assert report["check_count"] == len(REQUIRED_REPORT_CATEGORIES)
    assert any("does not inspect source files" in item for item in report["limitations"])
    assert any("catalogue promotion" in item for item in report["limitations"])


def test_missing_categories_require_review():
    report = compile_unified_assessment(_checks()[:3])

    assert report["overall_status"] == "review_required"
    assert set(report["missing_categories"]) == set(REQUIRED_REPORT_CATEGORIES[3:])


def test_explicit_hold_blocks_assessment():
    checks = _checks()
    checks[0]["status"] = "hold"

    report = compile_unified_assessment(checks)

    assert report["overall_status"] == "hold"
    assert report["status_counts"]["hold"] == 1


def test_pass_without_reviewer_is_downgraded():
    checks = _checks()
    checks[0]["reviewed_by"] = None

    report = compile_unified_assessment(checks)

    assert report["overall_status"] == "review_required"
    assert report["checks"][0]["status"] == "review_required"
    assert report["checks"][0]["review_note"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda checks: checks[1].update(check_id=checks[0]["check_id"]), "Duplicate check_id"),
        (lambda checks: checks[1].update(category=checks[0]["category"]), "Duplicate category"),
        (lambda checks: checks[0].update(source_sha256="not-a-checksum"), "SHA-256"),
        (lambda checks: checks[0].update(status="approved"), "Invalid status"),
    ],
)
def test_invalid_check_records_are_rejected(change, message):
    checks = _checks()
    change(checks)

    with pytest.raises(UnifiedAssessmentError, match=message):
        compile_unified_assessment(checks)


def test_manifest_file_is_hashed_and_compiled(tmp_path):
    manifest = tmp_path / "quality.json"
    payload = {"checks": _checks()}
    raw = json.dumps(payload).encode()
    manifest.write_bytes(raw)

    report = compile_assessment_file(str(manifest))

    assert report["overall_status"] == "ready_for_analysis"
    assert report["manifest_sha256"] == hashlib.sha256(raw).hexdigest()


def test_empty_manifest_is_hold():
    assert compile_unified_assessment([])["overall_status"] == "hold"


def test_pass_with_future_review_date_is_downgraded():
    checks = _checks()
    checks[0]["reviewed_at"] = "2999-01-01"

    report = compile_unified_assessment(checks)

    assert report["overall_status"] == "review_required"
    assert report["checks"][0]["status"] == "review_required"
    assert report["checks"][0]["review_note"] == "Review date cannot be in the future."
