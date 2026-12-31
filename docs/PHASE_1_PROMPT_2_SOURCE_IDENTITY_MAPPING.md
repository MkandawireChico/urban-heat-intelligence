# Phase 1 Prompt 2: Canonical source identity and catalogue mapping

Audit date: 31 December 2026  
Baseline: `d7d04e8bfe530ecfd0e97e719421b3a0af6a5c68`

## Decision

Keep the existing catalogue IDs and provenance IDs unchanged. They represent different levels of identity:

- Catalogue IDs identify broad source families or discovery platforms.
- Provenance IDs identify specific products, study-area acquisitions, scene sets or catalogue candidates.

Do not rename provenance IDs to match catalogue IDs. Do not duplicate a source family merely to force a one-to-one join.

## Canonical mapping

The new `data/source_identity_map.json` maps all nine static provenance records to six catalogue source families:

| Catalogue source ID | Provenance records | Interpretation |
|---|---:|---|
| `worldpop-population` | 1 | WorldPop 2024 constrained product |
| `landsat-collection-2-level-2` | 1 | Blantyre Landsat scene set |
| `sentinel-2-level-2a` | 1 | Blantyre Sentinel-2 scene set |
| `esa-worldcover-2021` | 1 | WorldCover 2021 study-area product |
| `openstreetmap-malawi` | 1 | Dated OSM extract and derived context |
| `masdap-malawi-spatial-data-platform` | 4 | Four distinct catalogue candidates discovered through MASDAP |

The four MASDAP records remain distinct candidates. Their common parent identifies the discovery platform, not a common acquired raster or boundary. The MASDAP Blantyre boundary candidate has a contextual relationship to `malawi-administrative-boundaries`; this does not establish authority or equivalence.

## Catalogue entries without static provenance records

Five static catalogue entries have no matching acquisition/discovery record in the current provenance file:

- `ghsl`
- `malawi-administrative-boundaries`
- `era5-land`
- `malawi-salb-administrative-units`
- `world-bank-malawi-city-extents`

This is a statement about the current provenance register, not a claim that no related file exists. In particular, the World Bank 2018 geometry exists in the project, but the current provenance file has no corresponding source-specific event. Prompt 3 must reconcile this against source metadata, API output and stored records.

## Sentinel-3 treatment

Sentinel-3 SLSTR is not a twelfth static catalogue row. The API conditionally appends `sentinel3-slstr-lst` when the separate screening artifact passes its loader checks. The API also synthesises a provenance event from that artifact. Therefore:
- Static catalogue count: 11.
- Static provenance count: 9.
- Conditional API catalogue count: 12 when the Sentinel-3 artifact is available.
- Sentinel-3 is kept in a separate dynamic-source section in the identity map.

Do not count this dynamic API record as an additional static catalogue or provenance row.

## API implications and handoff

The current API's provenance join still matches `provenance.dataset_id` directly against catalogue IDs. It does not read the new identity map. Its current logic therefore excludes all nine static source-specific provenance records from the source-family lineage join. This behaviour must be addressed in Prompt 3, where the response model must be designed to represent multiple provenance records under one catalogue source without discarding acquisition-specific IDs or collapsing separate candidate products.

The new mapping is intentionally not wired into the API in this prompt. This separates identity reconciliation from response-contract changes and prevents a partial patch from hiding the current API limitation.

## Validation

Five automated tests were added:
1. Every static catalogue source appears exactly once in the mapping.
2. Every static provenance record has exactly one explicit parent.
3. The four MASDAP candidates share the platform parent but remain candidate-only.
4. Catalogue sources without provenance are not inferred to be acquired.
5. Sentinel-3 remains separate from static catalogue and provenance counts.

## Outcome

The source identity mapping is complete for the current 11 static catalogue records and nine static provenance records. Source metadata truth, API aggregation and live registry reconciliation remain separate acceptance tasks. No database, Storage object, deployment setting or connected branch was changed.
