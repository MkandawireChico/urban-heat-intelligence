"""Discover public catalogue metadata from the Malawi Spatial Data Platform.

This command records candidate dataset metadata only. It does not download
resources, validate source authority, or promote catalogue entries to verified.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

DEFAULT_ENDPOINT = "https://www.masdap.mw/api/datasets/"
ALLOWED_HOSTS = {"www.masdap.mw", "masdap.mw"}
USER_AGENT = "UrbanHeatIntelligence/1.0 (public catalogue metadata discovery)"


def _safe_api_url(url: str, *, base_url: str) -> str:
    resolved = urljoin(base_url, url)
    parts = urlsplit(resolved)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise ValueError("MASDAP pagination links must remain on the HTTPS MASDAP host")
    return resolved


def _request_page(url: str, timeout: float) -> dict[str, Any]:
    request = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    with urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("MASDAP catalogue response must be a JSON object")
    return payload


def _items(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None, int | None]:
    rows: Any = None
    for key in ("results", "datasets", "objects", "data"):
        if isinstance(payload.get(key), list):
            rows = payload[key]
            break
    if rows is None and isinstance(payload.get("features"), list):
        rows = payload["features"]
    if not isinstance(rows, list):
        raise ValueError("MASDAP response has no recognised dataset collection")
    records = [row for row in rows if isinstance(row, dict)]
    if len(records) != len(rows):
        raise ValueError("MASDAP dataset collection contains non-object entries")
    links = payload.get("links")
    next_value = links.get("next") if isinstance(links, dict) else payload.get("next")
    next_url = str(next_value) if next_value else None
    count_value = payload.get("total") or payload.get("count")
    total = (
        count_value if isinstance(count_value, int) and not isinstance(count_value, bool) else None
    )
    return records, next_url, total


def _normalise_record(record: dict[str, Any], index: int) -> dict[str, Any]:
    identifier = record.get("uuid") or record.get("pk") or record.get("id") or record.get("name")
    title = record.get("title") or record.get("name") or record.get("dataset_title")
    if identifier is None or title is None:
        raise ValueError(f"MASDAP record {index} is missing a stable identifier or title")

    def first_text(*values: Any) -> str | None:
        for value in values:
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    abstract = first_text(record.get("abstract"), record.get("description"), record.get("purpose"))
    owner = record.get("owner")
    if isinstance(owner, dict):
        owner = owner.get("username") or owner.get("name")
    category = record.get("category")
    if isinstance(category, dict):
        category = (
            category.get("gn_description") or category.get("description") or category.get("name")
        )
    license_value = record.get("license")
    if isinstance(license_value, dict):
        license_value = license_value.get("name") or license_value.get("identifier")
    keywords = record.get("keywords") or record.get("regions") or []
    if isinstance(keywords, str):
        keywords = [part.strip() for part in keywords.split(",") if part.strip()]
    if not isinstance(keywords, list):
        keywords = []

    links = record.get("links")
    link_records: list[tuple[str, Any]] = []
    if isinstance(links, list):
        link_records = [("resource", link) for link in links]
    elif isinstance(links, dict):
        link_records = list(links.items())
    resource_links: list[dict[str, str]] = []
    for link_name, link in link_records:
        if isinstance(link, str):
            href = link
            link_type = ""
            title = link_name
        elif isinstance(link, dict):
            href_value = link.get("url") or link.get("href")
            if not isinstance(href_value, str):
                continue
            href = href_value
            link_type = link.get("link_type") or link.get("type") or ""
            title = link.get("name") or link.get("title") or link.get("link_type") or link_name
        else:
            continue
        if isinstance(href, str) and href.startswith("https://"):
            resource_links.append(
                {
                    "name": str(title or "resource"),
                    "url": href,
                    "type": str(link_type),
                }
            )

    bbox = record.get("bbox") or record.get("extent")
    return {
        "id": str(identifier),
        "title": str(title),
        "abstract": abstract,
        "category": str(category) if category is not None else None,
        "owner": str(owner) if owner is not None else None,
        "license": str(license_value) if license_value is not None else None,
        "date": first_text(
            record.get("date"),
            record.get("date_created"),
            record.get("date_updated"),
        ),
        "bbox": bbox,
        "keywords": [str(value) for value in keywords if isinstance(value, (str, int, float))],
        "detail_url": first_text(record.get("detail_url"), record.get("detail"), record.get("url")),
        "resource_links": resource_links,
        "metadata_status": "catalogue_record_only_not_independently_verified",
    }


def discover_masdap_datasets(
    *,
    query: str = "Blantyre",
    endpoint: str = DEFAULT_ENDPOINT,
    output: str | Path,
    timeout: float = 30.0,
    maximum_pages: int = 10,
    page_size: int = 100,
    force: bool = False,
) -> dict[str, Any]:
    """Retrieve and normalise MASDAP catalogue records matching a search term."""
    if not query.strip():
        raise ValueError("query must not be empty")
    if timeout <= 0 or maximum_pages < 1 or maximum_pages > 50:
        raise ValueError("timeout must be positive and maximum_pages must be 1 to 50")
    if page_size < 1 or page_size > 500:
        raise ValueError("page_size must be between 1 and 500")
    base = _safe_api_url(endpoint, base_url=DEFAULT_ENDPOINT)
    parts = urlsplit(base)
    parameters = dict(parse_qsl(parts.query, keep_blank_values=True))
    parameters.update({"q": query, "page_size": str(page_size)})
    current = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(parameters), ""))
    destination = Path(output)
    if destination.exists() and not force:
        raise FileExistsError(f"Output already exists: {destination}. Pass --force to replace it.")

    records: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_ids: set[str] = set()
    reported_total: int | None = None
    pages_read = 0
    while current and pages_read < maximum_pages:
        current = _safe_api_url(current, base_url=base)
        if current in seen_urls:
            raise ValueError("MASDAP pagination returned a repeated page URL")
        seen_urls.add(current)
        payload = _request_page(current, timeout)
        page_records, next_url, total = _items(payload)
        pages_read += 1
        if total is not None:
            reported_total = total
        for index, raw in enumerate(page_records):
            record = _normalise_record(raw, index)
            if record["id"] in seen_ids:
                continue
            seen_ids.add(record["id"])
            records.append(record)
        current = _safe_api_url(next_url, base_url=base) if next_url else ""
    truncated = bool(current)

    result: dict[str, Any] = {
        "record_type": "masdap_catalogue_discovery",
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "source": {
            "name": "Malawi Spatial Data Platform",
            "catalogue_api": endpoint,
            "query": query,
            "pages_read": pages_read,
            "reported_total": reported_total,
            "results_returned": len(records),
            "pagination_truncated": truncated,
        },
        "status": "candidate_catalogue_metadata",
        "datasets": records,
        "limitations": [
            (
                "Catalogue metadata is not evidence of dataset availability, completeness "
                "or source authority."
            ),
            "Resource links are recorded as supplied and are not fetched or checked.",
            (
                "CRS, spatial coverage, temporal coverage, licensing terms and data quality "
                "require per-layer review."
            ),
            "A Blantyre keyword match does not prove that a layer covers Blantyre City.",
            "No catalogue status is promoted to downloaded, assessed or verified.",
        ],
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    try:
        temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default="Blantyre")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/raw/masdap_blantyre_catalogue.json"),
    )
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--maximum-pages", type=int, default=10)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = discover_masdap_datasets(
            query=args.query,
            endpoint=args.endpoint,
            output=args.output,
            timeout=args.timeout,
            maximum_pages=args.maximum_pages,
            page_size=args.page_size,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(f"MASDAP catalogue discovery failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "success": True,
                "output": str(args.output),
                "results_returned": result["source"]["results_returned"],
                "pagination_truncated": result["source"]["pagination_truncated"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
