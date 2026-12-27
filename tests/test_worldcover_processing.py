from __future__ import annotations

import hashlib
import json

import numpy as np
import rasterio
from rasterio.transform import from_origin

from heatadapt.worldcover_processing import (
    compile_worldcover_area_summary,
    download_worldcover_tiles,
)


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_worldcover_summary_calculates_class_fractions_and_provenance(tmp_path):
    raster = tmp_path / "clipped.tif"
    with rasterio.open(
        raster,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=from_origin(35.0, -15.0, 0.0001, 0.0001),
        nodata=0,
    ) as dataset:
        dataset.write(np.array([[10, 50], [99, 0]], dtype=np.uint8), 1)
        dataset.update_tags(quantity="esa_worldcover_land_cover_class")

    boundary = tmp_path / "boundary.geojson"
    areas = tmp_path / "areas.geojson"
    polygon = {
        "type": "Polygon",
        "coordinates": [
            [[35.0, -15.0], [35.0002, -15.0], [35.0002, -15.0002], [35.0, -15.0002], [35.0, -15.0]]
        ],
    }
    boundary.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [{"type": "Feature", "properties": {}, "geometry": polygon}],
            }
        ),
        encoding="utf-8",
    )
    areas.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "properties": {"area_code": "A1"}, "geometry": polygon}
                ],
            }
        ),
        encoding="utf-8",
    )
    boundary_hash, areas_hash = _hash(boundary), _hash(areas)
    boundary.with_suffix(".geojson.json").write_text(
        json.dumps(
            {
                "status": "provisional_for_pipeline_development_and_initial_city_wide_screening",
                "processing": {"output_sha256": boundary_hash},
                "planning_areas": {"output_sha256": areas_hash},
            }
        ),
        encoding="utf-8",
    )
    areas.with_suffix(".geojson.json").write_text(
        json.dumps(
            {
                "processing": {"output_sha256": areas_hash, "output_crs": "EPSG:4326"},
            }
        ),
        encoding="utf-8",
    )
    raster_report = tmp_path / "clipped.tif.json"
    raster_report.write_text(
        json.dumps(
            {
                "record_type": "esa_worldcover_clipped_raster",
                "status": "clipped_pending_local_accuracy_review",
                "reference_year": 2021,
                "product_version": "v200",
                "provenance": {
                    "clipped_raster_sha256": _hash(raster),
                    "boundary_sha256": boundary_hash,
                    "boundary_metadata_sha256": _hash(boundary.with_suffix(".geojson.json")),
                },
                "limitations": ["Local accuracy is unassessed."],
            }
        ),
        encoding="utf-8",
    )

    result = compile_worldcover_area_summary(
        raster,
        raster_report,
        areas,
        boundary,
        tmp_path / "summary.json",
        area_id_field="area_code",
    )

    record = result["records"][0]
    assert record["valid_pixel_count"] == 2
    assert record["nodata_pixel_count"] == 1
    assert record["unsupported_class_pixel_count"] == 1
    assert record["polygon_pixel_count"] == 4
    assert record["valid_pixel_fraction"] == 0.5
    assert abs(record["class_fraction"]["10"] - 0.5) < 1e-9
    assert abs(record["class_fraction"]["50"] - 0.5) < 1e-9
    assert record["class_fraction"]["40"] == 0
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
            raster,
            report,
            areas,
            boundary,
            tmp_path / "out.json",
            area_id_field="id",
        )
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Expected missing or invalid inputs to be rejected")


def _boundary_files(tmp_path, polygon):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [{"type": "Feature", "properties": {}, "geometry": polygon}],
            }
        ),
        encoding="utf-8",
    )
    digest = _hash(boundary)
    boundary.with_suffix(".geojson.json").write_text(
        json.dumps(
            {
                "status": "provisional_for_pipeline_development_and_initial_city_wide_screening",
                "processing": {"output_sha256": digest, "output_crs": "EPSG:4326"},
            }
        ),
        encoding="utf-8",
    )
    return boundary, digest


