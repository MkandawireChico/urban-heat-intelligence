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
- A new production instance started at 20:44Z and served health and core API requests. The event feed checked at this stage showed no newer OOM event than 19:46Z. The restart cause was not attributed.

## Entry 008. Complete first Landsat support diagnostic

Status: Diagnostic complete; root-cause investigation continues

Remote workflow:
- Provisioned the pinned study boundary and planning-area files.
- Downloaded and processed all five selected Landsat scenes.
- Produced the scene-quality report, pipeline run report, study-area diagnostic, scene CSV and planning-area CSV.
- Uploaded artifact `blantyre-landsat-coverage-audit`, GitHub artifact ID `18084553872`.

Measured results:
- The 30 m study grid contains 262,667 cells.
- The STAC geometry footprint union and common coverage are both 100%.
- Raw ST_B10 support union is 946 cells, or 0.360%.
- Post-QA valid support union is 362 cells, or 0.138%.
- Post-QA common support across all five scenes is zero cells.
- Only three of the 26 planning areas have any post-QA valid support in the union. The strongest area-level union fraction is 1.320% in Mzedi Ward; Mapanga is 0.394%; Bangwe is 0.096%.
- Per-scene post-QA support fractions of the study area range from 0% to 0.089%.
- The scene-quality report marks all five scenes `held_for_grid_alignment`; exact grid compatibility is false.
- All five scenes downloaded and processed, with zero download/processing failures. This does not mean they passed the analytical quality gate.

Interpretation:
- The catalogue footprint is not the problem by itself. It reports nominal scene geometry, not valid ST_B10 pixels.
- The very low raw support exists before the post-QA processing mask is applied. Relaxing cloud or uncertainty thresholds will not resolve this raw-support gap.
- The raster source bounds overlap the study-area bounds, but the raster masks contain very few valid pixels inside the study boundary. The next diagnostic must locate the valid-pixel footprint in each full source raster and inspect the original scene metadata and MTL georeferencing.
- The exact-grid hold is a separate issue. The five source transforms differ, so any composite would require a documented alignment step and independent review. No composite is approved.

Follow-up instrumentation added:
- The audit now records the total valid source pixels and their bounding box in source-raster coordinates, in addition to the study-area intersection.
- The workflow artifact now includes each downloaded `scene_metadata.json` and `mtl.json` so the source projection and scene metadata can be checked without rerunning downloads manually.
- A new remote diagnostic run is triggered by the workflow change. Its results are pending.

No analytical thresholds were lowered, and no Landsat product was published.

## Entry 009. Production API smoke and concurrent OOM events

Status: Core smoke passed; production memory risk remains open

Verified smoke run:
- The revised smoke job completed successfully.
- Health, project, datasets, source provenance, data readiness, boundary, integrated dataset, indicator catalogue, indicator review/readiness, WorldCover, vegetation and OSM area-indicator endpoints returned HTTP 200.
- The 26-area integrated dataset and boundary geometry passed structural checks.
- Analytical screening returned the expected HTTP 503 hold.
- All four CSV endpoints returned HTTP 200 and non-empty content.
- The optional full OSM geometry overlay was skipped by default.

Render event/log follow-up:
- Two older smoke jobs, started before the optional-geometry skip was committed, were still running against the production API.
- Render recorded further 512 MiB OOM kills at 20:46:24Z and 20:47:47Z during those overlapping runs.
- The completed safe smoke run's logs show core endpoints and CSVs succeeding without a full OSM geometry request.
- No completed OSM geometry request appears in the log window around the OOM events. A request that is killed before response logging remains a plausible explanation, not proof.
- Production Render still runs the baseline branch and does not yet contain the delivery branch's 8 MiB OSM geometry guard.

Decision:
- Keep optional OSM geometry out of standard production smoke checks.
- Do not manually call the full geometry endpoint on the current production deployment.
- Verify the memory-guarded endpoint only after a reviewed deployment contains the guard.
- Continue monitoring Render events after old overlapping smoke jobs have ended.

## Entry 010. Repeat CI and production smoke verification

Status: Passed on the two diagnostic-instrumentation commits

- Python checks passed again after adding source-mask diagnostics: pytest, Ruff and mypy all succeeded.
- Frontend type check and production build passed again.
- Production API smoke passed again. The four CSV exports returned HTTP 200. The analytical screening endpoint continued to return the expected HTTP 503 hold.
- Vercel preview for `delivery/20-hour-completion` is READY at commit `345cc51a4d90c1276255c2994b3ff88e42678017`. The preview contains the current frontend changes; later commits in this delivery sequence have changed backend diagnostics and documentation, not frontend source.
- Vercel reported no runtime errors in the inspected 24-hour window.
- The Render service is still configured to deploy from `redesign/blue-interface-foundation`. No delivery-branch code has been deployed to Render.
- The production smoke job that skips optional OSM geometry completed successfully. Two older smoke jobs, which still contained the geometry request, were associated with additional Render OOM events at 20:46:24Z and 20:47:47Z. Do not repeat the old smoke workflow.

Release status:
- Code-quality and standard API smoke gates are green.
- The OSM geometry endpoint is still not validated under the proposed memory guard in production.
- The Landsat evidence is still held and must not be used to publish a citywide thermal composite.
- No production release or scientific approval has been made.

## Entry 011. Expand Landsat source diagnostics

Status: Committed; CI and artifact inspection pending

The second diagnostic still found the same coverage gap. The source raster mask is valid across approximately 56% of each full Landsat scene, and its valid-pixel bounding box overlaps the Blantyre study-area bounds. Yet fewer than 0.4% of the study-area grid cells have raw ST_B10 support. This narrows the issue to the spatial distribution of valid pixels inside the study boundary, not a globally empty or wholly corrupt raster.

Added to `scripts/thermal_coverage_audit.py`:
- Full STAC scene metadata captured in the report.
- Full MTL JSON captured in the report.
- A raster showing the union of raw ST_B10 support inside the study boundary.
- A raster showing the union of post-QA LST support inside the study boundary.

These outputs will show whether the valid source data is spatially displaced, absent over most of the city, or constrained to a small part of the study area. The report will also preserve the source projection and band metadata needed to check georeferencing.

Commit:
- `889c688bb546ff86d227a7ba5c599ddf5560a51b` Add scene source metadata and support mask rasters.

Verification:
- GitHub Actions queued Python, web and Landsat diagnostic runs for this commit.
- No conclusion about the source-data root cause has been made yet.

## Entry 012. Investigate the Landsat emissivity dependency

Status: Probe committed; remote verification pending

Evidence reviewed:
- The source-mask raster shows raw ST_B10 support concentrated in a few small patches and along the eastern edge of the Blantyre study grid, not spread across the city.
- The raw ST_B10 source masks are valid over approximately 56% of each full scene, so the source files are not globally empty.
- The scene MTL records confirm WRS path 167 / row 071, UTM zone 36, L2SP processing, and the expected scene footprint around Blantyre.
- STAC metadata identifies `lwir11` as the surface-temperature band, `emis` as the emissivity band and `emsd` as emissivity standard deviation.
- The earlier ASTER GED native-grid check found only 0.228% valid coverage over the Blantyre study area.

Working hypothesis:
- Missing ASTER GED emissivity support may be driving the missing Landsat ST_B10 pixels. The similar low ASTER GED and raw ST_B10 coverage fractions support this hypothesis, but do not prove it.

Probe added:
- Download `emis` and `emsd` for the clearest selected scene, 14 September 2025.
- Compare the study-area support masks for ST_B10, ST_EMIS and ST_EMSD on the same 30 m analysis grid.
- Report the overlap and non-overlap counts and preserve three small mask rasters.
- Keep the probe separate from the primary five-scene download outputs.
- The boundary is transformed from WGS84 into the grid CRS before rasterization. This was corrected before CI verification.

