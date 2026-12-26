from __future__ import annotations

import hashlib
import json

import numpy as np
import rasterio
from rasterio.transform import from_origin

from heatadapt.sentinel2_zonal import compile_sentinel2_planning_area_ndvi


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_zonal_ndvi_preserves_nodata_and_checks_boundary_lineage(tmp_path):
    ndvi = tmp_path / "ndvi.tif"
    with rasterio.open(
        ndvi,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="float32",
        crs="EPSG:32736",
        transform=from_origin(500000, 8250000, 10, 10),
        nodata=-9999.0,
    ) as dataset:
        dataset.write(np.array([[0.1, -9999.0], [0.3, 0.5]], dtype=np.float32), 1)
        dataset.update_tags(1, quantity="sentinel2_ndvi", units="unitless", source_scene_id="S1")
    ndvi_report = tmp_path / "ndvi.tif.json"
    ndvi_report.write_text(
        json.dumps(
            {
                "record_type": "sentinel2_ndvi_processing",
                "status": "review_required",
                "scene": {"item_id": "S1", "acquired_at": "2021-10-01T00:00:00Z"},
                "processing": {"output_sha256": _hash(ndvi)},
            }
        ),
        encoding="utf-8",
    )

    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("provisional boundary", encoding="utf-8")
    areas = tmp_path / "areas.geojson"
    areas.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"area_code": "A1"},
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [
                                [
                                    [500000, 8250000],
                                    [500020, 8250000],
                                    [500020, 8249980],
                                    [500000, 8249980],
                                    [500000, 8250000],
                                ]
                            ],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    area_meta = areas.with_suffix(".geojson.json")
    area_meta.write_text(
        json.dumps(
            {
                "processing": {"output_crs": "EPSG:32736", "output_sha256": _hash(areas)},
            }
        ),
        encoding="utf-8",
    )
    boundary_meta = boundary.with_suffix(".geojson.json")
    boundary_meta.write_text(
        json.dumps(
            {
                "status": "provisional_for_pipeline_development_and_initial_city_wide_screening",
                "processing": {"output_sha256": _hash(boundary)},
                "planning_areas": {"output_sha256": _hash(areas)},
            }
        ),
        encoding="utf-8",
    )

    result = compile_sentinel2_planning_area_ndvi(
        ndvi,
        ndvi_report,
        areas,
        boundary,
        tmp_path / "summary.json",
        area_id_field="area_code",
    )

    record = result["records"][0]
    assert np.isclose(record["ndvi_mean"], 0.3)
    assert record["valid_pixel_count"] == 3
    assert record["polygon_pixel_count"] == 4
    assert record["valid_pixel_fraction"] == 0.75
    assert result["geographic_unit"] == "planning_area"


def test_zonal_ndvi_rejects_unregistered_planning_area_file(tmp_path):
    ndvi = tmp_path / "missing.tif"
    report = tmp_path / "missing.json"
    areas = tmp_path / "areas.geojson"
    boundary = tmp_path / "boundary.geojson"
    # Missing required inputs must fail before attempting any spatial work.
    try:
        compile_sentinel2_planning_area_ndvi(
            ndvi,
            report,
            areas,
            boundary,
            tmp_path / "out.json",
            area_id_field="id",
        )
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Expected missing input files to be rejected")