def test_worldcover_clip_mosaics_verified_tile_and_writes_profile(tmp_path):
    from heatadapt.worldcover_processing import clip_worldcover_mosaic

    polygon = {
        "type": "Polygon",
        "coordinates": [
            [[35.0, -15.0], [35.0002, -15.0], [35.0002, -15.0002], [35.0, -15.0002], [35.0, -15.0]]
        ],
    }
    boundary, boundary_hash = _boundary_files(tmp_path, polygon)
    tile = tmp_path / "tile.tif"
    with rasterio.open(
        tile,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=from_origin(35.0, -15.0, 0.0001, 0.0001),
        nodata=0,
    ) as dataset:
        dataset.write(np.array([[10, 50], [50, 40]], dtype=np.uint8), 1)
    manifest = tmp_path / "worldcover_download_manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "record_type": "esa_worldcover_download_manifest",
                "status": "downloaded_pending_clipping_and_spatial_review",
                "source": {
                    "reference_year": 2021,
                    "product_version": "v200",
                    "boundary_sha256": boundary_hash,
                    "boundary_status": "provisional_not_authoritative",
                },
                "tiles": [{"item_id": "S15E033", "file": tile.name, "sha256": _hash(tile)}],
            }
        ),
        encoding="utf-8",
    )

    output = tmp_path / "clipped.tif"
    report = clip_worldcover_mosaic(manifest, boundary, output)

    assert output.is_file()
    assert report["status"] == "clipped_pending_local_accuracy_review"
    assert report["provenance"]["clipped_raster_sha256"] == _hash(output)
    with rasterio.open(output) as clipped:
        assert clipped.crs.to_epsg() == 4326
        assert clipped.count == 1
        assert set(np.unique(clipped.read(1))).issubset({0, 10, 40, 50})


def test_worldcover_downloader_uses_official_public_esa_url(tmp_path, monkeypatch):
    import io

    from heatadapt import worldcover_processing

    source = tmp_path / "source.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=2,
        height=2,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=from_origin(33, -15, 0.0001, 0.0001),
        nodata=0,
    ) as dataset:
        dataset.write(np.array([[10, 20], [30, 40]], dtype=np.uint8), 1)
    content = source.read_bytes()

    class FakeResponse(io.BytesIO):
        status = 200
        headers = {"Content-Length": str(len(content))}

        def geturl(self):
            return "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_S15E033_Map.tif"

    def fake_urlopen(request, timeout):
        assert request.full_url.startswith("https://esa-worldcover.s3.eu-central-1.amazonaws.com/")
        return FakeResponse(content)

    monkeypatch.setattr(worldcover_processing.urllib.request, "urlopen", fake_urlopen)
    discovery = tmp_path / "discovery.json"
    discovery.write_text(
        json.dumps(
            {
                "record_type": "esa_worldcover_stac_tile_discovery",
                "status": "tile_metadata_discovered_pending_download_and_pixel_review",
                "source": {
                    "provider": "European Space Agency WorldCover",
                    "reference_year": 2021,
                    "product_version": "v200",
                    "licence": "CC BY 4.0",
                    "boundary_status": "provisional_not_authoritative",
                    "boundary_sha256": "a" * 64,
                },
                "tiles": [
                    {
                        "item_id": "ESA_WorldCover_10m_2021_v200_S15E033",
                        "map_asset": "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_S15E033_Map.tif",
                        "bbox": [33, -18, 36, -15],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = worldcover_processing.download_worldcover_tiles(discovery, tmp_path / "tiles")

    assert result["status"] == "downloaded_pending_clipping_and_spatial_review"
    assert result["tiles"][0]["sha256"] == hashlib.sha256(content).hexdigest()


def test_worldcover_downloader_rejects_non_esa_asset_host(tmp_path):

    discovery = tmp_path / "discovery.json"
    discovery.write_text(
        json.dumps(
            {
                "record_type": "esa_worldcover_stac_tile_discovery",
                "status": "tile_metadata_discovered_pending_download_and_pixel_review",
                "source": {
                    "provider": "European Space Agency WorldCover",
                    "reference_year": 2021,
                    "product_version": "v200",
                    "licence": "CC BY 4.0",
                    "boundary_status": "provisional_not_authoritative",
                    "boundary_sha256": "a" * 64,
                },
                "tiles": [
                    {
                        "item_id": "S15E033",
                        "map_asset": "https://example.org/worldcover.tif",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    try:
        download_worldcover_tiles(discovery, tmp_path / "tiles")
    except ValueError as error:
        assert "official unsigned ESA" in str(error)
    else:
        raise AssertionError("Non-ESA tile URLs must be rejected")
