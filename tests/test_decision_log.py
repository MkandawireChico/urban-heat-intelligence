"""Tests for versioned decision records and tamper-evident history."""
import copy

import pytest

from heatadapt.decision_log import (
    DecisionConflictError,
    DecisionRecordError,
    create_decision_record,
    get_decision_history,
    get_decision_record,
    update_decision_record,
    validate_decision_record,
    verify_decision_history,
)


def valid_record():
    return {
        "decision_id": "DEC-001",
        "title": "Assess a hypothetical adaptation option",
        "question": "Which option should proceed to detailed appraisal?",
        "status": "proposed",
        "geography": {
            "analysis_unit": "planning area",
            "boundary_dataset_id": "boundary-placeholder",
            "boundary_version": "unverified-placeholder",
        },
        "options": [
            {
                "option_id": "option-a",
                "description": "Option retained for appraisal",
                "disposition": "considered",
                "reason": "Requires further evidence",
            }
        ],
        "evidence_links": [],
        "data_links": [],
        "assumptions": [],
        "method": {
            "description": "No ranking performed",
            "version": "1.0",
            "parameters": {},
        },
        "constraints": [
            {"constraint": "Land access", "status": "pending"}
        ],
        "equity_assessment": {
            "status": "not_assessed",
            "assessment_id": "",
            "unresolved_impacts": ["Distributional effects not assessed"],
        },
        "uncertainty": ["No local measurements supplied"],
        "missing_data": ["Validated local data"],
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


def test_create_record_and_verify_initial_hash_chain(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "decisions.sqlite3"))
    result = create_decision_record(valid_record())
    assert result["version"] == 1
    assert len(result["record_hash"]) == 64
    assert verify_decision_history("DEC-001")
    assert len(get_decision_history("DEC-001")) == 1


def test_duplicate_decision_id_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "decisions.sqlite3"))
    record = valid_record()
    create_decision_record(record)
    with pytest.raises(DecisionConflictError):
        create_decision_record(record)


def test_update_appends_version_and_preserves_previous_event(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "decisions.sqlite3"))
    record = valid_record()
    create_decision_record(record)
    revised = copy.deepcopy(record)
    revised["status"] = "evidence_review"
    revised["uncertainty"].append("Boundary authority requires confirmation")

    result = update_decision_record("DEC-001", revised, expected_version=1)
    history = get_decision_history("DEC-001")
    assert result["version"] == 2
    assert len(history) == 2
    assert history[0]["record"]["status"] == "proposed"
    assert history[1]["record"]["status"] == "evidence_review"
    assert history[1]["previous_hash"] == history[0]["event_hash"]
    assert verify_decision_history("DEC-001")


def test_stale_expected_version_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "decisions.sqlite3"))
    record = valid_record()
    create_decision_record(record)
    revised = copy.deepcopy(record)
    revised["status"] = "evidence_review"
    update_decision_record("DEC-001", revised, expected_version=1)
    with pytest.raises(DecisionConflictError, match="Version conflict"):
        update_decision_record("DEC-001", record, expected_version=1)


def test_invalid_lifecycle_transition_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "decisions.sqlite3"))
    record = valid_record()
    create_decision_record(record)
    revised = copy.deepcopy(record)
    revised["status"] = "approved"
    revised["decision"]["outcome"] = "approved"
    with pytest.raises(DecisionConflictError, match="Invalid decision lifecycle"):
        update_decision_record("DEC-001", revised, expected_version=1)


def test_schema_rejects_missing_required_record_sections(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "decisions.sqlite3"))
    record = valid_record()
    del record["assumptions"]
    with pytest.raises(DecisionRecordError, match="assumptions"):
        create_decision_record(record)


def test_approval_blocked_when_constraints_are_pending(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "decisions.sqlite3"))
    record = valid_record()
    record["status"] = "approved"
    record["review"] = {
        "reviewer": "Independent reviewer",
        "review_date": "2026-11-20",
        "comments": "Reviewed",
        "unresolved_conditions": [],
    }
    record["decision"] = {
        "outcome": "approved",
        "decision_maker": "Authorised officer",
        "rationale": "Approved after review",
        "conditions": [],
        "decision_date": "2026-11-21",
    }
    with pytest.raises(DecisionRecordError, match="constraints"):
        validate_decision_record(record)


def test_unknown_decision_has_no_history(tmp_path, monkeypatch):
    monkeypatch.setenv("HEATADAPT_DECISION_DB", str(tmp_path / "decisions.sqlite3"))
    assert get_decision_record("missing") is None
    assert get_decision_history("missing") is None
    assert not verify_decision_history("missing")
