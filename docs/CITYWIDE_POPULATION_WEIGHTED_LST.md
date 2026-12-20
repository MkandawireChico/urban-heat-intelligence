# Provisional city-wide population-weighted LST screen

This workflow aligns a reviewed Landsat median LST composite and a WorldPop population raster to a common projected 100 m analysis grid. It then calculates one city-wide population-weighted LST screening statistic inside the provisional Blantyre extent.

## Inputs

- Provisional dissolved Blantyre boundary GeoJSON and its metadata sidecar.
- WorldPop population raster and acquisition sidecar.
- Manually reviewed Landsat median composite and its composite report.
- A documented minimum valid-LST fraction chosen by the analyst.

The command verifies the boundary's provisional status, the WorldPop raster checksum, the population sidecar's boundary checksum, the composite's manual-review flag and the composite raster checksum.

## Run

```powershell
heatadapt-run-citywide-lst-screen --boundary data/processed/blantyre_city_2018_provisional.geojson --population data/raw/worldpop_blantyre_2025_100m.tif --population-metadata data/raw/worldpop_blantyre_2025_100m.tif.json --composite-report data/processed/blantyre_lst_median_2025.json --composite-raster data/processed/blantyre_lst_median_2025.tif --output-dir data/processed/citywide_screening --report-output data/processed/citywide_population_weighted_lst_2025.json --minimum-lst-valid-fraction 0.50 --minimum-population-support-fraction 0.80 --buffer-m 200
```

The example thresholds are illustrative. Set and justify both the minimum valid LST support per target cell and the minimum share of valid population represented by the temperature data before analysis. The workflow places the result on hold when population support falls below the declared threshold. The default grid is EPSG:32736 at 100 m with a 200 m extent buffer to contain edge cells from the clipped population source. The weighted statistic still uses only cells whose centres fall inside the provisional city polygon. Change these settings only with a documented study rationale.

## Processing steps

1. Confirm the boundary is explicitly marked provisional.
2. Verify WorldPop and composite checksums and provenance.
3. Create a projected, snapped analysis-grid template.
4. Sum-align WorldPop cell totals to the analysis grid.
5. Average-aggregate valid Celsius LST and create a valid-support fraction raster.
6. Calculate the population-weighted LST for the dissolved city area using cell-centre inclusion.
7. Write a report with alignment checks, population support, LST coverage and source hashes.

## Interpretation limits

- This is one city-wide screening result. It does not produce ward-level values or rankings.
- The 2018 World Bank boundary has 26 source polygons and is not reconciled with the 23 NSO 2018 census wards.
- The boundary is not confirmed as the current legal or planning boundary.
- WorldPop values are modelled estimates, not census counts.
- Population-weighted satellite LST is not personal, indoor or air-temperature exposure.
- The result is not a clinical heat-risk estimate, measured cooling effect or causal impact.
- The output status is review-required. It is not ready for policy-facing use without scientific and geographic approval.
