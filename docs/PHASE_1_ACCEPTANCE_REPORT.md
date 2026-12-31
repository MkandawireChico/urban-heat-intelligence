# Phase 1: Independent reconciliation and acceptance

Audit date: 31 December 2026
Audit base revision: `08d51eb98e0db69e5bfa141ff7132691b8a79884`
Connected branch: `redesign/blue-interface-foundation`
Connected branch SHA: `dfe9efb5dc82b2bf29deaa81a51f26bb09163552`

## Decision

**BLOCKED.** Phase 1 audit and reconciliation deliverables are complete. Formal data acceptance and scientific release are not granted.

The final read-only database recheck confirms 17 current registry rows, all 17 review_required, zero approved and four published. The live Storage policy still grants anonymous and authenticated SELECT to objects under `published/` based on path prefix alone. The proposed registry-backed approval gate has not been applied.

## Reconciled evidence

| Area | Verified result | Status |
|---|---|---|
| Catalogue and provenance | 11 static catalogue families; 10 source-level provenance records; zero unmapped IDs. Conditional Sentinel-3 adds one record when its screening artifact validates. | Pass |
| Registry lineage | 17 registered artifacts; 12 direct links; 5 provisional multi-source links; zero unresolved boundary links. | Partial |
| Storage inventory | 22 objects; 17 registered paths; 5 unregistered objects; 14,867,350 total bytes. | Metadata pass |
| Registry metadata | 17 current rows; all eight structured metadata fields checked remain empty. | Blocked |
| Object metadata checks | 17/17 sizes and filename SHA-256 prefixes match registry metadata. | Metadata pass |
| Object byte integrity | 0/17 registered objects independently checked from downloaded bytes. | Blocked |
| Analytical assets | 52 analytical files among 438 tracked files; zero raster binaries; six raster sidecars. | Inventory pass |
| Indicators | 15 indicators across 26 provisional planning areas; 0 approved; 15 review_required. | Blocked |
| Landsat thermal support | 0.1378% post-QA union coverage; zero common pixels; 0.99% minimum target not met. | Held |
| Storage publication | Four published boundary objects remain review_required; anonymous policy does not inspect registry approval. | Critical |
| Automated verification | Tests added or updated but not executed in this audit. No commit status checks returned. | Pending |
| Live deployment | Render API and deployed revision not independently verified. | Pending |

## Critical findings

### 1. Public-read governance

Live policy: `UHI published spatial layers are readable`.

Its predicate checks the `uhi-datasets` bucket and `published/%` object path. It does not check the matching registry row, current version, lifecycle, data role, publication timestamp or scientific review status.

Four published boundary objects remain review_required. The replacement policy proposal in `docs/sql/PROPOSED_UHI_STORAGE_PUBLICATION_REVIEW_GATE.sql` is not an active migration. Do not apply without explicit approval and controlled testing.

### 2. Registry metadata

The live schema uses `provider_name`, not `provider`. The final read-only query checked `provider_name`, `source_url`, `licence`, `attribution`, `crs`, `temporal_start`, `temporal_end` and `acquired_at`. All 17 rows have null or empty values for each field.

A candidate plan exists for all 17 records. Do not populate uncertain licence or attribution fields for multi-source products without source-level review.

### 3. Storage byte integrity

Size and filename digest matches are metadata checks. They do not prove byte-level integrity. The connector did not expose an object download/export operation. Export the private bucket with paths preserved, then run `scripts/verify_storage_export.py`.

The deployment ZIP has a documented SHA-256 and a prior independent verification dated 28 December 2026. This closeout did not download or reverify the archive.

### 4. Scientific readiness

- Landsat thermal products stay held. Post-QA union support is 0.1378%; common support is zero.
- WorldCover has full valid-pixel coverage, but no local thematic accuracy assessment.
- Four OSM per-indicator CSVs are blank across all 26 planning areas. OSM completeness remains unknown.
- All four Sentinel-2 summaries remain review_required; only two feed the current integrated indicator join.
- WorldPop R2025A v1 is an alpha modelled estimate, not a census.
- Boundary source-package lineage is recorded. Legal authority, current planning status and NSO census-ward equivalence remain unconfirmed.
- Five integrated artifacts have provisional multi-source dependencies. Exact per-file dependencies still require content review.
- All 15 indicator profiles remain review_required. No composite score or priority ranking is approved.

### 5. Snapshot metadata correction

The analytical asset inventory previously pointed to a different repository revision. The inventory now records the exact audit base revision and Git tree used for the final reconciliation. The acceptance snapshot also records the current audit base revision rather than an earlier staged commit.

## Closure conditions

1. Approve and implement a registry-backed Storage read policy, then test anonymous and platform-admin access.
2. Export Storage and independently verify all 17 registered object hashes.
3. Review the 17-row metadata plan and authorize controlled updates.
4. Confirm authoritative boundaries and complete the NSO crosswalk.
5. Assess WorldCover local accuracy and resolve OSM extraction/completeness.
6. Keep Landsat thermal products held until coverage and alignment gates pass.
7. Verify exact dependencies for all integrated multi-source artifacts.
8. Complete formal review for each indicator.
9. Run the full Python and frontend test/build suites.
10. Verify the live Render API and deployed commit after explicit deployment approval.

## Change control

- Supabase checks were read-only.
- No registry rows, Storage objects, bucket settings or policies changed.
- No review status or visibility state changed.
- No deployment was triggered.
- The connected branch was not updated.
- The final audit work is staged separately from the connected branch.

## Final status

**Phase 1 audit: complete. Formal data acceptance: blocked. Scientific release: not accepted.**

Phase 1 closes with an auditable inventory, source lineage, artifact reconciliation, Storage governance proposal, checksum-verification workflow and explicit acceptance blockers. The closeout does not certify scientific validity or production readiness.
