# Phase 1: Independent reconciliation and acceptance

Audit date: 31 December 2026
Staged repository head: `8965b2f0b73599d2da06625f40494e9b4838445c`
Connected branch: `redesign/blue-interface-foundation`
Connected branch SHA: `dfe9efb5dc82b2bf29deaa81a51f26bb09163552`

## Decision

<badge>BLOCKED</badge>

The Phase 1 audit and reconciliation deliverables are complete. Formal data acceptance and scientific release are not granted. Eleven acceptance blockers remain.

The audit now has a reconciled source identity map, 17-artifact registry lineage map, Storage metadata inventory, checksum verification workflow, 52-file analytical asset inventory, 17-row registry metadata candidate plan and updated provenance records.

## Independent cross-check

| Area | Reconciled result | Acceptance |
|---|---|---|
| Static source identity | 10 provenance records map to 7 of 11 static catalogue families; zero unmapped IDs. Conditional Sentinel-3 adds an eighth family when its screening artifact passes validation | Pass |
| API identity-map declaration | Current API consumes the map; stale false/unresolved flags corrected | Pass |
| Registry artifact lineage | 12 direct source links, 5 provisional multi-source links, zero unresolved boundary links | Partial |
| Supabase registry | 17 current rows, all review_required | Blocked |
| Storage inventory | 22 objects; 17 registered objects match Storage paths | Pass for metadata |
| Registry size and filename hash metadata | 17/17 match | Pass for metadata |
| Storage object byte hashes | 0/17 independently checked | Blocked |
| Repository analytical inventory | 52 analytical files; zero raster binaries in Git | Pass for inventory |
| WorldCover checksum lineage | Current provenance checksum now matches sidecar and deployment manifest | Pass |
| Boundary source lineage | World Bank archive and package evidence linked | Pass for lineage, not authority |
| Scientific indicator review | 15 indicators, 0 approved | Blocked |
| Landsat thermal coverage | 0.1378% post-QA union; zero common pixels; 0.99% target not met | Blocked |
| Publication governance | Four published boundary objects remain review_required | Blocked |
| Tests and live deployment | Tests not run; live Render API not verified | Pending |

## Critical blockers

### 1. Public-read policy and scientific review are disconnected

Four boundary artifacts are readable under the `published/` prefix. All four remain `review_required`. The anonymous read policy checks the object path prefix, not the registry review status.

Do not interpret publication as scientific approval. A policy decision is required before formal release.

### 2. Storage bytes still need verification

The 17 registered objects match recorded sizes and SHA-256 filename prefixes. Those checks compare metadata. They do not prove object-byte integrity.

The deployment ZIP has a documented SHA-256 and a prior independent download verification on 28 December 2026. This audit did not download it again.

Export the bucket with object paths preserved and run `scripts/verify_storage_export.py` to close the 17 registered-object checks.

### 3. Structured registry metadata remains incomplete

All 17 rows still have null provider, source URL, licence, attribution, CRS, temporal bounds and acquired_at fields. A candidate plan exists for all 17 rows. No database updates were made.

Integrated products have multiple source licences. Do not force one licence into their structured field until compatibility and attribution review is complete.

### 4. Scientific release remains blocked

- Landsat: the selected five-scene set fails the spatial-support target. Keep thermal interpretation held.
- WorldCover: full valid-pixel support does not establish local classification accuracy.
- OSM: four per-indicator CSVs are blank across all 26 planning areas.
- Sentinel-2: all four summaries remain review_required; only two enter the current integrated join.
- WorldPop: R2025A v1 is an alpha modelled estimate, not a census.
- Boundaries: source-package integrity is recorded, but legal authority and NSO census-ward equivalence remain unconfirmed.
- All 15 indicator profiles remain review_required.

## Required closure sequence

1. Resolve the public-read policy so public access follows the approved review state.
2. Export Storage and independently verify all 17 registered object hashes.
3. Review and approve the 17-row metadata candidate plan, then apply authorized registry updates.
4. Complete authoritative boundary and NSO crosswalk evidence.
5. Resolve OSM completeness and WorldCover local accuracy.
6. Keep Landsat held until coverage and grid-alignment criteria pass.
7. Review each indicator and exact integrated artifact dependency.
8. Run the full test and build suites.
9. Verify the live Render API and deployed commit after explicit deployment approval.

## Change-control record

- Supabase SQL checks were read-only.
- No registry rows or Storage objects changed.
- No bucket or RLS policy changed.
- No review or visibility state changed.
- No deployment was performed.
- No update was made to the connected branch.
- The connected branch remains unchanged. The staged branch contains the audit work separately.

## Final status

Phase 1 audit work is complete. The evidence register is materially more consistent, but the dataset is not ready for scientific publication or formal production acceptance. Close the blockers above before calling the data foundation accepted.
