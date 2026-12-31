# Phase 1 Prompt 6: Storage checksum and manifest reconciliation

Audit date: 31 December 2026
Project: `vkpurosmomfwuegsjfsz`
Bucket: `uhi-datasets`

## Verification result

The live Storage inventory contains 22 objects, of which 17 have registry rows. All 17 registered objects pass two metadata checks: Storage metadata size equals registry file size, and the SHA-256 prefix in each object filename equals the registry SHA-256 field. These checks establish metadata consistency, not byte-level integrity.

| Check | Result |
|---|---:|
| Registered Storage objects | 17 |
| Matching metadata sizes | 17 |
| Filename hash prefixes matching registry SHA-256 | 17 |
| Runtime manifest checksums matching registry declarations | 15 |
| Supplementary Sentinel-2 summaries outside runtime manifest | 2 |
| Storage byte streams independently hashed in this audit | 0 |
| Registered Storage byte checks pending | 17 |

## Runtime manifest scope

Two registered Sentinel-2 summaries are outside `runtime_files`: 2025-11-02 and 2025-11-28. This is a scope difference, not an automatic deployment defect. The current integrated 26-area dataset uses the 2025-09-04 and 2025-10-16 summaries. Deployment provisioning rebuilds those two NDVI summaries. The separate repository import allowlist includes all four summaries for private Storage intake.

The other 15 registered artifacts have source-repository paths in the runtime manifest, and each manifest checksum equals its registry checksum. This compares declarations. It is not a fresh hash of repository bytes.

## Deployment archive

The unregistered deployment ZIP has separate checksum evidence in `docs/DEPLOYMENT_DATA_PROVISIONING.md`:

- SHA-256: `a2268cb20946b1911342d6e5f6d04bf5626bb781194cb3ac90d87cbaa1bdcd27`.
- Storage metadata size: 12,499,813 bytes.
- The documentation records an independent download and checksum verification on 28 December 2026.

The object-name digest matches the documented checksum. This audit did not download the ZIP again. The prior verification is historical evidence, not a fresh byte-level result. The ZIP has no registry row.

## Byte-level verification boundary

No Storage download operation is exposed through the connected Supabase tools. No object bytes were downloaded during this audit. SHA-256 verification remains pending for all 17 registered objects.

A repeatable local verifier is included at `scripts/verify_storage_export.py`. Export the bucket with object paths preserved, then run:

```bash
python scripts/verify_storage_export.py --export-dir /path/to/uhi-datasets-export
```

The verifier computes SHA-256 and byte size for each exported object. It reports missing files and checksum or size mismatches. It does not upload, delete or modify Supabase objects.

## Acceptance status

- Metadata size reconciliation: 17/17 pass.
- Registry checksum versus filename prefix: 17/17 pass.
- Registry checksum versus runtime manifest declaration: 15 match; 2 supplementary November summaries are outside the runtime manifest.
- Actual Storage byte checksum: pending for all 17 registered objects.
- Four incoming boundary copies require retention decisions.
- Deployment ZIP has a documented prior checksum verification, but no registry row.
- Supabase: read-only. No bucket, object, policy or registry changes.
- Tests: added, not run in this audit session.

