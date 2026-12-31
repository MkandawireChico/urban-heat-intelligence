# Follow-up Prompt 13: Storage byte-integrity verification

Date: 31 December 2026
Audit base: `abd302015431a81007080bd239bb4609dc879ae4`

## Objective

Complete the first of four final Phase 1 closure prompts: independently verify the actual bytes of every object in the private `uhi-datasets` Storage bucket against the authoritative inventory and checksum records.

## Evidence rechecked

The Storage inventory snapshot records:
- 22 objects in the private `uhi-datasets` bucket.
- 17 objects matched to current registry rows.
- 5 objects without registry rows.
- 14,867,350 total bytes.
- 17/17 registered object sizes match Storage metadata.
- 17/17 registered filename SHA-256 prefixes match registry checksum metadata.
- 15/17 registered objects have matching checksum declarations in the runtime deployment manifest.
- Two supplementary November Sentinel-2 summaries are not in the runtime checksum manifest.
- Four incoming/published boundary pairs have matching size and ETag metadata, but byte identity is unverified.

These are metadata-level comparisons. They do not verify downloaded object content.

## Export capability check

The connected Supabase tools available in this session expose read-only SQL and project metadata, but no Storage object listing or download/export operation. The database metadata is sufficient to reconcile object names, sizes, ETags, registry rows and policies. It does not expose object byte streams.

No Storage object bytes were downloaded during this prompt. No SHA-256 result is represented as independently verified.

## Offline verifier

The repository already contains `scripts/verify_storage_export.py`. It computes SHA-256 and byte size from an exported directory and reports:
- Verified objects.
- Checksum or size mismatches.
- Missing objects.
- Present unregistered objects.
- Unexpected files.
- Unsafe paths and symlinks.

The existing test file covers hash success, mismatches, missing/unregistered objects, unexpected files, duplicate inventory paths, path traversal and symlinks. Those tests have not been executed in this session.

Run after obtaining an authorized export with the original object paths preserved:

```bash
python3 scripts/verify_storage_export.py \
  --export-dir /path/to/uhi-datasets-export \
  --output data/storage_export_byte_verification.json
```

The export must include all 22 paths in the inventory snapshot. Preserve the five unregistered objects too, so the verifier can distinguish expected unregistered content from files absent from the inventory.

## Result

**BLOCKED BY MISSING BYTE-LEVEL ACCESS.**

The code and inventory are ready for an offline verification run, but this prompt cannot truthfully close the byte-integrity requirement without the actual exported object bytes.

Required external input: an authorized export of the private `uhi-datasets` bucket, with directory paths preserved. Do not make the bucket public to obtain the export. Do not change Storage policies or registry records for this task.

## Change control

No Supabase writes, Storage mutations, policy changes, manual deployment or connected-branch update were performed during this prompt. Subsequent Vercel Git integration checks on the later working branch confirmed automatic preview builds; see the Prompt 16 acceptance report.
