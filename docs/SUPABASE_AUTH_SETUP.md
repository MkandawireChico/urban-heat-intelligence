# Supabase Auth setup for Urban Heat Intelligence

## Project

- Supabase project: `project_curious`
- Project reference: `vkpurosmomfwuegsjfsz`
- Region: `eu-west-1`
- Auth endpoint: `https://vkpurosmomfwuegsjfsz.supabase.co/auth/v1`

The browser uses the project's publishable key. The API validates each user access token by calling Supabase Auth's `/user` endpoint. No service-role key is required for normal sign-in or API identity verification.

## Configuration

Frontend build environment:

- `VITE_SUPABASE_URL=https://vkpurosmomfwuegsjfsz.supabase.co`
- `VITE_SUPABASE_PUBLISHABLE_KEY`: the project's publishable key
- `VITE_API_BASE_URL`: optional API origin; leave empty when the frontend and API share an origin or the configured proxy handles `/api`

API service environment:

- `HEATADAPT_SUPABASE_URL=https://vkpurosmomfwuegsjfsz.supabase.co`
- `HEATADAPT_SUPABASE_PUBLISHABLE_KEY`: the same publishable key
- `HEATADAPT_SUPABASE_SERVICE_ROLE_KEY`: a Supabase service-role credential, stored only in the protected API runtime, required only for administrator role management

The publishable key is designed for browser exposure. Never put a Supabase secret key or legacy service-role key in a `VITE_*` variable.

## Account and role provisioning

1. Create or invite staff accounts through Supabase Authentication.
2. Confirm the account is a registered, active user. Anonymous sessions are rejected for reviewer actions.
3. Assign reviewer permissions only through a trusted server-side Supabase Auth administrative operation.
4. Store the allowed role list in `app_metadata.heatadapt_roles`:
   - `["artifact_reviewer"]` for review, rejection and revision requests.
   - `["artifact_approver"]` for approval, rejection and revision requests.
   - `["artifact_reviewer", "artifact_approver"]` only when the account is explicitly assigned both roles.
5. Never grant roles from the browser, `user_metadata`, a user-editable profile, or an unverified request field.
6. Revoke roles by removing them from `app_metadata.heatadapt_roles` through the same trusted administrative process.

Supabase's Auth Admin API supports updating `app_metadata` through `auth.admin.updateUserById`. This requires a server-side admin client with a secret/service credential. Keep such credentials in a protected administrative service or operator environment. Do not add them to this repository, the Vite build, browser storage or client bundle. The protected API runtime uses a service-role credential only for the administrator endpoints described below.

## Runtime behaviour

- The app uses `@supabase/supabase-js` and tab-scoped session storage.
- The app restores and checks the active user session through Supabase Auth.
- The API sends the access token to the Auth user endpoint for every authenticated upload or review decision. This allows current session revocation and current `app_metadata` roles to be checked rather than trusting browser state.
- The API reads roles only from `app_metadata.heatadapt_roles`. It does not authorize from `user_metadata`.
- Anonymous uploads are still accepted by the API for compatibility, but they have no verified submitter identity and cannot receive review decisions. The UHI interface requires sign-in before upload.
- Users without a reviewer role can upload data but cannot submit review decisions.
- An uploader cannot review their own artifact. Approval requires a separate prior review by an independent reviewer, and the approver must differ from that reviewer.
- If Supabase Auth is unavailable, protected requests fail closed with a service error.

## Operational limits

- The frontend sign-in control currently supports email and password. Enable and configure this provider in Supabase Auth before expecting password sign-in to work.
- No account or reviewer role has been created or modified by this code change.
- The repository includes a platform-admin role management interface at `/admin/reviewers`; access requires a separately provisioned `platform_admin` role.
- Review event storage still uses filesystem writes and a process-local lock. Multi-worker production deployment needs durable transactional review storage before the audit workflow is treated as production-grade.
- The current API performs a network verification request for every protected operation. This favours current revocation and role state over latency.

## References

