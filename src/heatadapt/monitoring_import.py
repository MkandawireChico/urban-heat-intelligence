"""Controlled CSV intake for intervention monitoring observations."""

from __future__ import annotations

import csv
import hashlib
import io
import math
from datetime import date
from itertools import islice
from typing import Any


class MonitoringImportError(ValueError):
    """Invalid CSV import content or row selection."""


MAX_CSV_BYTES = 5 * 1024 * 1024
MAX_ROWS = 1000
REQUIRED_COLUMNS = {
    "plan_id",
    "indicator_id",
    "date",
    "value",
    "source_reference",
    "verification_method",
}
OPTIONAL_COLUMNS = {"notes"}


def preview_monitoring_csv(
    content: bytes,
    records: list[dict[str, Any]],
    as_of: date | None = None,
) -> dict[str, Any]:
    """Validate a CSV against current saved plans without changing observations."""
    if not content:
        raise MonitoringImportError("CSV file is empty")
    if len(content) > MAX_CSV_BYTES:
        raise MonitoringImportError("CSV exceeds the 5 MiB upload limit")
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise MonitoringImportError("CSV must use UTF-8 encoding") from error
    reader = csv.DictReader(io.StringIO(decoded, newline=""), strict=True)
    headers = reader.fieldnames
    if not headers or any(not item or not item.strip() for item in headers):
        raise MonitoringImportError("CSV must contain non-empty column headers")
    if len(set(headers)) != len(headers):
        raise MonitoringImportError("CSV contains duplicate column headers")
    missing = REQUIRED_COLUMNS - set(headers)
    unknown = set(headers) - REQUIRED_COLUMNS - OPTIONAL_COLUMNS
    if missing or unknown:
        raise MonitoringImportError(
            f"CSV headers invalid; missing={sorted(missing)}, unknown={sorted(unknown)}"
        )
    try:
        source_rows = list(islice(reader, MAX_ROWS + 1))
    except csv.Error as error:
        raise MonitoringImportError(f"CSV structure is invalid: {error}") from error
    if len(source_rows) > MAX_ROWS:
        raise MonitoringImportError(f"CSV exceeds the {MAX_ROWS}-row limit")
    plan_lookup = {record["plan_id"]: record for record in records}
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    plan_ids: set[str] = set()
    for row_number, raw in enumerate(source_rows, start=2):
        if row_number > MAX_ROWS + 1:
            raise MonitoringImportError(f"CSV exceeds the {MAX_ROWS}-row limit")
        if raw is None or (
            not any((value or "").strip() for key, value in raw.items() if key is not None)
            and not raw.get(None)
        ):
            continue
        row: dict[str, Any] = {"row_number": row_number, "status": "rejected", "errors": []}
        if raw.get(None):
            row["errors"].append("row contains extra values beyond the declared CSV columns")
        plan_id = (raw.get("plan_id") or "").strip()
        indicator_id = (raw.get("indicator_id") or "").strip()
        row.update({"plan_id": plan_id, "indicator_id": indicator_id})
        plan_ids.add(plan_id)
        record = plan_lookup.get(plan_id)
        if not plan_id:
            row["errors"].append("plan_id is required")
        elif record is None:
            row["errors"].append("plan_id does not match a saved monitoring plan")
        indicator = None
        if record is not None:
            indicator = next(
                (
                    item
                    for item in record["manifest"]["indicators"]
                    if item["indicator_id"] == indicator_id
                ),
                None,
            )
        if not indicator_id:
            row["errors"].append("indicator_id is required")
        elif record is not None and indicator is None:
            row["errors"].append("indicator_id does not exist in the selected plan")
        row["indicator_name"] = indicator["name"] if indicator is not None else None
        row["unit"] = indicator["unit"] if indicator is not None else None
        raw_date = (raw.get("date") or "").strip()
        try:
            parsed_date = date.fromisoformat(raw_date)
            if parsed_date.isoformat() != raw_date:
                raise ValueError
            if parsed_date > (as_of or date.today()):
                row["errors"].append("observation date is in the future")
        except ValueError:
            row["errors"].append("date must use YYYY-MM-DD and be a valid date")
            parsed_date = None
        raw_value = (raw.get("value") or "").strip()
        try:
            value = float(raw_value)
            if not math.isfinite(value):
                raise ValueError
        except ValueError:
            row["errors"].append("value must be a finite number")
            value = None
        source = (raw.get("source_reference") or "").strip()
        method = (raw.get("verification_method") or "").strip()
        if not source:
            row["errors"].append("source_reference is required")
        if not method:
            row["errors"].append("verification_method is required")
        if indicator is not None and parsed_date is not None:
            key = (plan_id, indicator_id, parsed_date.isoformat())
            if key in seen:
                row["errors"].append("duplicate plan, indicator and date within this CSV")
            seen.add(key)
            if any(item["date"] == parsed_date.isoformat() for item in indicator["observations"]):
                row["errors"].append("an observation already exists for this indicator and date")
        row.update(
            {
                "date": parsed_date.isoformat() if parsed_date else raw_date,
                "value": value,
                "source_reference": source,
                "verification_method": method,
                "notes": (raw.get("notes") or "").strip() or None,
            }
        )
        if not row["errors"]:
            row["status"] = "valid"
        rows.append(row)
    nonblank_plan_ids = {value for value in plan_ids if value}
    if not rows:
        raise MonitoringImportError("CSV contains no observation rows")
    if len(nonblank_plan_ids) > 1:
        for row in rows:
            row["status"] = "rejected"
            row["errors"].append("one CSV import batch must contain observations for one plan only")
    selected_plans = [plan_lookup[value] for value in nonblank_plan_ids if value in plan_lookup]
    plan_id = next(iter(nonblank_plan_ids)) if len(nonblank_plan_ids) == 1 else None
    if plan_id is not None and plan_id not in plan_lookup:
        plan_id = None
    capacity_warnings: list[dict[str, Any]] = []
    if plan_id is not None:
        saved_plan = plan_lookup[plan_id]
        for indicator in saved_plan["manifest"]["indicators"]:
            offered = sum(
                row["status"] == "valid" and row["indicator_id"] == indicator["indicator_id"]
                for row in rows
            )
            remaining = max(0, 500 - len(indicator["observations"]))
            if offered > remaining:
                capacity_warnings.append(
                    {
                        "indicator_id": indicator["indicator_id"],
                        "indicator_name": indicator["name"],
                        "remaining_capacity": remaining,
                        "valid_rows_offered": offered,
                        "message": (
                            f"Select no more than {remaining} rows for this indicator "
                            "to stay within the 500-observation limit."
                        ),
                    }
                )
    return {
        "record_type": "monitoring_csv_import_preview",
        "status": "ready_for_review" if any(row["status"] == "valid" for row in rows) else "hold",
        "csv_sha256": hashlib.sha256(content).hexdigest(),
        "plan_id": plan_id,
        "plan_version": selected_plans[0]["version"] if len(selected_plans) == 1 else None,
        "row_count": len(rows),
        "valid_row_count": sum(row["status"] == "valid" for row in rows),
        "rejected_row_count": sum(row["status"] == "rejected" for row in rows),
        "capacity_warnings": capacity_warnings,
        "rows": rows,
        "limitations": [
            "Preview does not modify saved monitoring records.",
            "Imported observations always enter as recorded_unverified.",
            "Import review does not constitute observation verification.",
            "The batch is limited to one existing monitoring plan.",
            (
                "CSV source references and measurement values are operator-supplied and not "
                "independently inspected."
            ),
        ],
    }


def select_import_rows(
    preview: dict[str, Any],
    selected_row_numbers: list[int],
) -> list[dict[str, Any]]:
    """Return selected valid rows, rejecting duplicates and invalid selections."""
    if not selected_row_numbers or len(set(selected_row_numbers)) != len(selected_row_numbers):
        raise MonitoringImportError("Select one or more unique CSV row numbers")
    valid = {row["row_number"]: row for row in preview["rows"] if row["status"] == "valid"}
    unknown = set(selected_row_numbers) - set(valid)
    if unknown:
        raise MonitoringImportError(f"Selected rows are not valid: {sorted(unknown)}")
    return [valid[number] for number in selected_row_numbers]
