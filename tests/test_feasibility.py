from __future__ import annotations

import pytest

from heatadapt.feasibility import (
    FeasibilityAssessmentError,
    assess_intervention_feasibility,
)


def _manifest():
    return {
        "schema_version": "1.0",
        "assessment_id": "FA-001",
        "intervention_id": "urban-tree-canopy",
        "site_id": "SITE-01",
        "geography": "Illustrative site",
        "boundary_version": "ward-boundary-v1",
        "lifecycle_years": 5,
        "cost_unit": "MWK",
        "criteria": [
            {
                "criterion_id": key,
                "verdict": "verified",
                "rationale": "Reviewed site record",
                "evidence_reference": f"evidence://{key}",
            }
            for key in (
                "land_access",
                "water_supply",
                "maintenance_capacity",
                "delivery_responsibility",
                "infrastructure_safety",
                "community_acceptance",
                "environmental_suitability",
                "equity_safeguards",
            )
        ],
        "lifecycle_costs": {
            "installation": 100000,
            "annual_maintenance": 10000,
            "water_and_operations": 2000,
            "staffing": 3000,
            "replacement": 15000,
            "land_and_access": 0,
            "monitoring": 1000,
        },
    }


def test_complete_verified_assessment_is_feasible_for_review():
    result = assess_intervention_feasibility(_manifest())
    assert result["status"] == "feasible_for_review"
    assert result["known_cost_subtotal"] == 195000
    assert result["cost_total_status"] == "complete"


def test_missing_criterion_requires_review_not_failure():
    manifest = _manifest()
    manifest["criteria"] = manifest["criteria"][:-1]
    result = assess_intervention_feasibility(manifest)
    assert result["status"] == "review_required"
    assert result["missing_criteria"] == ["equity_safeguards"]


def test_failed_critical_site_condition_blocks_feasibility():
    manifest = _manifest()
    manifest["criteria"][0]["verdict"] = "failed"
    result = assess_intervention_feasibility(manifest)
    assert result["status"] == "not_feasible"
    assert result["failed_criteria"]


def test_partial_or_not_applicable_never_passes_as_fully_feasible():
    manifest = _manifest()
    manifest["criteria"][0]["verdict"] = "partial"
    assert assess_intervention_feasibility(manifest)["status"] == "review_required"
    manifest = _manifest()
    manifest["criteria"][0]["verdict"] = "not_applicable"
    assert assess_intervention_feasibility(manifest)["status"] == "review_required"


def test_unknown_costs_are_not_zero_and_prevent_complete_status():
    manifest = _manifest()
    manifest["lifecycle_costs"]["water_and_operations"] = None
    result = assess_intervention_feasibility(manifest)
    assert result["status"] == "review_required"
    assert result["known_cost_subtotal"] == 185000
    assert result["missing_cost_categories"] == ["water_and_operations"]
    assert result["cost_total_status"] == "incomplete_known_subtotal_only"


def test_zero_cost_is_preserved_as_known_value():
    manifest = _manifest()
    manifest["lifecycle_costs"]["land_and_access"] = 0
    result = assess_intervention_feasibility(manifest)
    assert result["lifecycle_costs"]["land_and_access"] == 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("lifecycle_years", 0),
        ("lifecycle_years", True),
        ("cost_unit", ""),
        ("schema_version", "2.0"),
    ],
)
def test_rejects_invalid_manifest_fields(field, value):
    manifest = _manifest()
    manifest[field] = value
    with pytest.raises(FeasibilityAssessmentError):
        assess_intervention_feasibility(manifest)


def test_criterion_requires_evidence_reference_for_verified_verdict():
    manifest = _manifest()
    manifest["criteria"][0]["evidence_reference"] = ""
    with pytest.raises(FeasibilityAssessmentError, match="evidence reference"):
        assess_intervention_feasibility(manifest)


def test_costs_reject_negative_and_nonfinite_values():
    manifest = _manifest()
    manifest["lifecycle_costs"]["installation"] = -1
    with pytest.raises(FeasibilityAssessmentError):
        assess_intervention_feasibility(manifest)
    manifest = _manifest()
    manifest["lifecycle_costs"]["installation"] = float("nan")
    with pytest.raises(FeasibilityAssessmentError):
        assess_intervention_feasibility(manifest)
