# Urban Heat Intelligence: 20-Hour Completion Plan

**Status date:** 29 December 2026  
**Study area:** Blantyre, Malawi  
**Plan branch:** `delivery/20-hour-completion`  
**Baseline branch:** `redesign/blue-interface-foundation`  
**Baseline commit:** `2635946aa824a06eb45b71acb18aafb2df0a51dd`  
**Execution budget:** 20 hours  
**Plan owner:** ChatGPT, with the repository owner retaining approval of paid, destructive or externally consequential actions.
**Execution record:** [docs/20_HOUR_EXECUTION_LOG.md](20_HOUR_EXECUTION_LOG.md)  



## Production release result — 29 December 2026

Pull request #23 was merged into `redesign/blue-interface-foundation` at `500878155451a0a77e836f5db216687f788fbbde`. Render deployment `dep-dcps89jbc2fs73aaoqp0` is live. Vercel production deployment `dpl_8vDDQAVBwTX8fT2BdmX3nYLsCcHf` is READY at [urban-heat-intelligence-psi.vercel.app](https://urban-heat-intelligence-psi.vercel.app).

All post-merge workflows passed: Python checks, frontend build and browser tests, production API smoke, and Render release acceptance. The production database health check confirms persistence is enabled and planning records use PostgreSQL. Evidence attachments and data-intake uploads remain disabled until durable object storage exists.

The application is deployed and operational as an evidence-limited prototype. The 0.990% Landsat target remains unmet (0.138% post-QA support; zero common post-QA support across five scenes). Analytical screening remains held. The 26 planning areas remain provisional; all indicator profiles remain review-required; no heat-risk score or intervention ranking is approved. First platform administrator bootstrap was deferred at startup and real MFA enrollment remains unverified.

See [Entry 037 in the execution log](20_HOUR_EXECUTION_LOG.md) for exact deployment IDs and production acceptance results.

## Latest execution status — 29 December 2026

This snapshot supersedes older progress counts in the work-package sections below. The detailed, timestamped record is in [20-Hour Execution Log](20_HOUR_EXECUTION_LOG.md).

Candidate branch: `delivery/20-hour-completion`. Draft pull request: #23. Automated verification was completed on candidate code commit `c85b4e6931b02cfa87c900c766bce5900afdb8b9`; subsequent commits added the post-deployment release-check workflow and documentation updates.

Verified candidate checks:
- Python: 925 tests passed. Ruff and mypy passed.
- Frontend: TypeScript check and Vite production build passed. All 7 Playwright browser tests passed, including the Sentinel-3 evidence panel and persistence/error-state handling.
- OSM real-data audit passed. The 204,374,202-byte uncompressed extract contains 198,545 features. The interactive response contains 13,761 simplified road, amenity and healthcare features, totals 3,404,424 bytes, and omits 184,150 individual building polygons. GitHub Actions peak RSS was 129.7 MiB. This is not a Render OSM runtime test.
- Landsat five-scene audit passed. The study grid has 262,667 cells; raw ST_B10 support is 946 cells (0.360%), post-QA support is 362 cells (0.138%), and common post-QA support across all five scenes is zero. Scene footprints cover the study boundary. Valid ST_B10, ST_EMIS and ST_EMSD masks coincide in the selected scenes. The user-specified 0.990% target is not met.
- The production API smoke on the existing Render deployment passed core JSON endpoints and all four CSV exports. Analytical screening correctly remains HTTP 503 under the evidence gate. The read-only database health check returned a connected `uhi` database using the `uhi_app` role.

Current evidence state:
- Sentinel-3 provides 11 daytime observations, 1,402 valid pixel observations and summaries for 26/26 provisional planning areas at approximately 1 km. It is broad context, not neighbourhood-scale heat evidence.
- The API catalogue contains 12 sources: 3 assessed, 6 downloaded and 3 planned. All 17 dataset/report registry artifacts and all 15 analytical indicator profiles remain `review_required`.
- The source-provenance endpoint reports 1 partial record, 0 complete records and 9 unrecognized source-discovery records. Provenance reconciliation is incomplete.
- The 26 planning areas remain provisional. No composite heat-risk score or intervention ranking is approved. Analytical screening remains unpublished.

