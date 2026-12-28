# OSM Gzip Integration and Test-Suite Audit

Audit date: 28 December 2026
Repository: `MkandawireChico/urban-heat-intelligence`
Branch: `redesign/blue-interface-foundation`
Commit at audit: `afc2971` (`Prepare Urban Heat Intelligence for full system delivery`)

## 1. Executive summary

**Recommendation: NOT READY FOR COMMIT.**

> **Status note:** This was the initial audit snapshot. Section 16 records the
> remediation and current verification results, and supersedes earlier test,
> lint, memory and deployment conclusions where they differ.

The focused OSM endpoint suite passes all six tests. The compressed extract is locally present, its decompressed SHA-256 matches the sidecar, and the active study-boundary checksum matches the sidecar. The handler retains `review_required`, attribution, licence, snapshot/provenance fields and limitations. The shared `_file_sha256()` function is unchanged.

The gzip implementation is not fully robust:

- It decompresses the archive twice per request: once to parse JSON and again to calculate the uncompressed digest.
- A malformed deflate stream raises `zlib.error`, which is not handled by the endpoint and can produce HTTP 500. This was reproduced.
- A syntactically valid sidecar whose top-level JSON value is not an object raises `AttributeError` instead of a controlled 4xx response. This was reproduced.
- Geometry validation checks the FeatureCollection envelope and feature count, but not every Feature or geometry.
- The sidecar checksum is calculated and returned, not checked against an independent trusted digest.

A fresh full-suite run produced **820 passed, 38 failed, 851 warnings**. None of the 38 failures is in the gzip endpoint tests. The current tracked diff is confined to the gzip implementation in `src/heatadapt/api.py` and the OSM API tests; the rest of the failures concern unchanged areas, test fixture contracts, unavailable data/configuration, or shared state. A clean-baseline suite was not run, so the report does not claim temporal pre-existence where it cannot be proved.

Full Ruff still reports **258 E501 errors**. `mypy` could not run because it is not installed in the active Python environment. The frontend build passes, with a large-chunk warning.

The compressed data and sidecar are ignored by Git (`data/raw/`), are not tracked, and no deployment manifest or in-repository fetch step was found. Consequently, the default path is **not shown to exist in a Render deployment**. Repository documentation from earlier dates reports a Free Render service with no persistent disk, but the live provider configuration was not accessed during this audit. Current Render documentation says Free web services have 512 MB RAM, no persistent disk and an ephemeral filesystem. A 204 MB JSON document parsed and serialized in one request is a material memory and latency risk on that plan; actual peak memory was not measured.

No source fixes, data edits, staging, commits, pushes, resets, branch changes or deployment actions were performed for this audit. This report is the only file created for the audit; generated runtime files were left untouched.

## 2. Scope and methodology

Inspected the current OSM API diff, `get_osm_context_extract_path()`, `_osm_context_extract_sha256()`, `get_osm_context_extract()`, `/api/v1/osm-context-geometry`, `_file_sha256()`, the six focused tests, source sidecar, data ignore/tracking status, repository deployment documentation, test output and static-analysis configuration.

Commands/checks performed:

```text
pytest -q tests/test_osm_context_api.py
pytest -q --tb=long > /tmp/uhi-full-suite-audit.log 2>&1
ruff check .
ruff check --select I src/heatadapt/api.py tests/test_osm_context_api.py
python3 -m compileall -q src/heatadapt/api.py tests/test_osm_context_api.py
git diff --check
mypy src/heatadapt/api.py
npm --prefix web run build
```

The full test log is `/tmp/uhi-full-suite-audit.log`; the Ruff log is `/tmp/uhi-ruff-audit.log`. The `mypy` command failed to start because `mypy` is not installed (`No module named mypy`).

The branch tip is `afc2971`; `git diff --name-only HEAD` showed only `src/heatadapt/api.py` and `tests/test_osm_context_api.py` before this report was created. Those changes are uncommitted. The current diff does not include unrelated modules responsible for the other test failures. This establishes that those failures are not caused by the present gzip diff, but a separate clean-HEAD test run was not performed.

Read-only inspection confirmed generated files in `data/decision_log.sqlite3`, `data/monitoring_evidence/`, and `data/intake/`. They were not changed or removed. The `data/intake/uploads/artifacts/metadata-geotiff.json` runtime manifest is present and explains the `metadata-geotiff` duplicate conflict noted below.

## 3. Current implementation assessment

The default path is:

```text
<project root>/data/raw/blantyre_osm_context.geojson.gz
```

`HEATADAPT_OSM_CONTEXT_EXTRACT_PATH` overrides it. The code selects gzip handling when `Path.suffix == ".gz"` and otherwise reads the path as uncompressed text/binary data.

For `blantyre_osm_context.geojson.gz`, the sidecar resolver removes the final `.gz` and appends `.json`, resulting in `blantyre_osm_context.geojson.json`. For uncompressed `blantyre_osm_context.geojson`, the path is also `blantyre_osm_context.geojson.json`.

The endpoint:

1. Requires the extract, sidecar and active study boundary to exist.
2. Parses the sidecar and JSON document.
3. Computes the SHA-256 of the uncompressed content.
4. Checks the record type, pending-review status, attribution, licence, provisional-boundary status and extract checksum.
5. Compares the sidecar boundary checksum with the active study-boundary checksum.
6. Requires a FeatureCollection object, a list-valued `features` field and a feature count equal to `results.features_written`.
7. Returns `status: review_required` and provenance/limitations.

The focused gzip success test exercises gzip parsing and the `.geojson.json` sidecar convention through the successful response. The checksum-mismatch test exercises a compressed but valid JSON payload whose uncompressed bytes disagree with the unchanged sidecar digest.

The test fixtures were corrected to patch `get_study_boundary_path()`, the resolver actually called by the endpoint. The original fixture patched `get_boundary_path()`, which is a different resolver. The fixture sidecar remains `osm.geojson.json`.

