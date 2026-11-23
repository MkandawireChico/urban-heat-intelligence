# Analysis-grid readiness assessment

The readiness assessment checks whether a prepared analysis grid, boundary, sum-aligned population raster and average-aggregated Landsat LST raster are spatially compatible and retain matching provenance.

Example:

```bash
heatadapt-assess-analysis-readiness \
  analysis_grid.tif wards.geojson population_aligned.tif population_aligned.tif.json \
  lst_aggregated.tif lst_aggregated.tif.json lst_aggregated_valid_fraction.tif \
  --id-field ward_code --output readiness.json
```

The command verifies:
- Exact CRS, dimensions and affine-transform equality between the grid, population, LST and LST support-fraction rasters.
- Population output checksum and target-grid checksum against its sidecar.
- LST output, support-fraction and target-grid checksums against its sidecar.
- Required population, temperature and support-fraction unit tags.
- Boundary geometry, identifiers and CRS.
- Per-area valid population cells, valid LST cells and valid source-pixel support, using cell-centre inclusion.
- Valid zero-population cells remain distinct from NoData.

Statuses are deliberately conservative. `hold` means no usable spatial support for an area or all areas. `review_required` means at least one area has incomplete support. `ready_for_review` means every area has some valid population and LST cells. It does not mean approved for analysis.

The report is not an analytical result. It does not calculate heat exposure, population-weighted temperature, equity, health risk, intervention effects or causal cooling. It does not establish source authority, positional accuracy, temporal comparability, representativeness or scientific fitness. A reviewer must assess those matters separately.

Cell counts are spatial support diagnostics, not population coverage. LST source-valid fractions describe the share of source pixel support with valid observations, not cloud-free seasonal representativeness. NoData is never converted to zero.