Operational and release state:
- Supabase migration `20261229135824` was applied. The `uhi_app` role has no `TRUNCATE`, `REFERENCES` or `TRIGGER` privileges anywhere in schema `uhi`; all 10 tables have RLS enabled and are owned by `postgres`.
- The production database health endpoint verifies the application role and schema. The live value of `UHI_ENABLE_PERSISTENCE` has not been read. The candidate API fails closed when persistence is disabled. Monitoring evidence attachment routes remain disabled on Render until durable object storage exists.
- The first-admin startup path is now idempotent. Real administrator MFA enrollment is still unverified.
- Render production remains on `redesign/blue-interface-foundation` at `2635946aa824a06eb45b71acb18aafb2df0a51dd`. The delivery API has not been deployed. Render recorded six 512 MiB OOM terminations on 28 December; the 29 December core smoke used 75.7–79.6 MB, but did not request the OSM geometry endpoint.
- The live Render health-check path is empty although `render.yaml` specifies `/health`. The blueprint now declares `DATABASE_URL` and `UHI_ENABLE_PERSISTENCE` as unsynchronised values. No persistent disk is configured.
- The last ready Vercel preview is commit `fe844dc1`. It includes the thermal caveat updates but predates later persistence-status UI changes. The current delivery branch has not been promoted to Vercel production.
- The pinned deployment data files and manifest were restored to the last successfully deployed production commit. The attempted bundle refresh failed before upload because the runner lacked the original processing rasters. No new Supabase bundle was uploaded and the Render bundle digest was not changed.

Release decision: the candidate is suitable for a carefully labelled portfolio demonstration with its limitations visible. It is not yet an operational release. A controlled Render deployment and post-deployment acceptance run, confirmation of the persistence setting, real MFA enrollment, and a live OSM endpoint test still require owner approval. The scientific screening gate must stay closed until the 0.990% coverage target and provenance requirements are met.


> This is the active delivery plan. It replaces the older phase sequence as the execution authority for the next 20 hours. The audit below was completed before this plan was written. Status labels distinguish code present, local tests passed, production behaviour observed and scientific approval. Those are not interchangeable.

## 1. Delivery objective

Deliver a complete, stable, portfolio-grade demonstration release of Urban Heat Intelligence for Blantyre. The product must show a coherent evidence-to-planning workflow using the real datasets already acquired, explain their limitations, support transparent adaptation scenario exploration, and work reliably in the deployed application.

The release must stand out through the quality of its evidence handling, spatial reasoning, provenance, decision logic, interface and documentation. It must not manufacture scientific certainty to make the application look complete.

### What "complete in 20 hours" means

At the end of this time-box, a reviewer should be able to:

1. Open the production application and understand the purpose, study geography and current evidence state.
2. Inspect available thermal observations without confusing coarse Sentinel-3 LST with neighbourhood-scale Landsat measurements.
3. Explore population, vegetation, land-cover and OSM context with visible spatial support, dates, units and limitations.
4. Inspect all 26 provisional planning areas without mistaking them for confirmed NSO census wards.
5. Use the adaptation, scenario and equity workspaces with assumptions clearly identified as user-supplied rather than observed outcomes.
6. Inspect source provenance, quality gates and methodology.
7. Complete the supported sign-in and protected-workspace flows without exposing records to unauthorised users.
8. Export supported data and reports.
9. Use the application without service crashes, misleading values, dead controls or undocumented failure states.
10. Reproduce the verified build and test results from the documented instructions.

This is a demonstration and portfolio release, not a claim of policy approval or a validated clinical heat-risk product. Official boundary confirmation, field validation, independent source validation and local stakeholder sign-off require external evidence. They will not be fabricated or silently marked complete.

## 2. Audit of the current implementation

Audit basis:
- Repository branch `redesign/blue-interface-foundation`, commit `2635946aa824a06eb45b71acb18aafb2df0a51dd`.
- Current README, project roadmap, methodology, data catalogue, indicator-readiness record, analytical-screening workflow, persistence/security audit, deployment manifest, API and frontend source.
- User-run local verification on 28 December 2026.
- Render service events, deployment records and logs.
- Vercel production deployment records.

### 2.1 Verified implementation and evidence

