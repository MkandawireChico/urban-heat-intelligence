#!/usr/bin/env python3
"""Acquire and verify the WorldPop Malawi 2024 100 m population-count raster.

The source asset is resolved from the WorldPop STAC item rather than from a
constructed download URL. The raster is retained as a workflow artifact, not
committed to Git.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import rasterio
import requests

ITEM_URL = "https://api.stac.worldpop.org/collections/MWI/items/mwi_pop_2024_CN_100m_R2025A_v1"
FALLBACK_ITEM_URL = "https://stac.worldpop.org/collections/MWI/items/mwi_pop_2024_CN_100m_R2025A_v1"
FILENAME = "mwi_pop_2024_CN_100m_R2025A_v1.tif"
EXPECTED_SHA256 = "44a4f8a9ead22000bcfdf0df81861194cffe55757a02c1ebc5289f572bc06b88"
DOI = "10.5258/SOTON/WP00839"
LICENCE = "CC BY 4.0"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_asset(session: requests.Session) -> tuple[str, dict, str]:
    errors = []
    for item_url in (ITEM_URL, FALLBACK_ITEM_URL):
        try:
            response = session.get(item_url, timeout=45)
            response.raise_for_status()
            item = response.json()
            assets = item.get("assets", {})
            candidates = [
                (key, asset) for key, asset in assets.items()
                if isinstance(asset, dict)
                and str(asset.get("href", "")).lower().split("?")[0].endswith((".tif", ".tiff"))
            ]
            if not candidates:
                raise ValueError("STAC item contains no GeoTIFF asset")
            # Prefer the asset whose title/key identifies the 100 m population count.
            candidates.sort(key=lambda pair: (
                "100m" not in (pair[0] + " " + str(pair[1].get("title", ""))).lower(),
                "data" not in pair[0].lower(),
            ))
            key, asset = candidates[0]
            href = asset["href"]
            if urlparse(href).scheme != "https":
                raise ValueError("STAC asset is not an HTTPS URL")
            return href, asset, item_url
        except Exception as exc:  # retain both endpoint errors in the report
            errors.append(f"{item_url}: {type(exc).__name__}: {exc}")
    raise RuntimeError("Unable to resolve WorldPop STAC asset. " + " | ".join(errors))


def inspect_raster(path: Path) -> dict:
    with rasterio.open(path) as src:
        if src.count != 1:
            raise ValueError(f"Expected one population-count band, found {src.count}")
        if src.crs is None or src.crs.to_epsg() != 4326:
            raise ValueError(f"Expected EPSG:4326, found {src.crs}")
        if src.dtypes[0] not in ("float32", "float64", "int16", "int32", "uint16", "uint32"):
            raise ValueError(f"Unexpected raster dtype: {src.dtypes[0]}")
        if abs(abs(src.transform.a) - (1 / 1200)) > 1e-8 or abs(abs(src.transform.e) - (1 / 1200)) > 1e-8:
            raise ValueError(f"Expected 3-arc-second grid, found pixel size {src.res}")
        stats = {"width": src.width, "height": src.height, "bands": src.count,
                 "crs": src.crs.to_string(), "transform": list(src.transform)[:6],
                 "resolution_degrees": list(src.res), "dtype": src.dtypes[0],
                 "nodata": src.nodata, "bounds": list(src.bounds)}
        band = src.read(1, masked=True)
        if band.count() == 0:
            raise ValueError("Raster contains no valid cells")
        import numpy as np
        values = band.compressed()
        if np.any(values < 0):
            raise ValueError("Population-count raster contains negative valid values")
        stats.update({"valid_cells": int(values.size), "minimum": float(values.min()),
                      "maximum": float(values.max()), "mean": float(values.mean()),
                      "sum_national_grid": float(values.sum())})
        return stats


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="artifacts/worldpop")
    parser.add_argument("--report", default="artifacts/worldpop/worldpop_2024_acquisition.json")
    args = parser.parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    raster_path = output_dir / FILENAME
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "urban-heat-intelligence-data-audit/1.0"})
    report = {
        "schema_version": "1.0.0", "record_type": "worldpop_source_acquisition",
        "dataset": "Malawi constrained population counts, 2024, 3 arc-second",
        "filename": FILENAME, "doi": DOI, "licence": LICENCE,
        "provider": "WorldPop, University of Southampton",
        "citation": "Bondarenko et al. (2025), Global Demographic Data Project, R2025A v1",
        "expected_sha256_from_phase2": EXPECTED_SHA256,
        "acquired_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "failed"
    }
    try:
        href, asset, item_url = resolve_asset(session)
        report.update({"stac_item_url": item_url, "asset_key": asset.get("title") or "GeoTIFF",
                       "source_asset_url": href})
        with session.get(href, stream=True, timeout=(45, 300)) as response:
            response.raise_for_status()
            with raster_path.open("wb") as target:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        target.write(chunk)
        actual_hash = sha256_file(raster_path)
        report["actual_sha256"] = actual_hash
        report["file_size_bytes"] = raster_path.stat().st_size
        report["raster"] = inspect_raster(raster_path)
        if actual_hash != EXPECTED_SHA256:
            report["status"] = "checksum_mismatch_review_required"
            raise ValueError("Downloaded raster checksum differs from the Phase 2 recorded checksum")
        report["status"] = "verified_checksum_and_raster_structure"
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 1
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
