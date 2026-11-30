# Blantyre Public-Data-Only Analysis Plan

## Decision

The project will proceed without requesting data from Blantyre City Council. The Council GIS request template is not part of the active acquisition plan.

The analysis will use publicly accessible datasets with source dates, licences, spatial coverage and limitations recorded. A public dataset is not automatically authoritative or current. Every boundary and raster must pass the validation gates below before analytical use.

## Selected public data sources

| Theme | Selected source | Role | Limitation |
|---|---|---|---|
| Historical city boundary polygons | World Bank, Malawi City Extents, Blantyre City ZIP | Provisional 2018 city extent and polygon-level screening geography | User-supplied archive received and structurally inspected. It contains 26 polygons, not 23. The 26 features have not been reconciled to the 23 NSO census wards or 27 MEC electoral wards. CC BY 4.0. Not a current legal boundary. |
| City-wide fallback boundary | NSO / OCHA Malawi COD-AB version 02, valid from 5 April 2023 | City-district polygon for Blantyre City; supports city-wide summaries if the ward archive cannot be retrieved | Level 2 is district/city-district geography, not city wards. Use only after downloading the source and confirming the Blantyre City feature, code, CRS and geometry. CC BY 3.0 IGO attribution conditions apply. |
| Ward names and map cross-check | MapAction Blantyre City map, MA005 v01, created 14 March 2023 | Cross-check the 23 ward names/codes and broad spatial arrangement | PDF map only. MapAction explicitly states boundaries and names do not imply official endorsement or acceptance. It is not an analysis-ready vector. |
| Historical ward population | NSO 2018 Blantyre City Census Report | Historical ward population reference and reconciliation check | 2018 counts, not current population. Use only after ward identity and geography are reconciled. |
| Population surface | WorldPop API v3, Malawi, 100 m, selected reference year from R2025A | Gridded modelled population for spatial summaries | Modelled estimates, not census counts. Resolution is not accuracy. Preserve product metadata, NoData and checksum. |
| Population comparison | WorldPop 1 km R2025A product | Sensitivity/comparison layer where suitable | Coarse for intra-urban analysis; do not treat as ward-scale precision. |
| Land-surface temperature | USGS Landsat Collection 2 Level-2 Surface Temperature | Dry-season, season-matched LST screening | Satellite land-surface temperature is not air temperature, indoor temperature, personal exposure or health risk. Apply QA masks and report valid-pixel support. |
| Residential-place context | Zenodo dataset, 764 geolocated residential areas in Blantyre District (DOI 10.5281/zenodo.15487740) | Optional settlement-location context and coverage checks | Covers Blantyre District, not only Blantyre City. Points are not population counts, ward boundaries or a complete settlement census. Use only after inspecting licence, metadata and geographic coverage. |
| National administrative context | UN SALB Malawi | Contextual check of higher-level administrative geography | Validated administrative polygons are listed through 27 October 2022. The page does not establish city-ward coverage. |

## Boundary selection rule

1. Attempt to retrieve the World Bank Blantyre City ZIP from its catalogue resource.
2. Preserve the original archive and record its URL, download date, file size and SHA-256.
3. Inspect every layer, attribute, feature count, CRS, geometry validity, extent and ward identifier.
4. Compare ward names/counts with the NSO 2018 report and MapAction's 23-name list. Name agreement alone does not prove boundary equivalence.
5. If the layer contains 23 plausible city wards and passes geometry checks, use it as a historical 2018-era public ward geography, with the vintage disclosed in all outputs.
6. Dissolve those polygons to a city study extent only if topology and coverage checks pass. Record the derived extent as a project-derived boundary, not a current official boundary.
7. Do not substitute the MEC's proposed/reviewed 27 electoral wards for the 23-ward census geography. Do not combine their populations without a reviewed spatial crosswalk.
8. If the World Bank archive cannot be obtained or fails validation, do not fabricate ward polygons from a PDF map. Use the NSO/OCHA COD-AB version 02 Level 2 Blantyre City city-district polygon as the city-wide fallback after retrieval and geometry validation. This supports city-wide summaries only; it does not support ward-level reporting. Keep ward-level outputs disabled until a valid ward vector is available.

## Analytical scope

The first analysis will focus on descriptive, reproducible indicators:

- Seasonal Landsat LST distributions and valid observation coverage.
- Modelled population distribution and raster coverage.
- Population-weighted LST as an area-level screening statistic, never individual heat exposure.
- Historical 2018 ward population as a dated contextual reference, not a current denominator.
- Land-cover/settlement context only where a source with documented licence and spatial coverage is acquired and validated.
- Missingness, uncertainty, source vintage and spatial compatibility reported beside every estimate.

