# Administrator Account Governance Implementation Plan

## Scope

This plan covers the eight remaining administrator account-management requirements on the existing `delivery/analytical-screening-api-ui` branch and PR #21. It does not authorize changes to live user accounts, Supabase project settings, deployment secrets, or production data.

## Current implementation baseline

The repository already has:

- Supabase Auth email/password sign-in with tab-scoped browser sessions.
- API-side access-token verification against Supabase Auth.
- Authorization roles read from trusted `app_metadata.heatadapt_roles`.
- A `platform_admin` gate for administrator endpoints.
- Reviewer and approver role assignment and revocation.
- A first-100 account list API with page and page-size parameters.
- A reviewer-role audit JSONL file with a local hash chain.
- A PostgreSQL connection layer using `DATABASE_URL`, `UHI_ENABLE_PERSISTENCE`, and the restricted `uhi_app` database role.

The following gaps are confirmed from the current branch:

- First platform-admin provisioning is an external manual step with no repository-owned bootstrap workflow.
- No administrator invitation lifecycle endpoints or UI exist.
- No administrator-controlled suspension/reactivation workflow exists.
- No account recovery or platform-admin succession workflow exists.
- Privileged-role MFA is not enforced by the API.
- The API accepts pagination parameters, but the administration UI always requests page 1 and 100 records.
- Reviewer-role audit events are written to local JSONL with a process-local lock, not a transactional database table.
- The frontend derives the administrator menu from user metadata after sign-in; sensitive API requests must remain authoritative and enforce current account state and MFA independently.

## Security and implementation decisions

1. Never allow a browser-supplied role, invitation state, suspension state, MFA state, or actor identity to authorize an operation.
2. Continue deriving identity from a verified Supabase access token and roles from trusted `app_metadata`.
3. Use server-only Supabase administrative credentials for Auth Admin API calls. Never expose a service-role or secret key to Vite, browser storage, source control, or API responses.
4. Make bootstrap a one-time, explicit operator action. Do not silently promote the first account or infer the initial administrator from email address.
5. Store invitation tokens as cryptographic digests. Return a raw invitation token only once to the trusted administrator who creates or resends it. Acceptance must be bound to the authenticated email identity and expire.
6. Record each successful administrator action in the same PostgreSQL transaction as its application-side state change. Use database constraints, row locks, and optimistic version checks where applicable.
7. Treat Supabase Auth changes and local PostgreSQL writes as a distributed operation. Use durable intent/outcome records and reconciliation states rather than claiming cross-service atomicity.
8. Suspension must block new requests through the HeatAdapt API's shared identity verifier after the governed state is updated. Do not claim global Supabase session revocation; other services must enforce the suspension state or their own session controls.
9. Enforce MFA on the server using verified Supabase assurance level and enrolled-factor state. UI checks are supplementary only.
10. Require two distinct active platform administrators to approve succession. Do not add an unaudited application bypass. Emergency identity recovery is an organization-controlled operator procedure; preserve evidence and reconcile Auth metadata with the durable governance record.
11. Never log raw invitation/recovery tokens, passwords, access tokens, refresh tokens, secret keys, or full authentication headers.
12. Fail closed when required database or Supabase administrative configuration is missing.

## Twenty-prompt delivery sequence

