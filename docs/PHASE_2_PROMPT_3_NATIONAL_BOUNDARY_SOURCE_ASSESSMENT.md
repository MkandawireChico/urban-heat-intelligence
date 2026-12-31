# Phase 2, Prompt 3: Investigate national boundary sources

Review date: 31 December 2026  
Working branch: `phase2/prompt-3-national-boundary-sources`  
Baseline: `phase2/prompt-2-nso-reference-geography`

## Objective

Identify credible Malawi national boundary sources for comparison with the preserved World Bank 2018 Blantyre geography. Do not make access to Blantyre City Council a dependency. Distinguish city-level administrative boundaries from urban census wards and rural Traditional Authorities.

## Source-screening result

The strongest national administrative candidate is the Malawi Common Operational Dataset on Administrative Boundaries (COD-AB), version 02, distributed by OCHA through HDX and attributed to the National Statistical Office of Malawi. The catalogue describes levels ADM1=3, ADM2=32 and ADM3=433. It records source boundary creation on 22 October 2018, humanitarian validity from 5 April 2023 and a quality review dated 4 October 2024. The current catalogue record surfaced an annual update dated 26 January 2026. The exact archive release and feature metadata must be checked after download.

- HDX dataset: https://data.humdata.org/dataset/cod-ab-mwi
- Catalogue description and downloadable formats: https://findgis.com/datasets/ocha/malawi-subnational-administrative-boundaries-cod-ab

The COD-AB source lineage is particularly relevant because NSO is identified as the underlying source. It is a credible candidate for national administrative context and a city-level outer boundary. It is not, based on the public catalogue description, evidence of a 23-polygon Blantyre urban ward layer. The ADM3 level is described in the Malawi boundary package documentation as Traditional Authorities.

## National geospatial authority: UN SALB

The UN Second Administrative Level Boundaries (SALB) catalogue for Malawi identifies the national geospatial information authority as the Surveys Department, National Spatial Data Centre. It exposes validated polygon datasets and lists temporal validity from 22 August 2002 to 27 October 2022, with CSV, Excel, GeoJSON, Shapefile, REST API and map viewer access.

- SALB Malawi: https://salb.un.org/en/data/mwi

This is a useful independent national-authority reference for historical administrative hierarchy and possible outer-boundary comparison. The landing-page metadata does not establish that the dataset contains Blantyre City wards. Its exact administrative levels, feature codes, licence and geometry must be inspected before adoption.

## Malawi Spatial Data Platform (MASDAP)

The current MASDAP landing page describes a public GIS platform and advertises boundary, buildings, climate, elevation, land-cover, health, places, population, transport and water datasets.

- MASDAP: https://masdap.gov.mw/

A historical catalogue entry records a Malawi district-boundary layer attributed to the Department of Surveys, Lilongwe, at a reported scale of 1:250,000. It also records a national boundary layer attributed to the Malawi Surveys Department. The historical layer record was last modified in May 2018. The current individual layer metadata and downloadable binaries were not verified in this review.

- Historical district layer reference: https://www.masdap.mw/layers/geonode%3Amalawi_district_b
- Historical national boundary reference: https://www.masdap.mw/layers/geonode%3Amwi_adm0

MASDAP is a priority discovery route for any survey-authority city or ward layer. Do not assume all layers on the platform share one licence. Inspect the licence and provenance of each layer separately.

## Other sources screened

### COD-EM edge-matched boundaries

OCHA's edge-matched COD-EM product is described as a cartographic derivative. Its publisher documentation says COD-EM does not replace the authoritative COD-AB, although it may be preferred for cartographic use. Treat COD-EM as an optional cartographic comparison, not the administrative authority source.

- Dataset reference: https://data.humdata.org/dataset/cod-em-mwi

### Licensed East View 2018 Census GIS

The public institutional guide describes a reprocessed, licensed census GIS product. Its ADM3 geography is described as Traditional Authority. This is not a public NSO ward boundary source and does not establish the 23 Blantyre urban ward polygons.

