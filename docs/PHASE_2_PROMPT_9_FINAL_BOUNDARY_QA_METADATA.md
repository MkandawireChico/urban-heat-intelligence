# Phase 2, Prompt 9: Final boundary QA and metadata

Review date: 31 December 2026  
Working branch: `phase2/prompt-9-final-boundary-qa-metadata`  
Baseline: `phase2/prompt-8-vector-product-qa`

## Purpose

Consolidate the verified boundary source record, processing metadata, checksums, feature counts, CRS, identifiers, NSO distinction and frozen-grid relationship. This is a provenance and metadata gate. It does not certify legal boundary authority or positional accuracy.

## Source and licence

- Provider: World Bank Data Catalog.
- Dataset: Malawi City Extents, dataset 0042046.
- Source page: https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents
- Source archive: https://datacatalogfiles.worldbank.org/ddh-published/0042046/1/DR0052566/mwi_blantyrecity.zip
- Recorded licence: CC BY 4.0.
- Source last updated: 24 February 2018.
- Shapefile metadata creation date: 15 December 2016.
- Source archive SHA-256: `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`.

The original archive checksum was verified against the source archive extracted from the delivery package. The processed planning-area GeoJSON checksum is `16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291`. The derived city outline checksum is `b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73`.

## Final product register

| Product | Features | CRS | SHA-256 |
|---|---:|---|---|
| World Bank planning areas | 26 | EPSG:4326 | `16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291` |
| Derived city outline | 1 | EPSG:4326 | `b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73` |

The 26-feature layer preserves source attributes. `CODE`, `ID_` and `TA_NAME` were checked for uniqueness in Prompt 8. Use `TA_NAME` for display. The source `TOTAL` attribute is zero for all features and is not population data.

The historical filename contains “wards”. The project classification is 26 provisional planning areas, not confirmed legal wards and not the 23 NSO census wards.

The one-feature city outline is the dissolved union of the 26 planning areas. It is not an independently sourced boundary.

## NSO statistical reference

The separate NSO 2018 reference records 23 census ward names and matching population rows. Official downloadable NSO ward polygon geometry was not obtained. The 23-feature third-party census-mapping-derived candidate remains unconfirmed and separate.

No crosswalk, population join or population allocation between the 23 NSO wards and 26 World Bank planning areas is approved.

## Frozen analysis grid

- CRS: EPSG:32736.
- Resolution: 100 m.
- Dimensions: 175 × 216.
- Inside-mask cells: 23,636.
- Grid template SHA-256: `48c022b289f2a1f955389e232bb2959305559bf28f0b9e502746ec1b79d50e59`.
- Mask SHA-256: `19755d1a5aba614fe24d1fcca8059d58d411ce178e542f8293a2b0724596396b`.

The cell-centre mask is an approximation on the frozen grid. It is not an independent boundary validation and does not imply 100 m positional accuracy.

## QA gates and limitations

Prompt 8 independently checked the committed GeoJSON bytes, CRS declarations, feature counts, geometry validity, unique identifiers, positive-area overlaps, dissolved area and equality between the planning-area union and derived outline. Prompt 9 reconciles the source and processed metadata with the frozen geography.

The following remain unresolved:
1. Current legal or planning boundary authority and effective date.
2. Official NSO 2018 ward polygon geometry.
3. Custodian and reuse terms for the third-party 23-feature candidate.
4. An authoritative 23-to-26 crosswalk.
5. Independent outer-boundary evidence to assess completeness and internal gaps.
6. Positional accuracy against authoritative control data.

A no-overlap result does not prove absence of gaps. The dissolved outline is not independent evidence. Do not publish policy-facing ward rankings or allocate NSO population to the 26 planning areas.

## Reproducibility

- Prompt 8 vector audit: `scripts/audit_phase2_vector_products.py`
- Prompt 9 metadata audit: `scripts/audit_phase2_final_boundary_metadata.py`
- Prompt 9 isolated tests: `qa_tests/test_phase2_prompt9_final_boundary_metadata.py`
- Workflow: `.github/workflows/phase2-final-boundary-metadata.yml`
- Machine-readable register: `data/reference/phase2_prompt9_final_boundary_metadata_register.json`

The workflow reruns the Prompt 8 geometry audit, runs Prompt 9 metadata tests, generates the consolidated register and uploads the register as a workflow artifact.

## Acceptance

Prompt 9 passes when the hosted workflow confirms the inherited geometry checks, the metadata reconciliation tests pass and the machine-readable register is generated. Passing does not resolve the authority, crosswalk or positional-accuracy gates.

Merge and deployment are not part of this prompt.
