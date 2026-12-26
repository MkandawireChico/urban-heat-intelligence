# Phase 2 Prompt 10: Final release-readiness assessment

Date: 2026-12-26
Repository: MkandawireChico/urban-heat-intelligence
Head branch: redesign/blue-interface-foundation
Base branch: delivery/analytical-screening-api-ui

## Executive decision

DECISION: NOT READY TO MERGE OR RELEASE.

The redesign branch contains substantial application, data, API, governance and documentation work. The ten-prompt review identified no basis for declaring the branch production-ready. Both required CI workflows fail on the latest reviewed commit, detailed job steps and logs are unavailable, the integrated staging acceptance suite has not been executed, and several database and scientific approval gates remain open.

This assessment does not reject the project direction or the implemented work. It records that the evidence required for a safe merge and release is incomplete. Keep the pull request in draft. Do not merge or deploy until the blocking gates below have evidence and an authorized release decision.

## Branch and pull request state

At the time of review:
- Base: delivery/analytical-screening-api-ui
- Head: redesign/blue-interface-foundation
- Ahead: 162 commits
- Behind: 0 commits
- Files changed in comparison: 40
- Pull request #21: open, draft, not merged
- Latest documented release-preparation commit: 6c46245ac8e45b376ed65cbe999aa33f89cf926e

The comparison establishes branch divergence only. It does not establish that all 162 commits are correct, tested, conflict-free in deployment, or suitable for production.

## CI and test evidence

The latest push triggered:
- Python checks, run 51974790472: failed. Job `test` failed.
- Web application, run 51974790561: failed. Job `build` failed.

GitHub job metadata did not include step details or usable log URLs. The root causes remain unknown. The review must not infer a specific failing command or label the failures as code, dependency, runner or infrastructure defects without logs.

Across Prompts 1-9, repository source, configuration, test inventories and workflow definitions were inspected. Test counts and source-level checks are not test execution. No successful full Python test run, Ruff, mypy, npm ci, TypeScript check, frontend build, browser E2E, geospatial processing run, concurrency stress test or integrated staging acceptance run was established in this phase.

The following remain unverified:
- Python test suite and static checks under the CI Python version.
- Web dependency installation, TypeScript and production build.
- Full frontend-to-API authenticated workflow.
- Database transaction, rollback, concurrent update and audit-chain behavior under load.
- Upload, export, report publication and persistent-storage behavior after restart.
- Cross-service failure and reconciliation between Supabase Auth and PostgreSQL.

## Findings by workstream

### Repository and dependencies

- Duplicate monitoring import was removed.
- Web CI installation was changed to `npm ci` to honor the committed lockfile.
- Python dependency ranges remain unpinned; no lockfile or constraints file was added because a verified dependency resolution and test run were unavailable.
- Python CI targets 3.11. Compatibility with newer Python versions is not established.
- GitHub Actions failures do not provide sufficient evidence to identify the root cause.

### Backend, API and integration

- Source inspection found shared bearer-token middleware protecting planning workspace API prefixes.
- Administrative endpoints use the platform administrator guard.
- Artifact review paths include identity, hash, reviewer/approver role and separation-of-duties checks.
- Test-only auth bypass is controlled through application state and must remain disabled in deployed environments.
- No live end-to-end browser/API workflow or full backend test pass was recorded.
- Cross-system Supabase Auth and PostgreSQL operations do not share a distributed transaction. Partial failures require explicit reconciliation.

### Database and governance

- The governance migration is present in live migration history.
- Seven governance tables and expected constraints were present in the inspected schema.
- The application role is restricted and does not have BYPASSRLS.
- Direct anon/authenticated table grants were absent in inspected checks, but RLS is disabled on all seven governance tables. Supabase advisor flags this. This is a defense-in-depth issue and should be resolved with reviewed RLS policies and regression tests before enabling administrative workflows.
- The live governance bootstrap is incomplete; no administrator audit events or invitations were present in the reviewed state.
- No verified administrator MFA factor was present in the last Auth review. Privileged operations require AAL2 and verified MFA.
- Leaked-password protection was disabled in the reviewed Auth configuration.
- Invitation and recovery token delivery still requires an operational process; automated email delivery was not verified.
- No live concurrent transaction stress or rollback test was completed.

