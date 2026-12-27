# Data directory

Keep downloaded source files out of Git unless a dataset licence explicitly permits
redistribution and the project maintainer approves the addition.

- `raw/`: immutable source downloads. Record provider, URL, retrieval date, licence,
  version and checksum before analysis.
- `interim/`: temporary cleaned or reprojected data. Regenerate from raw sources.
- `processed/`: documented analysis-ready outputs. Never overwrite source files.
- `boundaries/`: candidate administrative or study-area boundaries, with source
  metadata and a validation report.

Do not commit personal data, facility-level patient data, access tokens, or large
satellite rasters. The repository catalogue records intended sources; it does not
mean those sources have been downloaded or verified.

## Remote dataset storage

Large source files do not belong in Git. The application uses the private Supabase Storage bucket `uhi-datasets` for compact Blantyre-clipped inputs and derived data products.

- Upload new files to `incoming/<group>/` through the administrator Dataset storage workspace.
- Review provenance, licence, CRS, units, coverage and checksums before publication.
- Move only suitable files to `published/<group>/` for read-only application access.
- Do not treat publication as scientific approval or assume the website consumes a file automatically.

The current Supabase Free plan permits 1 GB total Storage and 50 MB per file. The upload interface enforces a 45 MB per-file limit. Keep full Landsat and other large source archives at their authoritative providers. See [Dataset storage and publication](../docs/DATA_STORAGE_AND_PUBLICATION.md).
