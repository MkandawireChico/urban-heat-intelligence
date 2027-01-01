# Phase 4, Prompt 4: alternative thermal source evaluation

## Objective

Evaluate independent satellite thermal products as potential contextual evidence for Blantyre. This prompt separates catalogue availability from raster usability and analytical acceptance.

## Sources screened

| Product | Provider | Nominal support | Role |
|---|---|---:|---|
| ECOSTRESS L2T LSTE | NASA | 70 m native instrument sampling, product grid varies | Irregular overpass snapshots; inspect day/night, geolocation, cloud and uncertainty |
| MODIS MOD11A1 | NASA Terra | 1 km | Broad daily daytime/nighttime context |
| VIIRS VNP21A1D | NASA Suomi-NPP | 750 m nominal | Broad daily daytime/nighttime context |
| Sentinel-3 SLSTR L2 LST | Copernicus | 1 km | Morning LST context; prior 2025 screening exists |

ASTER GED is not included as an LST candidate. It is a historical emissivity product derived from 2000-2008 observations and cannot supply contemporaneous temperature.

## Catalogue protocol

The automated inventory queries NASA CMR for ECOSTRESS ECO_L2T_LSTE collection version 002, MODIS MOD11A1 version 061 and VIIRS VNP21A1D version 002. It queries the Microsoft Planetary Computer STAC collection `sentinel-3-slstr-lst-l2-netcdf` for the same Blantyre bounding box and September-November 2025 window.

The inventory records product versions, granule identifiers, acquisition times, cloud metadata, available data links and asset keys. Catalogue results are retained as discovery evidence only.

## Raster acceptance protocol

A product proceeds to raster QA only after the following checks:

1. Confirm exact collection version, licence, scale, offset, fill values and quality-bit definitions from provider documentation.
2. Obtain source granules and preserve source checksums and native projection metadata.
3. Clip by pixel geolocation or exact footprint intersection with the dissolved provisional study boundary.
4. Apply product-specific cloud, quality, emissivity and uncertainty flags. Do not reuse Landsat QA bits across products.
5. Report day and night separately, with acquisition time and local overpass time.
6. Quantify native valid pixel support, unique temporal union, common support, per-area support and missingness.
7. Preserve native resolution. Any coarser or finer alignment grid is for aggregation or comparison only and must not be presented as new spatial detail.

## Product-specific limits

- ECOSTRESS: irregular temporal sampling, variable overpass times and cloud gaps. Day and night observations are not interchangeable. The 70 m sampling is not equivalent to Landsat's 30 m thermal support.
- MODIS: 1 km pixels are too coarse for neighbourhood-scale heat interpretation in Blantyre. Product-specific QA and view-angle effects require review.
- VIIRS: 750 m nominal pixels remain too coarse for neighbourhood-scale intervention ranking. Product-specific QA and day/night separation are required.
- Sentinel-3: the existing 11-scene 2025 screening has 1,402 quality-filtered city pixel observations across all 26 provisional planning areas, with 7-11 valid scenes per area. These are morning snapshots and remain review_required.

## Decision

No alternative source is accepted as a replacement for the held Landsat analysis in this prompt. Catalogue discovery does not establish pixel coverage or scientific suitability. The 30 m Landsat city-wide publication hold remains in force. Sentinel-3, MODIS and VIIRS are contextual sources only. ECOSTRESS is a candidate for higher-resolution supplementary snapshots after native raster QA.

The 26 World Bank planning polygons remain provisional and are not treated as the 23 NSO census wards. LST is not air temperature, indoor temperature, personal exposure or clinical heat risk.

## Reproducibility

Run `scripts/audit_phase4_prompt4_thermal_sources.py` through the dedicated GitHub Actions workflow. The generated JSON includes the complete granule inventory and query failures. Any catalogue query failure makes the workflow fail rather than silently treating missing results as zero. The report explicitly records that no native raster or pixel-level QA was performed.
