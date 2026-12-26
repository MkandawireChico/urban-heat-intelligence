# Blantyre Indicator Analytical Readiness

- Overall status: `review_required`
- Indicator count: 15
- Planning areas: 26

## Indicator readiness

| Indicator | Review | Data quality | Spatial | Temporal | Denominator | Comparison |
|---|---|---|---|---|---|---|
| ndvi_oct_mean | review_required | observed | exploratory_pixel_zonal_summary | single_scene_not_temporal_change | not_applicable_ndvi_mean | blocked_until_review_and_construct_evidence |
| ndvi_sep_mean | review_required | observed | exploratory_pixel_zonal_summary | single_scene_not_temporal_change | not_applicable_ndvi_mean | blocked_until_review_and_construct_evidence |
| osm_amenity_density | review_required | observed | clipped_planning_area_aggregate | 2026_osm_extract_snapshot | epsg32736_planning_area_area | blocked_until_review_and_construct_evidence |
| osm_building_density | review_required | observed | clipped_planning_area_aggregate | 2026_osm_extract_snapshot | epsg32736_planning_area_area | blocked_until_review_and_construct_evidence |
| osm_building_footprint_fraction | review_required | observed | clipped_planning_area_aggregate | 2026_osm_extract_snapshot | epsg32736_planning_area_area | blocked_until_review_and_construct_evidence |
| osm_road_length_density | review_required | observed | clipped_planning_area_aggregate | 2026_osm_extract_snapshot | epsg32736_planning_area_area | blocked_until_review_and_construct_evidence |
| worldcover_bare_sparse_fraction | review_required | observed | complete_valid_classified_coverage | 2021_reference_year | valid_classified_pixel_area | blocked_until_review_and_construct_evidence |
| worldcover_built_up_fraction | review_required | observed | complete_valid_classified_coverage | 2021_reference_year | valid_classified_pixel_area | blocked_until_review_and_construct_evidence |
| worldcover_cropland_fraction | review_required | observed | complete_valid_classified_coverage | 2021_reference_year | valid_classified_pixel_area | blocked_until_review_and_construct_evidence |
| worldcover_grassland_fraction | review_required | observed | complete_valid_classified_coverage | 2021_reference_year | valid_classified_pixel_area | blocked_until_review_and_construct_evidence |
| worldcover_shrubland_fraction | review_required | observed | complete_valid_classified_coverage | 2021_reference_year | valid_classified_pixel_area | blocked_until_review_and_construct_evidence |
| worldcover_tree_cover_fraction | review_required | observed | complete_valid_classified_coverage | 2021_reference_year | valid_classified_pixel_area | blocked_until_review_and_construct_evidence |
| worldcover_water_fraction | review_required | observed | complete_valid_classified_coverage | 2021_reference_year | valid_classified_pixel_area | blocked_until_review_and_construct_evidence |
| worldpop_population_density | review_required | observed_with_missing_pixel_support | validated_planning_area_denominator | modelled_year_2024 | verified_epsg32736_area | blocked_until_review_and_construct_evidence |
| worldpop_population_estimate | review_required | observed_with_missing_pixel_support | review_required | modelled_year_2024 | modelled_population_surface_support | blocked_until_review_and_construct_evidence |

## Comparison readiness

- Approved comparisons: 0

## Scientific safeguards

- No arbitrary weights.
- No normalized composite score.
- No planning-area heat-risk ranking.
- No causal inference.
- No NDVI-as-cooling claim.
- No OSM completeness claim.
- No locally validated WorldCover claim.
- 26 areas remain provisional; 23 census wards are not inferred.

## Methodology

Readiness is categorical: data quality, spatial allocation, temporal relevance,
denominator integrity and evidence gaps are reported separately. It is not
converted into a numerical score or composite.

WorldPop population density uses the EPSG:32736 planning-area area denominator.
The denominator is compared against the integrated OSM planning-area area and
was equal for all 26 areas in the source audit.

## Source-specific evidence

- WorldPop: 13 planning areas have valid-pixel coverage below 95%.
- September NDVI: 25 planning areas meet 95% coverage.
- October NDVI: 26 planning areas meet 95% coverage.
- WorldCover: all 26 areas have 100% valid classified-pixel coverage.
- OSM: completeness and positional accuracy remain unverified; VGI mapping is
  not treated as a complete infrastructure inventory.

## Comparison eligibility

No registered indicator is currently approved. The existing comparison gate
therefore blocks all comparisons. The only structurally plausible future pair
is September-to-October mean NDVI temporal change, but it remains blocked until
both indicators receive evidence-based approval and seasonal/atmospheric
comparability is documented.

## Future evidence

Future approval requires source authority, construct validity, geographic
allocation, denominator integrity and privacy review at minimum. Temporal,
representativeness, transferability and decision-relevance evidence must also
be established. Approval means screening use only, not scientific validation
or policy approval.
