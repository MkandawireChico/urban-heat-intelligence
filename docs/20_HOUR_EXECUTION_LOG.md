# Urban Heat Intelligence Delivery Execution Log

Study area: Blantyre, Malawi  
Delivery branch: `delivery/20-hour-completion`  
Production baseline: `redesign/blue-interface-foundation` at `2635946aa824a06eb45b71acb18aafb2df0a51dd`  
Log started: 28 December 2026

This is the chronological record of the 20-hour delivery effort. Each entry separates observed evidence from interpretation and planned action. A task is not marked complete until its stated verification has passed.

## Entry 001. Establish delivery baseline and inspect branch

Status: Complete

Actions:
- Confirmed `delivery/20-hour-completion` exists.
- Compared it with production baseline commit `2635946aa824a06eb45b71acb18aafb2df0a51dd`.
- Confirmed the delivery branch was 20 commits ahead and zero commits behind at the start of this inspection.
- Read the 336-line delivery plan and inspected the Landsat audit workflow, thermal coverage audit, API, OSM tests, production smoke script, Landsat pipeline and analysis-grid implementation.
- Confirmed the selected Landsat scene-selection report exists in the repository.

Evidence:
- The branch contains the plan, a new Landsat source-support diagnostic, a remote Actions workflow, API typing and OSM payload changes, and frontend updates.
- The audit plan records 910 local Python tests passing, a successful local frontend build, and a production API smoke run which failed at the optional OSM geometry endpoint.
- The production screening endpoint correctly returns HTTP 503 while evidence-readiness gates remain unmet.

Interpretation:
- The codebase is substantial and not a failed or empty project.
- The release is not complete. Evidence readiness, memory stability, current CI and full deployed user journeys still need verification.
- The 20-hour plan is a time-box for a defensible demonstration release, not permission to invent missing scientific evidence.

## Entry 002. Verify production memory failures and CI failures

Status: Complete

Actions:
- Read Render service configuration, latest deploy records, server events and application logs.
- Retrieved GitHub Actions job summaries and complete logs for the current delivery-branch push.

Observed production evidence:
- Render service `urban-heat-intelligence-api` runs on the Free plan with a 512 MiB memory limit.
- Render recorded repeated `oomKilled` server failures with `memoryLimit: 512Mi` on 28 December 2026.
- The recorded failures include 19:44:21Z, 19:45:23Z and 19:46:44Z.
- Immediately before one restart, request logs show successful calls to integrated dataset, indicator catalogue, indicator review, indicator readiness, WorldCover, vegetation, OSM area indicators and analytical screening. The last of these returned the expected HTTP 503. The instance then restarted.
- The request log does not show a completed OSM geometry response. The OSM geometry request is a leading candidate for the memory spike because the endpoint decompresses and parses a complete GeoJSON document in memory. The logs do not prove causation.

Observed GitHub Actions evidence at commit `681c95059cb1d95f1c639a8a1b40e61ee2d35a18`:
- Python checks: 910 passed, 1 failed.
- Failing test: `tests/test_landsat_processing.py::test_processing_does_not_treat_landsat_8_9_bit_9_as_dropped_pixel`.
- The implementation correctly excludes Landsat 8/9 QA_RADSAT bit 11, not bit 9. The test overwrote bit 11 with bit 9 but still expected only one valid pixel. The fixture contains two valid pixels after that replacement, so the expected count was wrong.
- Landsat coverage diagnostic failed before scene processing. Its dependency installation used `.[geo]`, but the deployment-data installer imports `heatadapt.api` and therefore needs FastAPI from the `api` extra. The log ends with `ModuleNotFoundError: No module named 'fastapi'`.
- No Landsat coverage artifact was produced by this failed run.

## Entry 003. Correct verified CI defects

Status: Changes committed; rerun pending

Changes on `delivery/20-hour-completion`:
- Updated the Landsat diagnostic workflow to install `.[api,geo]`. This supplies the API module dependencies required by the checksum-pinned data-bundle installer, as well as the geospatial dependencies needed for raster processing.
- Corrected the QA regression test to expect two valid pixels after replacing the terrain-occlusion bit with Landsat 8/9's unused bit 9. The implementation and the QA exclusion rule were not weakened.
- Added `delivery/20-hour-completion` to the web workflow's push and pull-request branch filters so frontend type-check and production-build jobs run on this delivery branch.

Commits:
- `95b2e9372e9cb6a906415016085ce985c60a13e4` Install API dependencies for remote Landsat audit.
- `0a42b1798bc004153cbce877ea760a786c0c1332` Run web checks on delivery branch.
- `5509e593855c4e54695cac365f8f24731e77074c` Correct Landsat QA bit 9 regression expectation.

Verification:
- Re-read all three changed files from the remote branch.
- Confirmed all three changes are present at branch head `5509e593855c4e54695cac365f8f24731e77074c`.
- New Actions results have not yet been assessed.

