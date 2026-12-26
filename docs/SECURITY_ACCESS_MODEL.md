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

## Required access-model decisions before implementation

1. Confirm whether the planning workspace is intentionally shared across all approved project users or whether records must be organisation-scoped.
2. Define the planning roles and their exact permissions for reading, creating, revising, reviewing, importing, attaching evidence, and exporting.
3. Define whether record ownership is required. If so, add immutable creator/owner and organisation identifiers to decision, monitoring, import, alert-review, and evidence records. Enforce ownership in the service layer and storage queries, not only in the browser.
4. Define who is allowed to provision and revoke planning roles, and how role changes take effect for existing sessions.
5. Decide whether anonymous public access to read-only scientific datasets stays available while planning records require sign-in.

## Implementation sequence after the policy is approved

1. Add a shared frontend request helper which obtains the current Supabase access token and sends it as a Bearer token to protected API routes.
2. Add server-side authentication dependencies to every protected read and write route. Continue verifying the token with Supabase Auth or a supported cryptographic verifier. Never trust browser-supplied role names or user metadata.
3. Add server-side permission checks for each operation using only the approved role matrix.
4. Add record ownership and organisation scoping if required by the approved model.
5. Add tests for missing, malformed, expired, suspended and valid sessions; each role's allowed and denied operations; cross-user and cross-organisation access; and audit attribution.
6. Remove the temporary security warning only after the route matrix and access-boundary tests pass.

## Current status

Audit complete. Implementation is deliberately held at the policy boundary. The existing UI warning in the decision workspace is accurate and should stay until the API routes enforce the approved access model. No production deployment or database mutation was performed as part of this audit.
