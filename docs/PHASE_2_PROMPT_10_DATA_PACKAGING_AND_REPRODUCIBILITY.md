# Phase 2, Prompt 10: Data packaging and reproducibility

Review date: 31 December 2026  
Working branch: `phase2/prompt-10-data-packaging-reproducibility`  
Baseline: `phase2/prompt-9-final-boundary-qa-metadata`

## Delivery status

This prompt packages the verified metadata, committed vector geometry, QA reports, processing references and reproducibility instructions. The package is not a complete raster-data handover: original source archives, grid GeoTIFFs and analytical raster binaries are not committed to the repository. Their absence is stated rather than hidden.

The machine-readable manifest is `data/reference/phase2_prompt10_delivery_manifest.json`. The audit output is `data/reference/phase2_prompt10_delivery_package_audit.json`.

## Included and verified

- World Bank 26-feature GeoJSON planning-area layer and metadata sidecar.
- One-feature derived city outline and metadata sidecar.
- World Bank source attribution, licence, source archive checksum and source-preservation record.
- NSO 2018 23-ward naming/statistical reference, explicitly without official polygon geometry.
- Frozen analysis grid metadata and checksums.
- Prompt 4 through Prompt 9 QA and decision records.
- Scripts, isolated tests and GitHub Actions workflows for boundary preservation, grid freeze, raster QA, vector QA, metadata reconciliation and package verification.

The audit recomputes SHA-256 from the two committed GeoJSON files and verifies their feature counts. It also checks required metadata records and release constraints.

## Not included as binary data

| Asset | Current state | Required action |
|---|---|---|
| Original World Bank ZIP and shapefile sidecars | Verified checksums recorded; not committed | Retain the separately verified immutable source archive and include it in a controlled data handover |
| Frozen grid and study mask GeoTIFFs | Prompt 6 workflow artifact | Retrieve artifact `phase2-prompt6-frozen-grid-and-mask` from workflow run 52949970471 |
| WorldPop 2024 raster | SHA-256 recorded; binary absent; alpha release | Reacquire exact version and verify checksum before pixel-level QA |
| Landsat L2 scenes | No committed binaries; post-QA union coverage 0.1378%; zero common pixels across five scenes | Reacquire and inspect all scenes; do not publish city-wide thermal findings |
| Sentinel-2 NDVI products | Sidecars exist; binaries absent and review required | Reacquire source scenes and reproduce QA |
| ESA WorldCover 2021 v200 | Sidecar exists; source-provenance checksum and local accuracy assessment absent | Reacquire and verify source binary; complete local accuracy assessment |

A manifest entry or prior checksum is not a substitute for the corresponding bytes. Do not describe absent raster files as delivered.

## Geographic interpretation

The primary geometry is the World Bank 2018 Malawi City Extents layer. The 26 features are classified as provisional planning areas. The historical file name contains “wards”, but the polygons are not confirmed as the 23 NSO census wards or current legal administrative units.

The separate NSO reference contains 23 ward names and population rows. Official NSO polygon geometry was not obtained. The third-party 23-feature candidate remains unconfirmed. No crosswalk, population join or population allocation is approved.

The derived city outline is a dissolve of the 26 planning areas. It is not independent boundary evidence. Structural validity does not establish legal authority, positional accuracy, external completeness or absence of internal gaps.

## Reproduction sequence

Run from the repository root in a Python 3.12 environment.

1. Install the relevant audit dependencies:
   `python -m pip install "shapely>=2.1,<3" "pyproj>=3.6,<4" pytest`
2. Re-run the Prompt 8 geometry audit:
   `python scripts/audit_phase2_vector_products.py --output /tmp/prompt8-vector-qa.json`
3. Run Prompt 9 metadata reconciliation:
   `python scripts/audit_phase2_final_boundary_metadata.py`
4. Run Prompt 10 package verification:
   `python scripts/audit_phase2_delivery_package.py`
5. Run the Prompt 10 isolated tests:
   `python -m pytest -q --confcutdir=qa_tests qa_tests/test_phase2_prompt10_delivery_package.py`

The GitHub Actions workflow runs the inherited vector and metadata gates, Prompt 10 tests and package audit. The generated audit JSON is uploaded as a workflow artifact.

The frozen grid and mask are reproducible from the exact boundary input and the parameters in `data/reference/phase2_prompt6_analysis_geography_grid_freeze.json`, using `scripts/freeze_blantyre_analysis_grid.py`. The workflow artifact preserves the generated binaries. The current manifest records the known checksums; it does not pretend the binaries are in Git.

Raster QA decisions and resampling rules are documented in `data/reference/phase2_prompt7_raster_product_qa.json` and `data/reference/phase2_prompt6_analysis_geography_grid_freeze.json`. Do not interpolate population counts bilinearly. Preserve valid fractions and NoData for continuous products. Use class fractions or documented majority for categorical products.

## Scientific and publication controls

Landsat land-surface temperature is not air temperature, indoor temperature, personal exposure or clinical heat risk. Scenario outputs are not measured outcomes.

Do not publish city-wide Landsat thermal conclusions while the recorded post-QA coverage remains below the threshold and temporal common support is zero. Do not publish policy-facing ward rankings or population comparisons until authoritative geography and a reviewed crosswalk are available.

## Remaining handover requirements

1. Transfer the original immutable source archive and verified delivery package to controlled storage.
2. Retrieve and retain the Prompt 6 grid/mask artifact.
3. Reacquire the exact WorldPop, Landsat, Sentinel-2 and WorldCover source binaries, with checksums and licence/terms records.
4. Resolve current boundary authority, NSO ward geometry and the 23-to-26 crosswalk through authoritative sources.
5. Complete raster pixel-level QA and local WorldCover accuracy assessment.
6. Re-run the package audit after adding any asset; update the manifest and checksums in the same change.

## Acceptance

Prompt 10 passes the repository reproducibility gate when the committed geometry hashes and feature counts match, all required metadata records exist, the release constraints remain intact, tests pass and the workflow artifact is generated.

This acceptance is not equivalent to complete source-data delivery or analytical readiness. The manifest status intentionally records the outstanding external binary handover.

Merge and deployment are not part of this prompt.
