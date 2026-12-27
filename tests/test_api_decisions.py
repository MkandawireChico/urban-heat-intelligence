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


def test_scenario_analysis_is_preserved_in_decision_audit_version(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "scenario.sqlite3"))
    client.post("/api/v1/decisions", json={"record": record()})
    revised = record()
    revised["status"] = "evidence_review"
    revised["method"]["parameters"]["scenario_sensitivity"] = {
        "analysis_run_id": "run-001",
        "request": {"scenarios": {"baseline": {"heat": 0.5}}},
        "result": {"status": "scenario_estimate", "results": []},
        "interpretation": "User-supplied assumptions only",
    }
    revised["assumptions"].append(
        {
            "assumption_id": "SCENARIO-run-001",
            "description": "Scenario sensitivity inputs and outputs",
            "origin": "scenario_only",
            "validation_status": "unvalidated",
            "owner": "User-supplied",
        }
    )
    response = client.put(
        "/api/v1/decisions/HTTP-DEC-001",
        json={"record": revised, "expected_version": 1},
    )
    assert response.status_code == 200
    saved = client.get("/api/v1/decisions/HTTP-DEC-001").json()
    assert saved["version"] == 2
    analysis = saved["record"]["method"]["parameters"]["scenario_sensitivity"]
    assert analysis["analysis_run_id"] == "run-001"
    history = client.get("/api/v1/decisions/HTTP-DEC-001/history").json()
    assert history["verified"] is True
    assert len(history["events"]) == 2


def test_approved_decision_cannot_be_silently_edited(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "approved.sqlite3"))
    client.post("/api/v1/decisions", json={"record": record()})
    revised = record()
    revised["status"] = "evidence_review"
    first_update = client.put(
        "/api/v1/decisions/HTTP-DEC-001",
        json={"record": revised, "expected_version": 1},
    )
    assert first_update.status_code == 200
    revised["status"] = "reviewed"
    second_update = client.put(
        "/api/v1/decisions/HTTP-DEC-001",
        json={"record": revised, "expected_version": 2},
    )
    assert second_update.status_code == 200
    revised["status"] = "approved"
    revised["constraints"] = [{"constraint": "Land access", "status": "pass"}]
    revised["review"] = {
        "reviewer": "Independent reviewer",
        "review_date": "2026-11-22",
        "comments": "Formal review completed",
        "unresolved_conditions": [],
    }
    revised["decision"] = {
        "outcome": "approved",
        "decision_maker": "Authorised decision-maker",
        "decision_date": "2026-11-22",
        "rationale": "All required review conditions are met",
        "conditions": [],
    }
    approved = client.put(
        "/api/v1/decisions/HTTP-DEC-001",
        json={"record": revised, "expected_version": 3},
    )
    assert approved.status_code == 200
    revised["title"] = "Edited after approval"
    blocked = client.put(
        "/api/v1/decisions/HTTP-DEC-001",
        json={"record": revised, "expected_version": 4},
    )
    assert blocked.status_code == 409


def test_equity_assessment_is_preserved_with_unvalidated_provenance(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "equity.sqlite3"))
    client.post("/api/v1/decisions", json={"record": record()})
    revised = record()
    revised["status"] = "evidence_review"
    revised["method"]["parameters"]["equity_assessments"] = [
        {
            "analysis_run_id": "equity-run-001",
            "request": {
                "metric_id": "EQ-01",
                "source_ids": ["population-grid"],
                "source_versions": ["2025-v1"],
                "quality_gate_passed": True,
            },
            "result": {
                "metric_id": "EQ-01",
                "status": "calculated_provisional",
                "value": 0.45,
            },
            "interpretation": "Review declarations are not independently verified",
        }
    ]
    revised["assumptions"].append(
        {
            "assumption_id": "EQUITY-equity-run-001",
            "description": "Attached EQ-01 assessment",
            "origin": "user_supplied",
            "validation_status": "unvalidated",
            "owner": "User-supplied",
        }
    )
    response = client.put(
        "/api/v1/decisions/HTTP-DEC-001",
        json={"record": revised, "expected_version": 1},
    )
    assert response.status_code == 200
    saved = client.get("/api/v1/decisions/HTTP-DEC-001").json()
    assessments = saved["record"]["method"]["parameters"]["equity_assessments"]
    assert assessments[0]["analysis_run_id"] == "equity-run-001"
    assert saved["record"]["assumptions"][-1]["validation_status"] == "unvalidated"
    assert client.get("/api/v1/decisions/HTTP-DEC-001/history").json()["verified"] is True
