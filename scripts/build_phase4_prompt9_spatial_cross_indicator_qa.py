"""Cross-indicator spatial QA for Phase 4 Prompt 9.

Joins independently summarised indicators by the frozen planning-area ID only.
It does not resample source rasters or create a composite score.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BOUNDARY_SHA = "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"
PLANNING_AREAS_SHA = "16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291"
NDVI_DATES = ("20250904", "20251016", "20251102", "20251128")


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def records(payload: dict[str, Any], name: str) -> dict[str, dict[str, Any]]:
    values = payload.get("areas", payload.get("records"))
    if not isinstance(values, list):
        raise ValueError(f"{name} has no areas/records array")
    indexed: dict[str, dict[str, Any]] = {}
    for row in values:
        if not isinstance(row, dict) or not str(row.get("ID_", "")).strip():
            raise ValueError(f"{name} contains a row without ID_")
        key = str(row["ID_"]).strip()
        if key in indexed:
            raise ValueError(f"{name} contains duplicate ID_ {key}")
        indexed[key] = row
    return indexed


def number(value: Any, label: str, *, optional: bool = False) -> float | None:
    if value is None and optional:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{label} must be numeric, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        if optional and value is None:
            return None
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite")
    return result


def check_fraction(value: Any, label: str) -> float:
    result = number(value, label)
    assert result is not None
    if result < -1e-9 or result > 1 + 1e-9:
        raise ValueError(f"{label} must lie in [0, 1]")
    return min(1.0, max(0.0, result))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compile_spatial_cross_indicator_qa(data_root: Path) -> dict[str, Any]:
    processed = data_root / "processed"
    reference = data_root / "reference"
    pop_payload = load_json(processed / "worldpop_2024_planning_areas.json")
    wc_payload = load_json(processed / "worldcover/worldcover_2021_planning_areas.json")
    osm_payload = load_json(processed / "osm/blantyre_osm_area_indicators.json")
    pop_status = load_json(reference / "phase4_prompt7_population_processing_status.json")
    thermal = load_json(reference / "phase4_prompt1_thermal_coverage_definition.json")
    osm_status = load_json(reference / "phase4_prompt8_landcover_osm_status.json")

    ndvi_payloads = {
        date: load_json(processed / f"sentinel2/ndvi_{date}_planning_areas.json")
        for date in NDVI_DATES
    }
    source_rows = {
        "worldpop_2024": records(pop_payload, "WorldPop"),
        "worldcover_2021": records(wc_payload, "WorldCover"),
        "osm_2027_01_01": records(osm_payload, "OSM"),
        **{f"ndvi_{date}": records(payload, f"NDVI {date}") for date, payload in ndvi_payloads.items()},
    }
    expected_ids = set(source_rows["worldpop_2024"])
    if len(expected_ids) != 26:
        raise ValueError(f"Expected 26 unique planning areas, found {len(expected_ids)}")
    for name, indexed in source_rows.items():
        if set(indexed) != expected_ids:
            raise ValueError(
                f"{name} ID mismatch: missing={sorted(expected_ids-set(indexed))}; "
                f"unexpected={sorted(set(indexed)-expected_ids)}"
            )

    # Verify provenance against the frozen planning-area geometry and study boundary.
    pop_hashes = {str(row.get("boundary_sha256")) for row in source_rows["worldpop_2024"].values()}
    if pop_hashes != {PLANNING_AREAS_SHA}:
        raise ValueError(f"WorldPop planning-area checksum mismatch: {sorted(pop_hashes)}")
    for name, payload in [("WorldCover", wc_payload), ("OSM", osm_payload)]:
        provenance = payload.get("provenance", {})
        if provenance.get("boundary_sha256", provenance.get("osm_study_boundary_sha256")) != BOUNDARY_SHA:
            raise ValueError(f"{name} study-boundary checksum mismatch")
        if provenance.get("planning_areas_sha256") != PLANNING_AREAS_SHA:
            raise ValueError(f"{name} planning-area checksum mismatch")
    for date, payload in ndvi_payloads.items():
        provenance = payload.get("provenance", {})
        if provenance.get("boundary_sha256") != BOUNDARY_SHA:
            raise ValueError(f"NDVI {date} study-boundary checksum mismatch")
        if provenance.get("planning_areas_sha256") != PLANNING_AREAS_SHA:
            raise ValueError(f"NDVI {date} planning-area checksum mismatch")

    pop_grid = pop_status.get("target_grid", pop_status.get("grid", {}))
    if pop_grid:
        if pop_grid.get("crs") != "EPSG:32736" or pop_grid.get("resolution_m") != 100:
            raise ValueError("WorldPop grid metadata does not match the frozen 100 m EPSG:32736 grid")
        if pop_grid.get("width") != 175 or pop_grid.get("height") != 216:
            raise ValueError("WorldPop target-grid dimensions differ from the frozen 175 x 216 grid")
    thermal_grid = thermal.get("grid", {})
    if thermal_grid.get("crs") != "EPSG:32736" or thermal_grid.get("resolution_m") != 30:
        raise ValueError("Thermal coverage grid metadata does not match 30 m EPSG:32736")
    if thermal.get("expected_study_area_cells") != 262633:
        raise ValueError("Thermal study-mask denominator differs from the frozen 262,633 cells")

    area_rows: list[dict[str, Any]] = []
    population_fractions: list[float] = []
    ndvi_coverage: dict[str, list[float]] = {date: [] for date in NDVI_DATES}
    worldcover_fractions: list[float] = []
    for identifier in sorted(expected_ids):
        pop = source_rows["worldpop_2024"][identifier]
        wc = source_rows["worldcover_2021"][identifier]
        osm = source_rows["osm_2027_01_01"][identifier]
        row: dict[str, Any] = {"ID_": identifier}

        pop_fraction = check_fraction(pop.get("valid_fraction"), f"{identifier} WorldPop valid_fraction")
        population_fractions.append(pop_fraction)
        valid_pixels = int(number(pop.get("valid_pixels"), f"{identifier} WorldPop valid_pixels"))
        nodata_pixels = int(number(pop.get("nodata_pixels"), f"{identifier} WorldPop nodata_pixels"))
        total_pixels = int(number(pop.get("pixels_in_area"), f"{identifier} WorldPop pixels_in_area"))
        if valid_pixels + nodata_pixels != total_pixels:
            raise ValueError(f"{identifier} WorldPop valid + NoData pixels do not reconcile")
        if abs(pop_fraction - valid_pixels / total_pixels) > 1e-8:
            raise ValueError(f"{identifier} WorldPop valid_fraction does not reconcile")

        wc_fraction = check_fraction(wc.get("valid_pixel_fraction"), f"{identifier} WorldCover valid fraction")
        worldcover_fractions.append(wc_fraction)
        class_fractions = wc.get("class_fraction", {})
        if not isinstance(class_fractions, dict):
            raise ValueError(f"{identifier} WorldCover class_fraction must be an object")
        class_sum = sum(number(v, f"{identifier} WorldCover class fraction") for v in class_fractions.values())
        if abs(class_sum - 1.0) > 1e-6:
            raise ValueError(f"{identifier} WorldCover class fractions sum to {class_sum}, not 1")
        if int(number(wc.get("unsupported_class_pixel_count"), f"{identifier} unsupported classes")) != 0:
            raise ValueError(f"{identifier} WorldCover has unsupported class codes")
        if float(number(osm.get("planning_area_km2"), f"{identifier} OSM area")) <= 0:
            raise ValueError(f"{identifier} OSM planning area must be positive")

        row.update({
            "worldpop_population_estimate_people": number(pop.get("population_estimate_people"), f"{identifier} population"),
            "worldpop_valid_fraction": pop_fraction,
            "worldpop_valid_pixels": valid_pixels,
            "worldpop_nodata_pixels": nodata_pixels,
            "worldpop_support_status": "below_95_percent" if pop_fraction < 0.95 else "at_or_above_95_percent",
            "worldcover_valid_fraction": wc_fraction,
            "worldcover_valid_classified_area_km2": number(wc.get("valid_classified_area_km2"), f"{identifier} WorldCover area"),
            "worldcover_built_up_fraction": number(class_fractions.get("50"), f"{identifier} built-up fraction"),
            "worldcover_tree_cover_fraction": number(class_fractions.get("10"), f"{identifier} tree-cover fraction"),
            "osm_building_count_per_km2": number(osm.get("mapped_building_count_per_km2"), f"{identifier} OSM building density"),
            "osm_building_footprint_fraction": number(osm.get("mapped_building_footprint_fraction"), f"{identifier} OSM building footprint fraction"),
            "osm_road_length_km_per_km2": number(osm.get("mapped_road_length_km_per_km2"), f"{identifier} OSM road density"),
            "osm_healthcare_mapped_object_count": number(osm.get("mapped_healthcare_facility_count", osm.get("mapped_healthcare_count")), f"{identifier} OSM healthcare count", optional=True),
            "osm_completeness_status": osm.get("osm_completeness_status", "unknown"),
        })

        for date in NDVI_DATES:
            ndvi = source_rows[f"ndvi_{date}"][identifier]
            fraction = check_fraction(ndvi.get("valid_pixel_fraction"), f"{identifier} NDVI {date} valid fraction")
            ndvi_coverage[date].append(fraction)
            mean = number(ndvi.get("ndvi_mean"), f"{identifier} NDVI {date} mean", optional=True)
            median = number(ndvi.get("ndvi_median"), f"{identifier} NDVI {date} median", optional=True)
            p10 = number(ndvi.get("ndvi_p10"), f"{identifier} NDVI {date} p10", optional=True)
            p90 = number(ndvi.get("ndvi_p90"), f"{identifier} NDVI {date} p90", optional=True)
            if any(value is not None and not -1.000001 <= value <= 1.000001 for value in (mean, median, p10, p90)):
                raise ValueError(f"{identifier} NDVI {date} statistic outside [-1, 1]")
            if all(value is not None for value in (p10, median, p90)) and not (p10 <= median <= p90):
                raise ValueError(f"{identifier} NDVI {date} quantiles are not ordered")
            row[f"ndvi_{date}_mean"] = mean
            row[f"ndvi_{date}_valid_fraction"] = fraction
        row["ndvi_sep_oct_mean_difference_descriptive_only"] = (
            row["ndvi_20251016_mean"] - row["ndvi_20250904_mean"]
            if row["ndvi_20251016_mean"] is not None and row["ndvi_20250904_mean"] is not None
            else None
        )
        area_rows.append(row)

    def coverage_stats(values: list[float]) -> dict[str, Any]:
        return {
            "minimum": min(values),
            "median": sorted(values)[len(values)//2],
            "maximum": max(values),
            "areas_at_or_above_95_percent": sum(value >= 0.95 for value in values),
            "areas_below_95_percent": sum(value < 0.95 for value in values),
        }

    osm_provenance = osm_payload.get("provenance", {})
    expected_osm_timestamp = "2027-01-01T05:41:48Z"
    expected_osm_payload_sha256 = "a14258c827212d6a4fc75a09716d953e6f659473171ece26dc1c8e4cabe1d8e7"
    if osm_provenance.get("osm_base_timestamp") != expected_osm_timestamp:
        raise ValueError("Prompt 9 requires the verified 2027-01-01 OSM planning-area summary")
    if osm_provenance.get("osm_geojson_sha256") != expected_osm_payload_sha256:
        raise ValueError("OSM area summary does not match the verified refreshed source payload")

    summary = {
        "record_type": "phase4_prompt9_spatial_cross_indicator_qa",
        "schema_version": "1.0.0",
        "status": "review_required_temporal_support_and_source_fitness_are_not_equivalent",
        "planning_area_count": len(expected_ids),
        "join_method": "exact ID_ join across independently generated planning-area summaries",
        "planning_area_boundary_sha256": PLANNING_AREAS_SHA,
        "study_boundary_sha256": BOUNDARY_SHA,
        "grid_compatibility": {
            "population_and_phase2_indicator_grid": {
                "crs": "EPSG:32736", "resolution_m": 100, "width": 175, "height": 216,
                "study_mask_cells": 23636,
            },
            "thermal_coverage_grid": {
                "crs": "EPSG:32736", "resolution_m": 30, "width": 580, "height": 718,
                "study_mask_cells": 262633,
            },
            "cell_level_join_permitted": False,
            "reason": "Different resolutions, origins/transforms and study-mask denominators. Only planning-area summaries are joined in this package.",
        },
        "source_support": {
            "worldpop_2024": coverage_stats(population_fractions),
            "worldcover_2021": coverage_stats(worldcover_fractions),
            **{f"sentinel2_ndvi_{date}": coverage_stats(values) for date, values in ndvi_coverage.items()},
        },
        "source_freshness": {
            "osm_area_summary_snapshot": osm_provenance.get("osm_base_timestamp"),
            "osm_feature_count": 198547,
            "osm_payload_sha256": osm_provenance.get("osm_geojson_sha256"),
            "refreshed_area_summary_artifact": {
                "workflow_run_id": 53187726390,
                "artifact_id": 18420947505,
                "artifact_name": "phase4-prompt9-osm-refresh",
                "artifact_sha256": "e12dbeaba2335d9b2b0f9674200563ce60d25ec9c7338785879118b0299506e3",
                "summary_json_sha256": "9f7b507f1a78821aeed8ee4211921c424cdf3605ee415c6132c138c851f1fc35"
            },
            "area_summary_matches_latest_archived_snapshot": True,
            "refresh_required_before_representing_osm_as_current": False,
            "interpretation": "The 1 January 2027 OSM source payload was revalidated and reaggregated into all 26 planning-area summaries. OSM completeness and positional quality remain unknown; the snapshot is current only to its recorded base timestamp."
        },
        "temporal_alignment": {
            "worldcover_reference_year": 2021,
            "worldpop_data_year": 2024,
            "sentinel2_acquisitions": {date: ndvi_payloads[date].get("provenance", {}).get("acquired_at") for date in NDVI_DATES},
            "osm_snapshot": osm_payload.get("provenance", {}).get("osm_base_timestamp"),
            "common_temporal_baseline": False,
            "interpretation": "Indicators are asynchronous source observations and must not be presented as a simultaneous city state or used as a validated trend.",
        },
        "thermal_evidence": {
            "grid_definition_frozen": True,
            "study_mask_cells": thermal.get("expected_study_area_cells"),
            "target_union_fraction": thermal.get("acceptance_rule", {}).get("target_fraction", 0.0099),
            "accepted_citywide_thermal_layer_present": False,
            "reason": "Prompt 5 thermal evidence gate remains held; no citywide thermal values are joined to these area summaries.",
        },
        "join_validation": {
            "all_sources_have_same_26_IDs": True,
            "duplicate_ids": 0,
            "missing_or_unexpected_ids": 0,
            "boundary_hashes_verified": True,
        },
        "interpretation_limits": [
            "The 26 planning areas are provisional World Bank-derived planning units, not the separate 23 NSO wards.",
            "WorldPop values are modelled estimates, not census observations; incomplete spatial support remains visible.",
            "WorldCover pixel coverage is not thematic accuracy; no local reference sample or confusion matrix exists.",
            "NDVI measures spectral greenness, not canopy, shade, cooling or personal exposure.",
            "OSM mapping completeness is unknown; mapped zero is not ground absence.",
            "Different raster resolutions and transforms are not cell-aligned by sharing a CRS.",
            "The 2021, 2024, 2025 and 2027 observations do not form a common temporal baseline.",
            "No composite heat-risk score, vulnerability ranking, intervention ranking or causal effect is calculated.",
        ],
        "areas": area_rows,
    }
    return summary


def write_outputs(summary: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "phase4_prompt9_spatial_cross_indicator_qa.json"
    csv_path = output_dir / "phase4_prompt9_planning_area_cross_indicator_qa.csv"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summary["areas"][0]))
        writer.writeheader()
        writer.writerows(summary["areas"])
    manifest = {
        "json_sha256": sha256(json_path),
        "csv_sha256": sha256(csv_path),
        "json_bytes": json_path.stat().st_size,
        "csv_bytes": csv_path.stat().st_size,
    }
    (output_dir / "phase4_prompt9_output_checksums.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/processed/phase4_prompt9")
    args = parser.parse_args()
    result = compile_spatial_cross_indicator_qa(args.data_root)
    write_outputs(result, args.output_dir)
    print(json.dumps({
        "status": result["status"],
        "planning_area_count": result["planning_area_count"],
        "worldpop": result["source_support"]["worldpop_2024"],
        "worldcover": result["source_support"]["worldcover_2021"],
        "ndvi": {key: value for key, value in result["source_support"].items() if key.startswith("sentinel2")},
        "outputs": str(args.output_dir),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