| Area | What exists | Evidence and current interpretation |
|---|---|---|
| Python backend | FastAPI service and substantial geospatial, data-quality, scenario, equity, decision, monitoring and governance modules | 910 tests passed locally in the current virtual environment. This verifies the tested code paths, not every production workflow. |
| Frontend | React, TypeScript and Vite application with overview, heat, population, area profiles, integrated indicators, adaptation, scenarios, equity, evidence, decisions, monitoring, data, methodology and administration routes | Latest local production build passed TypeScript and Vite. The main JavaScript bundle is approximately 929 kB and triggers Vite's chunk-size warning. |
| Production frontend | Vercel production deployment | Deployment for commit `2635946aa824a06eb45b71acb18aafb2df0a51dd` is `READY`. The current deployed UI still needs a complete route and interaction check. |
| Production API | Render FastAPI service | Latest deployment for the same commit is marked `live`. The API smoke test returned HTTP 200 for health, project, datasets, source provenance, data readiness, boundary, integrated dataset, indicator catalogue, indicator review/readiness, WorldCover, vegetation and OSM area indicators. |
| Analytical screening | Provenance-checked Landsat/WorldPop screening endpoint | HTTP 503 is returned and is an intentional hold. It must stay held while the required Landsat coverage and report gates fail. |
| Integrated dataset | 26 provisional planning-area records joining WorldPop, Sentinel-2 NDVI, WorldCover and OSM indicators | Production smoke check confirmed 26 records. This is an exploratory cross-source join, not a common temporal baseline or approved comparative model. |
| Indicator registry | 15 registered indicators | All 15 remain `review_required`; approved comparisons are zero. No composite score or ranking is authorised by the current readiness record. |
| Blantyre geometry | 26 World Bank 2018 polygons and a dissolved study extent | Structurally processed and used consistently for exploratory integration. The 26 polygons have not been reconciled to the 23 NSO 2018 census wards or confirmed as current authoritative planning units. |
| Population | WorldPop Global2 R2025A 2024, approximately 100 m | Integrated estimates total approximately 977,271. Thirteen of 26 planning areas fall below the 95% valid-pixel coverage rule. These are modelled estimates, not census counts. |
| Vegetation | Sentinel-2 Level-2A NDVI summaries for September and October 2025 | September valid-pixel coverage is 99.46% (25/26 areas meet 95%); October is 99.95% (26/26 meet 95%). These are separate single-scene observations, not a validated seasonal trend or cooling measurement. |
| Land cover | ESA WorldCover 2021 v200 | Current zonal output reports 100% valid classified-pixel coverage. This is coverage of classified pixels, not local thematic accuracy or current ground truth. |
| OSM indicators | Dated OSM extract acquired 26 December 2026; 198,545 features processed | 26-area indicators exist. Completeness and positional quality remain unknown. Mapped absence is not real-world absence. |
| OSM geometry overlay | Optional GeoJSON overlay endpoint and frontend selector | The endpoint failed the production smoke test with HTTP 502. Its reader allows up to 512 MiB uncompressed input, equal to the Render instance's 512 MiB memory limit, then parses and validates the full object in memory. This is a high-risk memory path. |
| Sentinel-3 thermal context | 11 Sentinel-3 SLSTR daytime observations from 1 September to 29 October 2025 | Static artifact contains summaries for all 26 planning areas and 1,402 valid pixel observations. Nominal resolution is approximately 1 km. The artifact is `review_required`; it is broad morning surface-temperature context, not 30 m neighbourhood evidence or daily maximum heat. |
| Landsat thermal evidence | Five Landsat 8/9 L2SP scenes downloaded for 14 September to 1 November 2025 | Local alignment diagnostics report 0.307% common valid coverage across all five scenes and 0.341% coverage in at least one scene. Only 806 pixels were valid in all five scenes and 896 in at least one, from 262,646 study-area pixels. This does not support a citywide Landsat LST layer. No approved Landsat composite is published. |
| ASTER GED | Native-grid thermal reference assessed | Earlier native-grid coverage was approximately 0.228%; this does not provide a citywide thermal replacement. |
| Decision and planning workflows | Scenario, equity, decision, monitoring, evidence and intervention workspaces exist | Planning API paths are protected by Supabase session verification middleware. Runtime, persistence and role-boundary tests still need current production verification. |
| Persistence | PostgreSQL primitives plus SQLite fallback paths | PostgreSQL application writes require `UHI_ENABLE_PERSISTENCE=true`. Decision and monitoring code still has SQLite paths; monitoring support records also have SQLite storage. The previous audit reports no persistent Render disk and no production enablement flag. Recheck current configuration before any change. |
| Deployment data | Checksum-pinned bundle from private Supabase Storage | Render logs show the bundle is fetched, installed and verified at startup. Repeated restarts repeat this work. |
| Production API smoke | Read-only smoke script | The user's run stopped at OSM geometry HTTP 502 before the CSV endpoint checks. The CSV routes therefore were not verified by that run. The smoke script currently requests the full optional OSM geometry during every core smoke run. |

| GitHub Actions baseline | Python checks and web application workflows | On baseline commit `2635946`, CI confirmed 910 Python tests passed and Ruff passed. Mypy failed on one optional Sentinel-3 timestamp typing error at `api.py:1354`; the delivery branch now contains a typed-list correction, not yet reverified by CI. The Vercel build job passed. The production-smoke job failed on the same OSM geometry HTTP 502. |

### 2.2 What is not done

These are real delivery gaps, not optional polish:

