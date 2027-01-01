from __future__ import annotations

import json

import pandas as pd

from scripts.refresh_phase4_prompt9_worldpop_lineage import refresh


def test_refresh_reconciles_prompt9_worldpop_to_current_frozen_grid(tmp_path):
    source = tmp_path / "source"
    prompt9 = tmp_path / "prompt9"
    output = tmp_path / "output"
    (source / "worldpop").mkdir(parents=True)
    prompt9.mkdir()

    population_rows = []
    cross_rows = []
    area_records = []
    for index in range(26):
        area_id = f"AREA{index:02d}"
        grid_cells = 911 if index == 25 else 909
        missing = 150 if index < 11 else 27 if index < 24 else 26
        supported = grid_cells - missing
        population_rows.append({
            "planning_area_code": area_id,
            "grid_cells": grid_cells,
            "supported_cells": supported,
            "missing_cells": missing,
            "valid_cell_fraction": supported / grid_cells,
            "worldpop_modelled_count_observed_support": 1000.0 + index,
        })
        cross_rows.append({
            "ID_": area_id,
            "worldpop_population_estimate_people": 0.0,
            "worldpop_valid_fraction": 0.0,
            "worldpop_valid_pixels": 0,
            "worldpop_nodata_pixels": 0,
            "worldpop_support_status": "stale",
        })
        area_records.append({"ID_": area_id})

    pd.DataFrame(population_rows).to_csv(
        source / "worldpop/worldpop_2024_planning_area_population.csv", index=False
    )
    pd.DataFrame(cross_rows).to_csv(
        prompt9 / "phase4_prompt9_planning_area_cross_indicator_qa.csv", index=False
    )
    (prompt9 / "phase4_prompt9_spatial_cross_indicator_qa.json").write_text(json.dumps({
        "areas": area_records,
        "source_support": {},
        "source_freshness": {},
        "join_validation": {},
        "interpretation_limits": [],
    }))
    (prompt9 / "phase4_prompt9_output_checksums.json").write_text("{}")

    receipt = refresh(source, prompt9, output)
    refreshed = pd.read_csv(output / "phase4_prompt9_planning_area_cross_indicator_qa.csv")
    def reject_nonstandard_json_constant(value):
        raise ValueError(f"Non-standard JSON constant: {value}")

    report = json.loads(
        (output / "phase4_prompt9_spatial_cross_indicator_qa.json").read_text(),
        parse_constant=reject_nonstandard_json_constant,
    )

    assert receipt["status"] == "reconciled"
    assert receipt["population_grid_cells"] == 23636
    assert receipt["supported_cells"] == 21583
    assert receipt["missing_cells"] == 2053
    assert receipt["areas_below_95_percent"] == 11
    assert refreshed.worldpop_valid_pixels.sum() == 21583
    assert refreshed.worldpop_nodata_pixels.sum() == 2053
    assert report["join_validation"]["worldpop_current_grid_reconciles"] is True
