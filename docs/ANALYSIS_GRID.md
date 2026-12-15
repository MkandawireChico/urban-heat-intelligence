# Reproducible analysis-grid templates

Use `heatadapt-create-analysis-grid` to create a shared projected grid from an explicitly selected polygon boundary.

```bash
heatadapt-create-analysis-grid \
  data/boundaries/approved_study_area.geojson \
  data/processed/analysis_grid_100m.tif \
  --crs EPSG:32736 \
  --resolution-m 100 \
  --origin-x 0 \
  --origin-y 0
```

The CRS, resolution, origin and optional buffer are explicit inputs. The command rejects geographic CRSs and projected CRSs whose horizontal axes are not measured in metres. It validates polygon geometry, dissolves the supplied features, transforms the union to the selected CRS and snaps the outer bounds outward to the declared origin and resolution. This ensures the complete transformed boundary extent fits inside the grid.

The output GeoTIFF is a grid template. Its constant value of 1 is a template marker, not a heat, population or other measurement. Its tags identify the file as `analysis_grid_template_only`. The adjacent JSON sidecar records the source boundary checksum, output checksum, dissolved geometry checksum, CRS, resolution, origin, bounds, dimensions and limitations.

The grid is not clipped to the study polygon. Cells outside irregular polygon edges remain in the rectangular grid extent. Downstream processing must apply the approved study-area geometry where appropriate.

For Blantyre, EPSG:32736 is a candidate local projected CRS, not an automatic endorsement. Confirm the CRS and resolution against the approved boundary, study scale, source raster resolutions and research question before analysis. A 100 m grid is an example only. Do not use a finer target grid than the coarsest source data support. WorldPop population counts and Landsat temperature require different aggregation methods even when they share the same target grid.

Example with an explicitly justified processing buffer:

```bash
heatadapt-create-analysis-grid boundary.geojson grid_100m.tif \
  --crs EPSG:32736 --resolution-m 100 --buffer-m 300
```

A buffer changes the analysis extent. Record the reason in the study protocol. Existing outputs are protected unless `--force` is supplied.

This workflow creates geometry and grid metadata only. It does not validate boundary legal authority, positional accuracy, source completeness, raster coverage or analytical fitness.