Commits:
- `13e380a74cf487ae554209798a10441182fe5e96` Add Landsat emissivity support diagnostic.
- `341257eb8af729cc8615cabd5e6e04a4a166a1e4` Probe Landsat emissivity and thermal support overlap.
- `6ea31516c2ffd924c7607f3cc5d27e27fed75714` Reproject study boundary before emissivity mask comparison.

Verification:
- Python checks, frontend build, production smoke and the new emissivity probe are queued on the latest commit.
- Do not call the ASTER GED hypothesis confirmed until ST_B10 and ST_EMIS masks are compared.

## Entry 013. Correct the emissivity probe's scene-selection input

Status: Workflow corrected; rerun pending

Review found that the downloader CLI accepts a STAC discovery document with a `scenes` array, while the committed selection report uses `record_type=landsat_scene_selection` and a `selected_scenes` array. Passing the selection report directly would fail validation.

Correction:
- The workflow now extracts the exact selected scene from the checksum-pinned selection report.
- It writes a temporary one-scene STAC discovery document in the format expected by the downloader.
- The emissivity and emissivity-standard-deviation assets are downloaded into a separate probe directory. The primary pipeline's ST_B10 file is linked read-only into that directory.
- The probe compares all three masks on the same study-area grid.

The earlier queued diagnostic runs still contain the incorrect invocation and may fail at the probe step. The newest workflow commit contains the correction. This was caught by static interface inspection before accepting any probe result.

## Entry 014. Correct the probe download destination

Status: Workflow corrected; verification pending

A second interface review found that `download_landsat_scene_assets()` appends the scene ID to the supplied output root. The first workflow draft supplied a path that already included the scene ID, which would have placed the emissivity files one directory deeper than the probe expected.

Correction:
- The workflow now supplies the parent `data/raw/landsat_emissivity_probe` directory to the downloader.
- The existing ST_B10 symlink and the downloaded emissivity files now share the exact scene-specific directory expected by the probe.
- The primary Landsat scene directory remains unchanged.

Commit:
- `6be787ea3a1e0b55f5bee88413541bd6bfbca314` Correct Landsat emissivity probe output directory.

The earlier queued workflow runs use the earlier directory setting and are not accepted as probe evidence. The latest run must complete successfully before the comparison is interpreted.

## Entry 015. Confirm the Landsat emissivity support gap

Status: Complete for the selected probe scene; citywide Landsat ST release rejected

Remote probe:
- Downloaded ST_EMIS and ST_EMSD for `LC09_L2SP_167071_20250914_02_T1`.
- Compared the three masks on the checksum-pinned Blantyre boundary and the same diagnostic grid.
- The workflow completed and uploaded artifact `blantyre-landsat-coverage-audit`, artifact ID `18087835874`.

Measured results:
- Study grid: 262,667 cells.
- ST_B10 valid cells in the probe scene: 884 (0.3365%).
- ST_EMIS valid cells: 884 (0.3365%).
- ST_EMSD valid cells: 884 (0.3365%).
- ST_B10/ST_EMIS intersection: 884 (100%).
- ST_B10 without emissivity: 0.
- Emissivity without ST_B10: 0.
- Full-scene ST_B10 and ST_EMIS valid fractions both equal 56.4697%; their source grids and transforms match.

Interpretation:
- The missing ST_B10 support in the probe scene is co-located exactly with missing ST_EMIS/ST_EMSD support.
- USGS documents that missing ASTER GED emissivity creates missing Landsat Collection 2 ST pixels. The earlier Blantyre ASTER GED check found only 0.228% native-grid valid coverage.
- This confirms the emissivity-support mechanism in the probe scene. It does not claim every selected scene has an identical pixel mask.
- The five-scene audit independently found only 0.360% raw ST_B10 support union, 0.138% post-QA support union and zero common post-QA cells.

Decision:
- Do not keep reacquiring the same Landsat path/row expecting a date change to fill static ASTER GED gaps.
- Do not relax QA or coverage thresholds.
- Do not publish the five-scene Landsat ST composite for Blantyre-wide or planning-area thermal analysis.
- Retain the report and masks as evidence.
- Treat Sentinel-3 SLSTR as broad thermal context only: 11 daytime observations, approximately 1 km nominal resolution, 1,402 valid pixel observations across 26 provisional areas, and 7 to 11 valid scenes per area. All area summaries remain review-required.
- Keep analytical screening held and do not generate a heat-risk ranking.

Documentation:
- Added the measured support results, source limitations and fallback decision to `docs/GEOSPATIAL_PROCESSING.md`.
- The documentation links the official USGS explanation of missing ASTER GED emissivity and Landsat ST gaps.

## Entry 016. Quantify WorldPop missingness sensitivity

Status: Diagnostic complete; indicator remains review-required

Source review:
- The 2024 WorldPop R2025A planning-area file contains 28,675 raster-cell centres across 26 provisional areas.
- 24,855 cells are valid and 3,820 are NoData, giving 13.32% NoData overall.
- 13 of 26 areas have less than 95% valid-pixel coverage.
- The lowest area has 53.16% valid coverage.
- NoData is excluded; valid zero-population cells are retained.

Sensitivity calculation:
- Observed sum of valid WorldPop population values: approximately 977,271.
- A diagnostic scenario dividing each area's observed estimate by its valid-pixel fraction gives approximately 1,166,551.
- The scenario is 19.37% higher than the observed sum.
- This assumes missing cells have the same average population density as valid cells. The assumption is unverified and the adjusted value is not an official estimate, not a census count and not approved for ranking.

Decision:
- Preserve the observed values and coverage fractions.
- Do not impute or silently scale missing cells.
- Keep WorldPop population density and population estimate review-required.
- Require a spatial missingness explanation and independent census or authoritative population validation before population-weighted heat analysis.

Documentation:
- Added the coverage and sensitivity calculation to `docs/GEOSPATIAL_PROCESSING.md`.

## Entry 017. Re-run full CI and complete the five-scene emissivity comparison

Status: CI passed; five-scene emissivity comparison passed; interpretation documented

Commit verified:
- `ac1b0d0b3d981aed2ff0e6b1a8f252c3f5189846` Probe thermal and emissivity masks across all five Landsat scenes.

GitHub Actions:
- Python checks workflow run 52391936439: completed successfully. Test, lint and static type-check steps all passed.
- Web application workflow run 52391936488: completed successfully. Type check, production build and browser smoke tests all passed.
- Landsat coverage diagnostic workflow run 52391936400: completed successfully. It processed all five scenes, ran the coverage audit and five-scene emissivity comparison, and uploaded artifact 18091595319.

Five-scene emissivity evidence:
- The workflow downloaded ST_EMIS and ST_EMSD for all five selected Landsat scenes.
- For each scene, the Blantyre-intersecting ST_B10 valid pixels were also valid in ST_EMIS and ST_EMSD.
- The diagnostic reported zero ST_B10 pixels without emissivity support in every scene.
- The valid thermal and emissivity masks therefore coincide over the study-area grid for all five selected scenes.
- This is direct evidence that missing/rejected emissivity support is associated with the missing ST_B10 coverage in this selected set. It is not a claim that emissivity is the only possible limitation for every Landsat product or future acquisition.

Separate grid issue:
- The coverage report marks all five scenes held for grid alignment.
- Their source transforms are not identical. Any multi-scene composite requires an explicit, documented alignment and resampling method, with a fresh coverage report after alignment.
- Grid alignment does not create missing thermal observations and does not repair the emissivity gap.

Decision:
- Reject these five Landsat ST scenes for citywide and planning-area thermal analysis.
- Do not keep searching dates in the same path/row as though a different date will repair a static ASTER GED emissivity gap.
- Keep Sentinel-3 as broad, coarse thermal context only, subject to its existing review status.
- Keep analytical screening held. Do not publish a composite heat score or intervention ranking.

Evidence reference:
- GitHub Actions run: https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/52391936400
- Artifact: https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/52391936400/artifacts/18091595319

## Entry 018. Align frontend language with the measured data limits

Status: Code committed; build passed; preview deployment blocked

