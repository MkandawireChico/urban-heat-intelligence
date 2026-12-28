from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from heatadapt.monitoring import MonitoringError, assess_monitoring_plan
from heatadapt.monitoring_verification import apply_observation_review

EVIDENCE_CHECKLIST = {
    "source_material_examined": True,
    "site_and_date_match": True,
    "indicator_and_unit_match": True,
    "method_matches_indicator": True,
    "transcription_reconciled": True,
}


def manifest() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "plan_id": "monitor-001",
        "intervention_id": "tree-canopy",
        "site_id": "site-A",
        "decision_id": "decision-001",
        "feasibility_assessment_id": "feasibility-001",
        "geography": "Blantyre, Malawi",
        "boundary_version": "provisional-2018",
        "evidence_references": ["evidence:source-1"],
        "indicators": [
            {
                "indicator_id": "OUT-01",
                "indicator_type": "output",
                "name": "Trees planted",
                "unit": "trees",
                "measurement_method": "Count verified planting records",
                "data_source": "Site completion register",
                "collection_frequency": "At completion",
                "responsible_party": "Implementing organisation",
                "target_direction": "higher",
                "baseline": {
                    "status": "measured",
                    "date": "2026-01-01",
                    "value": 0,
                    "source_reference": "baseline:register-1",
                },
                "target": {"date": "2027-01-01", "value": 100, "rationale": "Approved target"},
                "observations": [],
            }
        ],
    }


def test_plan_without_observations_is_not_marked_effective() -> None:
    result = assess_monitoring_plan(manifest())
    indicator = result["indicators"][0]
    assert result["status"] == "plan_registered_no_observations"
    assert indicator["progress_status"] == "planned_no_observations"
    assert indicator["target_attainment"] == "not_assessed"
    assert indicator["baseline"]["value"] == 0


def test_observation_preserves_zero_and_unverified_state() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 0,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log:001",
            "verification_method": "Awaiting review",
        }
    ]
    result = assess_monitoring_plan(data)
    assert result["indicators"][0]["latest_observation"]["value"] == 0
    assert result["indicators"][0]["progress_status"] == "observations_unverified"


def test_verified_observation_requires_named_reviewer() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 12,
            "verification_status": "verified",
            "source_reference": "field-log:001",
            "verification_method": "Signed register check",
            "verified_by": "",
        }
    ]
    with pytest.raises(MonitoringError, match="verified_by"):
        assess_monitoring_plan(data)


def test_missing_baseline_stays_null() -> None:
    data = manifest()
    data["indicators"][0]["baseline"] = {
        "status": "unavailable",
        "date": None,
        "value": None,
        "source_reference": None,
    }
    result = assess_monitoring_plan(data)
    assert result["indicators"][0]["baseline"]["value"] is None


def test_duplicate_indicator_and_observation_ids_are_rejected() -> None:
    data = manifest()
    data["indicators"].append(dict(data["indicators"][0]))
    with pytest.raises(MonitoringError, match="duplicate indicator_id"):
        assess_monitoring_plan(data)
    data = manifest()
    row = {
        "date": "2026-02-01",
        "value": 5,
        "verification_status": "recorded_unverified",
        "source_reference": "field-log",
        "verification_method": "Pending review",
    }
    data["indicators"][0]["observations"] = [row, dict(row)]
    with pytest.raises(MonitoringError, match="duplicate observation date"):
        assess_monitoring_plan(data)


def test_non_finite_target_and_invalid_direction_are_rejected() -> None:
    data = manifest()
    data["indicators"][0]["target"]["value"] = float("nan")
    with pytest.raises(MonitoringError, match="finite"):
        assess_monitoring_plan(data)
    data = manifest()
    data["indicators"][0]["target_direction"] = "best"
    with pytest.raises(MonitoringError, match="target_direction"):
        assess_monitoring_plan(data)


