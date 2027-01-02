# Phase 5 Prompt 1: Indicator inventory and baseline

## Purpose

Freeze a reproducible starting point for the 15 registered indicators before changing definitions, review verdicts, datasets or publication behaviour.

## Baseline inspected

- Branch inspected: `phase4/final-acceptance-review`
- Integrated planning-area CSV: `data/processed/blantyre_26_area_integrated_dataset.csv`
- Planning areas: 26, identified by `ID_`
- Boundary version: `blantyre-wards-2018-provisional-v1`
- Registry generator: `src/heatadapt/integrated_indicator_registry.py`
- Review engine: `src/heatadapt/indicator_review.py`
- Review framework: `docs/INDICATOR_REGISTRY_AND_REVIEW.md`
- Existing readiness report: `docs/INDICATOR_ANALYTICAL_READINESS.md`

The machine-readable inventory is `data/reference/phase5_indicator_inventory_baseline.json`. It records all 15 definitions, source groups, units, reference periods, numerators, denominators, spatial methods, evidence limitations and baseline checksums.

## Indicator groups

| Group | Count | Reference |
|---|---:|---|
| WorldPop population | 2 | 2024 modelled estimate |
| Sentinel-2 NDVI | 2 | 4 September and 16 October 2025 |
| ESA WorldCover fractions | 7 | 2021 v200 |
| OpenStreetMap built environment | 4 | 26 December 2026 extract |
| Total | 15 | |

## Baseline registry state

The existing execution report records 15 indicators, 26 planning areas and a complete registry build. The review report records 0 approved, 15 review-required and 0 rejected. No indicator pair is approved for comparison.

The source profile records units, source identity and version, reference period, spatial method, resolution, aggregation method, limitations and per-indicator source-file checksums. The current profile does not consistently state explicit numerator and denominator fields for all OSM count/length density measures. Prompt 2 must resolve this metadata gap without changing the underlying measure silently.

## Material evidence constraints

- WorldPop R2025A v1 is a modelled alpha estimate. The Phase 4 audit found 91.3141% overall pixel support, with 11 of 26 areas below 95% and four below 80%.
- Sentinel-2 union AOI support is 99.9649%; common support is 99.4528%. The two observations are single-scene snapshots, not a validated seasonal trend.
- WorldCover has full classified-pixel coverage, but local thematic accuracy is unassessed because no independent local reference sample or confusion matrix exists.
- OSM geometry checks pass, but completeness and local positional accuracy remain unknown. Relations are excluded from the focused extract.
- The 26 polygons remain provisional planning areas and are not confirmed NSO census wards.
- Landsat thermal evidence remains on hold. No thermal indicator is part of the current 15-indicator registry.

## Review-engine baseline

The existing review engine evaluates ten criteria: source authority, construct validity, geographic allocation, temporal relevance, denominator integrity, privacy and ethics, uncertainty and missingness, representativeness, transferability, and decision relevance. Verdicts are pass, concern, fail or not assessed. Source authority, construct validity, geographic allocation, denominator integrity, and privacy/ethics are critical criteria.

This is an existing review framework, not proof of scientific validity. Generic evidence references and unassessed criteria must not be mistaken for indicator-specific supporting evidence.

## Prompt 1 decision

Prompt 1 is an inventory and baseline freeze only. No indicator is approved, rejected or reclassified. No integrated values are recalculated. No API publication gate is changed.

## Next prompt

Prompt 2 will audit each indicator's definition, source, unit, numerator, denominator and spatial method against the actual source code, source summaries and 26-area data. It will explicitly resolve missing or ambiguous metadata before construct-validity decisions.
