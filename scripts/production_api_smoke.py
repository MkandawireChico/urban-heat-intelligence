"""Read-only smoke checks for the deployed Urban Heat Intelligence API."""

from __future__ import annotations

import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = os.getenv(
    "HEATADAPT_API_BASE_URL",
    "https://urban-heat-intelligence-api.onrender.com",
).rstrip("/")
TIMEOUT_SECONDS = 30
ATTEMPTS = 8

JSON_ENDPOINTS = (
    "/health",
    "/api/v1/project",
    "/api/v1/datasets",
    "/api/v1/source-provenance",
    "/api/v1/data-readiness",
    "/api/v1/boundary",
    "/api/v1/integrated-dataset",
    "/api/v1/indicator-catalogue",
    "/api/v1/indicator-review",
    "/api/v1/indicator-readiness",
    "/api/v1/worldcover-indicators",
    "/api/v1/vegetation-indicators",
    "/api/v1/osm-area-indicators",
)
CSV_ENDPOINTS = (
    "/api/v1/integrated-dataset.csv",
    "/api/v1/worldcover-indicators.csv",
    "/api/v1/vegetation-indicators.csv",
    "/api/v1/osm-area-indicators.csv",
)


def request(path: str) -> tuple[int, bytes]:
    req = Request(
        f"{BASE_URL}{path}",
        headers={"Accept": "application/json,text/csv", "User-Agent": "uhi-production-smoke/1.0"},
    )
    try:
        with urlopen(req, timeout=TIMEOUT_SECONDS) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()
    except (TimeoutError, URLError, OSError) as error:
        raise RuntimeError(f"{path}: {error}") from error


def fetch_with_retry(path: str, allowed: set[int]) -> tuple[int, bytes]:
    last_error = "No response"
    for attempt in range(ATTEMPTS):
        try:
            status, body = request(path)
            if status in allowed:
                return status, body
            last_error = f"HTTP {status}: {body[:240].decode('utf-8', 'replace')}"
        except RuntimeError as error:
            last_error = str(error)
        if attempt + 1 < ATTEMPTS:
            time.sleep(min(5 + attempt * 3, 20))
    raise RuntimeError(f"{path} failed after {ATTEMPTS} attempts: {last_error}")


def read_json(path: str, allowed: set[int] | None = None) -> tuple[int, object]:
    status, body = fetch_with_retry(path, allowed or {200})
    if status == 503 and path == "/api/v1/analytical-screening":
        return status, None
    try:
        return status, json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"{path} returned invalid JSON: {error}") from error


