# Blantyre study boundary and ward reconciliation

Review date: 21 December 2026
Project: Urban Heat Intelligence
Study area: Blantyre City, Malawi
Status: provisional boundary only; official geometry confirmation outstanding

## 1. Decision

Do not describe the current project boundary as the official current Blantyre City boundary. The World Bank Malawi City Extents archive is a historical 2018 candidate used for pipeline development. It contains 26 polygon features in EPSG:32736 and no separately supplied city-outline feature. The provisional city outline is the dissolved union of those 26 polygons.

The National Statistical Office (NSO) 2018 Blantyre City census report identifies 23 census wards. The 26 World Bank polygons have not been reconciled to those 23 statistical units. No NSO ward population values are to be joined to the 26 polygons, and no result is to be labelled as a census-ward result until a reviewed crosswalk exists.

## 2. Evidence reviewed

| Source | What it establishes | What it does not establish | Use in this project |
|---|---|---|---|
| World Bank Malawi City Extents, dataset 0042046 | Public CC BY 4.0 archive; Blantyre layer last updated 2018-02-24; 26 polygon features | Current legal boundary, current planning extent, or equivalence to NSO census wards | Provisional geometry only |
| NSO 2018 Blantyre City Census District Report | 23 census ward names, ward-level 2018 population tables and a ward map | Downloadable vector geometry or current boundary status | Statistical unit reference and ward-name authority for the 2018 census |
| Blantyre City Council Town Planning page and Draft Urban Structure Plan 2024-2039 | Council planning context; the linked plan is explicitly a draft and distinguishes the existing city boundary from proposed extensions | Final legal adoption or downloadable authoritative boundary geometry | Request current city boundary and extension status from Council; keep extensions separate |
| Malawi Electoral Commission boundary-review material | Electoral constituencies and proposed electoral ward/constituency boundary descriptions | City planning or census geography | Context only; do not substitute electoral units for census wards |
| MapAction Blantyre map series (2023) | A 23-ward map and ward codes useful for a name/code cross-check | Official endorsement or legal authority; its map credits multiple secondary sources | Independent visual and naming cross-check only |
| UN Second Administrative Level Boundaries (SALB), Malawi | Validated national administrative-unit dataset with temporal validity ending 2022-10-27 | Confirmation that a particular polygon is the current City Council boundary or census ward | Obtain and inspect the relevant administrative level; use as a national framework cross-check |

## 3. Existing World Bank geometry QA

The committed QA record reports:

- Source archive SHA-256: `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`.
- Source layer: `MWI_BlantyreCity`.
- Source CRS: EPSG:32736.
- Features: 26 polygons.
- Valid geometries: 26; null or empty geometries: 0.
- Unique source IDs and ward names: 26 each.
- Positive-area overlapping pairs: 0.
- Dissolved area: approximately 236.38 km².
- WGS84 bounds: 34.963576, -15.891652, 35.125586, -15.697246.
- The source `TOTAL` field is zero for every feature and is not population data.

These are structural checks only. They do not establish completeness, absence of gaps, positional accuracy, current legal status or correspondence with census wards.

The source archive and full-resolution processed vectors are not committed to this Git branch. The repository contains the source metadata and QA report; the full boundary delivery package is stored separately. Reacquire or obtain the exact package before reproducing file-level checks in a fresh environment.

## 4. Official geometry request

Request the following from Blantyre City Council and the National Spatial Data Centre / Surveys Department:

1. Current legally recognised Blantyre City boundary polygon.
2. Current official ward polygons for Blantyre City, with ward names and stable codes.
3. The effective date, approval instrument or legal reference for each boundary version.
4. Coordinate reference system, scale or positional accuracy, source survey date and metadata.
5. A written explanation of how current ward units relate to the 23 NSO 2018 census wards.
6. Confirmation of whether proposed urban extension areas have been approved, and separate polygons and effective dates if approved.
7. Licence, attribution, redistribution and publication conditions.

Preferred formats: GeoPackage or Shapefile with complete sidecar files; GeoJSON is acceptable if CRS and encoding are documented. Preserve the supplied original unchanged.

## 5. Reconciliation procedure

When official geometry is received:

1. Preserve the original delivery and compute SHA-256 for every file.
2. Record custodian, receipt date, source version, legal reference, licence, CRS, scale and metadata.
3. Inspect layer names, geometry types, feature counts, stable identifiers, nulls, duplicates, invalid geometries and coordinate bounds.
4. Compare the official city polygon with the World Bank dissolved 2018 outline. Report symmetric difference, intersection-over-union, area difference and boundary displacement; do not silently snap or repair.
5. Compare official ward polygons with the NSO 2018 ward map and the World Bank 26 polygons. Use name/code evidence and spatial overlay. Record one-to-one, one-to-many, many-to-one and unmatched relationships.
6. Build a reviewed crosswalk only where documentary and spatial evidence support the relationship. Preserve unresolved cases as unresolved.
7. Keep the official current city boundary, census statistical wards, electoral wards and proposed extension areas as separate geography layers.
8. Obtain independent review before using the geometry for population-weighted analysis or public ward-level claims.

## 6. Current acceptance state

| Requirement | State | Evidence needed to close |
|---|---|---|
| Historical Blantyre candidate boundary identified | Complete | World Bank catalogue and source metadata |
| 2018 candidate geometry structurally assessed | Previously reported complete | Reproduce from exact archive and processed package in the current acquisition environment |
| Current legally recognised city boundary confirmed | Open | Council / national custodian geometry and legal reference |
| Official current ward geometry confirmed | Open | Council / national custodian ward layer and metadata |
| 26 World Bank polygons reconciled to 23 NSO census wards | Open | Reviewed spatial and documentary crosswalk |
| Proposed extension areas confirmed | Open | Council approval status and separate geometry |
| Boundary approved for policy-facing analysis | Blocked | Close all applicable items above and record independent review |

