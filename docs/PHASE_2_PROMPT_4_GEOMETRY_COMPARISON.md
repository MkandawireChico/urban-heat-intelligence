# Phase 2, Prompt 4: Acquire and compare Blantyre administrative geometries

Review date: 31 December 2026  
Working branch: `phase2/prompt-4-geometry-comparison`  
Baseline: `phase2/prompt-3-national-boundary-sources`

## Objective

Acquire national administrative geometry and compare Blantyre City with the preserved World Bank 2018 outer outline. Keep the 23 NSO census wards and 26 World Bank provisional planning areas separate.

## COD-AB source acquisition

The current HDX package record `cod-ab-mwi` was queried through the CKAN API in a GitHub-hosted workflow. The GeoJSON resource was downloaded, hashed and inspected.

| Property | Observed value |
|---|---|
| HDX dataset title | Malawi - Subnational Administrative Boundaries |
| Dataset metadata modified | 18 December 2026 |
| Resource | `mwi_admin_boundaries.geojson.zip` |
| Resource ID | `2fdb9fc7-9b8a-44d1-a8e9-b5539f34f36b` |
| Download size | 20,662,864 bytes |
| SHA-256 | `c30ccc4bc1912d35231a19372f9c733e96c846dcd8c466eed94904040fd6671c` |
| HDX licence field | Creative Commons Attribution for Intergovernmental Organisations (CC BY-IGO) |
| ADM2 file | `mwi_admin2.geojson` |
| ADM2 feature count | 32 |
| Geometry type | MultiPolygon |
| CRS | EPSG:4326 |

The archive contains six files: ADM0, ADM1, ADM2, ADM3, admin lines and admin points. The ADM2 layer includes 32 features. The two distinct southern administrative features named Blantyre and Blantyre City have separate P-codes. Blantyre City is `MWI.003.003`; Blantyre is `MWI.003.002`. The comparison uses only the exact Blantyre City feature.

### Version identity caution

The Prompt 3 secondary catalogue screening described COD-AB version 02. The downloaded current HDX package record does not explicitly label the package version in the metadata returned by the API. The selected Blantyre City feature carries `version=1` and `updated=2026-12-18`; its `valid_from` and `valid_to` fields are null. Do not assume this download is identical to the earlier catalogue's v02 snapshot until the source-version lineage is reconciled. The actual resource ID, metadata date, feature fields and checksum above define the acquired source used for this comparison.

## Blantyre City feature inspection

- Exact feature name: Blantyre City.
- ADM2 P-code: `MWI.003.003`.
- Administrative level: 2.
- Geometry: valid MultiPolygon.
- Source CRS: EPSG:4326.
- Source attribute area: 240.403690 km².
- Reprojected geometry area in EPSG:32736: 240.498428 km².
- Feature update field: 18 December 2026.
- Source validity start/end: not populated.

The source attribute area and projected geometry area differ slightly because they are separate area calculations. The projected geometry area is used in the overlay metrics below.

## Outer-boundary comparison

The exact COD-AB Blantyre City feature was compared with the preserved World Bank 2018 city outline. Both were projected to EPSG:32736. Both geometries passed the validity check. No geometry repair was applied before comparison.

| Metric | COD-AB Blantyre City vs World Bank 2018 |
|---|---:|
| COD-AB area | 240.498428 km² |
| World Bank area | 236.380439 km² |
| Intersection | 230.304008 km² |
| Union | 246.574859 km² |
| COD-AB coverage of World Bank | 97.429385% |
| World Bank coverage of COD-AB | 95.761128% |
| Intersection over union | 0.93401253 |
| Symmetric difference | 16.270851 km² |
| Hausdorff distance | 1,419.85 m |

The two outlines overlap strongly but are not identical. The COD-AB polygon covers about 97.43% of the World Bank outline, while the World Bank outline covers about 95.76% of COD-AB. Their symmetric difference is 16.27 km². The Hausdorff distance records the largest separation between the boundaries; it is not a positional-accuracy estimate.

The results support COD-AB as a strong national administrative comparison source. They do not establish which boundary is legally authoritative for the project's study definition, nor whether the difference reflects administrative change, source revision, digitising method or positional accuracy. The 2018 World Bank outline and the COD-AB feature updated in 2026 do not have a confirmed common reference epoch.

## Geographic decision

1. Preserve the World Bank 2018 package and its 26 polygons unchanged.
2. Retain COD-AB Blantyre City ADM2 as a separate outer-boundary reference candidate.
3. Do not replace the World Bank outline at this stage.
4. Do not call the 26 polygons wards.
5. Do not join the 23 NSO ward population records to the 26 polygons.
6. Do not infer a ward crosswalk from the high outer-boundary overlap.
7. Keep the COD-AB version identity reconciliation open.

## Remaining source work

- Acquire and inspect the UN SALB Malawi polygon dataset, including its exact administrative levels, source codes, temporal validity, licence and Blantyre extent.
- Revisit current MASDAP service metadata for any survey-authority city or ward layer.
- Inspect COD-AB ADM3 only as a separate administrative hierarchy. Do not use it as a substitute for the 23 NSO urban wards.
- Reconcile the current HDX resource's feature-level version field with the earlier v02 catalogue description.

## Reproducibility

- Acquisition and comparison script: `scripts/compare_cod_ab_blantyre.py`.
- Hosted workflow: `.github/workflows/phase2-cod-ab-geometry-comparison.yml`.
- Machine-readable comparison: `data/reference/cod_ab_blantyre_geometry_comparison.json`.
- Successful hosted run: `52945464815`.
- Source archive SHA-256 and all comparison metrics are recorded in the JSON report.
- The 20.7 MB source archive is not committed to Git. The download URL and checksum are retained for reproducibility.

## Acceptance

| Requirement | Result |
|---|---|
| Acquire current HDX COD-AB GeoJSON resource | Complete |
| Record resource identity, licence, size and SHA-256 | Complete |
| Inspect ADM2 fields, count, CRS and geometry type | Complete |
| Identify exact Blantyre City feature and P-code | Complete |
| Validate Blantyre City geometry | Complete |
| Compare COD-AB outer boundary with World Bank 2018 outline | Complete |
| Reconcile COD-AB package identity with v02 catalogue | Pending |
| Acquire and inspect SALB geometry | Pending |
| Inspect current MASDAP ward/city layers | Pending |
| Establish vector source for the 23 NSO wards | Not established |
| Authorise crosswalk or boundary replacement | No |
| Update connected branch or deploy | Not performed |

**COD-AB outer-boundary acquisition and comparison are complete. Prompt 4 remains partially complete until the independent SALB comparison and source-version reconciliation are addressed.**
