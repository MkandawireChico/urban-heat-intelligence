# Blantyre Study Boundary Decision Note

## Decision status

**A provisional 2018 boundary asset has been received and structurally inspected. No ward-level census geography is approved for analysis yet.**

The project must distinguish Blantyre City from Blantyre District and distinguish city administrative / planning units from electoral wards. The available public sources describe more than one geography and must not be treated as interchangeable.

## Evidence reviewed

### World Bank: Malawi City Extents

The World Bank Data Catalog describes a set of polygon shapefiles for Blantyre, Lilongwe, Mzuzu and Zomba, including each city's wards. The Blantyre City ZIP is listed as last updated 2018-02-24. The dataset is public and licensed CC BY 4.0. A Feature Service is also listed.

The user supplied the Blantyre City ZIP for provisional pipeline development. The archive contains one polygon layer, `MWI_BlantyreCity`, with 26 polygon features in EPSG:32736. The source archive SHA-256 is recorded as `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`. Structural checks recorded 26 unique names and IDs, no null/empty or invalid geometries, no positive-area overlaps and a dissolved extent of approximately 236.38 km². The source does not contain a separate city-outline feature; the outline is a dissolved union. The original archive and processed vector delivery are stored separately, not committed to Git. These checks do not prove complete coverage, absence of gaps, positional accuracy or current legal/planning authority.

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
2. The supplied 2018 World Bank layer is retained as a provisional study extent and contains 26 polygons. The NSO report and 2024 draft structure plan describe a 23-ward city structure. The 26-to-23 feature mismatch is unresolved. Do not join census population to the source polygons or publish ward-level results until a reviewed name/ID/spatial crosswalk establishes the correspondence.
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

### Blantyre City Council planning geography

The Blantyre City Council website identifies the Directorate of Town Planning and Estates Services as responsible for the city's planning functions. Its public Town Planning page describes the Blantyre Urban Structure Plan 2024–2039.

A published description of Blantyre City Council's GIS unit states that the Council maintains a geodatabase covering the whole city and that the data is open for public and private planning purposes. This is the strongest direct route identified for obtaining a city-wide planning GIS dataset. The statement comes from a public-facing service description, so the Council must confirm the current dataset, access conditions and exact layers.

Official contact listed by Blantyre City Council:
- Email: info@bcc.mw
- Telephone: +265 1 823 435 / +265 1 820 928
- Office: Kasungu Crescent, Civic Centre, Blantyre
- Town Planning: https://bccmw.com/planning.html
- Council contact page: https://www.bccmw.com/contact.html

The request should go to the Directorate of Town Planning and Estates Services / GIS unit and ask for the current city boundary, ward polygons, stable ward IDs, effective dates, metadata, CRS, licence and a crosswalk to NSO 2018 census wards.

Sources:
- https://bccmw.com/planning.html
- https://www.bccmw.com/contact.html
- https://www.mitc.mw/images/downloads/land-administration/Doing-Business-In-Malawi-BT-City-Council.pdf

### 2018 city council wards versus 2025 electoral boundary review

The NSO 2018 Blantyre City census report lists 23 city wards and reports ward-level population counts for those units. The April 2024 Draft Blantyre Urban Structure Plan also states that Blantyre has 23 wards represented by ward councillors.

Separately, the MEC's Blantyre City constituency and ward descriptions prepared during the 2022 boundary review for the 2025 elections describe nine Blantyre City constituencies, each with three electoral wards (27 ward descriptions in total). The PDF is titled "Constituency and Ward Boundary Descriptions for Confirmation", and the MEC demarcation page labels its maps as proposed. Treat these as the reviewed/proposed electoral geography unless MEC confirms the final legal/effective status and provides the approved vector layer.

The 23-ward city council/census geography and the 27-ward electoral review geography are not interchangeable. Their ward names and boundaries differ. The 2018 NSO population table must not be joined to the 2025 electoral wards without a documented crosswalk and defensible areal allocation method. Prefer the City Council's planning GIS ward layer for a city adaptation-planning product, subject to confirmation of its effective date and current status.

Sources:
- NSO 2018 Blantyre City Report: https://cms.nsomalawi.mw/api/download/305/2018-Census-District-Report-Blantyre-City.pdf
- Draft Blantyre Urban Structure Plan 2024–2039: https://bccmw.com/assets/uploads/2024/04/Draft-Blantyre-Urban-Structure-Plan.pdf
- MEC Blantyre City boundary descriptions: https://demarcation.mec.org.mw/descriptions/BlantyreCity.pdf
- MEC boundary review background: https://mec.org.mw/conclusion-of-constituency-and-ward-boundary-review-exercise-and-submission-of-report-to-the-national-assembly/

## Acquisition status

| Asset | Status | Evidence |
|---|---|---|
| World Bank Blantyre City archive | User supplied and structurally inspected | SHA-256 and validation summary recorded in `data/boundaries/world_bank/blantyre_city_2018.json`; original archive and processed vectors are supplied separately, not committed to Git |
| World Bank Feature Service | Not inspected | Catalog lists service; service endpoint was unavailable in this session |
| MEC 2025 electoral boundary map | Viewed as image | Not a vector layer |
| MEC ward descriptions | Reviewed as PDF | Text descriptions, not GIS geometry |
| UN SALB administrative polygons | Identified | Dataset page lists validated polygons; relevant administrative level not yet inspected |
| MASDAP authoritative source route | Identified | Portal located; no specific city-ward dataset verified |

## Release gate

A boundary is ready for analysis only after the raw vector has been acquired and preserved, source/version/licence documented, checksum recorded, CRS and geometry validated, study extent confirmed, stable identifiers checked, ward count reconciled with its own metadata, and an independent reviewer has approved its intended analytical use.

Do not fabricate a replacement boundary by digitising the MEC map image or by substituting district boundaries for city wards.


## 2026-11-30 boundary reconciliation update

The repository's earlier acquisition table and evidence section were stale. The World Bank archive has since been supplied and structurally inspected. The unresolved issue is no longer basic retrieval. It is the mismatch between the archive's 26 polygon features and the 23 NSO 2018 census wards. The source attribute `TA_NAME` is the preferred display label; source `TOTAL` is zero for all features and is not population.

Next analytical gate: compare all 26 source names/IDs with the NSO 23-ward list and MapAction's ward-name reference. Document exact matches, aliases, splits, merges and unmatched units. If no defensible crosswalk exists, retain the 26-polygon geography for boundary-only city screening and do not produce ward-level population or equity results.


## Prompt 5 update, 31 December 2026

A separate 23-feature 2018 census-mapping-derived candidate geometry was identified in the pinned `openwashdata/wasteskipsblantyre` repository. Its Blantyre names match the 23 NSO reference wards exactly. Hosted comparison against the 26 World Bank planning areas produced 109 positive-area intersections and a many-to-many relationship. The source lineage is promising but the original custodian and official NSO status remain unconfirmed. No population crosswalk is approved. See `docs/PHASE_2_PROMPT_5_CROSSWALK_DECISION.md` and `data/reference/phase2_prompt5_crosswalk_decision.json` for the complete decision and metrics.
