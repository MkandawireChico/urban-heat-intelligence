-- Administrator account governance schema.
-- Apply through a trusted database migration operator. This migration does not
-- create users, grant platform_admin, or change Supabase Auth accounts.

CREATE SCHEMA IF NOT EXISTS uhi;
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;

CREATE TABLE IF NOT EXISTS uhi.admin_governance_bootstrap (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    completed boolean NOT NULL DEFAULT false,
    provisioned_subject text,
    completed_by text,
    completed_at timestamptz,
    operator_reference text,
    CHECK (
        (completed = false AND provisioned_subject IS NULL
            AND completed_by IS NULL AND completed_at IS NULL)
        OR
        (completed = true AND provisioned_subject IS NOT NULL
            AND completed_by IS NOT NULL AND completed_at IS NOT NULL)
    )
);

INSERT INTO uhi.admin_governance_bootstrap (singleton)
VALUES (true)
ON CONFLICT (singleton) DO NOTHING;

CREATE TABLE IF NOT EXISTS uhi.admin_invitations (
    invitation_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL,
    normalized_email text GENERATED ALWAYS AS (lower(btrim(email))) STORED,
    assigned_roles text[] NOT NULL,
    token_digest bytea NOT NULL UNIQUE,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'expired', 'revoked')),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    last_sent_at timestamptz NOT NULL DEFAULT now(),
    resend_count integer NOT NULL DEFAULT 0 CHECK (resend_count >= 0),
    accepted_by text,
    accepted_at timestamptz,
    revoked_by text,
    revoked_at timestamptz,
    revoke_reason text,
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    CHECK (email = btrim(email) AND length(email) BETWEEN 3 AND 320),
    CHECK (cardinality(assigned_roles) BETWEEN 1 AND 2),
    CHECK (assigned_roles <@ ARRAY['artifact_reviewer','artifact_approver']::text[]),
    CHECK (expires_at > created_at),
    CHECK (
        (status = 'accepted' AND accepted_by IS NOT NULL AND accepted_at IS NOT NULL)
        OR status <> 'accepted'
    ),
    CHECK (
        (status = 'revoked' AND revoked_by IS NOT NULL AND revoked_at IS NOT NULL)
        OR status <> 'revoked'
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS admin_invitations_one_pending_per_email
    ON uhi.admin_invitations (normalized_email)
    WHERE status = 'pending';

CREATE INDEX IF NOT EXISTS admin_invitations_status_created_idx
    ON uhi.admin_invitations (status, created_at DESC);

CREATE TABLE IF NOT EXISTS uhi.admin_account_states (
    auth_subject text PRIMARY KEY,
    normalized_email text NOT NULL,
    status text NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended')),
    reason text,
    roles_before_suspension jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(roles_before_suspension) = 'array'),
    changed_by text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now(),
    reinstated_by text,
    reinstated_at timestamptz,
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    CHECK (length(btrim(auth_subject)) > 0),
    CHECK (normalized_email = lower(btrim(normalized_email))),
    CHECK (
        (status = 'suspended' AND reason IS NOT NULL AND length(btrim(reason)) >= 10)
        OR status = 'active'
    )
);

CREATE INDEX IF NOT EXISTS admin_account_states_status_changed_idx
    ON uhi.admin_account_states (status, changed_at DESC);

CREATE TABLE IF NOT EXISTS uhi.admin_recovery_requests (
    recovery_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_subject text,
    normalized_email text NOT NULL,
    token_digest bytea NOT NULL UNIQUE,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'verified', 'completed', 'expired', 'revoked', 'rejected')),
    requested_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    verified_at timestamptz,
    completed_at timestamptz,
    reviewed_by text,
    review_reason text,
    request_context jsonb NOT NULL DEFAULT '{}'::jsonb,
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    CHECK (normalized_email = lower(btrim(normalized_email))),
    CHECK (expires_at > requested_at),
    CHECK (jsonb_typeof(request_context) = 'object')
);

CREATE INDEX IF NOT EXISTS admin_recovery_requests_status_created_idx
    ON uhi.admin_recovery_requests (status, requested_at DESC);

CREATE TABLE IF NOT EXISTS uhi.admin_succession_requests (
    succession_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    outgoing_subject text NOT NULL,
    incoming_subject text NOT NULL,
    requested_by text NOT NULL,
    reason text NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected', 'completed', 'cancelled', 'expired')),
    requested_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    first_approver text,
    first_approved_at timestamptz,
    second_approver text,
    second_approved_at timestamptz,
    completed_at timestamptz,
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    CHECK (outgoing_subject <> incoming_subject),
    CHECK (length(btrim(reason)) >= 10),
    CHECK (expires_at > requested_at),
    CHECK (first_approver IS NULL OR first_approver <> requested_by),
    CHECK (second_approver IS NULL OR second_approver <> requested_by),
    CHECK (second_approver IS NULL OR second_approver <> first_approver)
);

CREATE UNIQUE INDEX IF NOT EXISTS admin_succession_one_pending_per_outgoing
    ON uhi.admin_succession_requests (outgoing_subject)
    WHERE status IN ('pending', 'approved');

CREATE TABLE IF NOT EXISTS uhi.admin_audit_chain_head (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    last_event_hash bytea,
    last_chain_position bigint
);

INSERT INTO uhi.admin_audit_chain_head (singleton)
VALUES (true)
ON CONFLICT (singleton) DO NOTHING;

