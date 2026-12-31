# Phase 2, Prompt 8: Vector product QA

Review date: 31 December 2026  
Working branch: `phase2/prompt-8-vector-product-qa`  
Baseline: `phase2/prompt-7-raster-product-qa`  
Status: **Committed vector geometry and NSO statistical reference checks pass. Legal authority, current boundary status and NSO ward geometry remain unresolved.**

## 1. Scope

Prompt 8 performs structural checks on the committed World Bank 2018 Blantyre GeoJSON products, their provenance sidecars, the derived city outline and the NSO 2018 ward-name/population reference.

It does not replace the World Bank geometry, approve a crosswalk, allocate population or certify legal boundary authority.

## 2. World Bank 26-area geometry

The audit reads the actual committed GeoJSON bytes and independently parses all features. It verifies:

- GeoJSON CRS declaration is CRS84 / WGS84.
- Exactly 26 non-empty Polygon/MultiPolygon features.
- Every geometry is valid.
- Required `CODE`, `ID_` and `TA_NAME` attributes are present and unique.
- No positive-area overlaps above 0.01 m² between planning-area pairs.
- Dissolved union area in EPSG:32736 agrees with the frozen reference area.
- The actual file SHA-256 matches the frozen Prompt 6 checksum and source sidecar.
- The embedded source archive checksum matches the verified World Bank archive.

The audit does not repair geometry silently. Any checksum, CRS, validity, identifier or topology failure stops the workflow.

## 3. Derived city outline

The one-feature city GeoJSON is independently parsed and checked for polygon validity. Its geometry is projected to EPSG:32736 and compared with the union of all 26 planning areas.

The acceptance tolerance is 0.01 m² symmetric difference. This tests the internal reproducibility of the derived outline. It is not an independent city-boundary accuracy test because the outline was created from the same 26 source polygons.

## 4. NSO 2018 statistical reference

The audit validates the separate NSO register and population CSV:

- 23 unique ward names.
- 23 population rows with an exact name-set match.
- Population total: 800,264.
- Male: 401,172.
- Female: 399,092.

The NSO record explicitly states `geometry_status = not_obtained`. No official NSO ward polygon is present for direct vector QA.

The third-party 23-feature census-mapping-derived candidate described in Prompt 5 is not substituted for an official NSO vector. Its original custodian, authority and reuse terms still require confirmation.

## 5. Topology and interpretation

The current checks establish structural validity, unique identifiers, no positive-area overlaps and exact equality between the 26-area union and the derived city outline.

They do not establish:
- absence of internal gaps;
- completeness against an independent outer boundary;
- positional accuracy;
- legal or current planning authority;
- equivalence with the 23 NSO census wards.

A zero overlap result is not a gap test. The dissolved city outline is not independent evidence because it is derived from the same polygons.

The source `TOTAL` attribute is zero for every feature. It is not population data. Continue to use `TA_NAME` for display and preserve all source attributes.

## 6. Frozen-grid relationship

The vector union area is checked against the frozen EPSG:32736 reference. The 100 m mask contains 23,636 cell centres, representing approximately 236.36 km². This is a raster cell-centre approximation, not an independent vector boundary check.

## 7. Decisions

1. Preserve the World Bank 26-feature geometry unchanged.
2. Continue to label its features provisional planning areas.
3. Retain the 23 NSO census wards and population reference separately.
4. Do not join or allocate NSO population to the 26 planning areas.
5. Do not label the 26 polygons as NSO census wards.
6. Do not claim current legal boundary authority.
7. Keep the 23-feature third-party candidate separate pending custodian and authority confirmation.

## 8. Reproducibility

- Audit script: `scripts/audit_phase2_vector_products.py`
- Isolated tests: `qa_tests/test_phase2_prompt8_vector_product_qa.py`
- Workflow: `.github/workflows/phase2-vector-product-qa.yml`
- Machine-readable report: `data/reference/phase2_prompt8_vector_product_qa.json`

The workflow installs the geospatial libraries in an isolated GitHub runner, reads the committed geometry files, runs the audit and uploads the report. No local Mac commands or deployment are required.

## 9. Acceptance

| Requirement | Result |
|---|---|
| Validate actual World Bank planning-area GeoJSON | Workflow check |
| Verify checksums and CRS | Workflow check |
| Validate feature counts, geometry types and validity | Workflow check |
| Validate identifiers and duplicate attributes | Workflow check |
| Check positive-area overlaps | Workflow check |
| Verify dissolved union and city outline equality | Workflow check |
| Validate NSO 23-name and population reference | Workflow check |
| Verify official NSO polygon geometry | Not available |
| Establish absence of internal gaps | Not established |
| Confirm current legal boundary authority | Not established |
| Approve crosswalk or population join | No |
| Merge or deploy | Not performed |

**Prompt 8 is complete when the hosted audit passes. Its output is a structural QA decision, not an authoritative boundary certification.**
