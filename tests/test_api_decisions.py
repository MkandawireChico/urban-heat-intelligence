"""HTTP contract tests for decision record creation and audit history."""
from fastapi.testclient import TestClient

from heatadapt.api import app

client = TestClient(app)


def record():
    return {
        "decision_id": "HTTP-DEC-001",
        "title": "Hypothetical planning decision",
        "question": "Which option requires further appraisal?",
        "status": "proposed",
        "geography": {
            "analysis_unit": "planning area",
            "boundary_dataset_id": "placeholder-boundary",
            "boundary_version": "unverified",
        },
        "options": [
            {
                "option_id": "option-a",
                "description": "Option A",
                "disposition": "considered",
            }
        ],
        "evidence_links": [],
        "data_links": [],
        "assumptions": [],
        "method": {
            "description": "No analysis performed",
            "version": "1.0",
            "parameters": {},
        },
        "constraints": [{"constraint": "Land access", "status": "pending"}],
        "equity_assessment": {
            "status": "not_assessed",
            "assessment_id": "",
            "unresolved_impacts": ["Not assessed"],
        },
        "uncertainty": ["Local evidence unavailable"],
        "missing_data": ["Validated data"],
        "exclusions": [],
        "review": {
            "reviewer": "",
            "review_date": "",
            "comments": "",
            "unresolved_conditions": [],
        },
        "decision": {
            "outcome": "pending",
            "decision_maker": "",
            "rationale": "",
            "conditions": [],
        },
        "monitoring": [],
    }


def test_create_read_and_list_decision_records(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "api.sqlite3"))
    response = client.post("/api/v1/decisions", json={"record": record()})
    assert response.status_code == 201
    assert response.json()["version"] == 1

    read = client.get("/api/v1/decisions/HTTP-DEC-001")
    assert read.status_code == 200
    assert read.json()["record"]["status"] == "proposed"

    listing = client.get("/api/v1/decisions")
    assert listing.status_code == 200
    assert len(listing.json()) == 1


def test_decision_history_endpoint_verifies_append_only_updates(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "api.sqlite3"))
    client.post("/api/v1/decisions", json={"record": record()})
    revised = record()
    revised["status"] = "evidence_review"

    response = client.put(
        "/api/v1/decisions/HTTP-DEC-001",
        json={"record": revised, "expected_version": 1},
    )
    assert response.status_code == 200
    assert response.json()["version"] == 2

    history = client.get("/api/v1/decisions/HTTP-DEC-001/history")
    assert history.status_code == 200
    assert history.json()["verified"] is True
    assert len(history.json()["events"]) == 2


def test_decision_update_rejects_stale_version(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "api.sqlite3"))
    client.post("/api/v1/decisions", json={"record": record()})
    revised = record()
    revised["status"] = "evidence_review"
    client.put(
        "/api/v1/decisions/HTTP-DEC-001",
        json={"record": revised, "expected_version": 1},
    )
    conflict = client.put(
        "/api/v1/decisions/HTTP-DEC-001",
        json={"record": record(), "expected_version": 1},
    )
    assert conflict.status_code == 409


def test_decision_api_rejects_invalid_schema(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "api.sqlite3"))
    incomplete = record()
    incomplete.pop("monitoring")
    response = client.post("/api/v1/decisions", json={"record": incomplete})
    assert response.status_code == 422