- [Supabase Auth getUser](https://supabase.com/docs/reference/javascript/auth-getuser)
- [Supabase JWT guidance](https://supabase.com/docs/guides/auth/jwts)
- [Supabase Auth Admin updateUserById](https://supabase.com/docs/reference/javascript/auth-admin-updateuserbyid)


## Administrator-controlled reviewer roles

The administration workspace is available at `/admin/reviewers` only to accounts whose trusted `app_metadata.heatadapt_roles` includes `platform_admin`. The API enforces the same role independently of the frontend route.

The API service needs `HEATADAPT_SUPABASE_SERVICE_ROLE_KEY` to call the Supabase Auth Admin API. This credential must be stored as a protected server environment secret. Never add the value to GitHub source files, frontend environment variables, client bundles, browser storage, or user-visible responses. The existing publishable key is not sufficient for administrative changes.

Platform administrators can:
- List registered accounts returned by the Supabase Admin API.
- Assign `artifact_reviewer`, `artifact_approver`, both roles, or no roles.
- Revoke all artifact-review roles by saving an empty role selection.
- Review the role-change audit hash chain.

The interface currently displays the first 100 accounts. Use API pagination for larger user directories. Role changes preserve unrelated `app_metadata` values. An administrator cannot change their own artifact-review roles through this endpoint. The `platform_admin` role is not assignable or revocable from this workspace; provision the first platform administrator separately through a trusted Supabase administrative process. The platform-admin account then manages only artifact reviewer and approver roles for other users.

Each successful role change appends an audit event with actor UUID, target UUID, previous roles, new roles, timestamp and previous-event hash. The API checks the chain before accepting a new role change. The hash chain detects accidental or unauthorized edits to stored events, but it is not an external signature, immutable storage guarantee or protection against an attacker with write access to the API filesystem.

Operational limits:
- The role audit file uses local filesystem storage and a process-local lock. Multi-worker deployment needs a transactional database-backed audit store.
- Role updates are performed through Supabase Auth Admin and require the service-role credential. If the credential is absent or rejected, administration fails closed.
- Role changes are reflected in newly verified API requests. A browser session should sign out and sign in again to refresh the role display.
- No existing account has been granted `platform_admin`, `artifact_reviewer` or `artifact_approver` by this code change.


## Public workspace, protected actions and account onboarding

The public-facing research workspace remains accessible without signing in. Public pages expose approved public information and methodology. Planning operations, evidence decisions, uploads, review actions and administration require an authenticated account and server-side role checks. The frontend route guard is not the security boundary; the API independently verifies the Supabase user and role.

### Password recovery

- The sign-in panel links to `/account/recovery`.
- The request page calls `supabase.auth.resetPasswordForEmail` with a redirect to `/account/reset-password`.
- The reset page accepts only a Supabase `PASSWORD_RECOVERY` session and calls `supabase.auth.updateUser({ password })`.
- After the password update, the user is signed out and returns to normal email/password sign-in.
- Passwords must contain at least 12 characters in the application form.

### Invitation acceptance

- An administrator creates a time-limited invitation restricted to artifact reviewer and/or artifact approver roles.
- The administrator copies the one-time invitation URL and sends it to the invited person's email address through an approved channel.
- The invitee opens `/account/accept-invitation`, enters the invited email and chooses a password.
- Supabase sends its email-confirmation message. The redirect returns to the invitation page with the one-time invitation token.
- The invitee signs in after confirming the email and accepts the invitation. The API checks the confirmed email against the invitation and applies only the roles recorded in the invitation.
- Creating a Supabase account alone does not grant protected workspace permissions.

The current invitation workflow creates a shareable link but does not send the initial invitation email automatically. The link must be delivered by the administrator. Automated invitation delivery requires a configured email provider and server-side administrative credentials. Do not expose the Supabase service-role credential in the frontend.

### Supabase URL configuration

Set the production Site URL to the stable public application URL. Add the following production redirect patterns to the Supabase Auth URL allow list, replacing the hostname if the canonical production domain changes:

- `https://urban-heat-intelligence-psi.vercel.app/**`

The application uses these redirect destinations on the same allowed origin:

- `/account/reset-password` for password recovery.
- `/account/accept-invitation?invitation_token=...` for invitation email confirmation.

Configure an SMTP provider for reliable production delivery. Supabase's built-in email service has restrictive sending limits and is intended for evaluation rather than sustained multi-user operation.
