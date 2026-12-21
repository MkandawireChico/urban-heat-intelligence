"""Acquire or validate the official WorldPop Malawi 2024 100 m raster.

The raster is kept in data/raw and is not committed to Git. Run from the
repository root after installing the geo extra (rasterio). If the source host
is unreachable from this environment, download the GeoTIFF from the WorldPop
Hub in a browser and pass it with --input-file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import rasterio

SOURCE_URL = (
    "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/"
    "2024/MWI/v1/100m/constrained/mwi_pop_2024_CN_100m_R2025A_v1.tif"
)
HUB_URL = "https://hub.worldpop.org/geodata/summary?id=74254"
OUTPUT = Path("data/raw/worldpop/mwi_pop_2024_CN_100m_R2025A_v1.tif")
BLANTYRE_BOUNDS = (34.963576, -15.891652, 35.125586, -15.697246)
EXPECTED_PIXEL_SIZE_DEGREES = 3 / 3600
PIXEL_SIZE_TOLERANCE = 1e-8
TIFF_SIGNATURES = {b"II*\\x00", b"MM\\x00*", b"II+\\x00", b"MM\\x00+"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_to(path: Path, source_url: str, attempts: int = 3) -> str:
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            request = Request(
                source_url,
                headers={"User-Agent": "UrbanHeatIntelligence/1.0"},
            )
            with urlopen(request, timeout=180) as response, path.open("wb") as target:
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0]
                while chunk := response.read(1024 * 1024):
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
            return content_type
        except (URLError, TimeoutError, OSError) as exc:
            last_error = exc
            path.unlink(missing_ok=True)
            if attempt + 1 < attempts:
                time.sleep(2 ** attempt)
    raise RuntimeError(
        f"WorldPop download failed after {attempts} attempts: {last_error}. "
        f"Try downloading the GeoTIFF from {HUB_URL} in a browser, then rerun "
        "with --input-file PATH."
    ) from last_error


def validate_raster(path: Path) -> dict[str, object]:
    with path.open("rb") as stream:
        signature = stream.read(4)
    if signature not in TIFF_SIGNATURES:
        raise ValueError("Input does not have a valid TIFF signature")
    if path.stat().st_size < 1024:
        raise ValueError("Raster is unexpectedly small")

    with rasterio.open(path) as dataset:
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

        valid_count = 0
        minimum: float | None = None
        maximum: float | None = None
        for _, window in dataset.block_windows(1):
            block = dataset.read(1, window=window, masked=True)
            values = block.compressed()
            if values.size == 0:
                continue
            if (values < 0).any():
                raise ValueError("Population raster contains negative unmasked values")
            valid_count += int(values.size)
            block_min = float(values.min())
            block_max = float(values.max())
            minimum = block_min if minimum is None else min(minimum, block_min)
            maximum = block_max if maximum is None else max(maximum, block_max)

        if valid_count == 0 or minimum is None or maximum is None:
            raise ValueError("Raster contains no unmasked population cells")

        return {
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
            "valid_cell_count": valid_count,
            "minimum_population_per_pixel": minimum,
            "maximum_population_per_pixel": maximum,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-file",
        type=Path,
        help="Validate a GeoTIFF downloaded manually from the WorldPop Hub",
    )
    parser.add_argument("--source-url", default=SOURCE_URL)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    output = args.output
    sidecar = output.with_suffix(output.suffix + ".json")
    if output.exists() or sidecar.exists():
        raise FileExistsError(
            f"Output already exists: {output}. Move it aside before reacquiring."
        )
    if args.input_file is not None and not args.input_file.is_file():
        raise FileNotFoundError(args.input_file)

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=output.parent, prefix=".worldpop-", delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)

        if args.input_file is not None:
            shutil.copyfile(args.input_file, temporary_path)
            content_type = "local-file; downloaded-manually-from-worldpop-hub"
            acquisition_method = "manual_hub_download_then_local_validation"
        else:
            content_type = download_to(temporary_path, args.source_url)
            acquisition_method = "direct_http_download"

        raster_metadata = validate_raster(temporary_path)
        digest = sha256_file(temporary_path)
        file_bytes = temporary_path.stat().st_size
        metadata = {
            "dataset_id": "worldpop-malawi-2024-constrained-100m-r2025a-v1",
            "title": "Malawi, Spatial Distribution of Population in 2024",
            "provider": "WorldPop, University of Southampton",
            "source_url": args.source_url,
            "catalogue_url": HUB_URL,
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
            "acquisition_method": acquisition_method,
            "http_content_type": content_type,
            "file_bytes": file_bytes,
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
        os.replace(temporary_path, output)
        temporary_path = None
        os.replace(temporary_sidecar, sidecar)
        print(json.dumps({"raster": str(output), "metadata": str(sidecar), **metadata}, indent=2))
        return 0
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
