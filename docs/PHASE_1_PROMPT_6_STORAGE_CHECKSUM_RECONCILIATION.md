# Phase 1 Prompt 6: Storage checksum and manifest reconciliation

Audit date: 31 December 2026
Project: `vkpurosmomfwuegsjfsz`
Bucket: `uhi-datasets`

## 1. Verification result

The live Storage inventory contains 22 objects, of which 17 have registry rows. All 17 registered objects pass two metadata checks:

- Storage metadata size equals the registry file size.
- The 64-character SHA-256 prefix in the object filename equals the registry SHA-256 field.

These checks establish consistency between recorded metadata fields. They do not establish byte-level integrity.

| Check | Result |
|---|---:|
| Registered Storage objects | 17 |
| Matching Storage metadata sizes | 17 |
| Filename hash prefixes matching registry SHA-256 | 17 |
| Runtime manifest checksums matching registry SHA-256 | 15 |
| Registered artifacts absent from runtime manifest | 2 |
| Storage byte streams independently hashed | 0 |
| Byte-level checks still pending | 17 |

## 2. Runtime manifest gaps

The deployment manifest contains 40 runtime file checksum declarations and 6 processing-input declarations.

Two registered Sentinel-2 summary artifacts have no entry in `runtime_files`:

- `sentinel2:ndvi_20251102_planning_areas.json`
- `sentinel2:ndvi_20251128_planning_areas.json`

The other 15 registered artifacts have a corresponding source-repository path in the runtime manifest, and the manifest checksum equals the registry checksum. This is a comparison of declarations, not a fresh hash of repository bytes.

These two November artifacts were not part of the current 15-indicator manifest, but they are present in Storage and the registry. Their omission from the runtime manifest should be an explicit retention/deployment decision, not an accidental omission.

## 3. Unregistered objects

Five Storage objects have no registry row:

- Four incoming boundary copies. Each has a published counterpart with matching size and ETag. Byte identity remains unverified.
- One deployment ZIP of 12,499,813 bytes. No registry checksum is recorded. Its multipart ETag is not a SHA-256 checksum.

Do not delete or overwrite these objects until retention, provenance and deployment-archive ownership are established.

## 4. Byte-level verification boundary

No Storage download operation is exposed through the connected Supabase tools. No object bytes were downloaded, and no SHA-256 value was independently recomputed for Storage.

The object filename prefix, registry checksum and Storage size are separate metadata claims. Matching claims do not prove the bytes are intact. The report records byte-level status as pending for all 17 registered objects.

A repeatable local verifier is included at `scripts/verify_storage_export.py`. Export the bucket with object paths preserved, then run:

```bash
python scripts/verify_storage_export.py --export-dir /path/to/uhi-datasets-export
```

The verifier computes SHA-256 and byte size from each exported object. It reports missing files, checksum mismatches and size mismatches. It does not upload, delete or modify Supabase objects.

## 5. Acceptance status

- Metadata size reconciliation: 17/17 pass.
- Registry checksum versus filename prefix: 17/17 pass.
- Registry checksum versus runtime manifest declaration: 15 pass, 2 absent.
- Actual Storage byte checksum: pending for all 17 registered objects.
- Unregistered objects: 5 require retention/provenance decisions.
- Supabase: read-only. No bucket, object, policy or registry changes.
- Deployment and connected branch: unchanged.
- Tests: added, not run in this audit session.

## Outcome

The registry, object metadata and hash-prefixed naming convention are internally consistent for all 17 registered objects. Two registered November Sentinel-2 summaries are missing from the runtime manifest. Byte-level verification remains open until an authorized Storage export is available.
