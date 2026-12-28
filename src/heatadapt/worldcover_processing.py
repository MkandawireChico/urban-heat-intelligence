"""Download, clip and summarise ESA WorldCover categorical rasters."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import numpy as np
import rasterio  # type: ignore[import-untyped]
from pyproj import Geod, Transformer
from rasterio.features import geometry_mask  # type: ignore[import-untyped]
from rasterio.mask import mask as raster_mask  # type: ignore[import-untyped]
from rasterio.merge import merge  # type: ignore[import-untyped]
from shapely.geometry import mapping, shape
from shapely.ops import transform as transform_geometry

from heatadapt.worldcover import CLASS_LEGEND

MAX_TILE_BYTES = 1_500_000_000
GEOD = Geod(ellps="WGS84")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
    temporary.replace(path)


def download_worldcover_tiles(
    discovery_path: str | Path,
    output_dir: str | Path,
    *,
    timeout_seconds: int = 90,
    max_tile_bytes: int = MAX_TILE_BYTES,
    force: bool = False,
) -> dict[str, Any]:
    """Download original WorldCover map COGs and record local SHA-256 receipts."""
    discovery = Path(discovery_path)
    destination = Path(output_dir)
    if not discovery.is_file():
        raise FileNotFoundError(discovery)
    payload = json.loads(discovery.read_text(encoding="utf-8"))
    if payload.get("record_type") != "esa_worldcover_stac_tile_discovery":
        raise ValueError("Input is not an ESA WorldCover tile discovery record")
    source = payload.get("source")
    if (
        not isinstance(source, dict)
        or source.get("provider") != "European Space Agency WorldCover"
        or source.get("reference_year") != 2021
        or source.get("product_version") != "v200"
        or source.get("licence") != "CC BY 4.0"
        or source.get("boundary_status") != "provisional_not_authoritative"
        or not isinstance(source.get("boundary_sha256"), str)
        or not re.fullmatch(r"[0-9a-f]{64}", source["boundary_sha256"])
    ):
        raise ValueError("Discovery source is not the supported ESA WorldCover 2021 v200 product")
    if payload.get("status") != "tile_metadata_discovered_pending_download_and_pixel_review":
        raise ValueError("WorldCover discovery is not in a downloadable state")
    tiles = payload.get("tiles")
    if not isinstance(tiles, list) or not tiles:
        raise ValueError("WorldCover discovery contains no tile records")
    if timeout_seconds < 1 or timeout_seconds > 600:
        raise ValueError("timeout_seconds must be between 1 and 600")
    if max_tile_bytes < 1:
        raise ValueError("max_tile_bytes must be positive")
    destination.mkdir(parents=True, exist_ok=True)
    receipts: list[dict[str, Any]] = []
    for tile in tiles:
        if not isinstance(tile, dict):
            raise ValueError("WorldCover tile record is malformed")
        item_id = tile.get("item_id")
        href = tile.get("map_asset")
        if not isinstance(item_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,180}", item_id):
            raise ValueError("WorldCover tile item ID is unsafe")
        parsed_href = urlsplit(href) if isinstance(href, str) else None
        expected_asset = re.fullmatch(
            r"/v200/2021/map/ESA_WorldCover_10m_2021_v200_([NS]\d{2}[EW]\d{3})_Map\.tif",
            parsed_href.path if parsed_href else "",
        )
        tile_code = expected_asset.group(1) if expected_asset else None
        item_tile_match = re.search(r"([NS][0-9]{2}[EW][0-9]{3})", item_id)
        if (
            parsed_href is None
            or parsed_href.scheme != "https"
            or parsed_href.hostname != "esa-worldcover.s3.eu-central-1.amazonaws.com"
            or parsed_href.query
            or parsed_href.fragment
            or expected_asset is None
            or item_tile_match is None
            or item_tile_match.group(1) != tile_code
        ):
            raise ValueError(
                f"WorldCover tile {item_id} does not reference its official unsigned ESA 2021 v200 COG"
            )
        target = destination / f"{item_id}.tif"
        if target.exists() and not force:
            raise FileExistsError(f"Tile exists: {target}; pass --force to replace")
        request = urllib.request.Request(href, headers={"User-Agent": "UrbanHeatIntelligence/1.0"})
        temporary = target.with_suffix(".tif.part")
        digest = hashlib.sha256()
        total = 0
        try:
            with (
                urllib.request.urlopen(request, timeout=timeout_seconds) as response,
                temporary.open("wb") as stream,
            ):
                if response.status != 200:
                    raise ValueError(f"WorldCover server returned HTTP {response.status}")
                final_url = urlsplit(response.geturl())
                if (
                    final_url.scheme != "https"
                    or final_url.hostname != "esa-worldcover.s3.eu-central-1.amazonaws.com"
                ):
                    raise ValueError(
                        "WorldCover download redirected outside the official ESA HTTPS host"
                    )
                declared = response.headers.get("Content-Length")
                if declared:
                    try:
                        declared_bytes = int(declared)
                    except (TypeError, ValueError) as error:
                        raise ValueError(
                            "WorldCover server returned an invalid Content-Length"
                        ) from error
                    if declared_bytes < 0 or declared_bytes > max_tile_bytes:
                        raise ValueError(
                            f"WorldCover tile exceeds or violates the {max_tile_bytes} byte limit"
                        )
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > max_tile_bytes:
                        raise ValueError(f"WorldCover tile exceeds {max_tile_bytes} byte limit")
                    digest.update(chunk)
                    stream.write(chunk)
            with rasterio.open(temporary) as raster:
                if (
                    raster.count != 1
                    or raster.crs is None
                    or raster.dtypes[0] not in {"uint8", "int16", "uint16"}
                ):
                    raise ValueError("WorldCover map asset is not a single-band categorical raster")
                if raster.crs.to_epsg() != 4326:
                    raise ValueError("WorldCover source tile is not in EPSG:4326")
                if raster.width < 1 or raster.height < 1:
                    raise ValueError("WorldCover raster has an empty grid")
                observed_codes: set[int] = set()
                for _, window in raster.block_windows(1):
                    block = raster.read(1, window=window, masked=True)
                    observed_codes.update(int(value) for value in np.unique(block.compressed()))
                    if not observed_codes.issubset(set(CLASS_LEGEND)):
                        raise ValueError(
                            "WorldCover tile contains class codes outside the published legend"
                        )
            temporary.replace(target)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        receipts.append(
            {
                "item_id": item_id,
                "file": target.name,
                "bytes": total,
                "sha256": digest.hexdigest(),
                "map_asset": href,
                "bbox": tile.get("bbox"),
                "epsg": 4326,
            }
        )
    manifest = {
        "record_type": "esa_worldcover_download_manifest",
        "schema_version": "1.0",
        "status": "downloaded_pending_clipping_and_spatial_review",
        "source": payload.get("source"),
        "discovery_sha256": _sha256(discovery),
        "tiles": receipts,
        "downloaded_at_utc": datetime.now(UTC).isoformat(),
        "limitations": payload.get("limitations", []),
    }
    _atomic_json(destination / "worldcover_download_manifest.json", manifest)
    return manifest


def clip_worldcover_mosaic(
    manifest_path: str | Path,
    boundary_path: str | Path,
    output_path: str | Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Mosaic verified tiles and clip them to the provisional Blantyre boundary."""
    manifest_file, boundary_file, output = (
        Path(manifest_path),
        Path(boundary_path),
        Path(output_path),
    )
    sidecar = boundary_file.with_suffix(boundary_file.suffix + ".json")
    if not manifest_file.is_file() or not boundary_file.is_file() or not sidecar.is_file():
        raise FileNotFoundError("WorldCover manifest, boundary and boundary sidecar are required")
    report_path = output.with_suffix(output.suffix + ".json")
    if not force and (output.exists() or report_path.exists()):
        raise FileExistsError(f"Clipped output exists: {output}; pass --force to replace")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    boundary_meta = json.loads(sidecar.read_text(encoding="utf-8"))
    boundary_hash = _sha256(boundary_file)
    if (
        manifest.get("record_type") != "esa_worldcover_download_manifest"
        or manifest.get("status") != "downloaded_pending_clipping_and_spatial_review"
        or not isinstance(manifest.get("source"), dict)
        or manifest["source"].get("reference_year") != 2021
        or manifest["source"].get("product_version") != "v200"
        or manifest["source"].get("boundary_status") != "provisional_not_authoritative"
    ):
        raise ValueError("WorldCover download manifest is not ready for 2021 v200 clipping")
    if boundary_meta.get("processing", {}).get("output_sha256") != boundary_hash:
        raise ValueError("Boundary checksum does not match its sidecar")
    if manifest.get("source", {}).get("boundary_sha256") != boundary_hash:
        raise ValueError("WorldCover discovery used a different boundary version")
    if (
        boundary_meta.get("status")
        != "provisional_for_pipeline_development_and_initial_city_wide_screening"
    ):
        raise ValueError("Boundary is not the declared provisional boundary")
    document = json.loads(boundary_file.read_text(encoding="utf-8"))
    if (
        not isinstance(document, dict)
        or document.get("type") != "FeatureCollection"
        or len(document.get("features", [])) != 1
    ):
        raise ValueError("Boundary must contain one dissolved polygon feature")
    geometry = document["features"][0].get("geometry")
    if not isinstance(geometry, dict) or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Boundary geometry is invalid")
    paths: list[Path] = []
    tiles = manifest.get("tiles")
    if not isinstance(tiles, list) or not tiles:
        raise ValueError("WorldCover manifest contains no tile inventory")
    for tile in tiles:
        if not isinstance(tile, dict):
            raise ValueError("WorldCover manifest contains a malformed tile record")
        filename, digest = tile.get("file"), tile.get("sha256")
        if (
            not isinstance(filename, str)
            or Path(filename).name != filename
            or not filename.endswith(".tif")
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
        ):
            raise ValueError("WorldCover manifest contains an unsafe filename or invalid checksum")
        path = manifest_file.parent / filename
        if not path.is_file() or _sha256(path) != digest:
            raise ValueError(f"WorldCover tile is missing or checksum-mismatched: {filename}")
        paths.append(path)
    if not paths:
        raise ValueError("WorldCover manifest contains no downloaded tiles")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    datasets = [rasterio.open(path) for path in paths]
    mosaic_path = output.with_suffix(".mosaic.tmp.tif")
    try:
        first = datasets[0]
        if first.crs is None or first.crs.to_epsg() != 4326 or first.count != 1:
            raise ValueError("WorldCover tiles must be single-band EPSG:4326 rasters")
        if (
            first.transform.b != 0
            or first.transform.d != 0
            or first.transform.a <= 0
            or first.transform.e >= 0
        ):
            raise ValueError("WorldCover tile grid must be north-up and unrotated")
        nodata = first.nodata if first.nodata is not None else 0
        for dataset in datasets[1:]:
            if (
                dataset.crs != first.crs
                or dataset.count != 1
                or dataset.dtypes != first.dtypes
                or dataset.transform.a != first.transform.a
                or dataset.transform.e != first.transform.e
                or dataset.nodata != first.nodata
            ):
                raise ValueError(
                    "WorldCover tiles do not share one compatible categorical raster grid"
                )
        profile = first.profile.copy()
        merge(datasets, nodata=nodata, dst_path=str(mosaic_path), mem_limit=64)
        with rasterio.open(mosaic_path) as source:
            clipped, clipped_transform = raster_mask(
                source, [geometry], crop=True, filled=True, nodata=nodata
            )
            profile.pop("blockxsize", None)
            profile.pop("blockysize", None)
            profile.update(
                driver="GTiff",
                height=clipped.shape[1],
                width=clipped.shape[2],
                transform=clipped_transform,
                nodata=nodata,
                compress="deflate",
                tiled=True,
            )
            with rasterio.open(temporary, "w", **profile) as target:
                target.write(clipped)
                target.update_tags(
                    quantity="esa_worldcover_land_cover_class",
                    reference_year=str(manifest["source"]["reference_year"]),
                    product_version=str(manifest["source"]["product_version"]),
                )
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    finally:
        for dataset in datasets:
            dataset.close()
        mosaic_path.unlink(missing_ok=True)
    temporary.replace(output)
    report = {
        "record_type": "esa_worldcover_clipped_raster",
        "schema_version": "1.0",
        "status": "clipped_pending_local_accuracy_review",
        "reference_year": manifest["source"]["reference_year"],
        "product_version": manifest["source"]["product_version"],
        "resolution_meters": 10,
        "class_legend": {str(key): value for key, value in CLASS_LEGEND.items()},
        "provenance": {
            "clipped_raster_sha256": _sha256(output),
            "download_manifest_sha256": _sha256(manifest_file),
            "boundary_sha256": boundary_hash,
            "boundary_metadata_sha256": _sha256(sidecar),
            "tile_sha256": [tile["sha256"] for tile in manifest["tiles"]],
            "tile_item_ids": [tile.get("item_id") for tile in manifest["tiles"]],
            "source_discovery_sha256": manifest.get("discovery_sha256"),
        },
        "source": manifest["source"],
        "limitations": [
            "This is the ESA 2021 modelled land-cover classification clipped to a provisional 2018 boundary.",
            "Global validation accuracy does not establish local Blantyre accuracy.",
            "The product is not a current land-cover survey or a building-condition inventory.",
            "No local reference sample or confusion matrix has been supplied.",
            "Planning polygons are summarised independently; overlapping polygons may double-count shared ground area.",
        ],
    }
    _atomic_json(report_path, report)
    return report


