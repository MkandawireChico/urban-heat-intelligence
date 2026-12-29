# Sentinel-3 SLSTR land-surface-temperature screening

## Purpose

This dataset provides coarse morning land-surface-temperature context for Blantyre. It is separate from the held Landsat Collection 2 Level-2 analysis. Do not describe Sentinel-3 as a 30 m neighbourhood dataset.

## Source and period

- Provider: Copernicus Sentinel-3 SLSTR Level-2 Land Surface Temperature.
- STAC collection: `sentinel-3-slstr-lst-l2-netcdf` on Microsoft Planetary Computer.
- Processing baseline: `SL__LST.004.08.00`.
- Nominal resolution: 1 km.
- Discovery window: 1 September to 30 November 2025.
- Selected observations: 11 daytime scenes acquired between 1 September and 29 October 2025.
- STAC scene cloud metadata: 4.64% to 14.99%.
- Acquisitions are morning overpasses, around 09:00 to 09:40 Malawi local time.

## Quality screening

The workflow used the SLSTR `LST`, `LST_uncertainty`, `exception`, `confidence_in`, `cloud_in`, `latitude_in` and `longitude_in` variables. Pixel inclusion required:

- A non-fill LST and uncertainty value.
- LST uncertainty no greater than 2 K.
- `exception == 0`.
- Land and daytime confidence flags.
- No cloud flags in `cloud_in`.
- No cosmetic, duplicate, twilight, sun-glint, snow, summary-cloud or summary-pointing confidence flags (bits 8, 9, 11, 12, 13, 14 and 15).

Pixels were located by their own latitude and longitude values and assigned to the 2018 Blantyre planning-area polygons. Each area mean is the mean of valid per-scene area means. Each area median is the median of per-scene area means. Pixel-observation and valid-scene counts accompany each value.

## Screening result

- 11 daytime scenes processed.
- 1,402 quality-filtered city pixel observations.
- 26 of 26 planning areas have valid observations.
- Each planning area has observations from 7 to 11 scenes.
- All outputs remain `review_required`.

Published artifacts:

- `web/public/data/sentinel3_slstr_lst_2025_planning_areas.json`
- `web/public/data/sentinel3_slstr_lst_2025_planning_areas.csv`

The JSON records per-scene asset SHA-256 values and planning-area summaries.

## Interpretation limits

- These are morning satellite land-surface temperatures, not daily maximum heat.
- LST is not near-surface air temperature, indoor temperature, personal exposure or clinical heat risk.
- The 1 km grid is too coarse for 30 m neighbourhood-scale claims.
- Eleven observations are snapshots, not a continuous seasonal series or trend.
- The 2018 planning-area boundaries are provisional. They are not confirmed as equivalent to the 23 NSO census wards.
- No population-weighted LST is produced from this dataset.
- Independent scientific and spatial review is required before policy-facing use.

## Separate Landsat hold

The five selected Landsat L2SP scenes were downloaded and processed. Their raw ST_B10 union support is 0.360% of the diagnostic study grid, and post-QA union support is 0.138%, below the user-confirmed 0.990% spatial-coverage target. No grid cell is valid across all five scenes. The five-scene emissivity audit found that every valid ST_B10 pixel also has valid ST_EMIS and ST_EMSD support, with zero thermal pixels lacking emissivity support. This supports missing or rejected ASTER GED emissivity as the mechanism associated with the missing thermal support in this selected scene set. The five scene grids also differ and require explicit alignment before any composite. The Landsat publication gate stays closed. Sentinel-3 does not override or replace that gate.
