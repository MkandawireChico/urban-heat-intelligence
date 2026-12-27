"""Controlled import of small, committed UHI data products into private Supabase Storage."""

from __future__ import annotations

import hashlib
import os
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from heatadapt.postgres_store import register_dataset_asset

REPOSITORY = "MkandawireChico/urban-heat-intelligence"
REPOSITORY_COMMIT = "afc2971"
BUCKET_DEFAULT = "uhi-datasets"
MAX_FILE_BYTES = 45 * 1024 * 1024
MAX_TOTAL_BYTES = 20 * 1024 * 1024

# Only compact, committed products with a known role in the Blantyre application.
# Original satellite archives and raw rasters are deliberately excluded.
REPOSITORY_DATASETS: tuple[tuple[str, str], ...] = (
    ("data/boundaries/processed/blantyre_city_2018.geojson", "boundaries"),
    ("data/boundaries/processed/blantyre_city_2018.geojson.json", "boundaries"),
    ("data/boundaries/processed/blantyre_wards_2018.geojson", "boundaries"),
    ("data/boundaries/processed/blantyre_wards_2018.geojson.json", "boundaries"),
    ("data/processed/blantyre_26_area_integrated_dataset.json", "integrated"),
    ("data/processed/blantyre_26_area_integrated_dataset.csv", "integrated"),
    ("data/processed/indicators/analytical_readiness.json", "integrated"),
    ("data/processed/indicators/indicator_profile.json", "integrated"),
    ("data/processed/indicators/indicator_review_report.json", "integrated"),
    ("data/processed/sentinel2/ndvi_20250904_planning_areas.json", "sentinel2"),
    ("data/processed/sentinel2/ndvi_20251016_planning_areas.json", "sentinel2"),
    ("data/processed/sentinel2/ndvi_20251102_planning_areas.json", "sentinel2"),
    ("data/processed/sentinel2/ndvi_20251128_planning_areas.json", "sentinel2"),
    ("data/processed/worldcover/worldcover_2021_planning_areas.json", "worldcover"),
    ("data/processed/osm/blantyre_osm_area_indicators.json", "osm"),
    ("data/processed/osm/blantyre_osm_area_indicators.csv", "osm"),
    ("data/processed/worldpop_2024_planning_areas.json", "worldpop"),
)

CONTENT_TYPES = {
    ".csv": "text/csv",
    ".geojson": "application/geo+json",
    ".json": "application/json",
}


def _content_type(filename: str) -> str:
    for suffix, media_type in CONTENT_TYPES.items():
        if filename.lower().endswith(suffix):
            return media_type
    return "application/octet-stream"


def import_repository_dataset_assets(
    access_token: str, *, created_by: str
) -> dict[str, Any]:
    """Copy the allowlisted repository products to private intake and register provenance."""
    project_url = (
        os.getenv("HEATADAPT_SUPABASE_URL")
        or os.getenv("SUPABASE_URL")
        or "https://vkpurosmomfwuegsjfsz.supabase.co"
    ).rstrip("/")
    publishable_key = (
        os.getenv("HEATADAPT_SUPABASE_PUBLISHABLE_KEY")
        or os.getenv("SUPABASE_PUBLISHABLE_KEY")
        or ""
    )
    bucket = os.getenv("HEATADAPT_STORAGE_BUCKET", BUCKET_DEFAULT)
    if (
        not project_url.startswith("https://")
        or not publishable_key.startswith("sb_publishable_")
        or not access_token
        or not bucket
    ):
        raise RuntimeError("Dataset storage connection is not configured")

    headers = {
        "apikey": publishable_key,
        "Authorization": f"Bearer {access_token}",
    }
    total_bytes = 0
    uploaded_count = 0
    existing_count = 0
    failed_count = 0
    results: list[dict[str, Any]] = []

    for source_path, group in REPOSITORY_DATASETS:
        filename = source_path.rsplit("/", 1)[-1]
        source_url = (
            f"https://raw.githubusercontent.com/{REPOSITORY}/"
            f"{REPOSITORY_COMMIT}/{quote(source_path, safe='/')}"
        )
        try:
            source_request = Request(
                source_url,
                headers={
                    "Accept": "application/octet-stream",
                    "User-Agent": "Urban-Heat-Intelligence",
                },
            )
            with urlopen(source_request, timeout=25) as response:
                payload = response.read(MAX_FILE_BYTES + 1)
            if not payload or len(payload) > MAX_FILE_BYTES:
                raise ValueError("Source file is empty or exceeds the 45 MiB per-file limit")
            total_bytes += len(payload)
            if total_bytes > MAX_TOTAL_BYTES:
                raise ValueError("Repository import exceeds the 20 MiB total transfer limit")

            digest = hashlib.sha256(payload).hexdigest()
            object_name = f"{digest}-{filename}"
            object_path = f"incoming/{group}/{object_name}"
            media_type = _content_type(filename)
            upload_url = (
                f"{project_url}/storage/v1/object/"
                f"{quote(bucket, safe='')}/{quote(object_path, safe='/')}"
            )
            upload_request = Request(
                upload_url,
                data=payload,
                headers={
                    **headers,
                    "Content-Type": media_type,
                    "Cache-Control": "3600",
                    "x-upsert": "false",
                },
                method="POST",
            )
            already_exists = False
            try:
                with urlopen(upload_request, timeout=35):
                    pass
            except HTTPError as error:
                detail = error.read(2000).decode("utf-8", errors="replace").lower()
                if error.code == 409 or (error.code == 400 and "already exists" in detail):
                    already_exists = True
                else:
                    raise RuntimeError(f"Storage upload rejected ({error.code})") from error
            except (URLError, TimeoutError, OSError) as error:
                raise RuntimeError("Storage upload connection failed") from error

            register_dataset_asset(
                {
                    "dataset_key": f"{group}:{filename}",
                    "version": f"sha256:{digest}",
                    "title": filename,
                    "theme": group,
                    "data_role": "processed",
                    "bucket_id": bucket,
                    "object_path": object_path,
                    "media_type": media_type,
                    "file_size_bytes": len(payload),
                    "checksum_sha256": digest,
                    "lifecycle_status": "acquired",
                    "review_status": "review_required",
                    "visibility": "private",
                    "is_current": True,
                    "created_by": created_by,
                    "metadata": {
                        "source_repository": REPOSITORY,
                        "source_commit": REPOSITORY_COMMIT,
                        "source_path": source_path,
                        "source_url": source_url,
                        "intake_group": group,
                        "sha256": digest,
                    },
                }
            )
            if already_exists:
                existing_count += 1
                status = "already_present"
            else:
                uploaded_count += 1
                status = "uploaded"
            results.append(
                {
                    "filename": filename,
                    "group": group,
                    "status": status,
                    "bytes": len(payload),
                    "sha256": digest,
                    "object_path": object_path,
                }
            )
        except Exception as error:
            failed_count += 1
            results.append(
                {
                    "filename": filename,
                    "group": group,
                    "status": "failed",
                    "reason": str(error)[:240],
                }
            )

    return {
        "repository": REPOSITORY,
        "source_commit": REPOSITORY_COMMIT,
        "bucket": bucket,
        "total_assets": len(REPOSITORY_DATASETS),
        "uploaded_count": uploaded_count,
        "already_present_count": existing_count,
        "failed_count": failed_count,
        "total_bytes": total_bytes,
        "objects": results,
        "notice": (
            "All imported objects remain private in incoming/. "
            "Importing does not approve or publish datasets."
        ),
    }
