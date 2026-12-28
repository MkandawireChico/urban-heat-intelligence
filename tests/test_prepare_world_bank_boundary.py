from __future__ import annotations

import hashlib
import json
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import Polygon

from scripts.prepare_world_bank_boundary import prepare_boundary_archive


def _frame() -> gpd.GeoDataFrame:
    polygons = []
    names = []
    for index in range(26):
        column = index % 13
        row = index // 13
        west = 500000 + column * 1000
        south = 8240000 + row * 1000
        polygons.append(
            Polygon(
                [
                    (west, south),
                    (west + 1000, south),
                    (west + 1000, south + 1000),
                    (west, south + 1000),
                ]
            )
        )
        names.append(f"Ward {index + 1}")
    return gpd.GeoDataFrame({"TA_NAME": names}, geometry=polygons, crs="EPSG:32736")


def test_boundary_preparation_checks_hash_feature_count_and_dissolves(tmp_path, monkeypatch):
    archive = tmp_path / "source.zip"
    archive.write_bytes(b"test archive bytes")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    original_read_file = gpd.read_file
    monkeypatch.setattr(
        gpd,
        "read_file",
        lambda path, **kwargs: (
            _frame() if Path(path) == archive else original_read_file(path, **kwargs)
        ),
    )
    output = tmp_path / "boundary.geojson"

    result = prepare_boundary_archive(
        archive,
        output,
        expected_sha256=digest,
    )

    boundary = gpd.read_file(output)
    metadata = json.loads(output.with_suffix(".geojson.json").read_text())
    assert len(boundary) == 1
    assert boundary.crs.to_epsg() == 4326
    assert result["source"]["feature_count"] == 26
    assert metadata["status"].startswith("provisional")
    assert len(metadata["processing"]["output_sha256"]) == 64

    planning_areas_path = tmp_path / "boundary_planning_areas.geojson"
    planning_areas = gpd.read_file(planning_areas_path)
    planning_metadata = json.loads(planning_areas_path.with_suffix(".geojson.json").read_text())
    assert len(planning_areas) == 26
    assert planning_areas.crs.to_epsg() == 4326
    assert "TA_NAME" in planning_areas.columns
    assert planning_metadata["processing"]["feature_count"] == 26
    assert (
        planning_metadata["processing"]["output_sha256"]
        == hashlib.sha256(planning_areas_path.read_bytes()).hexdigest()
    )
    assert result["planning_areas"]["feature_count"] == 26
    assert (
        metadata["planning_areas"]["output_sha256"]
        == planning_metadata["processing"]["output_sha256"]
    )


def test_boundary_preparation_rejects_checksum_mismatch(tmp_path, monkeypatch):
    archive = tmp_path / "source.zip"
    archive.write_bytes(b"not the expected archive")
    monkeypatch.setattr(gpd, "read_file", lambda *_args, **_kwargs: _frame())

    with pytest.raises(ValueError, match="checksum mismatch"):
        prepare_boundary_archive(
            archive,
            tmp_path / "boundary.geojson",
            expected_sha256="0" * 64,
        )


def test_boundary_preparation_refuses_to_overwrite(tmp_path):
    archive = tmp_path / "source.zip"
    archive.write_bytes(b"source")
    output = tmp_path / "boundary.geojson"
    output.write_text("{}")

    with pytest.raises(FileExistsError, match="outputs already exist"):
        prepare_boundary_archive(archive, output, expected_sha256="")
