"""Build and review a reproducible Blantyre planning-area indicator profile."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

from heatadapt.indicator_profile import (
    compile_indicator_profile,
    write_indicator_profile,
)
from heatadapt.indicator_review import assess_indicator_reviews

EXPECTED_AREA_COUNT = 26
BOUNDARY_VERSION = "blantyre-wards-2018-provisional-v1"
GEOGRAPHY = "Blantyre 26 provisional planning areas"
REVIEW_DATE = "2026-12-26"
REVIEWER = "Urban Heat Intelligence registry review"

CRITERIA = (
    "source_authority",
    "construct_validity",
    "geographic_allocation",
    "temporal_relevance",
    "denominator_integrity",
    "privacy_and_ethics",
    "uncertainty_and_missingness",
    "representativeness",
    "transferability",
    "decision_relevance",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _finite(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _write_source_csv(
    output_dir: Path,
    indicator_id: str,
    rows: list[dict[str, Any]],
) -> Path:
    path = output_dir / f"{indicator_id}.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=["ID_", "value", "status", "coverage"],
        )
        writer.writeheader()
        writer.writerows(rows)
    return path


def _indicator(
    *,
    indicator_id: str,
    domain: str,
    name: str,
    construct: str,
    unit: str,
    higher_value_means: str,
    source_id: str,
    source_version: str,
    source_file: str,
    source_sha256: str,
    reference_period: str,
    spatial_method: str,
    spatial_resolution: str,
    aggregation_method: str,
    temporal_granularity: str,
    numerator: str | None = None,
    denominator: str | None = None,
    limitations: list[str] | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "indicator_id": indicator_id,
        "domain": domain,
        "name": name,
        "construct_id": construct,
        "unit": unit,
        "higher_value_means": higher_value_means,
        "source_id": source_id,
        "source_version": source_version,
        "source_file": source_file,
        "source_sha256": source_sha256,
        "id_field": "ID_",
        "value_field": "value",
        "status_field": "status",
        "coverage_field": "coverage",
        "reference_period": reference_period,
        "spatial_method": spatial_method,
        "spatial_resolution": spatial_resolution,
        "aggregation_method": aggregation_method,
        "temporal_granularity": temporal_granularity,
        "boundary_version": BOUNDARY_VERSION,
        "limitations": limitations or [],
    }
    if numerator is not None:
        item["numerator_definition"] = numerator
    if denominator is not None:
        item["denominator_definition"] = denominator
    return item


def generate_registry_sources(
    integrated_csv: str | Path,
    output_dir: str | Path,
    *,
    force: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Generate one per-indicator source CSV and register indicator definitions."""
    integrated = Path(integrated_csv)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    if not force and any(destination.glob("*.csv")):
        raise FileExistsError(
            f"Refusing to overwrite existing registry source CSVs in {destination}"
        )
    if not integrated.is_file():
        raise FileNotFoundError(integrated)
    with integrated.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
    if not reader.fieldnames or "ID_" not in reader.fieldnames:
        raise ValueError("Integrated CSV is missing ID_")
    ids = [str(row["ID_"]).strip() for row in rows]
    if len(ids) != EXPECTED_AREA_COUNT:
        raise ValueError(f"Expected {EXPECTED_AREA_COUNT} planning areas, found {len(ids)}")
    if any(not area_id for area_id in ids):
        raise ValueError("Integrated CSV contains a missing planning-area ID")
    if len(ids) != len(set(ids)):
        raise ValueError("Integrated CSV contains duplicate planning-area IDs")

    for row in rows:
        for key, value in row.items():
            if key == "ID_" or value is None or value.strip() == "":
                continue
            try:
                number = float(value)
            except ValueError:
                continue
            if not math.isfinite(number):
                raise ValueError(
                    f"Integrated CSV contains nonfinite value for {row['ID_']} field {key}"
                )

    definitions: dict[str, dict[str, Any]] = {}

    def add_indicator(
        indicator_id: str,
        field: str,
        *,
        domain: str,
        name: str,
        construct: str,
        unit: str,
        higher_value_means: str,
        source_id: str,
        source_version: str,
        reference_period: str,
        spatial_method: str,
        spatial_resolution: str,
        aggregation_method: str,
        temporal_granularity: str,
        coverage_field: str | None = None,
        fixed_status: str | None = None,
        numerator: str | None = None,
        denominator: str | None = None,
        limitations: list[str] | None = None,
    ) -> None:
        source_rows: list[dict[str, Any]] = []
        for row in rows:
            value = _finite(row.get(field))
            status = (
                fixed_status
                or ("observed" if value is not None else "missing")
            )
            coverage = (
                _finite(row.get(coverage_field))
                if coverage_field
                else None
            )
            if status == "observed" and value is None:
                status = "missing"
            source_rows.append({
                "ID_": row["ID_"],
                "value": "" if value is None else str(value),
                "status": status,
                "coverage": "" if coverage is None else str(coverage),
            })
        source_path = _write_source_csv(destination, indicator_id, source_rows)
        definitions[indicator_id] = {
            "domain": domain,
            "name": name,
            "construct": construct,
            "unit": unit,
            "higher_value_means": higher_value_means,
            "source_id": source_id,
            "source_version": source_version,
            "source_file": f"sources/{source_path.name}",
            "source_sha256": _sha256(source_path),
            "reference_period": reference_period,
            "spatial_method": spatial_method,
            "spatial_resolution": spatial_resolution,
            "aggregation_method": aggregation_method,
            "temporal_granularity": temporal_granularity,
            "numerator": numerator,
            "denominator": denominator,
            "limitations": limitations or [],
        }

    pop_limitations = [
        "WorldPop values are modelled estimates, not census counts.",
        "Valid-pixel coverage varies by planning area.",
        "Missing pixels are excluded from estimates.",
        "Areas below 95% valid-pixel coverage require sensitivity review.",
    ]
    add_indicator(
        "worldpop_population_estimate",
        "worldpop_population_estimate_people",
        domain="population_exposure",
        name="WorldPop 2024 population estimate",
        construct="worldpop_population_estimate",
        unit="people",
        higher_value_means="higher",
        source_id="worldpop-global-demographic-data",
        source_version="R2025A v1 2024 constrained",
        reference_period="2024",
        spatial_method="100 m people-per-cell sum for cell centres inside each planning area",
        spatial_resolution="100 m",
        aggregation_method="sum of valid people-per-cell values",
        temporal_granularity="2024 modelled estimate",
        coverage_field="worldpop_valid_fraction",
        fixed_status="observed",
        numerator="sum of valid WorldPop people-per-cell values",
        denominator="planning-area population surface support",
        limitations=pop_limitations,
    )
    add_indicator(
        "worldpop_population_density",
        "worldpop_population_density_people_per_km2",
        domain="population_exposure",
        name="WorldPop 2024 population density",
        construct="worldpop_population_density",
        unit="people_per_km2",
        higher_value_means="higher",
        source_id="worldpop-global-demographic-data",
        source_version="R2025A v1 2024 constrained",
        reference_period="2024",
        spatial_method="population estimate divided by validated planning-area polygon area",
        spatial_resolution="100 m population surface; planning-area polygon denominator",
        aggregation_method="population estimate divided by planning-area km2",
        temporal_granularity="2024 modelled estimate",
        coverage_field="worldpop_valid_fraction",
        fixed_status="observed",
        numerator="sum of valid WorldPop people-per-cell values",
        denominator="EPSG:32736 planning-area area in km2",
        limitations=pop_limitations,
    )

    ndvi_limitations = [
        "This is a separate single-scene Sentinel-2 observation.",
        "NDVI is spectral greenness, not canopy cover, shade, cooling or personal heat exposure.",
        "November 2025 is unsuitable for citywide temporal comparison.",
        "Do not claim vegetation change without seasonal and atmospheric analysis.",
    ]
    add_indicator(
        "ndvi_sep_mean",
        "ndvi_sep_mean",
        domain="heat_hazard",
        name="September 2025 mean NDVI",
        construct="sentinel2_single_scene_mean_ndvi",
        unit="NDVI",
        higher_value_means="not_interpretable",
        source_id="sentinel-2",
        source_version="Sentinel-2 L2A",
        reference_period="2025-09-04",
        spatial_method="mean of valid NDVI pixels within each planning-area polygon",
        spatial_resolution="10 m",
        aggregation_method="area pixel-centre mean",
        temporal_granularity="single scene",
        coverage_field="ndvi_sep_valid_pixel_fraction",
        fixed_status="observed",
        numerator="sum of valid NDVI pixel values",
        denominator="valid NDVI pixel count",
        limitations=ndvi_limitations,
    )
    add_indicator(
        "ndvi_oct_mean",
        "ndvi_oct_mean",
        domain="heat_hazard",
        name="October 2025 mean NDVI",
        construct="sentinel2_single_scene_mean_ndvi",
        unit="NDVI",
        higher_value_means="not_interpretable",
        source_id="sentinel-2",
        source_version="Sentinel-2 L2A",
        reference_period="2025-10-16",
        spatial_method="mean of valid NDVI pixels within each planning-area polygon",
        spatial_resolution="10 m",
        aggregation_method="area pixel-centre mean",
        temporal_granularity="single scene",
        coverage_field="ndvi_oct_valid_pixel_fraction",
        fixed_status="observed",
        numerator="sum of valid NDVI pixel values",
        denominator="valid NDVI pixel count",
        limitations=ndvi_limitations,
    )

    worldcover_limitations = [
        "ESA WorldCover 2021 v200 is modelled land cover.",
        "Local classification accuracy has not been independently validated.",
        "Absence of a mapped class is not evidence of absence on the ground.",
        "Fractions use valid classified pixels.",
    ]
    worldcover_specs = (
        (
            "worldcover_tree_cover_fraction",
            "worldcover_class_10_fraction",
            "tree_cover",
            "adaptive_capacity",
        ),
        (
            "worldcover_shrubland_fraction",
            "worldcover_class_20_fraction",
            "shrubland",
            "heat_hazard",
        ),
        (
            "worldcover_grassland_fraction",
            "worldcover_class_30_fraction",
            "grassland",
            "adaptive_capacity",
        ),
        (
            "worldcover_cropland_fraction",
            "worldcover_class_40_fraction",
            "cropland",
            "adaptive_capacity",
        ),
        (
            "worldcover_built_up_fraction",
            "worldcover_class_50_fraction",
            "built_up",
            "heat_hazard",
        ),
        (
            "worldcover_bare_sparse_fraction",
            "worldcover_class_60_fraction",
            "bare_or_sparse_vegetation",
            "heat_hazard",
        ),
        (
            "worldcover_water_fraction",
            "worldcover_class_80_fraction",
            "permanent_water_bodies",
            "adaptive_capacity",
        ),
    )
    for indicator_id, field, class_name, domain in worldcover_specs:
        add_indicator(
            indicator_id,
            field,
            domain=domain,
            name=f"ESA WorldCover 2021 {class_name} fraction",
            construct=f"worldcover_{class_name}_fraction",
            unit="fraction",
            higher_value_means="not_interpretable",
            source_id="esa-worldcover",
            source_version="2021 v200",
            reference_period="2021",
            spatial_method="valid-classified-pixel fraction within each planning area",
            spatial_resolution="10 m",
            aggregation_method="class pixel area divided by valid classified pixel area",
            temporal_granularity="2021 reference year",
            coverage_field="worldcover_valid_pixel_fraction",
            fixed_status="observed",
            numerator=f"valid WorldCover class {class_name} pixel area",
            denominator="valid classified WorldCover pixel area",
            limitations=worldcover_limitations,
        )

    osm_limitations = [
        "OpenStreetMap is volunteered geographic information.",
        "Source completeness and local positional accuracy remain unverified.",
        (
            "Mapped feature counts do not establish real-world infrastructure "
            "completeness or service capacity."
        ),
        "Building counts do not establish occupancy or building condition.",
        "Planning areas are provisional and are not confirmed census wards.",
    ]
    osm_specs = (
        (
            "osm_building_footprint_fraction",
            "osm_mapped_building_footprint_fraction",
            "heat_hazard",
            "fraction",
            "Mapped OSM building-footprint fraction",
            "osm_mapped_building_footprint_fraction",
        ),
        (
            "osm_road_length_density",
            "osm_mapped_road_length_km_per_km2",
            "access",
            "km_per_km2",
            "Mapped OSM road-length density",
            "osm_mapped_road_length_density",
        ),
        (
            "osm_building_density",
            "osm_mapped_building_count_per_km2",
            "heat_hazard",
            "buildings_per_km2",
            "Mapped OSM building density",
            "osm_mapped_building_density",
        ),
        (
            "osm_amenity_density",
            "osm_mapped_amenity_count_per_km2",
            "access",
            "amenities_per_km2",
            "Mapped OSM amenity density",
            "osm_mapped_amenity_density",
        ),
    )
    for indicator_id, field, domain, unit, name, construct in osm_specs:
        add_indicator(
            indicator_id,
            field,
            domain=domain,
            name=name,
            construct=construct,
            unit=unit,
            higher_value_means="not_interpretable",
            source_id="openstreetmap",
            source_version="2026-12-26 spatial extract",
            reference_period="2026-12-26",
            spatial_method="planning-area clipping and projected-density calculation",
            spatial_resolution="tagged OSM vector features",
            aggregation_method=(
                "clipped mapped feature area or length divided by planning-area area"
                if "footprint" in indicator_id
                else "mapped feature count or length divided by planning-area area"
            ),
            temporal_granularity="OSM extract snapshot",
            fixed_status="observed",
            coverage_field=None,
            numerator=(
                "clipped mapped building-footprint area"
                if indicator_id == "osm_building_footprint_fraction"
                else None
            ),
            denominator=(
                "planning-area area"
                if indicator_id == "osm_building_footprint_fraction"
                else "planning-area area in km2"
            ),
            limitations=osm_limitations,
        )

    indicators = [
        _indicator(
            indicator_id=indicator_id,
            domain=definition["domain"],
            name=definition["name"],
            construct=definition["construct"],
            unit=definition["unit"],
            higher_value_means=definition["higher_value_means"],
            source_id=definition["source_id"],
            source_version=definition["source_version"],
            source_file=definition["source_file"],
            source_sha256=definition["source_sha256"],
            reference_period=definition["reference_period"],
            spatial_method=definition["spatial_method"],
            spatial_resolution=definition["spatial_resolution"],
            aggregation_method=definition["aggregation_method"],
            temporal_granularity=definition["temporal_granularity"],
            numerator=definition["numerator"],
            denominator=definition["denominator"],
            limitations=definition["limitations"],
        )
        for indicator_id, definition in sorted(definitions.items())
    ]
    return indicators, definitions


