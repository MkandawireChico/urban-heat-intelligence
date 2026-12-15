from __future__ import annotations

import csv
from pathlib import Path

import pytest

from scripts.build_blantyre_2018_population_profile import build_profile


def test_build_profile_ranks_wards_and_reconciles(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    source = root / "data/reference/blantyre_city_2018_ward_population.csv"
    output = tmp_path / "profile.csv"

    build_profile(source, output)

    with output.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 23
    assert rows[0]["ward_name"] == "Michiru Ward"
    assert rows[0]["rank"] == "1"
    assert rows[-1]["ward_name"] == "Limbe Central Ward"
    assert float(rows[-1]["cumulative_population_share_pct"]) == pytest.approx(100.0)


def test_build_profile_rejects_unreconciled_population(tmp_path: Path) -> None:
    source = tmp_path / "source.csv"
    source.write_text(
        "ward_name,total_population_2018,male_population_2018,female_population_2018\n"
        "Ward A,10,5,5\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Expected 23 wards"):
        build_profile(source, tmp_path / "output.csv")
