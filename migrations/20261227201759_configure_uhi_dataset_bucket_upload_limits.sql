-- Align server-side bucket restrictions with the administrator intake UI.
-- 45 MiB leaves headroom below the Supabase Free plan's 50 MB global limit.
UPDATE storage.buckets
SET file_size_limit = 47185920,
    allowed_mime_types = ARRAY[
        'application/geo+json',
        'application/json',
        'text/json',
        'text/csv',
        'application/vnd.ms-excel',
        'text/plain',
        'image/tiff',
        'application/geotiff',
        'application/x-geotiff',
        'application/geopackage+sqlite3',
        'application/vnd.apache.parquet',
        'application/x-parquet',
        'application/zip',
        'application/x-zip-compressed',
        'application/octet-stream'
    ]::text[]
WHERE id = 'uhi-datasets';
