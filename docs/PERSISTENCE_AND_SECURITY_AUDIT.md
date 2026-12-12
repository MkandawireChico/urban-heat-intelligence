# Persistence and Security Audit

Audit date: 12 December 2026  
Repository branch: `fix/mypy-and-spatial-compatibility`  
Scope: API persistence implementation and the deployed Render service configuration. This is a code/configuration audit, not a penetration test or a live data-loss test.

## Executive finding

The API is deployed and the Supabase PostgreSQL connection is healthy. The application is not yet operating as a consistently durable, authenticated system.

The deployed Render service currently exposes only these environment-variable names: `DATABASE_URL`, `HEATADAPT_CORS_ORIGINS`, and `PYTHON_VERSION`. The service configuration reports the Free plan and does not show a persistent disk. The code enables PostgreSQL application writes only when both `DATABASE_URL` is present and `UHI_ENABLE_PERSISTENCE=true`. That flag is not present in the deployed service environment.

As a result, the decision and monitoring record stores follow their SQLite fallback paths in the current deployment. SQLite databases and uploaded files are written to the service filesystem. Without a persistent disk, those files must be treated as temporary and at risk during service replacement, redeployment, or restart.

Do not enter real municipal decisions, personal information, monitoring observations, or irreplaceable evidence into the current deployment until storage durability and access control are resolved.

## Verified deployment facts

- API service: `urban-heat-intelligence-api`.
- Hosting: Render web service, Frankfurt region.
- Plan: Free.
- Start command: `uvicorn heatadapt.api:app --host 0.0.0.0 --port $PORT`.
- Configured environment-variable names: `DATABASE_URL`, `HEATADAPT_CORS_ORIGINS`, `PYTHON_VERSION`.
- No persistent disk is listed in the service configuration.
- The API database health endpoint successfully connected to Supabase and identified the `uhi` schema and required application tables.
- The health endpoint checks connectivity and table presence. It does not exercise application create, read, update, delete, audit, or recovery workflows.

No secret values or connection strings are included in this report.

## Storage inventory from the code

| Workflow | Current implementation | Current risk / limitation |
| --- | --- | --- |
| Decision records and decision history | `decision_log.py` supports PostgreSQL through `postgres_store.py` when `postgres_enabled()` is true. Otherwise it writes to `data/decision_log.sqlite3`. | The production environment does not set the enabling flag. The fallback is local SQLite on a service without a persistent disk. |
| Monitoring plans and plan history | `monitoring_store.py` supports PostgreSQL for core plan create, read, update, list and history operations when the same flag is true. Otherwise it uses `data/intervention_monitoring.sqlite3`. | The production environment does not set the enabling flag. The SQLite fallback is not durable on the current hosting configuration. |
| Monitoring alert reviews | Implemented in the monitoring store's SQLite database. | Not covered by the PostgreSQL record-store path. |
| Monitoring CSV import batches and receipts | Implemented in the monitoring store's SQLite database. | Supporting workflow records are not yet unified with PostgreSQL plan records. |
| Monitoring evidence metadata and event history | Separate SQLite database at `data/monitoring_evidence/evidence.sqlite3`. | Separate store; not covered by the PostgreSQL enablement path. |
| Monitoring evidence file bytes | Content-addressed files under the configured evidence directory on the service filesystem. | No persistent disk is configured. File bytes can be lost when the service filesystem is replaced. |
| GeoJSON intake uploads | Files and intake manifests are stored under the configured intake directory on the service filesystem. | No persistent disk is configured. Uploads must not be treated as durable. |
| Catalogue and reference data | Read from repository files such as `data/catalogue.json` and intervention/evidence JSON files. | Versioned with code, not user-authored persistent records. |

The PostgreSQL application tables are `uhi.application_records` and `uhi.audit_events`. The health check confirms their presence, not that every workflow uses them.

## Security findings

1. The API source does not currently show authentication middleware or authenticated route dependencies.
2. The service allows inbound traffic from `0.0.0.0/0`.
3. CORS configuration is not an authentication or authorisation control.
4. PostgreSQL application writes are deliberately gated behind `UHI_ENABLE_PERSISTENCE=true`. The code comment states writes should be enabled only after API authentication is configured.
5. Reviewer names and approval notes in decision and monitoring workflows are caller-supplied fields. They do not prove the caller's identity.
6. The current database health endpoint is a connectivity diagnostic, not an access-control test.

Do not set `UHI_ENABLE_PERSISTENCE=true` as a quick fix. First implement and test authentication, authorisation, and the complete PostgreSQL persistence path.

## Recommended target architecture

Use Supabase PostgreSQL as the authoritative store for application records and audit events. Use Supabase Storage or another durable object store for uploaded evidence and source files. Keep immutable, versioned source datasets in controlled object storage or a versioned data repository.