def test_observation_does_not_auto_calculate_target_attainment() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 120,
            "verification_status": "verified",
            "source_reference": "field-log",
            "verification_method": "Independent document review",
            "verified_by": "Reviewer A",
            "review_checklist": EVIDENCE_CHECKLIST,
        }
    ]
    result = assess_monitoring_plan(data)
    assert result["indicators"][0]["target_attainment"] == "not_assessed"
    assert result["indicators"][0]["progress_status"] == "observations_verified"


def test_cli_writes_json_and_refuses_overwrite(tmp_path) -> None:
    from heatadapt.monitoring import main

    source, output = tmp_path / "plan.json", tmp_path / "assessment.json"
    source.write_text(json.dumps(manifest()), encoding="utf-8")
    assert main([str(source), "--output", str(output)]) == 0
    assert json.loads(output.read_text(encoding="utf-8"))["plan_id"] == "monitor-001"
    with pytest.raises(SystemExit):
        main([str(source), "--output", str(output)])


def test_multiple_indicators_keep_independent_baselines_targets_and_observations() -> None:
    data = manifest()
    second = dict(data["indicators"][0])
    second.update(
        {
            "indicator_id": "OUT-02",
            "indicator_type": "outcome",
            "name": "Shade structures installed",
            "unit": "structures",
            "baseline": {
                "status": "unavailable",
                "date": None,
                "value": None,
                "source_reference": None,
            },
            "target": {"date": "2027-06-01", "value": 8, "rationale": "Separate site target"},
            "observations": [
                {
                    "date": "2026-03-01",
                    "value": 2,
                    "verification_status": "recorded_unverified",
                    "source_reference": "installation-log-2",
                    "verification_method": "Register review",
                }
            ],
        }
    )
    data["indicators"].append(second)
    result = assess_monitoring_plan(data)
    assert result["summary"]["indicator_count"] == 2
    assert result["summary"]["output_indicator_count"] == 1
    assert result["summary"]["outcome_indicator_count"] == 1
    first_result, second_result = result["indicators"]
    assert first_result["baseline"]["value"] == 0
    assert first_result["observation_count"] == 0
    assert second_result["baseline"]["value"] is None
    assert second_result["target"]["value"] == 8
    assert second_result["latest_observation"]["value"] == 2


def test_indicator_ids_must_be_unique_across_the_plan() -> None:
    data = manifest()
    data["indicators"].append({**data["indicators"][0], "name": "Duplicate"})
    with pytest.raises(MonitoringError, match="duplicate indicator_id"):
        assess_monitoring_plan(data)


def test_monitoring_plan_limits_indicator_and_observation_counts() -> None:
    data = manifest()
    data["indicators"] = [
        {**data["indicators"][0], "indicator_id": f"OUT-{index:02d}"} for index in range(51)
    ]
    with pytest.raises(MonitoringError, match="50 indicators"):
        assess_monitoring_plan(data)

    data = manifest()
    start = date.today() - timedelta(days=600)
    data["indicators"][0]["observations"] = [
        {
            "date": (start + timedelta(days=offset)).isoformat(),
            "value": offset,
            "verification_status": "recorded_unverified",
            "source_reference": f"source-{offset}",
            "verification_method": "Register check",
        }
        for offset in range(501)
    ]
    with pytest.raises(MonitoringError, match="500 observations"):
        assess_monitoring_plan(data)


def test_observation_acceptance_requires_reviewer_and_records_review_metadata() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 12,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log:001",
            "verification_method": "Register inspection",
        }
    ]
    revised = apply_observation_review(
        data,
        "OUT-01",
        "2026-02-01",
        "accept",
        "Reviewer A",
        "Matched to signed register.",
        review_checklist={
            "source_material_examined": True,
            "site_and_date_match": True,
            "indicator_and_unit_match": True,
            "method_matches_indicator": True,
            "transcription_reconciled": True,
        },
    )
    observation = revised["indicators"][0]["observations"][0]
    assert observation["verification_status"] == "verified"
    assert observation["verified_by"] == "Reviewer A"
    assert observation["review_notes"] == "Matched to signed register."
    assert assess_monitoring_plan(revised)["summary"]["verified_observation_count"] == 1
    assert data["indicators"][0]["observations"][0]["verification_status"] == "recorded_unverified"