def compile_worldcover_area_summary(
    clipped_path: str | Path,
    clipped_report_path: str | Path,
    planning_areas_path: str | Path,
    boundary_path: str | Path,
    output_path: str | Path,
    *,
    area_id_field: str,
    force: bool = False,
) -> dict[str, Any]:
    """Calculate class area and fractions with geodesic pixel-area weighting."""
    raster_path, report_path = Path(clipped_path), Path(clipped_report_path)
    areas_path, boundary_file, output = (
        Path(planning_areas_path),
        Path(boundary_path),
        Path(output_path),
    )
    boundary_sidecar = boundary_file.with_suffix(boundary_file.suffix + ".json")
    area_sidecar = areas_path.with_suffix(areas_path.suffix + ".json")
    if not all(
        path.is_file()
        for path in (
            raster_path,
            report_path,
            areas_path,
            boundary_file,
            boundary_sidecar,
            area_sidecar,
        )
    ):
        raise FileNotFoundError(
            "WorldCover raster, reports, boundary and planning-area lineage files are required"
        )
    if output.exists() and not force:
        raise FileExistsError(f"Output exists: {output}; pass --force to replace")
    raster_report = json.loads(report_path.read_text(encoding="utf-8"))
    boundary_meta = json.loads(boundary_sidecar.read_text(encoding="utf-8"))
    area_meta = json.loads(area_sidecar.read_text(encoding="utf-8"))
    boundary_hash, areas_hash = _sha256(boundary_file), _sha256(areas_path)
    if (
        raster_report.get("record_type") != "esa_worldcover_clipped_raster"
        or raster_report.get("status") != "clipped_pending_local_accuracy_review"
    ):
        raise ValueError("WorldCover clipped-raster report failed validation")
    if raster_report.get("provenance", {}).get("clipped_raster_sha256") != _sha256(raster_path):
        raise ValueError("WorldCover clipped raster checksum does not match report")
    if raster_report.get("provenance", {}).get("boundary_sha256") != boundary_hash:
        raise ValueError("WorldCover raster uses a different boundary version")
    if (
        boundary_meta.get("status")
        != "provisional_for_pipeline_development_and_initial_city_wide_screening"
        or boundary_meta.get("processing", {}).get("output_sha256") != boundary_hash
        or raster_report.get("provenance", {}).get("boundary_metadata_sha256")
        != _sha256(boundary_sidecar)
    ):
        raise ValueError(
            "Boundary metadata or checksum does not match the WorldCover processing lineage"
        )
    if (
        boundary_meta.get("planning_areas", {}).get("output_sha256") != areas_hash
        or area_meta.get("processing", {}).get("output_sha256") != areas_hash
    ):
        raise ValueError("Planning-area file is not registered in the active boundary lineage")
    area_doc = json.loads(areas_path.read_text(encoding="utf-8"))
    if area_doc.get("type") != "FeatureCollection" or not isinstance(
        area_doc.get("features"), list
    ):
        raise ValueError("Planning areas must be a GeoJSON FeatureCollection")
    source_crs = area_meta.get("processing", {}).get("output_crs")
    if not isinstance(source_crs, str) or not source_crs:
        raise ValueError("Planning-area sidecar must declare output CRS")
    output_records: list[dict[str, Any]] = []
    with rasterio.open(raster_path) as raster:
        if raster.count != 1 or raster.crs is None or raster.crs.to_epsg() != 4326:
            raise ValueError("WorldCover clipped raster must have one band in EPSG:4326")
        if (
            abs(raster.transform.b) > 1e-12
            or abs(raster.transform.d) > 1e-12
            or raster.transform.a <= 0
            or raster.transform.e >= 0
        ):
            raise ValueError("WorldCover area summaries require an unrotated north-up raster grid")
        for index, feature in enumerate(area_doc["features"]):
            props, geom_doc = feature.get("properties"), feature.get("geometry")
            if (
                not isinstance(props, dict)
                or not isinstance(props.get(area_id_field), (str, int))
                or not isinstance(geom_doc, dict)
            ):
                raise ValueError(f"Planning-area feature {index + 1} lacks its ID or geometry")
            area_id = str(props[area_id_field]).strip()
            if not area_id:
                raise ValueError("Planning-area ID must not be empty")
            geometry = shape(geom_doc)
            if (
                geometry.is_empty
                or not geometry.is_valid
                or geometry.geom_type not in {"Polygon", "MultiPolygon"}
            ):
                raise ValueError(f"Planning-area feature {index + 1} has invalid geometry")
            transformer = Transformer.from_crs(source_crs, raster.crs, always_xy=True)
            projected = transform_geometry(transformer.transform, geometry)
            try:
                values, window_transform = raster_mask(
                    raster, [mapping(projected)], crop=True, filled=False
                )
                inside = geometry_mask(
                    [mapping(projected)],
                    out_shape=values[0].shape,
                    transform=window_transform,
                    invert=True,
                    all_touched=False,
                )
            except ValueError:
                values = np.ma.masked_all((1, 0, 0), dtype=np.uint8)
                window_transform = raster.transform
                inside = np.zeros((0, 0), dtype=bool)
            data = np.asarray(values[0].data)
            nodata_mask = inside & np.ma.getmaskarray(values[0])
            unsupported_mask = (
                inside & ~np.ma.getmaskarray(values[0]) & ~np.isin(data, list(CLASS_LEGEND))
            )
            valid = inside & ~np.ma.getmaskarray(values[0]) & np.isin(data, list(CLASS_LEGEND))
            class_areas: dict[str, float] = {str(code): 0.0 for code in CLASS_LEGEND}
            valid_area = 0.0
            valid_pixel_count = 0
            # Iterate once over rows with support. Avoid repeatedly scanning a
            # full-length np.where index array for every raster row.
            for row in np.flatnonzero(valid.any(axis=1)):
                row_valid = valid[row]
                row_values = data[row, row_valid]
                y_top = window_transform.f + row * window_transform.e
                y_bottom = y_top + window_transform.e
                x_left = window_transform.c
                x_right = x_left + window_transform.a
                pixel_area, _ = GEOD.polygon_area_perimeter(
                    [x_left, x_right, x_right, x_left],
                    [y_top, y_top, y_bottom, y_bottom],
                )
                cell_area = abs(pixel_area)
                for code in CLASS_LEGEND:
                    class_areas[str(code)] += cell_area * int(np.count_nonzero(row_values == code))
                valid_area += cell_area * len(row_values)
                valid_pixel_count += len(row_values)
            fractions = {
                code: (area / valid_area if valid_area else None)
                for code, area in class_areas.items()
            }
            polygon_pixel_count = int(inside.sum())
            nodata_pixel_count = int(nodata_mask.sum())
            unsupported_pixel_count = int(unsupported_mask.sum())
            output_records.append(
                {
                    area_id_field: area_id,
                    "valid_classified_area_km2": valid_area / 1_000_000,
                    "class_area_km2": {
                        code: area / 1_000_000 for code, area in class_areas.items()
                    },
                    "class_fraction": fractions,
                    "valid_pixel_count": valid_pixel_count,
                    "nodata_pixel_count": nodata_pixel_count,
                    "unsupported_class_pixel_count": unsupported_pixel_count,
                    "polygon_pixel_count": polygon_pixel_count,
                    "valid_pixel_fraction": valid_pixel_count / polygon_pixel_count
                    if polygon_pixel_count
                    else None,
                    "status": "review_required"
                    if valid_pixel_count
                    else "no_valid_land_cover_pixels",
                }
            )
    ids = [row[area_id_field] for row in output_records]
    if len(ids) != len(set(ids)):
        raise ValueError("Planning-area identifiers must be unique")
    report: dict[str, Any] = {
        "record_type": "esa_worldcover_planning_area_summary",
        "schema_version": "1.0",
        "status": "review_required",
        "geographic_unit": "planning_area",
        "area_id_field": area_id_field,
        "area_count": len(output_records),
        "reference_year": raster_report["reference_year"],
        "product_version": raster_report["product_version"],
        "class_legend": {str(key): value for key, value in CLASS_LEGEND.items()},
        "records": output_records,
        "provenance": {
            "clipped_raster_sha256": _sha256(raster_path),
            "clipped_report_sha256": _sha256(report_path),
            "planning_areas_sha256": areas_hash,
            "planning_areas_metadata_sha256": _sha256(area_sidecar),
            "boundary_sha256": boundary_hash,
            "boundary_metadata_sha256": _sha256(boundary_sidecar),
        },
        "method": {
            "pixel_inclusion": "rasterio geometry mask with pixel-centre default",
            "area_weighting": "WGS84 geodesic area per raster row and pixel",
            "fractions_denominator": "valid classified pixel area only",
            "missing_values": "excluded from class fractions; never coerced to a class",
        },
        "limitations": raster_report.get("limitations", [])
        + [
            "Class proportions describe the ESA 2021 classification, not verified current ground conditions.",
            "Planning areas are provisional and are not confirmed NSO census wards.",
            "No local accuracy assessment or field validation has been completed.",
        ],
    }
    _atomic_json(output, report)
    return report


