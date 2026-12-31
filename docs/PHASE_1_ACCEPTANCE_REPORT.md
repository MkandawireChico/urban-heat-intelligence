# Urban Heat Intelligence: Phase 1 Acceptance Report

Audit date: 31 December 2026
Snapshot base commit: `1aaf01639de89ba3387ba17a7a62de647fdb6a53`
Working branch: `phase1/prompt-14-original-raster-reproducibility`
Connected branch: `redesign/blue-interface-foundation`

## Acceptance decision

**Phase 1 audit package: complete. Formal data acceptance: blocked. Scientific release: not accepted. Production deployment: not performed.**

The audit and reconciliation documents are complete. The evidence does not support formal data acceptance, scientific release or production readiness. The remaining blockers are recorded below. This report supersedes the earlier Prompt 12 acceptance snapshot where later checks provide newer evidence.

## 1. Repository and source identity

- 11 static catalogue records.
- 10 source provenance records.
- 10 source identity map records.
- Source provenance IDs reconcile with the identity map.
- Five multi-source integrated artifacts still require exact per-file dependency review.
- The connected branch remains at `dfe9efb5dc82b2bf29deaa81a51f26bb09163552`.
- The working branch was 148 commits ahead and zero behind at the snapshot base. The connected branch was not updated.

## 2. Live registry

A read-only query of `uhi.dataset_registry` returned 17 current rows.

All 17 rows lack each of these ten fields: description, provider_name, product_name, source_url, licence, attribution, crs, temporal_start, temporal_end and acquired_at.

Current governance state:
- 17 review_required.
- 0 approved.
- 4 published and available boundary artifacts.
- 13 private and acquired processed artifacts.
- All 17 remain current.

The 17-row metadata plan now includes source-specific candidate values checked against official source records. The revised Sentinel-2 attribution uses the Copernicus modified-data notice. The integrated multi-source records keep single-provider and single-licence fields null. No live registry write was made.

The four published boundary artifacts remain review_required. The public-read Storage policy is path-prefix based and does not check registry review status.

## 3. Storage integrity and governance

The private `uhi-datasets` bucket contains 22 objects totalling 14,867,350 bytes:
- 17 registered objects.
- 5 unregistered objects.
- 17/17 registered metadata sizes match.
- 17/17 filename SHA-256 prefixes match the registry checksum values.
- 15/17 runtime manifest checksum declarations match.
- Four incoming/published boundary pairs have matching size and ETag metadata.
- Zero object bytes were independently re-hashed in this audit.
- Zero TIFF or GeoTIFF objects are present in Storage.

The deployment ZIP is 12,499,813 bytes. Its SHA-256 is documented and prior independent verification is recorded for 28 December 2026. The archive was not downloaded or reverified during this audit.

The connected Supabase tools expose read-only SQL and project metadata but no Storage object download/export operation. The Edge Functions listing is empty. The existing offline verifier is ready, but its tests and byte-level execution remain outstanding. No bucket policy was changed.

## 4. Original raster reproducibility

The repository contains 438 tracked files, 52 analytical assets, six raster sidecars and no original or derived raster binaries. Storage contains no TIFF or GeoTIFF.

- WorldPop 2024 R2025A v1 is an alpha modelled estimate. Its source checksum and prior local validation are recorded, but the binary was not reverified here.
- Five Landsat L2SP scenes are selected. Post-QA union coverage is 0.1378% of the diagnostic grid, with zero common post-QA pixels. The 0.99% target is not met. Thermal publication remains held.
- Four Sentinel-2 scenes have B04, B08, SCL and derived NDVI checksums in tracked sidecars. Their raster bytes are not retained in Git or Storage.
- The WorldCover 2021 v200 clipped-raster checksum matches between the current source provenance record and its processing sidecar. Local thematic accuracy remains unassessed.
- Four Landsat scenes still lack persisted individual input hashes in the current repository.

No raster pipeline was re-executed. End-to-end analytical reproducibility is not certified.

## 5. Scientific and boundary gates

- The 26 planning-area polygons remain provisional World Bank 2018 geography, not confirmed NSO census wards.
- Legal boundary authority and a current NSO ward crosswalk are unresolved.
- All 15 indicator profiles remain review_required. Zero are approved.
- WorldPop census validation is incomplete.
- Sentinel-2 summaries remain review_required.
- WorldCover local accuracy assessment is incomplete.
- OSM completeness is unknown. ODbL compatibility for derived database redistribution still needs review.
- Landsat thermal publication remains held because coverage and alignment gates have not passed.
- Exact dependencies for the five integrated multi-source artifacts still need review.

## 6. Vercel preview build status

Vercel Git integration automatically starts preview builds for pushes to non-production branches. Six preview builds were created for commits on the working branch. All six ended in ERROR.

The latest observed preview was for commit `1aaf01639de89ba3387ba17a7a62de647fdb6a53`. Its build ran `tsc --noEmit && vite build` and failed on TypeScript errors in:
- `src/AdminGovernance.tsx` at lines 214, 248, 249 and 264.
- `src/App.tsx` at line 643.
- `src/DatasetStorageWorkbench.tsx` at line 320.
- `src/GeoJSONIntakeWorkbench.tsx` at line 4.

These errors are present in the working branch frontend. The documentation and metadata commits did not modify these frontend files. No manual deployment, production deployment or promotion was requested or performed. The automatic preview failures are recorded as a separate release blocker.

## 7. Test status

- Python tests were not run.
- Frontend test suite was not run.
- GitHub Actions returned no workflow runs for the latest audit commit.
- Vercel ran the frontend TypeScript/build command automatically and it failed.

No test suite is represented as passing.

## 8. Change control

- All work was performed through connected GitHub, Supabase and Vercel inspection tools.
- No local Mac terminal commands were requested.
- Supabase operations were read-only.
- No registry rows, Storage objects, bucket settings or policies were changed.
- No review status, visibility, lifecycle or data-role state changed.
- The connected branch was not updated.
- No manual deployment or production promotion was performed.
- Vercel automatically started preview builds on the working branch because of Git integration. All six failed.

## 9. Closure conditions

1. Obtain a supported server-side route to the private Storage object bytes and run byte-level verification for all 17 registered objects and the five unregistered objects.
2. Review and separately authorize the exact 17-row metadata update set. Preserve all existing review and access states.
3. Resolve the published-boundary read policy so public access follows an approved publication state, not only a path prefix.
4. Confirm authoritative Blantyre boundary status and complete the NSO ward crosswalk.
5. Complete WorldPop census and uncertainty review.
6. Assess local WorldCover accuracy.
7. Resolve OSM completeness and ODbL compatibility for derived products.
8. Persist individual checksums for all five Landsat scenes and rerun the thermal coverage/alignment assessment.
9. Complete exact source-dependency review for all five integrated artifacts.
10. Complete review for all 15 indicators.
11. Fix the recorded frontend TypeScript errors and run Python/frontend test suites.
12. After explicit approval, run one planned deployment and verify the exact deployed commit and live Render API.

## Final status

**The Phase 1 audit package is complete. Formal data acceptance remains blocked. Scientific release is not accepted. Production deployment has not been performed.**

The repository now has explicit evidence, metadata candidates, reproducibility gaps and closure conditions. No claim of byte-level integrity, scientific validation, passing tests or production readiness is made.
