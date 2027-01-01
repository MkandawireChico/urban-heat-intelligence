# Phase 4 Prompt 9: spatial alignment and cross-indicator QA

Review date: 1 January 2027  
Branch: `phase4/prompt-9-spatial-cross-indicator-qa`

## Objective

Validate spatial compatibility, planning-area identity, support and temporal interpretation across the outputs produced in Phase 4 Prompts 1–8. Produce one reproducible planning-area QA table without pretending the source rasters share a cell grid or a common observation date.

This is a provenance and compatibility assessment. It does not approve indicators or publish heat-risk results.

## Frozen geography and grids

The shared planning-area join key is `ID_` across 26 provisional World Bank-derived planning areas.

- Planning-area geometry SHA-256: `16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291`.
- Dissolved study-boundary SHA-256: `b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73`.

Two grids are intentionally distinct:

| Use | CRS | Resolution | Dimensions | Inside-mask cells |
|---|---|---:|---:|---:|
| Population and Phase 2 planning-area analytical grid | EPSG:32736 | 100 m | 175 × 216 | 23,636 |
| Thermal coverage grid | EPSG:32736 | 30 m | 580 × 718 | 262,633 |

A shared CRS does not mean cell alignment. The transforms, origins, resolutions and study-mask denominators differ. Prompt 9 therefore performs no raster-cell join, resampling or forced raster alignment. It joins independently calculated planning-area summaries by exact `ID_` only. Thermal remains a separate evidence stream and contributes no per-area thermal values to the integrated table.

## Source compatibility checks

The builder validates:
- 26 unique, non-empty `ID_` values in every input.
- Exact membership equality across WorldPop, WorldCover, all four Sentinel-2 NDVI dates and OSM.
- The expected planning-area and dissolved-boundary SHA-256 values.
- WorldPop valid plus NoData pixel-count reconciliation and valid-fraction reconciliation.
- WorldCover class fractions summing to one, valid support fractions and zero unsupported class codes.
- NDVI valid fractions, finite statistics, the [-1, 1] range and ordered p10/median/p90 values.
- Positive OSM planning-area denominators and preservation of unknown completeness status.
- The separate frozen 100 m and 30 m grid definitions and the thermal 0.990% project-defined target.

The package records support, source dates and provenance. It does not treat differing pixel counts as errors because source resolutions and zonal sampling differ. It does not turn missing values into zero.

## Verified support results

A 95% area-level valid-pixel fraction is used as a descriptive support screen in this QA report. It is not a universal scientific acceptance standard.

| Source | Areas at or above 95% | Areas below 95% | Minimum valid fraction |
|---|---:|---:|---:|
| WorldPop 2024 | 13/26 | 13/26 | 53.16% |
| WorldCover 2021 | 26/26 | 0/26 | 100% |
| Sentinel-2 NDVI, 4 Sep 2025 | 25/26 | 1/26 | 93.19% |
| Sentinel-2 NDVI, 16 Oct 2025 | 26/26 | 0/26 | 99.71% |
| Sentinel-2 NDVI, 2 Nov 2025 | 4/26 | 22/26 | 0% |
| Sentinel-2 NDVI, 28 Nov 2025 | 0/26 | 26/26 | 0% |

WorldPop valid fractions range from 53.16% to 100%, with a median of 95.50%. Missing population cells are not imputed. The WorldPop product is a modelled estimate, not census observation.

WorldCover's 100% classified-pixel coverage does not establish local classification accuracy. No Blantyre reference sample or confusion matrix exists.

The September and October NDVI scenes have broad area support, though September has one area below 95%. The November scenes have weak support: only four areas meet 95% on 2 November, and none meet 95% on 28 November. Do not use the November scenes for an area-wide comparison or describe September-to-November values as a validated seasonal trend. NDVI represents spectral greenness, not canopy, shade or cooling.

OSM has 26 area records and its completeness status remains unknown. The source is volunteered geographic information. A mapped zero does not establish real-world absence.

## Temporal compatibility

The joined indicators are asynchronous:
- WorldCover: 2021.
- WorldPop: 2024.
- Sentinel-2: four individual acquisitions from September to November 2025.
- OSM: snapshot base timestamp 26 December 2026.