## 7. Sources

- World Bank, Malawi City Extents: https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents
- NSO, 2018 Blantyre City Census District Report: https://cms.nsomalawi.mw/api/download/305/2018-Census-District-Report-Blantyre-City.pdf
- NSO, District and Constituency Reports 2018 Census: https://nsomalawi.mw/statistical-report/district-and-constituency-reports-2018-census/
- Blantyre City Council Town Planning: https://bccmw.com/planning.html
- Draft Blantyre Urban Structure Plan 2024-2039: https://bccmw.com/assets/uploads/2024/04/Draft-Blantyre-Urban-Structure-Plan.pdf
- Malawi Electoral Commission boundary review: https://www.demarcation.mec.org.mw/?mapview=Blantyre
- MapAction, Blantyre City district and ward map series: https://maps.mapaction.org/dataset/eef70b01-b110-4ee9-b882-7aeae38acddd/resource/949ca120-d209-4ad5-97c0-c0e3fcb19a5c/download/ma005_v01_map_series_districts_with_tradauthority-300dpi.pdf
- UN SALB, Malawi: https://salb.un.org/en/data/mwi

## 8. Interpretation safeguards

A boundary match is not evidence of heat exposure. Census population is not a current population count. A ward name match alone does not establish polygon equivalence. Electoral geography is not a substitute for census or planning geography. Do not publish ward rankings, population-weighted exposure, or intervention priority claims until the boundary and population units are reconciled and the underlying raster products pass their own quality checks.


## 9. Uploaded package verification (21 December 2026)

The project received `blantyre_boundary_package.zip` and inspected every listed component. The delivery package SHA-256 is `696718b3a8cd996aade0207bb3a8c446e340c51f22ed65e9c7ea51948cd7bedb`. Its embedded `source_archive_original.zip` SHA-256 is `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`, matching the checksum previously recorded in the repository.

Independent checks against the uploaded files confirmed:

- Original shapefile: 26 Polygon features in EPSG:32736.
- Processed ward GeoJSON: 26 Polygon features in EPSG:4326.
- Processed city GeoJSON: one Polygon in EPSG:4326.
- GeoPackage: `wards` and `city_boundary` layers in EPSG:32736.
- All inspected geometries are valid; no null or empty geometries were found.
- All 26 ward display names and source identifiers are unique.
- Processed source identifiers match the original shapefile identifiers.
- The union of the 26 ward geometries equals the derived city outline exactly; symmetric-difference area is 0 m².
- Projected ward area sum is 236.3804388 km²; derived city area is 236.3804388 km².

The 26 source display names are listed in `data/boundaries/BOUNDARY_QA_REPORT.json`. The difference from the 23 NSO 2018 census wards is still unresolved. The package has been verified for integrity and internal geometry consistency, not legal authority or census-ward equivalence.

The QA record was updated at `data/boundaries/BOUNDARY_QA_REPORT.json`; acquisition notes were updated in `data/boundaries/README.md`. The uploaded ZIP remains the source delivery in this conversation. Binary ZIP and GeoPackage files have not been committed to Git.


## 10. NSO 2018 ward-name register verification (21 December 2026)

The National Statistical Office's 2018 Blantyre City Report explicitly provides a map titled "Map of Blantyre City Showing Wards" on report page viii and Table 1.1, "Population Distribution for Blantyre City, Malawi 2018", on report page 2. The report identifies 23 census wards and gives 2018 population counts for each.

The 23 names transcribed from the NSO map and checked against Table 1.1 are:

1. Michiru Ward
2. Mbayani Ward
3. Misesa Ward
4. Nkolokoti Ward
5. South Lunzu Ward
6. Namiyango Ward
7. Mapanga Ward
8. Mzedi Ward
9. Soche West Ward
10. Ndirande Gamulani Ward
11. Ndirande Matope Ward
12. Ndirande Makata Ward
13. Chilomoni Ward
14. Blantyre South Ward
15. Chigumula Ward
16. Green Corner Ward
17. Blantyre City Centre Ward
18. Bangwe Mthandizi Ward
19. Bangwe Ward
20. Namalimwe Ward
21. Nyambadwe Ward
22. Soche East Ward
23. Limbe Central Ward

The repository reference file `data/reference/blantyre_city_2018_ward_population.csv` contains 23 rows, 23 unique ward names and an exact name-set match to the NSO report table. A machine-readable reference register is stored at `data/boundaries/NSO_2018_WARD_REFERENCE.json`.

This confirms the census ward naming and statistical reference, not the polygon geometry. The NSO report contains a map image, but the reviewed report and catalogue materials do not provide downloadable ward vectors. The 26 World Bank polygons remain unreconciled. No spatial crosswalk has been created and no population values have been assigned to those 26 polygons.

The 2025 electoral boundary review is a separate electoral geography and must not be used as the census ward geometry. The project should request city-planning ward polygons from Blantyre City Council's Directorate of Town Planning and Estates Services / GIS unit, and confirm the census geography and source vector with NSO and the National Spatial Data Centre / Department of Surveys.

Source: NSO, 2018 Malawi Population and Housing Census: Blantyre City Report, map page viii and Table 1.1, page 2: https://cms.nsomalawi.mw/api/download/305/2018-Census-District-Report-Blantyre-City.pdf
