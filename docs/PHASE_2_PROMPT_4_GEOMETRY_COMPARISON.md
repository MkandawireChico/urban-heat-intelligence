# Phase 2, Prompt 4: Blantyre boundary source acquisition and comparison

Review date: 31 December 2026  
Working branch: `phase2/prompt-4-geometry-comparison`  
Baseline: `phase2/prompt-3-national-boundary-sources`  
Status: **Complete for source screening and available outer-boundary comparisons. No boundary replacement or ward crosswalk approved.**

## 1. Purpose and comparison rules

This prompt acquired and compared available Blantyre City outer-boundary geometries. It also screened the independent SALB and MASDAP candidates. The work keeps three geographies distinct:

- World Bank 2018: one city outline and 26 polygons retained as provisional planning areas.
- NSO 2018 census: 23 named wards and their population reference table.
- National administrative boundary sources: outer city extents and their own administrative codes.

A high city-outline overlap does not establish ward-level equivalence. No population has been joined to the 26 provisional areas.

## 2. NSO-sourced COD-AB version 02

The version 02 geometry was obtained through the `mwmapdata` R package distribution. Its README and build script identify the source as National Statistics Office of Malawi / OCHA HDX COD-AB version 02, valid from 5 April 2023. The distribution contains 32 ADM2 units and 433 ADM3 Traditional Authorities. The 32 ADM2 features include Blantyre City as a separate city district.

The package object is a derived distribution, not the original raw source shapefile. Its build script documents retaining core attributes, transforming geometries to EPSG:4326 and applying `st_make_valid()`.

| Property | Value |
|---|---|
| Distribution repository | `bitacanalytics/mwmapdata` |
| Repository commit | `5c543ddb26e4337db35205338fa1b02c8bb95923` |
| Object | `data/mw_level_2.rda` |
| Git blob SHA | `fae1364cdf5475b424d312ac111d8a0d5271453c` |
| Downloaded object SHA-256 | `16b5815770775288d674fac85ef22042c71fc652eec761b1bbe1bbe51a6041cb` |
| Distribution licence | CC BY 4.0, as stated by the package |
| Layer features | 32 |
| CRS | EPSG:4326 |
| Geometry | MultiPolygon |
| All ADM2 geometries valid | Yes |

The exact Blantyre City feature has P-code `MW315`. Its geometry is valid. The package's city polygon area, reprojected to EPSG:32736, is 240.2912 km².

### Comparison with the World Bank 2018 outline

Both geometries were projected to EPSG:32736. No additional repair was applied during overlay.

| Metric | COD-AB v02 vs World Bank 2018 |
|---|---:|
| COD-AB v02 area | 240.2912 km² |
| World Bank area | 236.3804 km² |
| Intersection | 230.1880 km² |
| Union | 246.4837 km² |
| COD-AB coverage of World Bank | 97.3803% |
| World Bank coverage of COD-AB | 95.7954% |
| Intersection over union | 0.9339 |
| Symmetric difference | 16.2957 km² |
| Both geometries valid | Yes |

The outlines overlap strongly but are not identical. The difference is not evidence of an error in either source. The sources have different provenance and reference dates. These metrics do not establish legal authority, positional accuracy or a definitive study-area boundary.

## 3. Current OCHA FISS COD-AB resource

A separate current HDX resource was also downloaded and inspected. It must not be conflated with the NSO-sourced version 02 package above.

The acquired resource is published by OCHA Field Information Services Section. Its source documentation identifies OCHA/WFP country-office boundaries edge-matched to the FAO GAUL national outline. An independent current index identifies the dataset as version 01, valid from 24 April 2025, with 32 ADM2 and 432 ADM3 features. Its platform catalogue revision is separate from the dataset's internal version field.

| Property | Value |
|---|---|
| Resource | `mwi_admin_boundaries.geojson.zip` |
| Resource ID | `2fdb9fc7-9b8a-44d1-a8e9-b5539f34f36b` |
| Download size | 20,662,864 bytes |
| SHA-256 | `c30ccc4bc1912d35231a19372f9c733e96c846dcd8c466eed94904040fd6671c` |
| Licence | CC BY-IGO |
| ADM2 features | 32 |
| ADM3 features | 432 |
| Selected city feature | Blantyre City |
| P-code | `MWI.003.003` |
| Feature version/update fields | `1` / 18 December 2026 |

The exact Blantyre City feature is valid. Its EPSG:32736 area is 240.498428 km². Compared with the World Bank outline, intersection over union is 0.93401253 and symmetric difference is 16.270851 km².

This current FISS resource and the NSO-sourced v02 package produce very similar city-outline agreement against the World Bank baseline. They remain separate source series. Their P-code systems differ: `MW315` in the packaged NSO v02 distribution and `MWI.003.003` in the current FISS resource. Do not join the codes without a documented crosswalk.

## 4. UN SALB Malawi

The UN SALB page identifies the national contributor as the National Geospatial Information Authority, Surveys Department, National Spatial Data Centre. Its listed validated administrative polygon dataset has temporal validity from 22 August 2002 to 27 October 2022.

The SALB programme publishes first- and second-level administrative geography at 1:1,000,000 scale. This is a useful national authority reference, but the scale is not suitable evidence for detailed urban ward delineation.

