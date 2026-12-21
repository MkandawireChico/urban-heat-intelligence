"""Acquire and validate the official WorldPop Malawi 2024 100 m raster.

The download is kept in data/raw and is not committed to Git. Run from the
repository root after installing the geo extra (rasterio).
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, urlopen

import rasterio

SOURCE_URL = (
    "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/"
    "2024/MWI/v1/100m/constrained/mwi_pop_2024_CN_100m_R2025A_v1.tif"
)
OUTPUT = Path("data/raw/worldpop/mwi_pop_2024_CN_100m_R2025A_v1.tif")
BLANTYRE_BOUNDS = (34.963576, -15.891652, 35.125586, -15.697246)
EXPECTED_PIXEL_SIZE_DEGREES = 3 / 3600
PIXEL_SIZE_TOLERANCE = 1e-8


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    sidecar = OUTPUT.with_suffix(OUTPUT.suffix + ".json")
    if OUTPUT.exists() or sidecar.exists():
        raise FileExistsError(
            f"Output already exists: {OUTPUT}. Move it aside before reacquiring."
        )

    temporary_path: Path | None = None
    try:
        request = Request(SOURCE_URL, headers={"User-Agent": "UrbanHeatIntelligence/1.0"})
        with urlopen(request, timeout=180) as response:
            content_type = response.headers.get("Content-Type", "").split(";", 1)[0]
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=OUTPUT.parent, prefix=".worldpop-", delete=False
            ) as temporary:
                temporary_path = Path(temporary.name)
                while chunk := response.read(1024 * 1024):
                    temporary.write(chunk)
                temporary.flush()
                os.fsync(temporary.fileno())

        with temporary_path.open("rb") as stream:
            signature = stream.read(4)
        if signature not in {b"II*\\x00", b"MM\\x00*", b"II+\\x00", b"MM\\x00+"}:
            raise ValueError("Downloaded file does not have a valid TIFF signature")
        if temporary_path.stat().st_size < 1024:
            raise ValueError("Downloaded raster is unexpectedly small")

        with rasterio.open(temporary_path) as dataset:
            if dataset.crs is None or dataset.crs.to_epsg() != 4326:
                raise ValueError(f"Expected EPSG:4326, received {dataset.crs}")
            if dataset.count != 1:
                raise ValueError(f"Expected one population band, received {dataset.count}")
            if dataset.width <= 0 or dataset.height <= 0:
                raise ValueError("Raster dimensions are invalid")
            pixel_x = abs(dataset.transform.a)
            pixel_y = abs(dataset.transform.e)
            if (
                abs(pixel_x - EXPECTED_PIXEL_SIZE_DEGREES) > PIXEL_SIZE_TOLERANCE
                or abs(pixel_y - EXPECTED_PIXEL_SIZE_DEGREES) > PIXEL_SIZE_TOLERANCE
            ):
                raise ValueError(
                    "Raster grid is not the expected 3-arc-second (~100 m) product: "
                    f"{pixel_x}, {pixel_y}"
                )
            left, bottom, right, top = dataset.bounds
            west, south, east, north = BLANTYRE_BOUNDS
            if not (left <= west and bottom <= south and right >= east and top >= north):
                raise ValueError(
                    "Raster does not fully cover the provisional Blantyre extent: "
                    f"raster={dataset.bounds}, study_area={BLANTYRE_BOUNDS}"
                )
            values = dataset.read(1, masked=True)
            if values.count() == 0:
                raise ValueError("Raster contains no unmasked population cells")
            if (values.compressed() < 0).any():
                raise ValueError("Population raster contains negative unmasked values")
            raster_metadata = {
                "driver": dataset.driver,
                "width": dataset.width,
                "height": dataset.height,
                "band_count": dataset.count,
                "crs": dataset.crs.to_string(),
                "bounds": [left, bottom, right, top],
                "transform": list(dataset.transform)[:6],
                "pixel_size_degrees": [pixel_x, pixel_y],
                "nodata": dataset.nodata,
                "dtype": dataset.dtypes[0],
                "valid_cell_count": int(values.count()),
                "minimum_population_per_pixel": float(values.min()),
                "maximum_population_per_pixel": float(values.max()),
            }

        digest = sha256_file(temporary_path)
        metadata = {
            "dataset_id": "worldpop-malawi-2024-constrained-100m-r2025a-v1",
            "title": "Malawi, Spatial Distribution of Population in 2024",
            "provider": "WorldPop, University of Southampton",
            "source_url": SOURCE_URL,
            "catalogue_url": "https://hub.worldpop.org/geodata/summary?id=74254",
            "doi": "10.5258/SOTON/WP00839",
            "data_year": 2024,
            "release": "R2025A",
            "version": "v1",
            "status": "alpha",
            "population_layer": "constrained population count",
            "units": "people per pixel",
            "nominal_resolution": "3 arc-seconds (~100 m at the equator)",
            "licence": "CC BY 4.0",
            "retrieved_at_utc": datetime.now(UTC).isoformat(),
            "http_content_type": content_type,
            "file_bytes": temporary_path.stat().st_size,
            "file_sha256": digest,
            "raster_validation": raster_metadata,
            "study_area_check": {
                "boundary_reference": "World Bank Blantyre 2018 provisional extent",
                "boundary_bounds_epsg4326": list(BLANTYRE_BOUNDS),
                "coverage": "full bounding-box coverage verified",
                "authority_warning": (
                    "This check uses the provisional 26-polygon World Bank extent. "
                    "It does not establish official ward boundaries."
                ),
            },
            "interpretation": (
                "Modelled population estimates, not census counts or real-time "
                "population. R2025A is an alpha release."
            ),
            "attribution": (
                "Bondarenko et al. (2025), WorldPop Global Demographic Data Project, "
                "R2025A v1, DOI:10.5258/SOTON/WP00839."
            ),
        }
        temporary_sidecar = sidecar.with_name(f".{sidecar.name}.tmp")
        temporary_sidecar.write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\\n",
            encoding="utf-8",
        )
        os.replace(temporary_path, OUTPUT)
        temporary_path = None
        os.replace(temporary_sidecar, sidecar)
        print(json.dumps({"raster": str(OUTPUT), "metadata": str(sidecar), **metadata}, indent=2))
        return 0
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
