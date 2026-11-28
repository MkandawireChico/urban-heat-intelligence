# Blantyre Study Boundary Decision Note

## Decision status

**No ward-level boundary is approved for analysis yet.**

The project must distinguish Blantyre City from Blantyre District and distinguish city administrative / planning units from electoral wards. The available public sources describe more than one geography and must not be treated as interchangeable.

## Evidence reviewed

### World Bank: Malawi City Extents

The World Bank Data Catalog describes a set of polygon shapefiles for Blantyre, Lilongwe, Mzuzu and Zomba, including each city's wards. The Blantyre City ZIP is listed as last updated 2018-02-24. The dataset is public and licensed CC BY 4.0. A Feature Service is also listed.

This is the most directly relevant public candidate identified so far for a historical Blantyre City ward layer. It is not evidence of current legal or operational ward status. The archive download and Feature Service could not be retrieved in this work session, so no geometry, ward count, identifiers, CRS or topology have been inspected.

Source: https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents

### Malawi Electoral Commission: 2022 boundary review for 2025 elections

The MEC demarcation site publishes a Blantyre map, a downloadable boundary report and a six-page Blantyre constituency/ward description. The published map is titled **Blantyre District Council Constituency and Ward Boundary Map**. The descriptions include constituencies and ward descriptions that refer to Traditional Authorities, district boundaries, the Blantyre City boundary, rivers and roads.

The MEC source therefore describes electoral geography for the 2025 elections. It is not automatically a city planning/service-delivery geography. The static map is a raster image and the boundary description is a PDF; neither is a GIS vector suitable for analysis without obtaining and validating the underlying vector data.

The MEC website's Southern Region constituency listing and the demarcation site's Blantyre map/report do not provide a single unambiguous, directly downloadable city-ward vector in the material reviewed. Do not infer a city ward count from these web pages.

Sources:
- https://www.demarcation.mec.org.mw/?mapview=Blantyre
- https://www.demarcation.mec.org.mw/descriptions/Blantyre.pdf
- https://mec.org.mw/maps-constituency-southern-region/
- https://mec.org.mw/conclusion-of-constituency-and-ward-boundary-review-exercise-and-submission-of-report-to-the-national-assembly/

### UN Second Administrative Level Boundaries

The UN SALB Malawi page identifies the Surveys Department / National Spatial Data Centre as Malawi's national geospatial information authority and lists validated administrative-unit polygons with temporal validity through 2022-10-27.

This is a useful national administrative cross-check, but the published summary does not establish that the layer contains Blantyre City wards. Obtain and inspect the relevant administrative level and attributes before using it.

Source: https://salb.un.org/en/data/mwi

### Malawi Spatial Data Platform

MASDAP is a public GIS data platform listing boundaries and thematic datasets. The platform identifies the National Spatial Data Centre, Department of Surveys, as administrator. It is a priority route for requesting an authoritative city boundary and ward vectors, but dataset-specific metadata and legal status still require confirmation.

Source: https://masdap.gov.mw/

## Study geography decision

1. The target research geography is **Blantyre City**, not the whole Blantyre District.
2. The 2018 World Bank city ward layer is retained as a historical candidate pending download and geometry inspection. The NSO report and 2024 draft structure plan corroborate a 23-ward city structure, but do not replace spatial boundary verification.
3. MEC electoral wards are retained only as a separate comparison geography unless the study is explicitly reframed around electoral wards.
4. UN SALB and MASDAP are authority/discovery routes for administrative boundary confirmation, not automatic substitutes for city ward polygons.
5. Until a city boundary and its ward geography are confirmed, no ward-level population, LST, exposure, equity or intervention ranking is approved.
6. A city-wide pilot is only permissible after a defensible city extent is acquired, inspected and reviewed. It must not be labelled ward-level.

## Required confirmation request

Request the following from Blantyre City Council and the National Spatial Data Centre / Department of Surveys:

- Current official Blantyre City boundary polygon.
- Current city ward polygon layer, if maintained.
- Ward identifiers and official names.
- Effective date, administrative purpose and approving authority.
- Metadata, coordinate reference system and source scale/resolution.
- Whether the geography is aligned to the 2018 NSO Blantyre City census wards.
- Any changes since the 2018 World Bank city-extent dataset.
- Licence, attribution and conditions for research/publication.

If current city ward polygons are not maintained, request written guidance on the recommended official geography for city planning and service-delivery analysis.

## City ward structure corroboration

The ward count and labels are better corroborated than the spatial boundary geometry:

- The NSO 2018 Blantyre City census report contains a city ward map and a ward-level population table with 23 named wards. The 23 ward totals sum to 800,264, matching the report's city total.
- The April 2024 Draft Blantyre Urban Structure Plan (2024–2039), prepared for Blantyre City Council, states that Blantyre has 23 wards represented by ward councillors.
- A MapAction Blantyre City map dated 14 March 2023 lists 23 ward names and codes MW31531–MW31553. MapAction explicitly states that the boundaries and names on its map do not imply official endorsement or acceptance. Treat it as a corroborating reference, not an authoritative boundary source.

These sources support using the 23-ward NSO city geography as the target for a historical crosswalk. They do not establish that a current official GIS polygon layer has been acquired or that the 2018 ward boundaries remain unchanged.

Sources:
- NSO 2018 Blantyre City Report: https://cms.nsomalawi.mw/api/download/305/2018-Census-District-Report-Blantyre-City.pdf
- Draft Blantyre Urban Structure Plan 2024–2039: https://bccmw.com/assets/uploads/2024/04/Draft-Blantyre-Urban-Structure-Plan.pdf
- MapAction Blantyre City map: https://maps.mapaction.org/dataset/eef70b01-b110-4ee9-b882-7aeae38acddd/resource/949ca120-d209-4ad5-97c0-c0e3fcb19a5c/download/ma005_v01_map_series_districts_with_tradauthority-300dpi.pdf
- Structured NSO ward population transcription and limitations: [Blantyre City 2018 ward population reference](../data/reference/README.md)

## Acquisition status

| Asset | Status | Evidence |
|---|---|---|
| World Bank Blantyre City ward archive | Not acquired | Catalog page and direct ZIP URL identified; download failed in this session |
| World Bank Feature Service | Not inspected | Catalog lists service; service endpoint was unavailable in this session |
| MEC 2025 electoral boundary map | Viewed as image | Not a vector layer |
| MEC ward descriptions | Reviewed as PDF | Text descriptions, not GIS geometry |
| UN SALB administrative polygons | Identified | Dataset page lists validated polygons; relevant administrative level not yet inspected |
| MASDAP authoritative source route | Identified | Portal located; no specific city-ward dataset verified |

## Release gate

A boundary is ready for analysis only after the raw vector has been acquired and preserved, source/version/licence documented, checksum recorded, CRS and geometry validated, study extent confirmed, stable identifiers checked, ward count reconciled with its own metadata, and an independent reviewer has approved its intended analytical use.

Do not fabricate a replacement boundary by digitising the MEC map image or by substituting district boundaries for city wards.