The automated hosted inspection retrieved the old Malawi page URL, but it redirected to the general UN SALB programme page and exposed no Malawi GeoJSON, Shapefile or REST API download link. No SALB binary was acquired or compared. SALB therefore remains a metadata-only reference in this prompt. The applicable Terms of Use were not retrieved, so the 2026 contribution terms are not treated as a complete reuse licence.

## 5. MASDAP Blantyre boundary

MASDAP catalogue metadata identifies a resource named `blantyre_boundary`:

- Resource ID: `c874a25e-52a1-4fd0-b1a3-49dee9031ce7`.
- Publication date: 16 January 2019.
- CRS: EPSG:32736.
- Extent: X 684256.0625 to 729506.0625; Y 8228404.0 to 8302343.5.
- Licence: not specified.
- Temporal validity: not specified.

The MASDAP WFS service is publicly indexed. The hosted inspection attempted its advertised WFS endpoint. HTTP redirected to HTTPS, where the server presented an expired TLS certificate. The geometry could not be retrieved securely. No geometry was inspected or compared. The unspecified licence and date are additional reasons not to accept this layer as project boundary data.

No public MASDAP vector for the 23 NSO urban wards was established.

## 6. Source decision

| Source | Evidence obtained | Project treatment |
|---|---|---|
| World Bank 2018 | Preserved source package and existing 26 polygons | Retain as the provisional project geography |
| NSO-sourced COD-AB v02 | 32 ADM2 geometry package and Blantyre City comparison | Accept as a national outer-boundary comparator, not as ward geometry |
| OCHA FISS v01 | Current downloaded ADM2 package and Blantyre City comparison | Retain as a separate current outer-boundary comparator |
| UN SALB | National authority and temporal/scale metadata; no binary | Reference only; no geometry admitted |
| MASDAP | Blantyre boundary catalogue metadata; no secure geometry download and no specified licence | Reference only; no geometry admitted |

The two COD-AB outer extents show approximately 93.4% intersection over union with the preserved World Bank city outline. This supports the World Bank outline as a broadly consistent city-scale baseline for continued analytical preparation. It does not resolve the remaining boundary differences or establish a legal boundary.

Decisions:

1. Preserve the World Bank 2018 package and its 26 polygons unchanged.
2. Retain the NSO-sourced COD-AB v02 and current OCHA FISS v01 as separate outer-boundary comparators.
3. Do not substitute either comparator for the World Bank outline at this stage.
4. Keep the 26 World Bank polygons labelled **provisional planning areas**, not wards.
5. Keep the 23 NSO census wards as a separate statistical geography.
6. Do not create a ward crosswalk or join the 23 ward population records to the 26 provisional areas.
7. Do not make Blantyre City Council access a project dependency.

## 7. Reproducibility and files

- `scripts/compare_cod_ab_blantyre.py`: current OCHA FISS resource acquisition and comparison.
- `scripts/compare_cod_ab_v02_blantyre.R`: NSO-sourced COD-AB v02 packaged geometry acquisition and comparison.
- `scripts/inspect_salb_masdap_sources.py`: hosted SALB and MASDAP source inspection.
- `.github/workflows/phase2-cod-ab-geometry-comparison.yml`: current OCHA FISS workflow.
- `.github/workflows/phase2-cod-ab-v02-geometry-comparison.yml`: NSO-sourced v02 workflow.
- `.github/workflows/phase2-salb-masdap-source-inspection.yml`: SALB and MASDAP source inspection workflow.
- `data/reference/cod_ab_blantyre_geometry_comparison.json`: current OCHA FISS comparison.
- `data/reference/cod_ab_v02_blantyre_geometry_comparison.json`: NSO-sourced COD-AB v02 comparison.
- `data/reference/phase2_prompt4_independent_source_assessment.json`: source provenance and acceptance decisions.
- `data/reference/salb_masdap_source_inspection.json`: hosted source inspection result.
- Successful NSO COD-AB v02 comparison workflow: run `52946992092` (all steps passed). A later report-format-only cleanup run is being checked separately.

The original COD-AB archives and the derived RDA were not committed as large binary data. Their resource IDs, repository commit/blob identity and checksums are recorded for reproducibility.

## 8. Prompt 4 acceptance

| Requirement | Result |
|---|---|
| Acquire and inspect current OCHA FISS COD-AB resource | Complete |
| Identify exact Blantyre City ADM2 feature | Complete |
| Compare current OCHA FISS city outline with World Bank outline | Complete |
| Identify and acquire NSO-sourced COD-AB v02 packaged geometry | Complete |
| Validate v02 ADM2 geometry and compare Blantyre City outline | Complete |
| Screen UN SALB metadata, scale and availability | Complete; geometry unavailable from current page |
| Screen MASDAP Blantyre boundary metadata and WFS availability | Complete; geometry blocked by expired TLS certificate and licence unspecified |
| Establish a public vector source for the 23 NSO wards | Not established |
| Authorise a ward crosswalk or population join | No |
| Replace the World Bank boundary | No |
| Update the connected branch or deploy | Not performed |

**Prompt 4 is complete as a source acquisition, source screening and city outer-boundary comparison task. The final analysis geography remains provisional and will be frozen only in Prompt 6 after the remaining geographic and grid decisions.**