1. **Thermal evidence is not yet fit for the intended spatial detail.** Landsat valid coverage is 0.341% in at least one scene and 0.307% common across all five. The user confirmed on 28 December that 0.990% is the intended Landsat spatial-coverage target. The repository still does not define whether the denominator is the study-area grid, exact boundary area or another mask, nor whether the target applies per scene, post-QA union, common-scene support or each planning area. Preserve the user-confirmed 0.990% value, but document these unresolved calculation semantics before declaring the threshold passed. Even meeting 0.990% would not by itself establish citywide representativeness or scientific adequacy.
2. **There is no approved citywide Landsat composite.** The current analytical screening endpoint correctly remains held.
3. **Sentinel-3 is not a substitute for Landsat neighbourhood analysis.** Its approximately 1 km resolution and 11 morning observations support broad thermal context only. The methodology document does not yet fully describe this newly added Sentinel-3 artifact.
4. **Population support is uneven.** Thirteen planning areas fall below the 95% valid-pixel coverage rule. Those values need visible area-level support warnings and sensitivity treatment.
5. **The study geography is provisional.** The 26 source polygons do not match the 23 NSO 2018 census wards. No official ward crosswalk exists in the repository.
6. **Indicator approval is incomplete.** All 15 indicators remain review-required and no comparisons are approved. A composite vulnerability score, heat-risk ranking or priority ranking must not be introduced to make the product appear finished.
7. **Source metadata is inconsistent across documents.** The roadmap is dated 20 December and names an older branch. The methodology omits Sentinel-3. Some catalogue statuses describe discovery rather than the acquired/processed state. The persistence audit contains older authentication statements that must be reconciled with the current Supabase auth middleware.
8. **The production API is unstable under the current memory limit.** Render events explicitly record repeated OOM kills at 512 MiB on 28 December. The captured request logs do not identify the exact request that caused each kill. The OSM full-geometry reader is the leading code-level risk, but the exact causal request still needs controlled reproduction.
9. **The OSM geometry smoke check is too expensive for a core health check.** A map overlay is optional. It must not be allowed to take down the core API or make all release checks fail.
10. **Production CSV routes were not reached by the failed smoke run.** They need separate verification after the API is stable.
11. **The latest deployed frontend has not had a complete production browser acceptance run.** An older local integrated-workspace demonstration exists, but it is not evidence for every current route.
12. **Persistence must be verified per workflow.** A healthy database connection does not prove decisions, monitoring plans, alert reviews, imports and evidence records all persist in PostgreSQL. Do not enable PostgreSQL writes until the actual storage paths and authentication gates are tested.
13. **The Render administrator bootstrap logged a deferred `RuntimeError` at startup.** The cause and effect on administrator setup must be checked.
14. **Performance and accessibility work is incomplete.** The main JavaScript bundle exceeds the 500 kB warning threshold. Older demo notes identify missing automated WCAG and full screen-reader verification.

## 3. Product scope for the 20-hour release

### Included

- Blantyre as the single study area.
- The existing 26 provisional planning areas, clearly labelled as such.
- Real acquired data only: WorldPop, Sentinel-2, WorldCover, OSM, Sentinel-3 and any Landsat scenes that pass the renewed QA gate.
- A separate thermal evidence presentation for Sentinel-3 coarse morning LST and Landsat high-resolution evidence.
- Spatial support, source date, resolution, missingness and review state alongside every indicator.
- Existing scenario, equity, feasibility and governance tools, with user assumptions clearly separated from observed data.
- Working core navigation, map selection, filters, source details, retry/error states and supported exports.
- Supabase-authenticated protected planning routes.
- Stable production API and frontend deployment.
- Reproducibility, methods, limitations and release documentation.

### Explicitly excluded from this release

- Claiming the 26 source polygons are the 23 NSO wards.
- Publishing official ward rankings or a composite heat-risk/vulnerability score.
- Describing Sentinel-3 1 km observations as 30 m neighbourhood heat.
- Treating Landsat 0.341% coverage as a usable citywide thermal map.
- Claiming personal exposure, indoor temperature, clinical heat risk, causal cooling effects or intervention impact.
- Treating OSM as a complete infrastructure inventory.
- Treating WorldPop estimates as census counts.
- Using synthetic values as observed Blantyre evidence.
- Claiming policy readiness without local technical and stakeholder review.
- Enabling operational decision writes if the complete persistence and authorisation path is not durable and verified.

## 4. Twenty-hour execution sequence

The audit is complete. The following six work packages consume the 20-hour execution budget. Work proceeds in this order. A later package does not bypass a failed scientific or security gate.

### Work package 1: Recover and qualify thermal evidence — 4 hours

