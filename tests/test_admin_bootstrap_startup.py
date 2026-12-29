"""Startup bootstrap remains safe after the first administrator exists."""

import heatadapt.api as api


def test_first_admin_bootstrap_is_idempotent_for_existing_platform_admin(monkeypatch) -> None:
    monkeypatch.setenv("HEATADAPT_FIRST_ADMIN_BOOTSTRAP_SUBJECT", "auth-user-1")
    monkeypatch.setenv("HEATADAPT_FIRST_ADMIN_BOOTSTRAP_EMAIL", "admin@example.test")
    monkeypatch.setenv("HEATADAPT_FIRST_ADMIN_BOOTSTRAP_OPERATOR_REFERENCE", "approved-setup")

    account = {
        "id": "auth-user-1",
        "email": "admin@example.test",
        "email_confirmed_at": "2026-12-01T10:00:00Z",
        "app_metadata": {"heatadapt_roles": ["platform_admin"]},
    }
    monkeypatch.setattr(api, "_supabase_admin_request", lambda method, path, **kwargs: account)

    def unexpected_bootstrap(**kwargs):
        raise AssertionError("An existing platform administrator must not be provisioned again")

    monkeypatch.setattr(api, "bootstrap_first_platform_admin", unexpected_bootstrap)

    api.bootstrap_configured_first_platform_admin()
