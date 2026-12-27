from __future__ import annotations

from datetime import date, timedelta

from heatadapt.monitoring_import import (
    MonitoringImportError,
    preview_monitoring_csv,
    select_import_rows,
)


def saved_record() -> dict[str, object]:
    return {
        "plan_id": "plan-a",
        "version": 3,
        "manifest": {
            "indicators": [
                {
                    "indicator_id": "OUT-1",
                    "name": "Trees planted",
                    "unit": "trees",
                    "observations": [{"date": "2026-11-10", "value": 1}],
                },
                {
                    "indicator_id": "OUT-2",
                    "name": "Trees planted",
                    "unit": "trees",
                    "observations": [],
                },
            ]
        },
    }


def test_preview_matches_plan_indicator_and_keeps_rows_unverified() -> None:
    csv_bytes = (
        b"plan_id,indicator_id,date,value,source_reference,verification_method,notes\n"
        b"plan-a,OUT-1,2026-11-11,4,register-11,Count review,Field visit\n"
        b"plan-a,OUT-2,2026-11-12,8,register-12,Count review,\n"
    )
    result = preview_monitoring_csv(csv_bytes, [saved_record()])
    assert result["status"] == "ready_for_review"
    assert result["plan_id"] == "plan-a"
    assert result["plan_version"] == 3
    assert result["valid_row_count"] == 2
    assert result["rows"][0]["value"] == 4
    assert result["rows"][0]["indicator_name"] == "Trees planted"
    assert result["rows"][0]["unit"] == "trees"
    assert result["rows"][0]["status"] == "valid"
    assert result["csv_sha256"]


def test_preview_flags_existing_and_within_file_duplicate_dates() -> None:
    csv_bytes = (
        b"plan_id,indicator_id,date,value,source_reference,verification_method\n"
        b"plan-a,OUT-1,2026-11-10,4,register,Count\n"
        b"plan-a,OUT-2,2026-11-12,8,register,Count\n"
        b"plan-a,OUT-2,2026-11-12,9,register,Count\n"
    )
    result = preview_monitoring_csv(csv_bytes, [saved_record()])
    assert result["valid_row_count"] == 1
    assert "already exists" in result["rows"][0]["errors"][0]
    assert any("duplicate" in error for error in result["rows"][2]["errors"])


def test_preview_rejects_mixed_plans_and_unknown_indicators() -> None:
    csv_bytes = (
        b"plan_id,indicator_id,date,value,source_reference,verification_method\n"
        b"plan-a,UNKNOWN,2026-11-12,8,register,Count\n"
        b"plan-b,OUT-1,2026-11-13,9,register,Count\n"
    )
    result = preview_monitoring_csv(csv_bytes, [saved_record()])
    assert result["status"] == "hold"
    assert result["valid_row_count"] == 0
    assert all(any("one plan only" in error for error in row["errors"]) for row in result["rows"])


def test_preview_rejects_future_dates_nonfinite_values_and_bad_headers() -> None:
    csv_bytes = (
        b"plan_id,indicator_id,date,value,source_reference,verification_method\n"
        b"plan-a,OUT-2,2099-01-01,nan,register,Count\n"
    )
    result = preview_monitoring_csv(csv_bytes, [saved_record()])
    assert result["valid_row_count"] == 0
    assert any("future" in error for error in result["rows"][0]["errors"])
    assert any("finite number" in error for error in result["rows"][0]["errors"])
    try:
        preview_monitoring_csv(b"plan_id,indicator_id\n", [saved_record()])
    except MonitoringImportError as error:
        assert "headers invalid" in str(error)
    else:
        raise AssertionError("Missing required CSV columns should fail")


def test_import_selection_only_accepts_unique_valid_row_numbers() -> None:
    csv_bytes = (
        b"plan_id,indicator_id,date,value,source_reference,verification_method\n"
        b"plan-a,OUT-2,2026-11-12,8,register,Count\n"
        b"plan-a,UNKNOWN,2026-11-13,9,register,Count\n"
    )
    preview = preview_monitoring_csv(csv_bytes, [saved_record()])
    selected = select_import_rows(preview, [2])
    assert len(selected) == 1
    for selection in ([3], [2, 2], []):
        try:
            select_import_rows(preview, selection)
        except MonitoringImportError:
            pass
        else:
            raise AssertionError("Invalid selection should be rejected")


def test_preview_rejects_extra_csv_cells_without_crashing() -> None:
    csv_bytes = (
        b"plan_id,indicator_id,date,value,source_reference,verification_method\n"
        b"plan-a,OUT-2,2026-11-12,8,register,Count,unexpected\n"
    )
    result = preview_monitoring_csv(csv_bytes, [saved_record()])
    assert result["valid_row_count"] == 0
    assert "extra values" in result["rows"][0]["errors"][0]


def test_preview_rejects_oversized_csv() -> None:
    try:
        preview_monitoring_csv(b"x" * (5 * 1024 * 1024 + 1), [saved_record()])
    except MonitoringImportError as error:
        assert "5 MiB" in str(error)
    else:
        raise AssertionError("Oversized CSV should be rejected")


def test_preview_rejects_malformed_csv_quoting() -> None:
    malformed = (
        b"plan_id,indicator_id,date,value,source_reference,verification_method\n"
        b'"plan-a,OUT-2,2026-11-12,8,register,Count'
    )
    try:
        preview_monitoring_csv(malformed, [saved_record()])
    except MonitoringImportError as error:
        assert "structure is invalid" in str(error)
    else:
        raise AssertionError("Malformed CSV quoting should be rejected")


def test_preview_respects_per_indicator_observation_limit() -> None:
    record = saved_record()
    record["manifest"]["indicators"][1]["observations"] = [
        {
            "date": (date(2024, 1, 1) + timedelta(days=index)).isoformat(),
            "value": index,
        }
        for index in range(500)
    ]
    csv_bytes = (
        b"plan_id,indicator_id,date,value,source_reference,verification_method\n"
        b"plan-a,OUT-2,2026-11-12,8,register,Count\n"
    )
    result = preview_monitoring_csv(csv_bytes, [record])
    assert result["valid_row_count"] == 1
    assert result["capacity_warnings"][0]["remaining_capacity"] == 0
    assert "no more than 0 rows" in result["capacity_warnings"][0]["message"]
