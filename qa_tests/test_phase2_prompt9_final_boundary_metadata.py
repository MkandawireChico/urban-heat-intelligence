from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts/audit_phase2_final_boundary_metadata.py"
SPEC = importlib.util.spec_from_file_location("prompt9_audit", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def valid_inputs():
    return (
        {
            "source": {
                "provider": "World Bank Data Catalog",
                "dataset": "Malawi City Extents, dataset 0042046",
                "licence": "CC BY 4.0",
                "source_last_updated": "2018-02-24",
                "source_archive_sha256": MODULE.EXPECTED_ARCHIVE,
                "source_page": "https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents",
                "shapefile_metadata_creation_date": "2016-12-15"
            },
            "processing": {"source_layer": "MWI_BlantyreCity", "source_crs": "EPSG:32736", "source_feature_count": 26},
            "acquisition_verification": {"observed_checks": {"source_archive_sha256": MODULE.EXPECTED_ARCHIVE}}
        },
        {
            "record_type": "provisional_planning_area_boundary_preparation",
            "source": {"archive_sha256": MODULE.EXPECTED_ARCHIVE, "url": "https://datacatalogfiles.worldbank.org/ddh-published/0042046/1/DR0052566/mwi_blantyrecity.zip"},
            "processing": {"output_sha256": MODULE.EXPECTED_PLANNING, "feature_count": 26, "output_crs": "EPSG:4326"}
        },
        {
            "source": {"archive_sha256": MODULE.EXPECTED_ARCHIVE},
            "processing": {"output_sha256": MODULE.EXPECTED_CITY, "feature_count": 1, "output_crs": "EPSG:4326"}
        },
        {"ward_count": 23, "geometry_status": "not_obtained", "comparison": {"crosswalk_status": "unresolved"}},
        {
            "analysis_geography": {"feature_count": 26, "classification": "provisional planning areas", "boundary_sha256": MODULE.EXPECTED_PLANNING, "archive_sha256": MODULE.EXPECTED_ARCHIVE},
            "grid": {"crs": "EPSG:32736", "resolution_m": 100, "width": 175, "height": 216, "mask_inside_cells": 23636, "template_sha256": "48c022b289f2a1f955389e232bb2959305559bf28f0b9e502746ec1b79d50e59", "mask_sha256": "19755d1a5aba614fe24d1fcca8059d58d411ce178e542f8293a2b0724596396b"},
            "separate_nso_geography": {"crosswalk_approved": False}
        }
    )


def test_metadata_reconciliation_produces_explicit_separate_geographies():
    report = MODULE.validate_boundary_metadata(*valid_inputs())
    assert report["processed_products"]["planning_areas"]["feature_count"] == 26
    assert report["nso_reference"]["ward_count"] == 23
    assert report["nso_reference"]["crosswalk_status"] == "unresolved"
    assert report["decisions"]["crosswalk_or_population_allocation_approved"] is False


def test_unknown_or_changed_licence_fails_closed():
    values = list(valid_inputs())
    values[0]["source"]["licence"] = "unknown"
    with pytest.raises(ValueError, match="licence"):
        MODULE.validate_boundary_metadata(*values)


def test_checksum_drift_fails_closed():
    values = list(valid_inputs())
    values[1]["processing"]["output_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="checksum"):
        MODULE.validate_boundary_metadata(*values)


def test_grid_or_ward_crosswalk_drift_fails_closed():
    values = list(valid_inputs())
    values[4]["grid"]["resolution_m"] = 30
    with pytest.raises(ValueError, match="grid"):
        MODULE.validate_boundary_metadata(*values)