## 4. Gzip integrity and checksum verification

### Verified local data

| File | Size | SHA-256 |
| --- | ---: | --- |
| `data/raw/blantyre_osm_context.geojson` | 204,374,202 bytes | `43a942438268325c9b43c8551186dc4a1d9293cc21260b5ff463a96f33a4a9f5` |
| `data/raw/blantyre_osm_context.geojson.gz` | 12,422,806 bytes | `dcde81000c030a06bb4a8e68a7c1ab28091e4f7dc26283b3827e3f297a1515cd` |
| `data/raw/blantyre_osm_context.geojson.json` | 5,329 bytes | `836e065d44dcd774801d89b53853868f8512919ee96c1870e4c1bc1b1e9a65dc` |

`gzip -cd data/raw/blantyre_osm_context.geojson.gz | shasum -a 256` returned the same digest as the original uncompressed file and the sidecar’s `results.output_sha256`.

The active resolver points to `data/boundaries/processed/blantyre_city_2018.geojson`. Its SHA-256 was `b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73`, matching the sidecar’s `source.boundary_sha256`.

The helper `_file_sha256()` is unchanged in the current diff. It continues to hash raw file bytes; the OSM-specific helper hashes the decompressed byte stream.

### Confirmed error-handling defects

- **Malformed deflate stream:** A local probe passed gzip magic/header bytes followed by invalid deflate data. Reading it raised `zlib.error`. The endpoint catches `OSError`, `EOFError` and `json.JSONDecodeError`, but not `zlib.error`; this exception is not a subclass of those caught types. The endpoint can therefore turn malformed compressed input into an unhandled 500.
- **Non-object sidecar:** A sidecar containing valid JSON `[]` parses successfully, then `metadata.get(...)` raises `AttributeError`. The endpoint does not reject the envelope as a 422 before dereferencing it.
- Other exception-shaped inputs need coverage: invalid UTF-8, nested `source`/`results` values of the wrong type, and malformed individual GeoJSON features/geometries.

### Checksum semantics and limitations

- The uncompressed content checksum is compared with the digest in the sidecar. This verifies consistency between those two files, not the authenticity of the source or sidecar.
- The API calculates `osm_metadata_sha256` and returns it. There is no independent expected sidecar digest or signature against which this value is checked.
- The active boundary checksum is independently compared and is checked against the exact currently configured study boundary.
- A checksum match does not establish feature completeness, positional accuracy, legal boundary authority or scientific suitability.

## 5. Focused OSM test results

`pytest -q tests/test_osm_context_api.py`:

```text
6 passed in 0.05s
```

The six cases cover:

1. Uncompressed extract with provenance.
2. Stale boundary rejection.
3. Uncompressed checksum mismatch rejection.
4. Missing extract rejection.
5. Successful gzip extract with expected feature and `review_required` status.
6. Gzip checksum mismatch with the sidecar left unchanged.

Coverage gaps (recommendations only; no tests were added in this audit):

- Assert the returned uncompressed SHA-256, metadata SHA-256, active boundary hash, timestamp, category counts, attribution, licence and limitations explicitly in the gzip success test.
- Exercise `HEATADAPT_OSM_CONTEXT_EXTRACT_PATH` itself rather than only monkeypatching the path helper.
- Invalid gzip header, invalid deflate data and truncated gzip footer.
- Invalid UTF-8 and malformed JSON.
- Non-object sidecar and wrong-type nested `source`/`results`.
- Wrong attribution, licence, status, missing/invalid timestamp and missing category counts.
- Feature-count mismatch, malformed Feature objects and malformed geometries.
- Environment override for the uncompressed `.geojson` path.
- Oversized/decompression-bomb guard behavior, if the path can ever reference untrusted input.

The current gzip checksum test changes the uncompressed bytes and recompresses valid JSON; it tests digest mismatch, not a structurally corrupted gzip member.

## 6. Full test-suite results

Fresh command:

```text
pytest -q --tb=long
```

Result:

```text
38 failed, 820 passed, 851 warnings in 4.63s
```

This supersedes the earlier 37-failure/821-pass run. The current extra failure is `tests/test_api.py::test_geotiff_inspection_records_actual_raster_metadata`: it gets 409 because a prior run left `data/intake/uploads/artifacts/metadata-geotiff.json`. The test uses the default persistent intake directory rather than an isolated `tmp_path`. This is direct evidence of test-order/shared-state contamination.

No test failure is in `tests/test_osm_context_api.py`. All 38 listed failures are unrelated to the gzip handler’s changed function block; the OSM area-indicator failures concern a separate ingestion/CSV path and are described individually below. No clean baseline run was performed, so classification below distinguishes confirmed current causes from unverified historical status.

## 7. Detailed analysis of all 38 failures

Categories follow the requested scheme: **B** = confirmed current application/test defect outside the gzip diff; **D** = environment/configuration; **E** = unavailable data; **F** = shared-state/test-order; **G** = unresolved cause despite evidence. None is classified **A** (gzip regression) or **C** (external network failure).

