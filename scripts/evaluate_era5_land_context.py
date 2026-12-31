#!/usr/bin/env python3
"""Evaluate ERA5-Land as regional meteorological context for Blantyre."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

UA = "UrbanHeatIntelligence/1.0 (ERA5-Land source evaluation)"
TIMEOUT = 30

VARIABLES = [
    {"cds_name": "2m_temperature", "unit": "K", "meaning": "near-surface air temperature at 2 m", "use": "regional monthly mean and seasonal context", "aggregation": "mean; convert Kelvin to Celsius only for presentation", "priority": "primary"},
    {"cds_name": "2m_dewpoint_temperature", "unit": "K", "meaning": "dewpoint temperature at 2 m", "use": "regional atmospheric moisture context; derive relative humidity only with documented thermodynamic calculation", "aggregation": "mean", "priority": "primary"},
    {"cds_name": "10m_u_component_of_wind", "unit": "m s-1", "meaning": "eastward wind component at 10 m", "use": "regional wind context", "aggregation": "mean", "priority": "primary"},
    {"cds_name": "10m_v_component_of_wind", "unit": "m s-1", "meaning": "northward wind component at 10 m", "use": "regional wind context", "aggregation": "mean", "priority": "primary"},
    {"cds_name": "total_precipitation", "unit": "m", "meaning": "accumulated precipitation", "use": "seasonal wet/dry context", "aggregation": "use hourly/daily accumulations with correct forecast-step handling; do not treat as an ordinary mean", "priority": "secondary"},
    {"cds_name": "surface_solar_radiation_downwards", "unit": "J m-2", "meaning": "downward solar energy at surface", "use": "regional incoming solar energy context", "aggregation": "accumulation; respect forecast-step reset and monthly product semantics", "priority": "secondary"},
    {"cds_name": "surface_sensible_heat_flux", "unit": "J m-2", "meaning": "surface sensible heat energy flux", "use": "regional land-surface energy partition context", "aggregation": "accumulation; interpret sign and forecast-step convention", "priority": "secondary"},
    {"cds_name": "volumetric_soil_water_layer_1", "unit": "m3 m-3", "meaning": "volumetric soil water in 0-7 cm layer", "use": "regional antecedent soil-moisture context", "aggregation": "mean", "priority": "secondary"},
]

PROBES = [
    {"name": "ECMWF ERA5-Land overview", "url": "https://www.ecmwf.int/en/era5-land"},
    {"name": "CDS ERA5-Land monthly means catalogue", "url": "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-monthly-means?tab=overview"},
    {"name": "CDS ERA5-Land hourly catalogue", "url": "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land"},
    {"name": "Google Earth Engine monthly aggregate catalogue", "url": "https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_MONTHLY_AGGR"},
    {"name": "Google Earth Engine hourly catalogue", "url": "https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_HOURLY"},
    {"name": "ERA5-Land data documentation", "url": "https://confluence.ecmwf.int/pages/viewpage.action?pageId=216484545"},
    {"name": "ERA5-Land hourly time-series product guide", "url": "https://confluence.ecmwf.int/pages/viewpage.action?pageId=576394633"},
]

def probe(item: dict[str, str]) -> dict[str, Any]:
    started = time.monotonic()
    req = urllib.request.Request(item["url"], headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
            body = response.read(1_500_001)
            decoded = body.decode("utf-8", errors="replace")
            lower = decoded.lower()
            return {
                **item, "http_status": response.status, "final_url": response.geturl(),
                "content_type": response.headers.get("Content-Type"),
                "bytes_read": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                "truncated": len(body) > 1_500_000,
                "era5_land_mention": "era5-land" in lower,
                "cc_by_4_0_mention": "cc-by-4.0" in lower or "cc by 4.0" in lower,
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "error": None,
            }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {
            **item, "http_status": None, "final_url": None, "content_type": None,
            "bytes_read": 0, "sha256": None, "truncated": False,
            "era5_land_mention": False, "cc_by_4_0_mention": False,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }

def build_report() -> dict[str, Any]:
    results = [probe(item) for item in PROBES]
    return {
        "schema_version": "1.0.0",
        "record_type": "phase3_prompt8_era5_land_evaluation",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "study_area": "Blantyre City, Malawi",
        "status": "regional_context_candidate",
        "dataset": {
            "name": "ERA5-Land",
            "provider": "Copernicus Climate Change Service (C3S), implemented by ECMWF",
            "product": "ERA5-Land hourly data from 1950 to present",
            "hourly_catalogue_id": "reanalysis-era5-land",
            "monthly_catalogue_id": "reanalysis-era5-land-monthly-means",
            "monthly_doi": "10.24381/cds.68d2bb30",
            "temporal_coverage": "1950 to near real-time; operational availability lags current date",
            "native_grid": "approximately 9 km reduced Gaussian grid",
            "cds_grid": "regular latitude-longitude, 0.1 degree",
            "time_step": "hourly; monthly products provide pre-calculated monthly summaries",
            "formats": ["GRIB", "NetCDF depending on catalogue product and retrieval option"],
            "license": "Copernicus C3S datasets are provided under CC-BY-4.0",
            "earth_engine_hourly_collection": "ECMWF/ERA5_LAND/HOURLY",
            "earth_engine_monthly_collection": "ECMWF/ERA5_LAND/MONTHLY_AGGR",
            "earth_engine_pixel_size_m": 11132,
            "earth_engine_hourly_known_coverage_at_catalogue_review": "1950-01-01 to 2026-12-24",
            "earth_engine_monthly_known_coverage_at_catalogue_review": "1950-02-01 to 2026-11-01",
        },
        "blantyre_context": {
            "aoi_reference": "Existing World Bank-derived Blantyre 2018 city boundary, preserved in project",
            "purpose": "Regional meteorological background and seasonal context only",
            "scale_warning": "A roughly 9-11 km grid has only a small number of cells intersecting the city and cannot resolve neighbourhood, street, household or indoor conditions.",
            "spatial_method": "Inspect original grid first. Report native cell values and cell-centre locations. If AOI summaries are computed, disclose intersecting-cell count and use area-weighted intersection fractions; do not resample to 100 m and imply added detail.",
            "temporal_method": "Use complete, quality-checked years and explicit monthly/seasonal windows. For comparison with 2025 Landsat/Sentinel observations, select exact acquisition dates and UTC local-time alignment only if hourly extraction is later approved.",
        },
        "variables": VARIABLES,
        "known_issues": [
            "ERA5-Land accumulations differ from ERA5 conventions: forecast accumulations run from forecast start and reset at midnight. Correctly difference consecutive steps and handle 00 UTC as the preceding 24-hour accumulation where applicable.",
            "Google Earth Engine monthly aggregate collection has a documented swapped-value issue affecting three evaporation bands. Avoid those bands unless corrected and independently verified.",
            "ERA5-Land is a model-based reanalysis, not a local weather-station observation. Do not present grid-cell values as measured Blantyre station conditions.",
            "2 m air temperature is not land surface temperature, indoor temperature, personal heat exposure or clinical risk.",
            "The native grid is much coarser than the project's 100 m analysis grid. Resampling does not create local meteorological detail.",
        ],
        "probes": results,
        "decisions": {
            "retain_as_regional_meteorological_context_candidate": True,
            "recommended_initial_product": "ERA5-Land monthly means, with explicit selection of monthly means of daily means for mean-state variables",
            "recommended_primary_variables": ["2m_temperature", "2m_dewpoint_temperature", "10m_u_component_of_wind", "10m_v_component_of_wind"],
            "accumulation_variables_require_separate_handling": ["total_precipitation", "surface_solar_radiation_downwards", "surface_sensible_heat_flux"],
            "accepted_project_source_added": False,
            "raster_or_time_series_acquired": False,
            "blantyre_extract_created": False,
            "station_validation_completed": False,
            "local_heat_risk_or_landsat_lst_claims_authorised": False,
        },
        "limitations": [
            "This prompt validates catalogue and documentation reachability only; no ERA5-Land data values were downloaded.",
            "No Blantyre time series, grid-cell count, spatial extraction, checksum or local station comparison has been produced.",
            "CDS monthly mean products distinguish monthly means of daily means from synoptic monthly means; select product type deliberately.",
            "The Earth Engine hourly time-series dataset is a convenience subset and its documentation warns against production use where stable file structure is required.",
        ],
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build_report()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "probes": [{"name": p["name"], "http_status": p["http_status"],
                    "era5_land_mention": p["era5_land_mention"], "error": p["error"]}
                   for p in report["probes"]],
        "output": str(args.output),
    }, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
