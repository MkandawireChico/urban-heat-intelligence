"""Prepare the provisional World Bank Blantyre city extent for controlled analysis."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SOURCE_LAYER = "MWI_BlantyreCity"
EXPECTED_FEATURE_COUNT = 26
EXPECTED_SOURCE_SHA256 = "8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7"
SOURCE_URL = "https://datacatalogfiles.worldbank.org/ddh-published/0042046/1/DR0052566/mwi_blantyrecity.zip"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_boundary_archive(
    archive_path: str | Path,
    output_path: str | Path,
    *,
    expected_sha256: str = EXPECTED_SOURCE_SHA256,
    planning_areas_output_path: str | Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Dissolve the known 26-feature World Bank layer into one provisional outline."""
    import geopandas as gpd

    archive = Path(archive_path)
    output = Path(output_path)
    metadata_path = output.with_suffix(output.suffix + ".json")
    planning_areas_output = (
        Path(planning_areas_output_path)
        if planning_areas_output_path is not None
        else output.with_name(f"{output.stem}_planning_areas.geojson")
    )
    planning_areas_metadata_path = planning_areas_output.with_suffix(
        planning_areas_output.suffix + ".json"
    )
    if output.resolve() == planning_areas_output.resolve():
        raise ValueError("City boundary and planning-area outputs must be different files")
    if not archive.is_file():
        raise FileNotFoundError(archive)
    existing_outputs = [
        path for path in (
            output,
            metadata_path,
            planning_areas_output,
            planning_areas_metadata_path,
        ) if path.exists()
    ]
    if existing_outputs and not force:
        raise FileExistsError(
            f"Boundary or planning-area outputs already exist: {existing_outputs}. "
            "Pass --force to replace."
        )

    archive_hash = sha256_file(archive)
    if expected_sha256 and archive_hash.lower() != expected_sha256.lower():
        raise ValueError(
            "World Bank archive checksum mismatch. "
            f"Expected {expected_sha256}, received {archive_hash}."
        )

    frame = gpd.read_file(archive, layer=SOURCE_LAYER)
    if len(frame) != EXPECTED_FEATURE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_FEATURE_COUNT} source polygons; received {len(frame)}."
        )
    if frame.crs is None:
        raise ValueError("Source layer has no declared CRS; refusing to infer one.")
    if frame.crs.to_epsg() != 32736:
        raise ValueError(f"Expected source CRS EPSG:32736; received {frame.crs}.")
    if frame.geometry.isna().any() or frame.geometry.is_empty.any():
        raise ValueError("Source layer contains null or empty geometries.")
    if not frame.geometry.is_valid.all():
        raise ValueError("Source layer contains invalid geometries.")
    if not set(frame.geometry.geom_type.unique()).issubset({"Polygon", "MultiPolygon"}):
        raise ValueError("Source layer contains non-polygon geometry.")

    dissolved = frame[["geometry"]].dissolve()
    if len(dissolved) != 1 or dissolved.geometry.iloc[0].is_empty:
        raise ValueError("Dissolve did not produce one non-empty city geometry.")
    if not dissolved.geometry.iloc[0].is_valid:
        raise ValueError("Dissolved city geometry is invalid.")

    area_km2 = float(dissolved.to_crs("EPSG:6933").geometry.area.iloc[0] / 1_000_000)
    prepared = dissolved.to_crs("EPSG:4326")
    geometry = prepared.geometry.iloc[0]
    if geometry.geom_type not in {"Polygon", "MultiPolygon"} or not geometry.is_valid:
        raise ValueError("WGS84 city geometry failed final validation.")

    prepared_areas = frame.to_crs("EPSG:4326")
    planning_areas_geometry = prepared_areas.geometry
    if (
        planning_areas_geometry.isna().any()
        or planning_areas_geometry.is_empty.any()
        or not planning_areas_geometry.is_valid.all()
    ):
        raise ValueError("Reprojected planning-area polygons failed geometry validation.")

    prepared_areas = frame.to_crs("EPSG:4326")
    planning_areas_geometry = prepared_areas.geometry
    if (
        planning_areas_geometry.isna().any()
        or planning_areas_geometry.is_empty.any()
        or not planning_areas_geometry.is_valid.all()
    ):
        raise ValueError("Reprojected planning-area polygons failed geometry validation.")

    output.parent.mkdir(parents=True, exist_ok=True)
    planning_areas_output.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = output.with_name(f".{output.stem}.tmp.geojson")
    temporary_planning_areas = planning_areas_output.with_name(
        f".{planning_areas_output.stem}.tmp.geojson"
    )
    temporary_metadata = metadata_path.with_suffix(metadata_path.suffix + ".tmp")
    temporary_planning_metadata = planning_areas_metadata_path.with_suffix(
        planning_areas_metadata_path.suffix + ".tmp"
    )
    try:
        prepared.to_file(temporary_output, driver="GeoJSON", index=False)
        prepared_areas.to_file(temporary_planning_areas, driver="GeoJSON", index=False)
        output_hash = sha256_file(temporary_output)
        planning_areas_hash = sha256_file(temporary_planning_areas)

        metadata: dict[str, Any] = {
            "record_type": "provisional_city_boundary_preparation",
            "retrieved_at_utc": datetime.now(UTC).isoformat(),
            "source": {
                "provider": "World Bank Data Catalog",
                "dataset": "Malawi City Extents, dataset 0042046",
                "url": SOURCE_URL,
                "licence": "CC BY 4.0",
                "layer": SOURCE_LAYER,
                "source_crs": "EPSG:32736",
                "archive_sha256": archive_hash,
                "feature_count": len(frame),
            },
            "processing": {
                "method": "Dissolved union of all source ward polygons",
                "output_crs": "EPSG:4326",
                "feature_count": 1,
                "geometry_type": geometry.geom_type,
                "area_km2_equal_area_epsg6933": round(area_km2, 4),
                "output_sha256": output_hash,
            },
            "status": (
                "provisional_for_pipeline_development_and_initial_city_wide_screening"
            ),
            "limitations": [
                "The source archive was last updated in 2018 and is not confirmed as the current legal or planning boundary.",
                "The source contains 26 polygons; correspondence with the 23 NSO 2018 census wards is unresolved.",
                "The city outline is a dissolve of the 26 polygons, not a separately supplied official city boundary.",
                "Do not join NSO ward population to the source polygons without a reviewed crosswalk.",
                "Do not publish policy-facing ward rankings from this boundary.",
            ],
            "attribution": (
                "World Bank. Malawi City Extents. Blantyre City shapefile, "
                "last updated 24 February 2018. Licensed under CC BY 4.0."
            ),
        }
        planning_areas_metadata: dict[str, Any] = {
            "record_type": "provisional_planning_area_boundary_preparation",
            "retrieved_at_utc": metadata["retrieved_at_utc"],
            "source": metadata["source"],
            "processing": {
                "method": "Preserved source polygons reprojected to WGS84 without dissolve",
                "output_crs": "EPSG:4326",
                "feature_count": len(prepared_areas),
                "output_sha256": planning_areas_hash,
                "attribute_fields": [
                    str(column)
                    for column in prepared_areas.columns
                    if column != "geometry"
                ],
            },
            "status": metadata["status"],
            "limitations": metadata["limitations"] + [
                "The original source polygons are provisional planning areas, not confirmed NSO census wards.",
                "Original source attributes are preserved; select and validate an identifier field before analysis.",
            ],
            "attribution": metadata["attribution"],
        }
        temporary_metadata.write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\\n",
            encoding="utf-8",
        )
        temporary_planning_metadata.write_text(
            json.dumps(planning_areas_metadata, indent=2, sort_keys=True) + "\\n",
            encoding="utf-8",
        )
        temporary_output.replace(output)
        temporary_planning_areas.replace(planning_areas_output)
        temporary_metadata.replace(metadata_path)
        temporary_planning_metadata.replace(planning_areas_metadata_path)
    finally:
        for temporary in (
            temporary_output,
            temporary_planning_areas,
            temporary_metadata,
            temporary_planning_metadata,
        ):
            temporary.unlink(missing_ok=True)

    metadata["planning_areas"] = {
        "output_path": str(planning_areas_output),
        "metadata_path": str(planning_areas_metadata_path),
        "feature_count": len(prepared_areas),
        "output_sha256": planning_areas_hash,
    }
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--planning-areas-output", type=Path)
    parser.add_argument("--expected-sha256", default=EXPECTED_SOURCE_SHA256)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        result = prepare_boundary_archive(
            args.archive,
            args.output,
            expected_sha256=args.expected_sha256,
            planning_areas_output_path=args.planning_areas_output,
            force=args.force,
        )
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Boundary preparation failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps({
        "success": True,
        "output": str(args.output),
        "metadata": str(args.output.with_suffix(args.output.suffix + ".json")),
        "feature_count": result["processing"]["feature_count"],
        "source_feature_count": result["source"]["feature_count"],
        "area_km2": result["processing"]["area_km2_equal_area_epsg6933"],
        "status": result["status"],
        "planning_areas_output": result["planning_areas"]["output_path"],
        "planning_areas_feature_count": result["planning_areas"]["feature_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
