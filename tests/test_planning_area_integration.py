from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from heatadapt.planning_area_integration import (
    _csv_records,
    compile_planning_area_integrated_dataset,
    write_planning_area_integrated_dataset,
)

ROOT = Path(__file__).resolve().parents[1]


def test_csv_records_parses_worldcover_nested_summary_fields(tmp_path: Path) -> None:
    path = tmp_path / "worldcover.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["ID_", "class_area_km2", "class_fraction"])
        writer.writeheader()
        writer.writerow(
            {
                "ID_": "A",
                "class_area_km2": json.dumps({"50": 1.25}),
                "class_fraction": json.dumps({"50": 0.4}),
            }
        )

    records, metadata = _csv_records(path)

    assert records == [
        {"ID_": "A", "class_area_km2": {"50": 1.25}, "class_fraction": {"50": 0.4}}
    ]
    assert metadata == {}


def test_compile_integrated_dataset_joins_all_real_sources(tmp_path: Path) -> None:
    dataset = compile_planning_area_integrated_dataset(
        worldpop_path=ROOT / "data/processed/worldpop_2024_planning_areas.json",
        september_ndvi_path=ROOT / "data/processed/sentinel2/ndvi_20250904_planning_areas.csv",
        october_ndvi_path=ROOT / "data/processed/sentinel2/ndvi_20251016_planning_areas.csv",
        worldcover_path=ROOT / "data/processed/worldcover/worldcover_2021_planning_areas.csv",
        osm_path=ROOT / "data/processed/osm/blantyre_osm_area_indicators.csv",
    )

    assert dataset["area_count"] == 26
    assert dataset["overall_status"] == "review_required"
    assert len(dataset["records"]) == 26
    assert len({record["ID_"] for record in dataset["records"]}) == 26
    assert dataset["records"][0]["worldpop_population_estimate_people"] is not None
    assert dataset["records"][0]["ndvi_sep_mean"] is not None
    assert dataset["records"][0]["ndvi_oct_mean"] is not None
    assert dataset["records"][0]["worldcover_class_50_fraction"] is not None
    assert dataset["records"][0]["osm_mapped_building_count"] is not None
    osm_provenance = dataset["sources"]["osm"]["metadata"]["report"]["provenance"]
    assert osm_provenance["osm_base_timestamp"] == "2026-12-26T06:32:34Z"
    assert osm_provenance["osm_retrieved_at_utc"]
    assert osm_provenance["osm_attribution"] == "\u00a9 OpenStreetMap contributors"
    assert osm_provenance["osm_licence"] == "Open Database License (ODbL)"

    json_output = tmp_path / "integrated.json"
    csv_output = tmp_path / "integrated.csv"
    write_planning_area_integrated_dataset(
        dataset,
        json_output,
        csv_output,
    )

    loaded = json.loads(json_output.read_text(encoding="utf-8"))
    assert loaded["area_count"] == 26
    with csv_output.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 26
    assert "worldpop_population_density_people_per_km2" in rows[0]


def test_compile_integrated_dataset_rejects_mismatched_id_sets(tmp_path: Path) -> None:
    worldpop = tmp_path / "worldpop.json"
    ndvi = tmp_path / "ndvi.json"
    worldcover = tmp_path / "worldcover.json"
    osm = tmp_path / "osm.csv"
    worldpop.write_text(json.dumps({"areas": [{"ID_": "A"}]}), encoding="utf-8")
    ndvi.write_text(json.dumps({"records": [{"ID_": "B"}]}), encoding="utf-8")
    worldcover.write_text(json.dumps({"records": [{"ID_": "A"}]}), encoding="utf-8")
    osm.write_text("ID_,mapped_osm_feature_count\nA,1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="ID_ mismatch"):
        compile_planning_area_integrated_dataset(
            worldpop_path=worldpop,
            september_ndvi_path=ndvi,
            october_ndvi_path=ndvi,
            worldcover_path=worldcover,
            osm_path=osm,
        )
