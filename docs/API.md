# API service

The FastAPI service exposes read-only project metadata, the dataset catalogue and validated spatial inputs. It is the contract between the Python geospatial package and the React application.

## Local setup

Install the API and development dependencies from the repository root:

```bash
python -m pip install -e ".[dev,api]"
heatadapt-api
```

The local service listens on `http://127.0.0.1:8000`. Interactive API documentation is available at `/docs`.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Service health only |
| GET | `/api/v1/project` | Project identity and scientific notice |
| GET | `/api/v1/datasets` | Full dataset provenance register |
| GET | `/api/v1/data-readiness` | Acquisition-status summary and source-level readiness notes |
| GET | `/api/v1/boundary` | Provisional ward boundary metadata and validated GeoJSON | 
| GET | `/api/v1/analytical-screening` | Published analytical screening records after report and active-boundary provenance checks | 
| GET | `/api/v1/analytical-screening.csv` | Download the same validated records as a CSV file |
| GET | `/api/v1/interventions` | Generic intervention reference catalogue with planning, lifecycle, equity and evidence considerations |
| POST | `/api/v1/scenarios/rank-sensitivity` | Compare rankings across at least two user-defined weight scenarios |

## Boundary configuration

The default boundary path is `data/boundaries/processed/blantyre_wards_2018.geojson`. Set `HEATADAPT_BOUNDARY_GEOJSON` to use a different local GeoJSON FeatureCollection.

The endpoint returns one of three explicit states:

- `missing`: no local boundary file exists. No geometry is returned.
- `invalid`: the file fails the structural GeoJSON checks. No geometry is returned.
- `available`: Polygon or MultiPolygon features pass the current structural checks and the GeoJSON is returned with feature count, geometry types and WGS84 bounds.

A successful structural check does not certify administrative authority, positional accuracy, topology or completeness. The World Bank city extent is a provisional study boundary derived from a 2016 source dataset published in 2018. It is not a legally authoritative or current administrative boundary. Compare it with current Blantyre City Council and National Statistical Office records before policy-facing use.

## Analytical screening publication
See [the analytical screening workflow](ANALYTICAL_SCREENING_WORKFLOW.md) for the compiler command, required inputs, persistent-storage configuration and interpretation gates.

The read-only endpoint `GET /api/v1/analytical-screening` serves a compiled `planning_area_analytical_screening_dataset` JSON report. It does not run geospatial processing during an HTTP request.

The default report path is `data/processed/planning_area_analytical_screening.json`. Set `HEATADAPT_ANALYTICAL_SCREENING_PATH` to the deployed report path. The report must declare `geographic_unit=planning_area` and `ward_equivalence_confirmed=false`. It includes its area identifier field, records, limitations, SHA-256 provenance for the grid, boundary, population raster, population sidecar, LST raster, LST sidecar and LST coverage raster, plus the full spatial readiness assessment when present. The readiness assessment records exact raster-grid compatibility and per-area valid-cell support; it is a technical screening, not source-authority approval.

Before returning the report, the API validates the report structure, area count, unique area identifiers and required checksum formats. It also compares the report's boundary SHA-256 with the currently configured `HEATADAPT_BOUNDARY_GEOJSON` file. A stale boundary version returns HTTP 409. A missing report or boundary returns HTTP 503. A malformed report returns HTTP 422.

For deployment, store the report and matching boundary on a persistent mounted volume. Do not rely on an ephemeral application filesystem. The endpoint remains unavailable until a compiled report exists and matches the active boundary. The frontend planning-area profiles workspace displays population and LST fields only when the endpoint returns a validated record. Missing values remain labelled as unavailable.

The CSV endpoint applies the same report and boundary checks. Null values appear as empty CSV cells; use the JSON endpoint when explicit null values are required. The endpoint does not certify source authority, validate the original raster bytes at request time, or approve the indicators for policy use. The report's `ready_for_review` state is not scientific approval. Population values are modelled estimates and Landsat values are satellite land-surface temperature.

## Data semantics

Catalogue status describes source acquisition and review state. A downloaded dataset is not automatically verified, authoritative, complete, or suitable for a specific analysis. The readiness endpoint preserves that distinction.

When a compiled screening report is published, the API returns descriptive area-level raster summaries and their provenance. It does not calculate city-wide population totals, census-ward rankings, cooling benefits or health outcomes.

## CORS

The default development origin is `http://localhost:5173`. Set `HEATADAPT_CORS_ORIGINS` to a comma-separated allowlist when using another frontend origin. Credentials and non-GET methods are disabled.


## Scenario ranking sensitivity

The POST scenario endpoint accepts user-supplied planning-area indicators, intervention assumptions, alternative scoring weights, a maintenance horizon and a user-defined cost unit.

