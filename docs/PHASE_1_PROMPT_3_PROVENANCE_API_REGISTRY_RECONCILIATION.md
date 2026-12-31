# Phase 1 Prompt 3: Provenance, API and registry reconciliation

Audit date: 31 December 2026
Repository baseline: `895f60290c118f81208761591fb92fb91723524c`
Supabase project: `vkpurosmomfwuegsjfsz`

## Findings

### Repository provenance and API

The current static provenance file contains nine source-specific records. The previous API implementation compared each provenance `dataset_id` directly with catalogue family IDs. The nine source-specific IDs therefore failed the join and were counted as unrecognized. Existing API tests explicitly encoded this behaviour: one dynamically synthesised Sentinel-3 item was partial, while the nine static records were unrecognized.

The API now reads `data/source_identity_map.json`, preserves every source-specific record, and groups records under their canonical catalogue family. The response retains the existing catalogue-family summary and adds `source_records` with product identity, relationship, provider, licence, source URL, version, acquired/retrieved dates, checksum scope, artifact references and original record details.

Static source provenance records: 9. Conditional Sentinel-3 record: 1 when its screening artifact passes validation. Expected API source-record count with that artifact present: 10. Catalogue families with records: 7. Complete review events: 0. Unrecognized records: 0.

Candidate discovery is kept distinct from acquisition. The four MASDAP records remain `candidate_only`. The API does not turn catalogue metadata into a binary checksum or reviewer approval.

### Supabase registry

Read-only inspection of `uhi.dataset_registry` returned 17 rows. Every row matched a Storage object in the earlier Storage inventory. All 17 remain `review_required`.

All 17 rows have null structured values for provider, source URL, licence, acquisition timestamp, CRS and temporal bounds. All 17 do have checksum and byte-size values. The existing JSON metadata records repository path, source commit and intake group, but does not replace structured source attribution.

Registry composition: 4 boundary artifacts, 5 integrated artifacts, 2 OSM summaries, 4 Sentinel-2 summaries, 1 WorldCover summary and 1 WorldPop summary.

### Artifact lineage

Twelve source-specific artifacts map directly by their registry group and artifact identity: four boundary artifacts, two OSM summaries, four Sentinel-2 summaries, one WorldCover summary and one WorldPop summary.

Five integrated artifacts are linked to the four input source-product records represented by the 15-indicator profile. This is a candidate multi-source dependency map, not a claim that every input contributed to every output. Prompt 4 must verify exact dependencies from artifact contents.

Four boundary objects have no source-specific provenance record. Their source origin remains unresolved. Do not infer World Bank or MASDAP attribution from their geography or filenames.

## API contract change

The `/api/v1/source-provenance` response now includes:
- `source_record_count` and `source_records` for product-level provenance.
- `source_record_count` and `source_record_ids` on each catalogue-family summary.
- `retrieved_at` separately from `acquired_at`.
- A stable distinction between `candidate_only` and `acquisition_or_processing_record`.

The existing catalogue summary remains. Explicit catalogue-level review events remain supported. Unmapped IDs now fail with HTTP 422 rather than silently disappearing from the response.

The workbench was updated to validate and display the product-level records under their catalogue family.

## Live API limitation

The deployed Render API endpoint could not be retrieved through the available external reader during this audit. The API reconciliation is based on repository code, the existing FastAPI test-client assertions and the updated implementation. A live deployed response and deployment SHA were not independently verified. No deployment was triggered.

## Acceptance boundaries

- No Supabase records or Storage objects were changed.
- No registry row was promoted or approved.
- No source attribution was invented for boundary objects.
- No exact per-output dependency was asserted for the integrated artifacts.
- Checksums in registry metadata remain expected recorded values until object-byte verification in Prompt 6.

## Files

- `data/provenance_registry_reconciliation.json`: point-in-time read-only database and artifact lineage snapshot.
- `docs/PHASE_1_PROMPT_3_PROVENANCE_API_REGISTRY_RECONCILIATION.md`: audit report.
- `tests/test_provenance_registry_reconciliation.py`: structural reconciliation checks.
- Updated `src/heatadapt/api.py`, `tests/test_api.py` and `web/src/SourceProvenanceWorkbench.tsx`.

## Outcome

The repository/API identity mismatch is addressed in code. The 17 registry artifacts are explicitly linked to source records or marked unresolved. The database metadata gap and four unresolved boundary origins remain open for subsequent prompts.
