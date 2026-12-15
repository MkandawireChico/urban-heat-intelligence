# Multi-year Landsat surface-temperature trend screening

The trend engine fits a per-pixel ordinary least-squares line across annual, season-matched Landsat surface-temperature composites.

## Manifest

Create a JSON manifest alongside the annual composite rasters:

```json
{
  "periods": [
    {
      "year": 2019,
      "start_date": "2019-06-01",
      "end_date": "2019-08-31",
      "lst_path": "lst_2019.tif",
      "count_path": "lst_2019_count.tif"
    },
    {
      "year": 2020,
      "start_date": "2020-06-01",
      "end_date": "2020-08-31",
      "lst_path": "lst_2020.tif",
      "count_path": "lst_2020_count.tif"
    },
    {
      "year": 2021,
      "start_date": "2021-06-01",
      "end_date": "2021-08-31",
      "lst_path": "lst_2021.tif",
      "count_path": "lst_2021_count.tif"
    }
  ]
}
```

Paths are resolved relative to the manifest. Optional `lst_sha256` and `count_sha256` values enforce expected checksums. Annual LST rasters must be tagged as Celsius satellite land-surface temperature. Every LST and observation-count raster must use the same exact grid.

## Run

```bash
heatadapt-trend-lst   annual-periods.json   lst_trend_celsius_per_year.tif   valid_year_count.tif   trend_r_squared.tif   --minimum-observations 3   --minimum-years 4
```

Each year contributes one composite value at a pixel only when the observation-count raster meets the specified threshold. A slope is emitted only where at least the specified number of years are valid. The three outputs contain linear slope in degrees Celsius per year, valid annual-period count and R-squared for the fitted line. Missing or insufficiently supported pixels remain NoData. The count raster uses zero for pixels without a valid trend and an internal mask to distinguish them from valid estimates.

The model is descriptive ordinary least squares. R-squared describes fit, not statistical significance or confidence. The engine does not calculate p-values, confidence intervals, autocorrelation corrections, breakpoints or climate attribution. A minimum of three years is a technical floor, not a recommendation for a defensible climate trend. Longer, consistently processed time series are preferable.

All periods must use identical start and end month/day boundaries and be ordered by ascending year. Matching only the set of months is insufficient. This reduces seasonal mismatch but does not remove interannual weather variability, atmospheric effects, sensor differences, changing land cover or spatially patterned cloud masking. Review annual scene selection, QA, processing level, observation support and sensor harmonisation before interpreting slopes.

Landsat surface temperature is not air temperature, indoor temperature or personal heat exposure. The trend output does not establish intervention effects, health outcomes or ward-level heat risk. Do not describe a fitted slope as urban warming without an appropriate study design and independent validation.

Existing output files are protected unless `--force` is supplied. A non-empty result is marked `review_required`, not scientifically approved. No Blantyre trend has been calculated without real, validated annual observations.