- Normalised indicator and potential values must be in the range 0 to 1.
- Weights must be non-negative. Each scenario must have a positive total weight.
- At least two named scenarios are required.
- Planning-area and intervention-option identifiers must be unique.
- Every intervention option must reference a supplied planning area.
- Lifecycle cost is undiscounted capital cost plus annual maintenance multiplied by the supplied number of years.
- Evidence confidence is reported separately. It does not alter the weighted screening score.
- Mean rank and top-rank count describe only the supplied alternatives. They are not probabilities.
- Scores are screening indices, not estimates of cooling, air temperature, health outcomes or causal effects.

All submitted values are user assumptions unless independently sourced and verified outside this endpoint. The API does not infer or fetch local measurements.

## Evidence register

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/evidence` | Return evidence metadata, appraisal status and local-relevance assessments |

The register is stored in `data/evidence_register.json`. Records separate source identity, publication details, geography, climate context, spatial and temporal scope, method, setting, findings, limitations, Blantyre relevance and review status. The initial register is intentionally empty. Do not add a citation until the original source has been checked.

Review status describes workflow progress, not scientific endorsement. Local relevance is a separate judgement from methodological appraisal. Evidence from another city, population or climate zone must not be labelled direct Blantyre evidence without a documented basis. Findings and limitations should be concise, faithful to the source and specific about the outcome measured. A study reporting land-surface temperature must not be represented as measuring air temperature or personal heat exposure.

## Data quality assessment

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/data-quality/assess` | Screen submitted file metadata and independent QA summary counts |

The endpoint returns check-level states: `pass`, `warning`, `fail` or `not_assessed`. A blocking issue produces a `hold` gate. Otherwise, the result still requires manual review. The endpoint does not accept file bytes, recompute hashes, inspect spatial/raster contents, persist reports or promote a dataset to verified. See `docs/DATA_INTAKE_AND_QUALITY.md` for the full contract and limitations.

## Evidence register

`GET /api/v1/evidence` returns source records and explicit review metadata. The initial register is empty by design. Records require unique IDs and HTTPS source URLs. An appraised record must include a review date and reviewer notes. A direct Blantyre relevance label requires a geographic scope identifying Blantyre. These are structural safeguards, not independent source verification or an endorsement of study quality. See `docs/EVIDENCE_REGISTER.md`.

## Equity metrics

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/equity/metrics/calculate` | Calculate one of seven candidate equity indicators from explicit numerator and denominator inputs |

The request records source IDs and versions, geography, boundary version and reference period. Quality, privacy and spatial-temporal compatibility are declared gates. The API records those declarations but does not independently verify the underlying source files. Results are provisional. Missing values and zero denominators are not converted to zero. No local ward metric is preloaded or inferred. See `docs/EQUITY_ASSESSMENT_ENGINE.md`.

## Decision register and audit history

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/decisions` | Create a schema-validated proposed decision record |
| GET | `/api/v1/decisions` | List latest record versions |
| GET | `/api/v1/decisions/{decision_id}` | Read the latest record |
| PUT | `/api/v1/decisions/{decision_id}` | Append a new version using an expected-version precondition |
| GET | `/api/v1/decisions/{decision_id}/history` | Inspect immutable events and verify the hash chain |

The ledger uses SQLite and SHA-256 linked event hashes. New records must start as proposed. Updates follow the declared lifecycle and stale versions return a conflict. Approved records require a named reviewer, decision-maker, dated review and decision, an approved outcome and no unresolved failed or pending constraints.

The default SQLite path is development-only. Set `HEATADAPT_DECISION_DB` to a persistent mounted location in a deployment. The current API does not yet enforce authentication or role-based permissions. Hash-chain verification is tamper-evident, not a substitute for access control, backups or independent audit anchoring.

Scenario sensitivity outputs are attachable from the web workbench to proposed or active decision records. The exact request and response are stored under `method.parameters.scenario_sensitivity` as a new versioned audit event. The attached assumption is labelled `scenario_only` and `unvalidated`; no dataset provenance is inferred. Approved, rejected and superseded records cannot be edited in place.

The equity workbench can append provisional, blocked or non-calculable metric assessments to an eligible decision record under `method.parameters.equity_assessments`. The full request and response are preserved. The attached assumption is labelled `user_supplied` and `unvalidated`; caller-declared review gates are not independently verified by the API.


### Unified data-quality compilation

`POST /api/v1/data-quality/compile` accepts a `checks` array containing reviewed attestations for boundary, raster compatibility, provenance, temporal consistency, units, coverage and analytical fitness. Each check includes a unique ID, status, supporting report SHA-256, summary and limitations. A passed check also requires a reviewer and ISO date.

The endpoint returns independent check statuses, missing categories, status counts and an overall gate. Duplicate IDs or categories and malformed checks are rejected. Missing categories require review; any explicit hold takes precedence. The endpoint does not inspect source files, recompute supporting-report hashes or promote catalogue status.


## Intervention portfolio optimisation

`POST /api/v1/interventions/portfolio-optimise` accepts `{ "manifest": { ... } }` using the request structure in `schemas/intervention-portfolio-request.schema.json`. The endpoint returns eligible-candidate exclusions, the number of budget- and equity-constrained portfolios, and the Pareto frontier. Invalid assumptions return HTTP 422. Benefit values are analyst-supplied screening assumptions and the endpoint does not approve or select a project.


