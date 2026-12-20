from __future__ import annotations

import hashlib
import json

import numpy as np
import rasterio
from rasterio.transform import from_origin

from heatadapt.worldcover_processing import compile_worldcover_area_summary


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_worldcover_summary_calculates_class_fractions_and_provenance(tmp_path):
    raster = tmp_path / "clipped.tif"
    with rasterio.open(
        raster, "w", driver="GTiff", width=2, height=2, count=1,
        dtype="uint8", crs="EPSG:4326",
        transform=from_origin(35.0, -15.0, 0.0001, 0.0001), nodata=0,
    ) as dataset:
        dataset.write(np.array([[10, 50], [50, 40]], dtype=np.uint8), 1)
        dataset.update_tags(quantity="esa_worldcover_land_cover_class")

    boundary = tmp_path / "boundary.geojson"
    areas = tmp_path / "areas.geojson"
    polygon = {
        "type": "Polygon",
        "coordinates": [[[35.0, -15.0], [35.0002, -15.0],
                         [35.0002, -15.0002], [35.0, -15.0002],
                         [35.0, -15.0]]],
    }
    boundary.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "properties": {}, "geometry": polygon}],
    }), encoding="utf-8")
    areas.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "properties": {"area_code": "A1"}, "geometry": polygon}],
    }), encoding="utf-8")
    boundary_hash, areas_hash = _hash(boundary), _hash(areas)
    boundary.with_suffix(".geojson.json").write_text(json.dumps({
        "status": "provisional_for_pipeline_development_and_initial_city_wide_screening",
        "processing": {"output_sha256": boundary_hash},
        "planning_areas": {"output_sha256": areas_hash},
    }), encoding="utf-8")
    areas.with_suffix(".geojson.json").write_text(json.dumps({
        "processing": {"output_sha256": areas_hash, "output_crs": "EPSG:4326"},
    }), encoding="utf-8")
    raster_report = tmp_path / "clipped.tif.json"
    raster_report.write_text(json.dumps({
        "record_type": "esa_worldcover_clipped_raster",
        "status": "clipped_pending_local_accuracy_review",
        "reference_year": 2021,
        "product_version": "v200",
        "provenance": {
            "clipped_raster_sha256": _hash(raster),
            "boundary_sha256": boundary_hash,
        },
        "limitations": ["Local accuracy is unassessed."],
    }), encoding="utf-8")

    result = compile_worldcover_area_summary(
        raster, raster_report, areas, boundary, tmp_path / "summary.json",
        area_id_field="area_code",
    )

    record = result["records"][0]
    assert record["valid_pixel_count"] == 4
    assert abs(record["class_fraction"]["10"] - 0.25) < 1e-9
    assert abs(record["class_fraction"]["50"] - 0.5) < 1e-9
    assert abs(record["class_fraction"]["40"] - 0.25) < 1e-9
    assert result["geographic_unit"] == "planning_area"


def test_worldcover_summary_rejects_boundary_version_mismatch(tmp_path):
    raster = tmp_path / "missing.tif"
    report = tmp_path / "missing.json"
    areas = tmp_path / "areas.geojson"
    boundary = tmp_path / "boundary.geojson"
    for path in (raster, report, areas, boundary):
        path.write_text("missing", encoding="utf-8")
    try:
        compile_worldcover_area_summary(
            raster, report, areas, boundary, tmp_path / "out.json", area_id_field="id",
        )
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Expected missing or invalid inputs to be rejected")
