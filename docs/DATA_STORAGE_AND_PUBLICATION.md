# Dataset storage and publication

Status: Supabase Storage bucket, access policies, 45 MiB per-object limit, MIME allowlist and dataset registry schema are provisioned through versioned migrations. The administrator intake workspace now registers uploaded files and supports a controlled import of compact repository products. FastAPI published-object retrieval is implemented. Actual files still need to be imported or uploaded, reviewed and selectively published.

## Storage location

The project uses the existing Supabase project `project_curious` in the `eu-west-1` region. Its private Storage bucket is `uhi-datasets`.

The bucket is private by default. Row-level security policies on `storage.objects` enforce the following access model:

- Platform administrators with the trusted `app_metadata.heatadapt_roles` claim containing `platform_admin` may list, upload, update, move and delete objects in this bucket.
- Anonymous and authenticated application visitors may read objects only under `published/`.
- Visitors cannot list or download objects under `incoming/`.
- The frontend uses the signed-in Supabase session. No service-role key is placed in browser code.

## Object layout

Use these prefixes:

| Prefix | Purpose | Access |
|---|---|---|
| `incoming/<group>/` | New files awaiting provenance and quality review | Platform administrators only |
| `published/<group>/` | Selected files made available for read-only application access | Public read; administrator write |

Dataset groups in the administration workspace are:

- `boundaries`
- `worldpop`
- `landsat`
- `sentinel2`
- `worldcover`
- `osm`
- `integrated`
- `other`

The upload workspace computes a SHA-256 checksum and includes it in the stored object name. It accepts GeoJSON, JSON, CSV, GeoTIFF, GeoPackage, Parquet and ZIP files. Uploads use Supabase's TUS resumable protocol in 6 MB chunks and retain the upload URL in the current browser session so interrupted transfers can resume. The frontend and bucket both enforce a 45 MiB per-object limit. The bucket also restricts MIME types to the supported geospatial, tabular, archive and generic binary formats. The API verifies the SHA-256 prefix before caching a published object. The bucket limit does not override the project's global Storage limit.

## Dataset registry

The `uhi.dataset_registry` table records dataset identity and version, provider and source citation, licence and attribution, geographic and temporal coverage, CRS, Storage bucket and object path, media type, byte size, SHA-256 checksum, lifecycle state, review state, visibility and metadata. A unique partial index enforces one current version per dataset key. Optional source fields stay null until supported by source evidence. Row-level security permits the backend application role and trusted platform administrators to manage records. Anonymous and authenticated users only read records marked as published, available and approved. The platform-admin JWT check uses a stable per-query evaluation, and public/admin read access is combined into one policy to avoid duplicate permissive SELECT policies.

The administrator intake workspace registers manual uploads and repository imports in this table. Moving an object into `published/` updates its registry path and access state. It does not set the scientific review state to approved. The source catalogue and provenance manifest remain separate records.

## Free-plan constraints

The Supabase organization is currently on the Free plan. Current included limits are:

- 1 GB Storage across the organization.
- 50 MB maximum upload size per file.
- 5 GB cached and 5 GB uncached egress per month.

