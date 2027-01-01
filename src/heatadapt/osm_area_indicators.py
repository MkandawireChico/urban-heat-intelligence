"""Compile descriptive OpenStreetMap indicators by reviewed planning area.

Outputs are contextual mapping-density summaries. They are not population,
accessibility, service-quality, heat-exposure or intervention-priority estimates.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_wgs84_geojson_crs(crs: Any) -> bool:
    return crs is None or crs == {
        "type": "name",
        "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"},
    }


def _read_feature_collection(path: Path, label: str) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} is not readable GeoJSON: {error}") from error
    if not isinstance(document, dict) or document.get("type") != "FeatureCollection":
        raise ValueError(f"{label} must be a GeoJSON FeatureCollection")
    features = document.get("features")
    if not isinstance(features, list):
        raise ValueError(f"{label} must contain a features array")
    return document


def _validate_osm_provenance(osm_path: Path, sidecar_path: Path) -> dict[str, Any]:
    if not sidecar_path.is_file():
        raise FileNotFoundError(f"OSM metadata sidecar is missing: {sidecar_path}")
    metadata = json.loads(sidecar_path.read_text(encoding="utf-8"))
    if (
        not isinstance(metadata, dict)
        or metadata.get("record_type") != "openstreetmap_context_extract"
        or metadata.get("status")
        != "downloaded_spatially_clipped_pending_source_and_completeness_review"
    ):
        raise ValueError("OSM sidecar does not identify the expected unverified context extract")
    source = metadata.get("source")
    results = metadata.get("results")
    if not isinstance(source, dict) or not isinstance(results, dict):
        raise ValueError("OSM sidecar is missing source or result metadata")
    if source.get("licence") != "Open Database License (ODbL)":
        raise ValueError("OSM sidecar does not declare the expected ODbL licence")
    if source.get("attribution") != "© OpenStreetMap contributors":
        raise ValueError("OSM sidecar is missing required OSM attribution")
    if results.get("output_sha256") != _sha256(osm_path):
        raise ValueError("OSM GeoJSON checksum does not match its metadata sidecar")
    return metadata


def _validate_area_metadata(boundary_path: Path, metadata_path: Path) -> dict[str, Any]:
    if not metadata_path.is_file():
        raise FileNotFoundError(f"Planning-area metadata sidecar is missing: {metadata_path}")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise ValueError("Planning-area metadata sidecar must be a JSON object")
    if (
        metadata.get("record_type") != "provisional_planning_area_boundary_preparation"
        or metadata.get("status")
        != "provisional_for_pipeline_development_and_initial_city_wide_screening"
    ):
        raise ValueError(
            "Planning-area sidecar does not identify the expected provisional source geography"
        )
    processing = metadata.get("processing")
    if not isinstance(processing, dict):
        raise ValueError("Planning-area metadata must contain processing metadata")
    expected_hash = processing.get("output_sha256")
    if not isinstance(processing.get("feature_count"), int) or processing["feature_count"] <= 0:
        raise ValueError("Planning-area metadata must declare a positive feature count")
    if not isinstance(expected_hash, str) or expected_hash != _sha256(boundary_path):
        raise ValueError("Planning-area boundary checksum is missing or does not match its sidecar")
    return metadata


def _safe_ratio(numerator: float, denominator: float) -> float | None:
    if not math.isfinite(numerator) or not math.isfinite(denominator) or denominator <= 0:
        return None
    return numerator / denominator


def _osm_geodataframe(gpd: Any, document: dict[str, Any]) -> Any:
    from shapely.geometry import shape

    rows: list[dict[str, Any]] = []
    for index, feature in enumerate(document["features"]):
        if not isinstance(feature, dict):
            raise ValueError(f"OSM feature {index} must be a GeoJSON object")
        properties = feature.get("properties")
        geometry_document = feature.get("geometry")
        if not isinstance(properties, dict) or not isinstance(geometry_document, dict):
            raise ValueError(f"OSM feature {index} is missing properties or geometry")
        reference = properties.get("osm_reference")
        tags = properties.get("tags")
        if not isinstance(reference, str) or not reference:
            raise ValueError(f"OSM feature {index} has no stable OSM reference")
        if not isinstance(tags, dict):
            raise ValueError(f"OSM feature {index} tags must be a JSON object")
        geometry = shape(geometry_document)
        rows.append(
            {
                "osm_reference": reference,
                "tags": tags,
                "geometry": geometry,
            }
        )
    if not rows:
        return gpd.GeoDataFrame(
            {"osm_reference": [], "tags": []},
            geometry=gpd.GeoSeries([], crs="EPSG:4326"),
            crs="EPSG:4326",
        )
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def compile_osm_area_indicators(
    osm_geojson_path: str | Path,
    osm_metadata_path: str | Path,
    planning_areas_path: str | Path,
    planning_areas_metadata_path: str | Path,
    osm_study_boundary_path: str | Path,
    *,
    id_field: str,
) -> dict[str, Any]:
    """Summarise mapped buildings, roads and amenities by supplied polygon."""
    try:
        import geopandas as gpd  # type: ignore[import-untyped]
    except ImportError as error:
        raise RuntimeError(
            "Install the project geo extra to compile OSM area indicators"
        ) from error

    osm_file = Path(osm_geojson_path)
    osm_sidecar = Path(osm_metadata_path)
    areas_file = Path(planning_areas_path)
    areas_sidecar = Path(planning_areas_metadata_path)
    osm_boundary_file = Path(osm_study_boundary_path)
    for path in (osm_file, areas_file, osm_boundary_file):
        if not path.is_file():
            raise FileNotFoundError(path)

    osm_metadata = _validate_osm_provenance(osm_file, osm_sidecar)
    area_metadata = _validate_area_metadata(areas_file, areas_sidecar)
    if osm_metadata["source"].get("boundary_sha256") != _sha256(osm_boundary_file):
        raise ValueError("OSM study boundary checksum does not match the acquisition sidecar")
    osm_document = _read_feature_collection(osm_file, "OSM extract")
    area_document = _read_feature_collection(areas_file, "Planning-area boundary")
    if not _is_wgs84_geojson_crs(osm_document.get("crs")):
        raise ValueError("OSM GeoJSON must use WGS84 longitude/latitude coordinates")
    if not _is_wgs84_geojson_crs(area_document.get("crs")):
        raise ValueError("Planning-area GeoJSON must use WGS84 longitude/latitude coordinates")

    areas = gpd.read_file(areas_file)
    osm = _osm_geodataframe(gpd, osm_document)
    osm_boundary = gpd.read_file(osm_boundary_file)
    if areas.empty:
        raise ValueError("Planning-area boundary contains no features")
    if len(areas) != area_metadata["processing"]["feature_count"]:
        raise ValueError("Planning-area feature count does not match its metadata sidecar")
    if id_field not in areas.columns:
        raise ValueError(f"Planning-area identifier field is missing: {id_field}")
    if areas.crs is None or osm_boundary.crs is None:
        raise ValueError("Planning areas and OSM study boundary must declare a CRS")
    if osm_boundary.crs.to_epsg() != 4326 or len(osm_boundary) != 1:
        raise ValueError("OSM study boundary must be one dissolved EPSG:4326 feature")
    if (
        osm_boundary.geometry.isna().any()
        or osm_boundary.geometry.is_empty.any()
        or (~osm_boundary.geometry.is_valid).any()
    ):
        raise ValueError("OSM study boundary geometry must be valid and non-empty")
    if areas.crs.to_epsg() != 4326:
        raise ValueError("Planning areas must use EPSG:4326")
    if osm.crs is None or osm.crs.to_epsg() != 4326:
        raise ValueError("OSM features must use EPSG:4326")
    if areas[id_field].isna().any():
        raise ValueError("Planning-area identifiers must not be missing")
    identifiers = areas[id_field].astype(str)
    if identifiers.str.strip().eq("").any() or identifiers.duplicated().any():
        raise ValueError("Planning-area identifiers must be non-empty and unique")
    if (
        areas.geometry.isna().any()
        or areas.geometry.is_empty.any()
        or (~areas.geometry.is_valid).any()
    ):
        raise ValueError("Planning-area geometries must be valid and non-empty")
    if not areas.geometry.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        raise ValueError("Planning-area geometries must be Polygon or MultiPolygon")
    if osm.geometry.isna().any() or osm.geometry.is_empty.any() or (~osm.geometry.is_valid).any():
        raise ValueError("OSM geometries must be valid and non-empty")
    if "osm_reference" not in osm.columns or "tags" not in osm.columns:
        raise ValueError("OSM extract must contain osm_reference and tags properties")
    if osm["osm_reference"].isna().any() or osm["osm_reference"].duplicated().any():
        raise ValueError("OSM references must be present and unique")
    if not osm["tags"].map(lambda value: isinstance(value, dict)).all():
        raise ValueError("Every OSM feature must contain a tags object")

    from pyproj import Geod
    from shapely.ops import unary_union

    geod = Geod(ellps="WGS84")
    study_boundary_wgs84 = osm_boundary.geometry.iloc[0]
    area_projected = areas.to_crs("EPSG:32736")
    osm_projected = osm.to_crs("EPSG:32736")
    area_shapes = list(area_projected.geometry)
    for left_index, left in enumerate(area_shapes):
        for right in area_shapes[left_index + 1 :]:
            if left.intersection(right).area > 1.0:
                raise ValueError("Planning-area polygons overlap by more than one square metre")
    # Overlay before projection so shared geographic edges stay coincident.
    combined_areas = unary_union(list(areas.geometry))
    covered_geometry = combined_areas.intersection(study_boundary_wgs84)
    coverage_fraction = _safe_ratio(
        abs(geod.geometry_area_perimeter(covered_geometry)[0]),
        abs(geod.geometry_area_perimeter(study_boundary_wgs84)[0]),
    )
    osm_tags = list(osm_projected["tags"])
    osm_geometries = list(osm_projected.geometry)
    osm_geometries_wgs84 = list(osm.geometry)
    osm_refs = list(osm_projected["osm_reference"])
    records: list[dict[str, Any]] = []

    for position, (_, area_row) in enumerate(area_projected.iterrows()):
        polygon = area_row.geometry
        geographic_polygon = areas.geometry.iloc[position]
        area_km2 = float(polygon.area / 1_000_000)
        if not math.isfinite(area_km2) or area_km2 <= 0:
            raise ValueError(f"Planning area {identifiers.iloc[position]} has invalid area")
        outside_geometry = geographic_polygon.difference(study_boundary_wgs84)
        outside_area = abs(geod.geometry_area_perimeter(outside_geometry)[0])
        polygon_area = abs(geod.geometry_area_perimeter(geographic_polygon)[0])
        outside_fraction = _safe_ratio(outside_area, polygon_area)
        if outside_fraction is None or outside_fraction > 0.000001:
            raise ValueError(
                f"Planning area {identifiers.iloc[position]} extends beyond the OSM study boundary"
            )

        building_footprint_m2 = 0.0
        road_count = 0
        road_length_m = 0.0
        amenity_counts: dict[str, int] = {}
        healthcare_counts: dict[str, int] = {}
        landuse_area_by_type: dict[str, float] = {}
        natural_area_by_type: dict[str, float] = {}
        amenity_total = 0
        mapped_feature_refs: set[str] = set()
        building_refs: set[str] = set()
        road_refs: set[str] = set()
        amenity_refs: set[str] = set()
        healthcare_refs: set[str] = set()

        for reference, tags, geometry, geographic_geometry in zip(
            osm_refs, osm_tags, osm_geometries, osm_geometries_wgs84, strict=True
        ):
            if not geometry.intersects(polygon):
                continue
            mapped_feature_refs.add(str(reference))
            if tags.get("building") not in {None, "no", "false", "0"} and geometry.geom_type in {
                "Polygon",
                "MultiPolygon",
            }:
                clipped = geometry.intersection(polygon)
                if not clipped.is_empty and clipped.area > 0:
                    building_refs.add(str(reference))
                    building_footprint_m2 += float(clipped.area)
            if "highway" in tags and geometry.geom_type in {"LineString", "MultiLineString"}:
                clipped = geometry.intersection(polygon)
                if not clipped.is_empty and clipped.length > 0:
                    road_refs.add(str(reference))
                    road_length_m += float(clipped.length)
            if tags.get("landuse") and geometry.geom_type in {"Polygon", "MultiPolygon"}:
                clipped = geometry.intersection(polygon)
                if not clipped.is_empty and clipped.area > 0:
                    value = str(tags["landuse"])
                    landuse_area_by_type[value] = landuse_area_by_type.get(value, 0.0) + float(
                        clipped.area
                    )
            if tags.get("natural") and geometry.geom_type in {"Polygon", "MultiPolygon"}:
                clipped = geometry.intersection(polygon)
                if not clipped.is_empty and clipped.area > 0:
                    value = str(tags["natural"])
                    natural_area_by_type[value] = natural_area_by_type.get(value, 0.0) + float(
                        clipped.area
                    )
            if "amenity" in tags:
                representative = geographic_geometry.representative_point()
                if geographic_polygon.contains(representative):
                    value = str(tags["amenity"])
                    amenity_refs.add(str(reference))
                    amenity_counts[value] = amenity_counts.get(value, 0) + 1
                    if value in {
                        "hospital", "clinic", "doctors", "dentist", "pharmacy",
                        "health_centre", "nursing_home"
                    }:
                        healthcare_refs.add(str(reference))
                        healthcare_counts[value] = healthcare_counts.get(value, 0) + 1
            if tags.get("healthcare") and str(reference) not in healthcare_refs:
                representative = geographic_geometry.representative_point()
                if geographic_polygon.contains(representative):
                    healthcare_refs.add(str(reference))
                    value = str(tags["healthcare"])
                    healthcare_counts[value] = healthcare_counts.get(value, 0) + 1

        building_count = len(building_refs)
        road_count = len(road_refs)
        amenity_total = len(amenity_refs)
        building_coverage = _safe_ratio(building_footprint_m2, area_km2 * 1_000_000)
        records.append(
            {
                id_field: str(identifiers.iloc[position]),
                "record_status": "review_required",
                "planning_area_km2": area_km2,
                "mapped_osm_feature_count": len(mapped_feature_refs),
                "mapped_osm_feature_count_per_km2": _safe_ratio(len(mapped_feature_refs), area_km2),
                "mapped_building_count": building_count,
                "mapped_building_count_per_km2": _safe_ratio(building_count, area_km2),
                "mapped_building_footprint_m2": building_footprint_m2,
                "mapped_building_footprint_fraction": building_coverage,
                "mapped_building_footprint_percent": (
                    building_coverage * 100 if building_coverage is not None else None
                ),
                "building_footprint_overlap_flag": (
                    building_coverage is not None and building_coverage > 1.000001
                ),
                "mapped_road_way_count": road_count,
                "mapped_road_length_km": road_length_m / 1000,
                "mapped_road_length_km_per_km2": _safe_ratio(road_length_m / 1000, area_km2),
                "mapped_amenity_count": amenity_total,
                "mapped_amenity_count_per_km2": _safe_ratio(amenity_total, area_km2),
                "mapped_amenity_counts_by_type": dict(sorted(amenity_counts.items())),
                "mapped_healthcare_facility_count": len(healthcare_refs),
                "mapped_healthcare_facility_count_per_km2": _safe_ratio(
                    len(healthcare_refs), area_km2
                ),
                "mapped_healthcare_counts_by_type": dict(sorted(healthcare_counts.items())),
                "mapped_landuse_polygon_area_m2_by_type": dict(
                    sorted(landuse_area_by_type.items())
                ),
                "mapped_natural_polygon_area_m2_by_type": dict(
                    sorted(natural_area_by_type.items())
                ),
                "mapped_landuse_polygon_area_percent_by_type": {
                    key: value / (area_km2 * 10_000)
                    for key, value in sorted(landuse_area_by_type.items())
                },
                "mapped_natural_polygon_area_percent_by_type": {
                    key: value / (area_km2 * 10_000)
                    for key, value in sorted(natural_area_by_type.items())
                },
                "osm_completeness_status": "unknown_volunteered_geographic_information",
                "osm_source_status": osm_metadata["status"],
            }
        )

    return {
        "record_type": "planning_area_osm_context_indicators",
        "schema_version": "1.0",
        "geographic_unit": "planning_area",
        "area_id_field": id_field,
        "area_count": len(records),
        "planning_area_coverage_fraction": coverage_fraction,
        "planning_area_coverage_status": (
            "complete_within_osm_study_boundary"
            if coverage_fraction is not None and coverage_fraction >= 0.999999
            else "partial_or_gapped_within_osm_study_boundary"
        ),
        "overall_status": "review_required",
        "provenance": {
            "osm_geojson_sha256": _sha256(osm_file),
            "osm_metadata_sha256": _sha256(osm_sidecar),
            "planning_areas_sha256": _sha256(areas_file),
            "planning_areas_metadata_sha256": _sha256(areas_sidecar),
            "osm_study_boundary_sha256": _sha256(osm_boundary_file),
            "osm_base_timestamp": osm_metadata["source"].get("osm_base_timestamp"),
            "osm_attribution": "© OpenStreetMap contributors",
            "osm_licence": "Open Database License (ODbL)",
            "osm_retrieved_at_utc": osm_metadata.get("retrieved_at_utc"),
            "planning_area_source_status": area_metadata.get("status", "not_declared"),
        },
        "records": records,
        "method": {
            "area_measurement_crs": "EPSG:32736",
            "building_assignment": "intersecting building footprints clipped to each planning area",
            "road_measurement": "mapped highway line length intersected with each planning area",
            "amenity_assignment": (
                "feature representative point must be strictly inside planning area; "
                "boundary points are excluded"
            ),
            "healthcare_assignment": (
                "unique features with healthcare=* or selected healthcare amenity values; "
                "representative point must be strictly inside planning area"
            ),
            "landuse_natural_measurement": (
                "tagged polygon area clipped to planning area, grouped by OSM tag value; "
                "overlapping mapped polygons are not dissolved"
            ),
            "planning_area_coverage": (
                "geodesic area of the WGS84 planning-area union divided by "
                "the OSM study-boundary area"
            ),
            "density_denominator": "projected planning-area polygon area in square kilometres",
            "mapped_osm_feature_count": (
                "unique OSM objects intersecting the planning area, counted once "
                "even when an object carries multiple queried tags"
            ),
            "overlapping_boundary_features": (
                "building and road segments are clipped and may contribute to "
                "multiple adjacent areas"
            ),
        },
        "limitations": [
            (
                "OSM is volunteered geographic information; mapped coverage and "
                "completeness vary by place and feature type."
            ),
            (
                "Zero mapped features do not establish absence of a building, road "
                "or amenity on the ground."
            ),
            (
                "Building footprints describe mapped structures, not occupancy, "
                "floor area, population or building condition."
            ),
            (
                "Mapped road length describes mapped line geometry, not road quality, "
                "walkability, traffic or access."
            ),
            (
                "Amenity and healthcare counts describe mapped OSM features, not deduplicated "
                "facilities, service capacity, opening status, quality or travel-time accessibility."
            ),
            (
                "Land-use and natural polygon areas describe tagged OSM geometries, not "
                "vegetation canopy, tree shade, ecological condition or ground cover."
            ),
            (
                "Land-use and natural polygon area totals can overlap where source polygons "
                "overlap and must not be summed as mutually exclusive land cover."
            ),
            (
                "A single real-world place may be represented by multiple OSM nodes or ways; "
                "feature counts may therefore include duplicate representations."
            ),
            (
                "Features crossing planning-area boundaries can contribute clipped "
                "building area, mapped feature counts and road length to more than one area."
            ),
            (
                "Amenity points are assigned to one area by representative-point "
                "containment; features whose representative point falls exactly on "
                "a planning-area boundary are excluded from amenity counts."
            ),
            (
                "The source extract and planning-area boundaries require independent "
                "completeness and geographic review."
            ),
            (
                "These indicators do not measure land-surface temperature, air temperature, "
                "personal heat exposure, health risk or causal intervention effects."
            ),
            (
                "No ranking, priority score, equity conclusion or intervention "
                "recommendation is produced."
            ),
        ],
    }


def write_osm_area_indicators(
    report: dict[str, Any],
    json_output: str | Path,
    csv_output: str | Path,
    *,
    force: bool = False,
) -> None:
    json_path, csv_path = Path(json_output), Path(csv_output)
    if json_path.resolve() == csv_path.resolve():
        raise ValueError("JSON and CSV outputs must be different files")
    existing = [path for path in (json_path, csv_path) if path.exists()]
    if existing and not force:
        raise FileExistsError(f"Refusing to overwrite existing outputs: {existing}")
    if not report.get("records"):
        raise ValueError("Cannot write an OSM indicator report with no planning-area records")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_temp = json_path.with_name(f".{json_path.name}.tmp")
    csv_temp = csv_path.with_name(f".{csv_path.name}.tmp")
    try:
        json_temp.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        fields = list(report["records"][0].keys())
        with csv_temp.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for record in report["records"]:
                row = {}
                for key in fields:
                    value = record.get(key)
                    if isinstance(value, (dict, list)):
                        value = json.dumps(value, sort_keys=True)
                    if isinstance(value, str) and value.lstrip()[:1] in {"=", "+", "-", "@"}:
                        value = "'" + value
                    row[key] = value
                writer.writerow(row)
        json_temp.replace(json_path)
        csv_temp.replace(csv_path)
    finally:
        json_temp.unlink(missing_ok=True)
        csv_temp.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--osm-geojson", required=True, type=Path)
    parser.add_argument("--osm-metadata", required=True, type=Path)
    parser.add_argument("--planning-areas", required=True, type=Path)
    parser.add_argument("--planning-areas-metadata", required=True, type=Path)
    parser.add_argument("--osm-study-boundary", required=True, type=Path)
    parser.add_argument("--id-field", required=True)
    parser.add_argument("--json-output", required=True, type=Path)
    parser.add_argument("--csv-output", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = compile_osm_area_indicators(
            args.osm_geojson,
            args.osm_metadata,
            args.planning_areas,
            args.planning_areas_metadata,
            args.osm_study_boundary,
            id_field=args.id_field,
        )
        write_osm_area_indicators(report, args.json_output, args.csv_output, force=args.force)
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"OSM area indicator compilation failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "report": str(args.json_output),
                "csv": str(args.csv_output),
                "area_count": report["area_count"],
                "overall_status": report["overall_status"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
