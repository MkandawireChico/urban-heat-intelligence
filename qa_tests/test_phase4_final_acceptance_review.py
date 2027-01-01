from __future__ import annotations

import json
from pathlib import Path

from scripts.validate_phase4_final_acceptance_review import validate_review


ROOT = Path(__file__).resolve().parents[1]


def load_report():
    return json.loads(
        (ROOT / "data/reference/phase4_final_acceptance_review.json").read_text(encoding="utf-8")
    )


def test_final_acceptance_review_passes_guardrails():
    assert validate_review(load_report()) == []


def test_worldpop_support_reconciles_and_missing_cells_are_not_imputed():
    report = load_report()
    report["population"]["supported_cells"] += 1
    assert any("do not reconcile" in error for error in validate_review(report))


def test_ndvi_rectangular_window_is_not_reported_as_aoi_coverage():
    report = load_report()
    report["sentinel2_ndvi"]["coverage_denominator_warning"] = "63 percent AOI coverage"
    assert any("denominator warning" in error for error in validate_review(report))


def test_worldcover_local_accuracy_cannot_be_assumed():
    report = load_report()
    report["worldcover"]["local_reference_sample_available"] = True
    assert any("local accuracy" in error for error in validate_review(report))


def test_osm_completeness_and_relation_limitation_remain_explicit():
    report = load_report()
    report["openstreetmap"]["relations_included"] = True
    assert any("relation omission" in error for error in validate_review(report))


def test_refreshed_cross_indicator_lineage_must_match_current_population_grid():
    report = load_report()
    report["cross_indicator_reconciliation"]["refreshed_cross_indicator_csv_population_cells"] = 28675
    assert any("does not reconcile" in error for error in validate_review(report))


def test_combined_priority_ranking_remains_unapproved():
    report = load_report()
    report["cross_indicator_reconciliation"]["combined_priority_or_ranking_approved"] = True
    assert any("ranking" in error for error in validate_review(report))


def test_landsat_union_and_common_scene_gates_remain_failed():
    report = load_report()
    report["landsat"]["post_qa_union_valid_cells"] = 2601
    assert any("threshold failure" in error for error in validate_review(report))


def test_thermal_publication_hold_cannot_be_removed():
    report = load_report()
    report["overall_decision"]["thermal_publication_hold"] = False
    assert any("publication hold" in error for error in validate_review(report))


def test_ndvi_exact_aoi_coverage_replaces_rectangular_window_denominator():
    report = load_report()
    report["sentinel2_ndvi"]["exact_aoi_coverage"]["union_valid_pixels"] = 100
    assert any("exact AOI union support" in error for error in validate_review(report))
