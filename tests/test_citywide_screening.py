from __future__ import annotations

import hashlib
import json

import geopandas as gpd
import pytest
from shapely.geometry import Polygon

from heatadapt import citywide_screening


def _inputs(tmp_path):
    boundary = tmp_path / "blantyre.geojson"
    boundary.write_text("boundary bytes", encoding="utf-8")
    boundary.with_suffix(".geojson.json").write_text(json.dumps({
        "status": "provisional_for_pipeline_development_and_initial_city_wide_screening",
        "source": {
            "provider": "World Bank Data Catalog",
            "feature_count": 26,
        },
    }), encoding="utf-8")

    population = tmp_path / "worldpop.tif"
    population.write_bytes(b"population raster")
    population_metadata = tmp_path / "worldpop.tif.json"
    population_metadata.write_text(json.dumps({
        "metadata": {
            "file_sha256": hashlib.sha256(population.read_bytes()).hexdigest(),
            "data_source": "WorldPop Global2 R2025A",
        },
        "request": {"layer": "population", "year": 2025},
        "source_boundary": {
            "sha256": hashlib.sha256(boundary.read_bytes()).hexdigest(),
        },
    }), encoding="utf-8")

    composite = tmp_path / "median.tif"
    composite.write_bytes(b"composite raster")
    composite_report = tmp_path / "median.json"
    composite_report.write_text(json.dumps({
        "record_type": "manually_reviewed_landsat_median_composite",
        "status": "review_required",
        "manual_review_confirmed": True,
        "composite": {
            "median_sha256": hashlib.sha256(composite.read_bytes()).hexdigest(),
        },
    }), encoding="utf-8")
    return boundary, population, population_metadata, composite_report, composite