| # | Exact failing test | Observed assertion/exception and evidence | Class / gzip relation | Recommended correction |
|---:|---|---|---|---|
| 1 | `tests/test_api.py::test_source_provenance_register_exposes_missing_lineage_without_inference` | GET returned 422. Direct response says `SourceProvenanceEntry` rejects 27 extra fields (e.g. `provider`, `source_catalogue_url`, `doi`) in the actual provenance manifest. The model uses `extra="forbid"`. | **B**; not gzip. Current manifest/model schema mismatch. | Reconcile the manifest schema and Pydantic model; retain explicit-field validation without rejecting the documented source fields. |
| 2 | `tests/test_api.py::test_source_provenance_rejects_blank_metadata_values` | Expected 422, got 200 for `source_version: "   "`. `min_length=1` accepts whitespace; no trim/nonblank validator rejects it. | **B**; not gzip. | Add whitespace-aware field validation or normalize before validation; test all text fields that must be nonblank. |
| 3 | `tests/test_api.py::test_geojson_intake_rejects_blank_source_version` | Expected 422, got 200. Handler trims the source version into `""` but does not check it before persisting/returning. | **B**; not gzip. | Reject whitespace-only source version before writing either object or manifest. |
| 4 | `tests/test_api.py::test_sentinel2_ndvi_table_profile_checks_ranges_and_pixel_support` | Report is correctly held, but the failing check is `ndvi_range_or_quantile_order`; test expects `invalid_ndvi_values_or_counts`. The out-of-range value 1.4 is categorized as a range failure. | **B**; not gzip. | Align test expectation with the check taxonomy, or revise taxonomy only if the product contract requires a different name. |
| 5 | `tests/test_api.py::test_geotiff_inspection_records_actual_raster_metadata` | Expected 201, got 409. A prior run left `data/intake/uploads/artifacts/metadata-geotiff.json`; test does not redirect the default storage path. | **F**; not gzip. | Isolate this test’s intake directory with `tmp_path`; avoid deleting the existing runtime artifact. |
| 6 | `tests/test_api.py::test_worldcover_raster_pixel_screening_rejects_undocumented_class_code` | NumPy 2.5.5 raises `OverflowError: Python integer 999 out of bounds for uint8` while constructing the fixture. The test intends to encode an undocumented value in an 8-bit raster. | **D**; not gzip. | Use a representable TIFF dtype for the test’s intended invalid code, or construct bytes/pixels in a NumPy-version-independent way. |
| 7 | `tests/test_api.py::test_artifact_intake_compares_only_verified_rasters_with_same_boundary` | Expected reviewer subject string `independent-approver`; event contains UUID `33333333-3333-4333-8333-333333333333`, the subject used by the verified test identity. | **B**; not gzip. | Assert the identity’s actual subject, or change the fake identity only if that alias is the intended contract. |
| 8 | `tests/test_api.py::test_supabase_identity_uses_verified_app_metadata_not_user_metadata` | Identity verification attempts `get_account_state()` and raises `AdminGovernanceUnavailable`; API returns 503 because administrator governance PostgreSQL persistence is unavailable in this test environment. | **D**; not gzip. | Mock/configure the governance persistence boundary for this test; do not make privileged identity checks silently succeed without durable state. |
| 9 | `tests/test_api.py::test_reviewer_admin_role_assignment_preserves_metadata_and_records_audit` | Test setup raises `AttributeError`: `heatadapt.api` has no `ADMIN_ROLE_AUDIT_PATH`. Current implementation uses the administrator governance store, not this expected file-path interface. | **B**; not gzip. | Update the test to mock the current audit-store interface, or restore a file-backed adapter only if that is still the specified architecture. |
| 10 | `tests/test_api.py::test_reviewer_admin_rejects_self_role_change` | Expected 409, got 503 while durable administrator/governance state is unavailable. The route’s prerequisite audit/state work occurs before reaching the self-change response. | **D**; not gzip. | Provide a deterministic governance-store fixture; separately consider whether a self-target check can safely precede external persistence reads. |
| 11 | `tests/test_api.py::test_reviewer_role_audit_detects_tampering` | Raises HTTP 503 because current administrator account state cannot be verified without governance persistence. | **D**; not gzip. | Test tamper detection against an explicitly configured store or mocked persistence boundary. |
| 12 | `tests/test_api.py::test_supabase_identity_recognizes_platform_admin_only_from_app_metadata` | Fails while verifying privileged identity because governance account-state persistence is unavailable. | **D**; not gzip. | Provide the same store fixture as required by the identity verifier; preserve the distinction between app metadata and user metadata. |
| 13 | `tests/test_landsat_download.py::test_downloads_assets_and_never_persists_signature_tokens` | Preflight raises `Scene is missing required asset hrefs: mtl.json`; the shared `SCENE` fixture contains only four assets while default `REQUIRED_ASSETS` contains five. | **B**; not gzip. | Update the valid scene fixture with an MTL href or request an explicit asset-key subset if the test intentionally omits MTL. |
| 14 | `tests/test_landsat_download.py::test_rejects_non_tiff_asset` | Same missing-MTL preflight occurs before the mocked HTTP response; expected “valid TIFF signature” is never reached. | **B**; not gzip. | Fix the fixture first so the intended TIFF validation branch is exercised. |
| 15 | `tests/test_landsat_download.py::test_refuses_existing_scene_directory_without_force` | Same missing-MTL preflight occurs before the existing-output-directory check. | **B**; not gzip. | Supply required assets or move the destination check earlier if that ordering is the intended API contract. |
| 16 | `tests/test_landsat_processing.py::test_processing_converts_temperature_and_masks_pixel_qa` | Rasterio/GDAL rejects output tile width 2: `RasterBlockError: The height and width of TIFF dataset blocks must be multiples of 16`. Output profile copies small source block dimensions and sets `tiled=True`. | **B**; not gzip. | Normalize block dimensions to legal multiples of 16 or disable tiling for small grids; cover tiny and normal rasters. |
| 17 | `tests/test_landsat_processing.py::test_processing_records_input_checksums` | Same illegal tile block dimensions while opening output. | **B**; not gzip. | Same fix and regression coverage as #16. |
| 18 | `tests/test_monitoring.py::test_monitoring_evidence_snapshot_requires_decision_version` | Regex expects “requires a versioned decision reference”; implementation raises “decision_source_version must be non-empty text.” Both reject the missing version, but the message contract differs. | **B**; not gzip. | Align message and test contract; retain the validation. |
| 19 | `tests/test_monitoring_evidence.py::test_evidence_backup_holds_metadata_writer_lock_across_object_copy` | Monkeypatched `inspect_writer_lock(source, target, **kwargs)` is recursively called by Python 3.14 `shutil.copytree` with seven positional arguments; test wrapper raises `TypeError`. | **D**; not gzip. | Make the wrapper accept and forward `*args, **kwargs`, preserving the lock observation. |
| 20 | `tests/test_osm_area_indicators.py::test_osm_area_indicators_calculate_building_road_and_amenity_metrics` | `ValueError: Planning area A extends beyond the OSM study boundary`. The production validation explicitly rejects areas outside the OSM clip boundary; the test fixture’s geometries/boundary do not satisfy that check. | **G**; not the gzip geometry route. | Inspect/align the fixture’s exact study boundary and planning-area polygons. Do not relax the containment guard without a domain justification. |
| 21 | `tests/test_osm_area_indicators_api.py::test_osm_indicator_csv_includes_attribution_and_structured_columns` | Starlette TestClient raises `UnicodeDecodeError` decoding response headers because API sends `X-OSM-Attribution: © OpenStreetMap contributors` as non-ASCII header bytes. | **B**; separate CSV route, not gzip. | Use an ASCII-safe header value (keep exact attribution in the response body/CSV) or a standards-compliant encoded representation. |
| 22 | `tests/test_planning_area_integration.py::test_compile_integrated_dataset_joins_all_real_sources` | `FileNotFoundError` lists missing processed Sentinel-2 NDVI (September and October) and WorldCover CSV inputs. | **E**; not gzip. | Supply the required processed datasets or skip/mark this integration test when those external artifacts are intentionally absent. |
| 23 | `tests/test_planning_auth.py::test_reviewer_role_update_rejects_suspended_target` | Expected 409, got 503 because durable governance/audit storage is unavailable before the target suspension outcome can be returned. | **D**; not gzip. | Add a store fixture; preserve fail-closed behavior when the administrator status cannot be verified. |
| 24 | `tests/test_planning_auth.py::test_recovery_rechecks_current_email_and_privileged_roles_before_password_update` | Expects two account-state reads but observes one; the test’s fake current account is rejected on the first role/state validation, so the later check is not reached. | **B**; not gzip. | Assert the security outcome and required revalidation sequence rather than a fixed count if early rejection is intentional; otherwise adjust the implementation and test together. |
| 25 | `tests/test_planning_auth.py::test_invitation_acceptance_holds_shared_governance_lock_during_auth_update` | `_digest_token()` rejects fixture token `"invitation-token"` because tokens shorter than 32 characters are invalid. | **B**; not gzip. | Use a valid-length test token; do not weaken the token-length guard. |
| 26 | `tests/test_planning_auth.py::test_succession_execution_rechecks_both_approvers_current_authority[roles1-active-False-409]` | Validation rejects the first approver immediately; test nevertheless expects an Auth lookup for both approvers. | **B**; not gzip. | Decide whether fail-fast is the intended policy. Test that an invalid approver prevents execution without requiring an unnecessary second network lookup. |
| 27 | `tests/test_planning_auth.py::test_succession_execution_rechecks_both_approvers_current_authority[roles2-suspended-False-409]` | Same fail-fast lookup-count assertion as #26 for a suspended account. | **B**; not gzip. | Same correction as #26. |
| 28 | `tests/test_planning_auth.py::test_succession_execution_rechecks_both_approvers_current_authority[roles3-active-True-409]` | Same fail-fast lookup-count assertion as #26 for a banned account. | **B**; not gzip. | Same correction as #26. |
| 29 | `tests/test_planning_auth.py::test_recovery_creation_revalidates_request_after_shared_lock` | `_digest_token()` rejects fixture token `"one-time-test-token"` because it is below the 32-character minimum. | **B**; not gzip. | Use a valid-length token in the fixture. |
| 30 | `tests/test_planning_auth.py::test_invitation_transition_revalidates_actor_after_shared_lock` | Fake row reports current status `revoked`, but transition logic only allows current `pending` (or `expired` for resend); correct conflict is raised. | **B**; not gzip. | Make fake database state eligible for the requested transition, or assert the conflict for this state. |
| 31 | `tests/test_planning_auth.py::test_invitation_creation_revalidates_actor_after_shared_lock` | `_digest_token()` rejects fixture token `"one-time-invitation-token"` because it is below the 32-character minimum. | **B**; not gzip. | Use a valid-length token in the fixture. |
| 32 | `tests/test_planning_auth.py::test_recovery_transition_revalidates_actor_after_shared_lock` | Fake row reports current status `revoked`, while transition logic permits only `pending` or `verified`; correct conflict is raised. | **B**; not gzip. | Make the fake state eligible or assert the conflict. |
| 33 | `tests/test_prepare_world_bank_boundary.py::test_boundary_preparation_refuses_to_overwrite` | Regex expects “already exists”; actual error says “outputs already exist”. The operation correctly refuses overwrite. | **B**; not gzip. | Make wording and regex agree; no destructive overwrite behavior should be weakened. |
| 34 | `tests/test_residential_geography.py::test_geographic_review_rejects_boundary_checksum_mismatch` | Regex expects lowercase “boundary GeoJSON checksum”; actual message begins “Boundary GeoJSON checksum…”. The expected rejection occurs. | **B**; not gzip. | Make the assertion case-insensitive or align message wording. |
| 35 | `tests/test_sentinel2.py::test_sentinel2_discovery_marks_missing_ndvi_assets` | Test expects only `["B04"]`; implementation also reports missing `SCL`, which is required for NDVI processing and appears in `missing_ndvi_assets`. | **B**; not gzip. | Clarify whether the field means missing NDVI pair assets or all processing assets; align the field name/contract and test. |
| 36 | `tests/test_sentinel2.py::test_sentinel2_discovery_rejects_multi_feature_boundary` | Test mutates boundary GeoJSON but leaves its checksum sidecar unchanged. The checksum guard fails first, so “one dissolved” is never reached. | **B**; not gzip. | Update the sidecar checksum in the fixture after mutation to exercise the intended geometry validation. |
| 37 | `tests/test_worldcover_indicators_api.py::test_worldcover_csv_exports_all_classes_and_guards_formula_ids` | Same non-ASCII `©` response-header decode failure as #21, from WorldCover’s attribution header. | **B**; not gzip. | Use ASCII-safe header encoding while preserving attribution in content. |
| 38 | `tests/test_worldcover_processing.py::test_worldcover_clip_mosaics_verified_tile_and_writes_profile` | Rasterio/GDAL rejects `TileWidth=2`; a tiny source grid/block profile is reused with tiled output. | **B**; not gzip. | Normalize or disable tile dimensions for small output grids and add tiny-raster coverage. |

