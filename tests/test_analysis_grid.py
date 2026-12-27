from __future__ import annotations

import json

import geopandas as gpd
import pytest
from shapely.geometry import box

from heatadapt.analysis_grid import create_analysis_grid


def _boundary(path):
    frame = gpd.GeoDataFrame(
        {"area_id": ["A", "B"]},
        geometry=[box(10, 10, 110, 110), box(110, 10, 210, 110)],
        crs="EPSG:32736",
    )
    frame.to_file(path, driver="GeoJSON")


def test_grid_is_snapped_and_records_provenance(tmp_path):
    boundary = tmp_path / "areas.geojson"
    output = tmp_path / "grid.tif"
    _boundary(boundary)
    report = create_analysis_grid(
        boundary,
        output,
        target_crs="EPSG:32736",
        resolution_m=100,
        origin_x=0,
        origin_y=0,
    )
    assert report["width"] == 3
    assert report["height"] == 2
    assert report["bounds"] == {"west": 0, "south": 0, "east": 300, "north": 200}
    sidecar = json.loads((tmp_path / "grid.tif.json").read_text())
    assert sidecar["boundary_sha256"] == report["boundary_sha256"]
    assert sidecar["output_sha256"] == report["output_sha256"]


def test_grid_rejects_geographic_crs(tmp_path):
    boundary = tmp_path / "areas.geojson"
    _boundary(boundary)
    with pytest.raises(ValueError, match="projected"):
        create_analysis_grid(
            boundary, tmp_path / "grid.tif", target_crs="EPSG:4326", resolution_m=100
        )


def test_grid_rejects_degree_units_and_invalid_resolution(tmp_path):
    boundary = tmp_path / "areas.geojson"
    _boundary(boundary)
    with pytest.raises(ValueError, match="positive"):
        create_analysis_grid(
            boundary, tmp_path / "grid.tif", target_crs="EPSG:32736", resolution_m=0
        )


def test_grid_refuses_overwrite_without_force(tmp_path):
    boundary = tmp_path / "areas.geojson"
    output = tmp_path / "grid.tif"
    _boundary(boundary)
    create_analysis_grid(boundary, output, target_crs="EPSG:32736", resolution_m=100)
    with pytest.raises(FileExistsError):
        create_analysis_grid(boundary, output, target_crs="EPSG:32736", resolution_m=100)


def test_grid_applies_explicit_buffer_and_origin(tmp_path):
    boundary = tmp_path / "areas.geojson"
    _boundary(boundary)
    report = create_analysis_grid(
        boundary,
        tmp_path / "grid.tif",
        target_crs="EPSG:32736",
        resolution_m=100,
        origin_x=50,
        origin_y=50,
        buffer_m=25,
    )
    assert report["buffer_m"] == 25
    assert report["bounds"]["west"] == -50
    assert report["bounds"]["east"] == 250
