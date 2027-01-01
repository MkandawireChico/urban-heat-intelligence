#!/usr/bin/env python3
"""Refresh Prompt 9 population fields from the verified Prompt 10 rebuild artifact."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

SOURCE_REBUILD_RUN_ID = 53194646915
SOURCE_REBUILD_ARTIFACT_ID = 18423362645
SOURCE_REBUILD_ARTIFACT_SHA256 = "51ad6d45a1e3a23a940e28f405dbf9155f689f4b9132d53a86c1eef64c9109a3"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def refresh(source_root: Path, prompt9_root: Path, output_root: Path) -> dict[str, Any]:
    population_path = source_root / "worldpop/worldpop_2024_planning_area_population.csv"
    cross_csv_path = prompt9_root / "phase4_prompt9_planning_area_cross_indicator_qa.csv"
    cross_json_path = prompt9_root / "phase4_prompt9_spatial_cross_indicator_qa.json"
    checksums_path = prompt9_root / "phase4_prompt9_output_checksums.json"
    for path in (population_path, cross_csv_path, cross_json_path, checksums_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    population = pd.read_csv(population_path)
    cross = pd.read_csv(cross_csv_path)
    if len(population) != 26 or len(cross) != 26:
        raise ValueError("Both inputs must contain exactly 26 planning-area rows")
    if population["planning_area_code"].duplicated().any() or cross["ID_"].duplicated().any():
        raise ValueError("Duplicate planning-area identifiers are not allowed")
    indexed = population.set_index("planning_area_code")
    if set(indexed.index.astype(str)) != set(cross["ID_"].astype(str)):
        raise ValueError("WorldPop and Prompt 9 planning-area IDs do not match")

    grid_cells = int(population["grid_cells"].sum())
    supported_cells = int(population["supported_cells"].sum())
    missing_cells = int(population["missing_cells"].sum())
    if (grid_cells, supported_cells, missing_cells) != (23636, 21583, 2053):
        raise ValueError(
            f"WorldPop totals differ from verified rebuild: {grid_cells}/{supported_cells}/{missing_cells}"
        )
    if not (population["supported_cells"] + population["missing_cells"] == population["grid_cells"]).all():
        raise ValueError("WorldPop supported and missing cells do not reconcile by area")

    for index, row in cross.iterrows():
        current = indexed.loc[str(row["ID_"])]
        cross.at[index, "worldpop_population_estimate_people"] = float(
            current["worldpop_modelled_count_observed_support"]
        )
        cross.at[index, "worldpop_valid_fraction"] = float(current["valid_cell_fraction"])
        cross.at[index, "worldpop_valid_pixels"] = int(current["supported_cells"])
        cross.at[index, "worldpop_nodata_pixels"] = int(current["missing_cells"])
        cross.at[index, "worldpop_support_status"] = (
            "below_95_percent" if float(current["valid_cell_fraction"]) < 0.95
            else "at_or_above_95_percent"
        )

    report = json.loads(cross_json_path.read_text(encoding="utf-8"))
    report["areas"] = cross.astype(object).where(pd.notna(cross), None).to_dict(orient="records")
    fractions = population["valid_cell_fraction"].astype(float).tolist()
    ordered = sorted(fractions)
    report.setdefault("source_support", {})["worldpop_2024"] = {
        "minimum": min(fractions),
        "median": ordered[len(ordered) // 2],
        "maximum": max(fractions),
        "areas_at_or_above_95_percent": sum(value >= 0.95 for value in fractions),
        "areas_below_95_percent": sum(value < 0.95 for value in fractions),
    }
    report.setdefault("source_freshness", {})["worldpop_rebuilt_area_summary"] = {
        "source_package_workflow_run_id": SOURCE_REBUILD_RUN_ID,
        "source_package_artifact_id": SOURCE_REBUILD_ARTIFACT_ID,
        "source_package_artifact_sha256": SOURCE_REBUILD_ARTIFACT_SHA256,
        "population_grid_cells": grid_cells,
        "supported_cells": supported_cells,
        "missing_cells": missing_cells,
        "area_summary_csv_sha256": sha256(population_path),
        "reconciled_to_current_rebuild": True,
    }
    report["source_freshness"]["interpretation"] = (
        str(report["source_freshness"].get("interpretation", "")).rstrip()
        + " WorldPop planning-area fields were refreshed from the verified Prompt 10 source-package "
        "rebuild; all 26 area records reconcile to the current 23,636-cell grid."
    )
    report.setdefault("join_validation", {}).update({
        "worldpop_current_grid_reconciles": True,
        "worldpop_grid_cell_total": grid_cells,
        "worldpop_supported_cell_total": supported_cells,
        "worldpop_missing_cell_total": missing_cells,
    })
    report.setdefault("interpretation_limits", []).append(
        "WorldPop planning-area support fields were refreshed against the current Prompt 10 100 m grid; "
        "11 of 26 planning areas remain below the internal 95% support screen."
    )

    output_root.mkdir(parents=True, exist_ok=True)
    output_csv = output_root / cross_csv_path.name
    output_json = output_root / cross_json_path.name
    output_checksums = output_root / checksums_path.name
    cross.to_csv(output_csv, index=False, lineterminator="\n")
    output_json.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    checks = {
        "csv_bytes": output_csv.stat().st_size,
        "csv_sha256": sha256(output_csv),
        "json_bytes": output_json.stat().st_size,
        "json_sha256": sha256(output_json),
    }
    output_checksums.write_text(json.dumps(checks, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    receipt = {
        "record_type": "phase4_prompt9_worldpop_lineage_refresh",
        "status": "reconciled",
        "source_package_workflow_run_id": SOURCE_REBUILD_RUN_ID,
        "source_package_artifact_id": SOURCE_REBUILD_ARTIFACT_ID,
        "source_package_artifact_sha256": SOURCE_REBUILD_ARTIFACT_SHA256,
        "prompt9_source_artifact_run_id": 53190250992,
        "prompt9_source_artifact_id": 18421369702,
        "planning_area_count": 26,
        "population_grid_cells": grid_cells,
        "supported_cells": supported_cells,
        "missing_cells": missing_cells,
        "areas_below_95_percent": sum(value < 0.95 for value in fractions),
        "outputs": {
            output_csv.name: checks["csv_sha256"],
            output_json.name: checks["json_sha256"],
        },
    }
    (output_root / "phase4_prompt9_worldpop_lineage_refresh_receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--prompt9-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(refresh(args.source_root, args.prompt9_root, args.output_root), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