### Failure classification totals

This is a root-cause grouping, so one test can have both a code/test-contract issue and an environment precondition:

- **A — gzip regression:** 0 confirmed.
- **B — current code/test contract or implementation defect outside gzip diff:** majority of failures listed above.
- **C — external service/network failure:** 0 confirmed in this run.
- **D — environment/configuration:** governance PostgreSQL unavailable, Python/NumPy/Rasterio compatibility behavior.
- **E — missing processed data:** planning-area integration inputs.
- **F — shared state:** GeoTIFF intake test collided with persisted `data/intake` artifact.
- **G — insufficient evidence:** OSM area-indicator fixture/boundary mismatch; strict geometry guard is confirmed but correctness of that fixture against the intended boundary was not established.

## 8. Performance and memory assessment

### Measured facts

- Compressed input: 12,422,806 bytes.
- Decompressed GeoJSON: 204,374,202 bytes.
- Expansion ratio: approximately **16.45:1**.
- Sidecar says 198,545 features written. Supplied dataset facts report 233,492 elements received and 16 acquisition batches.
- No request latency, peak RSS, serialization time or Render runtime measurement was taken.

### Code-path assessment

For each GET request, the handler:

1. Opens/decompresses the gzip archive via `json.load()` and materializes the full JSON object.
2. Reopens/decompresses the same archive via `_osm_context_extract_sha256()` to calculate the uncompressed digest.
3. Returns all features; FastAPI then encodes the complete response.

