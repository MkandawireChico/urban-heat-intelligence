# Phase 4 Prompt 10: assemble the reproducible processing pipeline

## Objective

Integrate the documented Phase 4 acquisition, preprocessing, analysis and validation evidence into a reproducible, machine-readable delivery package. Distinguish reproducible processing from analytical acceptance. Do not promote held products, invent missing rasters or imply a complete raw-data rebuild when source files remain in retained workflow artifacts.

## Scope and execution model

The Prompt 10 runner performs repository evidence reconciliation. It verifies all nine Phase 4 status records, frozen geography, OSM freshness, thermal publication status, stage lineage and recorded artifact references. It builds a machine-readable pipeline manifest, a delivery assessment, a product register CSV and SHA-256 checksums for all generated outputs.

The workflow also runs focused regression tests for Phase 4 Prompts 1–9 and Prompt 10 itself. The workflow does not silently reacquire every source raster or rerun unavailable scene processing. Full source rasters are retained in stage-specific GitHub Actions artifacts rather than committed to Git. Their run IDs, artifact IDs and checksums remain part of the provenance chain where recorded.

## Frozen geography

Two grids remain intentionally separate:
- Thermal evidence: EPSG:32736, 30 m, 262,633 study-mask cells, grid template SHA-256 a6eb58c03ebfa931a3bdc7e051002b526e6d9c64a6f52a6c6b0ffbcd99de2774.
- Population and planning-area indicators: EPSG:32736, 100 m, 175 × 216, 23,636 study-mask cells.

The planning geography contains 26 provisional World Bank-derived planning areas. The separate NSO reference contains 23 wards. No approved crosswalk exists. The pipeline performs no cell-level join between the 30 m and 100 m grids.

## Stage and product policy

The product register separates accepted, review-required and analytically held products. No Phase 4 product is promoted to unrestricted analytical acceptance by this orchestration run. Processed products with explicit source, missingness, local accuracy, completeness or temporal limitations remain review-required. Thermal evidence and alternatives without verified pixel-level support remain analytically held.

The 0.990% temporal-union requirement is a project-defined screen, not a published scientific standard. It requires at least 2,601 unique post-QA cells on the frozen 262,633-cell thermal grid. No accepted corrected-grid union result is recorded. The thermal publication hold remains active.

## Known delivery limitations

- Prompt 6 now has two checksum-verified real Sentinel-2 AOI scene rasters and a within-window median, valid-observation count and per-scene masks. These remain review_required; visual review is pending and the two dates do not establish seasonal conditions.
- WorldPop 2024 R2025A v1 is an alpha modelled estimate. 2,053 of 23,636 target cells (8.69%) have no population count; 13 planning areas fall below the descriptive 95% support screen.
- WorldCover 2021 has no local Blantyre reference sample or confusion matrix. Classified-pixel coverage is not thematic accuracy.
- OSM planning-area summaries use the revalidated 1 January 2027 snapshot (198,547 features). Completeness and positional quality remain unknown; the focused extract omits relations and relation-only multipolygons. Retain OpenStreetMap attribution and review ODbL obligations.
- Source dates are asynchronous: WorldCover 2021, WorldPop 2024, Sentinel-2 acquisitions in 2025 and OSM snapshot 1 January 2027.
- ASTER GED is historical emissivity, not contemporaneous LST. ECOSTRESS, MODIS, VIIRS and Sentinel-3 records are catalogue candidates without native raster QA.
- LST is not air temperature, indoor temperature, personal exposure or clinical heat risk. NDVI is spectral greenness, not canopy, shade or cooling.
- No heat-risk score, vulnerability ranking, intervention ranking, NSO population join, thermal gap filling, merge or deployment is authorised.

## Execution

Run the Phase 4 Prompt 10 GitHub Actions workflow. For a local run, install the project geospatial and development dependencies, run the Prompt 10 tests, then execute the manifest builder. The workflow runs the focused regression suite for Prompts 1–10, assembles the manifest and report, verifies output checksums and uploads the delivery package. No merge or deployment occurs.

## Acceptance criteria

- All nine prior status records are present and parse as JSON objects.
- Frozen grid, boundary checksum, planning-area count and OSM snapshot reconcile.
- Thermal publication hold and non-approval constraints are preserved.
- Every product has an explicit classification and reason.
- Missing source rasters and artifact-only provenance are disclosed.
- Tests pass and every generated output checksum verifies.
- The final delivery assessment does not claim unrestricted analytical readiness.


## Verified execution results: 1 January 2027

GitHub Actions run [53191362573](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53191362573) completed successfully. The workflow ran all focused Phase 4 Prompt 1–10 regression tests: 48 passed, zero failed, with 31 warnings. It assembled the manifest, delivery assessment and product register, then verified every generated output checksum.

