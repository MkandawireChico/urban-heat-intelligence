from __future__ import annotations

import geopandas as gpd
import pytest
from shapely.geometry import Point, Polygon

from heatadapt.boundary import prepare_boundary_frame


def test_prepare_boundary_frame_preserves_features_and_reprojects():
    frame = gpd.GeoDataFrame(
        {"ward_id": ["W01"]},
        geometry=[
            Polygon(
                [
                    (700000, 8290000),
                    (701000, 8290000),
                    (701000, 8291000),
                    (700000, 8290000),
                ]
            )
        ],
        crs="EPSG:32736",
    )

    prepared = prepare_boundary_frame(frame)

    assert len(prepared) == 1
    assert prepared.crs.to_epsg() == 4326
    assert prepared.iloc[0]["ward_id"] == "W01"
    assert prepared.geometry.iloc[0].geom_type == "Polygon"


def test_prepare_boundary_frame_rejects_missing_crs():
    frame = gpd.GeoDataFrame(
        {"ward_id": ["W01"]},
        geometry=[Polygon([(0, 0), (1, 0), (1, 1), (0, 0)])],
    )

    with pytest.raises(ValueError, match="no CRS"):
        prepare_boundary_frame(frame)


def test_prepare_boundary_frame_rejects_non_polygon_geometry():
    frame = gpd.GeoDataFrame(
        {"name": ["point"]},
        geometry=[Point(1, 2)],
        crs="EPSG:4326",
    )

    with pytest.raises(ValueError, match="polygon"):
        prepare_boundary_frame(frame)


def test_inspect_polygon_partition_reports_positive_area_overlap_and_gap():
    from heatadapt.boundary import inspect_polygon_partition

    wards = gpd.GeoDataFrame(
        {"ward_code": ["A", "B"]},
        geometry=[
            Polygon([(0, 0), (2, 0), (2, 2), (0, 2)]),
            Polygon([(1, 0), (3, 0), (3, 2), (1, 2)]),
        ],
        crs="EPSG:4326",
    )
    extent = gpd.GeoDataFrame(
        {"name": ["study"]},
        geometry=[Polygon([(0, 0), (4, 0), (4, 2), (0, 2)])],
        crs="EPSG:4326",
    )

    result = inspect_polygon_partition(wards, "ward_code", study_area=extent)

    assert result["overlap_pair_count"] == 1
    assert result["overlap_pairs"][0]["left_id"] == "A"
    assert result["overlap_pairs"][0]["right_id"] == "B"
    assert result["overlap_pairs"][0]["overlap_area_m2"] > 0
    comparison = result["study_area_comparison"]
    assert comparison["gap_area_m2"] > 0
    assert comparison["outside_area_m2"] == 0
    assert 0 < comparison["coverage_fraction"] < 1


def test_inspect_polygon_partition_does_not_flag_shared_edges_as_overlaps():
    from heatadapt.boundary import inspect_polygon_partition

    wards = gpd.GeoDataFrame(
        {"ward_code": ["A", "B"]},
        geometry=[
            Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]),
            Polygon([(1, 0), (2, 0), (2, 1), (1, 1)]),
        ],
        crs="EPSG:4326",
    )

    result = inspect_polygon_partition(wards, "ward_code")

    assert result["overlap_pair_count"] == 0
    assert result["overlap_area_excess_m2"] == 0


def test_inspect_polygon_partition_requires_extent_crs():
    from heatadapt.boundary import inspect_polygon_partition

    wards = gpd.GeoDataFrame(
        {"ward_code": ["A"]},
        geometry=[Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])],
        crs="EPSG:4326",
    )
    extent = gpd.GeoDataFrame(
        {"name": ["study"]},
        geometry=[Polygon([(0, 0), (2, 0), (2, 2), (0, 2)])],
    )

    with pytest.raises(ValueError, match="declare a CRS"):
        inspect_polygon_partition(wards, "ward_code", study_area=extent)