## Intervention portfolio stress testing

`POST /api/v1/interventions/portfolio-stress-test` accepts `{ "manifest": { ... } }` using `schemas/intervention-portfolio-stress.schema.json`. It returns each scenario's portfolio frontier, excluded candidates and exact-portfolio recurrence across declared scenarios. Invalid scenario assumptions return HTTP 422. Scenario recurrence is not a probability.



## Intervention monitoring and evaluation

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/interventions/monitoring-assess` | Validate a monitoring plan and summarise dated observations |

The request accepts `{ "manifest": { ... } }` using
`schemas/intervention-monitoring-manifest.schema.json`. Each plan identifies
the intervention, site, feasibility assessment, geography and boundary
version. It may link to a decision record and evidence references.

Indicators are classified as outputs or outcomes. Each declares a baseline,
dated target, measurement method, source, collection frequency and responsible
party. Missing baselines remain null. Observations preserve their dates,
values, source references and verification state. A verified observation
requires a named reviewer, but the API does not inspect source evidence.

The endpoint does not calculate target attainment, infer intervention
effectiveness, estimate cooling or health effects, or update decision and
feasibility records. Invalid manifests return HTTP 422. See
`docs/INTERVENTION_MONITORING.md`.


| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/review` | Accept, reject or correct one observation with optimistic version control |

The review body requires `action` (`accept`, `reject` or `correct`),
`reviewer`, `notes` and `expected_version`. Corrections also require
`corrected_value`, `corrected_source_reference` and `corrected_method`.
Acceptance and rejection apply only to observations in
`recorded_unverified` state. Corrections preserve the prior value and source
details in correction history and reset the current observation to
`recorded_unverified`. Each successful review appends a monitoring-plan
version. The API rejects stale versions and blocks review when the existing
hash chain fails verification.

Acceptance and correction also require a `review_checklist` object with five
boolean fields: `source_material_examined`, `site_and_date_match`,
`indicator_and_unit_match`, `method_matches_indicator` and
`transcription_reconciled`. All five must be true. The checklist is stored
with the observation as a reviewer attestation; it does not mean the API
inspected or authenticated the referenced source.

The optional `reviewed_attachment_ids` array accepts up to 10 attachment IDs.
Every selected file must belong to the exact plan, indicator and observation.
The API re-reads each file and verifies its SHA-256 before recording the
decision. The immutable observation version stores the attachment ID, filename,
media type, checksum and checksum-verification timestamp. Missing, tampered,
duplicate or unrelated attachment IDs block the review with HTTP 422.
Correction history retains the attachment snapshots from the prior measurement.

## Persistent intervention monitoring records

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/monitoring-plans` | Validate and create a plan as version 1 |
| GET | `/api/v1/monitoring-plans` | List latest saved plan versions |
| GET | `/api/v1/monitoring-plans/{plan_id}` | Retrieve one saved plan |
| PUT | `/api/v1/monitoring-plans/{plan_id}` | Append a version using `expected_version` |
| GET | `/api/v1/monitoring-plans/{plan_id}/history` | Retrieve immutable events and verify the hash chain |

Create and update requests wrap the complete manifest in a `manifest` field.
Updates also require `expected_version`. Stale writes and duplicate plan IDs
return HTTP 409. Missing records return HTTP 404. Invalid manifests return
HTTP 422.

The SQLite database defaults to `data/intervention_monitoring.sqlite3`.
Set `HEATADAPT_MONITORING_DB` to a persistent writable path in deployments.
The application must back up this database and protect the API with
authentication, role-based permissions, network controls and operational
monitoring before production use. The current API does not implement user
identity, per-site access control or record-level authorisation.

Monitoring manifests support 1 to 50 indicators per plan and up to 500
observations per indicator. Indicator IDs must be unique within a plan.
Each indicator retains an independent output/outcome classification,
measurement unit, baseline, target, and observation history. The assessment
summary reports output and outcome counts separately. These are record-size
limits, not recommendations for how many indicators a programme should use.

## Monitoring alerts and reviewer dispositions

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/monitoring-alerts` | Generate follow-up and review prompts from latest saved plans |
| GET | `/api/v1/monitoring-alert-reviews` | Return the latest saved disposition for each alert |
| POST | `/api/v1/monitoring-alert-reviews` | Append a reviewer disposition for an active alert |

The alert endpoint accepts an optional ISO date query parameter named
`as_of` for reproducible screening. Alert types include missing measurement,
overdue measurement, unverified observation and directional change review.
Supported collection frequencies are explicit. Event-based and unknown
frequencies are not assigned inferred due dates. Monthly and longer
frequencies use approximate day intervals and require confirmation against
the programme calendar.

Directional change alerts compare consecutive observations against the
indicator's declared preferred direction. They are review prompts, not
statistical trend tests or evidence of intervention failure. Alerts do not
calculate target attainment, cooling, exposure or health effects.

