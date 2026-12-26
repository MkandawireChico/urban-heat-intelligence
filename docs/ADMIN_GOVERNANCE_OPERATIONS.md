# Administrator Governance Operations Runbook

Status: implementation documentation for the current branch. Production activation is not implied.

## 1. Scope and operating principles

This runbook covers platform administrator bootstrap, privileged access, administrator invitations, account suspension and reinstatement, account recovery, administrator succession, and audit review.

Use the API and its governed workflows for routine changes. Do not edit Supabase `app_metadata` or governance tables manually to bypass application controls. Do not share service credentials, access tokens, refresh tokens, passwords, invitation tokens, or recovery tokens in tickets, chat, email threads, or logs.

The governance database is PostgreSQL schema `uhi`. Supabase Auth remains the identity and credential authority. The FastAPI service verifies the Supabase identity and enforces roles and MFA. The web interface is an operator console, not an authorization boundary.

## 2. Preconditions for activation

Before enabling the governance workflows in an environment:

1. Confirm the intended Supabase project and API environment. The repository setup guide identifies the UHI project reference; verify the target in the Supabase dashboard rather than relying on copied values.
2. Review `migrations/20261221_001_admin_account_governance.sql` and apply it through the approved migration process.
3. Confirm the restricted database role `uhi_app` exists and has only the grants required by the migration.
4. Configure `DATABASE_URL` for the restricted role and `UHI_ENABLE_PERSISTENCE=true` in the protected API runtime.
5. Configure `HEATADAPT_SUPABASE_URL`, `HEATADAPT_SUPABASE_PUBLISHABLE_KEY`, and the server-only `HEATADAPT_SUPABASE_SERVICE_ROLE_KEY` where administrator Auth mutations require it.
6. Enable and configure the selected Supabase Auth providers and MFA policy. Confirm the API can validate users and retrieve verified factor state.
7. Configure durable backups, restricted backup access, retention, and a tested restore procedure for the PostgreSQL database.
8. Confirm API and database clocks use synchronized time. Expiry and audit timestamps depend on correct time.
9. Record an approved change reference and named operational owner.

Never put a service-role key or database connection string in a `VITE_*` variable, browser storage, a source file, or a repository secret intended for frontend builds.

## 3. First platform administrator bootstrap

Bootstrap is a trusted, one-time operator action. There is no public bootstrap endpoint and no automatic promotion based on email address.

Authoritative procedure: `docs/PLATFORM_ADMIN_BOOTSTRAP.md`.

From the repository root, the documented command is:

```bash
PYTHONPATH=src python scripts/bootstrap_platform_admin.py \
  --user-id "<SUPABASE_AUTH_USER_UUID>" \
  --confirm-user-id "<SUPABASE_AUTH_USER_UUID>" \
  --operator-reference "<APPROVED_CHANGE_REFERENCE>"
```

Before execution, independently verify the target UUID, confirmed email, project, operator approval, database migration, persistence setting, and absence of an existing platform administrator. Use a trusted operator shell with protected credentials. Never execute the command from an untrusted workstation or paste credentials into a command transcript.

The command serializes against the one-time database marker and checks the Auth user directory. If the Auth role update succeeds but the PostgreSQL transaction fails, stop. Do not rerun against another account. Reconcile the Auth metadata and bootstrap marker with an approved operator and preserve the error output as evidence.

After success, verify the intended account through the normal sign-in flow, confirm the platform-admin role and MFA readiness, and retain the operator reference. Rotate or remove temporary operator credentials according to the organization's secret-management process.

## 4. Privileged administrator access and MFA

Every endpoint guarded by `_require_platform_admin` requires a verified platform-admin identity, a current `aal2` session, and at least one verified supported MFA factor. The API enforces this independently of frontend route visibility.

If an administrator receives `403 admin_mfa_required`:

1. Stop the privileged action.
2. Enroll and verify an approved MFA factor using the configured Supabase Auth flow.
3. Refresh the authentication session to obtain an AAL2 token.
4. Check the MFA status endpoint and retry only after the API reports readiness.

Do not weaken the server guard to unblock an operator. The MFA status endpoint is designed to guide setup and does not authorize privileged mutations.

## 5. Invitation operations

Invitations are limited to the reviewer and approver roles permitted by the schema. They do not grant `platform_admin`.

