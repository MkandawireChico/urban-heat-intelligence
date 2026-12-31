# Phase 2, Prompt 7: Raster product QA

Review date: 31 December 2026  
Working branch: `phase2/prompt-7-raster-product-qa`  
Baseline: `phase2/prompt-6-analysis-geography-grid`  
Status: **Metadata audit complete; raster pixel QA blocked because source GeoTIFF binaries are unavailable in the repository and registered storage.**

## Frozen target contract

All future harmonised outputs must use the Prompt 6 template without changing its parameters:

- EPSG:32736
- 100 m cells
- 175 columns × 216 rows
- Bounds: 710300, 8241900, 727800, 8263500
- 23,636 inside-mask cells
- 26 provisional planning areas
- Separate 23-ward NSO reference, with no approved crosswalk

A source raster must be checked for CRS, affine transform, dimensions, bounds, pixel size, NoData definition, data type, valid footprint and pixel-level QA before resampling. A metadata sidecar is not a substitute for reading the GeoTIFF.

## Findings from the 31 December inventory

### WorldPop 2024 R2025A v1

- Source file: `mwi_pop_2024_CN_100m_R2025A_v1.tif`
- Recorded size: 29,076,731 bytes
- Recorded SHA-256: `44a4f8a9ead22000bcfdf0df81861194cffe55757a02c1ebc5289f572bc06b88`
- Recorded release status: alpha
- Prior local validation status: passed
- Current repository/storage state: not tracked in Git; no registered storage TIFF
- Review status: review required

The prior local validation is retained as provenance, not represented as a fresh binary inspection. Reacquire the exact checksum-matching file before remapping. Preserve population counts with conservative area-weighted remapping and verify totals over the common valid footprint.

### Landsat 8/9 Collection 2 Level-2

Five scenes were previously downloaded and reported locally validated. The central inventory records:

- Raw ST union: 946 pixels, 0.36015% of the diagnostic grid.
- Post-QA union: 362 pixels, 0.13782%.
- Post-QA common support across all five scenes: zero pixels.
- Recorded coverage target: 0.99%.
- Publication status: held for insufficient post-QA coverage.
- Scene transforms differ and require explicit documented alignment.
- Central provenance lacks per-asset hashes for all five scenes.

This is a critical analytical blocker. The 0.99% target is not met by a wide margin. No city-wide thermal surface, seasonal comparison, trend, or public thermal interpretation should be approved from these scenes. Reacquire or re-inspect the five source scenes, verify their actual footprints against the frozen boundary and diagnose the path/row, clipping, transform and QA-mask chain. Do not fill gaps through interpolation or resampling.

The first scene's sidecar reports 8.9856% valid pixels across its full raster. This is not the same as Blantyre study-area coverage and must not be used to dismiss the separate 0.13782% post-QA study-grid result.

### Sentinel-2 L2A NDVI

Four metadata sidecars are recorded for 2025-09-04, 2025-10-16, 2025-11-02 and 2025-11-28. Their source-level valid-pixel fractions are 49.12%, 50.01%, 77.22% and 29.69%, respectively. These fractions describe the processed raster extent, not valid coverage inside the frozen mask.

All four products remain `review_required`. The 2025-11-28 scene reports 29.65% scene cloud cover and came from an expanded 80% cloud search. Keep it out of routine comparisons until separate review. The 2025-11-02 product is not in the current integrated join despite its higher recorded valid-pixel fraction. Inspect the binaries, SCL masks, edge artefacts, spatial footprints, transforms and temporal comparability before inclusion.

NDVI describes spectral vegetation greenness. It does not measure canopy, shade, cooling, LST, air temperature or personal heat exposure.

### ESA WorldCover 2021 v200

- 10 m categorical product, reference year 2021.
- One source tile recorded: `ESA_WorldCover_10m_2021_v200_S18E033`.
- Licence recorded: CC BY 4.0.
- The clipped-raster checksum is recorded in its sidecar and deployment manifest but is null in the central source-provenance record.
- No registered raster binary is present.
- No local reference sample or confusion matrix is recorded.

Reconcile the checksum before approving the clipped product. Local classification accuracy is unassessed. The 2021 product is not a current land-cover survey. Aggregate class area fractions or a documented majority class; never bilinearly interpolate class codes.

## Harmonisation rules

- Population counts: conservative area-weighted remapping; compare source and target totals over the same valid footprint.
- Continuous NDVI and LST: valid-pixel-aware aggregation; retain NoData and valid fractions for each output cell.
- Categorical land cover: class fractions or documented majority with explicit tie handling.
- QA flags: nearest-neighbour or conservative logical aggregation appropriate to each flag.
- Every output: record source checksum, target-grid checksum, method, software version, valid source support, NoData treatment, output checksum and QA results.

Do not resample an input with unresolved coverage or provenance defects. Do not interpret a 100 m grid as proof of 100 m accuracy.

## Reproducibility

- Audit script: `scripts/audit_phase2_raster_products.py`
- Tests: `tests/test_phase2_prompt7_raster_product_qa.py`
- Workflow: `.github/workflows/phase2-raster-product-qa.yml`
- Machine-readable report: `data/reference/phase2_prompt7_raster_product_qa.json`

The workflow audits committed metadata and generates a report. It does not download or fabricate unavailable raster binaries. Pixel-level QA remains pending reacquisition of the exact source files.

## Acceptance

| Requirement | Result |
|---|---|
| Check source inventory and provenance | Complete |
| Reconcile source-level raster readiness | Complete as metadata audit |
| Validate Landsat coverage and common support | Critical blocker confirmed from recorded audit |
| Validate Sentinel-2 scene status | Review required; binary inspection pending |
| Validate WorldCover checksum and local accuracy | Checksum mismatch and local accuracy gap recorded |
| Inspect native raster CRS, transforms, dimensions and NoData | Blocked; binaries unavailable |
| Test alignment to frozen 100 m grid | Blocked; binaries unavailable |
| Generate machine-readable QA report | Workflow output |
| Approve harmonised raster products | Not approved |
| Merge or deploy | Not performed |

**Prompt 7 does not approve any raster for publication or harmonisation. Prompt 8 should proceed with vector QA while the raster reacquisition and coverage blockers are tracked explicitly.**
