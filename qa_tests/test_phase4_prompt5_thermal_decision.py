from __future__ import annotations

import json
from pathlib import Path

from scripts.validate_phase4_prompt5_thermal_decision import validate


RECORD_PATH = Path("data/reference/phase4_prompt5_thermal_evidence_decision.json")


def load_record():
    return json.loads(RECORD_PATH.read_text(encoding="utf-8"))


def test_decision_record_is_valid_and_fail_closed():
    assert validate(load_record()) == []


def test_corrected_grid_and_threshold_are_frozen():
    record = load_record()
    basis = record["frozen_acceptance_basis"]
    assert basis["grid_crs"] == "EPSG:32736"
    assert basis["study_area_cells"] == 262633
    assert basis["minimum_unique_post_qa_valid_cells"] == 2601


def test_legacy_landsat_union_is_not_reused():
    landsat = load_record()["evidence_assessment"]["landsat_8_9_collection_2_level_2"]
    assert landsat["corrected_grid_post_qa_union_cells"] is None
    assert landsat["corrected_grid_post_qa_union_fraction"] is None
    assert landsat["acceptance_threshold_met"] is None


def test_catalogue_candidates_are_not_pixel_qa_acceptance():
    evidence = load_record()["evidence_assessment"]
    for product in (
        "ecostress_l2t_lste_v002",
        "modis_mod11a1_v061",
        "viirs_vnp21a1d_v002",
    ):
        assert evidence[product]["pixel_level_qa_complete"] is False
        assert evidence[product]["fixed_grid_support_measured"] is False


def test_no_thermal_publication_or_gap_filling_is_approved():
    decision = load_record()["decision"]
    assert decision["citywide_thermal_product_accepted"] is False
    assert decision["landsat_composite_approved"] is False
    assert decision["interpolation_or_gap_filling_permitted"] is False
