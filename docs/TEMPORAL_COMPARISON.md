# Season-matched Landsat temperature comparison

Use `heatadapt-compare-lst-periods` to compare two independently prepared Landsat surface-temperature composites on the same exact analysis grid.

```bash
heatadapt-compare-lst-periods \
  baseline_lst.tif baseline_observation_count.tif \
  comparison_lst.tif comparison_observation_count.tif \
  comparison_minus_baseline.tif \
  --baseline-start 2020-06-01 --baseline-end 2020-08-31 \
  --comparison-start 2024-06-01 --comparison-end 2024-08-31 \
  --minimum-observations 3 \
  --baseline-label 2020_dry_season \
  --comparison-label 2024_dry_season
```

The engine requires:
- Identical CRS, dimensions and affine transform for both composites and both observation-count rasters.
- Explicit Celsius and satellite land-surface temperature tags on both composites.
- Non-overlapping date windows covering the same calendar months.
- An analyst-selected minimum valid observation count for each period and pixel.
- Distinct input and output files.

The output is comparison minus baseline. Positive values indicate a higher satellite surface-temperature value in the comparison composite. Negative values indicate a lower value. Pixels are retained only where both periods meet the observation threshold. The report records joint support, period-only support, input/output checksums, date windows, grid metadata and descriptive minimum/maximum differences.

Same-month comparison reduces seasonal mismatch. It does not remove interannual weather variability, atmospheric differences, sensor effects, land-cover changes, acquisition-time differences or uneven cloud masking. The output is a descriptive difference, not a long-term trend, climate attribution or intervention effect. A pair of period composites does not establish a temporal trend. Use multiple comparable years and a separately specified statistical design for trend analysis.

Landsat measures satellite land-surface temperature, not air temperature, indoor temperature or personal heat exposure. A cooler or warmer surface difference does not prove a cooling intervention caused the change. Review scene selection, processing level, QA, valid-observation counts, spatial coverage and boundary/grid provenance before interpretation.

The command exits non-zero when no pixels meet joint support. A non-empty result is marked `review_required`, not scientifically approved.
