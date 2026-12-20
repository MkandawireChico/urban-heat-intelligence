# Manually reviewed Landsat median composite

Build a per-pixel median composite only after reviewing the scene-quality report. The command requires an explicit manual-review confirmation. It refuses a report on hold, a grid mismatch, missing rasters or checksum changes.

## Run

```powershell
heatadapt-build-reviewed-landsat-composite --quality-report data/processed/landsat_scene_quality_2025.json --median-output data/processed/blantyre_lst_median_2025.tif --observation-count-output data/processed/blantyre_lst_observation_count_2025.tif --report-output data/processed/blantyre_lst_median_2025.json --minimum-observations 2 --confirm-manual-review
```

The operator must first review scene acquisition dates, platform, cloud percentage, valid-pixel fractions, uncertainty thresholds, grid compatibility and seasonal comparability. The confirmation flag records the operator's explicit decision to proceed. It does not certify the quality of the review.

## Outputs

- Median Celsius LST GeoTIFF.
- Valid observation-count GeoTIFF.
- JSON report with quality-report checksum, input scene provenance, input raster checksums, support threshold and composite statistics.

Pixels with fewer than the configured minimum valid observations remain NoData in the median. The count raster retains the actual number of valid scene observations.

## Interpretation limits

- The composite is a median of supplied QA-masked satellite LST observations.
- A shared grid does not establish seasonal comparability or sensor harmonisation.
- The composite is not a seasonal climatology unless acquisition timing supports that interpretation.
- The result is not air temperature, indoor temperature or personal heat exposure.
- The result does not estimate intervention cooling, causal effects or clinical heat risk.
- The composite remains review-required until scientific and geographic approval.
