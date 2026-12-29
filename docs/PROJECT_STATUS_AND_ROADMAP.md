# Urban Heat Intelligence: Project Status, Roadmap and Deliverables

**Status date:** 29 December 2026  
**Project version:** 0.1.0  
**Study area:** Blantyre, Malawi  
**Current execution branch:** `delivery/20-hour-completion`  
**Production baseline branch:** `redesign/blue-interface-foundation`  
**Repository:** https://github.com/MkandawireChico/urban-heat-intelligence

> This document is the project-level source of truth for delivery status and remaining work. It distinguishes implemented code, deployed infrastructure, verified behaviour, pending data acquisition and future deliverables. A feature appearing in the repository does not mean its outputs have been validated for Blantyre.

> **Current execution authority:** [20-Hour Delivery Plan](20_HOUR_DELIVERY_PLAN.md). The historical roadmap below contains older status snapshots and deferred phases. Use the new plan for the 29 December 2026 audit, current blockers, acceptance criteria and active execution sequence.


## Current delivery snapshot: 29 December 2026

This section supersedes the older status snapshots below. The active execution record is [20-Hour Execution Log](20_HOUR_EXECUTION_LOG.md), and acceptance criteria are in [20-Hour Delivery Plan](20_HOUR_DELIVERY_PLAN.md). Draft pull request: [PR #23](https://github.com/MkandawireChico/urban-heat-intelligence/pull/23).

Verified code candidate: `f14c2d71bfc45b1364380e8794e966d39f89707a`. The branch contains subsequent documentation and release-workflow commits. The live head SHA is shown in [PR #23](https://github.com/MkandawireChico/urban-heat-intelligence/pull/23).

### Verification evidence

- Python CI: 930 tests passed. Ruff and mypy passed.
- Frontend: TypeScript check and Vite production build passed. All 8 Playwright browser tests passed, including the Render data-intake storage-unavailable state.
- OSM real-data audit: 204,374,202-byte uncompressed extract, 198,545 source features. The simplified map response contains 13,761 road, amenity and healthcare features, totals 3,404,424 bytes and omits 184,150 individual building polygons. GitHub Actions peak RSS was 129.7 MiB. Render runtime verification is still pending.
- Landsat five-scene audit: 262,667 study-grid cells; 946 raw ST_B10 support cells (0.3602%); 362 post-QA cells (0.1378%); zero common post-QA cells across all five scenes. All scene footprints cover the study boundary. Valid ST_B10, ST_EMIS and ST_EMSD masks coincide in the selected scenes. The 0.990% target is not met.
- Production API baseline smoke: 13 JSON endpoints and all four CSV exports passed against the existing Render deployment. Analytical screening correctly returned HTTP 503.
- Live database health: Render connected to schema `uhi` using the restricted `uhi_app` role. Core smoke memory was 75.7–79.6 MB on the 512 MiB service. The optional OSM geometry route was not requested against the old backend.

### Evidence and scientific status

- Sentinel-3 provides 11 daytime observations, 1,402 valid pixel observations and summaries for 26/26 provisional planning areas at approximately 1 km. This is broad morning thermal context, not neighbourhood-scale heat evidence.
- The catalogue contains 12 sources: 3 assessed, 6 downloaded and 3 planned. All 17 dataset/report registry artifacts and all 15 analytical indicator profiles remain `review_required`.
- Source provenance reports 1 partial record, 0 complete records and 9 unrecognized source-discovery records. Provenance reconciliation remains incomplete.
- The 26 planning areas remain provisional. No composite heat-risk score or intervention ranking is approved. Analytical screening remains unpublished.
- WorldPop coverage is below 95% in 13 planning areas, with a minimum of 53.16%. Coverage-adjusted sensitivity is not an approved population estimate. Sentinel-2 remains single-scene context, WorldCover has no local accuracy validation, and OSM completeness is unknown.
- The five selected Landsat scenes are not suitable for citywide or planning-area thermal analysis. The union-versus-common interpretation of the 0.990% target still needs formal definition.

### Governance and storage safety

- Supabase migration `20261229135824` was applied. The `uhi_app` role no longer has `TRUNCATE`, `REFERENCES` or `TRIGGER` privileges on `uhi.dataset_registry`. The ten inspected UHI tables have RLS enabled.
- The database health endpoint now reports the active planning-record store mode. If PostgreSQL persistence is disabled on Render, decision and monitoring record routes fail closed with HTTP 503 instead of using SQLite.
- Monitoring evidence attachments, raster/tabular data-intake uploads, GeoJSON intake and their review manifests are disabled on Render until durable object storage is configured. The corresponding UI forms are hidden and explain the limitation.
- Existing Supabase dataset-storage routes remain the durable file-storage path.
- First-admin startup is idempotent when a platform administrator already exists. Real administrator MFA enrollment remains outstanding.
- Render's live `UHI_ENABLE_PERSISTENCE` value is not exposed by the safe environment-variable listing. The new health response will confirm whether planning records use PostgreSQL or are blocked once deployed.

### Deployment status and blockers

- Render production remains on `redesign/blue-interface-foundation` at `2635946aa824a06eb45b71acb18aafb2df0a51dd`. The delivery API has not been deployed.
- Render recorded six 512 MiB OOM terminations on 28 December. The 29 December core smoke stayed below 80 MB, but did not exercise the OSM geometry route.
- The last ready Vercel preview is commit `fe844dc1`. It predates the latest storage-status and intake-form changes.
- A fresh Vercel preview request was rejected with HTTP 402 because the team reached Vercel's 100 API-deployments-per-day limit. Vercel reports a 24-hour retry window. No deployment was created by the failed request. The current branch has not been promoted to Vercel production.
- The pinned deployment manifest was restored to the last successful production version. A remote bundle refresh failed before upload because the GitHub runner lacked the original Sentinel-2 processing raster. No new Supabase bundle was uploaded and the Render bundle digest was not changed.
- A post-deployment Render acceptance workflow is prepared. It waits for the new health contract, then tests the API, CSV exports, evidence-specific readiness labels and optional OSM geometry.

Release status: the code candidate passes automated backend and frontend checks, and the existing production API baseline is healthy. The project is not yet an operational release. Render deployment, a current Vercel deployment, live OSM geometry verification, persistence-mode confirmation and real MFA enrollment remain outstanding. The scientific screening gate stays closed until the thermal coverage and provenance requirements are met.

### Monitoring and decision cross-links

Monitoring plans now resolve an optional decision ID against the current decision-register record. Save-time checks include identity, record version/hash, boundary-version consistency and evidence-link IDs. Decision-register cards display monitoring plans referencing each decision. Monitoring JSON snapshots preserve the resolved decision version/hash and distinguish matched from unmatched evidence references. Feasibility assessment IDs remain operator-supplied references and are explicitly marked unverified because no persistent feasibility lookup or audit endpoint exists yet. Runtime checks remain pending.


### Decision, monitoring and evidence cross-register integration

### Immutable decision and evidence snapshots

The saved monitoring manifest stores both source-version values for each matched evidence ID. Reopening a plan compares its pinned decision version/hash with the current decision record and surfaces subsequent changes without mutating the saved monitoring version.

Monitoring manifests now preserve the linked decision version and record hash plus matched evidence source versions, appraisal states, Blantyre relevance and reciprocal-link state. Backend validation checks snapshot structure and reference membership. Decision Register cards compare the pinned decision version/hash against the current record and identify unpinned legacy plans. Focused unit tests were added for valid snapshots and invalid version, hash and evidence-reference cases. Tests have not been run, per the deferred verification plan.



Monitoring plans resolve linked decision records and compare boundary versions before save. Evidence references are checked against both the decision evidence links and the evidence register source versions, with missing references, version conflicts, absent reciprocal links and unappraised sources reported separately. Decision Register cards display the linked plan version, site, boundary comparison, feasibility reference, evidence-reference count and record-hash prefix. A resolved cross-reference does not establish evidence validity or intervention impact. Runtime verification remains pending.

## Delivery update: 20 December 2026
### Monitoring report and audit validation

The monitoring workspace now validates saved record identity, hashes, indicator identifiers and summary counts against observation detail. Audit events are checked for sequence, hash-link continuity, unique hashes, chronology and final snapshot reconciliation. CSV export uses spreadsheet-safe escaping, UTF-8 BOM and CRLF. JSON export records loaded plans, alerts, alert reviews and selected-plan audit evidence with its API-reported verification state and interpretation limits. These frontend controls are committed; runtime verification remains pending.


## Browser-side audit history reconciliation

The decision workbench validates the audit event sequence before display or export. Event versions must be contiguous from version 1, each event's previous hash must match the preceding event hash, event hashes must be unique and well-formed, timestamps must be chronological, and every event must belong to the selected decision. When the current decision register envelope is available, the final history version and event hash must also match the current snapshot version and record hash. The API remains responsible for cryptographic chain verification; browser-side structural checks do not recompute the canonical event hash and do not establish author identity or factual accuracy.


The evidence library now validates citation and appraisal metadata before rendering, rejects duplicate evidence IDs and invalid source links, provides a retry action and exports a timestamped JSON register snapshot. The observation review workspace validates integrity-report scope and category totals, validates attachment metadata and checks downloaded attachment bytes against the registered SHA-256 digest before saving. Integrity and monitoring-record panels now provide recovery controls. These controls have been committed to the delivery branch; runtime validation remains pending.


The dashboard now validates analytical report metadata, area identifiers, metric values, provenance hashes and record counts before calculating overview metrics. Source readiness checks reconcile each summary count against the listed catalogue records and reject duplicate IDs. Both services expose retry controls after API or validation failures. Decision-register CSV export now uses a UTF-8 BOM, CRLF rows and a working spreadsheet-formula guard.

The unified data-quality workspace validates compiled attestations, unique check IDs, status totals, source digests and manifest digest before display. It exports the validated assessment with interpretation limits. Monitoring CSV import now validates preview row totals, unique row numbers, capacity warnings and the commit response against the selected batch, plan version and unverified-observation state.



The active delivery branch contains an open draft pull request: [PR #21](https://github.com/MkandawireChico/urban-heat-intelligence/pull/21). The branch adds a provenance-checked planning-area screening API and connects published indicators to the frontend workspaces. It also adds JSON and CSV exports, per-area readiness evidence, source-register exports, scenario provenance capture and an analytical publication runbook.

The screening API serves a compiled report. It does not process raw satellite or population rasters during an HTTP request. Publication requires a compiled report and the exact matching boundary on persistent storage. The provisional 2018 geography is labelled as planning areas, not confirmed NSO census wards.

Documentation and frontend changes are still under integrated validation. The pull request remains draft and has not been merged. Data acquisition, raster processing, boundary reconciliation, report compilation, persistent-storage verification, end-to-end testing and production acceptance remain delivery gates. No validated Blantyre heat or population result is claimed by this update.

The Decision Register now validates record envelopes and audit-history structure before use. Its interface supports text search across decision IDs, titles, questions and geography, status filtering, and a spreadsheet-safe CSV export of the current register. Audit-history exports retain explicit integrity and interpretation limitations. These are implemented frontend safeguards; automated verification and production security controls remain pending.

The Scenario Workbench now validates decision-register records and attachment responses, ignores superseded analysis responses, and invalidates displayed results whenever submitted assumptions change. Resetting the form also invalidates in-flight analysis. The source register now validates dataset metadata and unique IDs before display, and its filtered CSV export applies spreadsheet-formula protection and standard CRLF row endings. These are frontend integrity controls awaiting integrated tests.

The spatial map now validates boundary FeatureCollections, feature counts, WGS84 bounds, polygon rings and coordinate ranges before rendering. Indicator joins use only the report-declared area identifier; duplicate or missing identifiers block map-layer joins. The analytical screening workspace validates report metadata, area counts, unique IDs, readiness structure and SHA-256 provenance before display. Map and indicator workspaces now expose retry actions for transient service failures. These browser-side safeguards are committed but await the deferred integrated test and deployment cycle.

### OpenStreetMap planning-area indicators
The boundary-preparation command now writes the 26 original World Bank polygons as a separate WGS84 planning-area GeoJSON with preserved source attributes and its own checksum sidecar. The acquisition workflow reports this companion output. An operator must inspect the preserved fields and select a unique identifier; no ward crosswalk is inferred.



Added a standalone compiler for descriptive OSM building, road and amenity indicators. It verifies the OSM extract checksum, ODbL attribution/licence, planning-area sidecar checksum, and the exact study-boundary checksum recorded during OSM acquisition. It requires planning areas to lie within that source boundary, rejects material overlaps, and reports geographic coverage of the supplied planning areas.

Metrics include mapped building counts and footprint area/coverage, road-way counts and clipped road length, amenity counts by type, mapped land-use and natural polygon areas by tag value, and density measures per square kilometre. The report records OSM completeness as unknown rather than treating zero mapped features as physical absence. Area and road-length calculations use local UTM zone 36S (EPSG:32736) for metric measurements in Blantyre. Nested OSM tags are parsed directly from GeoJSON. JSON and CSV outputs retain provenance; CSV export serialises amenity-type counts and guards against spreadsheet formula injection.

All records remain `review_required`. Mapped counts do not establish completeness, absence, population, occupancy, service capacity, accessibility, heat exposure, health risk or intervention benefit. No rankings are calculated. The compiler, CLI, tests and documentation are committed but tests and real-data compilation have not been run.

### OpenStreetMap contextual geography integration

Added a separate Overpass acquisition command for tagged building footprints, roads, amenities, land-use and natural features. It requires the provisional boundary sidecar, validates the expected World Bank source layer and boundary checksum, queries a padded bounding box, then clips returned node and way geometries to the exact study boundary. A provenance sidecar records the OSM base timestamp, retrieval time, boundary hash, feature/category counts, attribution and ODbL licence. The output remains pending source and completeness review.

The acquisition is intentionally separate from the core Blantyre data workflow so Overpass availability and rate limits do not block population or satellite discovery. OSM coverage is volunteered and incomplete by nature. The query excludes relations and may miss long ways with no vertices in its padded query box. No live Overpass request, download, test execution or deployment has been performed. The integration is implemented but operationally unverified.

### MASDAP and Sentinel-2 discovery integrations

Added a metadata-only MASDAP GeoNode catalogue discovery command with same-host pagination, record normalisation, duplicate suppression, bounded page retrieval and explicit unverified catalogue status. Resource links are recorded but not downloaded or trusted. The API schema is guarded: unknown response structures fail visibly.

Added Sentinel-2 Level-2A STAC scene discovery using the existing STAC client. The workflow verifies the provisional boundary sidecar and SHA-256, records acquisition metadata and asset names, identifies candidate B04/B08 pairs for later NDVI work, and removes URL query strings before writing asset references. It is included in the Blantyre acquisition orchestration alongside Landsat discovery.

These additions do not download Sentinel-2 assets, calculate NDVI, perform pixel-level cloud/shadow masking, or certify comparability. MASDAP catalogue records do not establish dataset availability, authority, CRS, licence or Blantyre coverage. No tests, live catalogue queries, scene searches, data downloads or deployments were run for this code change. Both integrations remain pending execution and review.

### Residential-location data integration

The Blantyre acquisition workflow now includes the published Zenodo residential-location CSV and GeoJSON. Acquisition checks the record DOI, publisher file checksums, byte sizes, WGS84 coordinate ranges, GeoJSON Point structure and CSV/GeoJSON feature-count agreement. A provenance manifest records source identifiers, retrieval time, publisher checksums and locally calculated SHA-256 digests.

A separate geographic review classifies source points against the dissolved 2018 World Bank Blantyre extent only after verifying the source manifest, boundary sidecar, boundary checksum, expected source layer, 26 source polygons and one dissolved WGS84 feature. The review preserves the original district-wide files and writes all-point and provisional city-only extracts with a reconciliation report. Boundary-edge points are included.

This does not establish an authoritative current city boundary, official settlement status, settlement completeness, ward membership, population totals or heat exposure. No dataset download, spatial processing, tests or deployment has been run as part of this code change. The new acquisition and geographic-review code remains pending integrated execution and validation.

## 1. Executive status

Urban Heat Intelligence (UHI) is a research and decision-support platform for equitable, locally feasible urban heat adaptation planning. The first study area is Blantyre, Malawi.

The project has moved beyond an initial code prototype. It now has a substantial Python geospatial and decision-support codebase, a React and TypeScript application, a FastAPI service, a documented API, data and evidence governance protocols, intervention planning tools, scenario analysis, equity assessment, decision traceability and intervention monitoring workflows.

The web application and API are deployed. The production frontend deployment was confirmed READY on 12 December 2026. The API responds to project metadata requests. A database connectivity check against the configured PostgreSQL service also returned a successful connection and confirmed the `uhi` schema. These checks establish a working deployment foundation. They do not yet prove that every application workflow reads from or writes to the intended persistent database.

**The main project bottleneck is now validated local evidence and end-to-end integration, not the absence of an application shell.** The priority is to connect the existing platform to properly sourced and quality-controlled Blantyre data, run reproducible analysis, validate outputs and then complete the operational decision-support workflows.

### Current state at a glance

| Area | Current status | What this means |
| --- | --- | --- |
| Python package and geospatial foundations | Implemented | Processing, validation and analytical modules exist. Full Blantyre production outputs are not yet available. |
| Data catalogue and provenance rules | Implemented | Source metadata and readiness states are structured. Acquisition and verification remain incomplete. |
| Blantyre boundary | Provisional | A World Bank 2018 source layer with 26 polygons was inspected. It is not confirmed as the current authoritative city or ward boundary. |
| Landsat processing | Processing code implemented | Scene discovery and processing tools exist. No Blantyre scenes have yet been downloaded and processed, according to the current project record. |
| Population analysis | Processing code implemented | WorldPop clients and zonal aggregation logic exist. No approved, validated Blantyre ward population results are available yet. |
| Decision-support methods | Implemented as analytical foundations | Scenario, feasibility, equity, portfolio and monitoring logic exist. Local inputs and validation are still required. |
| Frontend | Deployed | The React application and its workspaces are accessible. Several analytical pages remain intentionally data-empty or provisional. |
| API | Deployed | FastAPI is live. Project metadata has been tested. The full API contract is documented. |
| PostgreSQL connectivity | Connection verified | The deployed API's database health check connected and identified schema `uhi`. End-to-end persistence and workflow integration still need verification. |
| Research validation | Incomplete | No policy-facing ward ranking, measured cooling result or health-risk estimate is being claimed. |
| Production readiness | Not yet complete | Security, persistence, data validation, operational testing and release gates remain. |

## 2. Product purpose and intended users

### Problem being addressed

Heat maps alone do not answer the planning questions faced by local authorities and urban stakeholders. A useful adaptation workflow must also consider:

- Where heat-related surface conditions are observed and how reliable the measurements are.
- Where people live and which groups face greater exposure or vulnerability.
- Which interventions are technically and locally feasible.
- Land access, water, maintenance, lifecycle cost and institutional delivery constraints.
- How costs, potential benefits and implementation burdens are distributed.
- How rankings change when assumptions, weights, budgets or evidence confidence change.
- Which evidence supports a decision and what must be monitored after implementation.

### Intended users

The platform is being designed to support:

- Urban planners and local government technical teams.
- Climate adaptation and resilience practitioners.
- GIS, remote-sensing and data analysts.
- Public health and environmental researchers.
- Development partners and programme teams.
- Researchers evaluating urban adaptation options.

These are intended user groups, not confirmed project partners or endorsing institutions.

### Product objective

Deliver a transparent, reproducible and locally grounded workflow that moves from source data intake to spatial analysis, equity assessment, intervention screening, scenario comparison, documented decisions and monitoring.

## 3. What has been achieved

This section records repository and deployment capabilities. It does not imply that every capability has completed local data validation or user acceptance testing.

### 3.1 Research scope and scientific safeguards

The repository documents the research problem, scope boundaries, evidence requirements and prior-art distinctions. The project is designed around evidence provenance, explicit uncertainty, local feasibility and distributional equity.

Core scientific safeguards are already documented:

- Satellite land-surface temperature (LST) is not outdoor air temperature, indoor temperature, personal heat exposure or clinical heat risk.
- An association between vegetation and LST does not prove the cooling effect of a proposed intervention.
- Modelled population estimates are not census counts.
- A screening score is not a measured cooling effect, health benefit or causal estimate.
- Scenario outputs depend on user-entered assumptions. Rank counts are not probabilities.
- Evidence from another location is not automatically direct evidence for Blantyre.
- Missing data must remain missing. It must not be silently converted to zero.
- Provisional boundary geometry must not be represented as legally authoritative.

Primary references:
- [Research scope](RESEARCH_AND_SCOPE.md)
- [Evidence governance](EVIDENCE_GOVERNANCE.md)
- [Evidence register](EVIDENCE_REGISTER.md)
- [Indicator comparability](INDICATOR_COMPARABILITY.md)

### 3.2 Data catalogue and intake controls

Implemented foundations include:

- A machine-readable source catalogue at `data/catalogue.json`.
- Dataset metadata and provenance validation.
- GeoJSON structural inspection and validation.
- CSV structure, required-column, missing-value and duplicate-key checks.
- File identity and SHA-256 reporting utilities.
- Acquisition and readiness states that distinguish planned, assessed, downloaded, verified and rejected sources.
- A documented intake and quality-assessment process.

Important boundary: metadata-led checks do not independently prove that a dataset is authoritative, complete, correctly measured or fit for a specific analysis. The full file-aware review and approval process must be completed for each production input.

### 3.3 Blantyre boundary work

The supplied World Bank Malawi City Extents archive was inspected and used to establish a provisional study geometry.

Recorded findings:

- The source layer contains 26 ward polygons.
- The source archive does not contain a separate city-outline feature.
- A provisional city extent was derived by dissolving the 26 polygons.
- The source geometry was converted from EPSG:32736 to WGS84 for GeoJSON use.
- Structural checks recorded non-empty, valid polygon geometries and no detected positive-area overlaps.
- The derived extent was recorded at approximately 236.38 km².
- The source layer was last updated in 2018.

Outstanding boundary work:

- Reconcile the 26 source polygons with the 23 NSO 2018 census wards.
- Establish whether the source geometry matches the current Blantyre City Council planning boundary.
- Confirm ward identifiers, names, topology, coverage and positional accuracy with authoritative records.
- Decide and document the analysis geography before joining census or other ward-level data.
- Keep any proposed extension areas separate from the confirmed study geography.

The existing boundary is suitable for controlled pipeline development and provisional exploration. It is not yet approved for policy-facing ward rankings.

References:
- [Boundary workflow](GEOJSON_BOUNDARY_WORKFLOW.md)
- [Boundary decision record](BLANTYRE_BOUNDARY_DECISION.md)
- [GIS data request template](BLANTYRE_GIS_DATA_REQUEST_TEMPLATE.md)

### 3.4 Geospatial processing foundations

The Python package contains reusable modules and command-line entry points for a number of geospatial tasks, including:

- Landsat Collection 2 surface-temperature scale and offset conversion.
- QA-based masking of selected cloud, shadow and other invalid pixels.
- NDVI helper calculations for appropriately scaled reflectance inputs.
- STAC scene discovery and Landsat download workflows.
- GeoTIFF processing and raster compatibility checks.
- Analysis-grid creation and readiness assessment.
- WorldPop population raster aggregation and zonal summaries.
- Ward-level analytical dataset compilation.
- Season-matched LST comparison.
- Multi-year LST trend screening and planning-area summaries.
- Multi-source indicator profile compilation.
- Indicator review and comparability checks.

These are code capabilities. They must be run against acquired, versioned Blantyre data, with reports and output checksums, before the project claims local analytical findings.

### 3.5 Decision-support and planning methods

The repository includes method and code foundations for:

- Intervention reference catalogues.
- Intervention feasibility assessment.
- Lifecycle cost calculations.
- Scenario ranking sensitivity across alternative weight sets.
- Budget- and geography-constrained intervention portfolio optimisation.
- Portfolio stress testing.
- Equity metric definitions and calculation gates.
- Evidence appraisal and local-relevance assessment.
- Versioned decision records and audit-history verification.
- Intervention monitoring plans, observations, review workflows and reporting.

These methods support structured planning. They do not independently establish intervention effectiveness or approve a project. Local costs, implementation constraints, evidence quality and accountable review must be supplied and checked.

### 3.6 Frontend application

The React and TypeScript application is deployed on Vercel. The application currently provides navigation and workspaces for:

| Workspace | Current implementation |
| --- | --- |
| Overview | Project overview, data-readiness summary, provisional spatial overview and explicit empty states for unavailable measurements. |
| Heat and exposure | Workspace shell; validated local heat outputs are not yet available. |
| Population | Workspace shell; validated local population results are not yet available. |
| Ward profiles | Ward profile interface and supporting component; production ward indicators depend on approved joins and analysis outputs. |
| Adaptation options | Intervention reference library and feasibility assessment workspace. |
| Scenario analysis | User-entered scenario assumptions and ranking sensitivity workflow. |
| Equity assessment | Candidate equity metrics with explicit source and quality gates. |
| Evidence library | Evidence metadata and appraisal workflow. |
| Decision register | Proposed decisions, versioned updates and history interface. |
| Monitoring | Intervention monitoring plans, observations, review and reporting interface. |
| Data sources | Dataset register and data-quality workspaces. |
| Methodology | Method descriptions, formulas, assumptions and interpretation limits. |

The overview intentionally displays unavailable metrics rather than fabricated values. The interface also warns users that the project is still connecting core geospatial workflows.

**Known frontend limitations to close:**

- Heat and population workspaces need real, validated analytical outputs.
- Ward profiles need approved ward geometry and compatible source joins.
- The overview still has disabled or placeholder actions, including report export and map-opening controls.
- The global search and help affordances need a defined working behaviour or should be removed until implemented.
- All visible workflows need end-to-end testing against the deployed API.
- Loading, empty, error and success states need consistent testing on desktop and mobile.
- The footer and status copy must reflect the actual release state rather than imply that all geospatial processing is complete.

### 3.7 API and backend

The backend is a Python FastAPI application served through Uvicorn. The documented API includes:

- Health and project metadata.
- Dataset catalogue and data-readiness information.
- Boundary metadata and validated GeoJSON.
- Intervention reference data.
- Scenario ranking sensitivity.
- Evidence register retrieval.
- Data-quality assessment and compilation.
- Equity metric calculation.
- Decision register creation, retrieval, versioning and history.
- Intervention monitoring plan, observation, review and alert workflows.
- Monitoring CSV import preview and approved commit.
- Monitoring audit exports and PDF reports.
- Portfolio optimisation and stress testing.

The full route list and request semantics are maintained in [API.md](API.md). Endpoint presence in the API contract must not be confused with successful production testing of every route.

### 3.8 Deployment and infrastructure

Current deployment components:

| Component | Service | Current status |
| --- | --- | --- |
| Frontend | Vercel project `urban-heat-intelligence` | Production deployment confirmed READY on 12 December 2026. |
| Backend | Render service `urban-heat-intelligence-api` | Live deployment. |
| Database | Supabase PostgreSQL project used for UHI | Connection health check passed; schema `uhi` and application tables were provisioned. |
| Source control | GitHub repository | Active development branch contains the deployment code and project documentation. |

Application URLs:

- Frontend production alias: https://urban-heat-intelligence-chico-mkandawires-projects.vercel.app
- Backend base URL: https://urban-heat-intelligence-api.onrender.com
- API project metadata: https://urban-heat-intelligence-api.onrender.com/api/v1/project

Verified deployment events on 12 December 2026:

- The Vercel production deployment built from commit `c14a8d979b185830406c3d9136c354f7c4f4f766`.
- The deployment reached state `READY`.
- The API project metadata route returned the expected UHI project identity, Blantyre study area, Malawi country value and scientific notice.
- The deployed database health check returned a successful database connection and schema `uhi`.
- Render environment configuration includes `DATABASE_URL`, `HEATADAPT_CORS_ORIGINS` and `PYTHON_VERSION`. Secret values are intentionally not documented here.

**Important persistence caveat:** the deployed database connection test proves network and credential connectivity. It does not prove that each API workflow uses PostgreSQL, that the decision ledger and monitoring records persist in the intended Supabase tables, or that versioning and audit behaviour survive a restart. The existing API documentation describes different persistence approaches in different modules, including a SQLite-based decision ledger. The implementation and deployment configuration must be reconciled and tested before persistent production use is claimed.

No passwords, database URLs, API keys or other secrets belong in this document or in Git.

## 4. What has not yet been achieved

The following are material gaps. They must remain visible until the relevant deliverable is completed and reviewed.

### 4.1 Local data acquisition and approval

- No completed, quality-approved Blantyre Landsat analysis dataset is recorded.
- No validated population raster and approved ward-level population output is recorded.
- The provisional World Bank boundary has not been reconciled with current authoritative boundaries.
- Ward-level census joins remain on hold until geography and identifiers are resolved.
- Additional layers such as land cover, built-up form, vegetation, drainage, roads, facilities and relevant vulnerability indicators need source-by-source assessment.
- Data licences, source versions, acquisition dates and processing lineage must be retained.

### 4.2 Validated analytical results

- No approved LST composite or ward-level LST summary is currently claimed.
- No validated population-weighted exposure estimate is currently claimed.
- No final ward prioritisation or ranking is currently claimed.
- No intervention cooling effect has been measured by this platform.
- No personal heat exposure or clinical heat-risk model is currently validated.
- No intervention outcome or health impact is currently demonstrated.

### 4.3 Operational application readiness

- Complete API route and UI integration testing.
- Confirm the database used by each workflow and establish durable persistence.
- Add authentication, authorisation and role-based access before sensitive or consequential records are used.
- Configure production CORS, rate limits, backups, restore procedures and operational monitoring.
- Verify imports, exports, audit packages and PDF reports against realistic data.
- Complete browser, mobile, accessibility and error-state testing.
- Establish a repeatable deployment and rollback procedure.

### 4.4 Research and stakeholder validation

- Appraise original evidence sources before entering findings into the evidence register.
- Validate indicator definitions and transferability to Blantyre.
- Obtain local technical review of boundary, data and intervention assumptions.
- Review costs and lifecycle obligations with relevant local practitioners.
- Test whether intended users understand the maps, uncertainty labels and decision outputs.
- Document feedback, disagreements and changes made in response.

## 5. Delivery roadmap

Work should proceed in the sequence below. The sequence protects analytical validity and avoids polishing decision outputs before the underlying evidence is ready.

### Phase 0. Stabilise the deployed platform

**Goal:** establish a reliable application foundation and remove deployment ambiguity.

Work:
1. Confirm the production frontend and backend URLs remain available.
2. Add a repeatable smoke-test script for frontend, API health, project metadata, dataset catalogue, data readiness and boundary response.
3. Confirm the frontend production environment points to the correct API base URL.
4. Reconcile the deployed PostgreSQL connection with the persistence implementation in each API module.
5. Identify which tables and storage locations each workflow uses.
6. Test create, read, update, version history and audit verification with clearly designated test records.
7. Confirm persistence after service restart or redeployment.
8. Add authentication and role permissions before real users create or approve records.
9. Configure production CORS allowlists, request limits, error logging, backups and restore testing.
10. Correct stale UI copy and disable or remove controls that do not work.

**Exit criteria:**
- A documented smoke test passes against production.
- Frontend and API configuration is verified.
- All persistent workflows have an explicit storage design.
- A test record survives restart and has a verified audit history.
- Unauthenticated users cannot create, approve or modify protected records.
- Backup and restore procedures have been tested.
- No secrets appear in source control or logs.

### Phase 1. Confirm the study geography and acquire source data

**Goal:** establish an approved spatial framework and reproducible input dataset.

Work:
1. Obtain authoritative Blantyre City and ward boundary records or document a defensible alternative.
2. Reconcile source identifiers and names with NSO 2018 census geography.
3. Record boundary version, date, source, licence, CRS, topology checks and limitations.
4. Select and document an analysis grid that supports the resolution of the input datasets.
5. Acquire Landsat Collection 2 Level-2 scenes for clearly defined seasons and years.
6. Record scene IDs, acquisition dates, cloud metadata, processing level and download checksums.
7. Acquire the appropriate WorldPop population surface and document its year, resolution, model basis and limitations.
8. Assess land-cover, vegetation, built-up, terrain, drainage, road, facility and vulnerability sources.
9. Review source licence, coverage, units, completeness, temporal compatibility and spatial compatibility.
10. Produce a source-level QA report and mark each dataset's readiness honestly.

**Deliverables:**
- Approved study-area boundary package.
- Ward identifier crosswalk.
- Analysis-grid specification and reproducible grid.
- Landsat scene manifest and source files.
- WorldPop source raster and provenance sidecar.
- Reviewed source catalogue.
- File-level QA reports and checksums.
- Data acquisition and gap report.

**Exit criteria:**
- Every production input has a traceable source and licence.
- Boundary and ward identifiers pass documented review.
- Required inputs pass the defined QA gate or have an explicit, accepted limitation.
- No incompatible source is silently joined or resampled.

### Phase 2. Produce reproducible heat and spatial indicators

**Goal:** turn approved source data into documented, repeatable spatial measurements.

Work:
1. Apply Landsat QA masks and surface-temperature conversion.
2. Define valid-pixel coverage thresholds and seasonal compositing rules.
3. Generate season-matched LST composites with processing provenance.
4. Generate vegetation and other supported land-cover indicators from suitable source bands.
5. Aggregate raster measurements to the approved analysis units.
6. Calculate population summaries using the documented WorldPop cell-in-polygon rules.
7. Assess spatial coverage, NoData, edge effects, resolution mismatch and temporal mismatch.
8. Produce repeatable ward and planning-area summaries only after boundary approval.
9. Run temporal comparisons and trend screening where adequate multi-year coverage exists.
10. Generate maps, tables, QA reports and machine-readable outputs with source and processing hashes.

**Deliverables:**
- Reproducible processing configuration.
- LST composites and valid-pixel masks.
- Vegetation and land-cover indicator outputs where supported.
- Population raster and zonal summaries.
- Ward/planning-area analytical dataset.
- Temporal comparison and trend reports where data permit.
- QA, uncertainty and provenance reports.
- Map-ready layers and downloadable tables.

**Exit criteria:**
- A clean environment reproduces the same outputs from versioned inputs and parameters.
- Raster alignment, CRS, units, NoData and coverage pass documented checks.
- Every published statistic links to its input data and processing version.
- LST is labelled as surface temperature, not air or personal exposure.

### Phase 3. Build and validate ward profiles and equity analysis

**Goal:** provide a defensible picture of how heat-related conditions and vulnerability differ across planning areas.

Work:
1. Define each indicator, unit, direction, denominator, spatial unit and reference period.
2. Separate measured, modelled, derived and user-supplied indicators.
3. Check denominator suitability and avoid double-counting overlapping populations.
4. Apply missingness, quality, privacy and spatial-temporal compatibility gates.
5. Calculate candidate equity indicators only from reviewed inputs.
6. Document subgroup definitions and avoid unsupported vulnerability labels.
7. Test sensitivity to indicator choice, normalisation and weighting.
8. Validate ward profiles with local technical reviewers.
9. Explain missing values and uncertainty in the interface.

**Deliverables:**
- Indicator dictionary and data lineage.
- Approved ward profile dataset.
- Equity metric definitions and calculation reports.
- Sensitivity and comparability report.
- Reviewed ward profile maps and tables.
- Documented limitations and data gaps.

**Exit criteria:**
- Each metric has a defined numerator, denominator, unit and source.
- Incompatible or missing inputs block calculation rather than create false precision.
- Rankings are reproducible and sensitive assumptions are visible.
- Local reviewers can trace a displayed value back to source and method.

### Phase 4. Validate intervention feasibility and compare scenarios

**Goal:** support transparent comparison of locally plausible adaptation options.

Work:
1. Review the generic intervention library and shortlist locally relevant options.
2. Define implementation prerequisites and exclusions for each option.
3. Assess land access, ownership, water needs, maintenance, delivery capacity, safeguards and co-benefits.
4. Collect locally relevant capital and recurring cost evidence.
5. Define lifecycle cost horizon, currency, price year and discounting approach where appropriate.
6. Separate evidence-backed effects from analyst assumptions.
7. Configure explicit scenario weights, budget constraints and geographic equity constraints.
8. Run scenario sensitivity and portfolio optimisation.
9. Stress-test uncertain costs, feasibility and screening assumptions.
10. Document why candidates were excluded and who reviewed the assumptions.

**Deliverables:**
- Blantyre intervention shortlist.
- Feasibility assessment records.
- Cost and lifecycle assumptions register.
- Evidence-linked intervention profiles.
- Scenario comparison outputs.
- Portfolio options and Pareto trade-off reports.
- Stress-test and uncertainty report.
- Reviewer sign-off and exclusions register.

**Exit criteria:**
- No option is presented as feasible without documented review.
- All costs share a clearly declared unit and price basis.
- Benefit assumptions are traceable and not described as measured cooling effects.
- Scenario and portfolio outputs are reproducible and do not automatically approve projects.

### Phase 5. Complete decision governance and monitoring

**Goal:** link analysis to accountable decisions and later implementation evidence.

Work:
1. Finalise a persistent storage design for decisions, monitoring plans, observations and audit events.
2. Implement authentication and role-based permissions for analyst, reviewer, decision-maker and administrator roles.
3. Enforce lifecycle transitions and approval requirements in the API.
4. Preserve immutable version history and test audit-chain verification.
5. Link decisions to exact data versions, evidence records, scenario assumptions and QA reports.
6. Finalise monitoring indicators, baseline values, targets, methods, frequency and responsibility.
7. Validate observation import, review, correction and approval processes.
8. Distinguish planned outputs, observed outputs and measured outcomes.
9. Produce consistent audit exports and PDF reports.
10. Define retention, backup, restore and data-access procedures.

**Deliverables:**
- Production persistence and access-control design.
- Role and permission matrix.
- Decision register with tested version history.
- Evidence and data lineage links.
- Monitoring plans and indicator dictionary.
- Observation import and review workflow.
- Verified audit exports and PDF reports.
- Backup, restore and retention runbook.

**Exit criteria:**
- Every decision has an accountable owner and review state.
- Changes create new versions rather than silently overwrite history.
- Monitoring observations retain source, date, reviewer and correction history.
- Reports reconcile with stored records.
- Access controls and recovery procedures pass tests.

### Phase 6. Validate, release and hand over

**Goal:** deliver a stable, understandable and reviewable research decision-support product.

Work:
1. Run unit, integration, API contract and end-to-end browser tests.
2. Test realistic missing, malformed, duplicate and incompatible data.
3. Test performance with expected raster and tabular data sizes.
4. Conduct desktop and mobile usability testing.
5. Review accessibility, labels, colour contrast, keyboard use and error messages.
6. Conduct scientific review of indicator definitions, uncertainty and claims.
7. Conduct user review with relevant local practitioners where access is available.
8. Fix critical defects and document accepted limitations.
9. Publish a versioned release with reproducible deployment instructions.
10. Prepare a research and technical handover package.

**Deliverables:**
- Test plan and results.
- User acceptance notes and issue log.
- Scientific and data QA sign-off.
- Production release and rollback record.
- User guide and administrator runbook.
- Reproducibility package.
- Final technical report and research limitations statement.
- Demonstration dataset and walkthrough that do not misrepresent synthetic examples as observations.

**Exit criteria:**
- No open critical security, data-integrity or scientific-interpretation defects.
- Release checks pass against production.
- Users can understand what the platform measures, assumes and does not claim.
- Another analyst can reproduce the core outputs from the documented inputs and methods.

## 6. Deliverables register

The following register defines the expected final project outputs. A deliverable is complete only when its acceptance evidence is recorded.

| ID | Deliverable | Required contents | Completion evidence |
| --- | --- | --- | --- |
| D01 | Product and research specification | Problem, users, objectives, scope, scientific limits | Reviewed specification |
| D02 | Deployment foundation | Frontend, API, environment configuration, smoke tests | Production URLs and passing smoke-test report |
| D03 | Data source catalogue | Sources, licences, versions, geography, units, status | Validated catalogue and review records |
| D04 | Study-area geography | City boundary, ward layer, crosswalk, CRS and QA | Approved boundary decision and validation report |
| D05 | Analysis grid | Resolution, alignment, extent and reproducible generation | Grid specification and validation output |
| D06 | Heat indicator dataset | Landsat scenes, LST composites, masks and summaries | Reproducible raster outputs and QA report |
| D07 | Population dataset | WorldPop source, population raster and zonal summaries | Provenance sidecar and validated aggregation report |
| D08 | Multi-source indicator dataset | Land cover, vegetation, built form and other supported inputs | Indicator lineage and compatibility review |
| D09 | Ward profiles | Comparable ward-level measurements and limitations | Reviewed table, map and source lineage |
| D10 | Equity assessment | Definitions, denominators, calculations and sensitivity | Metric reports and review evidence |
| D11 | Intervention library | Local shortlist, feasibility criteria and evidence | Reviewed intervention profiles |
| D12 | Lifecycle costing | Capital, maintenance, cost year, currency and horizon | Cost register and assumptions review |
| D13 | Scenario analysis | Alternative weights, budget assumptions and ranking sensitivity | Reproducible scenario report |
| D14 | Portfolio analysis | Feasible options, constraints and Pareto trade-offs | Portfolio output and stress-test report |
| D15 | Evidence register | Original sources, appraisal, local relevance and limitations | Reviewed records with source links |
| D16 | Decision governance | Roles, lifecycle, versions and audit history | Tested decision workflow and audit verification |
| D17 | Monitoring system | Plans, indicators, observations, reviews and reports | End-to-end monitoring test and sample audit package |
| D18 | Security and operations | Authentication, permissions, secrets, backups and recovery | Security checklist and restore-test evidence |
| D19 | User-facing application | Complete workflows, responsive UI, maps and exports | User acceptance test results |
| D20 | Final research and technical handover | Methods, results, limitations, reproducibility and operations | Versioned release and handover package |

## 7. End-to-end workflow

The intended product workflow is:

1. Register a source and its provenance.
2. Acquire the source and preserve the original file.
3. Validate structure, coverage, units, licence and spatial-temporal compatibility.
4. Record QA results and reviewer decisions.
5. Process approved inputs with versioned parameters.
6. Produce spatial indicators and planning-area summaries.
7. Build ward profiles and calculate eligible equity metrics.
8. Assess interventions, local feasibility and lifecycle costs.
9. Compare alternative scenarios and portfolio trade-offs.
10. Record a proposed decision with evidence, assumptions and review conditions.
11. Approve or reject through the declared governance process.
12. Monitor implementation using dated observations and reviewed evidence.
13. Export an auditable report linking decisions to data and methods.

A later stage must not bypass a failed gate in an earlier stage. For example, an unapproved boundary must not be used to publish official ward rankings.

## 8. Release gates and quality standards

### Data gate

A dataset is eligible for analysis only when source identity, licence, version, spatial and temporal coverage, units, CRS, quality checks and limitations are documented. A downloaded file is not automatically verified.

### Boundary gate

The analysis geography and administrative identifiers must be reconciled and approved for the intended use. The provisional 2018 World Bank geometry is not sufficient for official ward-level conclusions without further review.

### Scientific gate

Every output must state what was measured, modelled, derived or assumed. LST must not be described as air temperature or personal exposure. Scenario assumptions must not be described as measured intervention outcomes.

### Equity gate

Each equity metric must have an explicit definition, numerator, denominator, population basis, geography, reference period, source and missing-data rule. Composite scores require a documented rationale and sensitivity analysis.

### Decision gate

A decision record must link the relevant data versions, methods, assumptions, constraints, evidence, uncertainty, reviewer and accountable decision-maker. A technical score does not approve a project.

### Production gate

Production release requires tested persistence, access controls, backups, monitoring, error handling, smoke tests, deployment rollback and end-to-end user workflows.

## 9. Key risks and dependencies

| Risk or dependency | Why it matters | Required response |
| --- | --- | --- |
| Provisional boundary does not match current city or ward geography | Incorrect joins and misleading ward comparisons | Obtain authoritative boundaries and maintain a reviewed crosswalk. |
| 26 source polygons do not reconcile to 23 NSO wards | Population and census joins may be invalid | Resolve identifiers and geography before ward-level analysis. |
| No processed Blantyre Landsat scenes yet | No local heat indicator results | Acquire, mask, process and QA suitable scenes. |
| Population source year or model does not align with analysis period | Exposure summaries may be misleading | Document reference year and conduct sensitivity checks. |
| LST is misinterpreted as human heat exposure | Scientific and public-health claims would be invalid | Maintain explicit measurement labels and validation limits. |
| Missing or incompatible indicators | Composite rankings may imply false precision | Enforce readiness gates and preserve missingness. |
| Generic intervention assumptions are mistaken for local recommendations | Feasibility and cost conclusions would be unsupported | Obtain local cost, land, water and maintenance review. |
| Persistence differs between API modules | Records may be lost or split across stores | Standardise storage and test restart durability. |
| Database connection is mistaken for application persistence | Users may trust records that are not durable | Test real CRUD, versioning, audit and recovery workflows. |
| No authentication or role enforcement | Unauthorised changes to decisions or monitoring records | Implement and test access control before operational use. |
| No local user review | Workflow may not fit municipal practice | Conduct structured usability and technical review. |

## 10. Decisions and operating rules

The following rules govern the next development cycle:

1. Keep Blantyre as the initial study area. Do not expand geography before the first study-area workflow is defensible.
2. Use public and properly licensed data where possible. Record all source restrictions.
3. Do not depend on a municipal data-sharing agreement for the project to progress. Public-data work can proceed while authoritative boundary questions are documented.
4. Do not substitute synthetic data for observed Blantyre evidence in production screens or research claims.
5. Keep synthetic fixtures clearly labelled and confined to tests or demonstrations.
6. Do not publish ward rankings until the boundary, inputs, indicators and QA gates pass.
7. Do not claim cooling or health effects without appropriate outcome data and study design.
8. Keep assumptions, weights and cost units visible.
9. Preserve source files, checksums, parameters, versions and reviewer decisions.
10. Keep credentials and private connection strings out of GitHub.
11. Do not change unrelated Supabase projects or application environments during UHI work.
12. Update this document whenever a phase changes state. Record the date, evidence and commit that supports the change.

## 11. Immediate next work

The next execution cycle should follow this order:

1. Run a production smoke test covering frontend, API health, project metadata, datasets, data readiness and boundary response.
2. Verify the frontend's data-readiness panel loads from the deployed API.
3. Reconcile the PostgreSQL/Supabase connection with the API's actual persistence implementation. Test a designated test record end to end.
4. Add the missing deployment, security and recovery checks before using real operational records.
5. Resolve the boundary and ward crosswalk.
6. Acquire and quality-check the first Landsat and WorldPop inputs.
7. Produce the first reproducible LST and population outputs.
8. Connect validated outputs to the overview, heat, population and ward workspaces.
9. Validate equity and intervention workflows with reviewed local inputs.
10. Complete user testing and prepare a versioned release.

This order deliberately prioritises working evidence-to-interface functionality over adding more modules.

## 12. Project definition of done

Urban Heat Intelligence is ready for its first substantive Blantyre decision-support release when:

- The study boundary and analysis units are reviewed and approved for the stated purpose.
- Required datasets are acquired, licensed, quality-controlled and traceable.
- Heat and population outputs are reproducible and carry appropriate uncertainty and limitations.
- Ward profiles use compatible geography, time periods and denominators.
- Equity and intervention methods have documented definitions and local review.
- Scenario and portfolio results expose assumptions and sensitivity.
- Decision and monitoring records persist securely with version history and verified audit trails.
- The deployed frontend and API pass end-to-end tests.
- Reports, maps and exports reconcile to the underlying records.
- Users can distinguish measured data, modelled estimates, derived indicators and scenario assumptions.
- A second analyst can reproduce the core outputs from the documented inputs, code and parameters.

**Current overall assessment:** the software foundation and deployment milestone have been achieved. The project is now in the transition from platform construction to data acquisition, validated analysis and end-to-end operational integration. The first substantive research release is not complete.






## Observation and audit-package validation update (20 December 2026)

The observation review workspace now validates monitoring-plan list responses before rendering, including plan and indicator uniqueness, version identity, required metadata, calendar dates, finite observation values, source/method fields and verification states. Duplicate observation dates within one indicator are rejected. Audit-package downloads receive a non-empty ZIP-signature check before download. The signature check is not a substitute for full archive and manifest verification. These are client-side integrity and usability safeguards; runtime validation remains deferred.

## Decision and monitoring export update (20 December 2026)

The Decision Register now provides linked CSV and JSON exports. Exports preserve decision versions and hashes alongside current linked monitoring-plan versions, record hashes, boundary comparisons, feasibility references, evidence IDs and pinned-decision comparisons. The export records monitoring-register availability and carries explicit limits on what cross-register references and hashes establish. This is an interface/export improvement only. It does not add immutable reciprocal events, feasibility assessment persistence, authentication or approval controls. Changes were committed on the analytical-screening delivery branch; integrated validation remains deferred.

## 13. Persistence and security audit update (12 December 2026)

A source-code and deployed-service configuration audit has now been completed. The detailed findings, storage inventory, target architecture, implementation sequence and acceptance criteria are documented in [PERSISTENCE_AND_SECURITY_AUDIT.md](PERSISTENCE_AND_SECURITY_AUDIT.md).

Verified findings:

- The deployed Render API service is on the Free plan and has no persistent disk listed in its service configuration.
- Its configured environment-variable names are `DATABASE_URL`, `HEATADAPT_CORS_ORIGINS` and `PYTHON_VERSION`. `UHI_ENABLE_PERSISTENCE` is not configured.
- The code only enables PostgreSQL application writes when `UHI_ENABLE_PERSISTENCE=true`. Decision and core monitoring records otherwise use SQLite.
- Monitoring alert reviews, CSV import records and monitoring evidence metadata still use SQLite paths. Evidence files and GeoJSON intake uploads use the service filesystem.
- The API source does not currently show authentication middleware or authenticated route dependencies.
- The successful database health check proves connectivity and required table presence. It does not prove application CRUD, audit durability or recovery.

Status change: the persistence risk is no longer an unspecified architecture mismatch. The exact split-storage paths and deployment constraint have been identified. The production persistence and security milestone remains blocked.

Next execution order:

1. Implement API authentication and server-side role enforcement.
2. Unify application records, monitoring support records and audit events in PostgreSQL.
3. Move uploaded evidence and intake files to durable object storage.
4. Test CRUD, concurrency, audit verification, redeploy durability and backup restoration.
5. Enable PostgreSQL application persistence only after the security and persistence acceptance criteria pass.

Do not enable `UHI_ENABLE_PERSISTENCE` before authentication and authorisation are in place. Do not store real operational records or irreplaceable uploads in the current deployment until durable storage is verified.


### Observation review response integrity

The observation workspace now validates review metadata before rendering monitoring records. The validation covers reviewer identity fields as entered by operators, timezone-aware timestamps, complete evidence checklists for verified observations and post-correction unverified observations, reviewed attachment references, checksum syntax, duplicate attachment IDs, and correction-history structure. Verified and rejected states without their required review metadata are rejected at the presentation boundary.

This is a client-side structure and consistency gate. It does not replace server-side event-chain verification or authenticate reviewers and source material. Integrated runtime validation remains deferred to the planned project verification run.


### Correction-history continuity update (20 December 2026)

The browser now validates correction history as a connected sequence rather than a set of independent entries. Previous values, source references and methods must reconcile with the preceding correction. Subsequent corrections must identify the prior state as unverified. The last correction must match the current observation snapshot and its review timestamp. This improves detection of inconsistent correction records but does not replace server-side cryptographic audit verification. Runtime checks remain scheduled for the integrated verification stage.

### 20 December 2026 delivery note: observation refresh consistency

The observation-review workspace now guards monitoring-plan, evidence-integrity and per-observation attachment refreshes against stale asynchronous responses. Successful current responses clear their corresponding error state; failed current responses surface a visible error. Observation attachment lists include a manual refresh control. This is frontend request-order protection, not database transaction isolation or user authentication. Automated tests, browser verification and deployment remain deferred until the feature-development phase is complete.

### 20 December 2026 delivery note: actionable evidence findings

The observation-review integrity panel now exposes expandable attachment exceptions and observations without registered attachments. Attachment rows are validated for identity, date, file metadata, checksum format, content and metadata integrity states, duplicate IDs and observation linkage. Metadata-chain and orphan counts are reconciled against detail rows before display. These findings support operational triage; they do not establish source authenticity, misconduct or measurement validity. Automated tests, browser verification and deployment remain deferred.

### 20 December 2026: Cross-origin evidence download integrity
- Exposed the evidence download SHA-256 and evidence-state response headers through the API CORS middleware so browser clients can read them across configured origins.
- Extended the monitoring API download contract test to request the file with an allowed browser Origin and assert both headers are exposed.
- Documented the CORS requirement. The test has been added but not run; integrated validation remains deferred.


### 20 December 2026: Evidence-integrity detail reconciliation
- The observation workspace now recomputes content-integrity category totals and repeated-checksum counts from attachment rows before rendering the global report.
- Per-row duplicate-checksum flags are checked against the full checksum frequency inventory. Summary/detail mismatches stop report acceptance.
- Backend and frontend contracts were inspected together. Automated tests, browser verification and deployment remain deferred until the feature-development phase is complete.


### 20 December 2026: Evidence recovery object inventory

- The evidence-backup recovery assessment now lists unreferenced content-addressed object files and their combined byte size.
- Recovery summaries include the unreferenced-object count and bytes. These files are reported separately and do not count as attachment records or block staging by themselves.
- Added regression coverage for a backup containing an object without a metadata row. The test has not been run.
- Review the inventory before any cleanup. Cleanup remains explicit and age-gated. Backup verification and staged restore still do not establish production recovery or durable deployment storage.

- The isolated staged-restore result now repeats the unreferenced-object paths, byte total and summary count after the staged copy passes its inventory checks. Regression coverage checks both the pre-restore assessment and staged result. The test remains unrun by agreement.

- Tightened evidence cleanup eligibility to the exact temporary-upload filename pattern generated by the registration service. Added regression coverage ensuring unrelated hidden temporary-looking files remain untouched. Test execution remains deferred.

- Evidence backup verification now enforces a timezone-aware creation timestamp, exact manifest file count, canonical object-store paths and an explicit evidence database entry. Regression cases cover an unexpected manifest path and omission of the database from the manifest. Tests remain deferred.

- Coordinated recovery verification now validates timezone-aware capture metadata, declared inventory counts, unique and well-formed per-plan snapshot identities, canonical package paths and all required database/manifest entries. The monitoring schema gate explicitly includes import batches. Regression coverage includes unsafe paths, timezone-naive timestamps, omitted database inventory and missing import-batch schema. Tests remain deferred.

- Coordinated staged restore now recomputes the complete staged file inventory after copying both stores and compares paths, sizes and SHA-256 hashes with the verified backup manifest before publishing the restore directory. Added regression coverage for a post-copy database change and staging cleanup. Tests remain deferred.

- Added a legacy SQLite import-batch migration regression case covering expiry backfill, retention of an existing preview record, additive commit/cancellation columns and repeated initializer execution. Also added a staged-restore regression case for post-copy file alteration. Both remain unexecuted pending the project's deferred validation phase.

- Coordinated backup verification now checks required monitoring columns, not only table names, and reports missing or unreadable evidence-store backups as explicit hold conditions. Regression cases cover a missing evidence store and a missing monitoring import-batch column. Tests remain deferred.

- Coordinated backup verification now converts unreadable monitoring SQLite files and evidence backup verification errors into explicit hold reports. Added regression coverage for a non-SQLite monitoring database. No repair is attempted and tests remain deferred.

- Coordinated backup creation now verifies the evidence store immediately and verifies the complete coordinated package before publishing the destination. A failed pre-publication check removes the temporary package. Existing or symbolic-link destinations are rejected. Regression coverage confirms a held preflight prevents publication. Tests remain deferred.

- Coordinated backup verification now cross-checks reviewed attachment references and correction-history attachment references against the evidence database in the same package. Missing records or metadata mismatches hold verification. A regression test covers the cross-store hold gate. Tests remain deferred.

- Backup and staged-restore destination checks now reject symbolic links before resolving paths. Coordinated recovery reports retain the specific cross-store attachment failure details. Added regression coverage for backup and restore symlink destinations and detailed failure reporting. Tests remain deferred.


### 20 December 2026: Coordinated backup live-drift gate

- Before publication, backup creation now recomputes per-plan snapshot identities from the live monitoring database and compares them with the copied database at the same capture timestamp.
- A changed live monitoring state aborts publication and removes the temporary package.
- Added regression coverage for a monitoring database change during the copy window. Tests remain deferred.
- The guard detects monitoring-store drift only. It does not independently pause application writes or establish an atomic transaction across the monitoring and evidence databases.


### 20 December 2026: Evidence snapshot lock

- Evidence backup creation now holds an SQLite immediate writer reservation across database snapshotting and object-store copying.
- A separate read connection performs the online backup while the reservation blocks competing metadata writes and cleanup.
- Added regression coverage proving a concurrent writer is blocked during object copying. Tests remain deferred.


## Satellite vegetation and land-cover integration (20 December 2026)

Implemented on the analytical-screening delivery branch:

- Sentinel-2 B04/B08/SCL asset downloader with signed URL handling, bounded TIFF downloads, checksums and unsigned source references.
- Windowed Sentinel-2 NDVI processing using the 10,000 reflectance scale, nearest-neighbour SCL alignment, explicit excluded SCL classes, NoData preservation and valid-pixel reporting.
- Planning-area NDVI summary compiler with mean, median, p10, p90, valid pixel count/fraction, boundary and planning-area lineage checks.
- Read-only `GET /api/v1/vegetation-indicators` endpoint with checksum, boundary, record and NDVI-range validation.
- Optional NDVI layer in the spatial map, independent of LST and population layers.
- ESA WorldCover 2021 STAC tile discovery with the 11-class legend, CC BY 4.0 attribution and product-version limitations.
- Integrated WorldCover metadata discovery into the Blantyre acquisition orchestration.

Not yet complete or verified:

- No Sentinel-2 assets have been downloaded; no NDVI raster or planning-area NDVI summaries exist as verified project outputs.
- No ESA WorldCover tile has been downloaded or clipped; no land-cover class-area summary or map layer is published.
- WorldCover 2021 is a historical reference product, not a current 2026 observation. Its global validation metrics do not establish local Blantyre accuracy.
- No tests, live provider calls, processing commands, builds or deployments were run during this implementation batch.
- Satellite outputs require visual review, source review and geographic approval before policy-facing use.

The NDVI and WorldCover products are separate evidence layers. Neither is a substitute for Landsat LST, near-surface air temperature, personal heat exposure or health-risk observations.


## ESA WorldCover land-cover processing and map integration (20 December 2026)

Added after the initial tile-discovery work:

- HTTPS map-tile downloader with bounded per-tile size, safe item IDs, redirect checks, raster structure checks, class-code validation in raster windows and SHA-256 receipts.
- Disk-backed, bounded-memory tile mosaic and clipping to the provisional Blantyre boundary.
- Geodesic pixel-area-weighted planning-area summaries for all 11 ESA WorldCover classes, with class area in km², valid classified area and class fractions.
- Read-only `GET /api/v1/worldcover-indicators` endpoint. It validates product edition, class legend, fractions, identifiers, hashes and active boundary version.
- Interactive map options for tree cover, shrubland, grassland, cropland, built-up, bare/sparse vegetation, snow/ice, permanent water, herbaceous wetland, mangroves, and moss/lichen.
- Acquisition orchestration now includes tile discovery, download, clipping and planning-area summary compilation.
- Documentation and API contract tests updated.

Not yet complete or verified:

- No WorldCover tile has been downloaded in this development session.
- No clipped raster or planning-area class-area summary has been generated from live Blantyre data.
- The default planning-area identifier field `ID_` must be checked against the downloaded source attributes before acquisition.
- No tests, provider calls, raster processing, frontend build or deployment were run.
- Local classification accuracy and ground validation remain outstanding.

The WorldCover layer is a historical 2021 classification. It must not be represented as current 2026 land cover or as a direct measurement of shade, cooling or heat exposure.


Additional delivery update: added a long-form, attributed `/api/v1/worldcover-indicators.csv` export with formula-safe area identifiers and a map download link. The export preserves class codes, class labels, areas, fractions, and pixel-support counts.


WorldCover hardening update:
- Optimised row-wise class-area accumulation to avoid repeated full-index scans.
- Separated NoData pixels from unsupported class-code pixels. The API reconciles valid, NoData and unsupported counts against all polygon pixels.
- Added valid-pixel support to map polygon tooltips.
- Added a refresh control which remains available when some, but not all, indicator services load.
- Expanded API and processing contract tests for the new count fields. Tests remain unexecuted by request.


Sentinel-2 quality and export update:
- NDVI now applies each B04/B08 raster's declared GDAL scale and offset before computing the index. The report records both values.
- Added a contract test using non-zero reflectance offsets.
- The vegetation API now validates pixel support counts, valid-pixel fraction, no-data states and percentile ordering.
- Added a formula-safe NDVI CSV export with scene and boundary provenance headers.
- Added the NDVI CSV link to the spatial map.
- Updated the SCL mask documentation.
- Tests and data processing remain deferred. No Blantyre Sentinel-2 scene has been acquired or reviewed in this phase.

Additional delivery update: added a dedicated WorldCover planning-area composition table to the Heat and Population workspaces. The table exposes all 11 class fractions, classified area, valid-pixel coverage and pixel-support counts, with area filtering and attributed CSV export. API publication now checks the planning-area checksum registered in the active boundary sidecar before serving the report.

Additional delivery update: integrated a Sentinel-2 NDVI planning-area workbench into the Heat and Population workspaces. It displays mean, median, p10/p90, valid-pixel coverage, pixel support and scene provenance, with filtering and CSV export. API publication now verifies the planning-area and boundary metadata lineage. Automated contract tests were added but remain unexecuted during the feature-development phase. No Blantyre Sentinel-2 scene has been confirmed as acquired or processed.


Additional delivery update: added a cross-indicator evidence alignment workbench. It independently checks publication state for analytical screening, WorldCover, Sentinel-2 NDVI and OSM summaries, then compares planning-area identifier sets and geometry checksums across available reports. The interface withholds matching when lineage differs and explicitly separates join compatibility from scientific comparability. It does not combine values or create a composite score. Tests and builds remain deferred; no new source acquisition or raster processing was performed in this batch.