### Frontend

- All 17 inspected sidebar navigation entries had corresponding route definitions.
- Recovery route and not-found handling exist.
- Planning and administration routes have access guards.
- Supabase sessions are revalidated on restoration and authenticated API requests attach the current access token.
- No MFA enrollment/challenge UI was found in the reviewed frontend.
- Frontend typecheck, production build and browser tests have no passing evidence in this phase.

### Scientific and analytical integrity

- The project uses 26 provisional 2018 boundary polygons. No verified crosswalk to the 23 NSO census wards or authoritative current planning boundaries was established.
- The integrated dataset was previously reported as 26 records and 113 fields, but the generated dataset and raster assets are absent from the current Git tree. Their exact bytes and checksums were not revalidated on this branch.
- All 15 registered indicators remain `review_required`; no comparisons are approved.
- WorldPop valid-pixel coverage was previously reported below 95% in 13 areas, requiring sensitivity analysis.
- Sentinel-2 September coverage met the 95% threshold in 25 areas; October met it in all 26. Cross-date comparability has not been established.
- WorldCover classified coverage was reported as 100%, but local thematic accuracy is not validated.
- OSM completeness and positional accuracy remain unknown.
- Landsat common valid coverage was previously recorded at 0.307% of AOI pixels; any-scene coverage was 0.341%. This does not support representative citywide inference.
- ASTER GED valid coverage was previously recorded at approximately 0.228%.
- LST is not air temperature, indoor temperature, personal exposure or clinical heat risk. No composite vulnerability score, ranking or intervention priority is approved.
- Geospatial processing and analytical workflows have not produced a successful execution record in this phase.

### Deployment and operations

- The project architecture identifies Vercel for the frontend, Render for the API and Supabase for database/Auth.
- Provider-side build settings, start commands, persistent disks, domains and environment scopes were not independently verified during this phase.
- Persistent storage and restart recovery for spatial files, reports, intake artifacts and any local stores require staging tests.
- Backup/restore and rollback procedures require verification.
- Production CORS origins, frontend API origin, server-side secrets and target Supabase project must be checked against the actual deployment environments.
- No hosting configuration or secrets were changed.

## Release blockers

P0: Required before merge or any production release

1. Obtain actionable logs for Python and web CI failures, fix the underlying causes, and achieve successful required checks on the proposed merge commit.
2. Run the full backend and frontend test suites, static checks, production build and browser E2E tests. Preserve run URLs and artifacts.
3. Execute controlled staging acceptance for authentication, protected API routes, data APIs, exports, uploads, administration and recovery flows.
4. Apply a reviewed RLS migration for the seven governance tables, with least-privilege policies for the application role and tests proving anon/authenticated access remains blocked.
5. Complete and verify administrator MFA enrollment/challenge and enable leaked-password protection before activating privileged administration.
6. Verify persistent file storage, restart recovery, backup and restore, and deployment rollback.
7. Verify Vercel, Render and Supabase environment configuration without exposing secrets.

P1: Required before policy-facing analytical use

1. Reconcile the 26-area boundary geography with authoritative planning geography and the 23 NSO wards, or retain explicit provisional labels.
2. Revalidate the integrated dataset, per-area coverage, checksums and source lineage from the actual generated artifacts.
3. Complete indicator-specific review and sensitivity analysis. Keep all unapproved indicators blocked.
4. Establish temporal comparability for NDVI, validate WorldCover locally, and document OSM coverage limitations.
5. Improve or replace Landsat/ASTER spatial support before producing representative citywide surface-temperature summaries.
6. Execute the scientific processing workflows and retain reproducible outputs and QA evidence.
7. Reconcile stale roadmap and geospatial status documentation with the later acquisition records.

## Merge and deployment recommendation

- Keep PR #21 in draft.
- Do not merge the redesign branch yet.
- Do not deploy to production.
- Continue with CI log recovery and test repair as the immediate next engineering task.
- After all P0 gates pass, review the complete PR diff and migration plan, then request an explicit merge decision.
- Treat P1 scientific gates as mandatory before public or policy-facing claims, even if a technically controlled software release is later approved.

