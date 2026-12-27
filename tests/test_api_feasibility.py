from __future__ import annotations

from fastapi.testclient import TestClient

from heatadapt.api import app

client = TestClient(app)


def _payload():
    criteria = [
        {
            "criterion_id": key,
            "verdict": "verified",
            "rationale": "Reviewed",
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
    ]
    return {
        "manifest": {
            "schema_version": "1.0",
            "assessment_id": "FA-API-1",
            "intervention_id": "built-shade",
            "site_id": "SITE-API-1",
            "geography": "Test site",
            "boundary_version": "test-v1",
            "lifecycle_years": 3,
            "cost_unit": "MWK",
            "criteria": criteria,
            "lifecycle_costs": {
                "installation": 100,
                "annual_maintenance": 10,
                "water_and_operations": 5,
                "staffing": 5,
                "replacement": 20,
                "land_and_access": 0,
                "monitoring": 2,
            },
        }
    }


def test_feasibility_endpoint_returns_reviewable_assessment():
    response = client.post("/api/v1/interventions/feasibility-assess", json=_payload())
    assert response.status_code == 200
    assert response.json()["status"] == "feasible_for_review"
    assert response.json()["known_cost_subtotal"] == 186


def test_feasibility_endpoint_rejects_invalid_manifest():
    payload = _payload()
    payload["manifest"]["lifecycle_years"] = 0
    response = client.post("/api/v1/interventions/feasibility-assess", json=payload)
    assert response.status_code == 422
