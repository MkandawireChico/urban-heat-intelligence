#!/usr/bin/env python3
"""Build a ranked, reproducible profile from the NSO 2018 Blantyre ward table."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

EXPECTED_WARDS = 23
EXPECTED_CITY_TOTAL = 800_264
EXPECTED_MALE_TOTAL = 401_172
EXPECTED_FEMALE_TOTAL = 399_092


def build_profile(source: Path, output: Path) -> None:
    """Validate the historical reference table and write derived ward indicators."""
    with source.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    if len(rows) != EXPECTED_WARDS:
        raise ValueError(f"Expected {EXPECTED_WARDS} wards, found {len(rows)}")
    names = [row["ward_name"].strip() for row in rows]
    if any(not name for name in names) or len(set(names)) != EXPECTED_WARDS:
        raise ValueError("Ward names must be non-empty and unique")

    records: list[dict[str, int | str]] = []
    for row in rows:
        total = int(row["total_population_2018"])
        male = int(row["male_population_2018"])
        female = int(row["female_population_2018"])
        if total <= 0 or male < 0 or female < 0 or male + female != total:
            raise ValueError(f"Invalid population counts for {row['ward_name']}")
        records.append(
            {"ward_name": row["ward_name"], "total": total, "male": male, "female": female}
        )

    city_total = sum(int(record["total"]) for record in records)
    male_total = sum(int(record["male"]) for record in records)
    female_total = sum(int(record["female"]) for record in records)
    if (city_total, male_total, female_total) != (
        EXPECTED_CITY_TOTAL,
        EXPECTED_MALE_TOTAL,
        EXPECTED_FEMALE_TOTAL,
    ):
        raise ValueError("Ward totals do not reconcile to the NSO 2018 city totals")

    ranked = sorted(records, key=lambda record: (-int(record["total"]), str(record["ward_name"])))
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "rank",
        "ward_name",
        "total_population_2018",
        "share_of_city_pct",
        "male_population_2018",
        "female_population_2018",
        "male_share_pct",
        "female_share_pct",
        "sex_ratio_males_per_100_females",
        "cumulative_population_share_pct",
    ]
    cumulative = 0.0
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for rank, record in enumerate(ranked, start=1):
            total = int(record["total"])
            male = int(record["male"])
            female = int(record["female"])
            share = total / city_total * 100
            cumulative += share
            writer.writerow(
                {
                    "rank": rank,
                    "ward_name": record["ward_name"],
                    "total_population_2018": total,
                    "share_of_city_pct": f"{share:.4f}",
                    "male_population_2018": male,
                    "female_population_2018": female,
                    "male_share_pct": f"{male / total * 100:.2f}",
                    "female_share_pct": f"{female / total * 100:.2f}",
                    "sex_ratio_males_per_100_females": f"{male / female * 100:.2f}",
                    "cumulative_population_share_pct": f"{cumulative:.4f}",
                }
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("data/reference/blantyre_city_2018_ward_population.csv"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("analysis/reference/blantyre_2018_population_profile.csv"),
    )
    args = parser.parse_args()
    build_profile(args.source, args.output)
    print(f"Wrote validated 2018 ward profile to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
