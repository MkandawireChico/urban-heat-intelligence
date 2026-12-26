# Administrator Governance Security Notes

Status: implementation-level security review. This document is not a penetration-test report, compliance attestation, or production certification.

## 1. Assets and security objectives

The governance workflows protect:
- Supabase Auth identities, credentials, sessions, and trusted `app_metadata` roles.
- Platform administrator privileges and reviewer/approver assignments.
- Invitation and recovery tokens.
- Suspension and succession state.
- Audit events and their integrity chain.
- Database credentials, Supabase administrative credentials, and deployment configuration.

Security objectives are least privilege, verified identity, server-side authorization, privileged MFA, single-use token handling, reasoned and versioned state transitions, durable audit records, and controlled recovery from partial failures.

## 2. Architecture and trust boundaries

### Identity boundary

Supabase Auth validates access tokens and owns user credentials, confirmed-email state, MFA factors, and session issuance. The API verifies the bearer token with Supabase and derives the subject and trusted roles from the validated identity and `app_metadata`. Browser-provided role or account-state fields are not authoritative.

### Application boundary

FastAPI applies endpoint authorization. Platform-administrator endpoints pass through `_require_platform_admin`, which checks the platform role and privileged MFA requirements. The frontend route and navigation controls improve usability but do not grant access.

### Persistence boundary

PostgreSQL schema `uhi` stores invitation, account-state, recovery, succession, bootstrap, and administrator audit records. The API connects through the restricted `uhi_app` database role when persistence is enabled. The governance migration grants the API role insert/read/update rights for workflow state while preventing direct update/delete/truncate of audit events and chain-head mutation.

### Administrative secret boundary

The Supabase service-role credential is a server-side administrative secret. It must remain in the protected API/operator environment. The browser publishable key is not a substitute. Database connection credentials must also remain server-side and use the restricted database role.

### External system boundary

Supabase Auth changes and PostgreSQL transactions do not share an atomic commit. Every workflow that changes both systems has a partial-success risk. Operators must stop retries and reconcile the Auth record and governance row before resuming.

## 3. Implemented controls

| Threat | Control in current implementation | Residual concern |
| --- | --- | --- |
| Forged browser role | API validates Supabase identity and reads trusted app metadata | Other services must enforce equivalent authorization |
| Stolen administrator password | Platform-admin API requires AAL2 and verified MFA factor | MFA provider and project settings require operational configuration |
| Unauthorized first-admin promotion | Explicit one-time trusted operator bootstrap; no public bootstrap endpoint | Operator credentials and target approval require strong process controls |
| Invitation token theft | Cryptographically random token; digest-only storage; one-time acceptance; expiry; resend rotates token | Manual delivery channel and recipient verification are operational responsibilities |
| Recovery token theft | Digest-only token storage; 30-minute expiry; email binding; verification state; single-use completion | Delivery is manual; session revocation is not guaranteed |
| Stale concurrent updates | Row locks and expected-version checks | Operators must refresh state after conflicts |
| Last-admin lockout | Self-suspension and last active platform-admin protections; succession requires two independent approvals | Emergency identity process must exist outside the app |
| Audit tampering by API role | Append-only trigger and restricted database grants | Database owner/superuser and infrastructure compromise remain in threat scope |
| Token/secret leakage | Design requires raw credentials and one-time tokens to stay out of logs and audit details | Logging configuration and operational review must verify redaction |

## 4. Bootstrap security

The bootstrap command is an operator-only action. It validates an existing Auth account, confirmed email, absence of an existing platform administrator, and the one-time database marker. The command preserves existing app metadata and writes an audit event.

The operator must independently verify the target identity and approval. The command must not be exposed as an HTTP endpoint or invoked by application startup. If the Auth role update succeeds and the database commit fails, do not repeat the command blindly. Reconcile the Auth role and marker with evidence and an approved change.

## 5. Role and MFA enforcement

Platform-admin authorization is enforced in the API, not in React. The API checks the Supabase-validated assurance claim and verifies an enrolled factor. A missing or malformed MFA response fails closed. A service outage must not fall back to role-only access.

The current privileged MFA guard does not itself configure Supabase project-wide MFA policy or build a complete user enrollment experience. The identity administrator must confirm the supported factors, enrollment policy, recovery controls, and assurance behavior in the target Supabase project.

## 6. Token and credential handling

