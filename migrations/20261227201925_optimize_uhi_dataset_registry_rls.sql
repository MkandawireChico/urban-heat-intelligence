-- Use init-plan-safe JWT evaluation and avoid duplicate permissive SELECT policies.
DROP POLICY IF EXISTS "UHI published datasets are readable"
    ON uhi.dataset_registry;
DROP POLICY IF EXISTS "UHI platform admins manage dataset registry"
    ON uhi.dataset_registry;
DROP POLICY IF EXISTS "UHI platform admins read dataset registry"
    ON uhi.dataset_registry;
DROP POLICY IF EXISTS "UHI platform admins insert dataset registry"
    ON uhi.dataset_registry;
DROP POLICY IF EXISTS "UHI platform admins update dataset registry"
    ON uhi.dataset_registry;
DROP POLICY IF EXISTS "UHI platform admins delete dataset registry"
    ON uhi.dataset_registry;

CREATE POLICY "UHI published datasets and admins are readable"
    ON uhi.dataset_registry
    FOR SELECT
    TO anon, authenticated
    USING (
        (
            visibility = 'published'
            AND lifecycle_status = 'available'
            AND review_status = 'approved'
        )
        OR COALESCE(
            (((SELECT auth.jwt()) -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    );

CREATE POLICY "UHI platform admins insert dataset registry"
    ON uhi.dataset_registry
    FOR INSERT
    TO authenticated
    WITH CHECK (
        COALESCE(
            (((SELECT auth.jwt()) -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    );

CREATE POLICY "UHI platform admins update dataset registry"
    ON uhi.dataset_registry
    FOR UPDATE
    TO authenticated
    USING (
        COALESCE(
            (((SELECT auth.jwt()) -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    )
    WITH CHECK (
        COALESCE(
            (((SELECT auth.jwt()) -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    );

CREATE POLICY "UHI platform admins delete dataset registry"
    ON uhi.dataset_registry
    FOR DELETE
    TO authenticated
    USING (
        COALESCE(
            (((SELECT auth.jwt()) -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    );