## Entry 004. OSM memory safety

Status: Existing mitigation present; validation pending

Current delivery-branch implementation:
- Reads compressed or uncompressed OSM GeoJSON in chunks.
- Uses a spooled temporary file with a 1 MiB in-memory spool threshold.
- Stops decompression after an 8 MiB uncompressed payload limit.
- Returns HTTP 503 with a clear limitation message when the optional geometry overlay exceeds that limit.
- Keeps area-level OSM indicators available independently.

Risk and verification still required:
- The 8 MiB cap is a conservative service-memory guard, not a measured size of the production extract.
- Confirm the production extract's compressed and uncompressed sizes from its manifest or a controlled diagnostic.
- Confirm the API remains healthy when the optional geometry endpoint is requested.
- Keep the map overlay optional. Do not let an optional layer compromise the core service.
- If the overlay exceeds the safe budget, preserve the honest unavailable state rather than raising the cap without memory evidence.

## Entry 005. Current release gates

Open:
- Rerun Python tests, Ruff and mypy on the latest delivery head.
- Rerun frontend type-check and production build on the delivery head.
- Rerun the Landsat diagnostic after dependency correction and inspect its artifact.
- Investigate why the Landsat support fractions are extremely low. Separate nominal STAC footprint, raw ST_B10 support and post-QA valid support. Do not change acceptance thresholds to force a pass.
- Verify all four CSV endpoints separately.
- Verify the production API after the memory guard is validated.
- Inspect the production frontend routes and interactions.
- Reconcile methodology, source catalogue, evidence provenance and readiness documentation.
- Verify authentication, authorization, persistence and export flows.
- Only then prepare a production release decision.

Scientific release guardrails:
- Satellite land-surface temperature is not air temperature, indoor temperature, personal exposure or clinical risk.
- The 26 polygons are provisional planning areas, not confirmed NSO census wards.
- WorldPop values are modelled estimates, not census counts.
- OSM mapped feature absence does not establish real-world absence.
- Sentinel-3 at approximately 1 km is broad thermal context, not neighbourhood-scale evidence.
- All 15 registered indicators remain review-required until independent review is documented.
- No composite vulnerability score or priority ranking is approved by the current evidence record.
- Keep analytical screening held until spatial coverage, lineage and quality gates pass.

## Change control

- Production Render remains configured to deploy from `redesign/blue-interface-foundation`.
- The delivery branch is not connected to the production Render service.
- Do not merge or deploy delivery changes until the relevant CI, diagnostic and production verification evidence is reviewed.
- Record every subsequent change, test result, artifact and release decision in this file.

## Entry 006. Remove optional OSM geometry from the default production smoke path

Status: Change committed; verification pending

Reason:
- Render recorded repeated 512 MiB OOM kills.
- The production smoke script called the full OSM geometry endpoint before reaching the CSV checks.
- The request timing and endpoint implementation make this a leading risk. The logs do not prove the request was the sole cause.

Change:
- The default production smoke run now skips the optional OSM geometry overlay.
- A controlled geometry check remains available by setting `HEATADAPT_SMOKE_OSM_GEOMETRY=1`.
- Core API endpoints, analytical screening hold behaviour and CSV exports remain part of the standard smoke run.
- This prevents a nonessential map overlay from taking down the production API during routine release verification. It does not remove the endpoint or claim the underlying memory issue is resolved.

Commit:
- `230ec3faac801a533d7907eff73b36725cf7ff25` Keep optional OSM overlay out of core production smoke.

Verification:
- The file was re-read from GitHub after the update.
- CI and production verification are pending.

## Entry 007. First full remote code-quality pass

Status: Passed on delivery commit `230ec3faac801a533d7907eff73b36725cf7ff25`

Python CI:
- Checksum-pinned API and test data provision: passed.
- Pytest: 911 passed, 0 failed.
- Ruff: all checks passed.
- Mypy: no issues found in 71 source files.

Frontend CI:
- Dependency installation: passed.
- TypeScript type check: passed.
- Vite production build: passed.

Interpretation:
- The Landsat QA regression expectation was corrected without changing the QA implementation.
- The optional dependency omission in the diagnostic workflow was corrected.
- The frontend workflow now runs on the delivery branch.
- The first complete Python and frontend build gates are green. This does not establish production stability, scientific readiness or completion of user journeys.

Remaining in this phase:
- The Landsat diagnostic is still processing scenes.
- Production API smoke is still running. The newest run uses the safe default which skips optional OSM geometry and continues with CSV checks.
- The 20:44Z production restart was a new deployment/restart event associated with the production service's normal deploy cycle, not an OOM failure. No new OOM event has been recorded after the earlier 19:46Z failure in the event page checked at this stage.
