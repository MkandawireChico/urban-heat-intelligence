# Population-weighted Landsat LST area screening

This command combines a QA-masked Celsius Landsat LST raster with an aligned modelled-population raster and a manually reviewed polygon layer. It produces one screening record per supplied polygon. It does not create a priority ranking.

## Preconditions

- Population and LST rasters must share the exact CRS, dimensions and affine transform.
- The population sidecar must match the population raster checksum and identify a population layer.
- The LST raster must identify satellite land-surface temperature in degrees Celsius.
- The supplied planning-area layer must have a unique, non-null ID field and valid polygon geometries.
- Review the planning-area boundary and confirm its intended use before running the command.
- If a source boundary checksum is recorded in the population sidecar, pass the matching source boundary with `--source-boundary`.

## Run

```powershell
heatadapt-screen-population-weighted-lst --population-raster data/processed/worldpop_aligned.tif --lst-raster data/processed/blantyre_lst_median_2025.tif --area-boundary data/processed/reviewed_planning_areas.geojson --population-metadata data/raw/worldpop_population.tif.json --id-field area_code --csv-output data/processed/population_weighted_lst_screening.csv --report-output data/processed/population_weighted_lst_screening.json --minimum-population-support-fraction 0.70 --confirm-area-boundary-review
```

The example threshold of 0.70 is illustrative only. Choose and document a threshold for the study protocol. The command requires the threshold explicitly so the screening rule is visible in the output report.

## What the indicator means

For each polygon, the weighted mean is:

`sum(population per cell × LST per cell) / sum(population per cell)`

The calculation uses jointly valid population and LST cells whose centres fall inside the polygon. It reports:
- Population represented by valid population cells.
- Population represented by jointly valid population and LST cells.
- Population support fraction.
- Number of polygon, population-valid and joint-valid pixels.
- Population-weighted satellite LST in Celsius, or null when support is unavailable.
- A transparent support-threshold flag.
- Checksums for the population raster, LST raster and area boundary.

Missing temperature or population values remain missing. They are never replaced with zero.

## Geographic limitation for Blantyre

The provisional World Bank 2018 city extent contains 26 polygons. The available NSO 2018 census-ward reference contains 23 wards. These datasets have not been reconciled. Do not use the provisional 26-feature layer as a validated 23-ward boundary or describe its polygons as census wards. Use a reviewed area layer with a documented source and ID field. The command records the supplied feature count and boundary checksum, but does not certify legal authority or ward equivalence.

## Interpretation limits

- WorldPop values are modelled population estimates, not census counts.
- Landsat LST is not air temperature, indoor temperature, personal exposure or clinical heat risk.
- Population-weighted LST is an area-level spatial screening indicator, not a person's experienced temperature.
- Support thresholds are operator-defined screening rules, not confidence intervals.
- Different polygons are not ranked by this command.
- No causal effect, intervention cooling benefit, health outcome or adaptation impact is estimated.
- Outputs remain review-required until data, geographic and scientific checks are complete.
