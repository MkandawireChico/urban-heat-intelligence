#!/usr/bin/env python3
"""Read-only production smoke checks for the Urban Heat Intelligence platform."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_API = "https://urban-heat-intelligence-api.onrender.com"


class SmokeTest:
    def __init__(self, timeout: float) -> None:
        self.timeout = timeout
        self.failures = 0
        self.warnings = 0

    def check(
        self,
        name: str,
        url: str,
        validate: Callable[[object], str | None] | None = None,
    ) -> None:
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "uhi-smoke-test/1.0"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                status = response.status
                content_type = response.headers.get("Content-Type", "")
                body = response.read()
        except HTTPError as error:
            self.failures += 1
            print(f"FAIL {name}: HTTP {error.code}")
            return
        except (TimeoutError, URLError, OSError) as error:
            self.failures += 1
            print(f"FAIL {name}: {type(error).__name__}: {error}")
            return

        if not 200 <= status < 300:
            self.failures += 1
            print(f"FAIL {name}: HTTP {status}")
            return

        if validate is None:
            print(f"PASS {name}: HTTP {status}")
            return

        if "json" not in content_type.lower():
            self.failures += 1
            print(f"FAIL {name}: expected JSON, received {content_type or 'unknown content type'}")
            return

        try:
            payload = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.failures += 1
            print(f"FAIL {name}: response was not valid JSON")
            return

        try:
            warning = validate(payload)
        except (KeyError, TypeError, ValueError) as error:
            self.failures += 1
            print(f"FAIL {name}: response contract mismatch: {error}")
            return

        if warning:
            self.warnings += 1
            print(f"WARN {name}: {warning}")
        else:
            print(f"PASS {name}: HTTP {status}, response contract valid")


def require_object(payload: object) -> dict[str, object]:
    if not isinstance(payload, dict):
        raise ValueError("expected a JSON object")
    return payload


def validate_health(payload: object) -> str | None:
    data = require_object(payload)
    if data.get("status") != "ok" or data.get("service") != "urban-heat-intelligence-api":
        raise ValueError("unexpected health response")
    return None


def validate_project(payload: object) -> str | None:
    data = require_object(payload)
    expected = {"name": "Urban Heat Intelligence", "study_area": "Blantyre", "country": "Malawi"}
    for key, value in expected.items():
        if data.get(key) != value:
            raise ValueError(f"{key} did not match the project identity")
    if not data.get("scientific_notice"):
        raise ValueError("scientific_notice is missing")
    return None


def validate_datasets(payload: object) -> str | None:
    if not isinstance(payload, list):
        raise ValueError("expected a JSON array")
    if not payload:
        raise ValueError("dataset register is empty")
    required = {"dataset_id", "title", "provider", "status", "source_url", "limitations"}
    for index, item in enumerate(payload):
        if not isinstance(item, dict) or not required.issubset(item):
            raise ValueError(f"dataset item {index} is missing required fields")
    return None


def validate_readiness(payload: object) -> str | None:
    data = require_object(payload)
    required = {
        "total_sources", "verified_sources", "downloaded_sources",
        "assessed_sources", "planned_sources", "items",
    }
    if not required.issubset(data):
        raise ValueError("readiness summary is missing required fields")
    items = data["items"]
    if not isinstance(items, list) or len(items) != data["total_sources"]:
        raise ValueError("readiness item count does not match total_sources")
    return None


def validate_boundary(payload: object) -> str | None:
    data = require_object(payload)
    status = data.get("status")
    if status not in {"missing", "available", "invalid"}:
        raise ValueError("unknown boundary status")
    if status == "available":
        if not isinstance(data.get("geojson"), dict) or not data.get("feature_count"):
            raise ValueError("available boundary has no GeoJSON features")
        return None
    note = data.get("validation_note") or "No validated geometry is being served."
    return str(note)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-base", default=DEFAULT_API, help="API base URL")
    parser.add_argument("--frontend-url", help="Optional deployed frontend URL")
    parser.add_argument("--check-database", action="store_true", help="Also check /health/database")
    parser.add_argument("--timeout", type=float, default=20.0, help="Request timeout in seconds")
    args = parser.parse_args()

    api_base = args.api_base.rstrip("/")
    smoke = SmokeTest(timeout=args.timeout)
    checks = [
        ("API health", f"{api_base}/health", validate_health),
        ("Project metadata", f"{api_base}/api/v1/project", validate_project),
        ("Dataset catalogue", f"{api_base}/api/v1/datasets", validate_datasets),
        ("Data readiness", f"{api_base}/api/v1/data-readiness", validate_readiness),
        ("Boundary service", f"{api_base}/api/v1/boundary", validate_boundary),
    ]
    for name, url, validator in checks:
        smoke.check(name, url, validator)

    if args.check_database:
        smoke.check("Database connectivity", f"{api_base}/health/database", validate_health_database)

    if args.frontend_url:
        smoke.check("Frontend", args.frontend_url, None)

    print(
        f"\nResults: {len(checks) + bool(args.check_database) + bool(args.frontend_url)} checks, "
        f"{smoke.failures} failures, {smoke.warnings} warnings."
    )
    return 1 if smoke.failures else 0


def validate_health_database(payload: object) -> str | None:
    data = require_object(payload)
    if data.get("status") != "ok" or data.get("database") != "connected" or data.get("schema") != "uhi":
        raise ValueError("database connectivity contract did not pass")
    return None


if __name__ == "__main__":
    sys.exit(main())