Thus the archive is decompressed twice per request. There is no cache or response streaming/pagination in this endpoint. The transfer response is not explicitly gzip-compressed by this implementation.

### Estimate and risk

The 204 MB JSON input is a lower bound on byte volume, not on peak process memory. Python dictionaries, lists, strings, coordinate floats and a serialized response buffer can use several times the input size. A plausible peak can exceed 512 MB, but this was **not measured** and should not be stated as a benchmark. Parsing and hashing also consume CPU; the current Render Free plan documented by Render is 0.1 CPU and 512 MB RAM.

Risk is credible: a large parse can be slow, allocate substantial memory and produce a very large response on a low-memory instance. Request timeout behavior for the actual deployed service was not verified. Better options include pre-validation at build/startup with cached parsed data, bounded query/pagination or a map-tile endpoint, and static/object-storage delivery with client-side view bounds. Avoid caching the full object until actual memory measurements establish capacity.

## 9. Render deployment and data-distribution assessment

### Repository evidence

- `.gitignore` ignores all of `data/raw/`.
- `git ls-files 'data/raw/*'` returned no tracked files.
- `git check-ignore -v` confirmed the `.geojson.gz` and `.geojson.json` are ignored.
- No checked-in `render.yaml`, Dockerfile or Procfile was found.
- No build/start step in the inspected repository downloads this dataset.
- `get_osm_context_extract_path()` defaults to `<project root>/data/raw/blantyre_osm_context.geojson.gz`; absent that path, the API returns 503.
- Repository documents from 12 December 2026 report a live Free Render API with no persistent disk. Those documents are dated and include differing branch context; they are not proof of the provider dashboard’s current state on this audit date.

**Conclusion:** the local extract will not arrive in a normal Git-based deployment from this repository state. It could arrive only through a future explicit distribution mechanism (tracked asset, release download, object store, mounted disk, or deployment provisioning). None is evidenced as configured here. For a Free Render service, a persistent disk is not an option.

### Provider and GitHub documentation checked

- Render Free docs: Free web services use an ephemeral filesystem, lose local filesystem changes on restart/redeploy/spin-down, do not support persistent disks, and should not be used for production. <https://render.com/docs/free>
- Render compute plans: current Free web service plan is 0.1 CPU / 512 MB RAM. <https://render.com/docs/compute-plans>
- Render disk docs: persistent disks are available to paid services and are runtime-only; they are not accessible during build. <https://render.com/docs/disks>
- GitHub large-file docs: Git warns above 50 MiB and blocks files above 100 MiB in regular Git. A 12.4 MB gzip asset is below those thresholds, though it still increases clone/repository size and binary history. <https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github>

Selective tracking of the compressed 12.4 MB file and 5.3 KB sidecar is technically within GitHub’s standard file-size limits and avoids the 204 MB original. It is not currently configured and would add a binary object to Git history. A GitHub release or external object store is preferable for repeated dataset revisions. An object-storage download/provisioning step must verify both the compressed transport digest and the uncompressed sidecar digest and fail deployment/health checks if the object is missing. No upload or deployment-setting change was made.

## 10. Scientific provenance and data-integrity assessment

The sidecar identifies the record as `downloaded_spatially_clipped_pending_source_and_completeness_review`, lists OSM attribution and ODbL licence, labels the boundary provisional/non-authoritative, supplies the boundary checksum, retrieval time, OSM base timestamp, category counts and limitations. The endpoint response repeats the review-required state and returns extract, sidecar and boundary checksums plus the relevant timestamps, attribution, licence, counts and limitations.

The sidecar limitations explicitly say OSM is volunteered information, coverage/completeness/accuracy vary, only selected feature forms are queried, absence of mapped features is not evidence of absence, and the study boundary is provisional. The separate area-indicator implementation also marks records and overall status `review_required` and `osm_completeness_status` as unknown.

