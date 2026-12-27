-- Dataset registry for source, processed and published UHI assets.
-- Binary files remain in the private Supabase Storage bucket; this table stores
-- their provenance, lifecycle, review state and immutable object references.

CREATE SCHEMA IF NOT EXISTS uhi;

CREATE TABLE IF NOT EXISTS uhi.dataset_registry (
    dataset_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_key text NOT NULL,
    version text NOT NULL,
    title text NOT NULL,
    description text,
    theme text,
    data_role text NOT NULL DEFAULT 'source'
        CHECK (data_role IN ('source', 'processed', 'published', 'reference')),
    provider_name text,
    product_name text,
    source_url text,
    licence text,
    attribution text,
    geographic_scope text NOT NULL DEFAULT 'Blantyre, Malawi',
    crs text,
    temporal_start date,
    temporal_end date,
    acquired_at timestamptz,
    bucket_id text NOT NULL DEFAULT 'uhi-datasets'
        REFERENCES storage.buckets (id) ON UPDATE CASCADE ON DELETE RESTRICT,
    object_path text NOT NULL,
    media_type text,
    file_size_bytes bigint CHECK (file_size_bytes IS NULL OR file_size_bytes >= 0),
    checksum_sha256 text
        CHECK (checksum_sha256 IS NULL OR checksum_sha256 ~ '^[0-9a-f]{64}$'),
    lifecycle_status text NOT NULL DEFAULT 'registered'
        CHECK (lifecycle_status IN ('registered', 'acquired', 'processing', 'available', 'failed', 'withdrawn')),
    review_status text NOT NULL DEFAULT 'pending'
        CHECK (review_status IN ('pending', 'review_required', 'approved', 'rejected')),
    visibility text NOT NULL DEFAULT 'private'
        CHECK (visibility IN ('private', 'published')),
    is_current boolean NOT NULL DEFAULT true,
    published_at timestamptz,
    created_by text,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(metadata) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT dataset_registry_key_version_unique UNIQUE (dataset_key, version),
    CONSTRAINT dataset_registry_object_unique UNIQUE (bucket_id, object_path),
    CONSTRAINT dataset_registry_key_nonblank CHECK (length(btrim(dataset_key)) > 0),
    CONSTRAINT dataset_registry_version_nonblank CHECK (length(btrim(version)) > 0),
    CONSTRAINT dataset_registry_title_nonblank CHECK (length(btrim(title)) > 0),
    CONSTRAINT dataset_registry_path_nonblank CHECK (length(btrim(object_path)) > 0),
    CONSTRAINT dataset_registry_temporal_order CHECK (
        temporal_start IS NULL OR temporal_end IS NULL OR temporal_start <= temporal_end
    ),
    CONSTRAINT dataset_registry_published_gate CHECK (
        visibility <> 'published'
        OR (
            data_role = 'published'
            AND lifecycle_status = 'available'
            AND review_status = 'approved'
            AND published_at IS NOT NULL
            AND object_path LIKE 'published/%'
        )
    )
);

CREATE INDEX IF NOT EXISTS dataset_registry_key_current_idx
    ON uhi.dataset_registry (dataset_key, is_current)
    WHERE is_current = true;

CREATE INDEX IF NOT EXISTS dataset_registry_status_idx
    ON uhi.dataset_registry (lifecycle_status, review_status, visibility);

CREATE INDEX IF NOT EXISTS dataset_registry_theme_idx
    ON uhi.dataset_registry (theme, title);

CREATE INDEX IF NOT EXISTS dataset_registry_created_idx
    ON uhi.dataset_registry (created_at DESC);

CREATE OR REPLACE FUNCTION uhi.touch_dataset_registry_updated_at()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS dataset_registry_updated_at
    ON uhi.dataset_registry;
CREATE TRIGGER dataset_registry_updated_at
    BEFORE UPDATE ON uhi.dataset_registry
    FOR EACH ROW
    EXECUTE FUNCTION uhi.touch_dataset_registry_updated_at();

ALTER TABLE uhi.dataset_registry ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "UHI published datasets are readable"
    ON uhi.dataset_registry;
CREATE POLICY "UHI published datasets are readable"
    ON uhi.dataset_registry
    FOR SELECT
    TO anon, authenticated
    USING (
        visibility = 'published'
        AND lifecycle_status = 'available'
        AND review_status = 'approved'
    );

DROP POLICY IF EXISTS "UHI platform admins manage dataset registry"
    ON uhi.dataset_registry;
CREATE POLICY "UHI platform admins manage dataset registry"
    ON uhi.dataset_registry
    FOR ALL
    TO authenticated
    USING (
        COALESCE(
            ((SELECT auth.jwt() -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    )
    WITH CHECK (
        COALESCE(
            ((SELECT auth.jwt() -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    );

DROP POLICY IF EXISTS "UHI backend manages dataset registry"
    ON uhi.dataset_registry;
CREATE POLICY "UHI backend manages dataset registry"
    ON uhi.dataset_registry
    FOR ALL
    TO uhi_app
    USING (true)
    WITH CHECK (true);

GRANT USAGE ON SCHEMA uhi TO anon, authenticated, service_role, uhi_app;
GRANT SELECT ON uhi.dataset_registry TO anon, authenticated;
GRANT ALL PRIVILEGES ON uhi.dataset_registry TO service_role, uhi_app;
REVOKE ALL ON FUNCTION uhi.touch_dataset_registry_updated_at() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION uhi.touch_dataset_registry_updated_at() TO uhi_app, service_role;