The artifact is [phase4-prompt10-reproducible-pipeline](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53191362573), ID 18422875145, SHA-256 2b9bc198e54eac37b231ffd7d2b760a45863c627e7e0350a65fc52404e9a7a32. The archive was independently downloaded and its checksum matched the GitHub artifact digest. The three generated output checksums are recorded in data/reference/phase4_prompt10_reproducible_pipeline_status.json.

The delivery assessment records zero accepted products, five review-required products and four analytically held products. This is intentional: the Prompt 10 orchestration verifies reproducibility and evidence lineage; it does not confer analytical acceptance. The run reconciles nine status records, 26 planning areas and the 1 January 2027 OSM snapshot. The thermal publication hold remains active.

The pipeline run is an evidence-reconciliation and regression run, not a full reacquisition or raw-raster rebuild. Source rasters remain in their stage-specific retained artifacts where available. No merge or deployment was performed.


## Real Sentinel-2 NDVI rebuild and integrated verification: 1 January 2027

The dedicated Prompt 6 rebuild workflow [53193117339](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53193117339) completed successfully. It reacquired and checksum-verified all four recorded Sentinel-2 scenes, reproduced NDVI processing summaries and 26-area lineage, then generated AOI clips and multi-scene products for 2025-09-04 and 2025-10-16. November scenes remain excluded. The 63.1359% union-valid fraction refers to the rectangular 10 m raster window, not the study-boundary area. Product status remains review_required; visual review is outstanding.

The integrated Prompt 10 workflow [53193747009](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53193747009) passed 49 tests with zero failures and 31 warnings. It verifies all nine Phase 4 status records, includes the new real-scene NDVI provenance test, assembles the product register and delivery assessment, and verifies generated output checksums. The Prompt 6 artifact is ID 18422382926, SHA-256 d4a9071874ef02d8c8bbb818f622635d9dca492f6388c0e93aabb4d4a30ee4c6. The Prompt 10 artifact is ID 18423486200, SHA-256 64c5487d384cb6923f2bb5c21f2b0dc6cbd0d8a22cf7e8b2a09c5bef68a02ee9.

The source-package rebuild now reprocesses the available Phase 4 sources in one reproducible workflow. It verifies all 53 source-package files (1,888,377,137 bytes), rebuilds WorldPop from its source raster, clips the native WorldCover tile and recalculates class areas, regenerates 26-area OSM indicators from the raw GeoJSON, and rebuilds the two-scene Sentinel-2 NDVI products from checksum-verified scene inputs. Four Copernicus DEM tiles also pass source-package checksum verification, but no terrain derivative is produced. Landsat and ASTER GED thermal products remain analytically held and are not rebuilt. The workflow therefore completes the available-source product rebuild, not a full thermal-data rebuild or a fresh reacquisition from every provider. Visual NDVI review, WorldPop missingness review, local WorldCover accuracy assessment, OSM completeness review, corrected-grid Landsat QA and native ASTER GED export remain outstanding. No merge or deployment was performed.


## Verified available-source rebuild: 1 January 2027

The end-to-end source-package rebuild workflow [53194646915](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53194646915) completed successfully. It verified the 53-file source package (1,888,377,137 bytes), rebuilt 19 product and provenance files (9,192,037 bytes), and independently verified the uploaded artifact digest.

- WorldPop 2024: rebuilt the 100 m EPSG:32736 count raster, valid-source fraction, valid mask and 26-area table. Support exists for 21,583 of 23,636 cells; 2,053 cells remain unsupported. Supported-cell population sum is 977,811.15. This remains a modelled alpha estimate, not a census count.
- ESA WorldCover 2021: re-clipped the original 10 m tile and recalculated 26 planning-area class summaries. The raster contains 2,869,795 classified pixels across 236.289 km². Coverage does not establish local thematic accuracy.
- OpenStreetMap: regenerated 26-area indicators from the raw 198,547-feature GeoJSON snapshot dated 2027-01-01T05:41:48Z. Completeness remains unknown; relations are omitted and ODbL attribution is required.
- Sentinel-2 NDVI: regenerated the within-window median, valid-observation count and two scene masks for 2025-09-04 and 2025-10-16. The union contains 2,363,013 valid pixels, or 63.1359% of the rectangular raster window; this is not city-boundary coverage. There are 2,350,907 pixels with two valid observations.
- Copernicus DEM GLO-30: four source tiles passed SHA-256 checks. No terrain derivative was built in this workflow.

The rebuilt-products artifact is ID 18423362645, SHA-256 51ad6d45a1e3a23a940e28f405dbf9155f689f4b9132d53a86c1eef64c9109a3. The final integrated Prompt 10 assessment [53195165426](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53195165426) passed 52 tests, with zero failures and 37 warnings. Its artifact is ID 18423252643, SHA-256 416b5b861e348416eb9ff5699ad8154d53081a88dae75d939e8da446554b1a77. The artifact was downloaded and independently checksum-verified.

All nine product-register entries remain review-required or analytically held: zero accepted, five review-required and four analytically held. The thermal publication hold is unchanged. No merge or deployment occurred.
