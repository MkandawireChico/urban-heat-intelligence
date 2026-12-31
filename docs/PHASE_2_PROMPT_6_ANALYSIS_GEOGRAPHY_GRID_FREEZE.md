# Phase 2, Prompt 6: Freeze analysis geography and grid

Review date: 31 December 2026  
Working branch: `phase2/prompt-6-analysis-geography-grid`  
Baseline: `phase2/prompt-5-ward-crosswalk-decision`  
Status: **Complete. The provisional planning geography and 100 m projected screening grid are frozen for reproducible processing.**

## Decision

Freeze the 26-feature World Bank Malawi City Extents Blantyre layer as the current project analysis geography for city-wide screening. These features are provisional planning areas, not confirmed legal wards.

Keep the 23 NSO 2018 census wards as a separate statistical reference. The Prompt 5 crosswalk decision remains unchanged. No population join, allocation or ward-level equity ranking is authorised.

## Frozen grid

- CRS: EPSG:32736.
- Resolution: 100 m.
- Origin: (0, 0).
- Buffer: 0 m.
- Alignment: north-up, outward snapped to 100 m multiples from the declared origin.
- Bounds: west 710300 m, south 8241900 m, east 727800 m, north 8263500 m.
- Dimensions: 175 columns × 216 rows.
- Rectangular grid: 37,800 cells.
- Masked inside cells: 23,636.
- Masked outside cells: 14,164.
- Cell-centre mask area approximation: 236.36 km².
- Dissolved planning-area union area: 236.3804388 km².

The grid is 100 m because WorldPop 2024 R2025A v1 is approximately 100 m at 3 arc-seconds and is the coarsest core input. Sentinel-2 and WorldCover are 10 m; Landsat Collection 2 Level-2 is nominally 30 m. The target grid avoids implying finer population support. WorldPop's geographic cells are not exactly 100 m square in EPSG:32736.

## Mask and data handling

The rectangular grid is a template only. Its constant pixel values are markers. The separate binary mask uses cell-centre inclusion within the dissolved union of the 26 planning areas (`all_touched=false`). This keeps the grid extent and study-area mask distinct.

Subsequent harmonisation must use variable-appropriate methods:
- Population counts: conservative area-weighted remapping with total preservation over common valid support.
- Continuous LST and NDVI: valid-pixel-aware averaging or area-weighted aggregation, with NoData and valid fractions retained.
- WorldCover: class fractions or documented majority class, never bilinear interpolation of class codes.
- QA flags: nearest-neighbour or conservative logical aggregation appropriate to the flag.

No source raster is silently assumed to align to this target grid. Coverage, valid-pixel support, temporal comparability and product-specific quality checks remain required.

## Source identity and checksums

- World Bank source archive SHA-256: `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`.
- Preserved planning-area GeoJSON SHA-256: `16ec7bab325f59f5103d128ff11c4b867c68d2f6afc9e5df6acdc44dd9a28291`.
- Grid template SHA-256: `48c022b289f2a1f955389e232bb2959305559bf28f0b9e502746ec1b79d50e59`.
- Grid sidecar SHA-256: `ca6097ab58c75bd56926808f0f30f03c376c88e7012e9927096d69f5f20c2c56`.
- Study-area mask SHA-256: `19755d1a5aba614fe24d1fcca8059d58d411ce178e542f8293a2b0724596396b`.

## Reproducibility

The hosted workflow `52949970471` completed successfully. Four focused tests passed. The workflow built and uploaded:
- `blantyre_analysis_grid_100m_epsg32736.tif`
- `blantyre_analysis_grid_100m_epsg32736.tif.json`
- `blantyre_study_area_mask_100m_epsg32736.tif`
- `blantyre_analysis_geography_grid_freeze.json`

Artifact: `phase2-prompt6-frozen-grid-and-mask`, artifact ID `18322199536`.

The raster outputs are retained in the workflow artifact, not committed as binaries. The JSON decision register is committed in `data/reference/phase2_prompt6_analysis_geography_grid_freeze.json`. Rebuild from the pinned boundary and script when needed.

## Limitations

- This is a reproducible project processing geography, not a confirmation of legal boundary authority.
- It does not establish ward equivalence or approve use of NSO population values against the 26 planning areas.
- The grid does not increase the native accuracy or spatial support of any input.
- LST remains satellite land-surface temperature, not air, indoor, personal or clinical heat risk.
- City-wide screening must report source coverage and valid-pixel support.

## Prompt 6 acceptance

| Requirement | Result |
|---|---|
| Freeze project analysis geography | Complete; 26 provisional planning areas |
| Preserve separate NSO statistical geography | Complete; 23 wards, no crosswalk |
| Select projected metre-based CRS | Complete; EPSG:32736 |
| Select target resolution with source-support rationale | Complete; 100 m |
| Declare grid origin, alignment, extent and buffer | Complete |
| Build reproducible grid template | Complete |
| Build separate study-area mask | Complete |
| Record checksums and metadata | Complete |
| Run focused regression checks | Complete; 4 passed |
| Run hosted grid build | Complete; successful |
| Change connected branch or deploy | Not performed |

**Prompt 6 is complete. The geography and grid are frozen for the next raster QA and harmonisation stages.**