- Create an invitation only after confirming the recipient and requested role with the role owner.
- The default expiry is 72 hours; the maximum is 7 days.
- The API returns the raw random token once to the authenticated administrator. PostgreSQL stores only its SHA-256 digest.
- Deliver the token to the intended recipient through an approved, verified channel. The application does not send invitation email automatically.
- The recipient must sign in with a confirmed Supabase email matching the invitation email and accept before expiry.
- Resending rotates the token digest, invalidating the previous token. A maximum of five resends is enforced.
- Revoke an invitation with a meaningful reason when access is no longer required.
- Expiry sweeps are bounded. Schedule `PYTHONPATH=src python scripts/expire_admin_invitations.py --limit 200` in the deployment environment, or use the protected expiry endpoint. Confirm the deployment scheduler and service account before enabling a schedule.

Never put raw tokens in audit details, application logs, screenshots, or support tickets. If a token is exposed, revoke or resend the invitation and treat the exposed token as compromised.

## 6. Suspension and reinstatement

Use the administrator account directory and its account-state actions. Read the current account state immediately before acting.

- Suspension requires a reason of at least 10 characters and the current `expected_version`.
- Self-suspension is blocked.
- The final active platform administrator cannot be suspended.
- The workflow stores the prior HeatAdapt roles, removes them from Supabase Auth metadata, sets the suspension marker, and applies an Auth ban.
- Reinstatement requires a reason and current version. The workflow removes the marker and ban and restores the saved roles.
- The user should sign in again to refresh role claims.

The shared API identity verifier checks governed suspension state, so an old access token is denied by protected API routes. Supabase JWTs are stateless. This application check does not promise immediate invalidation at every other Supabase service or third-party relying party. Treat external services separately and verify their authorization controls.

Supabase Auth updates and PostgreSQL commits are not one distributed transaction. If one succeeds and the other fails, stop repeated attempts. Compare the Auth user metadata, ban state, and governance row. Reconcile through an approved change and record the outcome.

## 7. Administrator account recovery

Recovery is administrator-assisted. The target must be an existing eligible administrator with a confirmed email. Suspended accounts must be reinstated before recovery.

1. A platform administrator initiates a request for the target Auth UUID and records a reason.
2. The API creates a cryptographically random token with a 30-minute expiry. Only its digest is stored.
3. The raw token is shown once to the initiating administrator. Deliver it only to the target's previously confirmed email through a verified out-of-band channel.
4. The target supplies the token and registered email to the verification flow.
5. After successful verification, the target completes recovery with the token, registered email, and a replacement password of at least 12 characters.
6. Revoke a pending or verified request if delivery is uncertain or compromise is suspected.

Do not send a recovery token to a newly supplied or unverified address. Do not ask the user to disclose their existing password. Password update and local PostgreSQL completion are separate operations. If the Auth update succeeds but the database completion fails, stop and reconcile before retrying. Do not promise that all existing sessions have been invalidated; require a fresh sign-in and separately review session controls.

## 8. Administrator succession

Succession transfers the `platform_admin` role from an outgoing account to an incoming account.

- Verify the business reason and both account UUIDs.
- The outgoing account must hold `platform_admin`; the incoming account must exist, have a confirmed email, not already hold the role, and neither account may be suspended.
- The proposal expiry is configurable from 1 to 168 hours, with a 72-hour default.
- Two distinct active platform administrators must approve. The requester, outgoing principal, and incoming principal are not eligible approvers.
- Approvals use expected-version checks. Re-read the request after a conflict.
- Only the outgoing administrator or original requester may complete the approved request.
- The workflow grants the incoming role before removing the outgoing role to avoid a planned zero-admin interval.
- Reject, cancel, or expire stale proposals with a reason where required.

If the first Auth update succeeds and the second fails, both accounts might temporarily hold the role. If both Auth updates succeed and the database commit fails, Auth state might be ahead of the request record. Stop retries, inspect both Auth records and the succession row, and coordinate an approved reconciliation. Do not manually change roles and then mark the request complete.

There is no hidden or unaudited break-glass API. If normal approvals are unavailable, follow the organization's independently controlled emergency identity procedure, preserve evidence, and reconcile the governance record and Auth state afterward.

## 9. Audit workspace and incident investigation

Use `/admin/audit` for read-only review. The API endpoint requires platform-admin authorization and MFA.

The PostgreSQL audit stream is append-only through database triggers and uses a serialized SHA-256 hash chain. The API returns verification information for the requested page and its relationship to the stored chain head. A page-level verification result is not a complete independent proof of every historical event, nor is a hash chain a digital signature or external immutable archive.