**Objective:** establish whether the Landsat coverage failure is caused by acquisition, QA, grid alignment, clipping or an incorrect coverage calculation. Decide which thermal evidence is fit for the release.

Actions:
1. Prior discussion confirms the user-stated 0.990% target concerns Landsat coverage. The current audit grid contains 262,667 study-area cells; an earlier diagnostic used 262,646 cells. Record this grid-version difference and resolve whether acceptance uses union support across scenes or common support in every scene. Do not silently switch denominators.
2. Reproduce the 0.307% and 0.341% diagnostics from the exact local raster outputs and sidecars.
3. Inspect the five selected scenes independently: native and processed CRS, affine transform, raster dimensions, bounds, footprint overlap, NoData, QA_PIXEL, QA_RADSAT, ST_QA, cloud/shadow masks and valid-pixel counts.
4. Compare scene footprints against the dissolved study extent and the exact planning-area geometry. Check whether the raster grid, AOI rasterisation or mask application explains the unexpectedly small support.
5. Review the selection window and query additional seasonally appropriate Landsat 8/9 L2SP scenes only where the same processing and QA rules can be applied consistently.
6. Recompute per-scene, union and common coverage. Preserve observation-count rasters and per-area coverage.
7. Do not lower the valid-pixel or uncertainty thresholds merely to publish a composite.
8. If adequate Landsat support cannot be established inside this time-box, retain the Landsat publication hold and make Sentinel-3 the explicitly coarse thermal-context layer. Do not manufacture a 30 m heat surface.

**Deliverables:** reproducible coverage diagnostic, scene decision table, updated thermal provenance, and a clear publish/hold decision.

**Exit gate:** the 0.990 metric is defined; all published thermal values have verified spatial support; Landsat remains withheld unless its own QA and coverage gates pass.

### Work package 2: Reconcile data catalogue, provenance and scientific documentation — 2 hours

**Objective:** make the repository, API, interface and research documentation describe the same evidence.

Actions:
1. Update the data catalogue and source-provenance records to distinguish discovered, downloaded, processed, screened, reviewed and approved states.
2. Record the Sentinel-3 artifact checksum separately from the source-scene checksums. Do not put an artifact checksum in a field whose meaning is source-product checksum.
3. Add the Sentinel-3 processing baseline, 11 acquisition identifiers, observation dates, nominal 1 km resolution, 1,402 valid pixel observations and limitations to the methodology.
4. Record Landsat's actual coverage and held status. Do not describe the five scenes as a citywide composite.
5. Record WorldPop coverage variation, Sentinel-2 single-scene dates, WorldCover reference year and OSM snapshot date/completeness state.
6. Reconcile the old project roadmap, persistence audit and final demonstration notes with the current branch and current implementation.
7. Keep the 26-area geography and 23-ward mismatch explicit in every relevant document and label.

**Deliverables:** current data catalogue, source-provenance record, methodology reference and project status documentation.

**Exit gate:** the same source dates, coverage values, geographic labels and review states appear in the API, UI and documentation.

### Work package 3: Stabilise the API and constrained Render service — 3 hours

**Objective:** stop optional spatial work from destabilising core application requests.

Actions:
1. Inspect the deployment bundle size and OSM extract's compressed and uncompressed sizes.
2. Reproduce the OSM endpoint under a memory budget representative of the Render instance.
3. Replace full-document loading with a bounded, safe approach. Preferred order: publish a pre-generalised map derivative; otherwise return a controlled, documented unavailable response and keep the optional overlay disabled. Never allow a request to consume the instance's entire memory limit.
4. Set an OSM payload limit materially below the service memory limit, with a graceful HTTP response before JSON materialisation. A 512 MiB application limit on a 512 MiB instance is not acceptable.
5. Remove the full optional OSM geometry fetch from the default production smoke path. Test it separately and only when the optional overlay is enabled.
6. Keep OSM area indicators and CSV independent from the geometry overlay.
7. Inspect startup bundle provisioning and the administrator-bootstrap RuntimeError. Reduce repeated startup work only where it can be done without weakening checksum verification.
8. Verify core API JSON and CSV endpoints, including the held analytical-screening response.

**Deliverables:** safe OSM overlay behaviour, corrected smoke-test separation, startup diagnosis and complete API smoke report.

**Exit gate:** core API smoke passes without OOM or restart; optional OSM geometry either returns a bounded valid FeatureCollection or a deliberate documented unavailable response.

### Work package 4: Finish the evidence-led frontend — 4 hours

**Objective:** make the deployed application coherent, complete and credible.