def main() -> int:
    print(f"Smoke-testing {BASE_URL}")
    payloads: dict[str, object] = {}
    for path in JSON_ENDPOINTS:
        status, payload = read_json(path)
        payloads[path] = payload
        print(f"PASS HTTP {status} {path}")

    if os.getenv("HEATADAPT_REQUIRE_RELEASE_LABELS") == "1":
        readiness = payloads["/api/v1/data-readiness"]
        if not isinstance(readiness, dict) or not isinstance(readiness.get("items"), list):
            raise RuntimeError("Data readiness response is not a valid item catalogue.")
        items = {item["dataset_id"]: item for item in readiness["items"]}
        landsat = items["landsat-collection-2-level-2"]
        if landsat["readiness_label"] != "Assessed · held" or "0.1378%" not in landsat["note"]:
            raise RuntimeError("Landsat coverage hold is not visible in the release API.")
        for dataset_id in (
            "sentinel-2-level-2a",
            "worldpop-population",
            "openstreetmap-malawi",
            "esa-worldcover-2021",
        ):
            if items[dataset_id]["readiness_label"] != "Downloaded · review required":
                raise RuntimeError(f"{dataset_id} is not labelled review-required.")
        print("PASS evidence-specific readiness labels and Landsat publication hold")

    screening_status, screening = read_json("/api/v1/analytical-screening", {200, 503})
    print(f"PASS HTTP {screening_status} /api/v1/analytical-screening (held or published)")

    integrated = payloads["/api/v1/integrated-dataset"]
    if not isinstance(integrated, dict):
        raise RuntimeError("Integrated dataset is not a JSON object.")
    if (
        integrated.get("record_type") != "blantyre_planning_area_integrated_dataset"
        or integrated.get("area_id_field") != "ID_"
        or integrated.get("area_count") != 26
        or not isinstance(integrated.get("records"), list)
        or len(integrated["records"]) != 26
    ):
        raise RuntimeError("Integrated dataset failed its 26-area publication contract.")
    print("PASS integrated dataset: 26 planning areas")

    boundary = payloads["/api/v1/boundary"]
    if not isinstance(boundary, dict) or boundary.get("status") != "available":
        raise RuntimeError("Blantyre boundary is not available.")
    geometry = boundary.get("geojson")
    if not isinstance(geometry, dict) or geometry.get("type") != "FeatureCollection":
        raise RuntimeError("Blantyre boundary is not a GeoJSON FeatureCollection.")
    if len(geometry.get("features", [])) < 1:
        raise RuntimeError("Blantyre boundary contains no features.")
    print(f"PASS boundary geometry: {len(geometry['features'])} features")

    expected_records = {
        "/api/v1/worldcover-indicators": "esa_worldcover_planning_area_summary",
        "/api/v1/vegetation-indicators": "sentinel2_planning_area_ndvi_summary",
    }
    for path, record_type in expected_records.items():
        payload = payloads[path]
        if not isinstance(payload, dict) or payload.get("record_type") != record_type:
            raise RuntimeError(f"{path} failed its published record-type contract.")
        if payload.get("area_count") != 26 or not isinstance(payload.get("records"), list) or len(payload["records"]) != 26:
            raise RuntimeError(f"{path} does not contain 26 planning-area records.")
        if payload.get("status") != "review_required":
            raise RuntimeError(f"{path} must retain its review-required status.")
        print(f"PASS {path}: 26 review-required records")

    osm = payloads["/api/v1/osm-area-indicators"]
    if not isinstance(osm, dict) or osm.get("overall_status") != "review_required":
        raise RuntimeError("OSM area indicators failed their review-required contract.")
    print("PASS OSM indicators: review-required status retained")

    if os.getenv("HEATADAPT_SMOKE_OSM_GEOMETRY", "").strip().lower() in {"1", "true", "yes"}:
        osm_geometry_status, osm_geometry = read_json("/api/v1/osm-context-geometry", {200, 503})
        if osm_geometry_status == 503:
            expected_unavailable_details = {
                "No acquired OSM geometry extract is published",
                (
                    "OSM geometry overlay exceeds the memory-safe payload limit on this runtime; "
                    "area-level OSM indicators remain available"
                ),
            }
            if not isinstance(osm_geometry, dict) or osm_geometry.get("detail") not in expected_unavailable_details:
                raise RuntimeError("OSM geometry returned an unexpected service-unavailable response.")
            print("LIMITATION OSM map geometry overlay is unavailable on this runtime; area-level indicators remain available")
        else:
            if not isinstance(osm_geometry, dict) or osm_geometry.get("type") != "FeatureCollection":
                raise RuntimeError("Published OSM geometry is not a GeoJSON FeatureCollection.")
            if not isinstance(osm_geometry.get("features"), list) or osm_geometry.get("feature_count") != len(osm_geometry["features"]):
                raise RuntimeError("Published OSM geometry feature count does not reconcile.")
            print(f"PASS OSM map geometry: {len(osm_geometry['features'])} features")
    else:
        print("SKIP optional OSM geometry overlay; set HEATADAPT_SMOKE_OSM_GEOMETRY=1 for a controlled check")

    for path in CSV_ENDPOINTS:
        status, body = fetch_with_retry(path, {200})
        if len(body) < 20 or b"\n" not in body:
            raise RuntimeError(f"{path} returned an empty or malformed CSV response.")
        print(f"PASS HTTP {status} {path} ({len(body)} bytes)")

    if screening_status == 503 and screening is not None:
        raise RuntimeError("Analytical screening 503 response unexpectedly included a payload.")
    print("PASS all production API smoke checks")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as error:
        print(f"FAIL {error}", file=sys.stderr)
        raise SystemExit(1) from error
