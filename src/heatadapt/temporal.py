"""Auditable comparison of two season-matched Landsat LST period composites."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import rasterio  # type: ignore[import-untyped]


def _sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _period(start: str, end: str, label: str) -> dict[str, Any]:
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError as error:
        raise ValueError("Period dates must use ISO YYYY-MM-DD format") from error
    if last < first:
        raise ValueError(f"Period {label!r} end date precedes start date")
    months = sorted(
        {
            month
            for year in range(first.year, last.year + 1)
            for month in range(1, 13)
            if (year, month) >= (first.year, first.month)
            and (year, month) <= (last.year, last.month)
        }
    )
    return {
        "label": label,
        "start_date": first.isoformat(),
        "end_date": last.isoformat(),
        "months": months,
    }


def compare_lst_periods(
    baseline_lst: str | Path,
    baseline_count: str | Path,
    comparison_lst: str | Path,
    comparison_count: str | Path,
    output_delta: str | Path,
    *,
    baseline_start: str,
    baseline_end: str,
    comparison_start: str,
    comparison_end: str,
    minimum_observations: int,
    baseline_label: str = "baseline",
    comparison_label: str = "comparison",
    force: bool = False,
) -> dict[str, Any]:
    """Write comparison-minus-baseline Celsius LST delta on an identical grid.

    Both periods must cover the same calendar months and must not overlap.
    Pixels are compared only where both period composites meet the explicit
    valid-observation count threshold.
    """
    if (
        not baseline_label.strip()
        or not comparison_label.strip()
        or baseline_label == comparison_label
    ):
        raise ValueError("Period labels must be non-empty and distinct")
    baseline = _period(baseline_start, baseline_end, baseline_label)
    comparison = _period(comparison_start, comparison_end, comparison_label)
    if not (
        baseline["end_date"] < comparison["start_date"]
        or comparison["end_date"] < baseline["start_date"]
    ):
        raise ValueError("Comparison periods must not overlap")
    if baseline["months"] != comparison["months"]:
        raise ValueError(
            "Periods must cover the same calendar months to limit seasonal confounding"
        )
    if minimum_observations < 1:
        raise ValueError("minimum_observations must be at least 1")

    paths = [Path(baseline_lst), Path(baseline_count), Path(comparison_lst), Path(comparison_count)]
    output = Path(output_delta)
    if output.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite existing output: {output}")
    if output.resolve() in {path.resolve() for path in paths}:
        raise ValueError("Delta output must differ from all input rasters")
    if len({path.resolve() for path in paths}) != len(paths):
        raise ValueError("Input raster paths must be unique")

    output.parent.mkdir(parents=True, exist_ok=True)
    valid_pixels = 0
    baseline_only = 0
    comparison_only = 0
    insufficient_both = 0
    minimum_delta: float | None = None
    maximum_delta: float | None = None
    with (
        rasterio.open(paths[0]) as base,
        rasterio.open(paths[1]) as base_count,
        rasterio.open(paths[2]) as comp,
        rasterio.open(paths[3]) as comp_count,
    ):
        datasets = (base, base_count, comp, comp_count)
        reference = (base.width, base.height, base.crs, base.transform)
        for dataset in datasets:
            if dataset.count != 1 or dataset.crs is None or dataset.nodata is None:
                raise ValueError("All period and count rasters require one band, CRS and NoData")
            if (dataset.width, dataset.height, dataset.crs, dataset.transform) != reference:
                raise ValueError("All period and count rasters must share an exact grid")
        for dataset in (base, comp):
            tags = dataset.tags(1)
            if (
                tags.get("units") != "degrees_Celsius"
                or tags.get("quantity") != "satellite_land_surface_temperature"
            ):
                raise ValueError(
                    "Period composites must be tagged as Celsius satellite land-surface temperature"
                )
        profile = base.profile.copy()
        profile.update(
            driver="GTiff",
            count=1,
            dtype="float32",
            nodata=-9999.0,
            compress="deflate",
            predictor=3,
        )
        with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
            with rasterio.open(output, "w", **profile) as destination:
                for _, window in base.block_windows(1):
                    b = base.read(1, window=window, masked=True)
                    c = comp.read(1, window=window, masked=True)
                    bn = base_count.read(1, window=window, masked=True)
                    cn = comp_count.read(1, window=window, masked=True)
                    bv = np.asarray(b.data, dtype=np.float32)
                    cv = np.asarray(c.data, dtype=np.float32)
                    bnv = np.asarray(bn.data)
                    cnv = np.asarray(cn.data)
                    bvalid = (
                        ~np.ma.getmaskarray(b)
                        & np.isfinite(bv)
                        & ~np.ma.getmaskarray(bn)
                        & (bnv >= minimum_observations)
                    )
                    cvalid = (
                        ~np.ma.getmaskarray(c)
                        & np.isfinite(cv)
                        & ~np.ma.getmaskarray(cn)
                        & (cnv >= minimum_observations)
                    )
                    accepted = bvalid & cvalid
                    delta = np.full(bv.shape, -9999.0, dtype=np.float32)
                    delta[accepted] = cv[accepted] - bv[accepted]
                    destination.write(delta, 1, window=window)
                    destination.write_mask(accepted.astype(np.uint8) * 255, window=window)
                    values = delta[accepted]
                    valid_pixels += int(accepted.sum())
                    baseline_only += int((bvalid & ~cvalid).sum())
                    comparison_only += int((~bvalid & cvalid).sum())
                    insufficient_both += int((~bvalid & ~cvalid).sum())
                    if values.size:
                        low, high = float(values.min()), float(values.max())
                        minimum_delta = low if minimum_delta is None else min(minimum_delta, low)
                        maximum_delta = high if maximum_delta is None else max(maximum_delta, high)
                destination.update_tags(
                    1,
                    units="degrees_Celsius",
                    quantity="satellite_land_surface_temperature_difference",
                    direction="comparison_minus_baseline",
                    baseline_period=json.dumps(baseline, sort_keys=True),
                    comparison_period=json.dumps(comparison, sort_keys=True),
                    minimum_observations=str(minimum_observations),
                    baseline_lst_sha256=_sha256(paths[0]),
                    baseline_count_sha256=_sha256(paths[1]),
                    comparison_lst_sha256=_sha256(paths[2]),
                    comparison_count_sha256=_sha256(paths[3]),
                    interpretation="Descriptive difference in season-matched satellite land-surface temperature composites; not a trend or causal cooling estimate",
                )
    total = base.width * base.height
    return {
        "record_type": "season_matched_lst_period_comparison",
        "status": "review_required" if valid_pixels else "hold",
        "baseline_period": baseline,
        "comparison_period": comparison,
        "direction": "comparison_minus_baseline",
        "minimum_observations_per_period_pixel": minimum_observations,
        "grid": {
            "crs": str(base.crs),
            "width": base.width,
            "height": base.height,
            "transform": list(base.transform),
        },
        "valid_comparison_pixels": valid_pixels,
        "valid_comparison_fraction": valid_pixels / total if total else 0.0,
        "baseline_only_support_pixels": baseline_only,
        "comparison_only_support_pixels": comparison_only,
        "insufficient_support_both_periods_pixels": insufficient_both,
        "minimum_delta_celsius": minimum_delta,
        "maximum_delta_celsius": maximum_delta,
        "output": str(output),
        "output_sha256": _sha256(output),
        "input_sha256": {path.name: _sha256(path) for path in paths},
        "limitations": [
            "Same calendar months reduce seasonal mismatch but do not remove interannual weather variability.",
            "The result is a descriptive difference, not a long-term trend, climate attribution or causal intervention effect.",
            "Landsat surface temperature is not air temperature, indoor temperature or personal heat exposure.",
            "Only pixels meeting the valid-observation threshold in both periods are compared; spatially uneven missingness can bias interpretation.",
            "Sensor, processing, atmospheric, land-cover and acquisition-condition differences require separate review.",
            "NoData and insufficient support are excluded, not interpreted as zero temperature.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline-lst", "baseline-count", "comparison-lst", "comparison-count", "output"):
        parser.add_argument(name)
    for name in ("baseline-start", "baseline-end", "comparison-start", "comparison-end"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--minimum-observations", type=int, required=True)
    parser.add_argument("--baseline-label", default="baseline")
    parser.add_argument("--comparison-label", default="comparison")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = compare_lst_periods(
            args.baseline_lst,
            args.baseline_count,
            args.comparison_lst,
            args.comparison_count,
            args.output,
            baseline_start=args.baseline_start,
            baseline_end=args.baseline_end,
            comparison_start=args.comparison_start,
            comparison_end=args.comparison_end,
            minimum_observations=args.minimum_observations,
            baseline_label=args.baseline_label,
            comparison_label=args.comparison_label,
            force=args.force,
        )
    except (OSError, ValueError) as error:
        parser.exit(1, f"Temporal comparison failed: {error}\n")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "review_required" else 1


if __name__ == "__main__":
    raise SystemExit(main())
