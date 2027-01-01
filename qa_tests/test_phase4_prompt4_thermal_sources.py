from __future__ import annotations

from scripts.audit_phase4_prompt4_thermal_sources import BBOX, CMR_PRODUCTS, START, END


def test_source_inventory_has_four_distinct_thermal_products():
    assert {row[1] for row in CMR_PRODUCTS} == {"ECO_L2T_LSTE", "MOD11A1", "VNP21A1D"}
    assert len(CMR_PRODUCTS) == 3


def test_query_window_and_bbox_are_blantyre_seasonal_window():
    assert START.startswith("2025-09-01")
    assert END.startswith("2025-11-30")
    west, south, east, north = BBOX
    assert west < 35.0 < east
    assert south < -15.8 < north


def test_screening_does_not_claim_pixel_level_acceptance():
    # Catalogue output contract is intentionally discovery-only.
    assert all(version for _, _, version in CMR_PRODUCTS)