Frontend changes:
- The Heat & Exposure description now states that Landsat Collection 2 ST is withheld because ASTER GED emissivity gaps leave only 0.138% post-QA support.
- The 503 message now gives the measured raw and post-QA support and identifies the ST_EMIS mask agreement.
- The map caveat explicitly says the displayed fallback is vegetation context, not heat measurements.
- The methodology page now labels Sentinel-3 as broad, review-required context at approximately 1 km.
- The population-weighted LST formula is explicitly marked as a future method, not a currently published indicator.
- The methodology link now points to the current delivery branch's geospatial protocol.

Commits:
- `0fc55828225d7f452880655151c6a74e558e2a94` Align methodology copy with verified thermal data limits.
- `1b665b77df626d5f46b8121037a557196baa7230` Explain confirmed Landsat emissivity coverage hold.
- `1b88e21443e1b9f80d6a8ba750963a35f51dfa22` Clarify withheld Landsat layer on map.

Verification:
- GitHub frontend TypeScript check and production build passed at commit `1b88e21443e1b9f80d6a8ba750963a35f51dfa22`.
- No production frontend deployment was made.

## Entry 019. Audit live Supabase registry, access boundary and deployment configuration

Status: Read-only audit complete; persistence and release verification remain open

Supabase project:
- Project `project_curious` is active and healthy.
- The `uhi` schema contains ten application/governance tables. Every listed UHI table has Row Level Security enabled.
- The dataset registry contains 17 current records: the provisional Blantyre boundaries, integrated screening/readiness reports, OSM area indicators, four Sentinel-2 NDVI summaries, ESA WorldCover 2021, and WorldPop 2024.
- All 17 records are marked `review_required`. No record was silently upgraded to approved.
- The administrator bootstrap marker is complete.
- The administrator audit chain contains one event. The invitation and account-state tables currently contain no rows.
- `uhi.application_records` and `uhi.audit_events` currently contain zero rows. This is a current database snapshot, not proof that all application write workflows are durable.

Access-control inspection:
- The API middleware requires a verified Supabase account for equity metrics, scenarios, decisions, monitoring plans/imports/alerts/evidence, and intervention planning endpoints.
- The browser's `authenticatedFetch` attaches the current Supabase access token and refreshes sessions nearing expiry.
- The planning-auth test suite explicitly covers missing, malformed, invalid, expired, anonymous and suspended sessions. The full Python workflow passed 911 tests.
- Platform-administrator endpoints separately verify role metadata and require a verified MFA factor plus an `aal2` session.
- Dataset-storage write endpoints use a dedicated dataset-admin role check. Data-intake uploads require a verified Supabase session.
- Public scientific metadata endpoints remain anonymous/read-only.

Render configuration:
- Production Render still deploys from `redesign/blue-interface-foundation`, commit `2635946aa824a06eb45b71acb18aafb2df0a51dd`.
- The service environment includes `UHI_ENABLE_PERSISTENCE`, `DATABASE_URL`, Supabase configuration, and the checksum-pinned data-bundle variables. Environment-variable values were not read or disclosed.
- The source code enables PostgreSQL-backed decision and monitoring records only when `UHI_ENABLE_PERSISTENCE=true`. The configured value and live persistence path still require a safe runtime verification.
- Render's last recorded 512 MiB OOM events were 28 December 2026 at 20:46:24Z and 20:47:47Z. No newer events or request logs were returned in the checked window. This is not yet a long enough stability observation to close the memory gate.

Release interpretation:
- Supabase RLS, API authentication and MFA boundaries have substantial implementation and automated coverage.
- Do not equate passing route-auth tests with a verified live administrator login or durable operational records.
- Do not claim persistence is verified until a controlled write/read/version/audit/restart test proves the actual production store. Avoid creating test records in production during this read-only audit.

## Entry 020. Vercel preview deployment quota

Status: Blocked by Vercel platform quota

- The latest available preview deployment is READY at commit `13e380a74cf487ae554209798a10441182fe5e96`.
- The latest frontend source commit is `1b88e21443e1b9f80d6a8ba750963a35f51dfa22`, so the available preview does not contain the latest scientific copy changes.
- A preview deployment request for the latest commit was rejected with HTTP 402: the team reached Vercel's `api-deployments-free-per-day` limit of 100 deployments. Vercel reports a 24-hour retry period.
- The existing production alias was not changed.
- No local Vercel CLI, token or repository checkout is available in the remote execution environment, so the CLI fallback is not available.
- Do not retry deployment creation until the quota resets or the team resolves the deployment limit.

The latest frontend code is build-verified but not yet preview-deployed. This is an external deployment blocker, not a frontend build failure.

## Entry 021. Supabase persistence and access-control audit

Status: Read-only database audit complete; live user journeys remain unverified

Project checked:
- Supabase project `project_curious`, database schema `uhi`.
- Render environment contains the expected key names for `DATABASE_URL`, `UHI_ENABLE_PERSISTENCE`, Supabase URL and service-role access. Secret values were not retrieved.

Database access controls:
- All 10 base tables in schema `uhi` have row-level security enabled.
- Every operational `uhi` table has an RLS policy scoped to the custom `uhi_app` role. The dataset registry also has separate read policies for the public/authenticated catalogue.
- `uhi_app` is a login role, not a superuser, and does not have `BYPASSRLS`.
- The role has the table privileges required by the application stores. No broad `anon` or `authenticated` write grants were found on operational UHI tables.

Administrator bootstrap:
- The one-time bootstrap marker is complete.
- The provisioned Auth user exists and carries the `platform_admin` value in `app_metadata.heatadapt_roles`.
- Exactly one platform administrator is present.
- The audit chain records one successful `first_platform_admin_provisioned` event.

Current data state:
- Invitation records: 0.
- Application records: 0.
- Application audit events: 0.
- Dataset registry records: 17.
- The database is structurally provisioned, but there are no live invitation or saved-work records to verify end-to-end persistence against.

Supabase advisor findings:
- Leaked-password protection is disabled. This is an Auth project setting and affects account security. It has not been changed.
- The advisor flags `public.save_curious_answer` because it is a SECURITY DEFINER function executable by anonymous and authenticated roles. The function is outside the `uhi` schema and belongs to the shared `public.curious_responses` workflow. Its body checks a draft token and updates only the matching response row. It was not changed because this is a separate workflow and changing it could break that application.
- A performance advisor warning also applies to the shared `public.curious_responses` policy, not the UHI schema.

Decision:
- Keep the UHI database schema and RLS configuration unchanged.
- Do not modify the unrelated public survey function.
- Obtain approval before changing the leaked-password protection setting.
- Still verify invitation acceptance, reviewer/approver role assignment, recovery and persistence through a controlled test account before calling governance flows production-ready.

## Entry 022. Add and run remote browser smoke tests

Status: Passed

Added:
- `web/playwright.config.cjs`
- `web/e2e/smoke.spec.cjs`
- A pinned Playwright 1.66.1 install and Chromium setup in `.github/workflows/web.yml`.
- Failure-only browser trace and screenshot artifacts.

Browser checks:
1. Eight public workspace routes render.
2. Five planning routes show the sign-in gate when no session exists.
3. Five administration routes redirect unauthenticated users away from the protected workspace.
4. The data-intake panel states that verified sign-in is required and anonymous uploads are disabled.
5. The sign-in popover opens and the password-recovery route is reachable.
6. The heat page does not request `/api/v1/osm-context-geometry` on initial load.

Execution:
- GitHub Actions run `52386352943`.
- TypeScript check passed.
- Vite production build passed.
- Playwright ran 3 browser tests with 2 workers.
- Result: 3 passed in 4.4 seconds.
- API routes were stubbed with controlled HTTP 503 responses so the browser suite tests frontend resilience and navigation without depending on the production API or real user credentials. Production API checks are recorded separately.

This closes the basic browser-rendering and navigation gap. It does not replace authenticated end-to-end tests for invitations, reviewer decisions or persistence.

## Entry 023. Implement administrator TOTP enrollment and verification

