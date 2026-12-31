# Phase 1 Prompt 5: Supabase Storage inventory and access review

Audit date: 31 December 2026
Supabase project: `vkpurosmomfwuegsjfsz`
Bucket: `uhi-datasets`
Collection method: read-only SQL

## 1. Bucket configuration

The project has one Storage bucket, `uhi-datasets`.

| Setting | Live value |
|---|---|
| Bucket public flag | false |
| Maximum object size | 47,185,920 bytes (45 MiB) |
| Stored object bytes | 14,867,350 bytes |
| Capacity used | 31.51% |
| Versioning | Disabled |
| Lifecycle configuration | None |
| Objects | 22 |
| Archived object rows | 0 |
| Delete markers | 0 |
| Versioned rows | 0 |

Allowed MIME types include GeoJSON, JSON, CSV, plain text, GeoTIFF/TIFF, GeoPackage, Parquet, ZIP and octet-stream.

The exact object inventory and provider metadata are captured in `data/storage_inventory_snapshot.json`.

## 2. Object-to-registry reconciliation

| Measure | Result |
|---|---:|
| Storage objects | 22 |
| Registry rows | 17 |
| Registry paths matching objects | 17 |
| Registry rows without an object | 0 |
| Objects without a registry row | 5 |

All 17 registered object paths resolve to a live Storage object. No duplicate object names were found.

The five unregistered objects are:

- One deployment ZIP under `deployment/`, 12,499,813 bytes.
- Four incoming boundary copies under `incoming/boundaries/`.

Each incoming boundary copy has a corresponding published boundary object with the same recorded byte size and ETag. This is evidence of matching provider metadata, not a cryptographic byte comparison. The four incoming copies have no registry row and should not be deleted until retention and provenance are resolved.

The deployment ZIP has no registry entry. Its ETag ends in `-2`, consistent with a multipart upload. Do not treat this ETag as a SHA-256 checksum or assume it is a content hash.

## 3. Registry state

The 17 registry rows divide as follows:

| Registry state | Count |
|---|---:|
| Private, acquired, review required | 13 |
| Published, available, review required | 4 |
| Total | 17 |

Every registry row is current. No registry path is missing from Storage.

The four published entries are the city boundary, ward boundary and their two JSON metadata sidecars. Their `review_status` remains `review_required`. Published visibility is therefore not evidence of scientific approval.

## 4. Storage access control

Row-level security is enabled on both `storage.objects` and `storage.buckets`. Five policies are defined on `storage.objects`.

- Authenticated platform administrators can read, upload, update and delete objects in `uhi-datasets`, using the `app_metadata.heatadapt_roles` claim.
- Anonymous and authenticated users have a SELECT policy for object paths matching `published/%`.
- The bucket's public flag is false.

The distinction matters. The bucket is not configured as a public bucket, but the explicit object SELECT policy permits public reads for the `published/` path prefix. The remaining `incoming/` and `deployment/` paths do not match the public-read policy.

### Access-control observation

The public-read policy checks the bucket and object path prefix. It does not consult `uhi.dataset_registry.visibility` or `review_status`. The registry and Storage policy therefore operate as separate controls.

A file placed under `published/` is eligible for anonymous reads based on its path, even if its registry row is absent or still review required. Current published files are all registered, but all four remain review required. This is a publication-governance issue to resolve before expanding public spatial publication.

No policy or bucket changes were made during this audit.

## 5. Versioning and retention

Object versioning is disabled. The live object inventory contains no archived rows, delete markers or versioned rows. The bucket has no lifecycle configuration.

This means the current inventory does not provide Storage-level prior-version recovery for overwritten objects. Repository commits and independent source archives remain important provenance controls.

## 6. Byte-level verification boundary

The connected Supabase tools expose read-only SQL and project metadata, but no Storage object download action. The audit therefore verified:

- Bucket configuration.
- Object names and paths.
- Storage metadata sizes and MIME types.
- ETags and timestamps.
- Registry-to-object path matching.
- RLS state and policies.

The audit did not download object bytes. It did not independently recompute SHA-256 for Storage objects. ETags are retained as provider metadata only. Prompt 6 must perform byte-level checksum verification through a supported Storage download route or a separately supplied export.

## 7. Files added

- `data/storage_inventory_snapshot.json`
- `docs/PHASE_1_PROMPT_5_SUPABASE_STORAGE_INVENTORY.md`
- `tests/test_storage_inventory_snapshot.py`

The snapshot contains the 22 live object metadata records, the 17 registry matches, five unregistered object paths, bucket configuration, RLS policy summaries and explicit verification limitations.

## 8. Acceptance boundaries

- Read-only SQL only.
- No Storage object, bucket, policy or registry row was changed.
- No incoming boundary copy or deployment archive was deleted.
- No object was marked approved.
- No public-read policy was altered.
- No SHA-256 verification is claimed from ETags.
- Byte-level content verification remains open for Prompt 6.

## Outcome

The live Storage inventory reconciles 22 objects against 17 registry rows. All 17 registered objects exist. Five unregistered objects require retention and provenance decisions. The bucket uses 31.51% of its configured size limit. The published-prefix policy grants anonymous reads independently of registry review status, so publication governance needs attention before additional assets are exposed.
