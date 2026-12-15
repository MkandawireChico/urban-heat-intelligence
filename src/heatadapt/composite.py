"""Create a provenance-rich median composite from quality-masked rasters."""

from __future__ import annotations

import contextlib
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]

from heatadapt.raster import OUTPUT_NODATA


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def median_composite(
    input_paths: Sequence[str | Path],
    output_path: str | Path,
    observation_count_path: str | Path,
    *,
    minimum_observations: int = 1,
) -> dict[str, Any]:
    """Write a per-pixel median and valid-observation count using bounded memory.

    Inputs must already be quality-masked, single-band rasters with identical
    dimensions, CRS and affine transform. Each input must declare NoData.
    Pixels with fewer than minimum_observations remain NoData in the median;
    the companion count raster retains their actual valid-observation count.
    """
    if len(input_paths) < 2:
        raise ValueError("At least two input rasters are required")
    if len(input_paths) > np.iinfo(np.uint16).max:
        raise ValueError("At most 65,535 input rasters are supported")
    if not 1 <= minimum_observations <= len(input_paths):
        raise ValueError("minimum_observations must be between 1 and input count")

    sources = [Path(path) for path in input_paths]
    median_path = Path(output_path)
    count_path = Path(observation_count_path)
    destinations = {median_path.resolve(), count_path.resolve()}
    if len(destinations) != 2:
        raise ValueError("Median and observation-count outputs must differ")
    if destinations.intersection(path.resolve() for path in sources):
        raise ValueError("Output paths must differ from every input path")
    if len({path.resolve() for path in sources}) != len(sources):
        raise ValueError("Input raster paths must be unique")

    provenance: list[dict[str, str]] = []
    with rasterio.open(sources[0]) as first:
        _validate_source(first, sources[0])
        reference_profile = first.profile.copy()
        reference_band_tags = first.tags(1)
        reference_grid = (first.width, first.height, first.crs, first.transform)
        for source_path in sources:
            with rasterio.open(source_path) as dataset:
                _validate_source(dataset, source_path)
                candidate_grid = (
                    dataset.width,
                    dataset.height,
                    dataset.crs,
                    dataset.transform,
                )
                if candidate_grid != reference_grid:
                    raise ValueError(
                        f"Input raster {source_path} does not match the reference grid"
                    )
                provenance.append(
                    {
                        "file": source_path.name,
                        "sha256": _sha256(source_path),
                        "acquired_at": dataset.tags().get("acquired_at", "not_recorded"),
                        "source_scene_id": dataset.tags().get(
                            "source_scene_id", "not_recorded"
                        ),
                    }
                )

    profile = reference_profile.copy()
    profile.update(
        driver="GTiff",
        count=1,
        dtype="float32",
        nodata=OUTPUT_NODATA,
        compress="deflate",
        predictor=3,
    )
    count_profile = profile.copy()
    count_profile.update(dtype="uint16", nodata=0, predictor=2)
    median_path.parent.mkdir(parents=True, exist_ok=True)
    count_path.parent.mkdir(parents=True, exist_ok=True)

    valid_pixels = 0
    insufficient_observation_pixels = 0
    zero_observation_pixels = 0
    minimum_median: float | None = None
    maximum_median: float | None = None
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
        with (
            rasterio.open(median_path, "w", **profile) as median_dst,
            rasterio.open(count_path, "w", **count_profile) as count_dst,
            rasterio.open(sources[0]) as reference,
            contextlib.ExitStack() as stack,
        ):
            datasets = [stack.enter_context(rasterio.open(path)) for path in sources]
            for _, window in reference.block_windows(1):
                arrays = [_read_valid(dataset, window) for dataset in datasets]
                stack_array = np.ma.stack(arrays)
                counts = np.ma.count(stack_array, axis=0).astype(np.uint16)
                median_values = np.ma.median(stack_array, axis=0)  # type: ignore[no-untyped-call]
                accepted = counts >= minimum_observations
                median = median_values.filled(OUTPUT_NODATA).astype(np.float32)
                median[~accepted] = OUTPUT_NODATA
                median_dst.write(median, 1, window=window)
                median_dst.write_mask(
                    accepted.astype(np.uint8) * 255, window=window
                )
                count_dst.write(counts, 1, window=window)
                count_dst.write_mask(
                    (counts > 0).astype(np.uint8) * 255, window=window
                )
                valid_values = median[accepted]
                valid_pixels += int(accepted.sum())
                insufficient_observation_pixels += int((~accepted).sum())
                zero_observation_pixels += int((counts == 0).sum())
                if valid_values.size:
                    block_minimum = float(valid_values.min())
                    block_maximum = float(valid_values.max())
                    minimum_median = (
                        block_minimum
                        if minimum_median is None
                        else min(minimum_median, block_minimum)
                    )
                    maximum_median = (
                        block_maximum
                        if maximum_median is None
                        else max(maximum_median, block_maximum)
                    )

            provenance_json = json.dumps(
                provenance, sort_keys=True, separators=(",", ":")
            )
            common_tags = {
                **{
                    key: reference_band_tags[key]
                    for key in ("units", "quantity", "source_product")
                    if key in reference_band_tags
                },
                "statistic": "per_pixel_median",
                "input_count": str(len(sources)),
                "minimum_observations": str(minimum_observations),
                "processing_mode": "native_block_windows",
                "input_provenance_json": provenance_json,
                "interpretation": (
                    "Median of supplied valid indicator observations; "
                    "not a temporally harmonised or causal cooling estimate"
                ),
            }
            median_dst.update_tags(1, **common_tags)
            count_dst.update_tags(
                1,
                quantity="valid_observation_count",
                input_count=str(len(sources)),
                minimum_observations=str(minimum_observations),
                processing_mode="native_block_windows",
                input_provenance_json=provenance_json,
            )

    total_pixels = reference_profile["width"] * reference_profile["height"]
    return {
        "median_output": str(median_path),
        "observation_count_output": str(count_path),
        "input_count": len(sources),
        "minimum_observations": minimum_observations,
        "valid_pixels": valid_pixels,
        "insufficient_observation_pixels": insufficient_observation_pixels,
        "zero_observation_pixels": zero_observation_pixels,
        "valid_fraction": valid_pixels / total_pixels if total_pixels else 0.0,
        "minimum_median": (
            minimum_median if minimum_median is not None else float("nan")
        ),
        "maximum_median": (
            maximum_median if maximum_median is not None else float("nan")
        ),
        "input_provenance": provenance,
        "processing_mode": "native_block_windows",
    }

def _validate_source(dataset: Any, path: Path) -> None:
    if dataset.count != 1:
        raise ValueError(f"Input raster {path} must contain exactly one band")
    if dataset.crs is None:
        raise ValueError(f"Input raster {path} must declare a CRS")
    if dataset.nodata is None:
        raise ValueError(
            f"Input raster {path} must declare nodata; do not infer missing values"
        )


def _read_valid(dataset: Any, window: Any) -> np.ma.MaskedArray:
    band = dataset.read(1, window=window, masked=True)
    values = np.asarray(band.data, dtype=np.float32)
    mask = np.ma.getmaskarray(band) | ~np.isfinite(values)
    return np.ma.array(values, mask=mask)
