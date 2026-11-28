# Blantyre Data Source Inventory

## Purpose and status

This inventory records candidate external datasets for the first evidence-backed Blantyre analysis. It is a source-discovery record, not proof that any dataset has been downloaded, checksum-verified, approved for analysis, or joined to the project.

As of 2026-11-28, the repository does not contain validated Blantyre ward-level heat or population results. Keep the dashboard's spatial panel in its illustrative/empty state until the release gates below are met.

## Candidate source register

| Theme | Candidate source | Published metadata | Intended use | Current status and limitations |
|---|---|---|---|---|
| Blantyre City ward polygons | World Bank Data Catalog, Malawi City Extents, Blantyre City ZIP | Polygon shapefiles for Blantyre, Lilongwe, Mzuzu and Zomba, including city wards; Blantyre ZIP last updated 2018-02-24; CC BY 4.0; catalog metadata updated 2023-01-19 | Candidate historical ward geography; compare stable IDs and ward names against NSO 2018 census tables | Candidate only. Old vintage. Download, inspect geometry/attributes, identify boundary vintage and ward count, and seek confirmation from Blantyre City Council / National Spatial Data Centre before treating as current planning boundaries. |
| Electoral ward / constituency descriptions | Malawi Electoral Commission (MEC), Blantyre boundary review material | MEC page describes proposed maps; 2022 review material was prepared for 2025 elections. MEC states 229 constituencies and 509 wards nationally for 2025. | Cross-check current electoral geography and identify boundary changes | Not automatically equivalent to city planning or service-delivery wards. Obtain GIS vectors and confirmation of legal status and effective date. The public Blantyre map is a map image, not an analysis-ready vector dataset. |
| National administrative boundaries | UN Second Administrative Level Boundaries (SALB), Malawi | Lists National Spatial Data Centre / Surveys Department as national geospatial authority; validated administrative-unit polygons with temporal validity through 2022-10-27 | Contextual administrative boundary cross-check | Confirm which administrative levels are included and whether geometry matches current city limits. Not a substitute for ward polygons without level/coverage verification. |
| National geospatial data access | Malawi Spatial Data Platform (MASDAP), administered through the National Spatial Data Centre | Public GIS data platform with boundaries and other thematic categories | Search for official Blantyre city and ward vectors, metadata and licensing | Portal is a discovery and access route. Dataset-specific authority, vintage, geometry, and licence must be checked. |
| Population counts | WorldPop Malawi R2025A v1, 2025, 30 arc-second / approximately 1 km | People per grid cell; GeoTIFF; WGS84; Random Forest-based dasymetric redistribution; DOI 10.5258/SOTON/WP00840; CC BY 4.0; described as alpha | Coarse national/city population context and comparison dataset | Modelled estimates, not census counts. Alpha release may change. 1 km cells are coarse for intra-urban ward analysis. Preserve source version and uncertainty. |
| Population counts | WorldPop API v3 raster endpoint | Supports 2015–2030; 100 m or 1 km; Float32; EPSG:4326; people per cell; NoData -99999; zero means no modelled population in cell | Candidate finer-resolution population surface clipped to a verified Blantyre boundary | API output and exact product/method must be recorded. 100 m resolution does not imply 100 m observational accuracy. Do not confuse NoData with zero. Validate totals and conservation against the matching API area result. |
| Historical population reference | National Statistical Office (NSO), 2018 Population and Housing Census, Blantyre City District Report | Ward-level population table for 23 city wards; Blantyre City total reported as 800,264 in the 2018 census | Historical comparison, ward-name reconciliation and broad plausibility checks | 2018 census reference only. Do not present as current population. Confirm ward geography alignment before comparing with newer modelled grids. |
| Land-surface temperature | USGS Landsat Collection 2 Level-2 Surface Temperature | Global scene-based products for Landsat 4–9; surface temperature in Kelvin; ST scaling: DN × 0.00341802 + 149.0; USGS states no restrictions on product use, with citation requested | Season-matched satellite land-surface temperature screening | Not air temperature, indoor temperature, personal exposure or clinical heat risk. Apply fill-value and QA screening, record scene IDs, dates, cloud conditions, processing metadata and valid-pixel support. Known retrieval issues around clouds/cloud shadows require caution. |

## Source links

