from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from heatadapt.integrated_indicator_registry import (
    generate_registry_sources,
    run_registry_pipeline,
)

ROOT = Path(__file__).resolve().parents[1]


def test_generate_registry_sources_and_run_profile(tmp_path: Path) -> None:
    integrated = ROOT / "data/processed/blantyre_26_area_integrated_dataset.csv"
    boundary = ROOT / "data/boundaries/processed/blantyre_wards_2018.geojson"
    output = tmp_path / "registry"

    report = run_registry_pipeline(
        integrated_csv=integrated,
        boundary_path=boundary,
        output_dir=output,
    )

    assert report["indicator_count"] == 15
    assert report["review"]["overall_status"] == "review_required"
    assert report["integrated_dataset_sha256"]
    assert report["boundary_sha256"]

    manifest = json.loads((output / "indicator_manifest.json").read_text())
    assert manifest["schema_version"] == "1.0"
    assert manifest["boundary_sha256"] == report["boundary_sha256"]
    assert len(manifest["indicators"]) == 15

    profile = json.loads((output / "indicator_profile.json").read_text())
    assert profile["boundary"]["area_count"] == 26
    assert profile["indicator_count"] == 15
    assert profile["composite_score"] is None
    assert len(profile["records"]) == 26

    review = json.loads((output / "indicator_review_report.json").read_text())
    assert review["status"] == "review_required"
    assert review["summary"]["approved_for_screening"] == 0
    assert len(review["indicators"]) == 15

    source_dir = output / "sources"
    source_files = list(source_dir.glob("*.csv"))
    assert len(source_files) == 15
    for source_file in source_files:
        with source_file.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == 26
        assert len({row["ID_"] for row in rows}) == 26


def test_generate_registry_sources_rejects_duplicate_and_missing_ids(tmp_path: Path) -> None:
    integrated = tmp_path / "integrated.csv"
    fieldnames = [
        "ID_",
        "worldpop_population_estimate_people",
        "worldpop_valid_fraction",
        "worldpop_population_density_people_per_km2",
        "ndvi_sep_mean",
        "ndvi_sep_valid_pixel_fraction",
        "ndvi_oct_mean",
        "ndvi_oct_valid_pixel_fraction",
        "worldcover_class_10_fraction",
        "worldcover_class_20_fraction",
        "worldcover_class_30_fraction",
        "worldcover_class_40_fraction",
        "worldcover_class_50_fraction",
        "worldcover_class_60_fraction",
        "worldcover_class_80_fraction",
        "worldcover_valid_pixel_fraction",
        "osm_mapped_building_footprint_fraction",
        "osm_mapped_road_length_km_per_km2",
        "osm_mapped_building_count_per_km2",
        "osm_mapped_amenity_count_per_km2",
        "osm_planning_area_km2",
    ]
    with integrated.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow({"ID_": "A", **{field: "1" for field in fieldnames if field != "ID_"}})
        writer.writerow({"ID_": "A", **{field: "1" for field in fieldnames if field != "ID_"}})
        for _ in range(24):
            writer.writerow({"ID_": "", **{field: "1" for field in fieldnames if field != "ID_"}})

    with pytest.raises(ValueError, match="missing planning-area|duplicate planning-area"):
        generate_registry_sources(integrated, tmp_path / "sources")


def test_registry_output_protection(tmp_path: Path) -> None:
    integrated = ROOT / "data/processed/blantyre_26_area_integrated_dataset.csv"
    boundary = ROOT / "data/boundaries/processed/blantyre_wards_2018.geojson"
    output = tmp_path / "registry"
    run_registry_pipeline(
        integrated_csv=integrated,
        boundary_path=boundary,
        output_dir=output,
    )
    with pytest.raises(FileExistsError, match="Refusing"):
        run_registry_pipeline(
            integrated_csv=integrated,
            boundary_path=boundary,
            output_dir=output,
        )
