# First Platform Administrator Bootstrap

## Purpose

Provision the first `platform_admin` role for an existing, verified Supabase Auth account. This is a one-time operator action. The application does not promote users automatically, infer an administrator from an email address, or expose a public bootstrap endpoint.

## Preconditions

1. Review and approve the named account and operator reference through the organisation's normal change process.
2. Apply `migrations/20261221_001_admin_account_governance.sql` to the intended database.
3. Configure `DATABASE_URL` for the restricted `uhi_app` role and set `UHI_ENABLE_PERSISTENCE=true`.
4. Configure `HEATADAPT_SUPABASE_URL` and the server-only `HEATADAPT_SUPABASE_SERVICE_ROLE_KEY` in the trusted operator environment. Never place these values in source control or browser configuration.
5. Confirm the target account exists in the intended Supabase project and has a confirmed email address.
6. Confirm the database bootstrap marker is incomplete and no Auth user already has `platform_admin`.

The script checks the Auth user list across pages, checks for an existing platform administrator, and validates the target account before assigning the role. It preserves existing `app_metadata` keys and roles.

## Run

From the repository root, in a trusted operator shell:

```bash
PYTHONPATH=src python scripts/bootstrap_platform_admin.py \
  --user-id "<SUPABASE_AUTH_USER_UUID>" \
  --confirm-user-id "<SUPABASE_AUTH_USER_UUID>" \
  --operator-reference "<APPROVED_CHANGE_REFERENCE>"
```

The repeated user ID is an explicit target confirmation. The command fails closed when credentials, PostgreSQL persistence, the target account, confirmed email, or the one-time marker are unavailable or invalid.

## Transaction and distributed-operation boundary

The repository locks the singleton bootstrap marker before calling Supabase Auth. Concurrent bootstrap operators therefore serialize. The Auth role update occurs before the PostgreSQL transaction commits. A database commit failure after a successful Auth update is a distributed-operation failure: do not rerun with another account or remove the role blindly. Stop and reconcile the Auth user metadata against the bootstrap marker using a trusted database operator. Preserve the command error and operator reference as incident evidence.

On success, the transaction records the provisioned subject, operator reference, completion timestamp, and an append-only audit event. The script does not create an Auth account, set a password, send an invitation, change secrets, or configure MFA.

## Post-provisioning

- Have the administrator sign in through the normal application flow.
- Verify the server recognises the `platform_admin` role.
- Store the completion output with the approved change record.
- Protect the service credential and rotate it according to the organisation's secret-management policy.

This procedure is not a replacement for privileged-role MFA enforcement. MFA enforcement is a separate implementation step.
