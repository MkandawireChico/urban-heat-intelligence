-- Remove privileges that are unnecessary for the application role.
-- TRUNCATE is not governed by row-level security, so it must not be granted
-- to the runtime role. REFERENCES and TRIGGER are also not required by the
-- application data-access layer.

REVOKE TRUNCATE, REFERENCES, TRIGGER
    ON TABLE uhi.dataset_registry
    FROM uhi_app;