- World Bank Malawi City Extents: https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents
- Malawi Electoral Commission boundary review: https://www.demarcation.mec.org.mw/?mapview=Blantyre
- MEC boundary review background: https://mec.org.mw/conclusion-of-constituency-and-ward-boundary-review-exercise-and-submission-of-report-to-the-national-assembly/
- UN SALB Malawi: https://salb.un.org/en/data/mwi
- Malawi Spatial Data Platform: https://masdap.gov.mw/
- WorldPop 2025 Malawi 1 km product: https://hub.worldpop.org/geodata/summary?id=78127
- WorldPop 2020 Malawi 1 km product: https://hub.worldpop.org/geodata/summary?id=78122
- WorldPop API v3 documentation: https://api.worldpop.org/v3/documentation
- NSO 2018 Blantyre City Census Report: https://cms.nsomalawi.mw/api/download/305/2018-Census-District-Report-Blantyre-City.pdf
- USGS Landsat Collection 2 Surface Temperature: https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-temperature
- USGS Landsat Collection 2 Level-2 product guide: https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products

## Required acquisition record

For every downloaded asset, record:

1. Provider, dataset title, stable URL and DOI/catalogue identifier where available.
2. Original filename, acquisition/download timestamp, release/version and publication date.
3. Licence and required attribution.
4. Geographic coverage and administrative level.
5. Coordinate reference system, geometry/raster dimensions, resolution and units.
6. Temporal reference period and acquisition dates.
7. SHA-256 checksum and file size.
8. NoData/fill values, QA bands and known limitations.
9. Processing steps, software versions and output checksums.
10. Reviewer, review date, approval status and rationale.

Do not rename or overwrite original source files. Keep raw, processed and derived assets separate.

## Boundary decision gate

The first analysis requires one explicitly selected study geography. Do not silently combine:

- 2018 city ward polygons;
- electoral wards created or revised for the 2025 elections;
- district or traditional-authority boundaries; and
- city council service-delivery areas.

Before ward-level analysis, obtain a vector dataset and written confirmation of the intended ward geography from the responsible authority. Record its effective date, legal/administrative purpose, stable ward identifiers, and relationship to the 2018 NSO census geography. If confirmation is unavailable, restrict the first analysis to a clearly documented city-wide or other defensible geography rather than presenting ward results.

## First analytical sequence

1. Acquire and inspect the selected boundary source. Validate geometry, CRS, IDs, duplicates, topology and extent.
2. Acquire WorldPop population data with a documented reference year and product version. Inspect metadata, NoData, checksum and spatial support.
3. Acquire season-matched Landsat Collection 2 Level-2 scenes for a declared study period. Apply scale factors and QA masks.
4. Define and justify the projected analysis grid. Do not assume a CRS or resolution without documenting the decision.
5. Run population alignment and conservation checks, LST coverage checks and boundary compatibility checks.
6. Compile the ward analytical dataset only when the unified data-quality assessment passes.
7. Report missingness, valid-pixel coverage, temporal support, uncertainty and source limitations alongside every estimate.
8. Publish no composite heat-risk score, ward ranking, intervention cooling effect or health outcome without separate methodological justification and validation.

## Acquisition decision

The first practical acquisition targets are:

- Blantyre City ward vector and its authoritative status;
- WorldPop 100 m API output for a documented reference year, with a 1 km product as a comparison where appropriate;
- a reproducible set of Landsat Collection 2 Level-2 scenes selected using explicit seasonal and cloud criteria.

No acquisition is recorded as complete by this document.
## Priority local boundary source: Blantyre City Council GIS

Blantyre City Council's Town Planning and Estates Services Directorate is responsible for city planning. A public service description states that the Council's GIS unit maintains a geodatabase covering the whole city and that the data is open for public and private planning purposes. This is the priority route for obtaining city planning boundaries and ward polygons.

Request from the Directorate of Town Planning and Estates Services / GIS unit:

- Current Blantyre City boundary polygon.
- Current city planning / council ward polygons and stable ward IDs.
- Dataset effective date and administrative purpose.
- CRS, scale/resolution, source survey and metadata.
- Ward count and changes from the NSO 2018 census geography.
- Licence, attribution and conditions for academic research/publication.

Contact listed by Blantyre City Council: info@bcc.mw; +265 1 823 435 / +265 1 820 928; Kasungu Crescent, Civic Centre, Blantyre.

Sources:
- https://bccmw.com/planning.html
- https://www.bccmw.com/contact.html
- https://www.mitc.mw/images/downloads/land-administration/Doing-Business-In-Malawi-BT-City-Council.pdf

The MEC's 2022 boundary review material for the 2025 elections separately describes 27 proposed Blantyre City electoral wards across nine constituencies. Those units differ from the 23 wards in the NSO 2018 city census report and 2024 Draft Blantyre Urban Structure Plan. Do not substitute electoral wards for city planning wards without explicit study approval and a reviewed crosswalk.