For an incident:

1. Record the incident reference, discovery time, affected account UUIDs, and reporting operator.
2. Preserve the relevant audit event UUIDs, chain positions, timestamps, request IDs, actor/target identifiers, and verification output.
3. Capture the relevant Auth account state, role metadata, ban state, and MFA status through approved read-only administrative access.
4. Preserve API logs and deployment metadata under the organization's evidence-handling rules. Redact bearer tokens, secrets, passwords, and raw one-time tokens.
5. Restrict or suspend a compromised account using the approved workflow, ensuring a second active administrator remains.
6. Rotate exposed credentials through the identity provider and hosting secret manager. Do not rotate credentials by editing repository files.
7. Determine whether a partial Auth/database operation occurred. Reconcile the two systems with an approved change and append a reasoned audit event where supported.
8. Preserve backups and evidence before any repair. Record who approved, performed, and verified the repair.

## 10. Backup, restore, and retention

The governance migration defines relational state and audit tables. The migration does not configure backups, point-in-time recovery, retention, or restore testing.

The database owner must define:
- Backup frequency and recovery-point objective.
- Recovery-time objective.
- Encryption and access controls for backups.
- Retention period and legal/privacy requirements.
- Restore testing frequency and named approvers.
- Evidence required to prove audit-chain continuity after restore.

A restore must be performed into an isolated target first. Verify row counts, governance states, sequence/chain-head consistency, and audit verification before any production cutover. A database restore does not restore Supabase Auth user metadata or sessions. Reconcile restored governance rows against current Auth state before reopening privileged operations.

Do not delete audit records to satisfy a retention request. The current database trigger rejects updates and deletes. Any legally required retention or erasure process needs an approved design that preserves evidential integrity and applicable privacy obligations.

## 11. Common failure responses

| Response | Meaning and operator action |
| --- | --- |
| 401 | Authentication is missing or invalid. Re-authenticate; do not copy tokens into support messages. |
| 403 | Role, account state, or MFA requirement failed. Check the reason and MFA readiness. |
| 404 | Target or one-time token was not found. Reconfirm identifiers without exposing secrets. |
| 409 | State/version conflict, expiry, or ineligible transition. Refresh current state and obtain fresh approval if needed. |
| 422 | Request validation failed. Correct the supplied fields; do not weaken validation. |
| 503 | Governance storage or required upstream service is unavailable. Stop privileged changes and escalate to the service/database owner. |

Do not repeatedly retry non-idempotent operations after a timeout. First inspect the durable request and audit state.

## 12. Change, deployment, and rollback controls

Before deployment:
- Review the SQL migration and application diff.
- Confirm database grants and service credentials with least privilege.
- Back up the target database and confirm restore readiness.
- Verify Supabase Auth MFA, email confirmation, and redirect configuration.
- Confirm the trusted bootstrap operator and change approval.
- Ensure logs redact credentials and one-time tokens.
- Confirm the invitation-expiry scheduler is configured only once.
- Agree an operator for distributed-operation reconciliation.

After deployment, use a designated test account and controlled test records to verify sign-in, MFA, invitation lifecycle, suspension/reinstatement, recovery, succession, audit reads, and database outage handling. Do not test against real administrator accounts without explicit approval.

Rollback must not delete governance history or reverse an Auth role change blindly. Disable access to the affected feature or roll back application code only after assessing schema compatibility. Preserve the migration and data. Reconcile any in-flight Auth/database operations before restoring normal access.

## 13. Known limitations and items requiring operational confirmation

- Email delivery for invitations and recovery is manual; no delivery provider is configured by these workflows.
- The code does not guarantee global Supabase session revocation after suspension or password recovery.
- Supabase Auth and PostgreSQL are not one distributed transaction. Partial-success reconciliation is required.
- Audit page verification is scoped to the returned page and chain metadata. It is not an external signature or immutable archive.
- Backup schedules, restore objectives, retention periods, incident contacts, and emergency identity procedures must be defined by the operating organization.
- MFA enrollment/challenge configuration and project-level enforcement require Supabase configuration outside this code change.
- The migration has not been applied as part of this documentation task.
- No production account operation, invitation, recovery, succession, credential rotation, test, build, or deployment is claimed.

## 14. Operational sign-off

Before production use, the service owner, database owner, identity administrator, and security/incident owner should review this runbook, assign named responsibilities, confirm environment-specific values, and record approval. A documentation review does not constitute a security certification or production-readiness approval.
