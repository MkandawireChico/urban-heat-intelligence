# Phase 2, Prompt 1: Preserve and baseline the World Bank boundary package

Review date: 31 December 2026  
Repository baseline: `fd84aa452f811efda453f8908cebebcd92887fb6`  
Working branch: `phase2/prompt-1-boundary-preservation`

## Objective

Preserve the verified World Bank Malawi City Extents Blantyre package as an immutable historical source. Establish an exact baseline of the source archive, supplied delivery package, committed derivatives and known QA results. Do not attempt NSO reconciliation in this prompt.

## Source identity

- Provider: World Bank Data Catalog.
- Dataset: Malawi City Extents, dataset 0042046.
- Source page: https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents
- Source archive: `mwi_blantyrecity.zip`.
- Source archive SHA-256: `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`.
- Source update date: 24 February 2018.
- Licence: CC BY 4.0.
- Source layer: `MWI_BlantyreCity`.
- Source CRS: EPSG:32736.
- Source features: 26 polygons.

## Preservation evidence

The separately supplied `blantyre_boundary_package.zip` was recorded as verified on 21 December 2026. Its size is 538,547 bytes and its SHA-256 is `696718b3a8cd996aade0207bb3a8c446e340c51f22ed65e9c7ea51948cd7bedb`. Its embedded `source_archive_original.zip` checksum matched the original source archive checksum above.

The delivery package was inspected for:
- Original shapefile components and projection metadata.
- The 26-feature planning-area GeoJSON.
- The derived one-feature city-outline GeoJSON.
- The two-layer GeoPackage.
- The package README and boundary QA report.

The binary source ZIP, delivery ZIP and GeoPackage are not committed in the baseline Git tree. The two processed GeoJSON derivatives and their sidecar metadata are committed. Their Git blob identifiers and sizes are recorded in `data/boundaries/source_package_preservation.json`. Git blob identifiers are not substitutes for SHA-256 file checksums.

## Recorded structural QA

Previously inspected package results report:
- 26 valid source and processed polygon geometries.
- No null or empty geometries.
- 26 unique source identifiers and display names.
- No positive-area overlaps between polygon pairs.
- A dissolved city outline exactly equal to the union of the 26 polygons.
- Symmetric-difference area of 0 m².
- Projected area of approximately 236.3804 km².

These results establish internal package consistency only. They do not establish completeness, absence of gaps, positional accuracy, legal authority or current planning status. Prompt 1 records these prior results. It does not claim a fresh geometry execution.

## Geographic classification

Retain the source features as **26 provisional planning areas**. The NSO 2018 Blantyre City census report lists 23 census wards. The NSO reference is a statistical name-and-population reference, not an acquired polygon layer. No crosswalk is approved.

The source attribute `TOTAL` is zero for all 26 records and must not be interpreted as population. Preserve all original attributes. Use `TA_NAME` for display only, subject to future source-field review.

## Repository preservation

The working branch starts from the Phase 1 completion commit. No original source files are overwritten. The committed GeoJSON files are retained unchanged. The separate original ZIP, delivery ZIP, shapefile sidecars and GeoPackage remain outside the Git tree. The preservation manifest explicitly distinguishes committed derivatives from separately held binary originals.

## Reproducible package audit

`scripts/audit_blantyre_boundary_package.py` provides a read-only package audit. It checks:
- The delivery ZIP SHA-256.
- ZIP CRC integrity and safe member paths.
- Required source, shapefile, GeoJSON, GeoPackage and QA members.
- The embedded original archive SHA-256.

It does not extract files, alter the archive, repair geometry or certify legal status. A successful run validates the supplied package against the recorded identity. Geometry validation remains represented by the previously inspected QA record until a future prompt independently reruns the checks from the original bytes.

## Prompt 1 acceptance

| Requirement | Result |
|---|---|
| Preserve source archive identity | Recorded |
| Preserve delivery package identity | Recorded |
| Distinguish source archive from delivery archive | Recorded |
| Inventory committed derivatives and separately held binaries | Recorded |
| Preserve the 26 original source polygons | Existing committed GeoJSON retained unchanged |
| Preserve source attributes and IDs | Existing source derivatives retained unchanged |
| Record structural QA and limitations | Recorded |
| Create reproducible package audit utility | Added |
| Re-run uploaded binary package audit in this environment | Not run; original ZIP is not mounted in the connected Git workspace |
| Change connected branch or deploy | Not performed |

## Acceptance decision

**Prompt 1 documentation and audit implementation are complete.** The verified source identity and prior QA evidence are recorded in a machine-readable preservation manifest. The original binary archive and GeoPackage are not claimed to have been re-downloaded or rehashed in this prompt. The 26 polygons remain provisional planning areas. The 26-to-23 NSO reconciliation remains open for Prompt 2 onward.
