# Multi-source heat and vulnerability indicator profiles

This module assembles area-level indicators from source CSV files into one provenance-linked profile. It is an integration layer, not a heat-risk model.

## Supported domains

- `heat_hazard`: satellite surface-temperature indicators and other declared hazard measures.
- `population_exposure`: population distribution and explicitly defined spatial exposure proxies.
- `social_vulnerability`: independently sourced and ethically reviewed area-level indicators.
- `adaptive_capacity`: documented capacity indicators.
- `access`: service or adaptation access indicators.

A domain label does not certify that an indicator is valid for that concept. Each indicator retains its source, version, unit, reference period, spatial method, boundary version, coverage and limitations.

## Manifest structure

The JSON manifest has schema version `1.0`, a geography label, a boundary version and the SHA-256 of the exact boundary file. Each indicator references a CSV file relative to the manifest and declares the file checksum, source ID/version, domain, unit, reference period, boundary version, identifier/value columns and optional status/coverage columns.

Each source CSV must contain one row per area ID. The compiler rejects duplicate IDs and IDs not present in the boundary. Areas absent from a source remain missing. It never assumes absent means zero.

Accepted row statuses are `observed`, `missing`, `not_calculable`, `quality_hold` and `suppressed`. Only observed rows carry a numeric finite value. Optional coverage values must be proportions from zero to one.

## Command

```bash
heatadapt-compile-indicator-profile \
  indicator-manifest.json \
  reviewed_areas.geojson \
  --id-field ward_code \
  --json-output reports/heat-vulnerability-profile.json \
  --csv-output reports/heat-vulnerability-profile.csv
```

The JSON output contains full indicator metadata, area values, per-indicator statuses and coverage, source hashes and domain-level status counts. The CSV is a compact wide table of area IDs and indicator values. Missing values remain blank in CSV and null in JSON.

## Deliberate analytical limits

No indicators are automatically normalised, weighted, imputed, ranked or combined into a composite score. Different reference periods are retained rather than treated as directly comparable. A higher value is not automatically interpreted as worse or better. The direction field is metadata supplied by the analyst.

A social vulnerability indicator requires a defensible source, transparent definition, privacy review and a reasoned geographic allocation. Do not infer individual attributes from area-level proxies. Suppressed values remain unavailable.

Population-weighted satellite LST is not personal heat exposure, indoor temperature, air temperature or health risk. Area profiles do not establish individual exposure, causal effects, adaptation benefit or clinical outcomes. Spatial coverage is not population coverage.

The result is always marked `review_required`. It is a structured screening profile, not a validated risk score or policy recommendation. No Blantyre indicator profile is claimed to have been compiled from real local data.
