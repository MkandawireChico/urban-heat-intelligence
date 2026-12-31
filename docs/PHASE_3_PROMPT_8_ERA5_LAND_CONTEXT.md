# Phase 3 Prompt 8: ERA5-Land regional meteorological context

## Purpose and decision

Evaluate ERA5-Land as a source of regional meteorological background for Blantyre. Retain the product as a candidate for seasonal and regional context. Do not treat it as local station data or as a source of neighbourhood-scale heat measurements.

## Product characteristics

- Provider: Copernicus Climate Change Service (C3S), implemented by ECMWF.
- Hourly CDS dataset: `reanalysis-era5-land`.
- Monthly means CDS dataset: `reanalysis-era5-land-monthly-means`.
- Monthly dataset DOI: `10.24381/cds.68d2bb30`.
- Temporal coverage: 1950 onwards, with operational availability lagging the current date.
- Native grid: approximately 9 km, reduced Gaussian grid.
- CDS regular grid: 0.1° latitude-longitude.
- Hourly temporal resolution; monthly means are pre-calculated.
- Data formats depend on product and retrieval options; GRIB and NetCDF are available.
- Licence: CC-BY-4.0.
- Official overview: https://www.ecmwf.int/en/era5-land
- Monthly catalogue: https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-monthly-means?tab=overview
- Hourly catalogue: https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land
- Earth Engine hourly collection: `ECMWF/ERA5_LAND/HOURLY`.
- Earth Engine monthly aggregate: `ECMWF/ERA5_LAND/MONTHLY_AGGR`.

## Variables and interpretation

Primary mean-state variables:
- 2 m temperature, K: regional near-surface air temperature.
- 2 m dewpoint temperature, K: atmospheric moisture context.
- 10 m eastward wind component, m s-1.
- 10 m northward wind component, m s-1.

Secondary variables requiring separate accumulation or energy-budget handling:
- Total precipitation, m.
- Surface solar radiation downwards, J m-2.
- Surface sensible heat flux, J m-2.
- Volumetric soil water in layer 1 (0-7 cm), m3 m-3.

For monthly mean-state summaries, select the CDS monthly means of daily means product type. Do not confuse this with synoptic monthly means (monthly means for each hour of the day). Accumulated variables require the matching temporal product and correct accumulation handling. Do not apply a simple arithmetic monthly mean to daily accumulated precipitation or energy totals without a documented method.

## Blantyre spatial use

ERA5-Land is roughly 9 km at native resolution and 0.1° on the regular CDS grid. Only a small number of grid cells are expected to intersect the Blantyre city boundary. The source is therefore appropriate for regional meteorological context, not neighbourhood, street, household or indoor exposure.

For a later extraction:
1. Preserve the original source grid and record exact grid-cell centres.
2. Identify every cell intersecting the existing World Bank-derived Blantyre boundary.
3. Report the cell count and the boundary-intersection area fraction.
4. If calculating an AOI summary, use area-weighted intersection fractions and report the contributing cells.
5. Do not resample to the 100 m analysis grid and imply that local detail has been created.

## Temporal use

For a seasonal baseline, use complete years and explicitly document monthly and seasonal windows. For alignment with a specific Landsat or Sentinel acquisition, select the exact date and hourly UTC time only after the extraction method and local-time conversion have been validated.

## Known limitations and cautions

- ERA5-Land is a model-based reanalysis, not a Blantyre weather-station observation.
- 2 m air temperature is not land surface temperature, indoor temperature, personal heat exposure or clinical risk.
- The approximately 9-11 km grid cannot resolve intra-urban thermal variation.
- ERA5-Land forecast accumulations run from forecast start and reset at midnight. Handle consecutive-step differences and 00 UTC accumulations carefully.
- Google Earth Engine's monthly aggregate collection documents a swapped-value issue for three evaporation bands. Avoid those bands unless independently corrected and verified.
- The Earth Engine hourly time-series product guide describes a convenience subset and warns that file structure may change; do not treat it as the preferred production archive.
- No local station validation has been performed in this prompt.

## Reproducibility and workflow

The workflow runs `scripts/evaluate_era5_land_context.py`, probes the official ECMWF/CDS/Google catalogue and documentation pages, and writes a JSON receipt. It records HTTP status, final URL, content type, response byte count and response SHA256. The receipt is an access and metadata evaluation, not a raster or time-series acquisition record.

## Decision

- Retain ERA5-Land as a regional meteorological context candidate.
- Prioritise 2 m temperature, 2 m dewpoint temperature and 10 m wind components.
- Keep precipitation, radiation and sensible heat flux for a separate accumulation-aware workflow.
- Do not add ERA5-Land data values to the accepted source package until a bounded Blantyre extraction has been downloaded, checksummed, validated and documented.
- Do not infer neighbourhood heat, Landsat LST, personal exposure or health risk from ERA5-Land.

## Attribution

Suggested attribution: `Contains modified Copernicus Climate Change Service Information [year]`. Cite the relevant CDS dataset and DOI. The ERA5-Land monthly means dataset DOI is `10.24381/cds.68d2bb30`. Licence: CC-BY-4.0.


## Workflow verification results

The final GitHub Actions run completed successfully.

- Run: https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53034940044
- Tested commit: `969183342dcdcff6346ccb5ab3432c0bd8354736`.
- Unit tests: 5 passed.
- All six workflow steps completed successfully, including report upload.
- Artifact: `phase3-prompt8-era5-land-context`, ID `18358631216`.
- Artifact ZIP size: 3,486 bytes.
- Artifact ZIP SHA256: `23284ea52bc9b39a3c472f174cdba027ea0718c68d4c3566b4f8195fc321af78`.
- Artifact expires: 2027-03-31.

The artifact was downloaded and inspected. Its JSON receipt contains seven endpoint probes:
- ECMWF overview: HTTP 200, ERA5-Land mention found.
- CDS monthly means catalogue: HTTP 200, ERA5-Land and CC-BY-4.0 mentions found.
- CDS hourly catalogue: HTTP 200, ERA5-Land and CC-BY-4.0 mentions found.
- Google Earth Engine monthly aggregate catalogue: HTTP 200, ERA5-Land mention found.
- Google Earth Engine hourly catalogue: HTTP 200, ERA5-Land mention found.
- Two ECMWF Confluence documentation pages returned HTTP 403 from the GitHub runner. These failures are access restrictions in the runner environment, not evidence that the documentation is absent.

Five catalogue endpoints were reachable. The evaluation did not download data values, build a Blantyre extract or validate against a weather station. ERA5-Land therefore remains a candidate rather than an accepted project source.
