# Administrator Governance: 25-Prompt Engineering Handover

Review date: 26 December 2026
Repository: `MkandawireChico/urban-heat-intelligence`
Working branch: `redesign/blue-interface-foundation`
Comparison branch: `delivery/analytical-screening-api-ui`

Review type: source-level implementation and handover review. No claim of successful test execution, production activation, or security certification is made.

## 1. Delivery boundary

The 25-prompt engineering sequence strengthened administrator governance workflows and regression coverage. Changes remain on the redesign branch. They have not been merged into the delivery branch or deployed.

The sequence covered:
- Supabase account-state and ban validation, including malformed and expired ban timestamps.
- Fresh identity and role checks before privileged changes.
- Invitation acceptance, creation, revocation, resend and expiry.
- Recovery issuance, verification, revocation and completion.
- Administrator succession proposal, approval, rejection, cancellation, expiry and execution.
- Reviewer-role changes and protection of the platform-admin role.
- Shared PostgreSQL transaction advisory locking across governance mutations.
- Regression tests for ordering, revalidation, concurrency boundaries and role preservation.

The latest completed work is Prompt 25. Prompt 24 strengthened the reviewer-role integration test so Auth mutations and audit events are asserted to run while the shared governance lock is held.

## 2. Shared governance serialization

Governance mutations use the PostgreSQL transaction-scoped advisory lock with key `731904260118`, acquired through `pg_advisory_xact_lock`.

The implementation applies this lock across account-state transitions, recovery operations, succession operations, invitation lifecycle operations, reviewer-role changes and invitation expiry. Relevant Auth callbacks and fresh account checks run while the database transaction holds the lock.

This is application-level serialization. It does not create a distributed transaction between PostgreSQL and Supabase Auth. Auth changes and PostgreSQL commits remain separate systems. Partial success still requires reconciliation.

## 3. Key implementation locations

| Area | Main location |
| --- | --- |
| Governance persistence and lock | `src/heatadapt/admin_governance_store.py` |
| Supabase identity and admin API | `src/heatadapt/api.py` |
| Governance regression coverage | `tests/test_planning_auth.py` |
| Governance schema | `migrations/20261221_001_admin_account_governance.sql` |
| Operator procedure | `docs/ADMIN_GOVERNANCE_OPERATIONS.md` |
| Security boundaries | `docs/ADMIN_GOVERNANCE_SECURITY.md` |
| Earlier integrated handover | `docs/ADMIN_GOVERNANCE_HANDOVER.md` |

## 4. Recent implementation checkpoints

- Prompt 19: reviewer-role changes moved under the shared governance lock.
- Prompt 20: invitation revoke and resend transitions gained shared-lock execution and actor revalidation.
- Prompt 21: invitation creation gained shared-lock execution and actor revalidation.
- Prompt 22: recovery revocation gained shared-lock execution and actor revalidation.
- Prompt 23: invitation expiry sweep now acquires the shared lock before selecting expired invitation rows.
- Prompt 24: reviewer-role regression coverage now checks the lock remains held during Supabase Auth writes and audit events.
- Prompt 25: this handover records the implementation boundary and verification requirements.

Latest Prompt 24 test commit: `547dffe6b3ba47a41e8e44adf7d56d4e54520939`.

Prompt 23 commits:
- Store: `828d855267f111852a8992c029b522afecf3b919`
- Regression test: `6e2196a160cf4f48f5011c4f04dcae6ace3f82c1`

Prompt 22 commits:
- Store: `5b7579abe9b87a2c2578eec3bb162d9cfa5439e2`
- API: `6894bf36cc38724f229e009d34a5edc5f5a40792`
- Regression test: `4ae840819b8fe5a38aba74e62fe5f4e0870a377e`

## 5. Verification status

At the end of Prompt 24:
- The redesign branch compared as 150 commits ahead and 0 behind `delivery/analytical-screening-api-ui`.
- No GitHub Actions workflow run was returned for the latest test commit.
- Earlier workflow attempts frequently failed or remained queued before reporting runner steps. Those results do not establish a source-code or test failure, and do not establish a passing test run.
- The latest regression tests have not been confirmed as executed.
- A full Python test suite, frontend production build, live PostgreSQL integration test, and live Supabase Auth integration test have not been verified as successful during this sequence.

The repository workflow definitions include Python and web checks. A workflow definition is not evidence of a completed run. Record the exact commit and complete job output when CI is operational.

## 6. Required verification before merge

Run these checks against the exact proposed merge commit in a controlled environment:

1. Install the documented Python development and geospatial dependencies.
2. Run targeted governance tests in `tests/test_planning_auth.py`.
3. Run the full Python test suite.
4. Run Ruff and mypy using the repository configuration.
5. Install frontend dependencies and run frontend lint/type checks and production build.
6. Apply the governance migration to a disposable PostgreSQL database. Test transaction rollback, lock contention, version conflicts and audit-chain behavior.
7. Use disposable Supabase Auth accounts to test invitation, suspension, recovery, reviewer-role and succession workflows.
8. Simulate Auth success followed by PostgreSQL failure, plus PostgreSQL and upstream unavailability. Confirm the documented reconciliation procedure.
9. Review the complete branch diff, including changes accumulated before this 25-prompt sequence.
10. Record passing CI links, tested commit SHA, reviewer approval and unresolved findings.

Mocked regression tests do not replace database or Supabase integration tests.

## 7. Operational limitations

- PostgreSQL and Supabase Auth do not share an atomic distributed transaction. Reconcile partial Auth/database success before retrying.
- The advisory lock coordinates participating application paths. Direct manual Auth metadata edits, direct database writes, or other services bypassing the lock are outside its serialization boundary.
- The audit hash chain is not a digital signature or independently immutable archive.
- Application-level suspension checks do not prove immediate revocation across every Supabase service or third-party relying party.
- Invitation and recovery token delivery remains operator-managed unless a separately approved delivery integration is implemented.
- MFA policy, credentials, database grants, backups, restore testing, monitoring and incident response require environment-level operator configuration.
- The existing shared Blantyre project workspace does not imply tenant isolation or organisation-level record ownership.

## 8. Merge and deployment disposition

No merge or deployment was performed as part of this sequence. Do not merge solely because the branch comparison reports zero commits behind. The branch contains a large accumulated change set and requires full-diff review plus successful CI and controlled integration verification.

The next phase is verification and independent review, not further blind governance mutation. After verification, handle merge approval, migration approval and deployment as separate controlled decisions.