## Scope and integrity statement

This final assessment records evidence gathered during Prompts 1-9. It does not claim execution of tests that were not run. Previously recorded local dataset metrics are identified as prior evidence, not freshly recomputed values. No user data, production secrets, live Auth accounts, database schema, source rasters, indicator approval states, merge state or deployment state were changed by this assessment.

Final status: NOT MERGE-READY. NOT PRODUCTION-READY. Continue controlled engineering and verification; do not represent the application as a validated heat-risk or prioritisation model.


## Follow-up CI diagnosis and corrective changes (2026-12-26)

The first release assessment was followed by another CI and deployment investigation.

### Confirmed frontend build defects and fixes

Vercel build logs for deployment commit 7efbbd41ea6de70ca9b1818cb44b6713d74a374e were retrieved. The build reached TypeScript checking and failed with three TS6133 unused-declaration errors:
- `web/src/App.tsx`: unused `isAdaptation` declaration.
- `web/src/App.tsx`: unused `isScenario` declaration.
- `web/src/DataQualityWorkbench.tsx`: unused `label` tuple binding.

The current redesign branch source was checked and contained the same three declarations. They were corrected without changing runtime behavior:
- Removed the two unused path flags from `web/src/App.tsx`.
- Changed the count-check tuple callback to ignore the unused first element in `web/src/DataQualityWorkbench.tsx`.

Commits:
- `c5f9fadd95a726ada0810c5c8324019868c7e58b`
- `2a9e075de87e26f7f03be8b104f6ca8f9b694911`

These source fixes are not yet verified by a successful build. No successful run on the corrected head has been recorded.

### CI rerun result

The two failed GitHub Actions jobs were rerun:
- Python checks run 51974913745, attempt 2: failed.
- Web application run 51974913758, attempt 2: failed.

Both jobs completed in approximately seven seconds. The job API reports zero steps, runner_id 0, and no runner name. Step-summary responses are empty. Downloading both job logs returned BlobNotFound. The specific reason for the GitHub Actions job failures therefore remains unknown. Do not infer that pytest, Ruff, mypy, npm ci or TypeScript ran in these two reruns.

### Vercel deployment limit

The GitHub commit status for assessment commit `28eedea70bde739a44dc01facf61cb82e08bc6e6` reports: `Deployment rate limited — retry in 24 hours.` The Vercel project is on the Hobby plan. This is a provider deployment quota limit, separate from the Python and web GitHub Actions jobs.

Vercel build logs from the older deployment confirm the frontend TypeScript errors listed above. The Vercel deployment history also shows multiple recent preview deployments in ERROR state. No preview deployment for the corrected head `2a9e075de87e26f7f03be8b104f6ca8f9b694911` was found during this check. Do not describe the current head as deployed.

### Pull request correction

A fresh repository query confirms pull request #21 is not for `redesign/blue-interface-foundation`. PR #21 has head `delivery/analytical-screening-api-ui` and base `delivery/population-weighted-screening`. A query for pull requests with head branch `redesign/blue-interface-foundation` returned no results. The earlier association of PR #21 with the redesign branch was incorrect and is withdrawn. The redesign branch currently has no associated pull request in the repository query.

### Updated branch state

- Base: `delivery/analytical-screening-api-ui`
- Head: `redesign/blue-interface-foundation`
- Ahead: 165 commits
- Behind: 0 commits
- Changed files: 41
- Current head commit: `2a9e075de87e26f7f03be8b104f6ca8f9b694911`

### Updated decision

The three confirmed frontend TypeScript issues were corrected. Frontend build success remains unverified. GitHub Actions reruns still fail before exposing any steps or logs. Vercel preview deployment is blocked by the deployment-rate quota. The database RLS, administrator MFA, staging E2E, persistent storage, rollback and scientific approval gates remain open as described above.

Decision remains: do not merge or deploy. Recheck CI on the corrected head when a run is available, obtain actionable runner logs, and retry Vercel only after the quota window resets. No production deployment was attempted.