def build_registry_manifest(
    *,
    indicators: list[dict[str, Any]],
    boundary_path: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    """Write a versioned indicator-profile manifest beside registry source CSVs."""
    boundary = Path(boundary_path)
    manifest_path = Path(output_path)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": "1.0",
        "geography": GEOGRAPHY,
        "boundary_version": BOUNDARY_VERSION,
        "boundary_sha256": _sha256(boundary),
        "indicators": indicators,
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def _review_criteria(
    source_id: str,
    indicator_id: str,
    coverage_field: str | None = None,
) -> dict[str, dict[str, str | None]]:
    evidence = f"integrated-dataset provenance and indicator source: {indicator_id}"
    all_criteria: dict[str, dict[str, str | None]] = {
        "source_authority": {
            "verdict": "pass",
            "evidence_reference": evidence,
            "notes": f"{source_id} identity and source metadata are documented.",
        },
        "construct_validity": {
            "verdict": "concern",
            "evidence_reference": None,
            "notes": (
                "The registered measure is descriptive and does not by itself "
                "establish a vulnerability or heat-risk construct."
            ),
        },
        "geographic_allocation": {
            "verdict": "pass",
            "evidence_reference": evidence,
            "notes": (
                "The value uses the provisional 26-area Blantyre planning geography "
                "and an exact ID_ join."
            ),
        },
        "temporal_relevance": {
            "verdict": "concern",
            "evidence_reference": None,
            "notes": (
                "Source reference periods differ across the registry; direct "
                "cross-source inference requires temporal review."
            ),
        },
        "denominator_integrity": {
            "verdict": "pass",
            "evidence_reference": evidence,
            "notes": (
                "Numeric units and denominators are explicit where a derived "
                "indicator is registered."
            ),
        },
        "privacy_and_ethics": {
            "verdict": "pass",
            "evidence_reference": evidence,
            "notes": "Only aggregated planning-area values are disclosed.",
        },
        "uncertainty_and_missingness": {
            "verdict": "concern",
            "evidence_reference": coverage_field,
            "notes": (
                "Coverage and missingness are preserved, but source coverage or "
                "completeness may remain below the evidence threshold."
            ),
        },
        "representativeness": {
            "verdict": "not_assessed",
            "evidence_reference": None,
            "notes": "Local representativeness has not been independently assessed.",
        },
        "transferability": {
            "verdict": "concern",
            "evidence_reference": None,
            "notes": "Cross-context transferability has not been established.",
        },
        "decision_relevance": {
            "verdict": "concern",
            "evidence_reference": None,
            "notes": (
                "The indicator is suitable only for exploratory screening until "
                "construct validity and evidence review are complete."
            ),
        },
    }
    return all_criteria


def build_review_manifest(
    profile_path: str | Path,
    output_path: str | Path,
    indicators: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a conservative review manifest for every registered indicator."""
    profile = Path(profile_path)
    profile_sha256 = _sha256(profile)
    reviews: list[dict[str, Any]] = []
    for indicator in indicators:
        source_id = indicator["source_id"]
        coverage_field = indicator.get("coverage_field")
        reviews.append({
            "indicator_id": indicator["indicator_id"],
            "reviewer": REVIEWER,
            "review_date": REVIEW_DATE,
            "rationale": (
                "Conservative screening review; no scientific approval or "
                "composite vulnerability claim is made."
            ),
            "criteria": _review_criteria(
                source_id,
                indicator["indicator_id"],
                coverage_field,
            ),
        })
    manifest = {
        "schema_version": "1.0",
        "profile_sha256": profile_sha256,
        "reviews": reviews,
    }
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def run_registry_pipeline(
    *,
    integrated_csv: str | Path,
    boundary_path: str | Path,
    output_dir: str | Path,
    force: bool = False,
) -> dict[str, Any]:
    """Generate sources, compile the profile, review it, and write a report."""
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    profile_json = destination / "indicator_profile.json"
    profile_csv = destination / "indicator_profile.csv"
    manifest_path = destination / "indicator_manifest.json"
    review_path = destination / "indicator_review_manifest.json"
    review_report_path = destination / "indicator_review_report.json"
    execution_path = destination / "registry_execution_report.json"
    existing = [
        path
        for path in (
            profile_json,
            profile_csv,
            manifest_path,
            review_path,
            review_report_path,
            execution_path,
        )
        if path.exists()
    ]
    if existing and not force:
        raise FileExistsError(f"Refusing to overwrite existing registry outputs: {existing}")

    indicators, definitions = generate_registry_sources(
        integrated_csv,
        destination / "sources",
        force=force,
    )
    build_registry_manifest(
        indicators=indicators,
        boundary_path=boundary_path,
        output_path=manifest_path,
    )
    profile = compile_indicator_profile(
        manifest_path,
        boundary_path,
        id_field="ID_",
    )
    write_indicator_profile(
        profile,
        profile_json,
        profile_csv,
        force=force,
    )
    build_review_manifest(profile_json, review_path, indicators)
    review = assess_indicator_reviews(profile_json, review_path)
    review_report_path.write_text(
        json.dumps(review, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    report = {
        "record_type": "blantyre_integrated_indicator_registry_execution",
        "status": "complete",
        "indicator_count": len(indicators),
        "profile": {
            "json": str(profile_json),
            "csv": str(profile_csv),
            "sha256": _sha256(profile_json),
        },
        "manifest": {
            "json": str(manifest_path),
            "sha256": _sha256(manifest_path),
        },
        "review": {
            "manifest": str(review_path),
            "report": str(review_report_path),
            "overall_status": review["status"],
            "summary": review["summary"],
        },
        "source_checksums": {
            indicator["indicator_id"]: indicator["source_sha256"]
            for indicator in indicators
        },
        "integrated_dataset_sha256": _sha256(Path(integrated_csv)),
        "boundary_sha256": _sha256(Path(boundary_path)),
    }
    execution_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--integrated-csv",
        default="data/processed/blantyre_26_area_integrated_dataset.csv",
    )
    parser.add_argument(
        "--boundary",
        default="data/boundaries/processed/blantyre_wards_2018.geojson",
    )
    parser.add_argument(
        "--output-dir",
        default="data/processed/indicators",
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = run_registry_pipeline(
            integrated_csv=args.integrated_csv,
            boundary_path=args.boundary,
            output_dir=args.output_dir,
            force=args.force,
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Indicator registry failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
