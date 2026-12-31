#!/usr/bin/env python3
"""Validate the transcribed NSO 2018 Blantyre City ward reference.

This checks transcription structure and arithmetic only. It does not validate
polygon geometry, administrative authority, or a spatial crosswalk.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data/reference/blantyre_city_2018_ward_population.csv"
JSON_PATH = ROOT / "data/reference/nso_2018_blantyre_city_geography.json"


def main() -> int:
    with CSV_PATH.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))

    reference = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    expected = reference["validation_expectations"]
    wards = reference["wards"]

    csv_names = [row["ward_name"] for row in rows]
    json_names = [ward["ward_name"] for ward in wards]

    assert len(rows) == expected["ward_record_count"] == 23
    assert len(set(csv_names)) == len(csv_names), "Duplicate CSV ward names"
    assert len(set(json_names)) == len(json_names), "Duplicate JSON ward names"
    assert csv_names == json_names, "CSV and JSON ward order/names differ"

    for row, ward in zip(rows, wards, strict=True):
        assert int(row["total_population_2018"]) == ward["population"]
        assert int(row["male_population_2018"]) == ward["male"]
        assert int(row["female_population_2018"]) == ward["female"]
        assert ward["male"] + ward["female"] == ward["population"]

    totals = {
        "population": sum(int(row["total_population_2018"]) for row in rows),
        "male": sum(int(row["male_population_2018"]) for row in rows),
        "female": sum(int(row["female_population_2018"]) for row in rows),
    }
    assert totals == reference["city_total_2018"]
    assert totals["population"] == expected["sum_population"]
    assert totals["male"] == expected["sum_male"]
    assert totals["female"] == expected["sum_female"]
    assert totals["male"] + totals["female"] == totals["population"]

    print(
        "NSO reference transcription checks passed: "
        f"{len(rows)} wards; population={totals['population']}; "
        f"male={totals['male']}; female={totals['female']}."
    )
    print(
        "Scope: arithmetic and transcription consistency only; "
        "no spatial or administrative equivalence is certified."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
