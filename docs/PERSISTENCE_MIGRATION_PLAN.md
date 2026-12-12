# Durable Persistence Migration Plan

Status: design baseline, not an authorization to enable production writes
Branch: `feature/supabase-auth-foundation`
Date: 12 December 2026

## Objective

Move every user-authored UHI record to Supabase PostgreSQL and every uploaded file to durable object storage. Remove silent fallback to local SQLite in deployed environments. Preserve existing versioning, hash-chain verification, optimistic concurrency, workflow constraints and review states.

Production writes remain disabled until the acceptance gates below pass.

## Current storage inventory

| Workflow | Current store | Required target |
| --- | --- | --- |
| Decision records and version events | PostgreSQL when enabled, otherwise SQLite | PostgreSQL transaction |
| Monitoring plans and version events | PostgreSQL when enabled, otherwise SQLite | PostgreSQL transaction |
| Monitoring alert reviews | SQLite | PostgreSQL append-only review events |
| Monitoring CSV import batches and receipts | SQLite | PostgreSQL with atomic batch commit |
| Observation evidence metadata and metadata events | SQLite | PostgreSQL |
| Observation evidence bytes | Local content-addressed files | Private Supabase Storage bucket |
| GeoJSON intake manifests | Local JSON files | PostgreSQL |
| GeoJSON intake bytes | Local content-addressed files | Private Supabase Storage bucket |

Reference catalogues and versioned scientific inputs remain repository-managed. They are not application records.

## Target relational model

Use schema `uhi`. Keep `application_records` as the current-record envelope only where its generic payload model remains suitable. Use dedicated relational tables for workflow-specific supporting records so constraints and relationships are enforced by PostgreSQL.

Required tables:
- `application_records`: collection, record_id, JSONB payload, version, timestamps, unique(collection, record_id).
- `audit_events`: append-only event id, collection, record_id, action, authenticated actor UUID, actor role, event payload, timestamp.
- `monitoring_alert_reviews`: immutable review rows linked to monitoring plan and alert identifiers.
- `monitoring_import_batches`: preview, checksum, expiry, status, reviewer identity, commit/cancel metadata.
- `monitoring_evidence`: attachment metadata, object key, checksum, uploader UUID and timestamps.
- `monitoring_evidence_events`: append-only metadata history and hash-chain fields.
- `geojson_intake_records`: source metadata, object key, checksum, inspection result, pending-review state and uploader UUID.

Use foreign keys where identifiers are stable and available. Use unique constraints for idempotency and content-addressed objects. Use database transactions for coupled record/event writes and import commits.

## Identity and audit requirements

- Resolve the authenticated Supabase user once per request.
- Pass a typed actor context from the API boundary into persistence functions.
- Derive actor UUID, email and role from the validated Supabase Auth response and server-managed `app_metadata`.
- Never accept reviewer, uploader, committed_by or cancelled_by identity from request payloads as authoritative.
- Keep user-entered display names only as descriptive metadata, clearly separate from the authenticated actor.
- Require reviewer/admin roles for review and approval operations. Require analyst/admin roles for analytical record creation and updates. Define the final permission matrix before enabling each route.
- Keep event rows append-only. Prevent application roles from updating or deleting audit rows.

## Object storage requirements

Create a private bucket for UHI operational uploads. Store opaque object keys, not user filenames, as object paths. Persist original filename separately as display metadata.

For every upload:
1. Enforce existing size and media-type limits before storage.
2. Calculate SHA-256 server-side.
3. Upload with a non-overwriting object key.
4. Insert metadata and audit event in PostgreSQL.
5. If metadata insertion fails, delete the newly uploaded object as compensation.
6. On read, enforce authenticated access, retrieve the object and verify its checksum.
7. Keep uploaded, pending review, verified and approved as separate states.

Use short-lived signed URLs only when the frontend needs direct downloads. Do not make the bucket public.

## Migration sequence

### Phase 1: identity and persistence contracts
- Introduce a typed authenticated actor object.
- Thread actor context through decision and monitoring APIs.
- Replace hard-coded `api` audit actors.
- Stop trusting caller-supplied reviewer/uploader identities.
- Add role-specific tests for every sensitive operation.

### Phase 2: relational migrations
- Add versioned SQL migrations for supporting workflow tables.
- Add constraints, indexes, foreign keys and append-only protections.
- Implement PostgreSQL adapters for alert reviews, import batches, evidence metadata and GeoJSON intake manifests.
- Keep transaction boundaries equivalent to existing SQLite behavior.
- Preserve hash-chain verification and optimistic concurrency.
- Add PostgreSQL integration tests using isolated test records.

### Phase 3: object storage
- Create a private storage bucket and least-privilege policies.
- Implement server-side upload, read, checksum verification and compensating cleanup.
- Move evidence and GeoJSON file bytes away from the Render filesystem.
- Test access denial, duplicate content, partial failures and file integrity.

### Phase 4: fail-closed deployment
- Add a deployment-mode setting which refuses to start if any production persistence path is local.
- Remove automatic SQLite fallback in hosted mode.
- Keep SQLite available only for local development and explicitly isolated tests.
- Confirm Render and Vercel origins, auth configuration and role claims.
- Deploy to Preview first.

### Phase 5: durability verification
- Create, read, update and inspect history for decision and monitoring records.
- Verify hash chains after multiple versions.
- Stage and commit a CSV import in one transaction.
- Create and review an alert.
- Upload and retrieve evidence and GeoJSON files.
- Confirm records and files survive a service redeploy.
- Run a backup restore into a separate test environment.
- Enable production persistence only after all tests pass.

## Release gates

No production write enablement until:
- No hosted workflow silently writes to SQLite or local JSON/files.
- Every write uses the authenticated actor identity.
- Role enforcement is tested per route and operation.
- All coupled writes are transactional.
- Audit history is append-only and verifies after updates.
- Uploaded objects are private and checksum-verified.
- Redeploy and restore tests pass.
- The full Python and web CI suites pass.
- A Preview deployment passes end-to-end acceptance tests.

## Known blockers

- Render currently deploys `fix/mypy-and-spatial-compatibility`, not the authentication feature branch.
- The current Render service has no persistent disk.
- `UHI_ENABLE_PERSISTENCE` is not enabled, by design.
- PostgreSQL adapters currently cover only decision records and monitoring plans.
- Supporting monitoring workflows and uploaded files still use SQLite and local filesystem paths.
- PostgreSQL audit actor values are currently hard-coded as `api`.
- The latest full Python CI run is still pending at the time of this plan.

Do not enable `UHI_ENABLE_PERSISTENCE=true` until the release gates pass.
