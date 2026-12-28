"""Acquire a bounded OpenStreetMap context extract for Blantyre.

The Overpass result is clipped to the supplied provisional boundary before
publication. It is contextual volunteered geographic information, not an
authoritative inventory or a complete census of buildings and services.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DEFAULT_ENDPOINT = "https://overpass-api.de/api/interpreter"
USER_AGENT = "UrbanHeatIntelligence/1.0 (Blantyre research data acquisition)"
MAX_RESPONSE_BYTES = 100 * 1024 * 1024
BATCH_COLUMNS = 4
BATCH_ROWS = 4


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_boundary(path: Path) -> tuple[dict[str, Any], Any, tuple[float, float, float, float]]:
    try:
        from shapely.geometry import shape
    except ImportError as error:
        raise RuntimeError("Install the project geo extra to use OSM acquisition") from error

    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("type") != "FeatureCollection":
        raise ValueError("Boundary must be a GeoJSON FeatureCollection")
    features = document.get("features")
    if not isinstance(features, list) or len(features) != 1:
        raise ValueError("OSM acquisition requires one dissolved boundary feature")
    feature = features[0]
    geometry_doc = feature.get("geometry") if isinstance(feature, dict) else None
    if not isinstance(geometry_doc, dict) or geometry_doc.get("type") not in {
        "Polygon",
        "MultiPolygon",
    }:
        raise ValueError("Boundary feature must contain Polygon or MultiPolygon geometry")
    boundary = shape(geometry_doc)
    if boundary.is_empty or not boundary.is_valid:
        raise ValueError("Boundary geometry must be non-empty and valid")
    west, south, east, north = boundary.bounds
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Boundary bounds must be valid WGS84 longitude/latitude")
    return document, boundary, (south, west, north, east)


def _build_query(
    bounds: tuple[float, float, float, float],
    *,
    timeout_seconds: int,
) -> str:
    south, west, north, east = bounds
    bbox = ",".join(f"{value:.7f}" for value in (south, west, north, east))
    amenity_values = "hospital|clinic|doctors|health_centre|school|college|university"
    return (
        f"[out:json][timeout:{timeout_seconds}];\n"
        "(\n"
        f'  way["building"]({bbox});\n'
        f'  way["highway"]({bbox});\n'
        f'  way["amenity"~"^({amenity_values})$"]({bbox});\n'
        f'  node["amenity"~"^({amenity_values})$"]({bbox});\n'
        f'  way["healthcare"]({bbox});\n'
        f'  node["healthcare"]({bbox});\n'
        f'  way["leisure"~"^(park|garden|recreation_ground)$"]({bbox});\n'
        f'  way["landuse"~"^(grass|forest|meadow|reservoir|basin)$"]({bbox});\n'
        f'  way["natural"~"^(wood|grassland|meadow|water|wetland)$"]({bbox});\n'
        f'  way["waterway"~"^(river|stream|canal)$"]({bbox});\n'
        ");\n"
        "out geom;"
    )


def _build_batch_queries(
    bounds: tuple[float, float, float, float],
    *,
    timeout_seconds: int,
) -> list[str]:
    south, west, north, east = bounds
    latitude_step = (north - south) / BATCH_ROWS
    longitude_step = (east - west) / BATCH_COLUMNS
    queries: list[str] = []
    for row in range(BATCH_ROWS):
        batch_south = south + row * latitude_step
        batch_north = south + (row + 1) * latitude_step
        for column in range(BATCH_COLUMNS):
            batch_west = west + column * longitude_step
            batch_east = west + (column + 1) * longitude_step
            queries.append(
                _build_query(
                    (batch_south, batch_west, batch_north, batch_east),
                    timeout_seconds=timeout_seconds,
                )
            )
    return queries


def _request_overpass(
    endpoint: str,
    query: str,
    *,
    timeout_seconds: int,
) -> dict[str, Any]:
    request = Request(
        endpoint,
        data=urlencode({"data": query}).encode("utf-8"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    with urlopen(request, timeout=timeout_seconds + 30) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Overpass response exceeded the 100 MiB safety limit")
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        raise ValueError("Overpass response does not contain an elements array")
    return payload


def _valid_coordinate(longitude: Any, latitude: Any) -> bool:
    return (
        isinstance(longitude, (int, float))
        and not isinstance(longitude, bool)
        and isinstance(latitude, (int, float))
        and not isinstance(latitude, bool)
        and math.isfinite(longitude)
        and math.isfinite(latitude)
        and -180 <= longitude <= 180
        and -90 <= latitude <= 90
    )


def _element_geometry(element: dict[str, Any]) -> dict[str, Any] | None:
    from shapely.geometry import LineString, Point, Polygon, mapping

    element_type = element.get("type")
    if element_type == "node":
        lon, lat = element.get("lon"), element.get("lat")
        if not _valid_coordinate(lon, lat):
            return None
        assert isinstance(lon, (int, float)) and not isinstance(lon, bool)
        assert isinstance(lat, (int, float)) and not isinstance(lat, bool)
        geometry = mapping(Point(float(lon), float(lat)))
        return {str(key): value for key, value in geometry.items()}

    coordinates = element.get("geometry")
    if element_type != "way" or not isinstance(coordinates, list) or len(coordinates) < 2:
        return None
    points: list[tuple[float, float]] = []
    for coordinate in coordinates:
        if not isinstance(coordinate, dict):
            return None
        lon, lat = coordinate.get("lon"), coordinate.get("lat")
        if not _valid_coordinate(lon, lat):
            return None
        assert isinstance(lon, (int, float)) and not isinstance(lon, bool)
        assert isinstance(lat, (int, float)) and not isinstance(lat, bool)
        points.append((float(lon), float(lat)))

    tags = element.get("tags")
    tags = tags if isinstance(tags, dict) else {}
    closed = len(points) >= 4 and points[0] == points[-1]
    is_area = closed and any(key in tags for key in ("building", "landuse", "natural", "amenity"))
    geometry = Polygon(points) if is_area else LineString(points)
    if geometry.is_empty or not geometry.is_valid:
        return None
    mapped = mapping(geometry)
    return {str(key): value for key, value in mapped.items()}


def _normalise_elements(
    elements: list[Any],
    boundary: Any,
) -> tuple[list[dict[str, Any]], Counter[str], int]:
    from shapely.geometry import mapping, shape

    features: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    skipped = 0
    seen: set[str] = set()
    for element in elements:
        if not isinstance(element, dict):
            skipped += 1
            continue
        element_type = element.get("type")
        element_id = element.get("id")
        tags = element.get("tags")
        if (
            element_type not in {"node", "way"}
            or not isinstance(element_id, int)
            or not isinstance(tags, dict)
        ):
            skipped += 1
            continue
        osm_id = f"{element_type}/{element_id}"
        if osm_id in seen:
            continue
        seen.add(osm_id)
        geometry_doc = _element_geometry(element)
        if geometry_doc is None:
            skipped += 1
            continue
        geometry = shape(geometry_doc)
        if geometry.is_empty or not geometry.is_valid or not geometry.intersects(boundary):
            continue
        clipped = geometry.intersection(boundary)
        if clipped.is_empty:
            continue
        categories = [
            key
            for key in (
                "building",
                "highway",
                "amenity",
                "healthcare",
                "leisure",
                "landuse",
                "natural",
                "waterway",
            )
            if key in tags
        ]
        if not categories:
            continue
        properties = {
            "osm_type": element_type,
            "osm_id": element_id,
            "osm_reference": osm_id,
            "categories": categories,
            "tags": {str(key): str(value) for key, value in tags.items()},
            "source": "OpenStreetMap contributors",
            "boundary_relation": "clipped_to_provisional_study_boundary",
        }
        features.append(
            {
                "type": "Feature",
                "id": osm_id,
                "properties": properties,
                "geometry": mapping(clipped),
            }
        )
        for category in categories:
            counts[category] += 1
    return features, counts, skipped


def acquire_osm_context(
    boundary_path: str | Path,
    output_path: str | Path,
    *,
    endpoint: str = DEFAULT_ENDPOINT,
    timeout_seconds: int = 120,
    force: bool = False,
) -> dict[str, Any]:
    """Fetch OSM buildings, roads, amenities and land-cover context, clipped locally."""
    boundary_file = Path(boundary_path)
    output = Path(output_path)
    metadata_path = output.with_suffix(output.suffix + ".json")
    if not boundary_file.is_file():
        raise FileNotFoundError(boundary_file)
    if output.exists() or metadata_path.exists():
        if not force:
            raise FileExistsError(
                f"Output or metadata already exists for {output}. Pass --force to replace it."
            )
    if not endpoint.startswith("https://"):
        raise ValueError("Overpass endpoint must use HTTPS")
    if timeout_seconds < 30 or timeout_seconds > 300:
        raise ValueError("timeout_seconds must be between 30 and 300")

    sidecar_path = boundary_file.with_suffix(boundary_file.suffix + ".json")
    if not sidecar_path.is_file():
        raise FileNotFoundError(f"Boundary metadata sidecar is missing: {sidecar_path}")
    _, boundary, bounds = _load_boundary(boundary_file)
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    if (
        not isinstance(sidecar, dict)
        or sidecar.get("status")
        != "provisional_for_pipeline_development_and_initial_city_wide_screening"
    ):
        raise ValueError("Boundary sidecar does not declare the expected provisional status")
    source = sidecar.get("source")
    processing = sidecar.get("processing")
    if (
        not isinstance(source, dict)
        or source.get("layer") != "MWI_BlantyreCity"
        or source.get("feature_count") != 26
    ):
        raise ValueError("Boundary sidecar does not match the inspected 26-polygon source")
    if (
        not isinstance(processing, dict)
        or processing.get("output_crs") != "EPSG:4326"
        or processing.get("feature_count") != 1
    ):
        raise ValueError("Boundary sidecar must declare one dissolved EPSG:4326 feature")
    boundary_hash = _sha256(boundary_file)
    if processing.get("output_sha256") != boundary_hash:
        raise ValueError("Boundary GeoJSON checksum does not match its metadata sidecar")
    queries = _build_batch_queries(bounds, timeout_seconds=timeout_seconds)
    batch_elements: list[dict[str, Any]] = []
    batch_results: list[dict[str, Any]] = []
    osm_timestamps: list[str] = []
    output.parent.mkdir(parents=True, exist_ok=True)
    batch_temporaries: list[Path] = []
    try:
        for batch_index, query in enumerate(queries, start=1):
            response = _request_overpass(
                endpoint,
                query,
                timeout_seconds=timeout_seconds,
            )
            if not isinstance(response.get("elements"), list):
                raise ValueError(f"Overpass batch {batch_index} does not contain an elements array")
            batch_temporary = output.parent / (
                f".{output.name}.osm_batch_{batch_index:02d}.tmp.json"
            )
            batch_temporaries.append(batch_temporary)
            batch_temporary.write_text(
                json.dumps(response, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            validated = json.loads(batch_temporary.read_text(encoding="utf-8"))
            if not isinstance(validated, dict) or not isinstance(validated.get("elements"), list):
                raise ValueError(f"Overpass batch {batch_index} failed temporary JSON validation")
            elements = validated["elements"]
            batch_elements.extend(elements)
            osm_base = validated.get("osm3s")
            osm_timestamp = (
                osm_base.get("timestamp_osm_base") if isinstance(osm_base, dict) else None
            )
            if isinstance(osm_timestamp, str):
                osm_timestamps.append(osm_timestamp)
            batch_results.append(
                {
                    "batch": batch_index,
                    "elements_received": len(elements),
                    "temporary_sha256": _sha256(batch_temporary),
                }
            )
    except Exception:
        for batch_temporary in batch_temporaries:
            batch_temporary.unlink(missing_ok=True)
        raise
    for batch_temporary in batch_temporaries:
        batch_temporary.unlink(missing_ok=True)
    features, category_counts, skipped = _normalise_elements(
        batch_elements,
        boundary,
    )
    osm_timestamp = osm_timestamps[0] if osm_timestamps else None
    collection = {
        "type": "FeatureCollection",
        "name": "Blantyre OpenStreetMap contextual extract",
        "features": features,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    metadata_temporary = metadata_path.with_suffix(metadata_path.suffix + ".tmp")
    try:
        temporary.write_text(
            json.dumps(collection, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        output_hash = _sha256(temporary)
        metadata = {
            "record_type": "openstreetmap_context_extract",
            "status": "downloaded_spatially_clipped_pending_source_and_completeness_review",
            "retrieved_at_utc": datetime.now(UTC).isoformat(),
            "source": {
                "name": "OpenStreetMap contributors",
                "attribution": "© OpenStreetMap contributors",
                "licence": "Open Database License (ODbL)",
                "endpoint": endpoint,
                "osm_base_timestamp": osm_timestamp,
                "query_categories": [
                    "building",
                    "highway",
                    "amenity",
                    "healthcare",
                    "leisure",
                    "landuse",
                    "natural",
                    "waterway",
                ],
                "boundary_file": boundary_file.name,
                "boundary_sha256": boundary_hash,
                "boundary_status": "provisional_not_authoritative",
                "bbox_south_west_north_east": list(bounds),
                "query_bbox_padding_degrees": 0.0,
                "acquisition_method": "16 spatial batches",
                "batch_count": len(queries),
            },
            "results": {
                "elements_received": len(batch_elements),
                "features_written": len(features),
                "malformed_or_unsupported_elements_skipped": skipped,
                "category_feature_counts": dict(sorted(category_counts.items())),
                "batches": batch_results,
                "output_sha256": output_hash,
            },
            "limitations": [
                (
                    "OpenStreetMap is volunteered geographic information, not an authoritative "
                    "asset register."
                ),
                (
                    "Coverage, positional accuracy, completeness and update frequency vary by "
                    "location and feature type."
                ),
                (
                    "The Overpass bounding-box query is clipped locally to the provisional "
                    "study boundary."
                ),
                (
                    "Only tagged nodes and ways are included; relations and relation-only "
                    "geometries are not queried."
                ),
                (
                    "The query uses the exact study-boundary bounding box before exact local "
                    "clipping; long ways without vertices in that box might still be absent."
                ),
                (
                    "Category counts overlap when a feature carries more than one queried "
                    "tag category."
                ),
                (
                    "Absence of a mapped building, road, amenity or land-use feature does not "
                    "establish absence on the ground."
                ),
                (
                    "Building footprints and road geometry do not measure population, heat "
                    "exposure or service quality."
                ),
                (
                    "The study boundary is provisional and is not an authoritative current "
                    "city boundary."
                ),
                (
                    "Review ODbL attribution and share-alike obligations before redistributing "
                    "derived databases."
                ),
            ],
        }
        metadata_temporary.write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary.replace(output)
        metadata_temporary.replace(metadata_path)
    finally:
        temporary.unlink(missing_ok=True)
        metadata_temporary.unlink(missing_ok=True)
    return metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/raw/blantyre_osm_context.geojson"),
    )
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--timeout-seconds", type=int, default=120)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = acquire_osm_context(
            args.boundary,
            args.output,
            endpoint=args.endpoint,
            timeout_seconds=args.timeout_seconds,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"OpenStreetMap context acquisition failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "output": str(args.output),
                "features_written": result["results"]["features_written"],
                "category_feature_counts": result["results"]["category_feature_counts"],
                "osm_base_timestamp": result["source"]["osm_base_timestamp"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