- Documentation: https://guides.library.upenn.edu/EastViewCensusGIS/Malawi2018CensusData

### CRAN mwmapdata package

The 2026 `mwmapdata` package documents a reproducible distribution of COD-AB version 02 data. It reports:
- ADM1: 3 regions.
- ADM2: 32 districts, including Blantyre City, Lilongwe City, Mzuzu City and Zomba City as separate city districts.
- ADM3: 433 Traditional Authorities.

It is a convenient secondary distribution and documentation source, not a replacement for inspecting the original OCHA/NSO dataset and licence.

- Package reference: https://cran.r-project.org/web/packages/mwmapdata/refman/mwmapdata.html
- Package source: https://github.com/bitacanalytics/mwmapdata

## Comparative assessment

| Candidate | Provenance / authority | Useful Blantyre level | Ward geometry established? | Decision |
|---|---|---|---|---|
| COD-AB v02 | NSO source, OCHA/HDX distribution | ADM2 city extent; ADM3 contextual units | No | Highest-priority national candidate |
| UN SALB Malawi | National Geospatial Information Authority / Surveys Department identified by UN | Administrative polygons, levels need inspection | No | Independent national reference candidate |
| MASDAP | Malawi spatial-data platform; Surveys Department / NSDC contact | Historic district layer and potential survey-authority datasets | No | Priority discovery route |
| COD-EM | OCHA edge-matched cartographic derivative | Cartographic context | No | Secondary cartographic comparison only |
| East View census GIS | Licensed reprocessed census data | ADM3 Traditional Authority as described publicly | No | Optional licensed research route |
| mwmapdata | Secondary R package distribution of COD-AB v02 | ADM2 city and ADM3 TA | No | Useful metadata and reproducible distribution, not primary source |

## Decision

**No suitable public source for the 23 Blantyre City ward polygons has been established in this prompt.**

COD-AB v02 is the strongest candidate for a national administrative city boundary. SALB provides an independent national-authority reference. MASDAP is the main local catalogue to investigate for survey-authority layers. None of the reviewed catalogue descriptions proves that a downloadable vector for the 23 NSO urban wards is available.

The World Bank 2018 package remains preserved and unchanged. Its 26 polygons remain provisional planning areas. The NSO 23-ward reference remains separate. No crosswalk, population join or boundary substitution is authorised.

## Acquisition and inspection plan

Prompt 4 and subsequent work should acquire the source archives through the public catalogues and inspect:
1. Dataset version, publication date, source organisation and licence.
2. Feature counts, field names, P-codes and Blantyre ADM2/ADM3 records.
3. Geometry type, CRS, validity, extent and coordinate precision.
4. Whether ADM3 units are explicitly Traditional Authorities.
5. SALB administrative level names, temporal validity and source codes.
6. MASDAP service endpoint, downloadable data, metadata and layer-specific reuse terms.
7. City-outline overlap and boundary differences against the preserved World Bank package.

Do not promote an outer-boundary candidate to the analysis geography until the spatial comparison and documentary review are complete. Do not use ADM3 Traditional Authorities as a proxy for the 23 census wards.

## Prompt 3 acceptance

| Requirement | Result |
|---|---|
| Identify national administrative boundary sources | Complete |
| Screen NSO/OCHA COD-AB | Catalogue and metadata screening complete |
| Screen UN SALB | Catalogue and authority metadata screening complete |
| Screen MASDAP | Portal and historical layer catalogue screening complete |
| Assess COD-EM and licensed census GIS alternatives | Complete at metadata level |
| Establish candidate for Blantyre outer administrative extent | COD-AB v02; SALB as independent comparator |
| Establish public vector for 23 NSO wards | Not established |
| Download and inspect candidate source binaries | Not performed |
| Validate candidate geometries | Not performed |
| Make City Council access a dependency | No |
| Change connected branch or deploy | Not performed |

**Prompt 3 catalogue and source screening is complete. Geometry acquisition and comparison remain open.** The next prompt should compare actual acquired geometries, not infer correspondence from catalogue descriptions.
