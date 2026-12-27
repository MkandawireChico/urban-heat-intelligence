"""Review district-wide residential points against the provisional Blantyre city outline.

The review preserves the original district-wide dataset and writes a derived
classification. A point inside the provisional outline is not thereby an
official city settlement, census unit, or validated ward observation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

EXPECTED_BOUNDARY_STATUS = "provisional_for_pipeline_development_and_initial_city_wide_screening"
EXPECTED_SOURCE_STATUS = "source_downloaded_structurally_validated_pending_geographic_review"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return payload


def review_residential_geography(
    source_dir: str | Path,
    boundary_path: str | Path,
    boundary_metadata_path: str | Path,
    output_dir: str | Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Classify source points using a hash-verified provisional boundary."""
    from shapely.geometry import Point, shape
    from shapely.ops import unary_union

    source_root = Path(source_dir)
    source_manifest_path = (
        source_root / "blantyre_residential_locations_zenodo_15487740.manifest.json"
    )
    boundary = Path(boundary_path)
    boundary_metadata_file = Path(boundary_metadata_path)
    output_root = Path(output_dir)

    if not source_manifest_path.is_file():
        raise FileNotFoundError("Residential acquisition manifest is missing")
    if not boundary.is_file() or not boundary_metadata_file.is_file():
        raise FileNotFoundError("Boundary GeoJSON and its metadata sidecar are required")

    source_manifest = _read_json(source_manifest_path)
    source_metadata = source_manifest.get("source")
    if not isinstance(source_metadata, dict):
        raise ValueError("Residential source manifest has no valid source metadata")
    source_files = source_manifest.get("files")
    if not isinstance(source_files, dict):
        raise ValueError("Residential source manifest has no valid files inventory")
    source_file_metadata = source_files.get(".geojson")
    if (
        not isinstance(source_file_metadata, dict)
        or not isinstance(source_file_metadata.get("filename"), str)
        or Path(source_file_metadata["filename"]).name != source_file_metadata["filename"]
        or chr(92) in source_file_metadata["filename"]
    ):
        raise ValueError("Residential source manifest does not identify a safe GeoJSON filename")
    source_path = source_root / source_file_metadata["filename"]
    if not source_path.is_file():
        raise FileNotFoundError(f"Residential GeoJSON is missing: {source_path}")
    if source_path.parent != source_root:
        raise ValueError("Residential source filename must not contain a directory path")
    boundary_metadata = _read_json(boundary_metadata_file)
    if source_manifest.get("status") != EXPECTED_SOURCE_STATUS:
        raise ValueError(
            "Residential source manifest is not structurally validated for geographic review"
        )
    source_validation = source_manifest.get("validation")
    source_geojson_validation = (
        source_validation.get("geojson") if isinstance(source_validation, dict) else None
    )
    if (
        not isinstance(source_geojson_validation, dict)
        or source_geojson_validation.get("coordinate_reference_system")
        != "EPSG:4326 (as described by the publication)"
    ):
        raise ValueError("Residential source manifest does not declare the expected WGS84 CRS")
    if source_file_metadata.get("sha256") != _sha256(source_path):
        raise ValueError(
            "Residential source GeoJSON checksum does not match its acquisition manifest"
        )
    if boundary_metadata.get("status") != EXPECTED_BOUNDARY_STATUS:
        raise ValueError(
            "Boundary metadata does not identify the expected provisional boundary status"
        )
    boundary_source = boundary_metadata.get("source")
    if not isinstance(boundary_source, dict):
        raise ValueError("Boundary metadata has no valid source details")
    if (
        boundary_source.get("layer") != "MWI_BlantyreCity"
        or boundary_source.get("feature_count") != 26
    ):
        raise ValueError(
            "Boundary metadata does not match the inspected 26-polygon World Bank layer"
        )
    processing = boundary_metadata.get("processing")
    if (
        not isinstance(processing, dict)
        or processing.get("output_crs") != "EPSG:4326"
        or processing.get("feature_count") != 1
    ):
        raise ValueError("Boundary metadata must declare one dissolved EPSG:4326 output feature")
    if processing.get("output_sha256") != _sha256(boundary):
        raise ValueError("Boundary GeoJSON checksum does not match its metadata sidecar")

    source_document = _read_json(source_path)
    boundary_document = _read_json(boundary)
    if (
        source_document.get("type") != "FeatureCollection"
        or boundary_document.get("type") != "FeatureCollection"
    ):
        raise ValueError("Source and boundary files must be GeoJSON FeatureCollections")
    source_features = source_document.get("features")
    boundary_features = boundary_document.get("features")
    if not isinstance(source_features, list) or not source_features:
        raise ValueError("Residential source contains no features")
    if not isinstance(boundary_features, list) or len(boundary_features) != 1:
        raise ValueError("Boundary must contain exactly one dissolved feature")

    boundary_geometries = []
    for index, feature in enumerate(boundary_features):
        geometry = feature.get("geometry") if isinstance(feature, dict) else None
        if not isinstance(geometry, dict):
            raise ValueError(f"Boundary feature {index} has no geometry")
        candidate = shape(geometry)
        if (
            candidate.geom_type not in {"Polygon", "MultiPolygon"}
            or candidate.is_empty
            or not candidate.is_valid
        ):
            raise ValueError(f"Boundary feature {index} is not a valid polygon geometry")
        boundary_geometries.append(candidate)
    city_geometry = unary_union(boundary_geometries)
    if city_geometry.is_empty or not city_geometry.is_valid:
        raise ValueError("Dissolved boundary is empty or invalid")

    classified_features: list[dict[str, Any]] = []
    city_features: list[dict[str, Any]] = []
    inside_count = 0
    outside_count = 0
    for index, feature in enumerate(source_features):
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError(f"Residential feature {index} is not a GeoJSON Feature")
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") != "Point":
            raise ValueError(f"Residential feature {index} is not a Point")
        coordinates = geometry.get("coordinates")
        if not isinstance(coordinates, list) or len(coordinates) < 2:
            raise ValueError(f"Residential feature {index} has invalid coordinates")
        longitude, latitude = coordinates[:2]
        if (
            isinstance(longitude, bool)
            or isinstance(latitude, bool)
            or not isinstance(longitude, (int, float))
            or not isinstance(latitude, (int, float))
        ):
            raise ValueError(f"Residential feature {index} has non-numeric coordinates")
        point = Point(longitude, latitude)
        if (
            point.is_empty
            or not point.is_valid
            or not (-180 <= longitude <= 180 and -90 <= latitude <= 90)
        ):
            raise ValueError(f"Residential feature {index} has invalid WGS84 coordinates")

        relation = (
            "inside_provisional_city_outline"
            if city_geometry.covers(point)
            else "outside_provisional_city_outline"
        )
        properties = feature.get("properties")
        if not isinstance(properties, dict):
            properties = {}
        derived = {
            **feature,
            "properties": {
                **properties,
                "uhi_boundary_relation": relation,
                "uhi_boundary_source": "World Bank 2018 Blantyre extent, dissolved",
                "uhi_boundary_status": "provisional_not_authoritative",
            },
        }
        classified_features.append(derived)
        if relation == "inside_provisional_city_outline":
            inside_count += 1
            city_features.append(derived)
        else:
            outside_count += 1

    output_root.mkdir(parents=True, exist_ok=True)
    classified_path = output_root / "blantyre_residential_locations_boundary_review.geojson"
    city_only_path = output_root / "blantyre_residential_locations_inside_provisional_city.geojson"
    report_path = output_root / "blantyre_residential_locations_boundary_review.json"
    outputs = [classified_path, city_only_path, report_path]
    existing = [path for path in outputs if path.exists()]
    if existing and not force:
        raise FileExistsError(f"Geographic review outputs already exist: {existing}")

    classified_document = {**source_document, "features": classified_features}
    city_document = {**source_document, "features": city_features}
    city_document.pop("bbox", None)
    temporary_outputs: list[tuple[Path, Path]] = []
    try:
        for target, document in (
            (classified_path, classified_document),
            (city_only_path, city_document),
        ):
            temporary = target.with_suffix(target.suffix + ".tmp")
            temporary.write_text(
                json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            temporary_outputs.append((temporary, target))
        report: dict[str, Any] = {
            "record_type": "residential_locations_provisional_boundary_review",
            "reviewed_at_utc": datetime.now(UTC).isoformat(),
            "source": {
                "doi": source_metadata.get("doi"),
                "source_geojson_sha256": _sha256(source_path),
                "source_feature_count": len(source_features),
                "geographic_scope": "Blantyre District, not Blantyre City only",
            },
            "boundary": {
                "source_dataset": boundary_source.get("dataset"),
                "source_archive_sha256": boundary_source.get("archive_sha256"),
                "boundary_geojson_sha256": _sha256(boundary),
                "status": "provisional_not_authoritative",
                "source_polygon_count": boundary_source.get("feature_count"),
                "dissolved_area_km2": processing.get("area_km2_equal_area_epsg6933"),
            },
            "classification": {
                "method": (
                    "Point-in-polygon using polygon covers; boundary-edge points count as inside"
                ),
                "crs": "EPSG:4326",
                "source_point_count": len(source_features),
                "inside_provisional_city_outline": inside_count,
                "outside_provisional_city_outline": outside_count,
                "reconciled_total": inside_count + outside_count,
            },
            "outputs": {
                "all_points": classified_path.name,
                "inside_points": city_only_path.name,
            },
            "interpretation_limits": [
                (
                    "The boundary is a dissolved 2018 World Bank extent and is provisional, "
                    "not a confirmed current legal or planning boundary."
                ),
                (
                    "Inside/outside classification is a spatial comparison, not confirmation "
                    "of official city settlement status."
                ),
                (
                    "The source points are landmarks within residential areas, not settlement "
                    "polygons, population counts or heat observations."
                ),
                (
                    "The source dataset is not a complete settlement census; do not infer "
                    "absence of settlements from missing points."
                ),
                (
                    "No ward assignment, population allocation, heat-risk classification "
                    "or policy ranking is performed."
                ),
                "The original district-wide source files are not modified.",
            ],
            "status": "geographic_review_completed_using_provisional_boundary",
        }
        classified_temporary = next(
            temp for temp, target in temporary_outputs if target == classified_path
        )
        city_temporary = next(
            temp for temp, target in temporary_outputs if target == city_only_path
        )
        report["outputs"]["all_points_sha256"] = _sha256(classified_temporary)
        report["outputs"]["inside_points_sha256"] = _sha256(city_temporary)
        temporary_report = report_path.with_suffix(report_path.suffix + ".tmp")
        temporary_report.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary_outputs.append((temporary_report, report_path))
        for temporary, target in temporary_outputs:
            temporary.replace(target)
    finally:
        for temporary, _target in temporary_outputs:
            temporary.unlink(missing_ok=True)

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-dir", type=Path, default=Path("data/raw/blantyre_residential_locations")
    )
    parser.add_argument(
        "--boundary",
        type=Path,
        default=Path("data/processed/blantyre_city_2018_provisional.geojson"),
    )
    parser.add_argument(
        "--boundary-metadata",
        type=Path,
        default=Path("data/processed/blantyre_city_2018_provisional.geojson.json"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed/residential_locations_boundary_review"),
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = review_residential_geography(
            args.source_dir,
            args.boundary,
            args.boundary_metadata,
            args.output_dir,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Residential geographic review failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "status": report["status"],
                "classification": report["classification"],
                "report": str(
                    args.output_dir / "blantyre_residential_locations_boundary_review.json"
                ),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
