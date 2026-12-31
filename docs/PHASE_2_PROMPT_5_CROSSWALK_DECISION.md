# Phase 2, Prompt 5: Ward crosswalk decision

Review date: 31 December 2026  
Working branch: `phase2/prompt-5-ward-crosswalk-decision`  
Baseline: `phase2/prompt-4-geometry-comparison`  
Status: **Complete as an evidence-led crosswalk decision. No population join or boundary replacement approved.**

## 1. Decision

**Do not approve a direct or population-bearing crosswalk between the 23 NSO 2018 census wards and the 26 World Bank 2018 polygons.**

Retain the 26 World Bank polygons as **provisional planning areas** for the existing analytical pipeline. Retain the 23 NSO 2018 ward records and their 2018 population totals as a separate statistical geography.

A separate 23-feature candidate geometry derived from 2018 census mapping has now been found and compared. It provides a credible basis for further review, but it is distributed through a third-party research repository rather than an official NSO or National Spatial Data Centre endpoint. Its original custodian, authoritative status and reuse terms have not been confirmed.

The overlay is many-to-many, not a simple 1:1 match. Do not assign NSO ward population to World Bank planning areas by name, dominant overlap or area proportion.

## 2. New candidate geometry identified

The repository `openwashdata/wasteskipsblantyre` includes the shapefile:

`vignettes/articles/traditional-authorities/Malawi_TA_2018.shp`

Pinned repository commit: `cc4dc66ff472880f71c17f3a3b15af738a96cec0`.

The repository describes this as a 2018 census boundary layer used in its Blantyre analysis. The embedded ArcGIS metadata provides stronger source lineage:

- Metadata title: `c2018_MPHC_EAs_March_2018_Di6`.
- Source feature class: 2018 Malawi Population and Housing Census enumeration-area mapping.
- Metadata records a dissolve of the 2018 census EA layer by region, district, type name and TA code.
- The resulting layer contains 433 features nationally.
- Source CRS is Arc 1950 / UTM zone 36S, EPSG:20936, as recorded in the ArcGIS metadata.
- The Blantyre City subset contains 23 unique features with unique `TA_CODE` values.
- The 23 candidate feature names match the 23 names in the NSO Blantyre City Report and the project's NSO reference register exactly.
- The source metadata records `TA_NAME` as populated from `TYPE_NAME`.

The repository is licensed CC BY 4.0. This is the licence declared by the redistributing repository. The shapefile sidecar does not identify the original custodian or state the original NSO release and reuse terms. Do not treat the repository licence alone as proof of the original data custodian's terms.

Sources:
- Repository and embedded source files: https://github.com/openwashdata/wasteskipsblantyre/tree/cc4dc66ff472880f71c17f3a3b15af738a96cec0/vignettes/articles/traditional-authorities
- Repository documentation and example: https://openwashdata.github.io/wasteskipsblantyre/articles/examples.html
- NSO Blantyre City Report, ward map and ward population table: https://cms.nsomalawi.mw/api/download/305/2018-Census-District-Report-Blantyre-City.pdf

This candidate is materially stronger than a map-only interpretation. It is still a third-party redistribution of a census-mapping-derived layer, not a direct official NSO vector delivery. The NSO report's map legend also says "TA Boundary" while the report table labels the 23 reporting units as wards. That terminology discrepancy remains unresolved.

## 3. Comparison method

The hosted workflow:

1. Downloads the six shapefile components and metadata sidecar from the pinned external commit.
2. Records byte size and SHA-256 for every acquired component.
3. Validates the source CRS against the ArcGIS metadata and the Arc 1950 / UTM zone 36S WKT.
4. Filters the candidate layer to `DIST_NAME = Blantyre City`.
5. Confirms 23 unique candidate codes and names matching the NSO reference register.
6. Checks candidate and World Bank geometries for empty or invalid features.
7. Reprojects both datasets to EPSG:32736.
8. Calculates every positive-area intersection and both directional coverage fractions.
9. Reconciles the 23-row NSO population transcription to the city totals. It does not join or allocate population.

The source PRJ WKT omits an EPSG authority node. The workflow assigns EPSG:20936 only after validating the CRS name against the WKT and the EPSG code recorded in the companion ArcGIS metadata.

## 4. Geometry comparison results

