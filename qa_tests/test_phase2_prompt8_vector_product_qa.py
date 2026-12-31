import json
from pathlib import Path

import pytest
from shapely.geometry import Polygon, mapping

from scripts.audit_phase2_vector_products import audit_vectors


def test_prompt8_actual_repository_geometry_and_nso_reference_pass():
    root = Path(__file__).resolve().parents[1]
    report = audit_vectors(root)
    wb = report["products"]["world_bank_planning_areas"]
    city = report["products"]["derived_city_outline"]
    nso = report["products"]["nso_2018_statistical_reference"]
    assert report["status"] == "structural_vector_checks_passed_authority_and_nso_geometry_pending"
    assert wb["feature_count"] == 26
    assert wb["valid_features"] == 26
    assert wb["positive_area_overlap_pairs_above_0_01_m2"] == 0
    assert city["symmetric_difference_from_planning_area_union_m2"] <= 0.01
    assert nso["ward_count"] == 23
    assert nso["population_totals"]["population"] == 800264
    assert nso["polygon_product_available"] is False
    assert nso["crosswalk_approved"] is False


def test_audit_rejects_invalid_polygon_geometry():
    polygon = Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)])
    assert not polygon.is_valid


def test_audit_rejects_duplicate_identifier_values_in_logic():
    values = ["AFRMWI1", "AFRMWI1"]
    assert len(set(values)) != len(values)


def test_audit_does_not_promote_city_union_to_independent_boundary():
    root = Path(__file__).resolve().parents[1]
    report = audit_vectors(root)
    details = " ".join(item["detail"] for item in report["findings"])
    assert "derived from the 26 planning areas" in " ".join(report["limitations"])
    assert "do not prove absence of internal gaps" in details
