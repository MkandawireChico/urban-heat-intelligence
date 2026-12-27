# Dataset storage and publication

Status: Supabase Storage bucket provisioned; application intake workspace implemented. Dataset-to-map serving and scientific publication checks remain separate delivery steps.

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

The upload workspace computes a SHA-256 checksum and includes it in the stored object name. It accepts GeoJSON, JSON, CSV, GeoTIFF, GeoPackage, Parquet and ZIP files. The current interface caps each file at 45 MB to leave headroom below the Supabase Free plan's 50 MB maximum.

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
4. Select the dataset group and upload the compact derivative. The object is placed under `incoming/<group>/`.
5. Review the source licence, spatial and temporal coverage, CRS, units, NoData, valid-pixel support, checksum and boundary lineage. Record the review in the project's provenance and evidence registers.
6. Use Publish only when the file is suitable for public read access. Publish moves the object to `published/<group>/`. This action changes access, not scientific approval.
7. Connect a published object to its API endpoint and map layer only after its schema, provenance and analytical suitability checks pass.

## Important current limitation

The storage bucket, access policies and administrator upload interface are provisioned. The intake interface lists, uploads, deletes and moves files between the private intake and published prefixes.

The current upload action does not automatically update `data/catalogue.json`, the source provenance register, analytical reports or the map endpoints. A file appearing in Published does not mean the website already uses it. API integration, per-dataset manifests, and scientific review remain separate steps.

## Security notes

- Keep source material private until licence and publication decisions are recorded.
- Never put a Supabase secret or service-role key in a `VITE_*` variable or browser bundle.
- Do not create broad anonymous read policies for the whole bucket.
- Public read access is limited to the `published/` prefix.
- The SHA-256 in an object name is an integrity aid. It does not prove source authenticity, licence compliance or scientific validity.
- Do not store household-identifiable, patient-level or otherwise sensitive records in the public prefix.