Recommended controls:

- Authenticate users through Supabase Auth or another supported identity provider.
- Validate access tokens in the API. Do not trust client-supplied reviewer names as identity.
- Define roles such as administrator, analyst, reviewer and read-only user.
- Enforce permissions on the server for every write and sensitive read.
- Apply least-privilege database grants. Do not expose the database service credential to the browser.
- Move decision records, monitoring plans, alert reviews, import batches, evidence metadata and audit events into PostgreSQL with explicit migrations and transaction boundaries.
- Store file bytes in durable object storage. Keep checksums, object keys, media types, uploader identity and review status in PostgreSQL.
- Preserve the existing scientific distinction between uploaded, reviewed, verified and approved material.
- Add automated backups and perform a restore test before production use.
- Keep secrets in the hosting provider's secret environment. Never commit them.

A persistent Render disk is a possible interim measure for SQLite, but it does not solve split storage, multi-instance scaling, backups, access control, or database consistency. PostgreSQL plus durable object storage is the preferred target.

## Implementation sequence

### Gate 1: Protect the API

- Select the identity provider and user lifecycle.
- Add token validation and server-side role checks.
- Protect all write routes and sensitive record reads.
- Add tests for unauthenticated, read-only, reviewer and administrator access.
- Ensure the health endpoints disclose no secrets or sensitive configuration.

### Gate 2: Unify relational persistence

- Create versioned SQL migrations for every application table.
- Migrate decision records and hash-chained events.
- Migrate monitoring plans, observations, alert reviews, import batches and receipts.
- Migrate evidence metadata and metadata events.
- Preserve optimistic concurrency, unique constraints, transaction boundaries and audit verification.
- Add migration reconciliation and rollback procedures.

### Gate 3: Move files to durable object storage

- Move monitoring evidence bytes and GeoJSON intake files to object storage.
- Keep object keys and SHA-256 checksums in PostgreSQL.
- Test upload, retrieval, checksum verification, access permissions and deletion/retention rules.
- Do not mark attachments as verified merely because upload succeeded.

### Gate 4: Prove production durability

- Run create/read/update/history tests against a designated test tenant or disposable test records.
- Confirm audit chains verify after updates.
- Confirm import commits and alert reviews survive a service redeploy.
- Confirm attachments remain retrievable and checksum-valid after redeploy.
- Test backup restoration into a separate environment.
- Only then enable PostgreSQL-backed application persistence in production.

## Acceptance criteria

The persistence and security milestone is complete only when all of the following are evidenced:

- Every user-authored application record has one documented authoritative store.
- No production workflow silently falls back to ephemeral local SQLite.
- All write routes require authenticated identities and enforce server-side roles.
- Reviewer and decision-maker identities come from verified authentication context.
- Every write preserves version and audit-history guarantees.
- Related records commit atomically where the workflow requires atomicity.
- File bytes are stored durably and match their recorded checksums.
- A redeploy does not remove application records or attachments.
- Backup restoration succeeds and is documented.
- Automated tests cover permissions, concurrency, persistence, audit verification and recovery.

## Immediate next action

Implement the authentication and authorisation foundation before enabling PostgreSQL writes. Then migrate the remaining SQLite-backed workflows and file storage. Do not use real operational records until the acceptance criteria pass.


## Authentication implementation update (12 December 2026)

A first fail-closed authentication layer has been implemented on branch `feature/supabase-auth-foundation`.

- The API validates bearer tokens through the Supabase Auth user endpoint.
- All mutating `/api/` requests now require a valid Supabase user.
- Write access requires server-managed `app_metadata.uhi_role` set to `admin`, `analyst` or `reviewer`.
- User-editable `user_metadata` is not accepted as a source of roles.
- The frontend now has an invite-only email magic-link sign-in gate and attaches the current access token to API mutations.
- CORS now permits the required mutation methods and Authorization header.
- Automated tests cover missing configuration, missing bearer tokens, rejection of user-editable roles and accepted server-managed roles.

Setup instructions are in [AUTHENTICATION_SETUP.md](AUTHENTICATION_SETUP.md).

This implementation is not yet deployed or production-configured. The first administrator email has not been confirmed, no user has been invited, and no production environment variables have been changed. Fine-grained role permissions by workflow remain outstanding. Do not enable PostgreSQL application writes yet.


### Protected read routes

The middleware also requires a valid Supabase session for reads from decision records, monitoring records, monitoring evidence, monitoring imports and GeoJSON intake manifests. Public project metadata, dataset catalogue, data readiness, evidence register and boundary reads remain available without a session. The frontend attaches the current Supabase access token to API requests so protected reads and writes use the same session.
