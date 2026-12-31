from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from heatadapt.indicator_analytical_readiness import (
    assess_indicator_analytical_readiness,
    write_readiness_reports,
)
from heatadapt.indicator_comparison import compare_indicator_profiles

ROOT = Path(__file__).resolve().parents[1]


def test_analytical_readiness_audits_all_15_indicators(tmp_path: Path) -> None:
    report = assess_indicator_analytical_readiness(
        profile_path=ROOT / "data/processed/indicators/indicator_profile.json",
        review_path=ROOT / "data/processed/indicators/indicator_review_report.json",
        integrated_csv=ROOT / "data/processed/blantyre_26_area_integrated_dataset.csv",
        boundary_path=ROOT / "data/boundaries/processed/blantyre_wards_2018.geojson",
    )

    assert report["indicator_count"] == 15
    assert report["area_count"] == 26
    assert report["status"] == "review_required"
    assert len(report["indicators"]) == 15
    assert report["overall_review_summary"]["review_required"] == 15
    assert report["comparison_readiness"]["approved_comparisons"] == 0

    by_id = {item["indicator_id"]: item for item in report["indicators"]}
    worldpop = by_id["worldpop_population_estimate"]
    assert worldpop["coverage_min"] == pytest.approx(0.5316455696202531)
    assert len(worldpop["areas_below_95_percent"]) == 13
    assert worldpop["denominator_readiness"] == "modelled_population_surface_support"

    density = by_id["worldpop_population_density"]
    assert density["denominator_readiness"] == "verified_epsg32736_area"

    osm = by_id["osm_building_density"]
    assert osm["temporal_readiness"] == "2026_osm_extract_snapshot"
    assert "completeness" in " ".join(osm["evidence_gaps"])

    wc = by_id["worldcover_built_up_fraction"]
    assert wc["coverage_min"] == pytest.approx(1.0)
    assert wc["denominator_readiness"] == "valid_classified_pixel_area"

    sep = by_id["ndvi_sep_mean"]
    oct = by_id["ndvi_oct_mean"]
    assert sep["temporal_readiness"] == "single_scene_not_temporal_change"
    assert oct["temporal_readiness"] == "single_scene_not_temporal_change"


def test_analytical_readiness_writes_json_and_markdown(tmp_path: Path) -> None:
    report = assess_indicator_analytical_readiness(
        profile_path=ROOT / "data/processed/indicators/indicator_profile.json",
        review_path=ROOT / "data/processed/indicators/indicator_review_report.json",
        integrated_csv=ROOT / "data/processed/blantyre_26_area_integrated_dataset.csv",
        boundary_path=ROOT / "data/boundaries/processed/blantyre_wards_2018.geojson",
    )
    json_path = tmp_path / "readiness.json"
    md_path = tmp_path / "readiness.md"

    write_readiness_reports(report, json_path, md_path)

    loaded = json.loads(json_path.read_text())
    assert loaded["indicator_count"] == 15
    markdown = md_path.read_text()
    assert "Blantyre Indicator Analytical Readiness" in markdown
    assert "worldpop_population_estimate" in markdown

    with pytest.raises(FileExistsError):
        write_readiness_reports(report, json_path, md_path)


def test_registry_definitions_are_conservative_and_ndvi_comparison_is_blocked(
    tmp_path: Path,
) -> None:
    profile = json.loads((ROOT / "data/processed/indicators/indicator_profile.json").read_text())
    manifest = json.loads((ROOT / "data/processed/indicators/indicator_manifest.json").read_text())

    by_id = {item["indicator_id"]: item for item in manifest["indicators"]}
    for indicator_id in (
        "worldcover_built_up_fraction",
        "worldcover_bare_sparse_fraction",
        "osm_building_footprint_fraction",
        "osm_road_length_density",
        "osm_building_density",
        "osm_amenity_density",
    ):
        assert by_id[indicator_id]["higher_value_means"] == "not_interpretable"

    assert by_id["ndvi_sep_mean"]["numerator_definition"]
    assert by_id["ndvi_sep_mean"]["denominator_definition"]
    assert by_id["ndvi_oct_mean"]["numerator_definition"]
    assert by_id["ndvi_oct_mean"]["denominator_definition"]

    left_profile = tmp_path / "left-profile.json"
    right_profile = tmp_path / "right-profile.json"
    left_profile.write_text(json.dumps(profile), encoding="utf-8")
    right_profile.write_text(json.dumps(profile), encoding="utf-8")

    review = json.loads(
        (ROOT / "data/processed/indicators/indicator_review_report.json").read_text()
    )
    left_review = tmp_path / "left-review.json"
    right_review = tmp_path / "right-review.json"
    import hashlib

    left_review_data = json.loads(json.dumps(review))
    right_review_data = json.loads(json.dumps(review))
    left_review_data["profile_sha256"] = hashlib.sha256(left_profile.read_bytes()).hexdigest()
    right_review_data["profile_sha256"] = hashlib.sha256(right_profile.read_bytes()).hexdigest()
    left_review.write_text(json.dumps(left_review_data), encoding="utf-8")
    right_review.write_text(json.dumps(right_review_data), encoding="utf-8")

    request = tmp_path / "comparison-request.json"
    request.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "comparisons": [
                    {
                        "comparison_id": "ndvi-sep-to-oct",
                        "intent": "temporal_change",
                        "left_indicator_id": "ndvi_sep_mean",
                        "right_indicator_id": "ndvi_oct_mean",
                        "minimum_coverage_fraction": 0.95,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = compare_indicator_profiles(
        left_profile,
        right_profile,
        request,
        left_review,
        right_review,
    )
    comparison = result["comparisons"][0]
    assert comparison["compatibility"] == "not_comparable"
    assert any("approved" in blocker.lower() for blocker in comparison["blockers"])

def test_readiness_source_report_checksums_reference_tracked_inputs() -> None:
    report = assess_indicator_analytical_readiness(
        profile_path=ROOT / "data/processed/indicators/indicator_profile.json",
        review_path=ROOT / "data/processed/indicators/indicator_review_report.json",
        integrated_csv=ROOT / "data/processed/blantyre_26_area_integrated_dataset.csv",
        boundary_path=ROOT / "data/boundaries/processed/blantyre_wards_2018.geojson",
    )
    source_paths = {
        "worldpop": ROOT / "data/processed/worldpop_2024_planning_areas.json",
        "ndvi_sep": ROOT / "data/processed/sentinel2/ndvi_20250904.tif.json",
        "ndvi_oct": ROOT / "data/processed/sentinel2/ndvi_20251016.tif.json",
        "worldcover": ROOT / "data/processed/worldcover/worldcover_2021_planning_areas.json",
        "osm": ROOT / "data/processed/osm/blantyre_osm_area_indicators.json",
    }
    expected = {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in source_paths.items()
    }

    assert all(path.is_file() for path in source_paths.values())
    assert report["provenance"]["source_report_sha256"] == expected

