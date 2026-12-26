# Phase 2, Prompt 1: Repository-wide audit

Date: 26 December 2026
Repository: `MkandawireChico/urban-heat-intelligence`
Audited branch: `redesign/blue-interface-foundation`
Comparison branch: `delivery/analytical-screening-api-ui`

## Scope

Compared the full branch history and changed-file inventory, then inspected the main API, governance store, monitoring persistence, PostgreSQL primitives, governance migration, authentication regression tests, CI workflows and selected frontend workbenches.

The branch is 151 commits ahead and 0 behind the delivery branch. The comparison reports 31 changed files.

The changed-file inventory includes:
- API: 455 additions and 125 deletions.
- Administrator governance store: 59 additions and 1 deletion.
- Monitoring store: 326 additions and 35 deletions.
- PostgreSQL store: 92 additions.
- Authentication regression tests: 1,493 additions.
- Frontend workbenches, authenticated request helper and 261 CSS additions.
- Two modified CI workflow files and three security/governance documents.

## Confirmed findings

### Finding 1: Duplicate monitoring import in the API

File: `src/heatadapt/api.py`

The same import block appears twice:
`from heatadapt.monitoring_import import (MonitoringImportError, preview_monitoring_csv, select_import_rows)`

The first occurrence is around line 64 and the duplicate is around line 78. Remove the duplicate and run Ruff in the verification stage. This is a straightforward source hygiene defect and a likely lint failure depending on the configured Ruff diagnostics.

### Finding 2: CI reports failed runs, but diagnostic logs are unavailable

The latest handover commit `2363b92305766bc0283bc67afe32ce8bebed5a77` has completed failed runs for both Python checks and the web application. Prompt 24 test commit `547dffe6b3ba47a41e8e44adf7d56d4e54520939` also has failed runs.

GitHub returned completed failed jobs with no step details. Fetching job logs returned a BlobNotFound response. Therefore the failure cause is not established. Do not classify these as code failures or infrastructure failures until fresh runner output is available.

### Finding 3: Workflow verification is incomplete

The Python workflow installs `.[dev,geo]`, runs pytest, Ruff and mypy under Python 3.11. The web workflow installs dependencies, runs the TypeScript check and production build under Node 22.

The workflows are configured to run on pushes to the redesign branch and by manual dispatch. Their definitions are present, but the available run records do not provide successful execution evidence.

### Finding 4: Database and Auth integration remain unverified

The governance migration defines the administrator workflow tables, a serialized audit-chain head, a hash-generation trigger, append-only audit event protection and grants for the `uhi_app` database role.

Source inspection confirms the intended transaction and lock implementation. It does not establish that the migration applies cleanly to the target database, that grants match the deployed role setup, or that live Supabase Auth callbacks and PostgreSQL commits behave correctly under failure.

### Finding 5: Cross-system reconciliation remains a release requirement

Supabase Auth and PostgreSQL do not share a distributed transaction. The governance code documents this boundary. A successful Auth mutation followed by a failed database commit still requires reconciliation. The release verification must exercise this failure path rather than relying only on mocked tests.

## Positive observations from the source review

- Governance writes use the shared PostgreSQL transaction advisory lock in the reviewed store paths.
- The administrator audit chain serializes chain-head updates with a row lock in its trigger.
- The migration denies the application role direct update, delete and truncate privileges on audit events and the audit-chain head.
- Authentication boundary tests are explicitly marked so the shared test fixture does not bypass authentication for those tests.
- The selected frontend workbenches use authenticated requests for protected planning and monitoring operations. Reviewer administration sends the Supabase bearer token explicitly.
- The sampled frontend files contained no TODO/FIXME markers or placeholder hash links.

These are source-level observations, not runtime or security certification.

## Verification priorities for the next prompts

1. Establish a reproducible Python and Node environment and clean the duplicate import.
2. Run Ruff, mypy, targeted governance tests and the full Python suite. Capture complete output.
3. Validate the governance migration and persistence paths against disposable PostgreSQL.
4. Test Supabase Auth integration with disposable accounts, including partial failure and recovery.
5. Run frontend type checks and a production build.
6. Verify API contracts and complete frontend workflows.
7. Reassess scientific data products and analytical outputs.
8. Review the complete diff again after fixes, then prepare a merge recommendation.

## Disposition

Prompt 1 audit is complete. No merge or deployment was performed. The redesign branch remains separate from the delivery branch. The next task is Prompt 2: establish a reproducible verification environment and resolve dependency and static hygiene issues.
