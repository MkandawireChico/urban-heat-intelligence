# Phase 2, Prompt 4: Database and PostgreSQL verification

Date: 26 December 2026
Repository branch: `redesign/blue-interface-foundation`
Supabase project inspected: `project_curious` (`vkpurosmomfwuegsjfsz`)
Database: PostgreSQL 17.12.0.002
Project status: `ACTIVE_HEALTHY`

## 1. Migration state

The Supabase migration history includes:

`20261226130005 / 20261221_001_admin_account_governance`

This matches the governance migration present in the repository. The seven administrator governance tables are present in schema `uhi`, together with the bootstrap marker, chain-head row, hash trigger and append-only trigger.

The live catalog reports the expected primary keys, status checks, version checks, token-digest uniqueness, chain-position uniqueness, and invitation/succession constraints.

The migration is recorded as applied. This does not prove every application workflow or rollback path works.

## 2. Current database state

Read-only inspection returned:
- One bootstrap marker row, still incomplete.
- One audit chain-head row, with no event hash or position yet.
- Zero administrator audit events.
- Zero invitations, recovery requests, account-state records and succession requests.

The empty audit chain is internally consistent with a newly initialized governance store. No first administrator was provisioned by this migration.

## 3. Database role and grants

The live role catalog reports:
- `uhi_app` is a login role, is not a superuser and does not have `BYPASSRLS`.
- `uhi_app` has schema usage and the expected workflow-table permissions.
- `uhi_app` has SELECT and INSERT on administrator audit events, but no UPDATE or DELETE.
- `uhi_app` has SELECT on the audit chain-head table, but no direct UPDATE or DELETE.
- `anon` and `authenticated` have no USAGE on schema `uhi` and no SELECT, INSERT, UPDATE or DELETE privileges on the inspected governance tables.
- `service_role` has schema USAGE but no direct table privileges on these governance tables.

This distinction matters for the RLS finding below. The current ACLs do not show direct Data API access for `anon` or `authenticated` to the governance tables.

## 4. RLS finding requiring remediation

Supabase reports RLS disabled on all seven administrator governance tables:
- `uhi.admin_governance_bootstrap`
- `uhi.admin_invitations`
- `uhi.admin_account_states`
- `uhi.admin_recovery_requests`
- `uhi.admin_succession_requests`
- `uhi.admin_audit_chain_head`
- `uhi.admin_audit_events`

This is a defense-in-depth gap and is flagged by the Supabase table inspection as critical. The direct privilege checks above show that `anon` and `authenticated` currently lack schema usage and table privileges, so the inspection does not support the claim that those roles presently have direct access to these rows.

RLS should still be enabled with policies aligned to the restricted `uhi_app` role before enabling it. Enabling RLS without policies would block the application role because `uhi_app` does not bypass RLS.

Recommended policy design for a reviewed follow-up migration:
- Workflow tables (bootstrap, invitations, account states, recovery, succession): SELECT, INSERT and UPDATE for `uhi_app` only.
- Audit events: SELECT and INSERT for `uhi_app` only. No UPDATE or DELETE policy.
- Audit chain head: SELECT for `uhi_app` only. The hash trigger's SECURITY DEFINER owner performs its chain-head update.
- No policies for `anon`, `authenticated` or `service_role` on these tables unless a separately reviewed access requirement is established.

No RLS change was applied during this verification. A coordinated migration and application-role verification are required.

## 5. Transaction and concurrency source review

Repository source review confirms:
- Governance write paths use the shared transaction-scoped advisory lock ID `731904260118`.
- Relevant operations then lock workflow rows with `FOR UPDATE` and enforce expected-version checks.
- Expiry processing uses `FOR UPDATE SKIP LOCKED`.
- The audit trigger serializes chain-head updates with `SELECT ... FOR UPDATE`.
- The trigger computes SHA-256 hashes using `pgcrypto` in the `extensions` schema.
- The hash trigger has a fixed search path: `pg_catalog, uhi, extensions`.
- The append-only trigger rejects UPDATE and DELETE on administrator audit events.
- The application role has no direct UPDATE or DELETE grants on administrator audit events or the chain head.

The general PostgreSQL store also uses row locks and expected versions for updates. Multi-record updates lock records in sorted identity order, then persist the changes and audit events in the same transaction. Related-record snapshots use a read-only REPEATABLE READ transaction.

These are source and catalog observations. No concurrent transaction stress test was executed.

## 6. Audit verification status

The audit verification query checks sequential chain positions, recalculated event hashes, previous-hash continuity and the stored chain head. The database currently has zero administrator audit events and a null chain head. There is no populated history to validate yet.

The hash chain remains a tamper-evident application control, not an independent immutable archive or digital signature.

## 7. Supabase security advisor observations

The security advisor returned:
- A mutable search-path warning for `uhi.reject_admin_audit_mutation()`. The function currently only raises an exception and resolves no application tables, but its search path should be fixed to `pg_catalog` in a follow-up migration.
- A warning for `public.save_curious_answer(...)`, a SECURITY DEFINER RPC executable by `anon` and `authenticated`. Its current definition sets an empty search path and fully qualifies `public.curious_responses`; it validates the supplied draft token and question ID. This appears related to the anonymous questionnaire-draft workflow and needs a deliberate access-model review, not an automatic revoke.
- Leaked-password protection is disabled in Supabase Auth. Track this under Prompt 5 authentication configuration review.

No advisor remediation was applied.

## 8. Verification limits and disposition

Completed:
- Live project identity and health checked.
- Migration history checked.
- Governance tables, columns and constraints inspected.
- Database role attributes and grants checked.
- RLS state and security advisors inspected.
- Trigger definitions, function security settings and relevant source transaction paths reviewed.

Not completed:
- No Python/PostgreSQL integration test suite ran.
- No concurrent transaction or advisory-lock contention test ran.
- No live insert/update/rollback test was performed.
- No RLS policies were added or tested.
- No audit event was written to the live database.

Prompt 4 is complete as a database inspection. The RLS defense-in-depth gap and mutable trigger-function search path are recorded for remediation. No live schema change, merge or deployment was performed.

Next: Prompt 5, Supabase Auth, MFA, invitations, recovery, succession and role-enforcement verification.