Status: Code and simulated browser flow passed; real account enrollment required

Database evidence:
- The provisioned platform administrator has no verified MFA factor.
- The backend's `_require_admin_mfa` guard rejects privileged actions unless the session is AAL2 and at least one MFA factor is verified.
- The `/api/v1/admin/mfa/status` endpoint is intentionally available at AAL1 so an administrator can complete setup.

Implementation:
- Added `web/src/AdminMfaControls.tsx`.
- Added a top-bar MFA status and setup control for platform administrators.
- Added TOTP enrollment using Supabase Auth `mfa.enroll`, `mfa.challenge` and `mfa.verify`.
- Displays the QR code and manual authenticator secret during setup.
- Supports challenge of an existing verified TOTP factor.
- Detects an incomplete unverified TOTP factor and offers an explicit restart.
- Refreshes the MFA status after verification. Admin actions remain blocked until the API reports AAL2 and a verified factor.
- The TOTP secret is held only in component state and is not logged or persisted by the app.
- Added responsive styling for the top-bar control and centered setup dialog.

Verification:
- TypeScript and Vite production build passed.
- Playwright run `52387588649` passed 4/4 browser tests.
- The new test seeds a simulated platform-admin session and mocks Supabase Auth. It verifies that the no-factor state exposes the setup control, QR code, manual key and code input.
- No real account, MFA factor, authenticator or production data was modified.

Required owner action:
- The platform administrator must sign in and complete the real TOTP enrollment with an authenticator app. Until this happens, privileged admin actions remain blocked.
- Invitation acceptance, reviewer assignment, recovery and saved-work persistence still need a controlled live account test.
- Supabase leaked-password protection remains disabled and has not been changed.

## Entry 024. Re-run the complete frontend suite after MFA cleanup

Status: Passed

- Cleared the temporary TOTP secret, QR data, factor ID, challenge ID and entered code when the setup dialog closes.
- Cleared the same temporary values after the API confirms AAL2 and a verified factor.
- Prevented dismissal while an enrollment or verification request is in progress.
- Tightened top-bar MFA control sizing for small screens.
- Extended the simulated administrator test to a 375 px mobile viewport and checked for horizontal overflow.

Latest verification:
- Commit: `9d055e206340ecd4370ecc05dc257e651d23ad16`.
- GitHub Actions Python checks: passed.
- TypeScript: passed.
- Vite production build: passed.
- Playwright: 4/4 passed in 4.1 seconds, including the mobile MFA dialog check.
- The production smoke job was intentionally skipped on the delivery branch. The previously recorded controlled production smoke remains the latest live API check.

## Entry 025. Replace the oversized OSM geometry response with a streamed map layer

Status: Real deployment bundle verified; code and CI checks passed

Evidence from the checksum-pinned deployment bundle:
- Raw OSM extract: 198,545 features, 12,422,806 compressed bytes and 204,374,202 uncompressed bytes.
- Category counts: 184,150 buildings, 13,524 highways, 236 amenities, 39 healthcare, 212 landuse, 133 leisure, 91 natural and 343 waterway. Counts overlap where a feature has multiple category tags.
- OSM base timestamp: 26 December 2026, 06:32:34 UTC.
- The earlier 8 MiB source-file cap was too restrictive. The raw extract is larger, but a full 204 MB JSON parse is unsuitable for a 512 MiB Render instance.

Backend changes:
- Added streaming parsing with ijson. The raw gzip source is read incrementally and SHA-256 is calculated during decompression.
- Raw source limit is now 256 MiB. The returned map response has a separate 8 MiB ceiling.
- The API verifies the uncompressed extract hash against the sidecar, checks raw feature and category counts, and verifies the sidecar boundary hash against the active boundary.
- The response retains simplified highway, amenity and healthcare geometries only. Individual building polygons are omitted.
- Road simplification tolerance: 0.00008 degrees. Amenity/healthcare tolerance: 0.00002 degrees. Coordinate precision grid: 0.00001 degrees.
- The compact response is cached after the first request.

Real-data verification:
- GitHub Actions OSM payload audit passed against the pinned Supabase deployment bundle.
- API helper produced 13,761 map features in 3,404,424 bytes (approximately 3.25 MiB), below the 8 MiB response ceiling.
- The response included 13,524 highway, 236 amenity and 39 healthcare category memberships.
- Source SHA-256, sidecar SHA-256 and boundary provenance checks passed.
- The output artifact was inspected: 13,462 LineString, 63 MultiLineString, 88 Point, 147 Polygon and 1 MultiPolygon geometries.

Frontend changes:
- Removed the individual building-footprint geometry option. Area-level building footprint fraction and mapped building count indicators remain available.
- Added simplified road and amenity/healthcare overlay options.
- Added MultiLineString validation and rendering.
- Fixed the selector so users can choose an overlay; previously the options were disabled while the geometry payload was null.
- Geometry is fetched only after a user selects an overlay. The default map makes no geometry request.

Verification:
- Python: 911 passed.
- Ruff: passed.
- mypy: no issues in 71 source files.
- TypeScript and Vite production build: passed.
- Playwright: 5/5 passed, including opt-in OSM loading, no default OSM request, mobile MFA enrollment dialog and no horizontal overflow.
- No production Render or Vercel deployment was performed in this step.

## Entry 026. Production boundary, persistence and release readiness audit

Status: Read-only production audit complete; release gates remain open

Vercel:
- Preview deployment for `delivery/20-hour-completion` is READY.
- Deployment ID: `dpl_CX4a8otShL2eZt8Y221q2GuSXjoC`.
- Deployed commit: `fa644994fc4f07357de89498737a18ea23b10fad`.
- This is a preview deployment, not the production alias.

Render:
- The production API still deploys from `redesign/blue-interface-foundation`, not the delivery branch.
- The live backend therefore does not yet contain the streamed OSM implementation or the latest delivery-branch fixes.
- Render is on the free 512 MiB plan in Frankfurt with one instance.
- The latest recorded OOM kills occurred on 28 December at 20:46:24Z and 20:47:47Z. The service recovered at 20:48:41Z.
- No request logs or metric samples were returned for 29 December 00:00–15:00 UTC. Do not interpret missing telemetry as proof of stability.
- The controlled API smoke at 28 December 20:54–20:56 UTC returned 200 for core metadata, boundary, integrated dataset and all four CSV exports. Analytical screening returned the expected 503 hold.
- No Render production deployment was triggered from this branch.

Supabase:
- Read-only registry query returned 17 current dataset records. All 17 are marked `review_required`; none is approved.
- The 26-area integrated data, four Sentinel-2 NDVI dates, WorldCover 2021 and WorldPop 2024 remain review-required.
- Governance tables are RLS-enabled. The admin audit chain has one event; invitations and account-state rows are empty. Application record and audit-event tables are empty at the time of inspection.
- The administrator account has no verified MFA factor. The UI setup flow is tested with a simulated session only; live enrollment remains outstanding.

Authentication review:
- The API middleware protects the listed planning-workspace route families with a Supabase Auth /user validation.
- Administrator actions separately check role metadata and require AAL2 plus a verified MFA factor.
- Dataset-storage writes have a dedicated platform-admin check. Data-intake upload routes require an authenticated session.
- Automated CI passed 911 Python tests, Ruff, mypy, TypeScript, Vite production build and 5/5 Playwright tests on the delivery branch.
- Automated tests and source review do not replace a live role-by-role account test.

Persistence review:
- The decision and monitoring stores select PostgreSQL only when both `DATABASE_URL` is present and `UHI_ENABLE_PERSISTENCE=true`. Otherwise they fall back to repository-local SQLite files.
- Render exposes both environment-variable names, but the read-only environment listing does not expose their values. The active persistence mode is therefore not proven.
- Supabase `uhi.application_records` and `uhi.audit_events` currently contain zero rows. This is consistent with no live write test, not evidence that PostgreSQL persistence is broken.
- Monitoring attachments and uploaded artifacts need a separate storage-durability check. Do not claim all workflows are durable from the database configuration alone.
- No production write was performed during this audit.

