# Indicator Registry and Review

## Purpose

The Blantyre indicator registry creates a provenance-linked, non-composite
screening profile from the existing 26 provisional planning-area datasets.
It does not create vulnerability scores, weights, rankings or heat-risk
classifications.

## Registered indicators

The registry contains:

- WorldPop 2024 population estimate and population density.
- Sentinel-2 September 2025 mean NDVI and October 2025 mean NDVI.
- ESA WorldCover 2021 fractions for tree cover, shrubland, grassland,
  cropland, built-up, bare/sparse vegetation and permanent water.
- OSM mapped building-footprint fraction, road-length density, building
  density and amenity density.

WorldCover is registered only for the seven positive classes observed in the
planning-area summaries. The full ESA legend remains preserved in the
underlying integrated dataset and includes explicit zero-valued legend codes.

## Architecture

`heatadapt.integrated_indicator_registry`:

1. Reads the canonical integrated planning-area CSV.
2. Generates one source CSV per registered indicator.
3. Validates exact 26-area membership and unique `ID_` values.
4. Writes a versioned manifest with source checksums.
5. Calls `compile_indicator_profile`.
6. Writes profile JSON and CSV outputs.
7. Builds a review manifest.
8. Calls `assess_indicator_reviews`.
9. Writes a machine-readable execution report.

No normalisation or composite score is calculated.

## Reproduction

```bash
heatadapt-build-indicator-registry
```

Or:

```bash
python3 -m heatadapt.integrated_indicator_registry \
  --integrated-csv data/processed/blantyre_26_area_integrated_dataset.csv \
  --boundary data/boundaries/processed/blantyre_wards_2018.geojson \
  --output-dir data/processed/indicators
```

Use `--force` only to intentionally replace an existing registry output set.

## Outputs

- `data/processed/indicators/sources/*.csv`
- `data/processed/indicators/indicator_manifest.json`
- `data/processed/indicators/indicator_profile.json`
- `data/processed/indicators/indicator_profile.csv`
- `data/processed/indicators/indicator_review_manifest.json`
- `data/processed/indicators/indicator_review_report.json`
- `data/processed/indicators/registry_execution_report.json`

## Review status

- `approved_for_screening`: all criteria pass and evidence references exist.
- `review_required`: at least one criterion is missing or concerning.
- `rejected`: a critical criterion fails.

The review framework is accountable evidence guidance, not scientific
validation or policy approval.

## Limitations

WorldPop values are modelled 2024 estimates, not census counts. Planning-area
valid-pixel coverage varies and areas below 95% require sensitivity review.

September and October NDVI are separate single-scene observations. NDVI is
spectral greenness, not canopy, shade, cooling or personal heat exposure.
November 2025 is unsuitable for citywide temporal comparison.

WorldCover is ESA 2021 v200 modelled land cover. Local accuracy has not been
independently validated. A mapped-class fraction does not prove ground truth.

OSM is volunteered geographic information. Completeness and positional
accuracy are unverified. Mapped features do not establish service capacity,
occupancy or real-world infrastructure completeness.

The 26 planning areas are provisional 2018 analytical geography, not 26
confirmed official wards. They must not be presented as NSO census wards.