These dates do not form a common temporal baseline. The integrated table is a collection of separately dated contextual indicators, not a simultaneous city-state observation. The September and October NDVI difference is retained as descriptive-only metadata and is not a validated vegetation trend.

## Thermal evidence boundary

The corrected 30 m EPSG:32736 thermal grid has 262,633 study-mask cells. The project-defined temporal-union screen is 0.990%, equivalent to at least 2,601 distinct post-QA valid cells. This threshold is not a published scientific standard.

Prompt 5's thermal publication hold remains in force. No accepted citywide thermal layer is available to join. No thermal gap filling, heat-risk score, population-weighted heat-risk estimate or intervention ranking is generated by Prompt 9.

## Outputs

- `scripts/build_phase4_prompt9_spatial_cross_indicator_qa.py`
- `qa_tests/test_phase4_prompt9_spatial_cross_indicator_qa.py`
- `.github/workflows/phase4-prompt9-spatial-cross-indicator-qa.yml`
- `data/reference/phase4_prompt9_spatial_cross_indicator_qa_status.json`
- JSON QA report: `phase4_prompt9_spatial_cross_indicator_qa.json`
- CSV table: `phase4_prompt9_planning_area_cross_indicator_qa.csv`
- Output checksum manifest: `phase4_prompt9_output_checksums.json`

## Reproducible execution

Run the GitHub Actions workflow `Phase 4 Prompt 9 - spatial cross-indicator QA` or execute:

```bash
python -m pytest qa_tests/test_phase4_prompt9_spatial_cross_indicator_qa.py -q
python scripts/build_phase4_prompt9_spatial_cross_indicator_qa.py
```

The workflow runs six focused tests, compiles JSON and CSV outputs, writes SHA-256 checksums and uploads a 90-day artifact. It does not deploy or merge.

## Verified execution: 1 January 2027

GitHub Actions run [53184911714](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53184911714) completed successfully.

- Tests: 5 passed.
- All 26 planning-area IDs matched across seven source summaries (WorldPop, WorldCover, four NDVI dates and OSM).
- No duplicate, missing or unexpected planning-area IDs.
- Both boundary hashes verified.
- Both distinct grid definitions verified.
- Population support reconciliation, WorldCover class-fraction checks and NDVI value/range checks passed.
- JSON report and CSV summary generated and uploaded.

Artifact:
- ID: `18419439154`.
- Name: `phase4-prompt9-spatial-cross-indicator-qa`.
- Size: 12,070 bytes.
- SHA-256: `da3d80747aecd9abef7391642204e857e6ea6a75d39813ac9da083f024f96ad7`.
- [Download workflow artifact](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53184911714/artifacts/18419439154).

Output checksums:
- JSON: `40fb0434f11199f9b36cc043de1e2722afddd389c983e345960739b4d448a143`.
- CSV: `ed21852cb4c4fabcb966cc8b6eca8813881df5eaba116d5f9d6c6638ab857092`.

## Status and interpretation

Processing and structural QA are complete. The integrated output remains `review_required_temporal_support_and_source_fitness_are_not_equivalent`.

Prompt 9 does not resolve WorldPop missingness, WorldCover local accuracy, OSM completeness, weak November NDVI coverage, the provisional planning-area legal status or the thermal evidence hold. The 26 planning areas are not the separate 23 NSO wards. No composite score or ranking is approved. No merge or deployment was performed.


## OSM freshness reconciliation addendum: 1 January 2027

The original integrated planning-area OSM indicators are based on the verified 26 December 2026 snapshot (2026-12-26T06:32:34Z, 198,545 features). A newer source archive was subsequently assembled by Phase 3 Prompt 10. Its OSM snapshot base timestamp is 2027-01-01T05:41:48Z and its feature count is 198,547. The source package is GitHub Actions run [53095662865](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53095662865), artifact 18384552674, package ZIP SHA-256 238b28fd82b78b377899224ad252c6e29feefe638f557033bf9accd74927324c.

The newer archive does not, by itself, update the Prompt 9 planning-area counts or densities. The current Prompt 9 OSM area indicators therefore remain explicitly dated 26 December 2026. The machine-readable QA output records the newer archive and flags the area-summary refresh as pending. Do not describe the OSM area indicators as current to 1 January until the archived payload has been extracted, revalidated, reaggregated across all 26 planning areas and independently checked.

