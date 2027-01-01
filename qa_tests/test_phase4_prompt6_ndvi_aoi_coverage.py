from __future__ import annotations

import numpy as np
import pytest

from scripts.audit_phase4_prompt6_ndvi_aoi_coverage import summarise_masks


def test_exact_aoi_union_and_common_support_are_separate():
    study = np.ones((10, 10), dtype=bool)
    first = np.zeros((10, 10), dtype=bool)
    second = np.zeros((10, 10), dtype=bool)
    first[0, 0] = True
    first[0, 1] = True
    second[0, 1] = True
    second[1, 1] = True
    areas = [
        (f"AREA{i:02d}", f"Area {i}", np.eye(10, dtype=bool) if i < 10 else np.zeros((10, 10), dtype=bool))
        for i in range(26)
    ]
    report = summarise_masks(study, {"2025-09-04": first, "2025-10-16": second}, areas)
    assert report["study_area_pixels"] == 100
    assert report["scene_union_valid_pixels"] == 3
    assert report["scene_union_valid_fraction_of_study_area"] == pytest.approx(0.03)
    assert report["scene_common_valid_pixels"] == 1
    assert report["scene_common_valid_fraction_of_study_area"] == pytest.approx(0.01)
    assert report["planning_area_count"] == 26


def test_exact_aoi_audit_rejects_a_single_scene_input():
    study = np.ones((2, 2), dtype=bool)
    mask = np.ones((2, 2), dtype=bool)
    areas = [(f"AREA{i:02d}", f"Area {i}", mask.copy()) for i in range(26)]
    with pytest.raises(ValueError, match="Exactly two"):
        summarise_masks(study, {"2025-09-04": mask}, areas)


def test_exact_aoi_audit_rejects_duplicate_planning_area_ids():
    study = np.ones((2, 2), dtype=bool)
    mask = np.ones((2, 2), dtype=bool)
    areas = [("DUP", f"Area {i}", mask.copy()) for i in range(26)]
    with pytest.raises(ValueError, match="unique"):
        summarise_masks(study, {"2025-09-04": mask, "2025-10-16": mask}, areas)
