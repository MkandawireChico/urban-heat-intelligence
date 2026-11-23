# Indicator comparability assessment

The comparison engine checks whether two source-backed indicator snapshots meet declared structural conditions before producing area-level differences. It does not infer comparability from similar names or units alone.

## Comparison intents

- `same_period`: side-by-side comparison. Domain, unit, spatial method, boundary version, reference period and temporal granularity must match.
- `temporal_change`: descriptive change between distinct reference periods. In addition to domain, unit, spatial method and boundary version, the profiles must declare matching construct ID, numerator definition, denominator definition, spatial resolution, aggregation method and temporal granularity.

Both indicators must have `approved_for_screening` in review assessments whose profile checksums match the exact profile files being compared. Profiles must use the exact same boundary file checksum, area identifier field and area ID set. Both indicators must declare the same construct ID, spatial resolution and temporal granularity for either comparison intent.

Different source IDs or source versions are retained as caveats for reviewer attention. The engine does not claim calibration or measurement equivalence across sources.

## Request manifest

```json
{
  "schema_version": "1.0",
  "comparisons": [
    {
      "comparison_id": "summer-lst-change",
      "intent": "temporal_change",
      "left_indicator_id": "summer_lst_2020",
      "right_indicator_id": "summer_lst_2025",
      "minimum_coverage_fraction": 0.8
    }
  ]
}
```

For temporal-change comparisons, both indicator records need explicit `construct_id`, `numerator_definition`, `denominator_definition`, `spatial_resolution`, `aggregation_method` and `temporal_granularity`. The profile compiler retains these optional fields from the source manifest. Missing definitions block comparison.

## Command

```bash
heatadapt-compare-indicator-profiles \
  profile-2020.json profile-2025.json comparison-request.json \
  review-2020.json review-2025.json \
  --output reports/indicator-comparison.json
```

The output reports compatibility blockers and caveats. An eligible comparison with excluded areas receives `review_required` status, even when the indicator definitions themselves are compatible. For eligible pairs, it calculates right-minus-left values by stable area ID only where both records are observed and both coverage fractions meet the operator-selected threshold. A measured zero remains a valid value. Missing, suppressed, not-calculable and quality-hold records are excluded rather than filled.

## Interpretation limits

- Matching units do not prove matching constructs, instruments, calibration or data quality.
- Matching denominator text does not prove the underlying populations are equivalent.
- A matching spatial method does not remove boundary allocation error or positional uncertainty.
- Temporal differences are descriptive and do not prove climate change, intervention effects or health impacts.
- Coverage fractions must have a consistent documented meaning in both profiles. Spatial coverage is not population coverage.
- No normalisation, composite score, ranking, significance test or policy recommendation is generated.
- Results are not automatically fed into scenario ranking or decision approval.