Actions:
1. Inspect every production route at desktop, tablet and mobile widths.
2. Make the overview distinguish available contextual evidence from held Landsat screening. Do not imply a published analytical screening report exists when the API returns 503.
3. Present Sentinel-3 as approximately 1 km morning LST context, with the 11-scene period, valid-observation support, review-required status and limitations visible beside the map or table.
4. Keep the Landsat map and statistics withheld while coverage is insufficient. Show the reason and the next evidence requirement.
5. Present WorldPop values with area-level support warnings. Preserve null values and never convert missing pixels to zero.
6. Present Sentinel-2 NDVI as separate September and October observations, not a trend or cooling estimate.
7. Present WorldCover as 2021 mapped composition, not current validated ground truth.
8. Present OSM as mapped context with unknown completeness. If the geometry overlay is disabled for memory safety, retain the area-indicator table and explain the limitation.
9. Keep provisional area names from being presented as confirmed administrative ward identities.
10. Test the adaptation, scenario and equity workspaces. Clearly mark user-entered costs, weights, denominators and benefit assumptions.
11. Test sign-in, sign-out, protected routes, reviewer/admin navigation, empty states, retries and permission failures.
12. Remove or implement inert controls. Keep the established light-blue and neutral visual system. Improve route splitting if it reduces the initial bundle without destabilising the application.

**Deliverables:** completed core user journeys, clear data-status states, responsive interface and updated screenshots or walkthrough evidence.

**Exit gate:** all visible controls have a defined working behaviour; no unsupported metric or administrative label appears; core routes work at desktop, tablet and mobile widths.

### Work package 5: Verify governance, authentication and persistence — 3 hours

**Objective:** ensure protected workflows do not create a false impression of durable or authorised records.

Actions:
1. Inspect current Render environment-variable names and service configuration without printing secret values.
2. Verify Supabase Auth middleware covers equity, scenarios, decisions, monitoring plans, imports, alerts, evidence and intervention write routes.
3. Test unauthenticated, authenticated non-admin, reviewer, approver and platform-admin access where those roles apply.
4. Verify the administrator bootstrap failure and ensure the account recovery path is usable.
5. Trace each write workflow to its actual store. Distinguish PostgreSQL-backed core records from SQLite-backed monitoring support records and file storage.
6. Do not enable `UHI_ENABLE_PERSISTENCE` until every workflow that depends on persistence has a compatible durable path and the auth tests pass.
7. If complete durable persistence cannot be verified within the time-box, keep operational writes disabled or explicitly demo-only. Do not store real municipal decisions, personal information or irreplaceable evidence in ephemeral storage.
8. Test version conflicts, audit-history verification and restart durability for any workflow retained as operational.

**Deliverables:** route/role matrix, storage inventory, persistence decision, and verified protected-workflow test report.

**Exit gate:** no unauthorised planning writes; no real operational records in ephemeral storage; every enabled write workflow has a verified durable store and audit history.

### Work package 6: Full verification, release and handover — 4 hours

**Objective:** prove the release works and document exactly what it does and does not establish.

Actions:
1. Run the full Python test suite after all code changes.
2. Run targeted Ruff checks and resolve new lint issues. Record any pre-existing type-check backlog separately rather than hiding it.
3. Run the frontend typecheck and production build.
4. Run the revised production API smoke suite. Verify all JSON endpoints and all CSV exports.
5. Verify the analytical-screening hold remains correct if Landsat evidence still fails.
6. Verify OSM optional-overlay behaviour does not restart Render.
7. Verify Vercel's production deployment is READY on the intended commit.
8. Verify Render remains available without OOM/restart during the acceptance window.
9. Exercise the production UI: overview, thermal evidence, population, integrated indicators, map selection, filters, exports, scenarios, equity, evidence and protected planning workflows.
10. Check desktop, tablet and mobile layout, keyboard operation, colour contrast and browser console/network errors.
11. Update README, methodology, data catalogue, API, deployment runbook, project status and release notes.
12. Record the final commit, deployment identifiers, test outputs, accepted limitations and any deferred blockers.

**Deliverables:** passing test/build/smoke evidence, production acceptance report, reproducibility instructions, current project documentation and a portfolio demonstration walkthrough.

**Exit gate:** all critical release checks pass; any remaining limitations are visible, bounded and documented; no scientific or security gate is bypassed.

## 5. Release acceptance checklist

The 20-hour release is complete only when each applicable item has evidence.

### Scientific and data integrity
- [ ] The user-stated 0.990% Landsat target is applied to the current 262,667-cell study grid, with the acceptance aggregation rule (union versus common support) explicitly defined.
- [x] Landsat coverage is independently reproduced and its publish/hold decision documented.
- [x] Sentinel-3 is labelled approximately 1 km and morning-only.
- [x] No Sentinel-3 value is represented as neighbourhood-scale 30 m evidence.
- [x] All 26 areas remain provisional planning areas.
- [x] WorldPop missing support is visible; no missing value is converted to zero.
- [x] NDVI, WorldCover and OSM retain their source-specific dates and limitations.
- [x] All indicators remain review-required unless a real evidence review supports a status change.
- [x] No unsupported heat-risk, vulnerability, equity or intervention ranking is published.

