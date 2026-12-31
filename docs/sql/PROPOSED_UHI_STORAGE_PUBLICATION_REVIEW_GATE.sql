-- PROPOSAL ONLY. Do not execute until the project owner approves the
-- publication-read gate and a timestamped migration is created through Supabase CLI.
--
-- FastAPI uses the anonymous publishable key to list published/<group> and
-- download matching objects. Preserve those operations, but require an exact
-- current registry row with approved scientific review.
--
-- The existing platform-admin SELECT policy remains separate and permissive.

DROP POLICY IF EXISTS "UHI published spatial layers are readable"
    ON storage.objects;

CREATE POLICY "UHI approved published spatial layers are readable"
    ON storage.objects
    FOR SELECT
    TO anon, authenticated
    USING (
        bucket_id = 'uhi-datasets'
        AND name LIKE 'published/%'
        AND storage.allow_any_operation(
            ARRAY[
                'storage.object.list',
                'storage.object.list_v2',
                'storage.object.get_authenticated',
                'object.get_authenticated_info'
            ]
        )
        AND EXISTS (
            SELECT 1
            FROM uhi.dataset_registry AS registry
            WHERE registry.bucket_id = storage.objects.bucket_id
              AND registry.object_path = storage.objects.name
              AND registry.is_current IS TRUE
              AND registry.visibility = 'published'
              AND registry.lifecycle_status = 'available'
              AND registry.review_status = 'approved'
              AND registry.data_role = 'published'
              AND registry.published_at IS NOT NULL
        )
    );

-- After an approved migration, inspect pg_policies for the new policy.
-- Test that review_required objects are denied and approved objects are
-- listable/downloadable. Confirm platform-admin access to incoming objects.
