#!/usr/bin/env python3
"""Acquire COD-AB from HDX and compare Blantyre ADM2 with the preserved World Bank outline.

This script writes a compact JSON report. It does not modify source geography or
promote a boundary into the analysis geography.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
WORLD_BANK = ROOT / "data/boundaries/processed/blantyre_city_2018.geojson"
OUT = ROOT / "data/reference/cod_ab_blantyre_geometry_comparison.json"
DATASET_ID = "cod-ab-mwi"
TIMEOUT = 180


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def get_package() -> dict:
    response = requests.get(
        "https://data.humdata.org/api/3/action/package_show",
        params={"id": DATASET_ID},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise RuntimeError("HDX package_show returned success=false")
    return payload["result"]


def choose_resource(resources: list[dict]) -> dict:
    candidates = [
        r for r in resources
        if str(r.get("format", "")).strip().lower() in {"geojson", "json"}
        or "geojson" in str(r.get("name", "")).lower()
    ]
    inventory = [
        {
            "id": r.get("id"),
            "name": r.get("name"),
            "format": r.get("format"),
            "url": r.get("download_url") or r.get("url"),
        }
        for r in candidates
    ]
    print("HDX GeoJSON resource candidates:", json.dumps(inventory, ensure_ascii=False))
    adm2 = [
        r for r in candidates
        if any(token in str(r.get("name", "")).lower() for token in ("adm2", "admin2", "level_2", "admin_2"))
    ]
    if adm2:
        adm2.sort(key=lambda r: str(r.get("name", "")))
        return adm2[0]
    if len(candidates) == 1:
        return candidates[0]
    raise RuntimeError("No explicit ADM2 resource; multiple GeoJSON resources require manual selection")


def read_vector(download_path: Path, work: Path) -> gpd.GeoDataFrame:
    if zipfile.is_zipfile(download_path):
        extracted = work / "source"
        extracted.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(download_path) as archive:
            members = [n for n in archive.namelist() if not n.endswith("/")]
            print("COD-AB archive members:", json.dumps(members, ensure_ascii=False))
            for member in members:
                target = (extracted / member).resolve()
                if extracted.resolve() not in target.parents and target != extracted.resolve():
                    raise RuntimeError(f"Unsafe archive member path: {member}")
                archive.extract(member, extracted)
        geojsons = sorted(extracted.rglob("*.geojson")) + sorted(extracted.rglob("*.json"))
        if geojsons:
            preferred = [p for p in geojsons if any(t in p.name.lower() for t in ("adm2", "admin2", "level_2"))]
            selected = preferred or geojsons
            frames = [gpd.read_file(path) for path in selected]
            print("COD-AB GeoJSON layers:", json.dumps([
                {"file": str(path.relative_to(extracted)), "rows": len(frame), "columns": list(frame.columns),
                 "sample": frame.drop(columns="geometry").head(3).to_dict(orient="records")}
                for path, frame in zip(selected, frames)
            ], default=json_safe, ensure_ascii=False))
            if len(frames) == 1:
                return frames[0]
            import pandas as pd
            return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=frames[0].crs)
        shapefiles = sorted(extracted.rglob("*.shp"))
        if shapefiles:
            return gpd.read_file(shapefiles[0])
        gpkg = sorted(extracted.rglob("*.gpkg"))
        if gpkg:
            return gpd.read_file(gpkg[0])
        raise RuntimeError("Downloaded archive contains no GeoJSON, Shapefile or GeoPackage")
    return gpd.read_file(download_path)


def json_safe(value):
    if value is None:
        return None
    try:
        if value != value:
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "item"):
        value = value.item()
        if value is None or value != value:
            return None
    return value if isinstance(value, (str, int, float, bool)) else str(value)


def main() -> None:
    if not WORLD_BANK.exists():
        raise FileNotFoundError(f"Missing preserved World Bank outline: {WORLD_BANK}")
    package = get_package()
    resource = choose_resource(package.get("resources", []))
    download_url = resource.get("download_url") or resource.get("url")
    if not download_url:
        raise RuntimeError("Selected HDX resource has no download URL")

    with tempfile.TemporaryDirectory(prefix="codab-blantyre-") as temp:
        work = Path(temp)
        archive_path = work / (Path(str(resource.get("name") or "cod-ab-resource")).name)
        response = requests.get(download_url, timeout=TIMEOUT, stream=True)
        response.raise_for_status()
        with archive_path.open("wb") as target:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    target.write(chunk)

        source = read_vector(archive_path, work)
        if source.crs is None:
            raise RuntimeError("COD-AB resource has no declared CRS")
        source_crs = source.crs.to_string()
        source_fields = list(source.columns)
        name_fields = [c for c in source.columns if c.upper() in {"ADM2_EN", "ADM2_NAME", "NAME_2", "NAME2"}]
        pcode_fields = [c for c in source.columns if c.upper() in {"ADM2_PCODE", "ADM2_CODE", "PCODE"}]
        if not name_fields:
            raise RuntimeError(f"Could not identify ADM2 name field; fields={source_fields}")
        name_field = name_fields[0]
        # Exact city-district match only. "Blantyre" is a separate ADM2
        # district and must not be unioned with "Blantyre City".
        city_rows = source[
            source[name_field].astype(str).str.strip().str.casefold().eq("blantyre city")
        ].copy()
        if city_rows.empty:
            raise RuntimeError(
                f"No Blantyre city feature found in {name_field}; "
                f"sample values={source[name_field].dropna().astype(str).head(30).tolist()}"
            )
        if pcode_fields:
            pcode_field = pcode_fields[0]
        else:
            pcode_field = None

        city_rows = city_rows[city_rows.geometry.notna() & ~city_rows.geometry.is_empty].copy()
        if city_rows.empty:
            raise RuntimeError("Blantyre ADM2 selection contains no non-empty geometries")
        city_rows = city_rows.to_crs("EPSG:32736")
        wb = gpd.read_file(WORLD_BANK)
        if wb.crs is None:
            raise RuntimeError("Preserved World Bank outline has no declared CRS")
        wb = wb.to_crs("EPSG:32736")
        cod_geom = unary_union(city_rows.geometry)
        wb_geom = unary_union(wb.geometry)
        if not cod_geom.is_valid or not wb_geom.is_valid:
            # Report invalidity. Do not silently repair source geometry for comparison.
            raise RuntimeError("Invalid geometry detected; stop before area comparison")

        intersection = cod_geom.intersection(wb_geom)
        union = cod_geom.union(wb_geom)
        cod_area = cod_geom.area
        wb_area = wb_geom.area
        inter_area = intersection.area
        symdiff_area = cod_geom.symmetric_difference(wb_geom).area
        report = {
            "schema_version": "1.0.0",
            "record_type": "cod_ab_blantyre_geometry_comparison",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "dataset": {
                "id": DATASET_ID,
                "title": package.get("title"),
                "metadata_modified": package.get("metadata_modified"),
                "metadata_revision": package.get("revision_id"),
                "license_title": package.get("license_title"),
                "resource_id": resource.get("id"),
                "resource_name": resource.get("name"),
                "resource_format": resource.get("format"),
                "resource_url": download_url,
                "download_bytes": archive_path.stat().st_size,
                "download_sha256": sha256(archive_path),
            },
            "source_layer": {
                "feature_count_total": int(len(source)),
                "crs": source_crs,
                "geometry_types": sorted(source.geometry.geom_type.dropna().unique().tolist()),
                "fields": source_fields,
                "adm2_name_field": name_field,
                "adm2_pcode_field": pcode_field,
                "blantyre_feature_count": int(len(city_rows)),
                "blantyre_features": [
                    {
                        "name": str(row[name_field]),
                        "pcode": str(row[pcode_field]) if pcode_field else None,
                        "geometry_type": row.geometry.geom_type,
                        "is_valid": bool(row.geometry.is_valid),
                        "area_km2_projected": round(float(row.geometry.area / 1_000_000), 6),
                        "source_area_sqkm": float(row["area_sqkm"]) if "area_sqkm" in row and row["area_sqkm"] is not None else None,
                        "source_version": json_safe(row["version"]) if "version" in row else None,
                        "source_updated": json_safe(row["updated"]) if "updated" in row else None,
                        "source_valid_from": json_safe(row["valid_from"]) if "valid_from" in row else None,
                        "source_valid_to": json_safe(row["valid_to"]) if "valid_to" in row else None,
                        "administrative_level": json_safe(row["level"]) if "level" in row else None,
                    }
                    for _, row in city_rows.iterrows()
                ],
            },
            "comparison": {
                "comparison_crs": "EPSG:32736",
                "world_bank_feature_count": int(len(wb)),
                "cod_ab_area_km2": round(cod_area / 1_000_000, 6),
                "world_bank_area_km2": round(wb_area / 1_000_000, 6),
                "intersection_area_km2": round(inter_area / 1_000_000, 6),
                "union_area_km2": round(union.area / 1_000_000, 6),
                "cod_ab_coverage_of_world_bank_pct": round(100 * inter_area / wb_area, 6) if wb_area else None,
                "world_bank_coverage_of_cod_ab_pct": round(100 * inter_area / cod_area, 6) if cod_area else None,
                "intersection_over_union": round(inter_area / union.area, 8) if union.area else None,
                "symmetric_difference_km2": round(symdiff_area / 1_000_000, 6),
                "hausdorff_distance_m": round(float(cod_geom.hausdorff_distance(wb_geom)), 3),
                "both_geometries_valid": bool(cod_geom.is_valid and wb_geom.is_valid),
            },
            "interpretation": {
                "status": "comparison_completed",
                "ward_crosswalk_authorised": False,
                "replacement_authorised": False,
                "note": "This compares city outer extents only. It does not establish equivalence of the 26 World Bank planning areas and NSO's 23 census wards.",
            },
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"report": str(OUT), "sha256": sha256(OUT), "comparison": report["comparison"]}, indent=2))


if __name__ == "__main__":
    main()
