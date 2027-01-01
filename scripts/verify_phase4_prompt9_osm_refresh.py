#!/usr/bin/env python3
"""Verify the archived 1 January 2027 OSM snapshot against its sidecar and frozen boundary."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from shapely.geometry import shape


EXPECTED_TIMESTAMP = "2027-01-01T05:41:48Z"
EXPECTED_FEATURES = 198547
EXPECTED_BOUNDARY_SHA256 = "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"
ATTRIBUTION = "© OpenStreetMap contributors"
LICENCE = "Open Database License (ODbL)"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def verify(osm_path: Path, metadata_path: Path, boundary_path: Path) -> dict[str, Any]:
    for path in (osm_path, metadata_path, boundary_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    metadata = read_json(metadata_path)
    source = metadata.get("source")
    results = metadata.get("results")
    if not isinstance(source, dict) or not isinstance(results, dict):
        raise ValueError("OSM sidecar must contain source and results objects")
    timestamp = source.get("osm_base_timestamp")
    if timestamp != EXPECTED_TIMESTAMP:
        raise ValueError(f"Unexpected OSM base timestamp: {timestamp!r}")
    retrieved_at = metadata.get("retrieved_at_utc")
    if not isinstance(retrieved_at, str):
        raise ValueError("OSM retrieval timestamp is missing")
    datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
    if source.get("licence") != LICENCE or source.get("attribution") != ATTRIBUTION:
        raise ValueError("OSM ODbL licence or attribution is missing")
    if source.get("boundary_status") != "provisional_not_authoritative":
        raise ValueError("OSM source does not retain provisional-boundary status")

    boundary_hash = sha256(boundary_path)
    if boundary_hash != EXPECTED_BOUNDARY_SHA256 or source.get("boundary_sha256") != boundary_hash:
        raise ValueError("OSM source boundary lineage differs from the frozen boundary")
    payload_hash = sha256(osm_path)
    if results.get("output_sha256") != payload_hash:
        raise ValueError("OSM payload checksum does not match its sidecar")

    document = read_json(osm_path)
    if document.get("type") != "FeatureCollection" or not isinstance(document.get("features"), list):
        raise ValueError("OSM payload is not a GeoJSON FeatureCollection")
    features = document["features"]
    if len(features) != EXPECTED_FEATURES or results.get("features_written") != EXPECTED_FEATURES:
        raise ValueError(f"Expected {EXPECTED_FEATURES} OSM features, got {len(features)}")

    boundary_doc = read_json(boundary_path)
    if boundary_doc.get("type") != "FeatureCollection" or len(boundary_doc.get("features", [])) != 1:
        raise ValueError("Expected one dissolved study-boundary feature")
    boundary = shape(boundary_doc["features"][0]["geometry"])
    if boundary.is_empty or not boundary.is_valid:
        raise ValueError("Study boundary is invalid or empty")

    seen: set[str] = set()
    geometry_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    for index, feature in enumerate(features):
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError(f"Malformed OSM feature at index {index}")
        props = feature.get("properties")
        geometry_doc = feature.get("geometry")
        if not isinstance(props, dict) or not isinstance(geometry_doc, dict):
            raise ValueError(f"OSM feature {index} lacks properties or geometry")
        osm_type, osm_id = props.get("osm_type"), props.get("osm_id")
        reference = props.get("osm_reference")
        if osm_type not in {"node", "way"} or not isinstance(osm_id, int):
            raise ValueError(f"Invalid OSM identity at feature {index}")
        expected_ref = f"{osm_type}/{osm_id}"
        if reference != expected_ref or feature.get("id") != expected_ref or reference in seen:
            raise ValueError(f"Invalid or duplicate OSM reference at feature {index}")
        seen.add(reference)
        tags = props.get("tags")
        if not isinstance(tags, dict) or not tags:
            raise ValueError(f"Missing OSM tags at feature {index}")
        categories = props.get("categories", [])
        if not isinstance(categories, list):
            raise ValueError(f"Invalid category list at feature {index}")
        category_counts.update(str(item) for item in categories)
        geometry = shape(geometry_doc)
        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"Invalid or empty OSM geometry at feature {index}")
        if not boundary.buffer(1e-9).covers(geometry):
            raise ValueError(f"OSM feature lies outside the study boundary: {reference}")
        geometry_counts[geometry.geom_type] += 1

    expected_categories = results.get("category_feature_counts")
    if isinstance(expected_categories, dict) and dict(sorted(category_counts.items())) != dict(sorted(expected_categories.items())):
        raise ValueError("OSM category counts differ from the sidecar")

    return {
        "record_type": "phase4_prompt9_osm_snapshot_verification",
        "status": "passed",
        "source": {
            "provider": "OpenStreetMap contributors",
            "osm_base_timestamp": timestamp,
            "retrieved_at_utc": retrieved_at,
            "licence": LICENCE,
            "attribution": ATTRIBUTION,
            "feature_count": len(features),
            "payload_sha256": payload_hash,
            "metadata_sha256": sha256(metadata_path),
            "acquisition_method": source.get("acquisition_method"),
            "batch_count": source.get("batch_count"),
        },
        "boundary": {
            "sha256": boundary_hash,
            "status": "provisional_not_authoritative",
            "geometry_valid": True,
        },
        "geometry_qa": {
            "unique_osm_references": len(seen),
            "invalid_identity_count": 0,
            "empty_geometry_count": 0,
            "invalid_geometry_count": 0,
            "outside_boundary_count": 0,
            "geometry_type_counts": dict(sorted(geometry_counts.items())),
            "category_feature_counts": dict(sorted(category_counts.items())),
        },
        "limitations": [
            "Focused tagged OSM node/way extract, not a complete OSM database.",
            "Relations and relation-only multipolygons are omitted.",
            "OSM is volunteered geographic information; completeness and positional quality are unknown.",
            "The study boundary is provisional and is not an authoritative current city or legal ward boundary.",
            "Mapped counts do not establish service quality, accessibility, heat exposure, health risk or intervention suitability.",
            "Retain ODbL attribution and review share-alike obligations before redistribution.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--osm", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--boundary", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = verify(args.osm, args.metadata, args.boundary)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], **report["source"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