Scientific and catalogue release status:
- The 0.990 target has not been located in the delivery branch's searchable code or documentation. Its numerator, denominator, units and meaning remain undefined. It must not be used as a release threshold until its original specification is recovered.
- Landsat ST remains rejected for citywide and planning-area thermal analysis for the five selected scenes. Their post-QA support is 0.138% of the study grid, and their native grids are not identical.
- Sentinel-3 remains coarse thermal context only. No neighbourhood-scale thermal claim or composite heat score is approved.
- All 17 registry entries remain review-required. The 26 analysis areas remain provisional planning areas.

Decision and next actions:
1. Keep the analytical-screening gate closed.
2. Do not switch Render production to the delivery branch until a final deployment smoke and memory check can run against the exact candidate commit.
3. Verify the live persistence flag through a safe runtime diagnostic or an owner-side dashboard check. Never expose the secret value.
4. Verify the restricted `uhi_app` database role and run restart-durability tests in an isolated test environment, not by inserting synthetic records into production.
5. Verify Supabase Storage bucket policies and object persistence for uploaded evidence.
6. Complete the live administrator TOTP enrollment and controlled invitation/reviewer flow before enabling real governance operations.
7. Resolve the 0.990 target from its original source or explicitly retire it with a documented decision.
8. Complete a production browser and API acceptance pass after backend deployment.

Evidence:
- Vercel preview deployment: `dpl_CX4a8otShL2eZt8Y221q2GuSXjoC`.
- Render production deployment: `dep-dcpb58ut77fs73abq59g`, commit `2635946aa824a06eb45b71acb18aafb2df0a51dd`.
- GitHub delivery branch candidate: `fa644994fc4f07357de89498737a18ea23b10fad`.


## Entry 027. Trace every operational record and evidence storage path

Status: Storage-path audit found a production durability gap; no production writes performed

Decision records:
- `decision_log.py` selects PostgreSQL only when `postgres_enabled()` returns true.
- Otherwise it creates or uses `data/decision_log.sqlite3` inside the repository working directory.
- The PostgreSQL path writes records and audit events to `uhi.application_records` and `uhi.audit_events` in one database transaction.

Monitoring plans and imports:
- `monitoring_store.py` follows the same PostgreSQL-enabled switch.
- When PostgreSQL persistence is disabled, it falls back to `data/intervention_monitoring.sqlite3` in the application directory.
- The fallback is not a durable production store on the current Render free service.

Monitoring attachments:
- `monitoring_evidence.py` always uses SQLite metadata at `data/monitoring_evidence/evidence.sqlite3` by default.
- Attachment objects are written to a local content-addressed filesystem directory under `data/monitoring_evidence/objects`.
- This code path does not use Supabase Storage, even though the Render service has a configured bucket-name variable and Supabase service-role configuration.
- The Render service is on the free plan and has no verified persistent disk in the service configuration returned by Render.
- Therefore monitoring attachment durability across redeploys or instance replacement is not established. Do not accept real evidence attachments on production until a durable object store and durable metadata path are implemented and tested.

Release consequence:
- Database-backed decisions and monitoring plans are safe for operational use only if `UHI_ENABLE_PERSISTENCE=true` and the runtime connects as the restricted `uhi_app` role.
- Render's environment-variable listing intentionally returns names only, so the active boolean value was not inspected. No assumption is made.
- Local SQLite fallbacks are suitable for local development and controlled demonstrations only.
- Monitoring attachment upload is not suitable for real operational evidence in the current deployment.
- A successful database connectivity check alone would not prove attachment object durability.

Required corrective work:
1. Add a fail-closed production guard for decision and monitoring writes when PostgreSQL persistence is disabled.
2. Disable production monitoring attachment writes until object bytes and metadata are stored in durable services.
3. Prefer Supabase Storage for attachment bytes, with private bucket policies, checksum verification, and authenticated object access.
4. Store attachment metadata and append-only evidence events in PostgreSQL, with transactional registration and deletion rules.
5. Add tests for persistence-off production mode, storage unavailability, upload/read checksum integrity and restart durability.
6. Run these tests in an isolated test environment before enabling operational writes.


## Entry 028. Close the first persistence guard test cycle

Status: Guard implementation committed; corrected stale assertions; final CI rerun queued

Production storage correction:
- Added `_production_storage_block` to the authenticated planning API middleware.
- On Render, decision and monitoring workspace endpoints now return HTTP 503 when PostgreSQL persistence is not enabled. This prevents reads and writes from silently falling back to application-local SQLite.
- On Render, monitoring evidence listing, integrity and download endpoints return HTTP 503 until durable object storage is implemented. This is necessary because attachment metadata and bytes currently live in local SQLite and the local filesystem.
- Local development keeps the existing SQLite demo path.
- The guard runs only after the request has passed Supabase session validation. It does not weaken authentication.
- Added direct tests for Render/local mode and integration tests asserting the actual middleware returns the expected 503 response.

CI evidence and corrections:
- Run 52533927815 on intermediate commit `605efac` failed during data provisioning because that intermediate commit temporarily changed `data/catalogue.json` without updating its checksum manifest.
- Commit `93c6ae1` restored the repository catalogue to the checksum-pinned manifest version. The next run, 52534018349, passed data provisioning.
- That run then reported 920 passed and two stale test expectations: readiness source count expected 12 but the actual expanded registry contained 13; unrecognized provenance count expected 9 but the actual register contained 10.
- Updated those assertions to 13 and 10 in `tests/test_api.py`. No production data or thresholds were changed.
- The persistence guard tests passed in the 922-test run before those two stale assertions failed.

Latest candidate:
- Branch head at this entry: `1ce1c88e1e426db1bf74f4416577c76e1c4431b7`.
- Python checks run 52534455977: queued; no conclusion yet.
- Web application run 52534455913: queued; no conclusion yet.
- Vercel preview for commit `edf94aa` is queued. Earlier frontend build and 5/5 Playwright checks passed on the prior verified candidate.
- Render production remains on `redesign/blue-interface-foundation`. No backend production deployment was triggered.

Next:
1. Wait for the latest Python workflow to complete. Resolve any test, Ruff or mypy failures.
2. Wait for the latest web workflow and preview deployment.
3. Keep the Render production branch unchanged until the new backend guard and full API smoke are verified.


## Entry 029. Recover the original 0.990% Landsat coverage target

Status: Target context recovered; measured coverage is below target under both support interpretations

Original target:
- The earlier discussion confirms the user's 0.990% target referred to Landsat coverage, not a model confidence score.
- The earlier raster diagnostic used 262,646 study-area grid cells. It reported 806 cells valid across all five scenes (0.307%) and 896 cells valid in at least one scene (0.341%).
- The current five-scene audit grid contains 262,667 cells. The 21-cell denominator difference reflects a revised grid and must be stated when comparing diagnostics.
- The target aggregation rule was not specified in the recovered discussion: it is not yet clear whether 0.990% means common support across all scenes or union support across any scene.

Current five-scene audit:
- Raw ST_B10 support: 946 cells, 0.360% of 262,667.
- Post-QA support: 362 cells, 0.138% of 262,667.
- Common valid support across all five scenes: zero cells.
- 0.990% of the current grid corresponds to approximately 2,600 cells.
- Post-QA union support is approximately 13.9% of the target. Raw support is approximately 36.4% of the target.
- The dataset fails the target even under the more permissive union interpretation. It also fails the common-support interpretation.

Decision:
- Record 0.990% as the user-stated Landsat coverage target, with 262,667 as the current denominator.
- Keep the exact union/common acceptance rule open until the original calculation specification is recovered.
- Do not lower the target or relax QA to force a pass.
- Maintain the Landsat publication hold. The selected scenes do not support a citywide or planning-area thermal product.


## Entry 031. Correct the active catalogue path and abandon an unavailable bundle rebuild

