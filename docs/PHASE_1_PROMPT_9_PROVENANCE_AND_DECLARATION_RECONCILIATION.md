# Phase 1 Prompt 9: Contradictory metadata and deployment declarations

Audit date: 31 December 2026
Repository baseline: `5678ef632082c9d9640d5a8eafe4b469c3d1c62c`

## 1. API identity-map declaration corrected

The source identity map still stated:

- `mapping_is_consumed_by_current_api: false`
- `api_join_remains_unresolved_for_prompt_3: true`

Those declarations contradicted the current API implementation. `src/heatadapt/api.py` reads `data/source_identity_map.json`, maps every static provenance record to a catalogue source family, and conditionally adds Sentinel-3 from the screening artifact.

The map now records 10 static provenance records, 10 mapped records, zero unmapped records, and active API consumption. The conditional Sentinel-3 record remains separate. With its artifact available, the expected API response has 11 source records across 8 catalogue families.

## 2. World Bank boundary source link added

The boundary QA report documents:

- World Bank Data Catalog, Malawi City Extents, dataset 0042046.
- CC BY 4.0 and source attribution.
- Original source archive SHA-256 `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`.
- Delivery package SHA-256 `696718b3a8cd996aade0207bb3a8c446e340c51f22ed65e9c7ea51948cd7bedb`.
- Package inspection verified 26 source and processed polygons, CRS transformations, matching source IDs, valid geometry and a zero-area symmetric difference between ward union and dissolved city boundary.

A new source-specific record, `world-bank-malawi-city-extents-blantyre-2018`, now links the four boundary artifacts to the catalogue family. The record explicitly preserves the limitation: source and package integrity do not establish legal authority, positional accuracy, current planning status or NSO census-ward equivalence.

The four boundary artifacts now have direct source-family lineage. The 17 registry rows remain review_required. No visibility or lifecycle state changed.

## 3. Prior reports reconciled

- Prompt 3 now records 10 static provenance records, 11 expected API records when Sentinel-3 is available, and 8 catalogue families with records.
- Prompt 3's four boundary artifacts now link to the World Bank source record.
- Prompt 7's boundary lineage note now reflects the source record added here.
- The analytical asset inventory records the boundary source link while retaining the authority warning.
- The registry metadata normalization plan now includes the boundary provenance ID and preserves data_role and is_current for all 17 rows.

## 4. Test updates

- API test expects 11 product-level source records and 8 catalogue families with records.
- Source identity tests expect four catalogue families without source acquisition/discovery records.
- Registry reconciliation tests expect 12 direct links, 5 provisional multi-source links and zero unresolved boundary origins.
- Boundary tests require the World Bank provenance ID and retain the explicit legal-authority limitation.

Tests were added or updated but not run in this audit session.

## 5. Boundaries

- Supabase SQL remained read-only.
- No registry rows or Storage objects were changed.
- No review status was approved.
- No publication, visibility or lifecycle state changed.
- No deployment or connected-branch update was performed.

## Outcome

The stale API identity flags are corrected. The World Bank source archive evidence is linked to the four boundary artifacts. Source lineage is now recorded without presenting the 2018 geography as legally authoritative or census-aligned.
