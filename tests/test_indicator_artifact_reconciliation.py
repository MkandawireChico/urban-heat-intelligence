"""Cross-check the 15 indicator definitions, values and registered artifacts."""

import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def _json(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_indicator_ids_reconcile_across_all_registry_stages() -> None:
    mapping = _json("data/indicator_artifact_reconciliation.json")
    manifest = _json("data/processed/indicators/indicator_manifest.json")
    profile = _json("data/processed/indicators/indicator_profile.json")
    review_manifest = _json("data/processed/indicators/indicator_review_manifest.json")
    review_report = _json("data/processed/indicators/indicator_review_report.json")
    readiness = _json("data/processed/indicators/analytical_readiness.json")

    expected = {item["indicator_id"] for item in manifest["indicators"]}
    assert len(expected) == 15
    assert {item["indicator_id"] for item in profile["indicators"]} == expected
    assert {item["indicator_id"] for item in review_manifest["reviews"]} == expected
    assert {item["indicator_id"] for item in review_report["indicators"]} == expected
    assert {item["indicator_id"] for item in readiness["indicators"]} == expected
    assert {item["indicator_id"] for item in mapping["indicator_mappings"]} == expected
    assert all(item["status"] == "review_required" for item in review_report["indicators"])
    assert readiness["comparison_readiness"]["approved_comparisons"] == 0
    assert profile["composite_score_status"] == "not_calculated_by_design"


def test_all_390_indicator_values_match_csv_profile_and_integrated_dataset() -> None:
    mapping = _json("data/indicator_artifact_reconciliation.json")
    profile = _json("data/processed/indicators/indicator_profile.json")
    integrated = _json("data/processed/blantyre_26_area_integrated_dataset.json")
    profile_by_id = {item["indicator_id"]: item for item in profile["indicators"]}
    integrated_by_area = {item["ID_"]: item for item in integrated["records"]}

    assert len(integrated_by_area) == 26
    assert len(mapping["indicator_mappings"]) == 15
    checked = 0
    for item in mapping["indicator_mappings"]:
        source_path = ROOT / item["source_csv_path"]
        with source_path.open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == 26
        assert len({row["ID_"] for row in rows}) == 26
        assert _sha256(source_path) == item["source_csv_sha256"]
        profile_records = profile_by_id[item["indicator_id"]]["records"]
        for row in rows:
            area_id = row["ID_"]
            assert area_id in profile_records
            assert area_id in integrated_by_area
            csv_value = float(row["value"]) if row["value"] else None
            profile_value = profile_records[area_id]["value"]
            integrated_value = integrated_by_area[area_id][item["integrated_dataset_field"]]
            assert csv_value is not None
            assert math.isclose(csv_value, profile_value, rel_tol=1e-9, abs_tol=1e-9)
            assert math.isclose(csv_value, integrated_value, rel_tol=1e-9, abs_tol=1e-9)
            assert row["status"] == "observed"
            checked += 1
    assert checked == 390


def test_indicator_manifest_profile_and_review_hash_chain_is_consistent() -> None:
    manifest_path = ROOT / "data/processed/indicators/indicator_manifest.json"
    profile_path = ROOT / "data/processed/indicators/indicator_profile.json"
    review_manifest_path = ROOT / "data/processed/indicators/indicator_review_manifest.json"
    review_report_path = ROOT / "data/processed/indicators/indicator_review_report.json"
    integrated_csv_path = ROOT / "data/processed/blantyre_26_area_integrated_dataset.csv"
    profile = _json("data/processed/indicators/indicator_profile.json")
    review_manifest = _json("data/processed/indicators/indicator_review_manifest.json")
    review_report = _json("data/processed/indicators/indicator_review_report.json")
    readiness = _json("data/processed/indicators/analytical_readiness.json")
    execution = _json("data/processed/indicators/registry_execution_report.json")

    manifest_hash = _sha256(manifest_path)
    profile_hash = _sha256(profile_path)
    review_manifest_hash = _sha256(review_manifest_path)
    review_report_hash = _sha256(review_report_path)
    integrated_hash = _sha256(integrated_csv_path)

    assert profile["manifest_sha256"] == manifest_hash
    assert review_manifest["profile_sha256"] == profile_hash
    assert review_report["profile_sha256"] == profile_hash
    assert review_report["review_manifest_sha256"] == review_manifest_hash
    assert readiness["provenance"]["profile_sha256"] == profile_hash
    assert readiness["provenance"]["review_sha256"] == review_report_hash
    assert readiness["provenance"]["integrated_csv_sha256"] == integrated_hash
    assert execution["manifest"]["sha256"] == manifest_hash
    assert execution["profile"]["sha256"] == profile_hash
    assert execution["integrated_dataset_sha256"] == integrated_hash


def test_storage_registry_artifacts_have_exact_indicator_dependencies() -> None:
    mapping = _json("data/indicator_artifact_reconciliation.json")
    artifacts = mapping["registry_artifacts"]
    by_key = {item["dataset_key"]: item for item in artifacts}
    all_ids = {item["indicator_id"] for item in mapping["indicator_mappings"]}
    osm_ids = {item["indicator_id"] for item in mapping["indicator_mappings"] if item["source_id"] == "openstreetmap"}
    worldcover_ids = {item["indicator_id"] for item in mapping["indicator_mappings"] if item["source_id"] == "esa-worldcover"}
    worldpop_ids = {item["indicator_id"] for item in mapping["indicator_mappings"] if item["source_id"] == "worldpop-global-demographic-data"}

    assert len(artifacts) == 17
    assert len(by_key) == 17
    for key in (
        "integrated:blantyre_26_area_integrated_dataset.csv",
        "integrated:blantyre_26_area_integrated_dataset.json",
        "integrated:indicator_profile.json",
        "integrated:indicator_review_report.json",
        "integrated:analytical_readiness.json",
    ):
        assert set(by_key[key]["indicator_ids"]) == all_ids
    assert set(by_key["osm:blantyre_osm_area_indicators.csv"]["indicator_ids"]) == osm_ids
    assert set(by_key["osm:blantyre_osm_area_indicators.json"]["indicator_ids"]) == osm_ids
    assert set(by_key["worldcover:worldcover_2021_planning_areas.json"]["indicator_ids"]) == worldcover_ids
    assert set(by_key["worldpop:worldpop_2024_planning_areas.json"]["indicator_ids"]) == worldpop_ids
    assert by_key["sentinel2:ndvi_20250904_planning_areas.json"]["indicator_ids"] == ["ndvi_sep_mean"]
    assert by_key["sentinel2:ndvi_20251016_planning_areas.json"]["indicator_ids"] == ["ndvi_oct_mean"]
    assert by_key["sentinel2:ndvi_20251102_planning_areas.json"]["indicator_ids"] == []
    assert by_key["sentinel2:ndvi_20251128_planning_areas.json"]["indicator_ids"] == []
    assert set(by_key["boundaries:blantyre_wards_2018.geojson"]["indicator_ids"]) == all_ids
    assert set(by_key["boundaries:blantyre_wards_2018.geojson.json"]["indicator_ids"]) == all_ids


def test_osm_and_population_coverage_caveats_are_preserved() -> None:
    mapping = _json("data/indicator_artifact_reconciliation.json")
    indicators = {item["indicator_id"]: item for item in mapping["indicator_mappings"]}

    for indicator_id in (
        "osm_amenity_density",
        "osm_building_density",
        "osm_building_footprint_fraction",
        "osm_road_length_density",
    ):
        assert indicators[indicator_id]["coverage_values_populated"] == 0
    assert len(indicators["worldpop_population_estimate"]["areas_below_95_percent_coverage"]) == 13
    assert len(indicators["worldpop_population_density"]["areas_below_95_percent_coverage"]) == 13
    assert len(indicators["ndvi_sep_mean"]["areas_below_95_percent_coverage"]) == 1


def test_readiness_source_report_checksums_match_tracked_source_reports() -> None:
    mapping = _json("data/indicator_artifact_reconciliation.json")
    readiness = _json("data/processed/indicators/analytical_readiness.json")
    paths = {
        "worldpop": ROOT / "data/processed/worldpop_2024_planning_areas.json",
        "ndvi_sep": ROOT / "data/processed/sentinel2/ndvi_20250904.tif.json",
        "ndvi_oct": ROOT / "data/processed/sentinel2/ndvi_20251016.tif.json",
        "worldcover": ROOT / "data/processed/worldcover/worldcover_2021_planning_areas.json",
        "osm": ROOT / "data/processed/osm/blantyre_osm_area_indicators.json",
    }
    expected = {name: _sha256(path) for name, path in paths.items()}

    assert all(path.is_file() for path in paths.values())
    assert readiness["provenance"]["source_report_sha256"] == expected
    assert mapping["pipeline"]["analytical_readiness_path"] == "data/processed/indicators/analytical_readiness.json"