Status: Active catalogue reconciled; legacy manifest restored; no Supabase bundle was uploaded

Catalogue path audit:
- The API reads `data/catalogue_current.json` through `CATALOGUE_PATH`. It does not read the legacy `data/catalogue.json`.
- The active `catalogue_current.json` already contained current Sentinel-2, WorldPop, OSM, WorldCover and Landsat acquisition notes. The Landsat note has now been clarified with the 262,667-cell denominator, 946 raw support cells, 362 post-QA cells, zero common cells and the 0.990% target.
- The API data-readiness response now gives evidence-specific labels and notes for Landsat, Sentinel-2, WorldPop, OSM, WorldCover and the 2018 boundary. Landsat is explicitly labelled `Assessed · held`.
- The active source-status counts are preserved. The API test expects 12 sources and 3 assessed sources, including the separately published Sentinel-3 record.

Legacy file and bundle correction:
- An initial edit targeted the unused legacy `data/catalogue.json` and its manifest checksum. This was reversed.
- The manifest has been restored to the last successfully deployed production version. The legacy catalogue again matches its original pinned checksum.
- A temporary bundle-refresh workflow was tested, but the build failed because the remote GitHub runner does not contain the uncommitted Sentinel-2 processing input `data/processed/sentinel2/ndvi_20250904.tif`.
- No new Supabase Storage object was uploaded and no Render environment variable was changed.
- The temporary workflow was removed. The active catalogue is versioned in Git and does not require a deployment-bundle rebuild for this change.

Current branch head at this audit:
- `8ab5e9b2bc35cf78401381a54cc47788d133152a`.
- Python checks run 52535480788: queued.
- Web application run 52535480878: queued.

Decision:
- Keep the restored deployment manifest and existing immutable bundle.
- Continue using `catalogue_current.json` as the API source of truth.
- Do not attempt to rebuild the pinned bundle remotely unless all declared processing inputs are available in the runner or in a separately checksum-verified storage location.


## Entry 032. Verify the live Render database connection and restricted role

Status: Production database health check passed; persistence flag still not exposed

Live read-only check:
- GitHub Actions run 52535754732 called `GET https://urban-heat-intelligence-api.onrender.com/health/database`.
- The live Render API returned `{"status":"ok","database":"connected","schema":"uhi"}`.
- The endpoint's server-side check verifies `current_user = 'uhi_app'` and confirms `uhi.application_records` and `uhi.audit_events` exist.
- This proves the live Render `DATABASE_URL` connects successfully using the restricted `uhi_app` role. No database write was performed.

Supabase role audit:
- `uhi_app` exists, can log in, is not a superuser, cannot create roles or databases, and does not have `BYPASSRLS`.
- Row-level security is enabled on the ten UHI schema tables inspected.
- Backend access policies grant `uhi_app` the required backend operations. The public dataset-registry read policy exposes only records marked published, available and approved; platform-admin JWT claims govern authenticated registry writes.
- The role has additional `TRUNCATE`, `REFERENCES` and `TRIGGER` privileges on `uhi.dataset_registry`. These are not used by the inspected application write paths and should be reviewed for least privilege before a wider operational launch.

Remaining uncertainty:
- Render's safe environment-variable listing does not expose the value of `UHI_ENABLE_PERSISTENCE`.
- The database connection is proven, but whether the decision and monitoring stores are currently configured to select PostgreSQL rather than their SQLite demo fallback is not directly observable from the environment listing.
- The new Render middleware fails closed with HTTP 503 for decision and monitoring workspace paths if PostgreSQL persistence is disabled.
- Monitoring evidence attachments remain disabled on Render until durable object storage is implemented.

Evidence:
- Workflow run: https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/52535754732
- Live database health response: `status=ok, database=connected, schema=uhi`.


## Entry 033. Remove excess runtime-role privileges

Status: Applied and verified in Supabase production

- The Supabase role audit found `uhi_app` had `TRUNCATE`, `REFERENCES` and `TRIGGER` privileges on `uhi.dataset_registry`.
- The application code uses SELECT, INSERT, UPDATE and DELETE for this registry. It does not require the three excess privileges.
- Applied migration `revoke_excess_uhi_app_dataset_registry_privileges` to the production Supabase project.
- Supabase migration history now records version `20261229135824`.
- A follow-up privilege query confirms `uhi_app` now has only DELETE, INSERT, SELECT and UPDATE on `uhi.dataset_registry`.
- Row-level security remains enabled. The role still does not have superuser, role-creation, database-creation or RLS-bypass privileges.

No application records or dataset records were modified.


## Entry 034. Establish the live production API baseline

Status: Read-only production API and CSV smoke passed

GitHub Actions run 52536133153 executed `scripts/production_api_smoke.py` against the live Render API before deploying the delivery branch.

Results:
- HTTP 200: `/health`, `/api/v1/project`, `/api/v1/datasets`, `/api/v1/source-provenance`, `/api/v1/data-readiness`, `/api/v1/boundary`, `/api/v1/integrated-dataset`, `/api/v1/indicator-catalogue`, `/api/v1/indicator-review`, `/api/v1/indicator-readiness`, `/api/v1/worldcover-indicators`, `/api/v1/vegetation-indicators` and `/api/v1/osm-area-indicators`.
- Analytical screening returned HTTP 503, the expected publication hold.
- Integrated dataset contract passed with 26 planning areas.
- Boundary response passed with 26 features.
- WorldCover and vegetation endpoints returned 26 review-required records each.
- OSM area indicators retained review-required status.
- All four CSV exports returned HTTP 200 and non-empty content.
- Optional OSM geometry was intentionally skipped on the old production backend. It will be tested after the bounded delivery-branch backend is deployed.

This establishes that the current production baseline is healthy for core API and CSV operations. It does not prove the new OSM geometry implementation or new persistence guard, because the Render service has not yet deployed the delivery branch.

Evidence:
- Workflow run: https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/52536133153
- Python, Ruff and mypy passed on the immediately preceding code candidate: run 52535856737, with 924 tests passed.
- Frontend typecheck, production build and six Playwright browser tests passed on the immediately preceding candidate: run 52535856776.
- Read-only database health passed: run 52535754732.


## Entry 035. Inspect Render cold start, memory and first-admin bootstrap

Status: Production baseline stable during core smoke; bootstrap retry noise corrected in code

Render runtime evidence:
- The production API woke from its free-instance idle state at 2026-12-29 13:57:18 UTC.
- Startup fetched, installed and verified the checksum-pinned data bundle. Uvicorn reached application startup complete and began serving requests.
- The database health request returned HTTP 200. The subsequent production API smoke completed all core JSON and CSV requests.
- Memory samples from 13:58–14:04 UTC ranged from 75.7 MB to 79.6 MB on the 512 MiB service. CPU remained low. No OOM or restart appeared during the controlled smoke window.
- The optional OSM geometry endpoint was not requested against the old production backend. The memory result therefore does not certify the new overlay; it certifies the core API smoke only.

First-admin startup diagnosis:
- The startup log emitted `First platform administrator bootstrap deferred; API startup will continue (RuntimeError).`
- Supabase confirms the singleton bootstrap marker is already completed for the existing platform administrator. The role is already provisioned.
- The startup function treated an existing platform-admin role as an exception, causing a misleading deferred-bootstrap log on each cold start.
- Updated the startup path to treat an already-provisioned platform administrator as an idempotent no-op. It does not change Auth metadata or the governance marker.
- Added `tests/test_admin_bootstrap_startup.py` to prove an existing platform administrator is not provisioned again.

Verification:
- The idempotence code and new test are committed on the delivery branch.
- Python and web CI runs 52536885906 and 52536885943 are queued for this latest code.
- Live MFA enrollment is still required for the administrator account before privileged governance actions are used.

## Entry 036 — Candidate verification, evidence decision and release readiness

Date: 29 December 2026  
Verified code candidate: `c85b4e6931b02cfa87c900c766bce5900afdb8b9`. Later commits added the post-deployment release-health workflow and updated documentation.