- Invitation and recovery tokens are generated from cryptographically secure randomness.
- PostgreSQL stores SHA-256 digests, not raw token values.
- Raw tokens are disclosed once to the initiating administrator for approved delivery.
- Resending an invitation replaces its digest and invalidates the previous token.
- Recovery tokens expire after 30 minutes.
- Never log tokens, passwords, access/refresh tokens, full Authorization headers, service-role keys, or database URLs.
- Never put service-role credentials in frontend variables or client bundles.
- If a token is exposed, revoke or rotate the relevant workflow token and document the incident.

## 7. Audit integrity and limits

The PostgreSQL administrator audit stream uses a serialized chain head, event positions, previous-event hashes, and SHA-256 event hashes. Database triggers reject update and delete operations on audit events. The restricted API role does not receive update/delete/truncate rights on the audit stream or direct update/delete rights on the chain head.

The audit workspace is read-only and reports the verification scope for returned events. Page verification does not establish independent proof of the entire chain. A database owner, superuser, compromised migration credential, or attacker controlling the database infrastructure remains outside the protection offered by application-role grants and row triggers. The hash chain is not a digital signature, WORM archive, or independently timestamped external evidence store.

For higher assurance, export audit checkpoints to independently administered immutable storage and define a separate review/retention process. This requires an approved operational design and is not claimed as implemented.

## 8. Distributed-operation risks

The following sequences require reconciliation if interrupted:
- Bootstrap: Supabase role update and PostgreSQL one-time marker/audit commit.
- Suspension/reinstatement: Supabase ban and metadata update versus PostgreSQL account-state transition.
- Recovery: Supabase password update versus PostgreSQL completion transition.
- Succession: incoming role grant, outgoing role removal, and PostgreSQL request completion.

After timeout or partial failure:
1. Stop automatic or manual retries.
2. Capture the request ID, audit events, and workflow row.
3. Read current Auth state through an authorized administrative process.
4. Compare Auth metadata/ban/password-operation outcome with the governance row.
5. Obtain approval for a corrective action.
6. Perform reconciliation and record the result.
7. Resume only after a second operator verifies the final state.

## 9. Availability and failure behavior

Protected operations fail closed when required identity or governance dependencies are unavailable. Operators should expect authentication/authorization errors, validation failures, state conflicts, and service-unavailable responses. A 503 is not permission to bypass the workflow. A 409 requires fresh state and review. Do not retry a non-idempotent action until its previous outcome is known.

## 10. Privacy and retention

Audit records contain actor and target identifiers, optional email fields, reason text, request IDs, and structured details. Treat the audit stream as sensitive operational personal data. Limit access to authorized administrators and database operators. Avoid unnecessary personal information in reasons and details.

The repository does not define an organization-approved audit retention period, privacy notice, data-subject workflow, or legal hold policy. The data owner and privacy/legal owner must define these requirements before production use. Do not delete or rewrite audit events manually; the current schema rejects mutation.

## 11. Threats not fully addressed by these workflows

- Compromise of the Supabase project owner, database superuser, hosting account, or GitHub owner account.
- Phishing or compromise of the administrator's MFA device and email account.
- Malicious or mistaken actions by a legitimately authorized administrator.
- Availability attacks against Supabase, PostgreSQL, the API, or manual token-delivery channels.
- Cross-service session revocation beyond the HeatAdapt API's account-state checks.
- Independent tamper-proof audit archival and external trusted timestamping.
- Automated invitation/recovery email delivery and delivery confirmation.
- Organization-specific retention, privacy, and incident-response obligations.

## 12. Security review checklist

Before activation, verify:
- [ ] Correct Supabase project and protected API environment.
- [ ] Governance migration reviewed and applied through change control.
- [ ] Restricted `uhi_app` grants reviewed.
- [ ] Server-only service-role and database secrets configured.
- [ ] No secret exposed in Vite variables, source control, logs, or browser storage.
- [ ] Supabase MFA factors and AAL2 behavior confirmed.
- [ ] First-admin target independently approved and bootstrap marker checked.
- [ ] Invitation and recovery delivery channels approved.
- [ ] Suspension and succession reconciliation owners assigned.
- [ ] Audit access and backup access restricted.
- [ ] Backup restoration and audit verification demonstrated in an isolated environment.
- [ ] Retention, privacy, incident response, and emergency identity processes approved.

No test, penetration test, migration execution, production account change, credential rotation, or deployment is claimed by this document.
