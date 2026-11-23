from __future__ import annotations

from fastapi.testclient import TestClient

from heatadapt.api import app


def manifest(plan_id: str = "api-monitor-1") -> dict[str, object]:
    return {
        "schema_version": "1.0", "plan_id": plan_id,
        "intervention_id": "tree-canopy", "site_id": "site-1",
        "decision_id": None, "feasibility_assessment_id": "feasibility-1",
        "geography": "Blantyre, Malawi", "boundary_version": "provisional-2018",
        "evidence_references": [],
        "indicators": [{
            "indicator_id": "OUT-1", "indicator_type": "output",
            "name": "Trees planted", "unit": "trees",
            "measurement_method": "Count", "data_source": "Register",
            "collection_frequency": "Monthly", "responsible_party": "Implementer",
            "target_direction": "higher",
            "baseline": {"status": "unavailable", "date": None, "value": None,
                         "source_reference": None},
            "target": {"date": "2027-01-01", "value": 50, "rationale": "Project target"},
            "observations": [],
        }],
    }


def test_monitoring_api_create_read_update_history_and_conflict(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "api.sqlite3"))
    client = TestClient(app)
    created = client.post("/api/v1/monitoring-plans", json={"manifest": manifest()})
    assert created.status_code == 201
    assert created.json()["version"] == 1

    listed = client.get("/api/v1/monitoring-plans")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    read = client.get("/api/v1/monitoring-plans/api-monitor-1")
    assert read.status_code == 200
    assert read.json()["manifest"]["plan_id"] == "api-monitor-1"

    revised = manifest()
    revised["indicators"][0]["observations"] = [{
        "date": "2026-02-01", "value": 0,
        "verification_status": "recorded_unverified",
        "source_reference": "field-log", "verification_method": "Pending review",
    }]
    update = client.put(
        "/api/v1/monitoring-plans/api-monitor-1",
        json={"manifest": revised, "expected_version": 1},
    )
    assert update.status_code == 200
    assert update.json()["version"] == 2

    stale = client.put(
        "/api/v1/monitoring-plans/api-monitor-1",
        json={"manifest": revised, "expected_version": 1},
    )
    assert stale.status_code == 409

    history = client.get("/api/v1/monitoring-plans/api-monitor-1/history")
    assert history.status_code == 200
    assert history.json()["verified"] is True
    assert len(history.json()["events"]) == 2


def test_monitoring_api_duplicate_and_missing_records(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_MONITORING_DB", str(tmp_path / "api.sqlite3"))
    client = TestClient(app)
    assert client.post("/api/v1/monitoring-plans", json={"manifest": manifest()}).status_code == 201
    assert client.post("/api/v1/monitoring-plans", json={"manifest": manifest()}).status_code == 409
    assert client.get("/api/v1/monitoring-plans/unknown").status_code == 404
    assert client.get("/api/v1/monitoring-plans/unknown/history").status_code == 404
