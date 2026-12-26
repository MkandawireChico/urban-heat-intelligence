# Planning Workspace Access-Control Audit

Audit date: 2026-12-26
Branch: `redesign/blue-interface-foundation`

## Finding

The planning workspaces do not yet have server-enforced authentication or authorization. The current browser UI does not provide an access boundary for these API routes.

The existing Supabase identity helper is suitable as a starting point for request authentication. It validates a Bearer token against the Supabase Auth user endpoint, rejects anonymous or invalid accounts, reads role claims from `app_metadata.heatadapt_roles`, and checks the durable suspension state for accounts carrying one of the existing administrator/reviewer roles.

That helper does not define a general planning-workspace role. The supported roles in the current backend are:

- `artifact_reviewer`
- `artifact_approver`
- `platform_admin`

The frontend AuthContext exposes the two artifact roles and the platform-admin flag. There is no planner, analyst, decision editor, monitoring operator, or organisation-scoped role in the current contract.

## Exposed planning API surface

| Workspace | Routes | Operations |
| --- | --- | --- |
| Equity | `POST /api/v1/equity/metrics/calculate` | Calculate a provisional metric from request-supplied values |
| Scenario | `POST /api/v1/scenarios/rank-sensitivity` | Calculate scenario sensitivity from request-supplied values |
| Decisions | `GET /api/v1/decisions`, `GET /api/v1/decisions/{id}`, `GET /api/v1/decisions/{id}/history`, `POST /api/v1/decisions`, `PUT /api/v1/decisions/{id}` | Read, create and revise shared decision records |
| Monitoring | `/api/v1/monitoring-plans`, `/api/v1/monitoring-imports`, `/api/v1/monitoring-alerts`, `/api/v1/monitoring-alert-reviews`, `/api/v1/monitoring-evidence/*`, and plan history, review, report and export routes | Read and mutate persistent monitoring records, imports, observations, reviews and evidence |

The route handlers in these groups currently omit the Authorization header and do not call the identity helper. The existing frontend requests for these workspaces also omit the Supabase access token.

## Data ownership and tenancy

The decision and monitoring stores use local SQLite persistence. Their current record contracts do not carry an authenticated subject, organisation ID, or tenant ID. A repository scan of the store implementations found no owner, actor, organisation, or tenant fields.

A read-only schema inspection of the connected Supabase project found no general planning-record ownership columns in the `public` or `uhi` schemas. The `uhi` schema contains administrator governance tables, including administrator account state and audit subjects, but those tables do not establish ownership for decision or monitoring records.

The current design therefore behaves as a shared project workspace. Adding authentication alone would identify callers but would not isolate records or establish who is allowed to create, revise, review, import, or export them.

## Why a role check is not being guessed

Restricting every planning action to `platform_admin` would block ordinary planning work and depend on a first administrator account which has not yet been provisioned. Reusing artifact reviewer or approver roles for planning would expand their privileges beyond the current role contract. Allowing every authenticated user to mutate shared records would add authentication without meaningful authorization.

None of those choices is supported by the current product or governance model. No role or database migration has been made in this audit.

## Interim access-model decision

Proceed with one shared Blantyre project workspace for registered, invited Supabase accounts. Organisation-level separation is not introduced because the current project has no organisation membership model, tenant identifiers, or record ownership fields. This is an interim project-workspace model, not a claim of multi-tenant isolation.

The current backend role contract does not define planning permissions. The existing artifact reviewer, artifact approver, and platform administrator roles must not be repurposed for planning. Until a planning permission matrix is approved, the API must not treat browser-supplied role labels as authority or infer organisation membership.

## Implementation sequence

1. Require a valid, non-anonymous Supabase session for planning-workspace reads and writes. Preserve anonymous access to public scientific datasets and other explicitly public endpoints.
2. Use the verified Supabase subject as the authenticated actor for request-level audit attribution where the existing record contract supports it. Do not accept actor identity from editable form fields as proof of identity.
3. Do not add organisation scoping until organisation membership and ownership are designed together.
4. Define planning roles and operation permissions before introducing role-specific restrictions. Until then, the shared workspace is available to registered, invited project accounts; this limitation must be documented.
5. Add tests for missing, malformed, expired, suspended and valid sessions across each protected route, plus public-route regression tests.
6. Remove the temporary UI security warning only after all route guards and tests pass.

## Current status

The interim shared-workspace direction is selected as the least disruptive model supported by the current schema and invitation-led account setup. The API remains unprotected pending implementation. This is not a production security sign-off. No production deployment or database mutation was performed as part of this decision.