| Prompt | Work package | Completion outcome |
|---:|---|---|
| 1 | Inspect current architecture and record this plan | Baseline and security decisions documented |
| 2 | Define durable administrator governance schema | COMPLETE: PostgreSQL migration adds bootstrap state, digest-only invitations, account suspension state, recovery requests, two-person succession requests, and a serialized append-only audit hash chain |
| 3 | Implement transactional governance repository | COMPLETE: PostgreSQL repository now provides invitation lifecycle, account-state transitions, recovery records, succession approvals, paginated audit reads, and same-transaction audit writes with row locks and version checks |
| 4 | Move reviewer-role audit to PostgreSQL | COMPLETE: reviewer-role changes write durable requested/completed events, the admin audit endpoint verifies the PostgreSQL chain, and a one-time importer validates and imports the previous JSONL history idempotently |
| 5 | Add explicit first-platform-admin bootstrap | COMPLETE: trusted operator CLI validates the existing confirmed-email Auth account, checks all Auth pages for an existing platform admin, serializes the one-time database claim, preserves app_metadata, and writes a durable audit event; no automatic promotion or public endpoint |
| 6 | Implement administrator invitation creation and listing | COMPLETE: protected create/list API, strict email and role validation, 72-hour default and 7-day maximum expiry, cryptographically random one-time token disclosure, digest-only PostgreSQL storage, bounded listing and durable audit event |
| 7 | Implement invitation acceptance | COMPLETE: verified confirmed-email binding, digest lookup, expiry checks, row-locked one-time consumption, permitted Auth role assignment and durable audit event |
| 8 | Add invitation expiry, revocation, and resend | COMPLETE: bounded expiry sweeps, scheduler command and protected API, reason-required revocation, token rotation, five-resend cap, one-time token disclosure and transactional audit events |
| 9 | Add account suspension and reinstatement API | COMPLETE: protected suspension/reinstatement endpoints, durable role snapshots, Supabase ban and role removal/restoration, shared API identity enforcement, last-platform-admin protection, and reconciliation guidance |
| 10 | Add recovery request and verification workflow | COMPLETE: administrator-initiated 30-minute token, digest-only storage, registered-email proof, password reset, revocation and durable audit trail |
| 11 | Add administrator succession workflow | COMPLETE: protected proposals, two distinct independent approvals, versioned decisions, role transfer, expiry, cancellation and reconciliation guidance |
| 12 | Enforce privileged-role MFA | COMPLETE: platform-admin APIs require verified factor enrollment and an aal2 session; MFA readiness endpoint added |
| 13 | Complete API account pagination | COMPLETE: bounded directory endpoint, one-record lookahead, navigation metadata and platform-admin role visibility |
| 14 | Complete frontend account pagination | COMPLETE: API-driven page navigation, validated metadata, loading/error states, current-page filtering and responsive controls |
| 15 | Build invitation administration UI | COMPLETE: issue, cursor-list, resend/reissue, reasoned revoke, expiry display and one-time token handling |
| 16 | Build suspension and reinstatement UI | COMPLETE: directory status controls, reason validation, confirmation and version-checked API transitions |
| 17 | Build recovery and succession UI | COMPLETE: protected request listings, token-based recovery, password reset, revocation, succession proposals, independent approvals, decisions, and completion interface |
| 18 | Complete audit workspace | COMPLETE: protected read-only event timeline, filters, actor/target detail, cursor navigation, hash checks, and explicit page-verification scope |
| 19 | Update operational and security documentation | COMPLETE: operator runbook and security notes cover bootstrap, MFA, invitations, suspension, recovery, succession, audit, backups, incident response, retention, failure handling, and known limitations |
| 20 | Integrated feature review and handover | COMPLETE: requirements reconciled, source-level limitations recorded, integrated verification and production activation gates documented; tests/builds remain deferred |

## Operational dependencies

The code work does not itself configure production. Activation will still require an operator to configure protected API secrets and a restricted PostgreSQL connection, apply the reviewed database migration, configure Supabase Auth MFA and email templates/redirects, and provision the initial platform administrator through the documented trusted bootstrap procedure. Before enabling reviewer-role changes on the new audit store, preserve the previous `reviewer_role_audit.jsonl` file from the deployed intake directory and run `PYTHONPATH=src python scripts/import_legacy_reviewer_role_audit.py` after applying the migration. The importer verifies the entire legacy hash chain and is idempotent. Retain the source file until the PostgreSQL history has been independently checked. Supabase Auth updates remain external to PostgreSQL transactions; the API records a durable request event before the Auth call and a completion event after the result.

Invitation expiry runs through `PYTHONPATH=src python scripts/expire_admin_invitations.py --limit 200`; schedule this command at a suitable interval in the deployment environment. The protected `POST /api/v1/admin/invitations/expire-due` endpoint also runs a bounded sweep. Invitation listing and creation perform a bounded sweep first. Resend rotates the token digest, invalidating the previous token, and is limited to five resends per invitation. The replacement token is returned once and is not emailed automatically.\n\nNo live account changes, role grants, invitations, suspensions, recovery actions, or secret updates are performed as part of this implementation plan.


## Administrator account suspension and reinstatement

