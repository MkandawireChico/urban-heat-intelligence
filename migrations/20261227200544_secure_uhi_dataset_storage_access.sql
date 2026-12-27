-- Only platform administrators manage objects in the UHI dataset bucket.
-- Published files are readable through the published/ object prefix only.

DROP POLICY IF EXISTS "UHI platform admins upload dataset objects"
    ON storage.objects;
CREATE POLICY "UHI platform admins upload dataset objects"
    ON storage.objects
    FOR INSERT
    TO authenticated
    WITH CHECK (
        bucket_id = 'uhi-datasets'
        AND COALESCE(
            ((SELECT auth.jwt() -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    );

DROP POLICY IF EXISTS "UHI platform admins read dataset objects"
    ON storage.objects;
CREATE POLICY "UHI platform admins read dataset objects"
    ON storage.objects
    FOR SELECT
    TO authenticated
    USING (
        bucket_id = 'uhi-datasets'
        AND COALESCE(
            ((SELECT auth.jwt() -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    );

DROP POLICY IF EXISTS "UHI platform admins update dataset objects"
    ON storage.objects;
CREATE POLICY "UHI platform admins update dataset objects"
    ON storage.objects
    FOR UPDATE
    TO authenticated
    USING (
        bucket_id = 'uhi-datasets'
        AND COALESCE(
            ((SELECT auth.jwt() -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    )
    WITH CHECK (
        bucket_id = 'uhi-datasets'
        AND COALESCE(
            ((SELECT auth.jwt() -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    );

DROP POLICY IF EXISTS "UHI platform admins delete dataset objects"
    ON storage.objects;
CREATE POLICY "UHI platform admins delete dataset objects"
    ON storage.objects
    FOR DELETE
    TO authenticated
    USING (
        bucket_id = 'uhi-datasets'
        AND COALESCE(
            ((SELECT auth.jwt() -> 'app_metadata') -> 'heatadapt_roles') ? 'platform_admin',
            false
        )
    );

DROP POLICY IF EXISTS "UHI published spatial layers are readable"
    ON storage.objects;
CREATE POLICY "UHI published spatial layers are readable"
    ON storage.objects
    FOR SELECT
    TO anon, authenticated
    USING (
        bucket_id = 'uhi-datasets'
        AND name LIKE 'published/%'
    );
