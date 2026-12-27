"""Acquire and structurally validate the published Blantyre residential-location dataset.

Downloads the CSV and GeoJSON from the Zenodo record API, verifies publisher
checksums and byte sizes, and writes a provenance manifest. It does not claim
that district-wide points fall inside Blantyre City or represent every settlement.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

RECORD_ID = "15487740"
RECORD_API = f"https://zenodo.org/api/records/{RECORD_ID}"
DOI = "10.5281/zenodo.15487740"
USER_AGENT = "UrbanHeatIntelligence/1.0 (public research data acquisition)"


def _request_json(url: str, timeout: float) -> dict[str, Any]:
    request = Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Zenodo record response must be a JSON object")
    return payload


def _download_verified(
    file_record: dict[str, Any], destination: Path, timeout: float
) -> dict[str, Any]:
    key = file_record.get("key")
    expected_size = file_record.get("size")
    checksum = file_record.get("checksum")
    links = file_record.get("links")
    url = links.get("self") if isinstance(links, dict) else None
    if (
        not isinstance(key, str)
        or Path(key).name != key
        or "/" in key
        or chr(92) in key
        or not isinstance(url, str)
    ):
        raise ValueError("Zenodo file metadata contains an unsafe filename or missing download URL")
    parsed_url = urlsplit(url)
    if parsed_url.scheme != "https" or parsed_url.hostname != "zenodo.org":
        raise ValueError("Zenodo file download URL must use HTTPS on zenodo.org")
    if not isinstance(expected_size, int) or expected_size <= 0:
        raise ValueError(f"Zenodo returned an invalid file size for {key}")
    if not isinstance(checksum, str) or ":" not in checksum:
        raise ValueError(f"Zenodo returned no recognised checksum for {key}")
    algorithm, expected_digest = checksum.split(":", 1)
    if algorithm not in {"md5", "sha256"} or not re.fullmatch(
        r"[0-9a-fA-F]{32}" if algorithm == "md5" else r"[0-9a-fA-F]{64}", expected_digest
    ):
        raise ValueError(f"Zenodo returned an unsupported checksum for {key}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.new(algorithm)
    sha256 = hashlib.sha256()
    byte_count = 0
    temporary_path: str | None = None
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=timeout) as response:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=destination.parent, prefix=f".{key}.", delete=False
            ) as temporary:
                temporary_path = temporary.name
                while chunk := response.read(1024 * 1024):
                    byte_count += len(chunk)
                    if byte_count > expected_size:
                        raise ValueError(f"Downloaded {key} exceeds the publisher-declared size")
                    digest.update(chunk)
                    sha256.update(chunk)
                    temporary.write(chunk)
                temporary.flush()
                os.fsync(temporary.fileno())
        if byte_count != expected_size:
            raise ValueError(
                f"Downloaded {key} has {byte_count} bytes; Zenodo declares {expected_size}"
            )
        if digest.hexdigest().lower() != expected_digest.lower():
            raise ValueError(f"Publisher checksum mismatch for {key}")
        os.replace(temporary_path, destination)
        temporary_path = None
    finally:
        if temporary_path is not None:
            Path(temporary_path).unlink(missing_ok=True)

    return {
        "filename": key,
        "bytes": byte_count,
        "publisher_checksum": checksum,
        "sha256": sha256.hexdigest(),
        "download_url": url,
    }


def _validate_geojson(path: Path) -> dict[str, Any]:
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("type") != "FeatureCollection":
        raise ValueError("Residential GeoJSON must be a FeatureCollection")
    features = document.get("features")
    if not isinstance(features, list) or not features:
        raise ValueError("Residential GeoJSON contains no features")

    coordinate_pairs: set[tuple[float, float]] = set()
    invalid = 0
    geometry_types: dict[str, int] = {}
    for index, feature in enumerate(features):
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError(f"Feature {index} is not a GeoJSON Feature")
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") != "Point":
            raise ValueError(f"Feature {index} does not contain a Point geometry")
        coordinates = geometry.get("coordinates")
        if not isinstance(coordinates, list) or len(coordinates) < 2:
            raise ValueError(f"Feature {index} has invalid point coordinates")
        longitude, latitude = coordinates[:2]
        if (
            isinstance(longitude, bool)
            or isinstance(latitude, bool)
            or not isinstance(longitude, (int, float))
            or not isinstance(latitude, (int, float))
            or not math.isfinite(longitude)
            or not math.isfinite(latitude)
            or not -180 <= longitude <= 180
            or not -90 <= latitude <= 90
        ):
            raise ValueError(f"Feature {index} has coordinates outside valid WGS84 ranges")
        pair = (float(longitude), float(latitude))
        if pair in coordinate_pairs:
            invalid += 1
        coordinate_pairs.add(pair)
        geometry_types["Point"] = geometry_types.get("Point", 0) + 1

    return {
        "feature_count": len(features),
        "geometry_types": geometry_types,
        "unique_coordinate_count": len(coordinate_pairs),
        "duplicate_coordinate_count": invalid,
        "coordinate_reference_system": "EPSG:4326 (as described by the publication)",
        "structural_status": "passed",
    }


def _validate_csv(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames
        if not headers or len(set(headers)) != len(headers):
            raise ValueError("Residential CSV has missing or duplicate column names")
        row_count = sum(1 for _ in reader)
    if row_count == 0:
        raise ValueError("Residential CSV contains no data rows")
    return {"row_count": row_count, "columns": headers, "structural_status": "passed"}


def acquire_dataset(
    output_dir: Path, *, timeout: float = 60.0, force: bool = False
) -> dict[str, Any]:
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite number")
    metadata = _request_json(RECORD_API, timeout)
    metadata_doi = metadata.get("doi")
    if metadata_doi != DOI:
        raise ValueError(f"Zenodo record DOI mismatch: expected {DOI}, received {metadata_doi!r}")
    file_records = metadata.get("files")
    if not isinstance(file_records, list):
        raise ValueError("Zenodo record does not expose a files list")
    selected: dict[str, dict[str, Any]] = {}
    for item in file_records:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            continue
        suffix = Path(item["key"]).suffix.lower()
        if suffix in {".csv", ".geojson"}:
            if suffix in selected:
                raise ValueError(
                    f"Zenodo record has multiple candidate {suffix} files; manual selection is required"
                )
            selected[suffix] = item
    if set(selected) != {".csv", ".geojson"}:
        raise ValueError("Zenodo record must contain exactly one CSV and one GeoJSON source file")

    output_dir.mkdir(parents=True, exist_ok=True)
    targets = {suffix: output_dir / selected[suffix]["key"] for suffix in selected}
    manifest_path = output_dir / "blantyre_residential_locations_zenodo_15487740.manifest.json"
    existing = [path for path in [*targets.values(), manifest_path] if path.exists()]
    if existing and not force:
        raise FileExistsError(f"Refusing to overwrite existing source files: {existing}")

    downloaded: dict[str, Any] = {}
    for suffix in (".csv", ".geojson"):
        downloaded[suffix] = _download_verified(selected[suffix], targets[suffix], timeout)

    geojson_report = _validate_geojson(targets[".geojson"])
    csv_report = _validate_csv(targets[".csv"])
    if geojson_report["feature_count"] != csv_report["row_count"]:
        raise ValueError("CSV row count does not match GeoJSON feature count")

    manifest = {
        "record_type": "blantyre_residential_locations_source_acquisition",
        "source": {
            "publisher": "Zenodo",
            "record_id": RECORD_ID,
            "doi": DOI,
            "record_url": f"https://zenodo.org/records/{RECORD_ID}",
            "publication": "Updated fine-scale location data for Blantyre district collected using a low-cost approach",
            "licence": "CC BY 4.0",
            "collection_period": "2023-07",
            "geographic_scope": "Blantyre District, not Blantyre City only",
        },
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "files": downloaded,
        "validation": {"geojson": geojson_report, "csv": csv_report},
        "interpretation_limits": [
            "The dataset represents 764 geolocated residential areas from a larger set of 1,285 identified locations; it is not a complete settlement census.",
            "Coordinates identify a landmark within a residential area, not a settlement polygon or population centroid.",
            "District-wide coverage includes urban and rural locations; city-only use requires a separately reviewed city boundary and spatial filtering.",
            "The published coordinate reference system is WGS84; this script checks coordinate ranges but does not independently verify positional accuracy.",
            "The publisher reports GPS precision below five metres and validation with Blantyre District Health Office; this is source-reported validation, not a new field verification.",
            "Residential locations are not population counts, heat observations or measures of household vulnerability.",
        ],
        "status": "source_downloaded_structurally_validated_pending_geographic_review",
    }
    temporary_manifest = manifest_path.with_suffix(manifest_path.suffix + ".tmp")
    temporary_manifest.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary_manifest.replace(manifest_path)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("data/raw/blantyre_residential_locations")
    )
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = acquire_dataset(args.output_dir, timeout=args.timeout, force=args.force)
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"Residential-location acquisition failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "status": result["status"],
                "files": {key: value["filename"] for key, value in result["files"].items()},
                "feature_count": result["validation"]["geojson"]["feature_count"],
                "manifest": str(
                    args.output_dir / "blantyre_residential_locations_zenodo_15487740.manifest.json"
                ),
            },
            indent=2,
        )
    )
    return 0
