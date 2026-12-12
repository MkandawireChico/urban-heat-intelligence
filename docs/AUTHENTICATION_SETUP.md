# UHI Authentication Setup

Status: authentication code is implemented on `feature/supabase-auth-foundation`. Production configuration and first administrator assignment are pending.

## What the implementation does

- The browser uses Supabase Auth email magic links.
- Self-service account creation is disabled in the sign-in request.
- The API validates bearer access tokens against Supabase Auth.
- Decision records, monitoring records and GeoJSON intake records require an authenticated session for reads.
- API write requests require a valid account and a server-managed `app_metadata.uhi_role`.
- Accepted write roles are `admin`, `analyst` and `reviewer`.
- A role in `user_metadata` does not grant access.
- Missing configuration, missing tokens, invalid tokens and unknown roles fail closed.
- Public read-only catalogue and project endpoints remain readable without a session.

This is the first authentication gate. Fine-grained permissions by workflow and tenant still need implementation and tests.

## Supabase project

Use only the UHI project:

- Project name: `project_curious`
- Project ref: `vkpurosmomfwuegsjfsz`
- Project URL: `https://vkpurosmomfwuegsjfsz.supabase.co`

Do not use credentials or environment values from Classic Computers or the mobile-money fraud project.

## Environment variables

### Render API service

Add these service environment variables:

| Variable | Value |
| --- | --- |
| `SUPABASE_URL` | `https://vkpurosmomfwuegsjfsz.supabase.co` |
| `SUPABASE_PUBLISHABLE_KEY` | The project's publishable key from Supabase API Keys |

Keep the database connection string private. Do not put a service-role or secret key in the frontend.

### Vercel frontend project

Add these environment variables:

| Variable | Value |
| --- | --- |
| `VITE_SUPABASE_URL` | `https://vkpurosmomfwuegsjfsz.supabase.co` |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | The project's publishable key from Supabase API Keys |

The frontend also needs its existing `VITE_API_BASE_URL` set to the Render API base URL.

Redeploy both services after setting the variables and after merging this branch into the deployment branch. Do not deploy this feature branch to production until the code review and test gates pass.

## Supabase Auth dashboard configuration

1. Open Authentication settings for `project_curious`.
2. Disable public sign-ups. Accounts must be invited by an administrator.
3. Configure the production site URL to the Vercel production domain.
4. Add the Vercel production domain and approved preview domain to the redirect URL allow-list.
5. Invite the first administrator after the owner confirms the exact email address.
6. Open the invited user's record and assign `app_metadata` containing `{"uhi_role":"admin"}`.
7. Never put the role in `user_metadata`. Users can edit user metadata themselves.
8. Verify the invited administrator signs in and receives a valid session.

Do not create or assign an administrator until the owner confirms the email address.

## Role meanings

| Role | Initial write access |
| --- | --- |
| `admin` | All API mutations |
| `analyst` | API mutations |
| `reviewer` | API mutations |
| `viewer` | Read-only; no API mutations |

The initial gate recognises the roles above but does not yet distinguish permissions by endpoint. A later RBAC milestone must restrict decision approval, monitoring review, evidence verification and administration to the appropriate roles.

## Release checks

Before enabling production use:

- Confirm Supabase public sign-ups are disabled.
- Confirm the first administrator is explicitly invited and assigned through server-managed app metadata.
- Confirm requests without a token receive HTTP 401 on every mutating API route.
- Confirm a signed-in user without an approved `uhi_role` receives HTTP 403.
- Confirm `user_metadata.uhi_role` alone never grants write access.
- Confirm an approved role can use the intended API mutation routes.
- Confirm public project/catalogue read endpoints remain available and protected decision, monitoring and GeoJSON intake reads reject unauthenticated requests.
- Confirm CORS permits the production frontend origin and the Authorization header.
- Confirm no service-role key or database password appears in browser assets, repository files or logs.
- Confirm the application works after a clean Vercel and Render deployment.

## Current limitation

The first administrator email has not been supplied. No account has been invited and no role has been assigned. Production environment variables have not been changed. The current production deployment is therefore unchanged by this feature branch.
