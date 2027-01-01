import pytest

from scripts.thermal_coverage_audit import DEFAULT_TARGET_CRS
from scripts.freeze_phase4_thermal_coverage_definition import (
    COVERAGE_TARGET,
    CANDIDATE_STUDY_CELLS,
    HISTORICAL_STUDY_CELL_COUNTS,
    HISTORICAL_STUDY_CELL_COUNTS,
    TARGET_CRS,
    minimum_valid_cells,
)


def test_thermal_grid_uses_southern_hemisphere_utm_zone_36():
    assert TARGET_CRS == "EPSG:32736"
    assert DEFAULT_TARGET_CRS == "EPSG:32736"


def test_historical_denominator_candidates_are_both_retained():
    assert CANDIDATE_STUDY_CELLS == (262_633,)\n    assert HISTORICAL_STUDY_CELL_COUNTS == (262_646, 262_667)


def test_project_target_requires_ceiling_to_whole_valid_cells():
    assert COVERAGE_TARGET == 0.00990
    assert minimum_valid_cells(262_646) == 2_601
    assert minimum_valid_cells(262_667) == 2_601


def test_legacy_baseline_fraction_is_not_reused_on_corrected_grid():
    legacy_fraction = 0.001378170839884721
    assert round(legacy_fraction * 262_667) == 362
    assert minimum_valid_cells(262_633) == 2_601


@pytest.mark.parametrize("denominator,target", [(0, 0.01), (10, 0), (10, 1.1), (10, float("nan"))])
def test_invalid_coverage_threshold_inputs_are_rejected(denominator, target):
    with pytest.raises(ValueError):
        minimum_valid_cells(denominator, target)
