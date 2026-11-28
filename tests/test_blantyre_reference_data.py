from __future__ import annotations

import csv
from pathlib import Path


def test_blantyre_2018_ward_population_reference_reconciles() -> None:
    source = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "reference"
        / "blantyre_city_2018_ward_population.csv"
    )
    with source.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert len(rows) == 23
    assert len({row["ward_name"] for row in rows}) == 23
    assert sum(int(row["total_population_2018"]) for row in rows) == 800_264
    assert sum(int(row["male_population_2018"]) for row in rows) == 401_172
    assert sum(int(row["female_population_2018"]) for row in rows) == 399_092
    assert all(
        int(row["male_population_2018"])
        + int(row["female_population_2018"])
        == int(row["total_population_2018"])
        for row in rows
    )