def _download_main() -> int:
    parser = argparse.ArgumentParser(description="Download verified ESA WorldCover map tiles.")
    parser.add_argument("--discovery", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = download_worldcover_tiles(args.discovery, args.output_dir, force=args.force)
    except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError) as error:
        print(f"WorldCover download failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {"success": True, "tile_count": len(result["tiles"]), "status": result["status"]},
            indent=2,
        )
    )
    return 0


def _clip_main() -> int:
    parser = argparse.ArgumentParser(description="Mosaic and clip verified ESA WorldCover tiles.")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--boundary", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = clip_worldcover_mosaic(args.manifest, args.boundary, args.output, force=args.force)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"WorldCover clipping failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {"success": True, "status": result["status"], "output": str(args.output)}, indent=2
        )
    )
    return 0


def summary_main() -> int:
    parser = argparse.ArgumentParser(
        description="Compile geodesic WorldCover class-area summaries."
    )
    parser.add_argument("--raster", required=True, type=Path)
    parser.add_argument("--raster-report", required=True, type=Path)
    parser.add_argument("--planning-areas", required=True, type=Path)
    parser.add_argument("--boundary", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--area-id-field", required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = compile_worldcover_area_summary(
            args.raster,
            args.raster_report,
            args.planning_areas,
            args.boundary,
            args.output,
            area_id_field=args.area_id_field,
            force=args.force,
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"WorldCover summary failed: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {"success": True, "area_count": result["area_count"], "status": result["status"]},
            indent=2,
        )
    )
    return 0


def download_main() -> int:
    return _download_main()


def clip_main() -> int:
    return _clip_main()


if __name__ == "__main__":
    raise SystemExit(download_main())