Reviewer submissions require an active alert ID, plan and indicator IDs,
disposition (`reviewed`, `action_required` or `not_applicable`), reviewer
name and notes. Each submission is appended to SQLite. The read endpoint
returns the latest disposition per alert. The alert itself remains active
while its underlying condition persists.

The current API does not authenticate reviewers or enforce permissions.
These records are traceable operator entries, not independently authenticated
approvals. Protect the endpoints before operational deployment.

## Monitoring CSV import and reconciliation

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/monitoring-imports/preview` | Upload and validate a CSV without changing a monitoring plan |
| GET | `/api/v1/monitoring-imports/{batch_id}` | Retrieve the persisted preview and batch status |
| POST | `/api/v1/monitoring-imports/{batch_id}/commit` | Append selected valid rows after named reviewer approval |

The preview endpoint accepts a multipart `.csv` upload. Files must use UTF-8
and must not exceed 5 MiB or 1,000 observation rows. Required columns are
`plan_id`, `indicator_id`, `date`, `value`, `source_reference` and
`verification_method`. The optional column is `notes`. One batch is limited
to one existing plan.

Each row is matched to the saved plan and indicator. The preview reports
unknown plan or indicator IDs, invalid dates and numeric values, duplicate
plan/indicator/date keys within the file, and dates already present in the
saved indicator history. Extra cells are rejected. The preview stores the
CSV SHA-256, row-level findings and plan version in the monitoring database.
Preview does not modify monitoring observations.

The commit request supplies selected CSV row numbers, the plan version
captured by preview, a reviewer name and an approval note. The API rejects
invalid selections, reused batches and plan versions changed since preview.
A successful commit appends a new monitoring plan version and marks the
import batch as consumed. The batch stores the reviewer name, approval note
and commit timestamp.

Imported observations always enter as `recorded_unverified`. Import approval
is not measurement verification. A reviewer must separately inspect the
source evidence and use the monitoring record workflow to mark an observation
verified. The CSV does not accept a verification-status field, preventing an
upload from self-certifying observations.

Reviewer names are operator-entered. The current API does not authenticate
the person or enforce permissions. Protect these endpoints before operational
deployment.
The observation append and batch-consumption update execute in one SQLite
transaction. The imported observation's verification method retains the batch
ID and CSV SHA-256, while its notes retain the operator-entered approval
identity and note inside the hash-chained monitoring version. These entries
are still operator-supplied and are not authenticated signatures. Do not
upload personal or sensitive information.
When the file offers more rows than the indicator's remaining 500-observation
capacity, the preview includes a capacity warning and leaves otherwise valid
rows selectable. Commit rechecks the selected row count and rejects an
over-capacity selection without changing the plan.
### Observation review

`POST /api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/review`

Request fields: `action` (`accept`, `reject`, or `correct`), `reviewer`,
`notes`, and `expected_version`. Corrections also require
`corrected_value`, `corrected_source_reference`, and `corrected_method`.
The route checks the current plan version and existing hash-chain integrity
before applying a review. Every successful review appends a new monitoring
version. Corrections preserve the prior value, source, method and verification
state, then reset the corrected observation to unverified. Rejected values are
retained and excluded from verified counts. Reviewer names are operator
supplied and are not authenticated identities.
 


Acceptance and correction requests must include a `review_checklist` object
with five boolean attestations: `source_material_examined`,
`site_and_date_match`, `indicator_and_unit_match`,
`method_matches_indicator`, and `transcription_reconciled`. All five must
be true. Rejection requires a reviewer and reason but does not require a
passing checklist. Ordinary plan creation and updates accept only new
recorded-unverified observations and cannot alter or remove existing
observations; use the dedicated review route for verification and correction.
The evidence integrity report also verifies the attachment metadata event
chain. Each registration appends a metadata snapshot and SHA-256 event hash.
The report distinguishes missing events, invalid chains, metadata mismatches
and orphan events from file-content checksum failures. Metadata and event
records share one SQLite database, so this is tamper-evident history rather
than protection against database replacement.
 



## Monitoring audit package export

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/monitoring-plans/{plan_id}/audit-export` | Download a ZIP audit package for one saved monitoring plan |

The version 1.2 ZIP contains the current manifest and assessment, append-only plan history, observation reviewer decisions and checklists, correction history, reviewed attachment references, latest alert-review dispositions, plan-scoped CSV import batches and previews, attachment metadata, a plan-level integrity report and checksum-verified source files. Import batches are captured from the same SQLite snapshot as the plan record and alert reviews. The original CSV bytes are not retained, so the export preserves the saved preview and checksum but cannot recompute the checksum against the original file. Attachments with missing or mismatched stored bytes are recorded with an omission reason and are not included as intact source material.

The export manifest records the plan version, record hash, hash-chain verification result, included attachment count and SHA-256 hashes for package entries. `SHA256SUMS.txt` includes the export manifest checksum. The attachment payload limit is 100 MiB per plan. A larger export returns HTTP 409.