No composite heat-risk score, causal cooling estimate, health outcome, intervention effectiveness claim or policy ranking will be produced without separate evidence and validation.

## Acquisition status at plan approval

The following sources have been identified publicly, but identification is not acquisition:

- World Bank Blantyre City archive: user-supplied archive received and structurally inspected. Source SHA-256 `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7` is recorded in `data/boundaries/world_bank/blantyre_city_2018.json`. The original archive and processed vectors/GeoPackage are supplied separately and are not committed to Git. The 26-feature layer is not reconciled to the 23 NSO census wards.
- MapAction MA005 v01: public PDF inspected; names/codes provide a cross-check only.
- NSO 2018 ward population table: transcribed into data/reference/blantyre_city_2018_ward_population.csv; row totals reconcile to the published city total.
- WorldPop: product/API identified; raster not yet recorded as acquired.
- Landsat: USGS product identified; scenes not yet selected or downloaded.
- Zenodo residential-area dataset: publication and DOI identified; optional asset not yet acquired or inspected.
- UN SALB: public dataset page identified; relevant level not yet downloaded or inspected.
- NSO/OCHA COD-AB version 02: public 2023 Level 2 city-district source identified. A reproducible `mwmapdata` export script is committed; it has not been executed, so no COD-AB geometry is claimed as acquired.

## Reproducibility and release gates

For every acquired asset, preserve the source file unchanged and record provider, source URL/DOI, version, licence, download date, checksum, CRS, spatial resolution, temporal reference, units, NoData, QA method and processing history.

Before analysis:
- Validate geometry and raster metadata.
- Confirm all layers use compatible study extents and documented CRS transformations.
- Test ward feature count, unique IDs, duplicates, overlaps, gaps and outside-city slivers.
- Reconcile NSO ward names and totals without assuming names establish polygon identity.
- Test population raster alignment, NoData handling and area totals.
- Apply Landsat scale factors and QA masks; report valid-pixel coverage per area and date.
- Keep raw, intermediate and derived files separate.
- Run automated tests, formatting, lint and static type checks.
- Do not publish analytical results while any critical data-quality gate is on hold.

## Public source references

- World Bank Malawi City Extents: https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents
- MapAction Blantyre City map MA005 v01: https://maps.mapaction.org/dataset/eef70b01-b110-4ee9-b882-7aeae38acddd/resource/949ca120-d209-4ad5-97c0-c0e3fcb19a5c/download/ma005_v01_map_series_districts_with_tradauthority-300dpi.pdf
- NSO 2018 Blantyre City Census Report: https://cms.nsomalawi.mw/api/download/305/2018-Census-District-Report-Blantyre-City.pdf
- WorldPop API v3 documentation: https://api.worldpop.org/v3/documentation
- WorldPop Malawi R2025A 1 km product: https://hub.worldpop.org/geodata/summary?id=78127
- USGS Landsat Collection 2 Surface Temperature: https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature
- NSO/OCHA COD-AB Malawi: https://data.humdata.org/dataset/cod-ab-mwi
- UN SALB Malawi: https://salb.un.org/en/data/mwi
- Blantyre residential-area dataset paper: https://doi.org/10.1038/s41597-025-05605-5
- Zenodo dataset: https://doi.org/10.5281/zenodo.15487740


## Reproducible city-boundary export route

A second public access route is now documented in the repository through `scripts/export_blantyre_city_boundary.R`. It uses the CRAN package `mwmapdata`, which distributes the NSO/OCHA COD-AB version 02 boundaries sourced from the Malawi Spatial Data Platform / OCHA HDX. Its Level 2 object contains 32 district/city-district features, including Blantyre City. The package documents the data as valid from 5 April 2023 and provides the feature name, administrative code, region and geometry.

Run from the repository root after installing R and the two R packages:

```r
install.packages(c("mwmapdata", "sf"))
```

Then:

```sh
Rscript scripts/export_blantyre_city_boundary.R
```

The script:
- Selects exactly one feature named `Blantyre City`.
- Requires administrative identifiers and a defined CRS.
- Rejects invalid geometry rather than silently repairing it.
- Exports GeoJSON in EPSG:4326 and a metadata sidecar.
- Labels the result as an ADM2 city-district boundary, not a 23-ward boundary.

This is a separate reproducible route for an independent city-district reference, not the source of the supplied 26-polygon 2018 archive. The export script now checks feature count, identifiers, CRS, geometry validity/type, non-empty geometry, positive projected area and a broad coordinate sanity envelope, then records area, bounds and a representative point. The script is committed but has not been executed. The route supports city-wide analysis only.

Package/source references:
- https://cran.r-project.org/package=mwmapdata
- https://github.com/bitacanalytics/mwmapdata
- https://data.humdata.org/dataset/cod-ab-mwi