The geometry endpoint does **not** claim scientific validation or authority. However, the route returns raw geometry publicly as a complete FeatureCollection; downstream consumers must honor the review status and limitations. The response’s status is useful but is not a substitute for client-side display safeguards.

Integrity limitations:

- The sidecar is co-located and not cryptographically signed. An actor able to replace both archive and sidecar can recalculate the digest; checksums establish consistency, not authenticity.
- Metadata envelopes and nested values are not consistently type-validated before `.get()` calls.
- Individual GeoJSON features, geometries, coordinate domains and validity are not checked by this endpoint; only root structure and count are checked.
- The expected output digest, status, attribution, licence and provisional boundary declaration are checked. Retrieved timestamp, OSM timestamp and category-count shape are returned but not required/validated.
- The compressed archive’s CRC is normally verified by Python’s gzip reader, but malformed deflate exceptions are not fully mapped to a controlled HTTP response.

## 11. Ruff, mypy and compile checks

| Check | Result |
|---|---|
| `ruff check . --output-format concise` | **Failed:** 258 E501 line-length violations. |
| `ruff check --select I src/heatadapt/api.py tests/test_osm_context_api.py` | **Passed.** |
| `python3 -m compileall -q src/heatadapt/api.py tests/test_osm_context_api.py` | **Passed.** |
| `git diff --check` | **Passed.** |
| `mypy src/heatadapt/api.py` | **NOT VERIFIED:** `mypy` is absent from the active Python 3.14 environment (`No module named mypy`). It is declared in the `dev` optional dependency set, but dependencies were not installed/changed for this audit. |
| `npm --prefix web run build` | **Passed:** TypeScript check and Vite build succeeded. Vite warned the main minified JS chunk is 892.79 kB (>500 kB advisory threshold; gzip 236.89 kB). |

## 12. Confirmed defects

1. Malformed gzip deflate data raises uncaught `zlib.error` and can become a 500.
2. Non-object or malformed nested sidecar data can raise uncaught `AttributeError` rather than a controlled 422.
3. Full OSM geometry response is materialized in memory and decompressed twice per request.
4. GeoJSON validation does not validate each feature/geometry.
5. Sidecar checksum is reported but has no independent trust anchor.
6. Source provenance endpoint rejects the current manifest because the Pydantic model forbids fields present in the manifest.
7. Whitespace-only source versions are accepted by source-provenance and GeoJSON-intake paths.
8. Landsat processing and WorldCover clipping output code fails on tiny raster blocks because tiled GeoTIFF block dimensions must be multiples of 16.
9. OSM/WorldCover CSV endpoints include a non-ASCII attribution response header that fails the installed Starlette TestClient’s UTF-8 header decoding.
10. Tests are not fully isolated from persistent runtime paths; repeated runs can create collisions, as demonstrated by the GeoTIFF intake 409.
11. Runtime configuration/data needed for some integrations and governance tests is absent in this environment.

## 13. Risks and limitations

- No full real-data API request was made against the 198,545-feature archive; response memory/time are estimates, not measured results.
- No clean-HEAD test run was performed. The current gzip diff does not touch the failing non-OSM implementations, but historical status is not independently established for each failure.
- No Render Dashboard/API access was used. Current provider plan, environment values, build command and file availability remain unverified.
- Data geometry-type counts in the project context were not independently recounted; file sizes and SHA-256 digests were verified locally.
- No mypy result is available.
- The report does not approve any of the unreviewed OSM data for scientific, legal or completeness claims.
- Generated SQLite and evidence/intake artifacts are user/runtime data and remain in place.

## 14. Recommended corrective actions, prioritised

1. **Make deployment distribution explicit before commit/deploy.** Decide on a permitted dataset source; provision the gzip and sidecar, verify hashes during deploy/startup, and fail closed if unavailable. Do not assume ignored local data is present on Render.
2. **Harden gzip and metadata error handling.** Catch and map gzip/deflate/encoding errors to 422; validate the sidecar as an object with object-valued `source` and `results` before access. Add bounded decompressed-size handling if the configured file can be untrusted.
3. **Avoid parsing the entire 204 MB response per request.** Benchmark peak RSS and latency on an environment matching production; consider prevalidation/caching, feature filtering/pagination, tiles or object storage delivery. Do not claim memory safety from compressed file size.
4. **Tighten geometry validation and consumer contract.** Validate each feature/geometry or document that endpoint validation is envelope-only; ensure all clients render this route as review-required, not verified evidence.
5. **Resolve independent full-suite release blockers.** In order: isolate runtime paths; reconcile provenance schema and blank-field validation; add governance-store fixtures; repair Landsat/WorldCover tile profiles; correct auth fixture token/request assumptions; provide processed integration datasets; fix non-ASCII headers; reconcile remaining stale assertions.
6. **Run a clean, reproducible full suite.** Use isolated temporary storage for tests and explicitly provision only required fixtures. Preserve user runtime data.
7. **Finish static validation.** Install/run declared dev tooling in the project-supported environment, resolve the 258 E501 violations without suppressing E501, and obtain a real mypy result.
8. **Re-check deployment facts.** Verify current Render build/start settings, service plan/RAM, dataset path availability, persistent-disk restrictions, environment variables and frontend/backend integration in provider dashboards without exposing secrets.

## 15. Final release recommendation

**Historical audit recommendation superseded by the remediation addendum below.**

See section 16 for the current release recommendation. The counts and implementation findings above describe the original audit state.

## 16. Remediation addendum

This section supersedes the original focused-test, full-suite, memory, Ruff, mypy and release-status results above.

### Implemented remediation