def test_observation_rejection_is_preserved_and_not_counted_as_verified() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 12,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log:001",
            "verification_method": "Register inspection",
        }
    ]
    revised = apply_observation_review(
        data,
        "OUT-01",
        "2026-02-01",
        "reject",
        "Reviewer B",
        "Source register does not support count.",
        review_checklist=None,
    )
    assessment = assess_monitoring_plan(revised)
    assert assessment["indicators"][0]["observations"][0]["verification_status"] == "rejected"
    assert assessment["summary"]["rejected_observation_count"] == 1
    assert assessment["summary"]["verified_observation_count"] == 0


def test_observation_correction_preserves_previous_measurement_and_resets_verification() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 12,
            "verification_status": "verified",
            "source_reference": "field-log:001",
            "verification_method": "Register inspection",
            "verified_by": "Reviewer A",
            "review_checklist": EVIDENCE_CHECKLIST,
        }
    ]
    revised = apply_observation_review(
        data,
        "OUT-01",
        "2026-02-01",
        "correct",
        "Reviewer C",
        "Transcription error confirmed against original register.",
        10,
        "field-log:001-page-2",
        "Recounted from original signed register",
        review_checklist={
            "source_material_examined": True,
            "site_and_date_match": True,
            "indicator_and_unit_match": True,
            "method_matches_indicator": True,
            "transcription_reconciled": True,
        },
    )
    observation = revised["indicators"][0]["observations"][0]
    assert observation["value"] == 10
    assert observation["verification_status"] == "recorded_unverified"
    assert observation["verified_by"] is None
    assert observation["correction_history"][0]["previous_value"] == 12
    assert observation["correction_history"][0]["corrected_value"] == 10
    assessment = assess_monitoring_plan(revised)
    assert assessment["summary"]["verified_observation_count"] == 0


def test_observation_acceptance_rejects_already_reviewed_observation() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 12,
            "verification_status": "verified",
            "source_reference": "field-log:001",
            "verification_method": "Register inspection",
            "verified_by": "Reviewer A",
            "review_checklist": EVIDENCE_CHECKLIST,
        }
    ]
    with pytest.raises(MonitoringError, match="Only unverified"):
        apply_observation_review(
            data,
            "OUT-01",
            "2026-02-01",
            "accept",
            "Reviewer B",
            "Second approval.",
            review_checklist={
                "source_material_examined": True,
                "site_and_date_match": True,
                "indicator_and_unit_match": True,
                "method_matches_indicator": True,
                "transcription_reconciled": True,
            },
        )


def test_acceptance_requires_all_five_evidence_checks() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 12,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log:001",
            "verification_method": "Register inspection",
        }
    ]
    with pytest.raises(MonitoringError, match="complete evidence review checklist"):
        apply_observation_review(
            data,
            "OUT-01",
            "2026-02-01",
            "accept",
            "Reviewer A",
            "Reviewed source.",
        )
    incomplete = {
        "source_material_examined": True,
        "site_and_date_match": False,
        "indicator_and_unit_match": False,
        "method_matches_indicator": False,
        "transcription_reconciled": False,
    }
    incomplete["transcription_reconciled"] = False
    with pytest.raises(MonitoringError, match="all evidence checks must be confirmed"):
        apply_observation_review(
            data,
            "OUT-01",
            "2026-02-01",
            "accept",
            "Reviewer A",
            "Reviewed source.",
            review_checklist=incomplete,
        )