### Application and API
- [ ] A READY Vercel preview exists for the exact release-candidate commit.
- [ ] Vercel production deployment is READY.
- [ ] Render API stays live without OOM/restart during the acceptance window.
- [ ] Core JSON endpoints pass.
- [ ] CSV endpoints pass.
- [x] The expected 503 hold for analytical screening is handled clearly by the UI.
- [ ] OSM geometry cannot exhaust the Render memory limit.
- [x] All main public, protected and admin routes have browser coverage.
- [ ] All visible controls have been exercised.
- [x] Desktop, tablet and mobile layouts have been checked.

Deployment note: Vercel rejected a fresh preview deployment with HTTP 402 because the team exceeded 100 API deployments in the current 24-hour window. The last READY preview predates the latest UI changes. The project owner must resolve the limit or wait for the 24-hour reset before the preview and production deployment gates can pass.

### Security and persistence
- [x] Protected planning endpoints reject unauthenticated requests.
- [x] Role-specific administration routes reject unauthorised users.
- [x] Monitoring evidence and data-intake file writes fail closed on Render until durable object storage exists.
- [x] Data-intake endpoints require verified Supabase sessions.
- [ ] The platform administrator has completed real TOTP enrollment.
- [x] No production write path silently falls back to ephemeral SQLite.
- [ ] Any enabled persistent workflow survives redeploy/restart and retains a verifiable audit history.
- [x] Real operational records are not accepted by a workflow whose durability is unproven.

### Reproducibility and handover
- [x] Python tests pass.
- [x] Frontend typecheck and production build pass.
- [ ] Production API smoke checks pass.
- [x] Data sources, versions, dates, checksums and limitations are documented.
- [ ] README and methodology match the deployed product.
- [ ] A second analyst has sufficient instructions to reproduce the supported outputs.

## 6. Deferred items that are not failures of this release

These remain research or external-validation work after the 20-hour demonstration release:

- Authoritative current Blantyre city and planning-ward GIS confirmation.
- A defensible crosswalk between the 26 World Bank source polygons and the 23 NSO 2018 census wards.
- Independent population validation and resolution of the 13 low-support planning areas.
- Field or reference-station validation of satellite surface temperature.
- Multi-season and multi-year thermal analysis with adequate spatial coverage.
- Local ground-reference validation of WorldCover and OSM completeness.
- Local technical and community review of intervention feasibility, costs and distributional impacts.
- Scientific approval of indicator comparisons and any future composite scores.
- Claims about air temperature, personal exposure, clinical risk, causal cooling or health outcomes.
- Full WCAG conformance and formal user-acceptance review with external stakeholders.

These items must remain visible in the final handover. The project must not imply they were completed by software implementation alone.

## 7. Execution rules

1. Work from `delivery/20-hour-completion`. Do not switch the production branch or overwrite the user's local runtime data.
2. Keep commits focused and reversible. Do not delete untracked local files or user data.
3. Do not make paid infrastructure changes, delete resources, alter unrelated Supabase projects or expose secrets.
4. Do not change scientific thresholds merely to make a test pass.
5. Do not add another dataset unless it materially improves the evidence and its provenance and processing can be verified within the time budget.
6. Do not add new modules while an existing core workflow is broken.
7. Update this plan's execution log and acceptance checklist as each work package closes.
8. If a work package hits an external dependency, implement the safest honest fallback and record the dependency. Do not pretend the dependency was resolved.
9. Reserve the final four hours for verification and handover. Do not spend the release window on optional redesign after the freeze.
10. The assistant performs repository, code, documentation and connected deployment work directly wherever the available access permits. Any action requiring local-only files, a private account approval or paid service change must be identified precisely rather than disguised as completed work.

## 8. Execution log