| Measure | Result |
|---|---:|
| Candidate census-mapping-derived Blantyre features | 23 |
| NSO 2018 reference wards | 23 |
| Exact candidate-to-NSO name-set match | 23 of 23 |
| World Bank provisional planning areas | 26 |
| Candidate city union area | 240.4984 km² |
| World Bank planning-area union | 236.3804 km² |
| Intersection area | 229.8497 km² |
| Union area | 247.0291 km² |
| Candidate city covered by World Bank areas | 95.5722% |
| World Bank areas covered by candidate city | 97.2372% |
| Intersection over union | 0.93046 |
| Symmetric difference | 17.1794 km² |
| Positive ward/planning-area intersection pairs | 109 |
| Pairs covering at least 1% of both intersecting units | 81 |
| Pairs covering at least 5% of both intersecting units | 63 |

Every candidate ward intersects more than one World Bank planning area. Every World Bank planning area intersects more than one candidate ward. The same many-to-many structure persists when an intersection must cover at least 1% of both units.

No candidate ward has a single positive-area World Bank match. No World Bank planning area has a single positive-area candidate ward match. Names alone are not a valid crosswalk.

The candidate city union area is close to the 240.4984 km² OCHA FISS v01 Blantyre City area recorded in Prompt 4. This is a useful area-level consistency check only. It does not prove identical geometry or official ward status.

## 5. Population handling

The NSO 2018 population reference contains 23 named wards and reconciles to:

- City total: 800,264.
- Male: 401,172.
- Female: 399,092.

The crosswalk workflow validates these totals but deliberately does not assign any of these counts to the 26 World Bank planning areas.

An area-weighted allocation would assume a population distribution within each source ward that is proportional to land area. That assumption is not established. A dominant-overlap join would discard the remaining intersections and misrepresent the geometry. Neither method is approved for the current dataset.

## 6. Treatment of the existing GeoJSON filename

The existing file `data/boundaries/processed/blantyre_wards_2018.geojson` contains 26 World Bank features. Its sidecar identifies the source as World Bank Malawi City Extents, dataset 0042046, and explicitly classifies the polygons as provisional planning areas.

The historical basename includes the word "wards", but this does not make the 26 features equivalent to the 23 NSO census wards. The sidecar now carries an explicit filename warning. Continue to use the source ID field for planning-area analysis and preserve the original source attributes.

## 7. Required evidence before approval

A future approval decision requires:

1. NSO or National Spatial Data Centre confirmation that the candidate 23 polygons are the official 2018 Blantyre City census ward boundaries.
2. Confirmation of the original source custodian, the meaning and authority of `TA_CODE`, and the relationship between `TA_NAME`, the NSO report's ward labels and the map legend's "TA Boundary".
3. Confirmation of the original geometry's licence and conditions for redistribution and publication.
4. A reviewed boundary-difference and many-to-many overlay assessment with the authoritative custodian.
5. A documented population allocation method if the analytical unit is to change from the 23 census wards to the 26 planning areas.

Blantyre City Council access is not a dependency for the existing project pipeline. NSO or national geospatial confirmation is still required before policy-facing ward claims.

## 8. Reproducibility

- `scripts/assess_blantyre_ward_crosswalk.py`: pinned acquisition, validation and spatial overlay.
- `tests/test_phase2_prompt5_crosswalk.py`: focused regression tests.
- `.github/workflows/phase2-ward-crosswalk-assessment.yml`: hosted reproducibility workflow.
- `data/reference/phase2_prompt5_crosswalk_decision.json`: compact decision and metric register.
- Workflow run: `52948732244`.
- Full 109-pair overlay matrix and source-component hashes: workflow artifact `phase2-prompt5-candidate-geometry-comparison`.

The comparison is exploratory. It is not an approved administrative crosswalk, population allocation, legal boundary decision or policy-facing ward ranking.

## 9. Prompt 5 acceptance

| Requirement | Result |
|---|---|
| Recheck the 26 World Bank feature identity | Complete; confirmed as the existing provisional planning-area layer |
| Reconcile 23 NSO ward names and population totals | Complete |
| Search for a separate census-mapping-derived 23-feature candidate | Complete |
| Validate candidate source lineage, CRS, names, codes and geometry | Complete for the redistributor's package; original custodian still unconfirmed |
| Compare candidate ward geometry with all 26 World Bank areas | Complete; 109 positive-area pairs |
| Establish one-to-one name or spatial correspondence | Not supported |
| Produce an exploratory many-to-many area-overlap matrix | Complete |
| Approve NSO population joins to the 26 planning areas | No |
| Replace the World Bank project geography | No |
| Retain the 26 planning areas and 23 NSO wards separately | Yes |
| Update connected branch or deploy | Not performed |

**Prompt 5 is complete as a crosswalk decision. The 26-area planning geography remains unchanged. The candidate 23-ward geometry is retained as a separately documented reference pending authoritative confirmation.**