See the current [Supabase Storage upload limits](https://supabase.com/docs/guides/storage/uploads/file-limits), [Storage pricing](https://supabase.com/docs/guides/storage/pricing), and [bandwidth and egress guide](https://supabase.com/docs/guides/storage/serving/bandwidth).

These limits do not support retaining the complete original Landsat scene archives. Keep original downloads in their source archives. Upload compact Blantyre-clipped assets, validated boundaries, small analysis outputs and map-ready derivatives. Do not upload a large source archive in multiple pieces to bypass the plan limit.

If future map products exceed the included storage or upload limits, move bulk object storage to a suitable S3-compatible service or upgrade the Supabase organization after reviewing its cost. Do not upgrade automatically.

## Intake and publication workflow

1. Acquire the original source from its authoritative provider. Preserve the original file, product identifier, retrieval date, licence and source version.
2. Clip or process only the required Blantyre area and bands. Keep the processing script, parameters, tool versions and input/output checksums.
3. Sign in with a platform administrator account and open the Dataset storage page under Administration.
4. Select the dataset group and upload a compact derivative, or use `Import prepared repository datasets` to copy the fixed, commit-pinned repository allowlist. Objects are placed under `incoming/<group>/` and registered with their checksum and intake metadata.
5. Review the source licence, spatial and temporal coverage, CRS, units, NoData, valid-pixel support, checksum and boundary lineage. Record the review in the project's provenance and evidence registers.
6. Use Publish only when the file is suitable for public read access. Publish moves the object to `published/<group>/`. This action changes access, not scientific approval.
7. The FastAPI service checks the published prefix when a required local file is absent. It resolves the object by its original filename suffix, downloads it to a temporary cache and then runs the existing structural and provenance checks. A storage publication does not bypass those checks.

## Controlled repository import

The administrator workspace includes an import action for 17 compact products pinned to repository commit `afc297172db9f45dfca17068b1658598cd17547f`. The allowlist includes the 2018 city and planning-area GeoJSON boundaries and sidecars, the integrated planning-area dataset, indicator readiness/profile/review JSON, Sentinel-2 NDVI planning-area summaries, WorldCover planning-area summaries, OSM area indicators and the WorldPop planning-area summary.

The importer reads the allowlisted files from the deployed API service's checked-out repository, so no GitHub token or public repository access is required. It calculates SHA-256 checksums, uploads into private `incoming/` folders and records the source repository, commit and path in `uhi.dataset_registry`. It does not import raw Landsat or Sentinel-2 raster archives, GeoTIFFs absent from the repository, or datasets not present in the allowlist. It does not publish files or approve them for scientific use. The import action requires a signed-in platform administrator.

## Important current limitation

The storage bucket, access policies and administrator upload interface are provisioned. The intake interface lists, uploads, deletes and moves files between the private intake and published prefixes.

The upload and repository-import actions create or refresh `uhi.dataset_registry` records. They do not automatically update `data/catalogue.json`, the source provenance register or analytical reports. The API now retrieves the following published products when the corresponding local file is absent:\n\n| Group | Expected filename | API use |\n|---|---|---|\n| `boundaries` | `blantyre_wards_2018.geojson` | Planning-area boundary |\n| `boundaries` | `blantyre_city_2018.geojson` | Dissolved study boundary |\n| `integrated` | `planning_area_analytical_screening.json` | Analytical screening report |\n| `integrated` | `blantyre_26_area_integrated_dataset.json` | Integrated planning-area records |\n| `integrated` | `indicator_profile.json` | Registered indicator definitions |\n| `integrated` | `indicator_review_report.json` | Indicator review state |\n| `integrated` | `analytical_readiness.json` | Comparison readiness |\n| `sentinel2` | `ndvi_20251016_planning_areas.json` | Vegetation summaries |\n| `worldcover` | `worldcover_2021_planning_areas.json` | Land-cover summaries |\n| `osm` | `blantyre_osm_context.geojson` and its `.json` sidecar | OSM geometry and provenance |\n| `osm` | `blantyre_osm_area_indicators.json` | OSM area indicators |\n\nThe storage resolver accepts the exact expected filename or the upload interface's `<sha256>-<filename>` form. Render caches retrieved objects under `/tmp/uhi-dataset-cache`; the cache is temporary and is repopulated from Supabase after a restart. Published GeoTIFFs are stored, but this integration does not yet expose raw raster tiles. A file appearing in Published is not automatically a scientific approval or a completed raster map layer.

## Security notes

- Keep source material private until licence and publication decisions are recorded.
- Never put a Supabase secret or service-role key in a `VITE_*` variable or browser bundle.
- Do not create broad anonymous read policies for the whole bucket.
- Public read access is limited to the `published/` prefix.
- The SHA-256 in an object name is an integrity aid. It does not prove source authenticity, licence compliance or scientific validity.
- Do not store household-identifiable, patient-level or otherwise sensitive records in the public prefix.


## Proposed publication review gate (not applied)

The current database separates Storage publication from scientific approval. The published-prefix policy therefore grants reads based on the path alone. The Phase 1 audit found four published boundary objects whose registry rows are still `review_required`.

A policy replacement is prepared at `docs/sql/PROPOSED_UHI_STORAGE_PUBLICATION_REVIEW_GATE.sql`. The proposal requires an exact current registry row matching the Storage object path, with `visibility = published`, `lifecycle_status = available`, `review_status = approved`, `data_role = published` and a non-null publication timestamp.

The policy preserves the FastAPI resolver's required anonymous Storage operations: list/list_v2 and authenticated object download/info. This is necessary because `src/heatadapt/api.py` first lists `published/<group>` and then downloads the matching object. The existing platform-admin read policy remains separate.

The proposal is not applied and is not a Supabase migration. Before application, review the SQL, create a timestamped migration through the Supabase CLI, run database advisors, and test anonymous access against both a review_required object and an approved object.
