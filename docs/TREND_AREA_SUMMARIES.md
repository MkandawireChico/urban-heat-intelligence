# Planning-area summaries of multi-year Landsat trends

The area summariser converts the per-pixel trend products into transparent summaries for a polygon layer. It does not calculate a new trend. It summarises the slope, valid-year count and R-squared rasters produced by `heatadapt-trend-lst`.

## Command

```bash
heatadapt-summarise-lst-trends   lst_trend_celsius_per_year.tif   valid_year_count.tif   trend_r_squared.tif   approved_areas.geojson   --id-field ward_code   --minimum-years 4   --minimum-valid-fraction 0.8   --json-output reports/area-trend-summary.json   --csv-output reports/area-trend-summary.csv
```

The minimum valid fraction is an explicit analyst choice. Each polygon reports the number of cell centres inside its boundary, the number with valid slope and support from at least the requested number of years, and the resulting valid-trend fraction. Slope summaries include mean, median, 10th and 90th percentiles, mean R-squared and counts of positive, negative and near-zero slopes. The near-zero threshold is configurable and defaults to 0.01 degrees Celsius per year. This is a classification threshold, not a scientific significance threshold.

NoData pixels remain outside the valid-trend numerator. The denominator is the number of raster cell centres inside the polygon, not the polygon's continuous area. Polygons with no raster support or no valid trends are reported separately. Low coverage is flagged rather than hidden.

All three trend rasters must share the exact same grid and carry expected measurement tags. The boundary must have a CRS, valid Polygon or MultiPolygon geometry and unique non-null IDs. Geometry is transformed in memory to the raster CRS. The original boundary file is not changed.

## Interpretation

These are summaries of descriptive OLS slopes. R-squared is not a significance test, and the summary does not calculate confidence intervals or adjust for spatial autocorrelation. Area means can hide within-area variation, so inspect medians, quantiles and pixel-level maps alongside the summary.

Coverage is raster support, not population coverage. It does not establish who experienced heat. Landsat surface temperature is not air temperature, indoor temperature or personal heat exposure. The output does not support causal claims about urban warming, adaptation interventions or health outcomes.

Use an authoritative, reviewed boundary version and record its provenance. A provisional boundary should not be presented as legally authoritative. Outputs are marked for review, not policy approval.


The report also computes each polygon's area-weighted intersection with the raster footprint in EPSG:6933. A polygon partly outside the raster receives `partial_raster_footprint`; an entirely unsupported polygon receives `outside_raster`. This geometric footprint fraction is distinct from the cell-centre valid-trend fraction. Neither is population coverage.