### Automated verification

- Python CI completed with 925 passed tests. Ruff and mypy passed.
- Frontend TypeScript check and Vite production build passed.
- Playwright completed all 7 browser tests. The Sentinel-3 test uses synthetic 26-area boundary, indicator and readiness fixtures, while loading the real published Sentinel-3 planning-area summary. It verifies 1 km resolution, 11 observations, 1,402 valid pixel observations, 26/26 planning areas and the review-required label.
- The dashboard and map caveats were corrected. They report the measured 0.138% post-QA support and mask overlap without claiming that the emissivity mask alone proves the cause of every missing pixel.
- The decision and monitoring workspaces now display explicit persistence limitations returned by the API. Evidence upload failures use the structured top-level API error code.
- `render.yaml` now declares `DATABASE_URL` and `UHI_ENABLE_PERSISTENCE` as unsynchronised settings and retains `healthCheckPath: /health`.

### OSM real-data audit

- Input: 204,374,202 uncompressed bytes and 198,545 source features.
- API parser: streaming JSON parser, 256 MiB maximum uncompressed input and 8 MiB maximum response.
- Output: 13,761 simplified road, amenity and healthcare features; 3,404,424 bytes. The response excludes 184,150 individual building polygons. Area-level OSM indicators remain available.
- Checksums and boundary provenance passed. ODbL attribution is retained.
- GitHub Actions peak RSS: 129.7 MiB, from a 93.98 MiB post-import baseline, or 35.71 MiB incremental peak.
- This is not a Render measurement. The 29 December Render core smoke used 75.7–79.6 MB and had no OOM, but it did not request the optional OSM geometry endpoint. The six 512 MiB OOM terminations from 28 December remain part of the incident history. The candidate OSM endpoint still requires a controlled live Render test.

### Landsat thermal audit

- Five selected scene footprints cover the study boundary.
- Study grid: 262,667 cells.
- Raw ST_B10 union: 946 cells, 0.360%.
- Post-QA union: 362 cells, 0.138%.
- Raw common support: 856 cells.
- Common post-QA support across all five scenes: zero.
- For every selected scene, valid ST_B10 pixels coincide with valid ST_EMIS and ST_EMSD pixels. The probe found zero valid ST_B10 pixels without emissivity support and zero emissivity-supported pixels without ST_B10. This is consistent with missing/rejected emissivity coverage limiting the selected product, while QA masking further reduces support.
- The user-specified 0.990% coverage target is not met. Keep Landsat withheld from citywide and planning-area thermal screening. Do not relax the threshold.
- Sentinel-3 remains the available broad thermal context: 11 daytime observations, 1,402 valid pixel observations, 26/26 provisional planning areas, approximately 1 km resolution, review required.

### Data and provenance state

- API catalogue: 12 sources, 3 assessed, 6 downloaded and 3 planned.
- Supabase dataset/report registry: 17 records, all review_required.
- Analytical indicator registry: 15 profiles, all review_required.
- Source-provenance endpoint: 1 partial record, 0 complete records and 9 unrecognized discovery records.
- The 26 planning areas remain provisional. No composite heat-risk score or intervention ranking is approved.
- WorldPop coverage remains below 95% in 13 planning areas, with a minimum of 53.16%. Coverage-adjusted sensitivity is not an approved population estimate. Sentinel-2 is single-scene context, WorldCover lacks local accuracy validation, and OSM completeness is unknown.

### Governance and deployment state

- Post-migration Supabase checks confirm no `TRUNCATE`, `REFERENCES` or `TRIGGER` privileges for `uhi_app` anywhere in schema `uhi`. All 10 UHI tables have RLS enabled and are owned by `postgres`. Migration `20261229135824` is recorded.
- The read-only production database health check passed with the `uhi` schema and `uhi_app` role. It does not establish that `UHI_ENABLE_PERSISTENCE` is true. The live flag value remains unknown.
- The candidate storage guard blocks decision and monitoring writes on Render if PostgreSQL persistence is disabled. Evidence attachment routes remain disabled on Render until durable object storage exists.
- The first-admin startup path is idempotent. The actual administrator MFA factor has not been verified or enrolled.
- The delivery branch has not been deployed to Render. Production remains on `redesign/blue-interface-foundation` at `2635946aa824a06eb45b71acb18aafb2df0a51dd`. The live Render health-check path is empty even though the blueprint specifies `/health`.
- The last ready Vercel preview is `fe844dc1`. It includes the thermal caveat updates but predates later persistence-status UI changes. Production Vercel has not been promoted.
- The original pinned catalogue, provenance and manifest files were restored to the last successful production commit. The attempted bundle refresh failed before upload because the GitHub runner lacked the original Sentinel-2 and WorldCover processing rasters. The incomplete workflow was removed. No new Supabase bundle was uploaded and the Render bundle digest was not changed.
- A post-deployment Render release-health workflow is committed. It checks database role, persistence mode, storage mode, API smoke, CSV exports, release labels and optional OSM geometry after a production-branch deployment. It has not run because the candidate has not been deployed.

### Current release decision

The candidate is suitable for a carefully labelled portfolio demonstration with the evidence limitations visible. It is not yet an operational release. Do not publish analytical screening, a citywide thermal surface, a composite heat-risk score or an intervention ranking. A controlled Render deployment and release-health run, confirmation of the persistence setting, live OSM endpoint test and real MFA enrollment remain outstanding and require owner approval.


## Entry 036. Close the local-filesystem data-intake write path

Status: Guard and UI changes committed; latest CI pending

Finding:
- A route-by-route storage audit found that `/api/v1/data-intake/artifacts` and `/api/v1/data-intake/geojson` wrote uploaded files and review manifests to Render's local filesystem.
- The existing production guard covered decision and monitoring records plus monitoring evidence, but it did not cover these data-intake routes.
- The GeoJSON intake UI also omitted the Supabase access token on its requests. The raster/tabular intake UI sent a token on upload but not on inventory and review-history requests.

Changes:
- Added both data-intake route prefixes to the authenticated planning-workspace boundary.
- Added a fail-closed Render storage response with code `durable_artifact_storage_unavailable`. It blocks uploads, inventory and review-manifest routes until durable object storage is configured. The response explicitly confirms no file was saved.
- Extended `/health/database` with `data_intake_storage`, which reports `disabled_on_render` on Render and `local_filesystem` in local development.
- Updated the GeoJSON and raster/tabular intake workbenches to send verified Supabase session tokens.
- The workbenches now hide their upload forms when the server reports unavailable durable storage. They display the reason instead of presenting a working upload action.
- Added direct guard tests, an authenticated API integration test and health-response assertions.
- Extended the post-deployment Render acceptance workflow to verify data-intake storage is disabled.

Decision:
- Do not accept real data-intake uploads or review manifests on Render until the implementation stores both file bytes and review history durably.
- Local development retains the existing local-filesystem workflow for testing.

Verification:
- Latest branch commit: `9c4aba26ba0f96ee5b6eeac0627d37dcee4566da`.
- Python checks run 52538995452: queued.
- Web application run 52538995348: queued.


## Entry 037. Verify the complete fail-closed storage boundary

Status: Backend and frontend CI passed

Storage boundary:
- Decision records and monitoring plans/imports/alert reviews use PostgreSQL when enabled; Render returns HTTP 503 rather than falling back to SQLite when persistence is disabled.
- Monitoring evidence attachments and integrity endpoints are disabled on Render until durable object storage exists.
- Raster/tabular and GeoJSON intake uploads, inventory and review-manifest routes are authenticated and disabled on Render until durable object storage exists.
- Supabase dataset storage remains the durable upload path for the existing dataset-storage workflow.
- The database health endpoint reports the planning-record store mode, monitoring evidence availability and data-intake storage mode without exposing secrets.

