-- Keep exactly one current version for each stable dataset key.
DROP INDEX IF EXISTS uhi.dataset_registry_key_current_idx;
CREATE UNIQUE INDEX dataset_registry_key_current_idx
    ON uhi.dataset_registry (dataset_key)
    WHERE is_current = true;