The earlier verification response incorrectly stated the Prompt 9 technical documentation was missing. The documentation already existed on this branch. This addendum corrects the actual remaining delivery issue: transparent reconciliation of the newer OSM source archive with the older area-summary product.


## Reconciled QA execution: 1 January 2027, 19:12 UTC

The updated workflow run [53186034635](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53186034635) completed successfully after adding the OSM source-freshness test.

- Focused tests: 6 passed.
- All 26 planning-area joins and boundary checks passed.
- The QA report explicitly records the 26 December 2026 OSM area-summary date and the newer 1 January 2027 archived source snapshot.
- The report does not claim the newer OSM payload has been aggregated into area indicators.
- Artifact ID: 18420481068.
- Artifact ZIP SHA-256: 7069e6dce5d09b47b15b15c5b668a82753280edeabe63a81fb49d512e7ffbe05.
- JSON SHA-256: 56d0ebdac06b79e37bd44d05733fb2e209eeb773a03ec4748ef31f5feb99b6e8.
- CSV SHA-256: ed21852cb4c4fabcb966cc8b6eca8813881df5eaba116d5f9d6c6638ab857092.

The artifact ZIP was downloaded. Its SHA-256 matched GitHub's artifact digest. All three expected files were present, and the JSON and CSV checksums matched the embedded manifest.


## OSM refresh reconciliation: 1 January 2027

The newer OSM snapshot has now been revalidated and reaggregated into all 26 planning-area summaries. The refreshed summary provenance records base timestamp 2027-01-01T05:41:48Z, 198,547 unique OSM references and payload SHA-256 a14258c827212d6a4fc75a09716d953e6f659473171ece26dc1c8e4cabe1d8e7. The source archive verification found zero invalid geometries, zero invalid identities and zero features outside the provisional study boundary.

The refresh workflow is run [53187726390](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53187726390), artifact 18420947505. Its archive SHA-256 is e12dbeaba2335d9b2b0f9674200563ce60d25ec9c7338785879118b0299506e3. The area-summary JSON SHA-256 is 9f7b507f1a78821aeed8ee4211921c424cdf3605ee415c6132c138c851f1fc35.

The Prompt 9 QA workflow now retrieves the immutable refresh artifact, validates its embedded file checksums and source verification report, installs the refreshed 26-area summary as the OSM input, and includes both refreshed inputs in the resulting QA artifact. OSM completeness, positional quality, relation omissions and the provisional boundary limitations remain unchanged. “Current” refers only to the recorded 1 January 2027 snapshot, not a live feed.


## Final refreshed-source QA execution: 1 January 2027, 19:45 UTC

The Prompt 9 workflow retrieved the immutable OSM refresh artifact, checked every file against its embedded SHA-256 manifest, validated the source verification report and installed the refreshed area summary before running the cross-indicator tests.

GitHub Actions run [53190250992](https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53190250992) completed successfully after committing the refreshed OSM summary and source verification report to the Prompt 9 branch. All six focused tests passed. The QA report covers all 26 planning areas and records the OSM summary snapshot as 2027-01-01T05:41:48Z, with 198,547 source features. The refreshed source summary and source verification report are included in the QA artifact.

- Artifact ID: 18421369702.
- Artifact ZIP SHA-256: 0cf9b2c6354a39d92fde4ad9ac3604d2feff7762ec9b7dc59ad42c3ec86db442.
- QA JSON SHA-256: c136c0d29c679f6bea888ab1e55a6c579782a1f6bcfc7b3108a91af65d2ab062.
- Planning-area CSV SHA-256: 0fb1de20d7a3d8b690c45f7b0d104002c9da5d7d30b233bbe0dab438b522cd90.
- Refreshed OSM summary JSON SHA-256: 9f7b507f1a78821aeed8ee4211921c424cdf3605ee415c6132c138c851f1fc35.

The report status remains `review_required_temporal_support_and_source_fitness_are_not_equivalent`. The OSM freshness mismatch is resolved, but OSM completeness and positional accuracy remain unknown. WorldPop support gaps, weak November NDVI coverage, WorldCover local accuracy, asynchronous source dates, provisional planning areas and the thermal publication hold remain open constraints. No composite score, ranking, merge or deployment was created.
