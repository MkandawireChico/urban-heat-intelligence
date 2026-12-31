# Phase 2, Prompt 2: Investigate NSO 2018 reference geography

Review date: 31 December 2026  
Working branch: `phase2/prompt-2-nso-reference-geography`  
Baseline: `phase2/prompt-1-boundary-preservation`

## Objective

Establish what the National Statistical Office (NSO) 2018 material actually documents for Blantyre City. Separate statistical reference information, administrative definitions, map evidence and analysis-ready polygon geometry. Do not create a spatial crosswalk in this prompt.

## Primary official source

**National Statistical Office of Malawi, 2018 Malawi Population and Housing Census: Blantyre City Report, February 2021.**

- Official report PDF: https://cms.nsomalawi.mw/api/download/305/2018-Census-District-Report-Blantyre-City.pdf
- NSO report collection: https://nsomalawi.mw/statistical-report/district-and-constituency-reports-2018-census/
- Map of Blantyre City Showing Wards: printed page viii, PDF page 10.
- Table 1.1, Population Distribution for Blantyre City, Malawi 2018: printed page 2, PDF page 12.
- Table 1.3, Population Density by Ward: PDF page 17.

NSO states that the 2018 Population and Housing Census enumeration took place in September 2018. The Blantyre City report was published in February 2021. The ward population figures are historical census counts, not current population estimates.

## What the NSO report establishes

The report presents 23 named Blantyre City reporting units as wards. Table 1.1 records 23 ward population totals and a city total of 800,264:

| NSO 2018 reference | Value |
|---|---:|
| Named ward records | 23 |
| Blantyre City population | 800,264 |
| Male population | 401,172 |
| Female population | 399,092 |

The transcribed reference table at `data/reference/blantyre_city_2018_ward_population.csv` contains the same 23 named records. The population, male and female totals reconcile to the NSO city totals. The new machine-readable evidence register is `data/reference/nso_2018_blantyre_city_geography.json`.

The report also contains a static map showing the ward arrangement. It is useful as a documentary and visual reference. It is not an analysis-ready spatial dataset: the reviewed report does not supply ward polygons, stable GIS ward codes, a coordinate reference system, georeferencing metadata or machine-readable coordinates.

## Administrative terminology and a source inconsistency

The NSO thematic report **2018 Malawi Population and Housing Census: Spatial Distribution of Population including Urbanization Report** (July 2020) defines a ward as a subdivision of a city, municipal or town council, usually represented by a councillor. It distinguishes this urban unit from a Traditional Authority (TA), which is a rural subdivision ruled by a chief.

Source: https://cms.nsomalawi.mw/api/download/263/Spatial_Distribution_of_Population_Including_Urbanization_Report.pdf

The Blantyre City report is not fully consistent in its own labels:
- The map title and Table 1.1 refer to wards.
- The map legend labels the internal lines “TA Boundary”.
- Some table headings elsewhere use “TA” even though the reported rows are the named Blantyre City wards.
- The NSO thematic report defines TA as Traditional Authority and Ward as a separate urban unit.

This is a documentary ambiguity. The 23 named reporting units should be recorded as NSO-reported Blantyre City wards because Table 1.1 explicitly labels them as wards. The map legend should not be silently reinterpreted. NSO confirmation or an authoritative GIS metadata record is still needed to establish the exact polygon semantics and lineage.

## Public GIS and reference-source investigation

### NSO publication and data portal

The NSO district and constituency report collection provides the official Blantyre City PDF and associated census publications. The public material reviewed provides ward names, population tables and a static ward map. No downloadable NSO Blantyre City ward polygon layer or ward-code register was identified in the reviewed public material.

### Census GIS distribution

The University of Pennsylvania Libraries guide to East View's Malawi 2018 Census GIS collection describes a reprocessed, licensed census GIS product. It identifies ADM3 as Traditional Authority and notes that access is licensed through Penn Libraries or East View. This is not an openly accessible NSO source file and does not establish that an ADM3 Traditional Authority layer contains the 23 urban Blantyre City wards.

Reference: https://guides.library.upenn.edu/EastViewCensusGIS/Malawi2018CensusData

### National administrative boundary products

The NSO/OCHA COD-AB Malawi dataset and the UN Second Administrative Level Boundaries (SALB) material are national administrative reference products. Their administrative levels must be inspected before use. A national ADM2 city/district polygon or ADM3 Traditional Authority polygon is not a substitute for the 23 city wards.

### MapAction map

The MapAction Blantyre City map MA005 v01 is a secondary visual/name cross-check. Its disclaimer does not confer official NSO or government endorsement. It is a PDF map, not an authoritative ward polygon dataset. It must not be used to manufacture GIS boundaries.

## Comparison with the preserved World Bank package

The preserved World Bank Malawi City Extents Blantyre layer contains 26 polygons, sourced from the 2018 catalogue archive. The source layer is `MWI_BlantyreCity`, source CRS EPSG:32736. The processed GeoJSON derivatives retain the 26 features.

The NSO reference contains 23 named census reporting wards. The counts differ by three features. This count difference is a reason to investigate, not proof of a split, merge or boundary change.

At this stage:
- No NSO ward vector geometry has been acquired.
- No authoritative NSO ward codes have been identified in the public report.
- No one-to-one, one-to-many or many-to-one spatial relationships have been established.
- No population join to the 26 World Bank polygons is authorised.
- The World Bank polygons remain 26 provisional planning areas.

A name match, approximate map position, matching city total or count difference does not establish polygon equivalence.

## Reproducibility record

The structured source and unit register is stored in:

`data/reference/nso_2018_blantyre_city_geography.json`

It records:
- NSO publication identity and URLs.
- Census reference period and report page references.
- The 23 source ward labels and 2018 population/sex totals.
- The NSO definition of a ward.
- The map legend terminology inconsistency.
- The absence of a public vector geometry in the reviewed sources.
- Restrictions against premature spatial joins and fabricated crosswalks.

The existing CSV remains the transcribed Table 1.1. The JSON register is a parallel structured evidence record, not a replacement for the original NSO report.

## Prompt 2 acceptance

| Requirement | Result |
|---|---|
| Identify the authoritative NSO 2018 Blantyre City reference | Complete |
| Retrieve and review the official ward map and population table | Reviewed from official NSO PDF |
| Establish the reported ward count and names | 23 named wards |
| Reconcile the transcribed population totals | 800,264 total; 401,172 male; 399,092 female |
| Document NSO ward definition | Complete from NSO thematic report |
| Distinguish wards from Traditional Authorities | Complete, with report-label inconsistency recorded |
| Identify public NSO ward polygon geometry | Not found in reviewed public NSO material |
| Create an NSO-to-World Bank spatial crosswalk | Not attempted; no NSO polygon geometry |
| Change the 26-area geography classification | No; retained as provisional planning areas |
| Update connected branch or deploy | Not performed |

## Acceptance decision

**Prompt 2 reference investigation is complete. Spatial reconciliation is not complete.**

The NSO 2018 material provides a reliable documentary reference for 23 named Blantyre City ward reporting units and their historical census totals. It does not provide the machine-readable polygon geometry needed to prove correspondence with the preserved 26-polygon World Bank package. The terminology inconsistency in the NSO report is explicitly retained for follow-up rather than silently resolved.

Prompt 3 will investigate national and public boundary sources, including the NSO/OCHA COD-AB, UN SALB, MASDAP and other suitable national sources. City Council access is not a dependency.
