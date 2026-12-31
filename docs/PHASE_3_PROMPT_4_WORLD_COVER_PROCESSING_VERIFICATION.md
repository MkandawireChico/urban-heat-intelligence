# Phase 3, Prompt 4: ESA WorldCover processing and attribution verification

## Status

Completed. Source identity, download checksum, native raster structure, clipping, planning-area coverage and class-area summary passed hosted verification. Local thematic accuracy remains unassessed.

- Workflow run: 53028047219
- Verified commit: 2f8ec61c27b322dd99beb8d625dd151d93724cb7
- QA tests: 2 passed
- Artifact: phase3-prompt4-worldcover-processing-verification
- Artifact ID: 18354529798
- Artifact SHA-256: fa4d9fba0540ec959f8fa49e324e5061c9a461dca5772a0bd00193b4b49af4b1
- Artifact size: 178,235,903 bytes
- Artifact expiry: 2027-03-31

## Source identity and attribution

- Product: ESA WorldCover 2021 v200.
- Provider: European Space Agency WorldCover project and consortium.
- Product DOI: https://doi.org/10.5281/zenodo.7254221
- Official tile distribution: https://esa-worldcover.org/en/data-access
- Licence: Creative Commons Attribution 4.0 International (CC BY 4.0).
- Required attribution: © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.
- Nominal pixel size: 10 m.
- Native map grid: EPSG:4326, single-band categorical uint8.
- Selected tile: ESA_WorldCover_10m_2021_v200_S18E033.
- Official source file size: 178,145,414 bytes.
- Source SHA-256: 10c42fbe66adeed913f2649ad0414e1f70382df46df616c5b7f89b98e5bca819.

The source map is classified data. Class values are labels, not continuous measurements. The native 10 m raster is preserved. No bilinear, cubic or other resampling was applied.

## Processing and spatial QA

1. Discovered one ESA WorldCover v200 tile intersecting the provisional Blantyre boundary through the existing STAC client.
2. Downloaded the official ESA S3 map COG over HTTPS.
3. Verified the source raster as single-band EPSG:4326 categorical data and checked class codes against the published legend.
4. Recorded source byte size and SHA-256 in the download manifest.
5. Clipped the source to the frozen World Bank 2018-derived Blantyre geometry.
6. Preserved class values and NoData in the clipped output.
7. Regenerated class-area summaries for all 26 provisional planning polygons.
8. Calculated class areas using WGS84 geodesic pixel areas by raster row. Class fractions use valid classified area as the denominator.
9. Used pixel-centre inclusion (all_touched=False). NoData was excluded from class fractions.
10. Checked source, raster, boundary and planning-area lineage hashes.

### Verified raster results

- Clipped raster dimensions: 1,946 × 2,334 pixels.
- CRS: EPSG:4326.
- Pixel spacing: 0.000083333333333333 degrees, nominal 10 m.
- Data type: uint8.
- NoData: 0.
- Raster-window pixels: 4,541,964.
- Valid classified pixels: 2,869,795 (63.1840% of the rectangular raster window).
- NoData pixels: 1,672,169.
- Observed classes: 10, 20, 30, 40, 50, 60 and 80.
- Clipped raster SHA-256: d37bdf08954effa6e33d3b9baca26e90fa5aae84d1583cef75f035a7b81cd506.

The rectangular clip window includes cells outside the irregular city boundary. Its NoData share must not be interpreted as missing coverage inside the city polygons.

### Planning-area summary

All 26 source planning-area IDs were unique. All 2,869,795 pixel centres included in those polygons had valid classified values. There were zero NoData pixels and zero unsupported class codes inside the planning-area masks.

The combined geodesic class-area total across the 26 polygons was 236.289 km². Aggregated class proportions were:

| WorldCover class | Area (km²) | Share |
|---|---:|---:|
| Built-up | 69.481 | 29.41% |
| Tree cover | 64.233 | 27.18% |
| Cropland | 54.995 | 23.27% |
| Grassland | 23.732 | 10.04% |
| Shrubland | 22.845 | 9.67% |
| Bare or sparse vegetation | 0.778 | 0.33% |
| Permanent water bodies | 0.226 | 0.10% |

Shares are rounded and may not sum to exactly 100%. These are pixel-derived summaries for the provisional World Bank polygons, not confirmed legal or NSO wards. The area total is the sum of classified pixel areas selected by the stated pixel-centre rule, not a replacement for the independently measured boundary area.

## Interpretation controls

- A 100% valid classified-pixel fraction means complete raster support in the sampled polygon pixels. It does not mean 100% thematic accuracy.
- Global validation accuracy reported by ESA is not a Blantyre-specific accuracy estimate.
- No local reference sample, confusion matrix or field validation has been completed.
- Class 50 built-up does not identify individual buildings, building condition, occupancy, informal settlement status or imperviousness.
- Class 10 tree cover does not measure canopy height, tree health, shade access, evapotranspiration or cooling.
- WorldCover 2021 is historical and is not a current 2026 land-cover survey.
- The 26 World Bank polygons remain provisional planning areas, not confirmed legal wards and not the separate 23 NSO 2018 wards.
- Class fractions do not establish intervention suitability, population exposure or heat risk.
- No policy-facing ranking or ward-level population join is approved.

## Reproducibility

- `scripts/verify_worldcover_processing.py` performs source discovery, reacquisition, hashing, clipping, zonal summary compilation and structural QA.
- `qa_tests/test_phase3_prompt4_worldcover.py` checks the published class domain and categorical raster assumptions.
- `.github/workflows/phase3-prompt4-worldcover-processing-verification.yml` runs hosted verification and retains the source tile, clipped raster, manifests and summaries.
- `data/reference/phase3_prompt4_worldcover_processing_verification.json` records the verified source and output checksums, aggregate class areas and workflow artifact details.

No merge or deployment was performed.
