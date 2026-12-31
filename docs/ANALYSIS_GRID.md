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


## Frozen Blantyre city-wide screening grid, 31 December 2026

Phase 2 Prompt 6 freezes a common projected grid for reproducible city-wide screening. This is a project processing decision, not a declaration of legal boundary authority.

### Frozen geography

- Source: World Bank Malawi City Extents, dataset 0042046, Blantyre City layer.
- Source archive SHA-256: `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`.
- Analysis boundary: preserved 26-feature polygon GeoJSON.
- GeoJSON SHA-256: `16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291`.
- Stable identifier: `CODE`, 26 unique values.
- Classification: 26 provisional planning areas.
- Dissolved union area in EPSG:32736: 236.3804388 km².

The 23 NSO 2018 census wards remain a separate statistical reference geography. No crosswalk, population join, population allocation or replacement of the 26 planning areas is approved. The 2018 World Bank outline is not confirmed as the current legal or planning boundary.

### Frozen grid specification

| Parameter | Frozen value |
|---|---|
| CRS | EPSG:32736, WGS 84 / UTM zone 36S |
| Cell size | 100 m × 100 m |
| Origin | X = 0 m, Y = 0 m |
| Alignment | North-up, outward snapped to 100 m multiples |
| Buffer | 0 m |
| Bounds | 710300, 8241900, 727800, 8263500 |
| Width × height | 175 × 216 |
| Rectangular template cells | 37,800 |
| Inside-mask cells | 23,636 |
| Approximate mask cell area | 236.36 km² |

The 100 m nominal target is selected because WorldPop 2024 R2025A v1 is the coarsest core input at 3 arc-seconds, approximately 100 m. The WorldPop source grid is geographic and its cell dimensions vary with latitude. The 100 m projected target is not exactly congruent with the source cells and does not imply 100 m thematic or positional accuracy.

### Separate mask

The grid template covers the full rectangular extent. It contains constant marker values and is not an observation. A separate binary mask identifies cells whose centres fall inside the dissolved union of the 26 planning areas. The rasterisation uses `all_touched=false`. Cells outside the polygon union are 0; cells inside are 1.

### Resampling policy

- WorldPop population counts: use conservative area-weighted remapping where source cells cross target cells; preserve totals over the same valid footprint. Do not use bilinear interpolation on counts.
- Continuous Landsat LST and Sentinel-2 NDVI: use valid-pixel-aware area-weighted aggregation or averaging; propagate NoData and record valid source-pixel fraction.
- ESA WorldCover classes: calculate class area fractions or use a documented majority class with tie handling. Do not bilinearly interpolate class codes.
- QA flags and masks: use nearest-neighbour or conservative logical aggregation appropriate to each flag.

These are processing rules for subsequent raster harmonisation. They do not claim that all source rasters have passed coverage or analytical-readiness review.

### Reproducibility outputs

- `scripts/freeze_blantyre_analysis_grid.py`: verifies the exact boundary checksum and creates the grid and mask.
- `tests/test_phase2_prompt6_grid_freeze.py`: four isolated regression checks.
- `.github/workflows/phase2-analysis-geography-grid-freeze.yml`: hosted reproducibility workflow.
- `data/reference/phase2_prompt6_analysis_geography_grid_freeze.json`: frozen decision and checksums.
- Workflow run: `52949970471`.
- Artifact: `phase2-prompt6-frozen-grid-and-mask`.

The GeoTIFF outputs are preserved as a workflow artifact rather than committed as binary files to Git. Rebuild them from the pinned boundary and script when needed. Do not change the CRS, resolution, origin, mask rule or boundary checksum silently. Any future change requires a new versioned grid decision and regeneration of dependent raster products.
