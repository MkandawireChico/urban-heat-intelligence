from __future__ import annotations

import csv
import json

import pytest

from heatadapt.citywide_export import export_citywide_screening_report


def _report(path):
    path.write_text(json.dumps({
        "record_type": "provisional_citywide_population_weighted_lst_screen",
        "status": "review_required",
        "study_area": "Blantyre city-wide provisional extent",
        "boundary": {
            "file": "blantyre_provisional.geojson",
            "status": "provisional_for_pipeline_development_and_initial_city_wide_screening",
            "source": {"provider": "World Bank Data Catalog"},
            "sha256": "a" * 64,
        },
        "population": {
            "data_source": "WorldPop Global2 R2025A",
            "year": 2025,
        },
        "temperature": {
            "file": "blantyre_lst_median_2025.tif",
            "sha256": "b" * 64,
        },
        "grid": {
            "crs": "EPSG:32736",
            "resolution_m": 100,
        },
        "temperature_alignment": {
            "target_valid_fraction": 0.74,
        },
        "minimum_lst_valid_fraction": 0.5,
        "minimum_population_support_fraction": 0.8,
        "citywide_result": {
            "status": "review_required",
            "population_weighted_lst_celsius": 31.25,
            "represented_population_people": 240000,
            "valid_population_people": 280000,
            "population_support_fraction": 0.857,
            "joint_valid_pixels": 18750,
        },
        "limitations": [
            "The boundary is provisional.",
            "WorldPop values are modelled estimates, not census counts.",
            "Landsat LST is not personal heat exposure.",
        ],
    }), encoding="utf-8")


def test_export_writes_pdf_and_csv_with_provenance(tmp_path):
    source = tmp_path / "screening.json"
    pdf = tmp_path / "screening.pdf"
    csv_path = tmp_path / "screening.csv"
    _report(source)

    result = export_citywide_screening_report(source, pdf, csv_path)

    assert pdf.read_bytes().startswith(b"%PDF")
    with csv_path.open(newline="", encoding="utf-8") as stream:
        row = next(csv.DictReader(stream))
    assert row["population_weighted_lst_celsius"] == "31.25"
    assert row["population_support_fraction"] == "0.857"
    assert row["boundary_status"].startswith("provisional")
    assert row["source_report_sha256"] == result["source_report_sha256"]
    assert len(result["pdf_sha256"]) == 64
    assert len(result["csv_sha256"]) == 64


def test_export_refuses_to_overwrite_existing_outputs(tmp_path):
    source = tmp_path / "screening.json"
    pdf = tmp_path / "screening.pdf"
    csv_path = tmp_path / "screening.csv"
    _report(source)
    pdf.write_bytes(b"existing")

    with pytest.raises(FileExistsError):
        export_citywide_screening_report(source, pdf, csv_path)


def test_export_rejects_wrong_report_type(tmp_path):
    source = tmp_path / "wrong.json"
    source.write_text('{"record_type":"other"}', encoding="utf-8")

    with pytest.raises(ValueError, match="not a provisional city-wide"):
        export_citywide_screening_report(
            source,
            tmp_path / "screening.pdf",
            tmp_path / "screening.csv",
        )


def test_export_requires_distinct_paths(tmp_path):
    source = tmp_path / "screening.json"
    _report(source)
    with pytest.raises(ValueError, match="must be different"):
        export_citywide_screening_report(
            source,
            tmp_path / "same.pdf",
            tmp_path / "same.pdf",
        )


def test_export_preserves_hold_status_when_no_citywide_result_exists(tmp_path):
    source = tmp_path / "held.json"
    document = json.loads((_report_source := (tmp_path / "template.json")).read_text()) if False else None
    _report(source)
    value = json.loads(source.read_text())
    value["status"] = "hold_insufficient_population_support"
    value["citywide_result"] = None
    source.write_text(json.dumps(value), encoding="utf-8")

    result = export_citywide_screening_report(
        source,
        tmp_path / "held.pdf",
        tmp_path / "held.csv",
    )

    assert result["status"] == "hold_insufficient_population_support"
    assert (tmp_path / "held.pdf").read_bytes().startswith(b"%PDF")
    with (tmp_path / "held.csv").open(newline="", encoding="utf-8") as stream:
        row = next(csv.DictReader(stream))
    assert row["report_status"] == "hold_insufficient_population_support"
    assert row["population_weighted_lst_celsius"] == ""
