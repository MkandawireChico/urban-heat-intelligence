# Phase 4, Prompt 5: thermal evidence acceptance decision

## Decision

**Decision: not accepted. Publication status: hold.**

The available evidence does not support a city-wide thermal product for Blantyre. No thermal source passes the frozen acceptance protocol with verified pixel-level evidence on the corrected study grid.

This is an evidence sufficiency decision. It does not mean no thermal observations exist. It means the current records do not establish sufficient, quality-screened and spatially defensible support for the proposed analytical claims.

## Frozen acceptance basis

Prompt 1 established the corrected 30 m alignment grid:

- CRS: EPSG:32736, WGS 84 / UTM zone 36S.
- Study-area denominator: 262,633 pixel-centre cells.
- Temporal-union screening target: 0.990%.
- Minimum unique post-QA valid cells: 2,601.
- Grid template SHA-256: `a6eb58c03ebfa931a3bdc7e051002b526e6d9c64a6f52a6c6b0ffbcd99de2774`.
- Boundary SHA-256: `b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73`.

The 0.990% threshold is a project-defined screening requirement, not a published scientific standard. Temporal union counts each grid cell once when at least one accepted acquisition contains a post-QA valid observation.

## Evidence by source

### Landsat 8/9 Collection 2 Level-2

Five baseline scenes and six alternative candidate scenes are documented. The six-scene alternative shortlist has not completed a verified pixel-level QA run on the corrected EPSG:32736 grid.

The earlier 362-cell union and 0.137817% coverage fraction came from the superseded EPSG:32636 diagnostic grid. Those values are not valid evidence against the corrected denominator and must not be carried forward. Corrected-grid union, common-scene intersection and per-area support are currently unknown.

**Decision: held pending corrected-grid pixel QA.**

### ASTER GED

ASTER GED provides historical emissivity information derived from 2000-2008 observations. It is not contemporaneous LST and is not an alternative temperature observation source. The native Blantyre export and audit remain pending.

**Decision: not eligible as a replacement LST source.**

### ECOSTRESS

The catalogue search found 58 candidate granules for the September-November 2025 window. No native raster download, product-specific pixel QA or fixed-grid support assessment has been completed.

ECOSTRESS is the priority candidate for supplementary native-resolution snapshot QA. Its irregular overpass times and temporal sampling must be reported. Resampling to the project grid must not be presented as added spatial detail.

**Decision: catalogue candidate only.**

### MODIS and VIIRS

The catalogue search found 91 MODIS MOD11A1 and 90 VIIRS VNP21A1D candidate granules. Both products have nominal 1 km grids. They are suitable only for broad contextual review in the current project scope, not neighbourhood-scale intervention ranking.

**Decision: contextual candidates only.**

### Sentinel-3 SLSTR

The catalogue inventory found 53 granules, including day and night. Earlier daytime screening is still review_required. No Prompt 5 raster QA has established support against the frozen acceptance grid.

**Decision: review_required contextual evidence only.**

## Required measures

Any future pixel-level assessment must report the following separately:

1. Temporal union: unique cells with at least one post-QA valid observation.
2. Common-scene intersection: cells valid in every scene in the defined comparison set.
3. Per-scene support: valid cells and fraction for each acquisition.
4. Per-planning-area support: temporal-union and common support within each of the 26 provisional planning polygons.

Catalogue counts, scene cloud metadata, raw ST_B10 validity and nominal footprints are not substitutes for post-QA pixel support.

A temporal-union screen pass alone does not approve a composite, seasonal comparison, trend or representativeness claim. Review must also assess spatial distribution, temporal comparability, uncertainty and per-area support.

## What remains blocked

- City-wide thermal map or summary.
- Landsat composite publication.
- Seasonal comparison or trend analysis.
- Neighbourhood-level thermal ranking based on unverified coverage.
- Filling Landsat gaps with ASTER GED, ECOSTRESS, MODIS, VIIRS or Sentinel-3.

No interpolation or manufactured thermal observations are permitted.

## Next work

1. Complete and verify the six-scene Landsat pixel-QA workflow on EPSG:32736.
2. Recompute temporal union, common-scene intersection, per-scene support and all 26 per-area support measures.
3. Review spatial distribution, uncertainty and temporal comparability before defining any permitted use.
4. If Landsat remains inadequate, obtain and QA ECOSTRESS native rasters as supplementary snapshots.
5. Keep all thermal products held until a separate review approves a narrowly defined analytical use.

## Scientific and geographic limits

Landsat and other satellite LST products do not measure air temperature, indoor temperature, personal exposure or clinical heat risk. The 30 m grid is an alignment grid, not a claim of independent 30 m thermal detail.

The 26 World Bank planning polygons remain provisional. They are not confirmed NSO wards, and no official crosswalk to the 23 NSO census wards is approved.

## Reproducibility

The machine-readable decision is stored at `data/reference/phase4_prompt5_thermal_evidence_decision.json`. The workflow runs `scripts/validate_phase4_prompt5_thermal_decision.py` and the focused pytest suite to validate the decision record and its acceptance invariants. This validation does not perform raster QA or change the hold decision.
