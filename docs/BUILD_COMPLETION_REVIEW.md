# 100-Prompt Build Completion Review

## Scope

This review records the state of Urban Heat Intelligence after the 100-prompt implementation cycle. It is a build checkpoint, not a production-readiness certificate, scientific validation, or deployment approval.

Repository: `MkandawireChico/urban-heat-intelligence`  
Working branch: `fix/mypy-and-spatial-compatibility`  
Review date: 2026-11-25  
Pull request: [#5](https://github.com/MkandawireChico/urban-heat-intelligence/pull/5)

## Delivered foundations

### Geospatial and analytical processing

- Boundary, GeoJSON, raster, CSV and provenance inspection.
- WorldPop raster validation, alignment, population conservation checks and zonal summaries.
- Landsat surface-temperature quality screening, temporal selection, composites and trend screening.
- Raster-to-boundary compatibility, valid-pixel coverage and analysis-grid readiness checks.
- Ward-level analytical dataset compilation.
- Explicit NoData, zero, missingness, support and uncertainty handling.

### Indicator and decision support

- Multi-source indicator profiles and appraisal gates.
- Indicator comparability checks across periods and geographies.
- Intervention feasibility and lifecycle cost assessment.
- Equity assessment framework and decision traceability.
- Budget-constrained portfolio enumeration and uncertainty stress testing.
- No automatic policy winner, composite equity index, or unsupported cooling/health benefit claim.

### Monitoring and auditability

- Persistent versioned monitoring plans and append-only hash-chained history.
- Multiple output and outcome indicators with independent baselines, targets and observations.
- Observation evidence attachments, integrity reporting and controlled review/correction.
- CSV preview, import lifecycle controls and committed-row receipts.
- PDF reporting and portable ZIP audit exports.
- Frozen plan/evidence snapshot identities and independent export verification.
- Coordinated evidence and monitoring database backup, verification and isolated staged restore.
- Recovery checks for event history, alert reviews, import batches, observation links, reviewed attachments and correction-history references.

## Recovery operator procedure

Run from the repository environment with the API stopped or all application writes paused. Use a new destination for every backup and restore drill.

1. Configure persistent paths. Set `HEATADAPT_MONITORING_DB` and `HEATADAPT_EVIDENCE_DIR` to the live stores.
2. Pause writes to both stores. The CLI flag is an operator attestation. It does not stop application processes.
3. Create a coordinated package:

```bash
heatadapt-backup-monitoring \
  --backup-to /secure/backups/monitoring-YYYYMMDD \
  --writes-paused
```

4. Verify the package:

```bash
heatadapt-backup-monitoring \
  --verify /secure/backups/monitoring-YYYYMMDD
```

5. Inspect the JSON output. Continue only when the top-level status and `recovery_report.status` both equal `verified`, with zero held checks.
6. Run an isolated restore drill into a new directory:

```bash
heatadapt-backup-monitoring \
  --restore-to /secure/restore-tests/monitoring-YYYYMMDD \
  --from-backup /secure/backups/monitoring-YYYYMMDD \
  --writes-paused
```

7. Inspect the staged `recovery_report`. Confirm `activation_performed` is false. Do not point a live service at the staged directory as part of this procedure.
8. Retain the backup, verification output, restore output, operator, timestamps and storage location under the organisation's approved retention policy.
9. Resume writes only after the backup operation is complete and the operational owner authorises resumption.

The backup stores are copied sequentially, not through a global cross-database transaction. The write-pause declaration is not independently enforced. A successful staged restore does not test service startup, application configuration, permissions, API integration, network access or production cutover.

## Outstanding release gates

These items remain open. The 100-prompt milestone does not close them.

### 1. Automated verification

- GitHub Actions results for the latest commits have not provided actionable execution logs. No claim is made that the full test suite, Ruff, MyPy or web build passes.
- Run the Python test suite, Ruff, MyPy and frontend production build in a functioning CI runner.
- Resolve every failure and retain run URLs and artefacts.
- Add an end-to-end test against disposable monitoring and evidence databases, including backup, verification and staged restore.

### 2. Security and operations

- Add authentication, organisation/site-level authorisation and role-based permissions to monitoring, evidence upload/download, decision and data-intake routes.
- Add malware scanning, upload rate limits, request-size limits at the reverse proxy, access logging and security monitoring.
- Define retention, deletion, backup encryption, key management, off-site storage and restore objectives.
- Validate secrets, CORS, TLS, database permissions, filesystem permissions and deployment configuration.
- Complete a production-like restore and service-startup drill before relying on the recovery process.

### 3. Local data and scientific validation

- No real Blantyre WorldPop raster or Landsat-derived ward estimates have been produced in this build.
- Obtain authoritative, licensed and versioned Blantyre boundaries and document their legal/administrative status.
- Obtain and validate population and satellite source data, processing versions, acquisition windows and licences.
- Review analysis-grid CRS and resolution with a qualified GIS analyst. Do not treat example EPSG or resolution values as approved defaults.
- Validate temporal comparability, raster support, missingness and population conservation using actual source data.
- Obtain local review of indicator definitions, denominators, vulnerability proxies, intervention feasibility and equity safeguards.
- Do not publish ward rankings, heat-risk scores, intervention effects or health claims before the required evidence and validation gates pass.

### 4. Product completion

- The spatial dashboard panel is still an illustrative empty state until validated spatial datasets are connected. It is not a live GIS map.
- Connect the web application to deployed API services and persistent storage.
- Add deployment configuration, environment-specific settings, migrations, monitoring, backups and documented rollback.
- Conduct accessibility, browser, mobile, performance and usability testing.
- Review API error handling, pagination, query limits and large-raster processing under realistic workloads.

### 5. Governance and review

- Review the stacked pull-request dependency chain and reconcile branch bases before merging.
- Obtain independent code review for the monitoring recovery, evidence integrity and report-generation modules.
- Confirm licence compatibility and source attribution for all external datasets.
- Approve a data governance and publication protocol with named institutional owners.

## Completion decision

The 100-prompt implementation cycle has produced a substantial research and engineering foundation, including geospatial processing, equity-aware decision support, monitoring, audit exports and a coordinated recovery workflow.

The repository is not yet production-ready and does not yet contain validated Blantyre heat or population results. Pull request #5 remains draft and unmerged. No merge or deployment is authorised by this review.

The next phase should prioritise executable CI, security controls, authoritative local data acquisition, independent scientific review and a production-like recovery drill.


## Phase 2 progress update — 2026-11-28

The first Phase 2 source-discovery and boundary-governance increment is documented on this branch.

### Completed in this increment

- Added `docs/BLANTYRE_DATA_SOURCE_INVENTORY.md` with candidate boundary, population, census and Landsat sources, licensing, vintages and acquisition controls.
- Added `docs/BLANTYRE_BOUNDARY_DECISION.md` distinguishing Blantyre City planning/council geography from the MEC's proposed electoral ward geography.
- Identified the Blantyre City Council Directorate of Town Planning and Estates Services as the priority source for its city GIS geodatabase and current planning ward polygons.
- Added `docs/BLANTYRE_GIS_DATA_REQUEST_TEMPLATE.md`. This is a draft request and has not been sent.
- Added `data/reference/blantyre_city_2018_ward_population.csv`, a transcription of the NSO 2018 city ward population table.
- Added provenance and use restrictions in `data/reference/README.md`.
- Added `tests/test_blantyre_reference_data.py` to reconcile the 23 ward records and their male/female/city totals.

### Data findings

The NSO 2018 Blantyre City report lists 23 city wards and a city total of 800,264. The transcribed 23 ward totals sum to 800,264; male counts sum to 401,172 and female counts to 399,092.

The April 2024 Draft Blantyre Urban Structure Plan also describes 23 city wards. The MEC's 2022 boundary-review material for the 2025 elections separately describes 27 proposed Blantyre City electoral wards across nine constituencies. These geographies are not interchangeable. The NSO 2018 counts must not be joined to the proposed electoral geography without a reviewed crosswalk and defensible allocation method.

### Still blocked

- The World Bank Blantyre City ZIP was identified but could not be downloaded in this session. Its geometry has not been inspected.
- No current City Council ward polygon file has been received or verified.
- No WorldPop raster or Landsat scene has been acquired.
- The new CSV reconciliation test has been added but has not been executed in a functioning CI runner.
- The latest observable GitHub Actions attempts reported failures without available job steps or downloadable logs. The latest documentation commits have no workflow run records returned by the connected GitHub interface. No test/build success is claimed.

### Next release gate

Obtain the current Blantyre City Council GIS boundary and ward layer, together with metadata and written confirmation of its administrative purpose and effective date. Then validate geometry and ward IDs before any ward-level raster analysis.


## Phase 2 progress update — data acquisition runbook

- Corrected the Landsat discovery boundary-validation message. It now refers to a single dissolved city outline rather than an outdated fixed ward count.
- Added a regression assertion for the boundary-validation message.
- Added `docs/BLANTYRE_DATA_ACQUISITION_RUNBOOK.md` with reproducible commands for source boundary inspection, WorldPop raster acquisition, Landsat STAC discovery and scene-asset download.
- Linked the runbook from the README.

The commands are documented but have not been executed against an approved Blantyre boundary. The City Council GIS request remains unsent, and no WorldPop or Landsat data acquisition is claimed. CI execution remains unverified because the connected GitHub interface returns failed jobs without step summaries or downloadable logs.


## Phase 2 progress update — regression-test correction

- Corrected the new Landsat boundary-validation regression test to request pytest's `capsys` fixture before reading captured stderr.
- Confirmed the test now declares `capsys` in its function signature and checks the intended message.
- GitHub Actions still reports failed Python and web jobs. The connected GitHub interface exposes neither step summaries nor downloadable job logs, so the underlying CI failure is unresolved. The code change is not represented as a passing test.


## Phase 2 progress update — public-data-only acquisition decision

- Removed dependence on a Blantyre City Council GIS request from the active data-acquisition strategy.
- Added a public-data-only plan covering the World Bank 2018 Blantyre City ward archive, MapAction 2023 map, NSO 2018 ward population table, WorldPop, USGS Landsat, UN SALB and an optional Zenodo residential-area dataset.
- Set explicit fallback rules: use the World Bank ward layer only as a historical public geography after retrieval and validation; do not derive polygons from the MapAction PDF; do not substitute proposed/reviewed MEC electoral wards; restrict outputs to city-wide analysis if no valid ward vector is available.
- Updated the README to identify the active plan and the historical status of the Council request template.

No new boundary, population raster, residential-place file or Landsat scene is claimed as acquired. The next data gate is retrieval and inspection of the public World Bank ward archive, followed by documented acquisition of WorldPop and Landsat assets. The CI failures remain unresolved because job steps and logs are unavailable through the connected GitHub interface.


## Phase 2 progress update — first reproducible Blantyre baseline

- Derived a ranked 23-ward population profile from the existing NSO 2018 census reference table.
- Added `analysis/reference/blantyre_2018_population_profile.csv` with exact population shares, male/female composition, sex ratios and cumulative population shares.
- Added `analysis/reference/BLANTYRE_2018_POPULATION_PROFILE.md` with reconciled descriptive findings and explicit interpretation limits.
- Added `scripts/build_blantyre_2018_population_profile.py` to reproduce the derived CSV from the source reference table.
- Added automated tests for ranking, total reconciliation and rejection of incomplete/unreconciled input.
- Identified NSO/OCHA COD-AB version 02 Level 2, valid from 5 April 2023, as a public city-wide Blantyre City boundary fallback. It is a city-district polygon and cannot support ward-level outputs.
- Updated the README and public-data-only plan.

The census baseline is a valid descriptive result from the existing historical reference data. It does not measure heat, exposure, vulnerability or current population. No new GIS boundary, WorldPop raster or Landsat scene is claimed as acquired. The World Bank ward archive and the NSO/OCHA city-district geometry still require retrieval and validation. CI remains failed and undiagnosed because GitHub returns no step summaries or job logs.


## Phase 2 progress update — reproducible city-boundary retrieval route

- Confirmed a second public route to the NSO/OCHA COD-AB version 02 Level 2 boundaries through the CRAN `mwmapdata` package.
- Added `scripts/export_blantyre_city_boundary.R` to export exactly one Blantyre City city-district feature as EPSG:4326 GeoJSON after checking required attributes, CRS and geometry validity.
- Added a metadata sidecar identifying source version, package version, feature name/code, region, administrative level and interpretation limit.
- Updated the public-data plan and README.

The export helper has been committed but has not been executed in this environment. No geometry file is yet claimed as acquired or validated. It provides city-wide analysis only; ward analysis still depends on retrieval and validation of the separate World Bank 2018 ward archive. The helper requires R plus the `mwmapdata` and `sf` packages.


## Phase 2 progress update — 2026-11-30

### Boundary asset status corrected

The earlier review understated the boundary acquisition status. The user-supplied World Bank Malawi City Extents Blantyre archive was received and structurally inspected. The repository records its source SHA-256 in `data/boundaries/world_bank/blantyre_city_2018.json`. The archive contains 26 polygon features in EPSG:32736. The recorded checks found 26 unique names and source IDs, no null or empty geometries, no invalid polygons, no positive-area overlaps, and a dissolved area of approximately 236.38 km².

The original archive and processed GeoJSON/GeoPackage delivery are supplied separately and are not committed to Git. The recorded checks do not establish completeness, absence of gaps, positional accuracy or current legal/planning authority.

A critical geography mismatch remains open: the source contains 26 polygons, while the NSO 2018 Blantyre City census table contains 23 wards. These units must not be assumed equivalent. The census population table must not be joined to the 26 polygons until names, identifiers and spatial correspondence have been reconciled through a reviewed crosswalk. Ward-level population-weighted temperature and ward comparisons remain on hold.

The World Bank boundary is provisional, dated 2018, and suitable only for pipeline development and initial spatial screening pending current-authority review. The separate NSO/OCHA COD-AB v02 export helper is an independent city-district reference route; it is not a ward layer and has not yet been executed.

### Additional boundary export checks

- The COD-AB export helper now rejects empty or non-polygon geometry, indeterminate validity, missing administrative identifiers, non-finite area/coordinates and extents outside a broad Malawi coordinate envelope.
- It calculates area in UTM zone 36S and records the WGS84 bounds and representative point in a metadata sidecar.
- These checks improve reproducibility but do not replace execution against the package or independent review of the resulting geometry.

No WorldPop raster or Landsat scene is claimed as acquired. No measured Blantyre heat or population results are claimed. CI remains unverified until actionable logs are available.