- The OSM endpoint now performs one bounded gzip decompression per request while hashing the decompressed bytes, then parses from a spooled temporary file. It rejects malformed/truncated compression, invalid UTF-8/JSON, oversized content, malformed sidecar structure/required values, and invalid GeoJSON feature/geometry/coordinate structures with controlled HTTP 422 responses.
- Checksum verification remains enabled for the decompressed dataset and active boundary. The original dataset, sidecar, provenance, provisional boundary classification, attribution/licence and `review_required` status remain unchanged. The shared `_file_sha256()` helper was not changed.
- The existing area-indicator containment test exposed reprojection artifacts at shared boundary edges. Containment, coverage and amenity point-in-area decisions now use the original WGS84 geometries (geodesic area ratios for containment/coverage); projected EPSG:32736 geometries remain in use for metric measurements.
- Other confirmed suite issues were addressed with corrected governance-store test doubles, current token/status fixtures, a valid Landsat MTL JSON response, a Python-version-tolerant `copytree` wrapper, and corrected stale assertions. Production governance storage remains fail-closed when PostgreSQL is unavailable.
- A governance identity test now expects the additional verified identity metadata returned by the API. No auth checks, scientific assertions, or test cases were disabled.

### Current verification

| Check | Result |
|---|---|
| Targeted failure-group tests, including OSM gzip, planning/auth, Landsat and monitoring | **273 passed, 173 warnings** |
| Full Python suite before restoring the missing processed inputs (`pytest -q --tb=short`) | **876 passed, 1 failed, 872 warnings**; the failure is resolved in section 17 |
| Full Ruff (`ruff check . --output-format concise`) | **Failed: 258 E501 line-length violations; no other Ruff rule violations** |
| Full mypy (`mypy`, strict project configuration) | **Failed: 189 errors in 29 files**; run with mypy 2.5.0 in a temporary Python 3.14 environment. Missing third-party stubs and existing source typing errors are present. |
| Frontend (`cd web && npm run build`) | **Passed**; Vite reports the existing 893.15 kB main-chunk warning. |
| `git diff --check` | **Passed** |

The preceding full-suite run had one failure at `tests/test_planning_area_integration.py::test_compile_integrated_dataset_joins_all_real_sources`, caused by three missing processed CSV inputs:

```text
data/processed/sentinel2/ndvi_20250904_planning_areas.csv
data/processed/sentinel2/ndvi_20251016_planning_areas.csv
data/processed/worldcover/worldcover_2021_planning_areas.csv
```

These outputs were subsequently generated from verified local source rasters using the existing zonal-summary commands. No observations were fabricated and the test was not skipped or weakened; see section 17 for the commands, integrity evidence and current test results.

### Dataset integrity and deployment strategy

The local source files still match the audit digests:

| File | SHA-256 |
|---|---|
| `data/raw/blantyre_osm_context.geojson` (decompressed source) | `43a942438268325c9b43c8551186dc4a1d9293cc21260b5ff463a96f33a4a9f5` |
| `data/raw/blantyre_osm_context.geojson.gz` | `dcde81000c030a06bb4a8e68a7c1ab28091e4f7dc26283b3827e3f297a1515cd` |
| `data/raw/blantyre_osm_context.geojson.json` | `836e065d44dcd774801d89b53853868f8512919ee96c1870e4c1bc1b1e9a65dc` |

Recommended provisioning is an immutable, versioned release/object-store artifact, not a mutable “latest” URL and not an unverified local file:

1. Publish the exact compressed extract and adjacent sidecar as one immutable dataset version. Keep the existing original bytes and sidecar provenance; do not regenerate or relabel the OSM data as authoritative.
2. During the application image build, fetch both files from the pinned version and verify the compressed SHA-256, sidecar SHA-256, decompressed SHA-256, sidecar `results.output_sha256`, and active boundary SHA-256. Validate the sidecar and dataset before atomically installing them at the API’s configured path. Fail the build on any missing file or mismatch.
3. Keep credentials in deployment secrets, never in the repository or artifact URL. Do not rely on an ephemeral runtime filesystem, a hand-copied dashboard file, or a startup fallback that hides missing data.
4. Do not use a 512 MiB service for the current full-parse response. The prior local validation run measured 769,359,872 bytes peak RSS before response serialization. Benchmark the complete request on the chosen production plan; a 2 GiB instance is only a conservative starting point for that benchmark, not a demonstrated safe capacity.

No Render service/build configuration, approved artifact URL or artifact-host credentials are present in this repository. Therefore the provisioning strategy is specified but not wired to a provider or exercised against a deployed image; those facts remain deployment gates.

### Current release recommendation

**NOT READY FOR DEPLOYMENT.** OSM integrity and focused behavior are verified, and the full Python suite is now green after restoring the three genuine processed inputs (section 17). Full Ruff still has 258 E501 violations, mypy has 189 errors, and immutable asset provisioning has not been configured or verified on the deployment provider. The generated CSVs are locally available but ignored under `data/processed/`; they are not yet provisioned for a clean checkout or deployment. No commit or deployment was made. Runtime databases, evidence files, and unrelated worktree changes were left in place and unstaged.

## 17. Real Sentinel-2 and WorldCover integration inputs

### Original failure and source dependencies

The full suite previously reported **876 passed, 1 failed**. The failing integration test,
`tests/test_planning_area_integration.py::test_compile_integrated_dataset_joins_all_real_sources`,
requires these processed CSVs:

- `data/processed/sentinel2/ndvi_20250904_planning_areas.csv`
- `data/processed/sentinel2/ndvi_20251016_planning_areas.csv`
- `data/processed/worldcover/worldcover_2021_planning_areas.csv`

The files were absent, but their genuine source products and provenance-checked JSON area summaries were present locally. The Sentinel-2 summaries depend on the 4 September 2025 and 16 October 2025 NDVI rasters/reports, the provisional 26-area World Bank 2018 geometry, and the provisional Blantyre city boundary. The WorldCover summary depends on the ESA WorldCover 2021 v200 clipped raster/report and the same planning-area geometry and boundary. Existing raw inputs were preserved.

### Processing commands and integrity checks

The following existing commands were run against the local, checksum-verified rasters. Temporary JSON reports were written under `/tmp/uhi-final-integration-remediation/`; they were compared record-for-record with the existing provenance-verified area-summary JSON reports before exporting the CSVs.