CREATE TABLE IF NOT EXISTS uhi.admin_audit_events (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chain_position bigint NOT NULL UNIQUE,
    event_uuid uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    actor_subject text NOT NULL,
    actor_email text,
    action text NOT NULL,
    target_subject text,
    target_email text,
    outcome text NOT NULL CHECK (outcome IN ('succeeded', 'rejected', 'failed')),
    reason text,
    request_id text,
    details jsonb NOT NULL DEFAULT '{}'::jsonb,
    previous_event_hash bytea,
    event_hash bytea NOT NULL,
    CHECK (length(btrim(actor_subject)) > 0),
    CHECK (length(btrim(action)) > 0),
    CHECK (jsonb_typeof(details) = 'object'),
    CHECK (octet_length(event_hash) = 32),
    CHECK (previous_event_hash IS NULL OR octet_length(previous_event_hash) = 32)
);

CREATE INDEX IF NOT EXISTS admin_audit_events_occurred_idx
    ON uhi.admin_audit_events (occurred_at DESC, event_id DESC);
CREATE INDEX IF NOT EXISTS admin_audit_events_actor_idx
    ON uhi.admin_audit_events (actor_subject, occurred_at DESC);
CREATE INDEX IF NOT EXISTS admin_audit_events_target_idx
    ON uhi.admin_audit_events (target_subject, occurred_at DESC);
CREATE INDEX IF NOT EXISTS admin_audit_events_action_idx
    ON uhi.admin_audit_events (action, occurred_at DESC);

CREATE OR REPLACE FUNCTION uhi.set_admin_audit_event_hash()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, uhi, extensions
AS $$
DECLARE
    prior_hash bytea;
    prior_position bigint;
    canonical_payload text;
BEGIN
    SELECT last_event_hash, last_chain_position
      INTO prior_hash, prior_position
      FROM uhi.admin_audit_chain_head
     WHERE singleton = true
     FOR UPDATE;

    NEW.chain_position := COALESCE(prior_position, 0) + 1;
    NEW.previous_event_hash := prior_hash;
    canonical_payload := jsonb_build_object(
        'event_uuid', NEW.event_uuid,
        'occurred_at', NEW.occurred_at,
        'actor_subject', NEW.actor_subject,
        'actor_email', NEW.actor_email,
        'action', NEW.action,
        'target_subject', NEW.target_subject,
        'target_email', NEW.target_email,
        'outcome', NEW.outcome,
        'reason', NEW.reason,
        'request_id', NEW.request_id,
        'details', NEW.details,
        'previous_event_hash', CASE
            WHEN prior_hash IS NULL THEN NULL
            ELSE encode(prior_hash, 'hex')
        END
    )::text;

    NEW.event_hash := extensions.digest(convert_to(canonical_payload, 'UTF8'), 'sha256');

    UPDATE uhi.admin_audit_chain_head
       SET last_event_hash = NEW.event_hash,
           last_chain_position = NEW.chain_position
     WHERE singleton = true;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS admin_audit_events_hash_before_insert
    ON uhi.admin_audit_events;
CREATE TRIGGER admin_audit_events_hash_before_insert
    BEFORE INSERT ON uhi.admin_audit_events
    FOR EACH ROW EXECUTE FUNCTION uhi.set_admin_audit_event_hash();

CREATE OR REPLACE FUNCTION uhi.reject_admin_audit_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'administrator audit events are append-only';
END;
$$;

DROP TRIGGER IF EXISTS admin_audit_events_immutable
    ON uhi.admin_audit_events;
CREATE TRIGGER admin_audit_events_immutable
    BEFORE UPDATE OR DELETE ON uhi.admin_audit_events
    FOR EACH ROW EXECUTE FUNCTION uhi.reject_admin_audit_mutation();

COMMENT ON TABLE uhi.admin_invitations IS
    'One-time, digest-only invitation tokens for reviewer and approver roles; never grants platform_admin.';
COMMENT ON TABLE uhi.admin_account_states IS
    'Application-side suspension state keyed by verified Supabase Auth subject.';
COMMENT ON TABLE uhi.admin_recovery_requests IS
    'Digest-only, expiring administrator recovery requests; secrets are never stored in plaintext.';
COMMENT ON TABLE uhi.admin_succession_requests IS
    'Two-person approval workflow for platform administrator succession.';
COMMENT ON TABLE uhi.admin_audit_events IS
    'Transactional, append-only administrator audit stream with a serialized SHA-256 hash chain.';
COMMENT ON TABLE uhi.admin_governance_bootstrap IS
    'One-time bootstrap marker; migration deliberately does not provision a platform administrator.';

-- The API role receives no direct ability to rewrite or delete audit history.
-- A migration operator must ensure uhi_app exists before applying this grant block.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'uhi_app') THEN
        GRANT USAGE ON SCHEMA uhi TO uhi_app;
        GRANT SELECT, INSERT, UPDATE ON
            uhi.admin_governance_bootstrap,
            uhi.admin_invitations,
            uhi.admin_account_states,
            uhi.admin_recovery_requests,
            uhi.admin_succession_requests,
            uhi.admin_audit_chain_head
        TO uhi_app;
        GRANT SELECT, INSERT ON uhi.admin_audit_events TO uhi_app;
        GRANT SELECT ON uhi.admin_audit_chain_head TO uhi_app;
        GRANT USAGE, SELECT ON SEQUENCE uhi.admin_audit_events_event_id_seq TO uhi_app;
        REVOKE UPDATE, DELETE, TRUNCATE ON uhi.admin_audit_events FROM uhi_app;
        REVOKE UPDATE, DELETE, TRUNCATE ON uhi.admin_audit_chain_head FROM uhi_app;
    END IF;
END;
$$;
