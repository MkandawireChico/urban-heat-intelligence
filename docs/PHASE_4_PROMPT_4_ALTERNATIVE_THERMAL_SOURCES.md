# Phase 4, Prompt 4: alternative thermal source evaluation

## Objective

Evaluate independent satellite thermal products as potential contextual evidence for Blantyre. This prompt separates catalogue availability from raster usability and analytical acceptance.

## Sources screened

| Product | Provider | Product grid | Potential role |
|---|---|---:|---|
| ECOSTRESS Tiled L2 LSTE V002 | NASA | 70 m | Irregular overpass snapshots; higher-resolution supplementary observations |
| MODIS Terra MOD11A1 V061 | NASA | 1 km | Broad daily daytime/nighttime context |
| VIIRS Suomi-NPP VNP21A1D V002 | NASA | 1 km | Broad daily thermal context |
| Sentinel-3 SLSTR L2 LST | Copernicus | 1 km | Morning and evening LST context |

ASTER GED is not an LST candidate. It is historical emissivity evidence derived from 2000-2008 observations and cannot supply contemporaneous temperature.

## Live catalogue results

The GitHub Actions inventory queried NASA CMR and Microsoft Planetary Computer for 1 September to 30 November 2025. The spatial query used a WGS84 bounding box around Blantyre. All four catalogue requests succeeded.

| Product | Collection/version | Candidate granules |
|---|---|---:|
| ECOSTRESS L2T LSTE | ECO_L2T_LSTE V002 | 58 |
| MODIS Terra daily LST | MOD11A1 V061 | 91 |
| VIIRS Suomi-NPP daily LST | VNP21A1D V002 | 90 |
| Sentinel-3 SLSTR L2 LST | sentinel-3-slstr-lst-l2-netcdf | 53 |

The CMR collection metadata identifies ECOSTRESS as a 70 m product and MODIS/VIIRS as 1 km products. Sentinel-3 is nominally 1 km. Counts are catalogue candidates only. CMR discovery used a bounding box; exact footprint intersection and valid pixel support inside the study boundary have not been measured.

The 53 Sentinel-3 granules include both day and night observations. This is a broader candidate inventory than the previously screened 11 daytime scenes. Do not merge the counts or treat the additional granules as accepted observations.

## Raster acceptance protocol

A product proceeds to raster QA only after these checks:

1. Confirm exact collection version, licence, scale, offset, fill values and quality-bit definitions from provider documentation.
2. Obtain source granules and preserve source checksums and native projection metadata.
3. Clip by pixel geolocation or exact footprint intersection with the dissolved provisional study boundary.
4. Apply product-specific cloud, quality, emissivity and uncertainty flags. Do not reuse Landsat QA bits across products.
5. Report day and night separately, with acquisition time and local overpass time.
6. Quantify native valid pixel support, unique temporal union, common support, per-area support and missingness.
7. Preserve native resolution. Any coarser or finer alignment grid is for aggregation or comparison only and must not be presented as new spatial detail.

## Product-specific limits

- ECOSTRESS: irregular temporal sampling, variable overpass times and cloud gaps. Day and night observations are not interchangeable. Native product resolution does not establish continuous neighbourhood coverage.
- MODIS: 1 km pixels are too coarse for neighbourhood-scale heat interpretation in Blantyre. Product-specific QA and view-angle effects require review.
- VIIRS: 1 km product grid remains too coarse for neighbourhood-scale intervention ranking. Product-specific QA and day/night separation are required.
- Sentinel-3: prior screening of 11 daytime scenes produced 1,402 quality-filtered city pixel observations across all 26 provisional planning areas, with 7-11 valid scenes per area. These are morning snapshots and remain review_required.

## Decision

No alternative source is accepted as a replacement for the held Landsat analysis in this prompt. Catalogue discovery does not establish pixel coverage or scientific suitability. The 30 m Landsat city-wide publication hold remains in force.

ECOSTRESS is the strongest higher-resolution candidate for supplementary snapshot analysis, subject to native raster QA and temporal coverage review. MODIS, VIIRS and Sentinel-3 are contextual sources only. No source is used to fill missing Landsat pixels.

The 26 World Bank planning polygons remain provisional and are not treated as the 23 NSO census wards. LST is not air temperature, indoor temperature, personal exposure or clinical heat risk.

## Reproducibility

- Workflow run: [53172535771](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53172535771)
- Tests: 3 passed.
- Artifact: [phase4-prompt4-alternative-thermal-source-inventory](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53172535771/artifacts/18414666604)
- Artifact SHA-256: `b80319b78afd60400a283464adf3d813dbcb613e4430e4e2b0158745c9a7b82a`

The generated JSON includes the full granule inventory and query failures. The report explicitly records that no native raster or pixel-level QA was performed.
