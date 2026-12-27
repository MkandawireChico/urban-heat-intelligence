"""API contract tests for equity metric calculations."""

from fastapi.testclient import TestClient

from heatadapt.api import app

client = TestClient(app)


def payload(**overrides):
    values = {
        "metric_id": "EQ-01",
        "numerator": 45,
        "denominator": 100,
        "unit": "proportion",
        "source_ids": ["population-grid"],
        "source_versions": ["2025-v1"],
        "geography": "Blantyre ward",
        "boundary_version": "provisional-boundary-v1",
        "reference_period": "2025",
        "quality_gate_passed": True,
        "privacy_reviewed": True,
        "spatial_temporal_compatibility_confirmed": True,
    }
    values.update(overrides)
    return values


def test_equity_metric_api_returns_provisional_value():
    response = client.post("/api/v1/equity/metrics/calculate", json=payload())
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "calculated_provisional"
    assert result["value"] == 0.45
    assert result["source_versions"] == ["2025-v1"]
    assert "independent review" in result["explanation"].lower()


def test_equity_metric_api_blocks_when_quality_gate_is_pending():
    response = client.post(
        "/api/v1/equity/metrics/calculate",
        json=payload(quality_gate_passed=False),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "blocked_quality_gate"
    assert response.json()["value"] is None


def test_equity_metric_api_rejects_mismatched_source_provenance():
    response = client.post(
        "/api/v1/equity/metrics/calculate",
        json=payload(source_ids=["population-grid", "boundary"], source_versions=["v1"]),
    )
    assert response.status_code == 422


def test_equity_metric_api_does_not_convert_zero_denominator_to_zero():
    response = client.post(
        "/api/v1/equity/metrics/calculate",
        json=payload(denominator=0),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "not_calculable"
    assert response.json()["value"] is None


def test_equity_metric_api_requires_comparison_group_for_access_gap():
    response = client.post(
        "/api/v1/equity/metrics/calculate",
        json=payload(metric_id="EQ-04"),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "blocked_missing_data"
    assert response.json()["value"] is None