def test_acceptance_persists_complete_evidence_checklist() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 12,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log:001",
            "verification_method": "Register inspection",
        }
    ]
    revised = apply_observation_review(
        data,
        "OUT-01",
        "2026-02-01",
        "accept",
        "Reviewer A",
        "Matched to source.",
        review_checklist={
            "source_material_examined": True,
            "site_and_date_match": True,
            "indicator_and_unit_match": True,
            "method_matches_indicator": True,
            "transcription_reconciled": True,
        },
    )
    saved = revised["indicators"][0]["observations"][0]["review_checklist"]
    assert saved == {
        "source_material_examined": True,
        "site_and_date_match": True,
        "indicator_and_unit_match": True,
        "method_matches_indicator": True,
        "transcription_reconciled": True,
    }


def test_rejection_preserves_measurement_without_claiming_evidence_pass() -> None:
    data = manifest()
    data["indicators"][0]["observations"] = [
        {
            "date": "2026-02-01",
            "value": 12,
            "verification_status": "recorded_unverified",
            "source_reference": "field-log:001",
            "verification_method": "Register inspection",
        }
    ]
    revised = apply_observation_review(
        data,
        "OUT-01",
        "2026-02-01",
        "reject",
        "Reviewer B",
        "Source does not support value.",
    )
    observation = revised["indicators"][0]["observations"][0]
    assert observation["value"] == 12
    assert observation["verification_status"] == "rejected"
    assert observation["review_checklist"] is None


def test_monitoring_plan_preserves_versioned_decision_and_evidence_snapshot() -> None:
    data = manifest()
    data["decision_record_version"] = 3
    data["decision_record_hash"] = "a" * 64
    data["evidence_reference_snapshot"] = [
        {
            "evidence_id": "evidence:source-1",
            "source_version": "2026-12",
            "decision_source_version": "2026-12",
            "review_status": "appraised",
            "relevance_to_blantyre": "direct",
            "linked_to_decision": True,
        }
    ]
    result = assess_monitoring_plan(data)
    assert result["plan_id"] == "monitor-001"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("decision_record_version", 0, "decision_record_version"),
        ("decision_record_hash", "not-a-hash", "decision_record_hash"),
        ("evidence_reference_snapshot", "invalid", "evidence_reference_snapshot"),
        (
            "evidence_reference_snapshot",
            [
                {
                    "evidence_id": "not-in-manifest",
                    "source_version": "v1",
                    "decision_source_version": "v1",
                    "review_status": "appraised",
                    "relevance_to_blantyre": "direct",
                    "linked_to_decision": True,
                }
            ],
            "evidence_id",
        ),
    ],
)
def test_invalid_monitoring_cross_register_snapshot_is_rejected(
    field: str,
    value: object,
    message: str,
) -> None:
    data = manifest()
    data["decision_record_version"] = 1
    data["decision_record_hash"] = "b" * 64
    data[field] = value
    with pytest.raises(MonitoringError, match=message):
        assess_monitoring_plan(data)


def test_monitoring_plan_preserves_evidence_version_conflict_without_claiming_match() -> None:
    data = manifest()
    data["decision_record_version"] = 2
    data["decision_record_hash"] = "c" * 64
    data["evidence_reference_snapshot"] = [
        {
            "evidence_id": "evidence:source-1",
            "source_version": "2026-12",
            "decision_source_version": "2025-06",
            "review_status": "screened",
            "relevance_to_blantyre": "contextual",
            "linked_to_decision": False,
        }
    ]
    assess_monitoring_plan(data)


def test_monitoring_evidence_snapshot_requires_decision_version() -> None:
    data = manifest()
    data["evidence_reference_snapshot"] = [
        {
            "evidence_id": "evidence:source-1",
            "source_version": "2026-12",
            "review_status": "appraised",
            "relevance_to_blantyre": "direct",
            "linked_to_decision": True,
        }
    ]
    with pytest.raises(MonitoringError, match="decision_source_version must be non-empty text"):
        assess_monitoring_plan(data)
