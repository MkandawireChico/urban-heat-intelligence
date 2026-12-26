# Planning-area analytical screening dataset

Compile a single planning-area JSON and CSV dataset after the analysis-grid readiness checks pass review or require further review. The compiler stops on an overall spatial `hold`.

```bash
heatadapt-compile-planning-area-dataset \
  analysis_grid.tif planning_areas.geojson population_aligned.tif population_aligned.tif.json \
  lst_aggregated.tif lst_aggregated.tif.json lst_valid_fraction.tif \
  --id-field area_code \
  --json-output reports/planning-area-screening.json \
  --csv-output reports/planning-area-screening.csv
```

The compiler re-runs checksum and exact-grid readiness checks, then calculates descriptive population, unweighted Landsat LST and population-weighted LST summaries for each polygon. It joins records by the declared unique planning-area identifier, not row order. Outputs include data year, units, valid pixel counts, missingness statuses, source-support fractions and source checksums.

The JSON includes the full readiness assessment and file provenance. The CSV contains one row per planning area and a compact set of joined indicators. Missing numeric values are written as null in JSON and empty fields in CSV. Valid zero population remains a numeric zero.

Statuses are screening labels. `ready_for_review` means inputs have spatial support and matching provenance, not that the indicators are scientifically approved. A `review_required` result retains the dataset for review but the command exits non-zero. A `hold` prevents compilation.

The output does not infer air temperature, indoor temperature, personal exposure, heat-health risk, mortality, intervention effectiveness or causal cooling. Population values are modelled estimates. Landsat values are satellite land-surface temperature. Population-weighted LST is a spatial screening indicator, not an individual exposure estimate. Cell-centre inclusion does not allocate partial cells. Missingness may be spatially patterned.

Review source authority, temporal comparability, boundary fitness, measurement validity, uncertainty and local relevance before using the dataset in planning or publication. Supplied polygons are treated as planning areas. Ward status is not inferred from labels or feature count. Do not treat a CSV as a validated ward ranking.
