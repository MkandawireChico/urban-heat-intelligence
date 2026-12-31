# Storage publication gate and export-verifier hardening

Date: 31 December 2026
Base commit: `f0ae00bbe52b5b71a740c469b09042d05d3c706c`

## Publication policy finding

The live Storage policy permits anonymous and authenticated reads for every object under `published/`. The registry's public-read policy exposes only rows marked published, available and approved. The two access paths therefore disagree.

Migration `20261227201813_separate_dataset_publication_from_scientific_approval.sql` deliberately removed the registry CHECK constraint requiring scientific approval before publication. This keeps operational publication separate from scientific review, but the Storage read policy was not updated to enforce the same approval gate.

The FastAPI resolver uses the anonymous publishable key. It lists `published/<group>`, then downloads the selected object. The replacement policy preserves those operations for approved objects.

## Prepared policy

`docs/sql/PROPOSED_UHI_STORAGE_PUBLICATION_REVIEW_GATE.sql` replaces the path-only read policy with a registry-backed rule. It requires an exact object-path match to a current registry row with published visibility, available lifecycle, approved review status, published data role and a non-null publication timestamp.

The policy permits Storage list/list_v2 and object download/info operations, which the current API resolver needs. It leaves the platform-admin policy separate. No live policy changed. This is a proposal, not a migration.

Before application:
1. Review the policy proposal.
2. Create a timestamped migration using the Supabase CLI.
3. Run Supabase database advisors.
4. Test anonymous listing and download against an approved object.
5. Confirm anonymous listing and download are denied for a review_required object.
6. Confirm platform-admin access to incoming and published objects remains intact.

## Export verifier hardening

The offline Storage export verifier now detects:
- Extra files absent from the Storage inventory snapshot.
- Duplicate object paths in the snapshot.
- Symlinks in the export.
- Missing objects and checksum/size mismatches.

The command returns a non-zero status for unexpected export files, mismatches or missing objects. Seven tests cover checksum match, checksum/size mismatch, missing and unregistered objects, extra files, duplicate inventory paths, path traversal and symlinks. Tests were not run in this audit session.

## Limits

The Supabase connector exposes no Storage object download/export action. Independent byte-level verification of the 17 registered objects remains pending until an authorized bucket export is available.

No Supabase writes or policy changes were made. No deployment or connected-branch update occurred.
