-- Private object storage for original, processed and published UHI datasets.
-- File-size limits inherit the Supabase project's global Storage limit.
INSERT INTO storage.buckets (id, name, public)
VALUES ('uhi-datasets', 'uhi-datasets', false)
ON CONFLICT (id) DO UPDATE
SET name = EXCLUDED.name,
    public = false;
