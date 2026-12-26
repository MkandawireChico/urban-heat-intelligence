# Phase 2, Prompt 5: Supabase Auth and privileged-access verification

Date: 26 December 2026
Branch: `redesign/blue-interface-foundation`
Supabase project: `project_curious` (`vkpurosmomfwuegsjfsz`)

## 1. Live Auth state

Read-only inspection of the Auth schema returned:
- 2 Auth users.
- 2 users with confirmed email addresses.
- 0 verified MFA factors.
- 0 unverified MFA factors.
- 0 users with a verified MFA factor.

No user identifiers, emails or credential material were retrieved for this check.

The project is healthy. The Supabase security advisor reports leaked-password protection disabled. The current connector exposes project and database inspection, but does not expose the Auth provider configuration screen or the global MFA policy settings. Those settings therefore remain unverified.

## 2. API identity and role enforcement

Source review of `src/heatadapt/api.py` and `tests/test_planning_auth.py` confirms:
- Bearer tokens are validated against Supabase Auth `/user` before the API trusts identity claims.
- Roles are derived from trusted `app_metadata.heatadapt_roles`, not browser-editable user metadata.
- Unknown or malformed roles are rejected.
- Active and malformed ban expiry states are rejected safely.
- Privileged platform-admin endpoints pass through `_require_platform_admin`.
- Invitation acceptance requires an authenticated identity and confirmed email.
- Recovery proof endpoints are intentionally unauthenticated but require a single-use recovery token, the registered email, expiry and a verified recovery state.
- Role, suspension, recovery and succession workflows revalidate current Supabase account state within the governance operation.

The focused auth test module contains tests for malformed token/account states, ban expiry, recovery eligibility, invitation acceptance, role preservation and governance transitions. No Python tests were executed in this prompt because the CI runner still provides no step logs or command output.

## 3. Privileged MFA enforcement

The API has a fail-closed MFA guard:
- It reads the assurance level from the JWT after the same bearer token has been validated by Supabase Auth.
- It requests the user's factor state from Supabase Auth REST.
- It accepts only verified TOTP or phone factors.
- Platform-admin operations require both `aal2` and at least one verified factor.
- Missing, malformed or unavailable factor state fails closed.
- A dedicated `/api/v1/admin/mfa/status` endpoint reports setup status without requiring AAL2.

This is a sound server-side enforcement boundary at source level. It does not configure project-wide MFA policy.

## 4. Operational blocker: no enrolled administrator MFA

The live database has two Auth users and zero verified MFA factors. Therefore, no current account has demonstrated the verified-factor state required by platform-admin endpoints.

The repository's current frontend sign-in context supports email/password sign-in. No MFA enrollment or challenge workflow was found in the inspected frontend files. The administrator governance UI explains the MFA requirement, but does not enroll or verify a factor.

Consequences:
- Platform-admin API actions will fail closed until an administrator enrolls a supported factor and obtains an AAL2 session.
- The MFA enforcement code is present, but operational administrator access is not ready.
- Do not provision or transfer a platform-admin role until the enrollment and AAL2 flow has been configured and tested.

## 5. Invitation and recovery delivery

The governance implementation stores invitation and recovery token digests, not plaintext token values. The invitation acceptance endpoint binds the invitation to the authenticated, confirmed email identity.

The current UI exposes one-time invitation/recovery tokens for operator delivery. The setup and security documentation explicitly identifies delivery as manual. No automated email delivery provider or delivery confirmation was verified in this prompt.

Before operational use, approve a controlled delivery channel, ensure token disclosure is limited to the intended recipient, and document reconciliation for partial failures between Supabase Auth and PostgreSQL.

## 6. Password protection and remaining advisor warnings

Supabase security advisor currently reports:
- Leaked-password protection disabled.
- `public.save_curious_answer(...)` is a SECURITY DEFINER function executable by anon and authenticated. Its body uses an empty search path, fully qualifies its table reference, validates the draft token and question ID. This appears intentional for anonymous draft submission, but requires a separate authorization and abuse review.
- Mutable search path on `uhi.reject_admin_audit_mutation()`, recorded in Prompt 4.

No Auth settings or function grants were changed. Do not revoke the anonymous questionnaire RPC without first preserving and testing its intended public draft-submission workflow.

## 7. Verification limits

Verified:
- Live Auth user and factor counts.
- Live security advisor findings.
- API role and MFA enforcement source.
- Frontend sign-in implementation.
- Invitation and recovery workflow source and documentation.

Not verified:
- Global Auth MFA policy and allowed factor settings.
- Leaked-password protection configuration change.
- Actual enrollment and challenge flow using a real administrator account.
- Actual AAL2 token issuance and successful privileged API request.
- Invitation and recovery email delivery.
- End-to-end Auth Admin API operations with production runtime secrets.
- Runtime integration tests.

No Auth user, role, factor, password or project setting was changed.

## 8. Disposition

Prompt 5 source and live-state inspection is complete. The main release blocker is operational MFA: two Auth users, zero verified factors, and no frontend enrollment/challenge workflow. Leaked-password protection is also disabled.

Next: Prompt 6, frontend TypeScript, lint, route and production-build verification. Keep privileged access blocked until MFA enrollment and AAL2 are demonstrated.