Latest verification:
- Python workflow run 52539196096: 930 tests passed; Ruff passed; mypy passed.
- Web workflow run 52538995348: TypeScript passed; production build passed; all 7 Playwright browser tests passed.
- The data-intake guard tests cover the artifact inventory, GeoJSON intake and review routes with PostgreSQL enabled, and confirm the local-development path remains available.
- The health endpoint tests cover both PostgreSQL-enabled and Render-blocked modes.
- No production data-intake upload or review record was written during verification.

Release decision:
- Keep data-intake and monitoring evidence uploads disabled on Render until their file bytes and review history use durable object storage.
- Do not label these workflows operational or accept real files through the local-filesystem path.
- The branch is ready for a fresh Vercel preview and final release review. Render and Vercel production have not yet been updated from this branch.


## Entry 038. Record Vercel deployment quota blocker

Status: Latest preview deployment blocked by Vercel account limit; no deployment created

- Requested a fresh Vercel preview from delivery branch commit `c590b3c955bda0c2df738ef66cf2b24e82aa22ed`.
- Vercel rejected the deployment with HTTP 402, resource `api-deployments-free-per-day`, reporting more than 100 deployments in the current 24-hour window and `retryAfter=86400`.
- No deployment was created and no project settings or billing configuration were changed.
- The last ready preview remains commit `fe844dc1`, which predates the latest storage and data-intake UI changes.
- The Vercel deployment API must not be retried until the limit resets or the project owner resolves the account limit.
- Production Render and Vercel remain on their existing baseline branches. The delivery PR remains draft and unmerged.

User action required:
- Resolve the Vercel deployment quota/billing limit, or wait for the reported 24-hour reset, before requesting the latest preview and production promotion.


## Entry 039. Verify the data-intake storage warning in a browser

Status: Passed

- Added a Playwright scenario with an authenticated reviewer session.
- Mocked the Render response for both raster/tabular and GeoJSON intake routes as HTTP 503 with code `durable_artifact_storage_unavailable`.
- Verified that both upload forms disappear and the user sees the durable-storage explanation.
- The browser test also confirms the components use the authenticated session before requesting the intake register.
- Latest web workflow run 52540107943: TypeScript passed, production build passed and all 8 Playwright tests passed.
- Latest Python workflow run 52540107906: 930 tests passed, Ruff passed and mypy passed.

This verifies the user-facing fail-closed state. It does not enable file uploads on Render; those remain disabled until durable object storage and review history are implemented.

## Entry 037 — Production merge and live acceptance

Date: 29 December 2026  
Production branch: `redesign/blue-interface-foundation`  
Merge commit: `500878155451a0a77e836f5db216687f788fbbde`  
Merged pull request: #23  
Render deploy: `dep-dcps89jbc2fs73aaoqp0` — live  
Vercel production deployment: `dpl_8vDDQAVBwTX8fT2BdmX3nYLsCcHf` — READY

### Deployment verification

- GitHub PR #23 merged successfully into the production branch.
- Render built and deployed the merge commit. The deployment became live.
- The API started successfully. `/health` and `/health/database` returned HTTP 200.
- Production database health confirms PostgreSQL connected as `uhi_app`, persistence enabled, planning records stored in PostgreSQL, evidence attachments disabled on Render, and data-intake file storage disabled on Render.
- Vercel production deployment built successfully from the same merge commit and reached READY. The production alias is `https://urban-heat-intelligence-psi.vercel.app`.

### Post-deployment acceptance

All four GitHub Actions workflows passed on merge commit `500878155451a0a77e836f5db216687f788fbbde`:
- Python checks: passed.
- Web application: type check, production build and browser smoke tests passed.
- Production API acceptance smoke: passed.
- Render release acceptance: passed.

Production API acceptance confirmed:
- 13 core JSON endpoints returned HTTP 200.
- Analytical screening returned HTTP 503, correctly preserving the evidence publication hold.
- Integrated dataset and boundary each returned 26 planning areas/features.
- WorldCover and vegetation each returned 26 review-required records.
- OSM map geometry returned 13,761 features.
- All four CSV exports returned HTTP 200.
- Evidence-specific readiness labels and Landsat publication hold were present.

### Remaining release limitations

- The Landsat five-scene post-QA coverage remains 0.138%, below the 0.990% target. Common post-QA coverage across all five scenes remains zero. No threshold was relaxed.
- Sentinel-3 remains broad approximately 1 km thermal context, not neighbourhood-scale heat evidence.
- The 26 planning areas remain provisional. No composite heat-risk score or intervention ranking is approved.
- All 17 dataset/report registry artifacts and all 15 analytical indicator profiles remain review_required.
- Monitoring evidence attachments and data-intake uploads remain disabled on Render pending durable object storage.
- Startup logged that first platform administrator bootstrap was deferred after a RuntimeError. API startup continued. A real administrator MFA enrollment has not been verified.

Release decision: the production application is deployed and its automated acceptance checks pass. The application is operational as an evidence-limited decision-support prototype. It is not approved for analytical heat-risk screening or intervention ranking. The scientific evidence and governance limitations above remain active.

## Entry 037 — Production merge and post-deployment acceptance

Date: 29 December 2026  
Pull request: #23 — merged.  
Merge commit: `500878155451a0a77e836f5db216687f788fbbde`.  
Production branch: `redesign/blue-interface-foundation`.

### Deployment records

- Render API service: `urban-heat-intelligence-api`.
- Render merge deploy: `dep-dcps89jbc2fs73aaoqp0`, subsequently superseded by documentation-only production commit `7524c2a66f03cb002eeac457ff0e80876c1f33ba`.
- Latest inspected Render deploy: `dep-dcps9i0ikf0c7390kn1g`, status live, commit `7524c2a66f03cb002eeac457ff0e80876c1f33ba`.
- Render fetched and checksum-verified the deployment data bundle on startup. Application startup completed, the first-admin bootstrap reported that it had already completed and made no changes, and Render reported the service live.
- Vercel production deployment: `dpl_8vDDQAVBwTX8fT2BdmX3nYLsCcHf`, status READY, merge commit `500878155451a0a77e836f5db216687f788fbbde`. Production aliases include `urban-heat-intelligence-psi.vercel.app`, `urban-heat-intelligence-chico-mkandawires-projects.vercel.app` and the linked Git branch alias.

### Render release acceptance

Workflow `Render release acceptance` completed successfully on the merge commit. The live database health contract reported:
- Database connected.
- Application persistence enabled: true.
- Planning record store: PostgreSQL.
- Evidence attachment store: disabled on Render.

The release smoke test passed:
- All 13 core JSON endpoints returned HTTP 200.
- All four CSV exports returned HTTP 200.
- Integrated dataset and boundary each returned 26 planning areas/features.
- WorldCover and vegetation returned 26 review-required records each.
- OSM area indicators retained review-required status.
- Live OSM geometry endpoint returned 13,761 features.
- Evidence-specific readiness labels and the Landsat publication hold were present.
- Analytical screening returned HTTP 503 as expected because the evidence gate remains closed.
- The script ended with `PASS all production API smoke checks`.

### Runtime observations

- Render logs show successful startup and repeated HTTP 200 health and core data requests after deployment.
- The OSM geometry endpoint was included in the production smoke and passed. This closes the prior uncertainty about whether the endpoint works on the Render runtime.
- No OOM termination appears in the inspected post-deployment log window. This does not erase the six OOM events from 28 December, but the new OSM request path has now been exercised successfully on the live service.
- The Render service configuration API still reports an empty platform `healthCheckPath`, despite successful external `/health` requests and the `render.yaml` declaration. This is a remaining configuration discrepancy, not a failed application health endpoint.

### Remaining release limitations

- The first-admin bootstrap is idempotent and already completed. Actual administrator MFA enrollment has not been verified.
- Evidence attachments remain disabled until durable object storage is configured.
- The 0.138% Landsat post-QA support remains below the 0.990% target. Analytical screening must remain unpublished.
- All indicator profiles remain review-required, provenance reconciliation remains incomplete and the 26 planning areas remain provisional.
- Production deployment is complete. Scientific validation and the remaining governance tasks are not complete.
