from __future__ import annotations

import numpy as np
import pytest

from scripts.verify_sentinel2_ndvi_sources import summarise_aoi


def test_aoi_summary_counts_only_inside_valid_pixels():
    ndvi = np.array([[0.2, -9999.0], [0.8, 0.4]], dtype=np.float32)
    inside = np.array([[True, True], [False, True]])
    result = summarise_aoi(ndvi, inside)
    assert result["aoi_pixel_centres"] == 3
    assert result["valid_aoi_pixels"] == 2
    assert result["valid_aoi_fraction"] == pytest.approx(2 / 3)
    assert result["masked_aoi_pixels"] == 1
    assert result["ndvi_minimum"] == pytest.approx(0.2)
    assert result["ndvi_median"] == pytest.approx(0.3)
    assert result["ndvi_maximum"] == pytest.approx(0.4)


def test_aoi_summary_rejects_shape_mismatch():
    with pytest.raises(ValueError, match="shapes differ"):
        summarise_aoi(np.ones((2, 2)), np.ones((2, 3), dtype=bool))


def test_aoi_summary_rejects_empty_boundary_mask():
    with pytest.raises(ValueError, match="no pixel centres"):
        summarise_aoi(np.ones((2, 2)), np.zeros((2, 2), dtype=bool))


def test_zonal_reconciliation_accepts_only_small_edge_differences():
    from scripts.verify_sentinel2_ndvi_sources import zonal_differences_within_tolerance

    assert zonal_differences_within_tolerance([
        {"field": "polygon_pixel_count", "absolute_difference": 10},
        {"field": "valid_pixel_count", "absolute_difference": 10},
        {"field": "ndvi_mean", "absolute_difference": 0.00004},
    ])
    assert not zonal_differences_within_tolerance([
        {"field": "polygon_pixel_count", "absolute_difference": 11},
    ])
    assert not zonal_differences_within_tolerance([
        {"field": "ndvi_mean", "absolute_difference": 0.00006},
    ])