| Work package | Budget | Status | Evidence / commit |
|---|---:|---|---|
| Audit and baseline | Completed before the 20-hour execution budget | Complete | Repository and deployment audit recorded in this document |
| 1. Thermal evidence | 4 h | Diagnostic complete; fallback validation in progress | Five-scene audit found 0.360% raw ST_B10 support, 0.138% post-QA support and zero common support. The 14 September probe showed exact ST_B10/ST_EMIS/ST_EMSD mask agreement across 884 valid Blantyre cells. USGS documents missing ASTER GED emissivity as a cause of missing Landsat ST pixels. Landsat ST is rejected for citywide/planning-area analysis. Sentinel-3 remains broad 1 km context only. |
| 2. Data and provenance | 2 h | In progress | All 15 registered indicators remain review-required, with zero approved for screening. WorldPop has 13 areas below 95% valid coverage (minimum 53.16%); a coverage-adjusted sensitivity scenario is 19.37% higher than the observed sum, but is not an approved estimate. Sentinel-2 NDVI is single-scene; WorldCover lacks local accuracy validation; OSM completeness is unknown. Sentinel-3 has 11 daytime observations at ~1 km across 26 provisional areas and remains review-required. |
| 3. API and Render stability | 3 h | In progress | Delivery branch bounds OSM decompression at 8 MiB and uses a 1 MiB in-memory spool. The optional overlay is skipped in default production smoke. Core API and four CSV exports pass. Render recorded 512 MiB OOM kills during older overlapping smoke jobs. Guarded endpoint is not deployed or production-verified yet. |
| 4. Frontend completion | 4 h | Browser smoke passed; preview blocked | TypeScript and production build pass. Playwright passes 5/5 tests: eight public workspaces render, five planning routes show the sign-in gate, five admin routes redirect unauthenticated users, sign-in/recovery works, the OSM endpoint is not called by default, road geometry loads only after selection, and simulated administrator TOTP setup works at mobile width. The available Vercel preview is stale at `13e380a`; new deployment is blocked by the 100/day quota. |
| 5. Governance and persistence | 3 h | In progress; owner MFA action required | Supabase audit confirms 10/10 UHI tables have RLS, `uhi_app` is non-superuser and does not bypass RLS, and one platform admin is provisioned. The admin has no verified MFA factor. TOTP enrollment/challenge UI is implemented and the simulated browser flow passes. The owner must complete real enrollment before privileged actions; invitations, role changes, recovery and persistence still need live tests. Leaked-password protection is disabled and needs approval before changing. |
| 6. Verification and handover | 4 h | In progress | Latest remote CI: 911 Python tests passed, Ruff and mypy passed (71 files), frontend type check/build passed, and Playwright passed 5/5 browser tests, including the mocked TOTP enrollment flow, mobile overflow check, and opt-in OSM geometry selection. The real-data OSM audit produced a provenance-verified 3.4 MB map response with 13,761 simplified road, amenity and healthcare features. Controlled production API smoke passed; four CSV exports returned HTTP 200 and analytical screening correctly remains HTTP 503. OSM guard is not deployed, authenticated live journeys remain untested, and release is blocked by Vercel quota. |

**Total execution budget: 20 hours.**

**Current implementation branch:** `delivery/20-hour-completion`  
**Draft pull request:** [#23](https://github.com/MkandawireChico/urban-heat-intelligence/pull/23)  
**Latest delivery commit at this update:** `aa3b9552ff332b2f9c982f09a6fa5d41dd85333c`

The diagnostic and API changes are not yet verified by a fresh CI run or production deployment. Do not treat the changes as live until the relevant checks complete.

## 9. Final go/no-go rule

At the end of the 20-hour budget:

- **GO for portfolio demonstration** only if the application is stable, the core user journeys work, data labels and provenance are accurate, and all critical tests pass.
- **NO-GO for public operational use** if persistence, access control, scientific validation or production stability remains unverified.
- **NO-GO for scientific heat-risk claims** unless the thermal, geographic and validation requirements are independently satisfied.

A technically complete demonstration is a meaningful deliverable. It is not a licence to overstate the evidence.


## Execution amendment: coverage target and evidence decision (29 December 2026)

The user-confirmed Landsat spatial-coverage target is 0.990%. The exact denominator and aggregation rule remain undocumented. The remote audit now reports 262,667 study-area grid cells, 946 raw ST_B10 support cells (0.360%), 362 post-QA support cells (0.138%) and zero cells valid across all five selected scenes. The post-QA union is below the user-confirmed target. The current five-scene Landsat product is held.

The five-scene emissivity diagnostic found complete overlap between valid ST_B10 and ST_EMIS/ST_EMSD pixels inside the study boundary for every selected scene, with zero thermal pixels lacking emissivity support. This supports missing/rejected ASTER GED emissivity as the mechanism behind the missing ST_B10 coverage in this selected set. The five source grids also differ, so any multi-scene composite requires a separate documented alignment method. Neither alignment nor a different date in the same path/row will recover pixels missing from the static emissivity reference.

The 0.990% threshold is a minimum project target, not a published scientific standard. Passing it would not establish representative citywide or planning-area coverage. Do not use the threshold alone to approve a heat surface or priority ranking.