The protected account-state endpoints are:

- `GET /api/v1/admin/accounts/{user_id}/state` returns the current status and optimistic version.
- `POST /api/v1/admin/accounts/{user_id}/suspend` requires a reason and the current `expected_version`.
- `POST /api/v1/admin/accounts/{user_id}/reinstate` requires a reason and the current `expected_version`.

Suspension removes the account's `heatadapt_roles` from Supabase `app_metadata`, sets `heatadapt_account_suspended=true`, and applies a long-duration Supabase Auth ban. The previous role list is stored in PostgreSQL and restored only through the reinstatement workflow. Other application metadata is preserved. Self-suspension is blocked. Suspension of a platform administrator is blocked when the target is the last active platform administrator.

The shared Supabase identity verifier checks the durable account state for privileged accounts and accounts carrying the suspension marker. Suspended accounts are denied by authenticated API routes even when they present an access token issued before suspension. Reinstatement removes the marker, lifts the Auth ban, restores the saved roles, and requires the user to refresh or sign in again to receive updated claims.

Supabase access tokens are stateless JWTs. A ban does not retroactively invalidate an access token already issued, and the Auth Admin user-update endpoint does not provide a user-ID-only operation to revoke every existing session. Refresh-token/session revocation therefore is not claimed here. The application-level state check denies requests through the shared API identity verifier immediately; an outstanding JWT can still be accepted by other Supabase services until expiry unless those services independently enforce the account state. See the [Supabase user management guidance](https://supabase.com/docs/guides/auth/managing-user-data) and [session guidance](https://supabase.com/docs/guides/auth/sessions).

The Auth update and PostgreSQL transition are separate systems. If Supabase succeeds but PostgreSQL fails to commit, the account is left in a fail-closed or partially updated state and requires operator reconciliation before retrying. The migration must be applied before enabling these endpoints. No live account changes or migration execution are part of this implementation.


## Administrator account recovery

The recovery workflow is administrator-assisted and does not depend on an unauthenticated account lookup:

- `POST /api/v1/admin/recovery-requests` is platform-admin protected. It requires the target Auth user UUID and a reason. The target must exist, have an allowed administrator role, and have a confirmed email. Suspended accounts are not eligible until reinstated.
- The API creates a cryptographically random token with a 30-minute expiry. PostgreSQL stores only its SHA-256 digest. The raw token is returned once to the initiating platform administrator for delivery to the account's previously confirmed email through a verified out-of-band channel. The API does not claim email delivery.
- `POST /api/v1/admin/recovery-requests/verify` accepts the token and registered email. The database locks the request, checks expiry and state, and moves it from pending to verified. Reuse is rejected.
- `POST /api/v1/admin/recovery-requests/complete` accepts the verified token, registered email and a replacement password of at least 12 characters. Supabase Auth receives the password update. The database marks the request completed and records the audit event in the same local transaction.
- `POST /api/v1/admin/recovery-requests/{recovery_id}/revoke` allows a platform administrator to revoke a pending or verified request with a reason and expected version.

The token is single-use because verification changes its durable state and completion accepts only the verified state. Expired requests are marked expired when used. A password change does not guarantee revocation of existing Supabase sessions; the user must sign in again, and session invalidation must be handled separately. Supabase Auth and PostgreSQL are separate systems. If the Auth password update succeeds but the database commit fails, the request requires operator reconciliation before another completion attempt.

No email provider, recovery token delivery, account password change, live database migration, or production account operation was performed during implementation. The governance migration must be applied before using these endpoints.


## Administrator succession and platform-admin transfer

The administrator succession API uses a proposal and two independent approvals before any role transfer:

- `POST /api/v1/admin/succession-requests` proposes an outgoing and incoming account. Both accounts are read from Supabase Auth. The outgoing account must currently hold `platform_admin`; the incoming account must exist, have a confirmed email, not already hold `platform_admin`, and neither account may be suspended. The proposal expires after a configurable 1–168 hours, default 72.
- `GET /api/v1/admin/succession-requests/{succession_id}` reads the versioned proposal.
- `POST /api/v1/admin/succession-requests/{succession_id}/approve` records one approval from a platform administrator who is not the requester, outgoing principal or incoming principal. The second approval must come from a different platform administrator. Row locking and expected-version checks prevent duplicate or stale approvals.
- `POST /api/v1/admin/succession-requests/{succession_id}/complete` transfers authority only after two approvals. Only the outgoing administrator or the original requester may execute. The incoming account receives `platform_admin` first, then the outgoing account loses the role, avoiding a planned zero-administrator interval. Existing metadata and other roles are preserved.
- `POST /api/v1/admin/succession-requests/{succession_id}/reject`, `/cancel` and `/expire` provide reasoned, version-checked terminal transitions. Approval and completion reject expired requests even if the explicit expiry endpoint has not yet been called.

Every proposal, approval, rejection, cancellation, expiry and completion writes to the append-only administrator audit chain. A single pending or approved succession request per outgoing administrator is enforced by a partial unique index.

### Emergency and reconciliation procedure

This implementation deliberately does not provide an unaudited break-glass API bypass. If both approvers or the outgoing administrator are unavailable, an authorized infrastructure operator must follow the organization's independently controlled emergency identity procedure, preserve evidence of the approval and operator actions, restore a working platform-admin account, and reconcile Supabase Auth metadata against the PostgreSQL succession record before normal operations resume. Do not manually edit roles and then mark a succession request completed.

Supabase Auth updates and PostgreSQL commits are not one distributed transaction. The transfer grants the incoming role before removing the outgoing role. If the first Auth update succeeds but the second fails, both accounts may temporarily hold platform-admin. If both Auth updates succeed but the database commit fails, the Auth transfer may be complete while the request remains approved. In either case, stop retries, inspect both Auth records and the succession row, reconcile the role state under an independently approved change, and record the reconciliation in the durable audit chain.

No live succession request, role transfer, SQL migration, deployment, test or build was executed during this implementation.


## Privileged platform-administrator MFA enforcement

All API operations protected by `_require_platform_admin` now require a current Supabase Auth session at assurance level `aal2` and at least one verified MFA factor.

Enforcement details:

- The API first sends the bearer token to Supabase Auth `/user`. Supabase validates the token and session before the API reads its JWT claims.
- The API reads the `aal` claim from the exact Auth-validated token. Missing claims default to `aal1`; only `aal2` satisfies the policy.
- The API calls Supabase `/rest/v1/auth/factors` using the user's bearer token and the public project key. Only factors with status `verified` and factor type `totp` or `phone` count.
- Both checks must pass. Missing, malformed or unverifiable factor data fails closed. Supabase service outages return a service-unavailable response rather than allowing the privileged operation.
- The shared `_require_platform_admin` guard applies this rule across protected platform-administrator endpoints, including invitations, recovery, succession, account suspension and reinstatement, and bootstrap-related administrative routes.
- `GET /api/v1/admin/mfa/status` reports current assurance level, verified factor presence and factor types. It requires a valid platform-admin identity but deliberately does not require AAL2, allowing the client to guide an administrator through MFA setup.
- An administrator who receives `403` with code `admin_mfa_required` must enroll and verify a factor, then refresh the Supabase session to obtain an AAL2 token.

This change enforces MFA for platform-administrator API actions. It does not implement the client enrollment/challenge screens, force MFA at Supabase project level, or modify existing Auth users. The API relies on Supabase's Auth-validated JWT assurance claim and the documented Auth factors REST endpoint. The current Supabase MFA guide documents `aal1`/`aal2`, verified factor status, and server-side API enforcement.

No live MFA enrollment, account update, project setting change, migration, test, build or deployment was performed.


## Administrator account directory pagination

The API now exposes `GET /api/v1/admin/accounts` as the canonical administrator directory. The existing `GET /api/v1/admin/reviewer-accounts` route remains as a backward-compatible alias.

Pagination contract:

- `page` defaults to 1 and is bounded from 1 through 10,000.
- `per_page` defaults to 50 and is bounded from 1 through 100.
- The response includes `accounts`, `page`, `per_page`, `returned`, `has_more`, `next_page` and `previous_page`.
- A nested `pagination` object contains the same navigation metadata. Top-level fields preserve compatibility with the prior reviewer-account response.
- The API performs a one-record lookahead only when the current page is full. It does not fetch every user to calculate a total.
- The directory includes all recognized application roles, including `platform_admin`, `artifact_reviewer` and `artifact_approver`. Roles are read only from Supabase `app_metadata`.
- Account rows include identity, email confirmation, creation and last sign-in timestamps, active ban status and the platform-admin indicator.
- Unknown role metadata fails closed with a gateway error rather than silently hiding an unexpected privileged role.
- Both routes require a verified platform-admin identity and the privileged MFA guard.

A total account count is intentionally not returned because the Supabase Auth list response does not provide a trusted total in this integration. The frontend must use `has_more` and the next/previous page fields instead of inferring a total.

No Supabase user records were modified. No tests, builds, migrations or deployments were run.


## Frontend administrator directory pagination

The reviewer access administration screen now consumes the canonical `GET /api/v1/admin/accounts` endpoint with a page size of 50.

- The component validates pagination metadata before updating the displayed directory.
- Previous and Next controls use the server-provided `previous_page` and `next_page` values. Next is disabled when `has_more` is false.
- The screen displays the current page and number of accounts returned. It does not invent a total account count.
- Existing role selections are initialized from each account's complete role list, including `platform_admin`, so reviewer-role edits do not silently discard other known roles.
- Search is explicitly scoped to the currently loaded page. Moving between pages preserves the search term, and the UI explains the scope to avoid implying a global search.
- Existing refresh, loading, error, save and audit-integrity feedback are retained.
- Pagination controls adapt to narrow screens.

No browser session, administrator account, role assignment, test, build or deployment was changed or executed during this work.


## Invitation administration interface

The administration navigation now includes a dedicated Invitations workspace.

- Create invitations for a validated email address with one or both permitted roles: `artifact_reviewer` and `artifact_approver`.
- Configure initial validity from 24 hours through seven days, within the API's 168-hour maximum.
- List invitation metadata using the API's bounded 50-record timestamp cursor. Previous and Next navigation follows the server-provided cursor.
- Display pending, accepted, expired and revoked states, assigned roles, creation and expiry timestamps, resend count, acceptance metadata and revocation reason.
- Replace a pending invitation token or reissue an expired invitation. The UI observes the backend resend limit of five rotations.
- Revoke only pending invitations and require a reason of at least 10 characters.
- Show create and replacement tokens in a temporary one-time disclosure panel with a copy action. The token is not included in list state, persisted to browser storage or written into the audit display. Dismissing the panel clears the visible token.
- Keep authenticated bearer headers on every protected request. Surface session expiry, authorization and privileged MFA errors with actionable messages.
- The invitation list automatically invokes the backend's due-expiry sweep when loaded.

The UI does not send email. Administrators must deliver the one-time token through an approved channel. No live invitations were created, resent or revoked during implementation. No tests, builds, migrations or deployments were run.


## Account suspension and reinstatement interface

The reviewer access administration directory now exposes account-state controls on each account card.

- The directory status label reflects the account's current Supabase restriction state.
- Administrators enter a reason of at least 10 characters before either action is enabled.
- A browser confirmation is required before the state transition request is sent.
- Before mutation, the UI retrieves the durable account-state record and its current version.
- The suspend and reinstate requests include the server-provided \`expected_version\`. Stale versions and conflicting states are surfaced as errors rather than retried silently.
- Suspension and reinstatement use the existing privileged administrator API. The backend remains responsible for preventing self-suspension and suspension of the last active platform administrator.
- Successful changes display the backend message and reload the account directory so role and status values refresh.
- Controls show an in-progress state and disable duplicate actions for the selected account.
- Responsive account-card styling is retained.

The interface does not directly modify Supabase Auth metadata. No live account was suspended or reinstated during implementation. No tests, builds, migrations or deployments were run.


## Recovery and administrator succession interfaces

The Administration navigation includes a Recovery & succession workspace.

- The protected recovery directory is available from `GET /api/v1/admin/recovery-requests?limit=100`. The endpoint returns bounded request metadata only. Raw tokens and token digests are never returned.
- Platform administrators initiate recovery using the target Auth UUID and a reason. The one-time token is disclosed only in the creation response and the browser panel. Deliver it only to the target's previously confirmed email through a verified out-of-band channel.
- The public recovery section verifies the token and registered email, then allows the account holder to set a replacement password of at least 12 characters. The token expires after 30 minutes. A successful password update requires a new sign-in; existing session revocation is not guaranteed.
- Outstanding pending or verified recovery requests can be revoked with a reason and optimistic version. Completed, expired or revoked requests are read-only.
- The protected succession directory is available from `GET /api/v1/admin/succession-requests?limit=100`. It returns the latest 100 proposals with version, expiry, requester, principals and approval identities.
- The workspace supports proposal creation, independent approval, rejection, cancellation and completion. The API remains authoritative for distinct approvers, excluded principals, expiry, current version, role eligibility and the outgoing administrator/requester completion rule.
- The interface does not offer a direct role-edit shortcut. Completion always calls the two-approval succession endpoint.
- List endpoints require platform-admin MFA. Recovery token verification and completion are intentionally unauthenticated and require the token plus registered email.
- The interface does not send email. No live recovery token was issued, no password was changed, and no succession proposal or role transfer was performed.

Prompt 17 is complete: recovery and succession request listings and administration workflows are available in the frontend. No tests, builds, migrations or deployments were run.


## Administrator audit workspace

- The protected `GET /api/v1/admin/audit-events` endpoint accepts a page size from 1 to 500 and an optional descending cursor (`before_event_id`). It requires a platform administrator session with privileged MFA.
- The UI displays event time, actor, action, target, outcome and chain position. Search and outcome/action filters apply to the currently loaded page only.
- The event detail panel exposes the stored event hash, calculated event hash, previous hash, request ID, reason and structured event details.
- The page integrity indicator reflects the server's checks: each returned event's stored hash is compared with its calculated hash, and adjacent events within the returned page are checked for chain continuity. The latest event is compared with the recorded chain head when the page includes the head.
- The UI explicitly states the verification scope. A page starting after the first event does not prove integrity of omitted earlier pages. Do not interpret a verified page as a full-chain audit.
- Pagination uses the API cursor. Older events load through `next_before_event_id`; newer events return to the prior cursor.
- The workspace is read-only. It does not edit, delete, export or re-sign audit records.
- No live audit records were modified. No tests, builds, migrations or deployments were run.

Prompt 18 is complete: durable administrator audit records are exposed through a protected, hash-verifying endpoint and a read-only searchable workspace.


## Prompt 19: operational and security documentation

Completed documentation:
- `docs/ADMIN_GOVERNANCE_OPERATIONS.md`: operator preconditions, one-time bootstrap, MFA, invitation delivery and expiry, suspension/reinstatement, recovery, succession, audit investigation, backup/restore, failure responses, deployment controls, and sign-off.
- `docs/ADMIN_GOVERNANCE_SECURITY.md`: assets and trust boundaries, implemented controls, token handling, role/MFA enforcement, audit integrity limits, distributed-operation risks, privacy/retention responsibilities, residual threats, and activation checklist.

The documents distinguish code-enforced controls from external configuration and organizational responsibilities. They explicitly state that Supabase Auth and PostgreSQL changes are not atomic, email delivery is manual, session invalidation is not guaranteed across all services, and the audit hash chain is not an external immutable archive. No migration, live account operation, credential change, test, build, or deployment was performed.


## Prompt 20: integrated review and handover

The integrated handover is recorded in `docs/ADMIN_GOVERNANCE_HANDOVER.md`.

The source-level review reconciles the eight governance requirements and documents:
- Implemented components and their repository locations.
- Confirmed controls and residual risks.
- Supabase Auth/PostgreSQL partial-failure boundaries.
- MFA, token delivery, session-revocation and audit-chain limitations.
- The absence of dedicated governance test modules in the inspected test tree.
- Required automated and controlled integration verification.
- Production activation prerequisites and operator sign-off.
- PR #21's combined scope and the need to review the complete diff before merge.

The plan's original security decisions were corrected to avoid claiming global session revocation or an application-level break-glass bypass. Prompts 17 and 18 are now explicitly marked complete in the delivery table.

No tests, builds, migrations, live account changes, credential updates, deployments, PR merges or closures were performed. The 20-prompt implementation/documentation sequence is complete; integrated validation and production activation remain separate authorized phases.