```sh
heatadapt-compile-sentinel2-ndvi --ndvi data/processed/sentinel2/ndvi_20250904.tif --ndvi-report data/processed/sentinel2/ndvi_20250904.tif.json --planning-areas data/boundaries/processed/blantyre_wards_2018.geojson --boundary data/boundaries/processed/blantyre_city_2018.geojson --area-id-field ID_ --output /tmp/uhi-final-integration-remediation/ndvi_20250904.json

heatadapt-compile-sentinel2-ndvi --ndvi data/processed/sentinel2/ndvi_20251016.tif --ndvi-report data/processed/sentinel2/ndvi_20251016.tif.json --planning-areas data/boundaries/processed/blantyre_wards_2018.geojson --boundary data/boundaries/processed/blantyre_city_2018.geojson --area-id-field ID_ --output /tmp/uhi-final-integration-remediation/ndvi_20251016.json

heatadapt-compile-worldcover --raster data/processed/worldcover/worldcover_2021_blantyre.tif --raster-report data/processed/worldcover/worldcover_2021_blantyre.tif.json --planning-areas data/boundaries/processed/blantyre_wards_2018.geojson --boundary data/boundaries/processed/blantyre_city_2018.geojson --output /tmp/uhi-final-integration-remediation/worldcover_2021.json --area-id-field ID_
```

Each command reported success, 26 areas and `review_required`. The generated reports' 26 records exactly matched their existing source summary reports. Source lineage in those reports identifies Sentinel-2C item `S2C_MSIL2A_20250904T073631_R092_T36LYH_20250904T124917` (acquired 2025-09-04T07:36:31.025Z), Sentinel-2A item `S2A_MSIL2A_20251016T075451_R092_T36LYH_20251016T103126` (acquired 2025-10-16T07:54:51.024Z), and ESA WorldCover 2021 v200 item `ESA_WorldCover_10m_2021_v200_S18E033`.

The recorded Sentinel-2 input-asset checksums match scene metadata and processing reports; the NDVI raster checksums match the raster processing reports and zonal-summary provenance. The WorldCover tile checksum matches its download manifest and the clipped raster checksum matches its clipping report. The outputs use the existing provisional 26-area boundary lineage, and the active boundary checksum is recorded in each area-summary provenance. Spatial compatibility is not evidence that these provisional units are authoritative or scientifically equivalent.

### Generated outputs

| Output | Records and fields | Logical field types | Missing values | Coverage and status | SHA-256 |
|---|---|---|---|---|---|
| `data/processed/sentinel2/ndvi_20250904_planning_areas.csv` | 26; `ID_`, `interpretation`, `ndvi_mean`, `ndvi_median`, `ndvi_p10`, `ndvi_p90`, `polygon_pixel_count`, `status`, `valid_pixel_count`, `valid_pixel_fraction` | Identifier/interpretation/status text; NDVI metrics and fraction numeric; pixel counts integer | 0 in every column | All areas have valid pixels; valid-pixel fraction 0.93189766–1.0; all `review_required` | `b100254b1cbe485750b2c8058b1fa28c253503d97effecdcfd74b1c20a8c42e1` |
| `data/processed/sentinel2/ndvi_20251016_planning_areas.csv` | 26; same columns as September | Identifier/interpretation/status text; NDVI metrics and fraction numeric; pixel counts integer | 0 in every column | All areas have valid pixels; valid-pixel fraction 0.99706954–1.0; all `review_required` | `627b2616a0802ac2735f223aec4ea3dcbdc60f24ba79f7f3b5107b29a0fb06f7` |
| `data/processed/worldcover/worldcover_2021_planning_areas.csv` | 26; `ID_`, `class_area_km2`, `class_fraction`, `nodata_pixel_count`, `polygon_pixel_count`, `status`, `unsupported_class_pixel_count`, `valid_classified_area_km2`, `valid_pixel_count`, `valid_pixel_fraction` | ID/status text; class maps JSON objects; area/fraction values numeric; counts integer | 0 in every top-level field or nested class map | All areas have valid classified coverage fraction 1.0, zero NoData and zero unsupported-class pixels; all `review_required` | `41fa246776a685590b1bff7faab82c20db2d5851eae09005e8e40aed4b8ccc6d` |

The two WorldCover class-map columns are JSON-encoded in CSV cells. The integration CSV reader now decodes `class_area_km2` and `class_fraction` as nested objects. A focused regression test covers this behavior. The generated CSVs are ignored by the repository's `data/processed/` ignore rule; they exist locally but are not tracked or staged.

### Post-remediation verification and limitations

| Check | Result |
|---|---|
| Focused CSV parser regression | **1 passed** |
| Integration, Sentinel-2 and WorldCover test modules | **44 passed, 67 warnings** |
| Previously failing integration test | **Passed** as part of the full suite |
| Full Python suite (`pytest -q --tb=short`) | **878 passed, 872 warnings** |
| Ruff on `src/heatadapt/planning_area_integration.py` and `tests/test_planning_area_integration.py` | **Passed** |
| `git diff --check` | **Passed** |

The products remain review-required and derived from a provisional 2018 planning-area/boundary set. Sentinel-2 NDVI is a vegetation-greenness indicator, not canopy, shade or cooling; WorldCover is a categorical 2021 map, not a local validated inventory. Neither is approved as authoritative/current local truth or ready for unqualified analytical use. No source raw dataset, runtime database or monitoring evidence file was altered.

The integration test passes in this working tree, but the processed CSVs are ignored artifacts and are not present in a clean checkout by default. A deployment/release process must either reproducibly run the documented verified processing pipeline or provision immutable, checksum-pinned outputs and provenance. Do not mark the outputs authoritative or silently skip the integration test when those artifacts are absent. The OSM compressed extract and sidecar still require the separate immutable provisioning/build-time verification strategy in section 16. No data was uploaded, and no commit, push or deployment was performed.
