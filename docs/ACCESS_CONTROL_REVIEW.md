# Server-side access control review

Review date: 2026-12-26
Branch: `redesign/blue-interface-foundation`
Status: architecture review completed. Enforcement changes require an explicit ownership and role model.

## Executive finding

The decision, equity, scenario and monitoring planning routes do not currently enforce Supabase authentication. An identity verifier already exists, but these routes do not call it.

Decision and monitoring records are stored as shared collections. The SQLite stores and PostgreSQL store do not record an authenticated owner or organisation ID. PostgreSQL reads and writes are keyed by collection and record ID, not by principal or tenant.

A login requirement alone would stop anonymous access but would still let every signed-in account access the same shared records. This would not provide organisation-level authorisation.

## Existing identity model

`_supabase_identity_from_authorization` verifies a bearer token through the configured Supabase Auth `/auth/v1/user` endpoint. It rejects invalid sessions, anonymous accounts, suspended accounts and invalid role metadata.

Accepted `heatadapt_roles` values:
- `artifact_reviewer`
- `artifact_approver`
- `platform_admin`

`_require_platform_admin` additionally checks the platform-admin role and administrator MFA.

The React `AuthContext` verifies the current user through `supabase.auth.getUser()`. It exposes artifact-review roles and platform-admin status. It does not define a planning role or organisation membership.

## Unprotected route inventory

### Decision records
- `POST /api/v1/decisions`
- `GET /api/v1/decisions`
- `GET /api/v1/decisions/{decision_id}`
- `PUT /api/v1/decisions/{decision_id}`
- `GET /api/v1/decisions/{decision_id}/history`

These routes read and write a shared versioned ledger.

### Equity and planning calculations
- `POST /api/v1/equity/metrics/calculate`
- `POST /api/v1/scenarios/rank-sensitivity`
- `POST /api/v1/interventions/feasibility-assess`
- `POST /api/v1/interventions/portfolio-optimise`
- `POST /api/v1/interventions/portfolio-stress-test`

These routes calculate from caller-supplied inputs. Equity and scenario results are subsequently attached to shared decision records.

### Monitoring, imports and evidence
- `POST/GET /api/v1/monitoring-plans`
- `GET/PUT /api/v1/monitoring-plans/{plan_id}`
- `GET /api/v1/monitoring-plans/{plan_id}/history`
- `GET /api/v1/monitoring-plans/{plan_id}/report.pdf`
- `GET /api/v1/monitoring-plans/{plan_id}/report-consistency`
- `GET /api/v1/monitoring-plans/{plan_id}/audit-export`
- `POST /api/v1/monitoring-imports/preview`
- `GET /api/v1/monitoring-imports/{batch_id}`
- `POST /api/v1/monitoring-imports/{batch_id}/cancel`
- `POST /api/v1/monitoring-imports/{batch_id}/commit`
- `GET /api/v1/monitoring-alerts`
- `GET/POST /api/v1/monitoring-alert-reviews`
- `GET /api/v1/monitoring-evidence/integrity`
- `POST/GET /api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/evidence`
- `GET /api/v1/monitoring-evidence/{attachment_id}/content`
- `POST /api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/review`

These routes expose shared plans, import batches, alert reviews, attachments, reports and audit history. Request-body fields such as `reviewer` and `uploaded_by` are user declarations, not verified identities.

## Blocking gaps

1. No planning role exists in the accepted role vocabulary.
2. No authoritative organisation-membership source is connected to these stores.
3. Decision and monitoring records have no `owner_subject` or `organisation_id`.
4. Store methods do not scope list, read, update, history, export, attachment or import operations by principal.
5. The first platform administrator bootstrap is incomplete.
6. The frontend does not forward a bearer token to these planning endpoints. Backend-only enforcement would break current workspace requests.

A blanket platform-admin restriction is not appropriate. Platform administration must stay separate from normal planning work.

## Safe implementation sequence

1. Define the planning role and authoritative organisation-membership lifecycle.
2. Provision and verify the first platform administrator through the existing bootstrap process. Do not mark bootstrap complete before a real account is confirmed.
3. Add owner and organisation identifiers to decision, monitoring, import, alert-review and evidence records. Define a backfill policy for existing records.
4. Add subject- and organisation-scoped store operations. Apply scope to list, read, update, history, reports, exports, attachments and imports.
5. Require verified Supabase identity at the API boundary. Derive the actor from the verified token, never from request-body names.
6. Apply role checks to review and approval actions. Keep planning permissions separate from artifact approval and platform administration.
7. Forward the current Supabase access token from the frontend. Handle expired sessions and 401/403 responses.
8. Test unauthenticated denial, role denial, same-organisation access, cross-organisation denial, ownership reassignment and audit actor attribution.
9. Retain the existing security warning until enforcement, migration and tests are complete.

## Acceptance criteria

- Every sensitive read and write is scoped to an authorised organisation or explicit owner.
- The API derives actor identity from a verified Supabase session.
- Request-body `reviewer` and `uploaded_by` fields cannot impersonate the actor.
- Cross-organisation reads, updates, exports and attachment downloads return no data.
- Audit events record the verified actor subject.
- Role grants come from trusted `app_metadata` or an authoritative server-side membership source, never user-editable metadata.
- Tests cover both allowed and denied paths.

## Current status

No enforcement change was applied in this review. This is deliberate. Authentication without record ownership leaves cross-account access open. A platform-admin-only rule would invent a role policy and block legitimate planning users.

Keep the current decision-workspace warning until the acceptance criteria are met.
