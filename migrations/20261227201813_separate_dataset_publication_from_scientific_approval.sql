-- Keep storage publication separate from scientific review approval.
-- A file can be publicly downloadable without being certified for analysis.
ALTER TABLE uhi.dataset_registry
    DROP CONSTRAINT IF EXISTS dataset_registry_published_gate;

ALTER TABLE uhi.dataset_registry
    ADD CONSTRAINT dataset_registry_published_gate CHECK (
        visibility <> 'published'
        OR (
            data_role = 'published'
            AND lifecycle_status = 'available'
            AND published_at IS NOT NULL
            AND object_path LIKE 'published/%'
        )
    );