The package is a point-in-time snapshot, not an atomic database lock or independent audit opinion. The export preserves reviewer-entered names but does not authenticate identities. Attachment inclusion does not change observation verification status. Checksums establish byte integrity, not authenticity, authorship, measurement accuracy or intervention effectiveness.


## Monitoring PDF report

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/monitoring-plans/{plan_id}/report.pdf` | Download a generated PDF report for one saved plan |

The report is built from the latest saved manifest and assessment, full append-only version history, plan-scoped attachment integrity results and alert-review dispositions. It distinguishes verified, recorded-unverified and rejected observations; retains original units, source references, baselines and targets; and lists reviewer decisions and corrections.

Target attainment is explicitly not assessed. The report does not infer intervention effectiveness, cooling, heat-exposure reduction or health impact. The evidence integrity summary is point-in-time and does not establish source authenticity or measurement accuracy. The endpoint returns `application/pdf` with `Cache-Control: no-store`.
The downloaded ZIP can be checked offline with
`heatadapt-verify-monitoring-export package.zip`. The verifier checks ZIP
entry safety, SHA-256 coverage, attachment manifest references and recomputes
the plan history hash chain. Exit code 0 means checksums and history verified;
exit code 2 means package checksums passed but plan history requires review;
exit code 1 means package verification failed. The checksum list is inside the
package and is not a digital signature or proof of package authorship.


### Monitoring report consistency

`GET /api/v1/monitoring-plans/{plan_id}/report-consistency` returns a frozen plan snapshot identity, record version/hash, version-history verification, observation verification counts, and attachment checksum/content/metadata integrity states. It flags attachment references no longer linked to an observation.

Both `GET /api/v1/monitoring-plans/{plan_id}/report.pdf` and `GET /api/v1/monitoring-plans/{plan_id}/audit-export` return `X-Monitoring-Snapshot-ID`, `X-Monitoring-Record-Version` and `X-Monitoring-Record-Hash`. The PDF includes snapshot identity in its metadata table. The ZIP export manifest includes snapshot identity and capture time. Matching IDs identify the same plan revision and event history.

The plan record and history are read in one SQLite transaction. Attachment evidence is stored separately and checked in a separate read, so the endpoint does not promise a cross-database atomic snapshot. No CSV report endpoint is included. Snapshot identifiers and checksums are not digital signatures.


### Independent report and export verification

The audit ZIP verifier independently recomputes the snapshot ID from the current record identity, ordered version-event hashes, latest alert-review dispositions and plan-scoped import batches. It validates alert-review plan and indicator references, dispositions and timestamps. It checks import-batch identity, preview checksum linkage and pending/committed metadata. It also checks verified and rejected observation totals against the exported assessment summary. A checksum-correct archive with an inconsistent snapshot, cross-plan record or observation count is rejected.

PDF document metadata includes the plan ID, snapshot ID, record version and record hash. The API consistency response includes assessment-count mismatches. These checks provide internal consistency evidence only, not a digital signature or source-authenticity proof.

The snapshot ID also includes the captured latest alert-review dispositions. The ZIP verifier recomputes this component from `audit/reviewer-decisions.json`, so a modified reviewer-disposition inventory invalidates the snapshot identity even if plan version and history hashes remain unchanged.

Monitoring report endpoints expose three identity headers: `X-Monitoring-Snapshot-ID`, `X-Monitoring-Evidence-Snapshot-ID` and `X-Monitoring-Report-Snapshot-ID`. The PDF metadata and ZIP export manifest carry the same identifiers. Evidence metadata and event rows are captured in one evidence-database read transaction. File bytes are read and hashed once; ZIP assembly uses the captured bytes. The ZIP verifier recomputes the evidence inventory digest and combined report identity. The plan and evidence databases remain separate transactional stores, so this contract does not claim a globally atomic snapshot.


### Evidence attachment upload concurrency

`POST /api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/evidence`

The multipart form requires `expected_version` alongside the file, source description and uploader name. The client must submit the plan version displayed when the attachment form was loaded. A stale version returns HTTP 409 and creates no attachment metadata record. Reload the plan before retrying. The server also rechecks the plan fingerprint during registration to detect a revision that races with the upload. These checks do not create a transaction spanning the monitoring database, evidence database and filesystem.


A committed CSV import stores a receipt in its saved preview within the same transaction as the plan version event and batch status update. The receipt records the resulting plan version, event hash, selected row numbers and imported observation count. Audit export verification reconciles each selected row against the observation content in the matching immutable plan-history event. Imported observations must remain `recorded_unverified`. The verifier checks the batch marker, CSV checksum reference, date, value and source reference. This establishes record linkage, not source authenticity or measurement validity.


Staged CSV import previews expire 30 days after creation. The preview response and `GET /api/v1/monitoring-imports/{batch_id}` include `expires_at`; the detail endpoint reports an overdue pending batch as `expired`. The commit endpoint checks expiry again inside the database write transaction and returns HTTP 409 for an expired batch. Create a fresh preview against the current plan version instead. Expired previews are retained for audit and are not automatically deleted.


Cancel a pending CSV preview with `POST /api/v1/monitoring-imports/{batch_id}/cancel` and JSON fields `reviewer` and `reason`. Both fields are required. The response includes `cancelled_at`, `cancelled_by` and `cancellation_reason`. The endpoint returns HTTP 409 for a previously cancelled, committed or expired batch. Cancellation preserves the preview and does not modify the monitoring plan version or observations. Reviewer identity is entered by the caller and is not authenticated by the current API.


A pending import preview is returned with status `superseded` when its captured `preview.plan_version` no longer matches the current monitoring plan version. This state is derived at read time and retained in frozen audit snapshots. Committing a superseded preview returns HTTP 409; upload a new preview against the current plan version.


## Satellite vegetation indicators

`GET /api/v1/vegetation-indicators` returns a separately compiled Sentinel-2 planning-area NDVI summary. The default report path is `data/processed/sentinel2_planning_area_ndvi_summary.json`; override it with `HEATADAPT_VEGETATION_INDICATORS_PATH`.

The API validates report type, schema version, record count, unique planning-area IDs, NDVI statistic ranges, source checksum formats and the active boundary checksum. Missing reports return 503, stale boundary versions return 409, and malformed reports return 422. The map uses `ndvi_mean` as an optional relative-colour layer and shows the source scene identifier and acquisition date where available.

NDVI remains a spectral greenness indicator, not canopy, shade, biomass or cooling. It is not merged into the LST or population screening report. Outputs remain review-required.


## ESA WorldCover planning-area indicators

`GET /api/v1/worldcover-indicators` returns the ESA WorldCover 2021 v200 class-area summary. The default report path is `data/processed/worldcover_planning_area_summary.json`; override it with `HEATADAPT_WORLDCOVER_INDICATORS_PATH`.

The API checks the 2021 v200 product declaration, all 11 class codes, unique planning-area identifiers, class area and fraction ranges, fraction totals, provenance hash formats and the active boundary checksum. Missing report returns 503, stale boundary returns 409 and malformed report returns 422. The map offers a separate layer for each class.

Class fractions describe the valid classified pixel area in a provisional planning polygon. They do not represent verified current ground conditions or local classification accuracy.


The matching long-form CSV export is available at `GET /api/v1/worldcover-indicators.csv`. It emits one row per planning area and class, includes product edition, area, fraction, valid-pixel support and status, and returns ESA attribution and CC BY 4.0 headers. Formula-like planning-area identifiers are escaped for spreadsheet use.


The matching NDVI CSV export is available at `GET /api/v1/vegetation-indicators.csv`. It includes mean, median, p10 and p90 NDVI, valid-pixel counts and fractions, scene ID, acquisition time and boundary checksum. Formula-like planning-area identifiers are escaped for spreadsheet use. Response headers identify Sentinel-2 Level-2A and state the index interpretation limit.

The WorldCover route `GET /api/v1/worldcover-indicators` validates the 2021 v200 class legend, per-area pixel support, class-area totals and fractions, boundary checksum, boundary metadata checksum, and the planning-area checksum registered in the active boundary sidecar. A report tied to a different planning-area geometry version returns 409. A boundary sidecar without a registered planning-area checksum returns 503. The companion `GET /api/v1/worldcover-indicators.csv` returns one row per planning area and class with ESA attribution and CC BY 4.0 licence headers.


The vegetation routes `GET /api/v1/vegetation-indicators` and `GET /api/v1/vegetation-indicators.csv` publish Sentinel-2 planning-area NDVI summaries. The JSON route checks the NDVI and processing-report hashes, planning-area and planning-area-sidecar hashes, boundary hash and boundary-sidecar hash. It compares the report's planning-area checksum and boundary metadata checksum with the active boundary sidecar. Stale boundary or planning-area versions return 409; missing boundary or planning-area registration returns 503; malformed report or sidecar metadata returns 422. The CSV includes per-area NDVI statistics, valid-pixel support, scene ID, acquisition timestamp and boundary checksum, with spreadsheet-formula protection for area identifiers.


The cross-indicator evidence alignment workbench reads the existing analytical-screening, WorldCover, Sentinel-2 vegetation and OSM indicator endpoints independently. It reports publication/validation state and checks planning-area identifiers and geometry checksums across available reports. It does not create a new composite score or merge indicator values. A failed or missing report is shown separately. Exact identifier and geometry agreement establishes join compatibility only; it does not establish temporal, resolution or scientific comparability.


### Source acquisition provenance

`GET /api/v1/source-provenance` returns one lineage record for every dataset in the source catalogue. Each item includes catalogue acquisition status, provenance completeness, source version, timezone-aware acquisition time, source SHA-256, artifact reference, validation status, validation-report SHA-256, reviewer details and outstanding fields.

The response distinguishes `not_recorded`, `partial` and `complete`. Completeness requires explicit acquisition, integrity, validation and review metadata. The endpoint does not infer a download from a catalogue status and does not verify artifact bytes at request time.

The manifest is `data/source_provenance.json`. Review-event records must use catalogue dataset IDs and the documented event fields. Invalid normalized events, duplicate IDs, unsafe artifact references, invalid hashes and incomplete passed-validation metadata are rejected. Records with non-catalogue IDs and fields outside the review-event schema are not mapped into lineage; their count is exposed as `unrecognized_record_count` and the response notice identifies that they are excluded. No missing field is inferred from those records.


### File-aware GeoJSON intake integrity

`POST /api/v1/data-intake/geojson` requires a publisher-declared `source_version` in addition to the file, dataset ID, source/custodian, HTTPS source URL, licence and intended use. The API inspects the actual GeoJSON bytes, computes SHA-256, verifies the digest again from a temporary stored copy, and records the version declaration in the intake manifest.

`GET /api/v1/data-intake/geojson` recomputes the stored artifact checksum and returns `integrity_status` as `stored_bytes_match`, `stored_file_missing` or `stored_bytes_mismatch`. The upload response's `stored_bytes_verified` confirms the immediate stored-copy check.

These checks establish byte consistency against the intake manifest only. Uploads remain pending review, do not promote the catalogue and are not authorised for analysis.


## Raster and tabular artifact intake

- `POST /api/v1/data-intake/artifacts`: accepts multipart CSV or GeoTIFF uploads up to 50 MiB. Required fields: `file`, `dataset_id`, `source_name`, HTTPS `source_url`, `licence`, `source_version` and `intended_use`.
- `GET /api/v1/data-intake/artifacts`: returns the persisted inventory and recomputed stored-byte integrity status.
- Optional `profile`: `generic`, `worldpop_population_raster`, `worldpop_population_table`, `landsat_lst_raster` or `landsat_scene_table`.
- Profile-specific form fields include `source_product`, `data_year`, `spatial_resolution`, `raster_variable`, `band_asset`, `units`, `nodata_value`, `boundary_sha256`, `population_type`, `scene_id`, `acquired_at`, `platform`, `qa_assets` and `stac_collection`.

The response contains the structural inspection, profile report, blocking issues and unverified uploader declarations. TIFF profile metadata remains unverified until inspected by the raster-processing workflow. These endpoints do not publish files to the catalogue.


### File-aware raster and tabular intake

- `POST /api/v1/data-intake/artifacts`: accepts multipart CSV or GeoTIFF uploads, source provenance, a validation profile and profile-specific declarations. Maximum upload size is 50 MiB.
- `GET /api/v1/data-intake/artifacts`: returns stored manifests, profile reports, and recomputed stored-byte integrity status.

Supported profiles:
- `generic`
- `worldpop_population_raster`
- `worldpop_population_table`
- `landsat_lst_raster`
- `landsat_scene_table`
- `sentinel2_ndvi_raster`
- `sentinel2_ndvi_table`
- `worldcover_class_raster`
- `worldcover_class_table`

Profile reports separate file-derived metadata checks from uploader declarations. GeoTIFF inspection reads dimensions, CRS, affine transform, band count and types, bounds, resolution, NoData, scale, offset, units and selected identity tags. It does not read pixel values. Profile-specific raster checks compare selected file metadata with declared requirements. A `review_required` result is not an approval and does not promote the dataset catalogue. See `DATA_INTAKE_AND_QUALITY.md` for required fields and scientific limitations.


### GeoTIFF metadata fields and limits

The API install extra includes Rasterio. GeoTIFF metadata is read in memory and stored in the artifact inspection report. Reported fields include driver, dimensions, band count, data types, CRS, projected units, bounds, affine transform, resolution, NoData, scale, offset, band descriptions and units, selected identity tags and total grid-cell count.

Raster profile checks include:
- WorldPop: one numeric band, projected metre CRS, finite non-degenerate transform, declared 100 m or 1 km resolution within 5%, and declared NoData agreement.
- Landsat LST: one derived surface-temperature band, projected metre CRS and finite non-degenerate transform.
- Sentinel-2 NDVI: one floating-point NDVI band, projected metre CRS and finite non-degenerate transform.
- ESA WorldCover: one integer classification band, projected metre CRS, finite non-degenerate transform and 10 m resolution within 0.5 m.

The endpoint does not read pixel blocks. It does not validate raster values, calibration, QA mask application, source authenticity, scene-to-band identity, boundary overlap or grid alignment against an approved study boundary. Metadata checks are screening checks, not scientific validation.


Raster-profile uploads also compare the declared boundary SHA-256 with the active validated boundary file. The API transforms boundary geometries into the raster CRS and rasterizes the boundary in bounded windows, counts pixel centres inside the polygon and reports the fraction covered by the raster extent. Coverage below 99% places the profile on hold. Raster profiles require a north-up, unrotated, square-pixel grid. Product-specific resolution checks screen WorldPop, Landsat LST, Sentinel-2 NDVI and ESA WorldCover grids. Extent overlap is not pixel-level coverage or proof of exact alignment with other datasets.


Raster-profile validation also reads band 1 values only for pixel centres inside the active study boundary. The report includes valid-data, NoData and non-finite pixel counts, observed minimum and maximum, and profile-specific domain checks: non-negative WorldPop values, NDVI within -1 to 1, official WorldCover class codes, and broad Celsius/Kelvin bounds for Landsat LST. The scan uses bounded windows. It does not validate all bands, calibration, QA masks, source identity or scientific suitability. Generic TIFF intake remains metadata-only.


### Cross-dataset raster grid compatibility

On dataset-specific raster upload, the API compares the candidate raster with up to 25 existing raster artifacts. Reference artifacts must have checksum-matching stored bytes and a passed active-boundary checksum check matching the candidate boundary. The response field `grid_compatibility` contains comparison count, excluded-reference count, per-dataset CRS, resolution, affine transform, status and preparation action.

Statuses are `grid_aligned`, `resampling_required`, `origin_mismatch`, `reprojection_required`, and explicit holds for missing or invalid grid metadata. The comparison does not modify data, perform reprojection/resampling, or establish scientific comparability. No matching verified reference is reported explicitly rather than inferred.


### Raster grid and valid-data support comparison

The artifact upload response includes `grid_compatibility` for eligible raster candidates. When a checksum-verified reference raster shares the candidate's validated study-boundary checksum and the grids align with overlapping extents, the API adds `validity_support`. This bounded band-1 comparison reports total overlap cells, valid cells per raster, jointly valid and either-valid cells, shared-valid fraction, and Jaccard valid-mask overlap. It is limited to 20 million overlap cells and reads in 512-row chunks.

No pixel values are compared, resampled or combined. Different grids and non-overlapping extents do not receive mask metrics. Matching mask support does not establish scientific comparability.


Raster grid comparison responses include a `validation_evidence` snapshot for each eligible reference. The snapshot captures both artifact hashes, declared source versions, profile screening states and checks, the active-boundary checksum, grid disposition, valid-data support summary and capture timestamp. A canonical JSON SHA-256 digest identifies the captured snapshot content. The status is `screening_evidence_only` and `approval_granted` is false. This is not a digital signature, independent review, source-authenticity check or scientific approval.


### Raster comparison reviewer decisions

- `GET /api/v1/data-intake/artifacts/{dataset_id}/reviews`: retrieve and verify the append-only reviewer event history.
- `POST /api/v1/data-intake/artifacts/{dataset_id}/reviews`: append a decision tied to the exact evidence and candidate-file SHA-256 values. Required JSON fields: `reviewer`, `disposition`, `reason`, `evidence_sha256`, `candidate_sha256`, and `expected_version`.

Allowed dispositions are `approve_screening_evidence`, `reject_screening_evidence` and `request_revision`. Stale versions, altered/missing files, stale evidence and approval attempts against held profiles return conflict responses. The history includes a chained event hash and supports integrity verification. Reviewer names remain caller-supplied, not authenticated. These decisions do not grant scientific approval or promote the dataset catalogue.


## Artifact intake reviewer authentication

The artifact upload and reviewer-decision endpoints accept a Supabase access token in the `Authorization: Bearer` header. The API validates the token against the configured Supabase Auth `/auth/v1/user` endpoint. The verified Supabase user UUID is stored as the submitter or reviewer identity.

Reviewer permissions are read only from `app_metadata.heatadapt_roles`. Supported values are `artifact_reviewer` and `artifact_approver`. The API ignores `user_metadata` for authorization. Uploads without a valid access token remain possible for compatibility but are recorded without a verified submitter and cannot enter the reviewer workflow.

Configure `HEATADAPT_SUPABASE_URL` and `HEATADAPT_SUPABASE_PUBLISHABLE_KEY` on the API service. The publishable key is not a service-role credential. Never configure a service-role key in the browser.


## Reviewer role administration

- `GET /api/v1/admin/reviewer-accounts?page=1&per_page=100`: list Supabase accounts and current artifact-review roles. Requires a verified platform administrator.
- `PUT /api/v1/admin/reviewer-accounts/{user_id}/roles`: assign `artifact_reviewer`, `artifact_approver`, both, or an empty list to revoke all artifact-review roles. Requires a verified platform administrator. The caller cannot change their own artifact-review roles.
- `GET /api/v1/admin/reviewer-role-audit`: verify and retrieve the role-change hash chain. Requires a verified platform administrator.

The backend requires `HEATADAPT_SUPABASE_SERVICE_ROLE_KEY` for Auth Admin API calls. This key is server-only. The API preserves unrelated `app_metadata` values and writes role changes to a local hash-chained JSONL audit file. The audit file is not immutable or multi-worker safe; production deployment requires durable transactional storage.