def _patch_steps(monkeypatch, boundary):
    def fake_grid(boundary_path, output_path, **kwargs):
        output_path.write_bytes(b"grid")
        return {"record_type": "analysis_grid_template", "status": "created"}

    def fake_population(source, target, output, **kwargs):
        output.write_bytes(b"aligned population")
        output.with_suffix(output.suffix + ".json").write_text(json.dumps({
            "metadata": {
                "file_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            },
            "request": {"layer": "population", "year": 2025},
            "source_boundary": {
                "sha256": hashlib.sha256(boundary.read_bytes()).hexdigest(),
            },
        }), encoding="utf-8")
        return {"relative_population_sum_error": 0.0}

    def fake_lst(source, target, output, **kwargs):
        output.write_bytes(b"aligned lst")
        return {"target_valid_fraction": 0.75, "method": "average"}

    monkeypatch.setattr(citywide_screening, "create_analysis_grid", fake_grid)
    monkeypatch.setattr(citywide_screening, "align_population_raster_to_grid", fake_population)
    monkeypatch.setattr(citywide_screening, "aggregate_landsat_lst_to_grid", fake_lst)
    monkeypatch.setattr(
        citywide_screening.gpd,
        "read_file",
        lambda _path: gpd.GeoDataFrame(
            {"name": ["Blantyre"]},
            geometry=[Polygon([
                (34.9, -15.8), (35.0, -15.8), (35.0, -15.7), (34.9, -15.7)
            ])],
            crs="EPSG:4326",
        ),
    )
    monkeypatch.setattr(
        citywide_screening,
        "summarise_population_weighted_lst_by_area",
        lambda *_args, **_kwargs: [{
            "study_area_id": "blantyre_city_2018_provisional",
            "status": "review_required",
            "population_weighted_lst_celsius": 31.2,
            "represented_population_people": 250000.0,
            "population_support_fraction": 0.82,
        }],
    )


def test_citywide_screening_runs_alignment_and_reports_provisional_result(tmp_path, monkeypatch):
    boundary, population, population_metadata, composite_report, composite = _inputs(tmp_path)
    _patch_steps(monkeypatch, boundary)
    output_dir = tmp_path / "outputs"
    report_path = tmp_path / "screen.json"

    result = citywide_screening.run_citywide_population_weighted_lst(
        boundary,
        population,
        population_metadata,
        composite_report,
        composite,
        output_dir,
        report_path,
        minimum_lst_valid_fraction=0.5,
        minimum_population_support_fraction=0.8,
    )

    assert result["status"] == "review_required"
    assert result["citywide_result"]["population_weighted_lst_celsius"] == 31.2
    assert result["study_area"] == "Blantyre city-wide provisional extent"
    assert result["boundary"]["feature_count"] == 26
    assert json.loads(report_path.read_text())["record_type"] == (
        "provisional_citywide_population_weighted_lst_screen"
    )


def test_citywide_screening_refuses_non_provisional_boundary(tmp_path, monkeypatch):
    boundary, population, population_metadata, composite_report, composite = _inputs(tmp_path)
    sidecar = json.loads(boundary.with_suffix(".geojson.json").read_text())
    sidecar["status"] = "approved"
    boundary.with_suffix(".geojson.json").write_text(json.dumps(sidecar), encoding="utf-8")

    with pytest.raises(ValueError, match="provisional boundary"):
        citywide_screening.run_citywide_population_weighted_lst(
            boundary,
            population,
            population_metadata,
            composite_report,
            composite,
            tmp_path / "outputs",
            tmp_path / "screen.json",
            minimum_lst_valid_fraction=0.5,
        minimum_population_support_fraction=0.8,
        )


def test_citywide_screening_checks_population_boundary_checksum(tmp_path, monkeypatch):
    boundary, population, population_metadata, composite_report, composite = _inputs(tmp_path)
    sidecar = json.loads(population_metadata.read_text())
    sidecar["source_boundary"]["sha256"] = "0" * 64
    population_metadata.write_text(json.dumps(sidecar), encoding="utf-8")

    with pytest.raises(ValueError, match="boundary checksum"):
        citywide_screening.run_citywide_population_weighted_lst(
            boundary,
            population,
            population_metadata,
            composite_report,
            composite,
            tmp_path / "outputs",
            tmp_path / "screen.json",
            minimum_lst_valid_fraction=0.5,
        minimum_population_support_fraction=0.8,
        )


def test_citywide_screening_rejects_unreviewed_composite(tmp_path):
    boundary, population, population_metadata, composite_report, composite = _inputs(tmp_path)
    report = json.loads(composite_report.read_text())
    report["manual_review_confirmed"] = False
    composite_report.write_text(json.dumps(report), encoding="utf-8")

    with pytest.raises(ValueError, match="not a manually reviewed"):
        citywide_screening.run_citywide_population_weighted_lst(
            boundary,
            population,
            population_metadata,
            composite_report,
            composite,
            tmp_path / "outputs",
            tmp_path / "screen.json",
            minimum_lst_valid_fraction=0.5,
        minimum_population_support_fraction=0.8,
        )


def test_citywide_screening_requires_explicit_valid_fraction(tmp_path):
    boundary, population, population_metadata, composite_report, composite = _inputs(tmp_path)
    with pytest.raises(ValueError, match="greater than 0"):
        citywide_screening.run_citywide_population_weighted_lst(
            boundary,
            population,
            population_metadata,
            composite_report,
            composite,
            tmp_path / "outputs",
            tmp_path / "screen.json",
            minimum_lst_valid_fraction=0,
            minimum_population_support_fraction=0.8,
        )



def test_citywide_screening_holds_when_population_support_is_below_threshold(tmp_path, monkeypatch):
    boundary, population, population_metadata, composite_report, composite = _inputs(tmp_path)
    _patch_steps(monkeypatch, boundary)
    monkeypatch.setattr(
        citywide_screening,
        "summarise_population_weighted_lst_by_area",
        lambda *_args, **_kwargs: [{
            "study_area_id": "blantyre_city_2018_provisional",
            "status": "review_required",
            "population_weighted_lst_celsius": 31.2,
            "represented_population_people": 120000.0,
            "population_support_fraction": 0.48,
        }],
    )

    result = citywide_screening.run_citywide_population_weighted_lst(
        boundary,
        population,
        population_metadata,
        composite_report,
        composite,
        tmp_path / "outputs",
        tmp_path / "screen.json",
        minimum_lst_valid_fraction=0.5,
        minimum_population_support_fraction=0.8,
    )

    assert result["status"] == "hold_insufficient_population_support"
    assert result["minimum_population_support_fraction"] == 0.8


def test_citywide_screening_rejects_invalid_population_support_threshold(tmp_path):
    boundary, population, population_metadata, composite_report, composite = _inputs(tmp_path)
    with pytest.raises(ValueError, match="minimum_population_support_fraction"):
        citywide_screening.run_citywide_population_weighted_lst(
            boundary,
            population,
            population_metadata,
            composite_report,
            composite,
            tmp_path / "outputs",
            tmp_path / "screen.json",
            minimum_lst_valid_fraction=0.5,
            minimum_population_support_fraction=0,
        )
