# Intervention monitoring and evaluation

The monitoring register links one intervention site to its feasibility
assessment, optional decision record, evidence references and multiple
indicators. Each indicator has its own baseline, target, collection method,
responsible party and dated observation log.

## Evidence integrity report and attachment verification

The observation review workspace validates the integrity report type, generated timestamp, scope counts, attachment categories and observation coverage totals before showing summary figures. The attachment detail count must match the declared attachment scope, and attachment IDs and SHA-256 digests must be unique and well-formed. The report distinguishes file-byte integrity from metadata-event integrity and observation review state.

Before a source attachment is downloaded, the browser compares the response checksum header with the registered digest and computes SHA-256 over the downloaded bytes. A mismatch blocks the download. This establishes byte equality with the registered digest, not publisher authenticity, measurement validity or reviewer identity. Retry controls allow operators to reload the report and saved monitoring records after a service failure.




## Cross-register decision and evidence references

### Immutable cross-register reference snapshots

When a monitoring plan is saved with a resolved decision ID, its manifest now pins the decision record version and record hash. The manifest also stores matched evidence reference IDs, source versions, appraisal states, Blantyre relevance states and reciprocal decision-link status observed at save time. These fields form part of the monitoring record's immutable version and hash chain.

Each matched evidence snapshot preserves both the decision-record source version and the evidence-register source version. A mismatch is retained as a mismatch rather than being treated as a match. When a saved monitoring plan is reopened, the workspace compares its pinned decision version/hash with the current decision record and reports later changes without rewriting the historical plan.

The monitoring validator checks the paired decision version/hash, digest format, unique evidence IDs, membership in the manifest evidence-reference list, allowed appraisal/relevance states and reciprocal-link boolean. Existing records without these optional snapshot fields remain readable. CSV and JSON exports preserve the pinned snapshot. Later decision or evidence-register updates do not silently rewrite historical monitoring records.



Monitoring plans with a decision ID now resolve the latest decision-register envelope before save and when a saved plan is reopened. The workspace checks decision ID, version, record-hash format, record identity and boundary-version consistency. A boundary mismatch blocks saving a new or revised monitoring record against the selected decision.

When monitoring evidence references are supplied, the workspace also reads the evidence register. It compares each reference against the decision's evidence links and the evidence register's current source version. The cross-reference summary identifies references absent from the decision, references absent from the evidence register, version mismatches, and missing reciprocal links in the evidence record's linked_decisions field. It also identifies matched evidence records not yet appraised.

A resolved cross-reference is not a cryptographic verification of the decision envelope, an appraisal of the evidence source, or proof of intervention effectiveness. The decision record hash is captured as a version identifier; the decision API's audit history is the source for hash-chain verification. Feasibility assessment IDs remain operator-supplied references because no persistent versioned feasibility lookup endpoint is available.

## Monitoring report snapshots and register validation

The monitoring workspace validates saved plan envelopes before display and export. It checks plan identity, version, record hash, manifest identity, indicator IDs, indicator types and assessment summary totals. Indicator counts, output/outcome counts, indicators with observations and verified-observation counts must reconcile with the returned detail records. Duplicate plan and indicator IDs are rejected.

Audit history is checked for contiguous versions, supported actions, chronological timestamps, unique event hashes, previous-hash continuity and matching plan identity. The final event version and hash must match the selected current record. The API supplies the cryptographic verification result; the browser does not independently recompute canonical event hashes.

The CSV report now uses spreadsheet-safe cell escaping, UTF-8 BOM and CRLF line endings. The JSON snapshot includes currently loaded monitoring plans, alert records and alert reviews, plus the selected plan's loaded audit events, current version and record hash, and API-reported chain verification status. Its scope statement identifies the loaded data included. The export does not infer impact, target attainment or health benefits.


## Decision, evidence and feasibility cross-links

When a monitoring plan includes a decision ID, the monitoring workspace resolves the current decision-register envelope before saving. It checks decision identity, version, SHA-256 record hash, geography boundary version and evidence-link structure. A boundary-version mismatch blocks the save. Evidence references are compared with the decision's evidence IDs; matched source versions and unmatched references are preserved in the monitoring JSON snapshot. Unmatched references are reported rather than silently treated as linked.

The decision register also lists monitoring plans whose manifest carries its decision ID. The list shows plan ID, current version, site, indicator count and record-hash prefix. The link is a live lookup of the current monitoring register, not a new decision audit event.

Feasibility assessment IDs are retained as operator-supplied references. The current feasibility assessment API returns a calculated result but does not expose a persistent lookup or versioned audit endpoint. The JSON export therefore labels the feasibility reference as operator_supplied_unverified; it must not be interpreted as a verified assessment record.

## Indicator design

Each indicator is classified as an output or an outcome. An output records
delivery or implementation, such as trees planted or public water points
installed. An outcome records a subsequent condition, such as tree survival,
access to shade or a measured environmental change. Outcome indicators need
a defensible evaluation design before attributing change to an intervention.

Every indicator declares its unit, measurement method, data source, collection
frequency, responsible party and target direction. The target is a dated,
documented planning value. The compiler does not determine whether a target
is appropriate.

## CSV import response integrity

The browser validates the monitoring CSV preview before presenting selectable rows. It reconciles total, valid and rejected row counts; checks unique row numbers; validates source references and row statuses; and checks capacity-warning fields. A preview with inconsistent metadata is rejected.

After commit, the browser checks the returned batch ID, plan ID, version increment, imported row count, record hash and `recorded_unverified` state against the selected preview. A successful import appends observations as unverified. Import approval does not establish observation verification or measurement accuracy.


## Baselines and observations

A baseline is measured, unavailable or not applicable. Unavailable baselines
stay null; they are not replaced with zero. A measured baseline requires a
date, value and source reference.

Observations require a date, numeric value, source reference and verification
method. An observation starts as recorded_unverified. The verified state
requires a named reviewer, but the compiler does not inspect source material.
The reviewer remains accountable for verification.

The output preserves every observation and reports the latest observation by
date for each indicator. Indicators retain separate units, baselines, targets
and observation histories. Duplicate indicator IDs are rejected within a
plan. It does not calculate target attainment or label an intervention
successful. Different units, methods, seasons, sites and source quality need
human review before comparison.

## Interpretation safeguards

- A registered plan is not proof of implementation.
- An observation is not proof of causal impact.
- A verified record means a reviewer and verification method were declared.
- Satellite land-surface temperature is not air temperature, indoor
  temperature, personal heat exposure or clinical heat risk.
- Cooling and health outcomes need suitable local measurement and evaluation.
- Monitoring does not update the decision register or feasibility assessment.
- Do not collect identifiable or sensitive personal data in this register.

## Command

```bash
heatadapt-assess-intervention-monitoring monitoring-plan.json \
  --output reports/monitoring-assessment.json
```

The input structure is defined in
schemas/intervention-monitoring-manifest.schema.json. The command refuses
to overwrite an existing output. See docs/DECISION_TRACEABILITY.md.

## Web workspace

The Monitoring page supports a primary indicator and additional indicators
within one site-level plan. Each indicator has an independent type, unit,
measurement method, source, frequency, responsible party, baseline, target
and dated observations. Operators can add or remove indicators and maintain
separate observation logs. Loading a saved plan restores all its indicators.

Saving appends a new plan version containing the full set of indicators. The
API compiles each indicator independently and returns a plan-level summary
with output, outcome and observation counts. Target attainment remains
unassessed.

## Persistent records and version history

The API now stores complete monitoring manifests and compiled assessments in
SQLite. Version 1 is created through `POST /api/v1/monitoring-plans`.
Revisions use `PUT /api/v1/monitoring-plans/{plan_id}` and an
`expected_version` precondition. A stale version returns HTTP 409 rather than
silently overwriting a newer record.

Each create or update appends an immutable event containing the manifest,
assessment, timestamp, previous hash and event hash. The history endpoint
recomputes the chain and compares its final hash with the current record.
This provides tamper-evident change history, not protection against an
administrator who can replace the database and its backups.

The Monitoring workspace lists saved plans, loads the latest version, shows
version history and lets an operator append a new version. A New plan action
starts a separate record. Site identity fields (intervention, site, geography
and boundary version) are immutable after creation. All indicator definitions,
baselines, targets and observations are retained in each prior version.

The database defaults to `data/intervention_monitoring.sqlite3`. Set
`HEATADAPT_MONITORING_DB` to a persistent storage path for deployment.
SQLite persistence depends on the deployment preserving this file across
restarts and releases. Configure backups and recovery procedures.

## Security and operational boundary

The current monitoring endpoints do not authenticate users or enforce
organisation, site or role permissions. Do not deploy these write endpoints
for confidential or personal information. Before operational use, add
authenticated identity, role-based authorisation, site-level access policy,
database backup/restore testing, retention rules and audit review. The
hash chain does not replace these controls.

## Monitoring analytics workspace

The Monitoring workspace summarises saved server-side records by plan, site,
indicator and observation. Its overview reports saved plans, distinct
intervention sites, indicator count, observations and verified observations.
The indicator register keeps units, baselines, targets and observation counts
visible for each indicator.

The timeline displays one selected indicator at a time. It plots its dated
baseline and observations using the indicator's original unit. A declared
target appears as a reference line only. The chart does not calculate target
attainment, interpolate missing dates, combine different units or infer
intervention impact. Verified and unverified observation points have separate
markers.

The data-quality panel reports the share of observations marked verified,
indicators without measured baselines and indicators without observations.
The verification share describes recorded review labels, not independent
source audits. Missing baselines and missing observations are not converted
to zero.

The CSV export contains one row per observation, with plan, site, intervention,
indicator, baseline, target, source, verification and record-version fields.
Indicators without observations still receive a row with empty observation
columns. The export is a reporting extract of the saved latest versions, not
a substitute for the append-only event history. Earlier revisions remain
available through the record history endpoint.

## Alert screening and review workflow

The alert register is generated from the latest saved plan versions. It
creates four types of follow-up prompt:

- Missing measurement: no observation exists yet. This is a request to confirm
  collection status, not an overdue judgement or a zero measurement.
- Overdue measurement: a supported collection-frequency interval has elapsed
  since the latest observation. Weekly and fortnightly schedules use fixed
  day intervals. Monthly, quarterly, half-yearly and annual schedules use
  approximate day counts. Confirm the actual collection calendar.
- Unverified observation: a recorded observation still carries the
  `recorded_unverified` state.
- Directional change review: the latest observation moved opposite to the
  declared preferred direction compared with the preceding observation.

The system does not infer due dates for event-based or unsupported frequency
labels. It does not classify a directional change as statistically significant,
a persistent trend or intervention failure. Measurement comparability,
seasonality, missingness and site context require human review.

Reviewers can append one of three dispositions: `reviewed`,
`action_required` or `not_applicable`. Each entry requires a reviewer name
and notes and is stored as an append-only review event. The workspace displays
the latest disposition for each active alert. A disposition does not erase the
alert. The alert clears only when its triggering condition no longer applies
to the latest saved monitoring data.

Reviewer names are operator-entered. The current API does not authenticate
identities or enforce reviewer permissions, so these entries are not
independently authenticated approvals. Do not treat an alert as evidence of
intervention failure, cooling performance or health impact.

## CSV field observation import

The Monitoring workspace accepts UTF-8 CSV files for importing observations
into one existing monitoring plan. Required columns are `plan_id`,
`indicator_id`, `date`, `value`, `source_reference` and
`verification_method`. The optional column is `notes`. The limit is 5 MiB
and 1,000 observation rows per batch.

The preview resolves plan and indicator IDs against the current saved register.
It identifies invalid dates and values, missing source references, unknown
indicators, duplicate dates within the CSV, duplicate dates already saved and
extra row cells. The preview records the file SHA-256 and the monitoring plan
version. It does not alter the observation history.

The operator selects valid rows and enters a reviewer name and approval note
before committing. The API rejects a batch if the plan has changed since
preview, if the batch was already consumed or if a selected row is invalid.
A successful commit creates a new immutable monitoring-plan version and
stores the import batch, file checksum, reviewer-entered approval and
timestamp.

Every imported observation is forced to `recorded_unverified`. CSV import
approval means the selected rows were reconciled for entry. It does not mean
the measurement source was independently verified. The observation must pass
the separate verification workflow before receiving verified status. The
import format does not accept a verification-status column.

The current system records reviewer names as entered text. It does not
authenticate the reviewer or enforce permissions. Do not treat the import
approval as an authenticated signature or institutional authorisation.

The import workflow does not accept individual names, contact details or
personal identifiers as required fields. Do not place personal or sensitive
information in optional notes, source references or uploaded files. Use
programme-approved, site-level monitoring data only.
If a CSV contains more valid rows than the remaining 500-observation capacity
for an indicator, preview reports the remaining capacity without discarding
the rows. The operator selects a subset. The commit endpoint rechecks the
selected count against the current plan before appending anything.

## Observation verification and correction

The Monitoring workspace includes a reviewer queue for saved observations.
Select a plan, indicator and observation to inspect its value, unit, date,
source reference, measurement method and previous review notes.

An unverified observation can be accepted or rejected. Acceptance records
the reviewer, review timestamp and review notes, then changes the status to
`verified`. Rejection preserves the recorded value and changes the status to
`rejected`, with reviewer, timestamp and reason. A second acceptance or
rejection of an already reviewed observation is blocked.

A correction is available for an observation in any verification state.
The system appends the previous value, source reference, method, verification
state, reviewer, timestamp and correction reason to correction history. It
then updates the current value and source details and resets verification to
`recorded_unverified`. Corrected observations require a fresh review.
Previous monitoring versions remain in the hash-chained record history.

Each review checks the monitoring history integrity and expected plan version.
A stale version returns a conflict and requires the reviewer to reload. A
review decision creates a new immutable monitoring-plan version. The review
API does not inspect source documents, authenticate reviewer identity or
replace organisational quality-assurance procedures.

## Field observation verification and correction

The Monitoring workspace includes a reviewer queue for saved observations.
Each item shows the site, indicator, date, value, unit, source reference and
measurement method. Reviewers enter their name and a reason before taking
action.

The versioned review endpoint is:

`POST /api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/review`

Every request includes an action, reviewer, notes and the current
`expected_version`.

- `accept` changes a recorded-unverified observation to verified and records
  the reviewer and review timestamp.
- `reject` marks an unsupported observation as rejected. The original value
  and source remain in the monitoring record. Rejected values do not count as
  verified observations.
- `correct` requires a corrected numeric value, source reference, measurement
  method and reason. The prior value, source, method, verification state,
  reviewer and timestamp are retained in correction history. A corrected
  observation returns to recorded-unverified status and needs a new review.

Each decision appends a monitoring-plan version. Earlier versions remain
available through the history endpoint and are covered by the existing
SHA-256 event chain. A stale version returns HTTP 409. Review is blocked when
the existing plan history fails integrity verification.

A reviewer name is operator-entered text, not an authenticated identity.
The platform does not inspect uploaded source documents, verify signatures,
or establish whether a reviewer is institutionally authorised. Acceptance
records a declared review decision, not proof of measurement accuracy.
Correction does not erase the original value. Do not put personal or
sensitive information in review notes or source references.

### Structured evidence checklist

Acceptance and correction require five reviewer confirmations:

1. The cited source material was inspected.
2. The source matches the recorded site and observation date.
3. The source measures the declared indicator in the stated unit.
4. The measurement method is appropriate and reproducible.
5. The entered value matches the source or the documented correction.

All five checks must be confirmed before an observation is accepted or
corrected. The checklist and reviewer notes are retained with the observation
and its version history. Rejection remains available when evidence is
insufficient and requires a reviewer reason.

Checklist entries are reviewer attestations, not automated tests of evidence
quality. The platform does not receive or inspect source documents through
this checklist. A checked box does not prove source authenticity, independent
measurement, representativeness or intervention effectiveness. A corrected
observation returns to unverified status and must pass a new review.


## Observation source attachments

The API accepts supporting source files for an existing saved observation. Uploads are linked by plan ID, indicator ID and observation date. Supported formats are PDF, JPEG, PNG, CSV and plain text, with a 10 MiB per-file limit. The server checks the declared media type against basic file signatures, records the original filename, byte count, SHA-256 checksum, source description, uploader-entered name and timestamp, and stores the bytes under a content-addressed key.

- `POST /api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/evidence`
- `GET /api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/evidence`
- `GET /api/v1/monitoring-evidence/{attachment_id}/content`

The download endpoint rechecks the stored bytes against the recorded checksum and forces an attachment download. Metadata and content are not embedded in monitoring manifests, so the observation's version history is not rewritten when a file is attached. Attachments are labelled `attached_not_independently_verified`. A checksum establishes byte-level integrity after registration, not source authenticity, authorship, signature validity, date accuracy or measurement truth.

Evidence storage defaults to `data/monitoring_evidence`; set `HEATADAPT_EVIDENCE_DIR` to a persistent protected directory. The current API has no authentication or site-level authorisation. Do not deploy file upload or download endpoints publicly until authenticated access, malware scanning, retention, backup, privacy review and access logging are implemented. Do not upload personal or sensitive records.


## Evidence attachment interface

The observation verification workspace displays the source attachment register inside each observation card. Reviewers can upload a PDF, JPEG, PNG, CSV or plain-text source file, enter a source description and uploader name, inspect the recorded checksum and metadata, and download a checksum-verified copy. The interface labels every attachment as not independently verified.

The upload form is limited to 10 MiB per file. The API checks the file extension and basic content signature. The browser's declared MIME type is not accepted as proof of authenticity. Download responses force an attachment download rather than rendering untrusted files inline.

The attachment register is stored separately from the monitoring manifest. Uploading a file does not silently change the observation's verification state or rewrite the plan's observation history. Reviewers still need to inspect source material and complete the structured evidence checklist before acceptance. The attachment interface does not scan for malware, authenticate the uploader, validate document signatures or establish measurement accuracy.

Before submitting a review, a reviewer can select specific attachments to
include in the decision. The review endpoint confirms every selected file is
linked to the exact observation and recomputes its SHA-256. The monitoring
version stores the selected attachment ID, filename, media type, checksum and
verification timestamp. A missing or altered file blocks the review. When an
observation is corrected, the previous attachment snapshots are retained in
correction history and the newly selected files are recorded for the corrected
measurement. This establishes which stored files were referenced by a review;
it does not establish who authored the source or whether the measurement is
true.

The API currently has no authentication or site-level permissions. Keep upload and download endpoints restricted to a trusted development environment until access control, malware scanning, backup, retention and privacy controls are implemented.

For acceptance and correction, the reviewer must complete five evidence
attestations: source material examined, site and date match, indicator and unit
match, measurement method match, and transcription reconciled. These attestations
are stored with the review or correction history. They are not automated checks
and do not authenticate the source. Rejection requires a reviewer and a reason,
but does not require the evidence checklist to pass.

New observations must enter as recorded-unverified. Generic plan updates cannot
mark observations verified, alter or remove saved observations, or remove
indicators from a saved plan. Only the dedicated review endpoint changes an
observation's review state. This protects the reviewer history from ordinary
form edits.


## Evidence integrity and coverage report

The evidence integrity report inventories registered observation attachments and checks stored object existence, SHA-256 equality, declared media-type support and observation linkage. It also reports repeated file checksums, observations without attachments, and measurement-verification counts.

`GET /api/v1/monitoring-evidence/integrity` returns a point-in-time report. The report status remains `review_required`; counts are operational screening signals, not a certification. Missing attachments do not prove a measurement is invalid. Repeated hashes indicate identical bytes and do not establish duplicate observations. Checksum integrity does not establish authorship, authenticity or measurement accuracy.

Measurement review counts are kept separate from attachment integrity. A verified observation may still have a missing attachment, and an intact attachment may support an observation still awaiting review. The report does not score intervention performance or health outcomes.

### Evidence attachment metadata integrity

Every attachment registration now appends a metadata event to a separate
SQLite event table. The event captures the attachment ID, observation link,
filename, media type, byte size, SHA-256, source description, uploader,
storage key and registration timestamp. The event hash links to the previous
event for the same attachment. Database triggers reject event updates and
deletions through ordinary SQL operations.

The evidence integrity report checks both the stored file bytes and the
metadata event chain. It distinguishes missing metadata events, invalid event
chains, current-row metadata mismatches and orphan events. A file can have an
intact content checksum while its metadata record fails verification.

The event chain is stored in the same SQLite database as the attachment
metadata. It is tamper-evident against ordinary row edits, not tamper-proof
against an administrator who replaces the database or rewrites the database
and its triggers. Back up the metadata database and content-addressed object
store together, restrict write access, and consider external audit anchoring
before relying on the register for formal assurance.


## Portable monitoring audit export

Each saved monitoring plan has a ZIP export at `GET /api/v1/monitoring-plans/{plan_id}/audit-export`. The package includes the current manifest and assessment, complete append-only version history, observation reviewer decisions, review checklists, correction history, reviewed-attachment references, alert dispositions, attachment metadata, a plan-level evidence integrity report, and source files whose stored SHA-256 checksums pass at export time.

The package includes `audit/export-manifest.json` and `SHA256SUMS.txt` for integrity checking of the exported entries. Attachments with missing or mismatched stored content are listed with an omission reason and are not included as if they were intact. The export is limited to 100 MiB of source attachments per plan.

The export is a point-in-time snapshot. It does not lock the database during assembly. The hash chain is verified and its result is recorded, including a failed result. Reviewer and uploader names remain operator-entered and unauthenticated. File checksums establish byte integrity, not authenticity, authorship, measurement accuracy or intervention effectiveness. Exporting an attachment does not change its independent verification status.


## Reproducible PDF monitoring reports

The Monitoring workspace offers a PDF report for each saved plan. The report is generated from the current persisted record, its complete version history, the plan-scoped attachment integrity results and alert-review dispositions at request time.

The report includes plan and site identifiers, record version and hash, history-chain verification result, output and outcome indicator definitions, baselines, targets, dated observations, verification states, reviewer decisions, correction history, attachment integrity counts, observation coverage, alert dispositions and version hashes. Observation rows preserve their recorded units and source references. Missing baselines remain unavailable. Unverified and rejected observations are shown separately from verified observations.

The report labels target attainment as not assessed. It does not calculate a percentage toward target, infer a trend from incomparable observations, or attribute outcome changes to an intervention. It does not establish cooling, heat-exposure or health effects. The evidence integrity summary is a point-in-time operational check, not an independent audit opinion.

Download endpoint: `GET /api/v1/monitoring-plans/{plan_id}/report.pdf`. The response is a PDF attachment and uses `Cache-Control: no-store`. Report generation requires the ReportLab dependency, included in the `api` and `dev` optional dependency groups. Reviewer and uploader names are operator-entered and not authenticated by the current API.

### Independent audit ZIP verification

A portable audit ZIP can be checked offline with:

`heatadapt-verify-monitoring-export monitoring-audit-plan-id.zip`

The verifier checks ZIP path safety, duplicate entries, package size limits,
required files, exact SHA-256 inventory coverage, every package-entry digest,
the export manifest, attachment paths and attachment checksums. It also
recomputes the plan event hash chain from the exported versions and confirms
the final event matches the exported current record.

An optional JSON report can be written without overwriting an existing file:

`heatadapt-verify-monitoring-export monitoring-audit-plan-id.zip --output verification-report.json`

Exit code 0 means package checksums and plan history both verified. Exit code 2
means the package checksum inventory is valid but the plan history requires
review. Exit code 1 means package verification failed or the report could not
be written. A verified package is not an authenticated audit opinion; its
checksum list is included in the same ZIP and is not a digital signature.


## Increment 46: frozen report snapshots and consistency checks

The monitoring report and audit ZIP endpoints now obtain the current plan envelope and its complete version history through one SQLite read transaction. The returned snapshot includes a deterministic SHA-256 snapshot ID derived from the plan ID, current version, record hash and ordered event hashes. The capture timestamp is recorded separately.

The PDF and ZIP responses expose the same snapshot ID, record version and record hash in response headers. The PDF prints the snapshot ID and capture time. The ZIP export manifest records both values alongside the current record version and hash. This allows a recipient to confirm whether separately downloaded report artefacts describe the same plan revision.

Use `GET /api/v1/monitoring-plans/{plan_id}/report-consistency` to retrieve the snapshot identity, observation counts by verification state, attachment checksums, attachment content and metadata integrity states, and orphan attachment references. The endpoint reports discrepancies rather than silently changing records.

The plan and version history share one SQLite snapshot. Evidence attachment metadata and content live in a separate store and are checked independently. Their inventory is therefore a separate point-in-time read, not a cross-database atomic transaction. A concurrent attachment upload or metadata change can occur while a report is assembled. Re-run the consistency endpoint and compare snapshot IDs when a fresh evidence inventory is required.

There is no standalone CSV monitoring report export in this release, so CSV-to-PDF/ZIP parity is not claimed. Package checksums and snapshot IDs are not digital signatures and do not authenticate the report creator, reviewers or source measurements. A matching snapshot ID proves matching plan-version identity, not scientific validity or intervention effectiveness.


## Increment 47: independent report and export verification

The audit ZIP verifier now recomputes the snapshot ID from the exported plan ID, record version, record hash and ordered history event hashes. It rejects a missing or inconsistent snapshot ID even when an editor rebuilds the ZIP checksum inventory after changing the export manifest.

The verifier also recomputes verified and rejected observation counts from the exported current manifest and compares them with the stored assessment summary. A mismatch raises a verification error instead of allowing a package to be reported as verified.

PDF files now carry the snapshot ID, plan ID, record version and record hash in standard PDF document metadata. The same snapshot identity is visible in the PDF metadata table and the ZIP export manifest. The API consistency endpoint compares assessment summary counts with the frozen observation inventory and reports any discrepancy.

The verifier establishes internal consistency of the package and its included hash inventory. It does not prove who created the package, authenticate reviewer identities, validate source authenticity or establish scientific correctness.

## Increment 48: concurrent revision isolation

The frozen monitoring snapshot now includes the latest alert-review disposition for each alert, read in the same SQLite transaction as the current plan record and complete version history. PDF and ZIP generation use these captured dispositions rather than querying alert reviews again during rendering.

This closes a consistency gap where a reviewer could change an alert disposition after a report snapshot was captured but before the PDF or ZIP was assembled. The consistency endpoint exposes the snapshot-bound alert-review list and its count.

Concurrency tests revise a plan while PDF or ZIP generation is in progress. Each generated artefact must retain the original snapshot ID, record version and record hash, while a subsequent read sees the newer plan version. A separate store test confirms later alert-review dispositions do not alter an earlier snapshot.

The plan, history and alert-review records are captured together from the monitoring SQLite database. Attachment metadata and file content remain in a separate evidence store and are not covered by the same database transaction. The generated report is internally consistent with its captured plan snapshot; it is not guaranteed to represent the latest plan revision by the time a user receives the file. Compare snapshot IDs and versions when a latest-state report is required.


The snapshot identity also incorporates the ordered latest alert-review dispositions captured in the same SQLite read transaction. The audit ZIP verifier recomputes this expanded identity from the reviewer-decision inventory. Changing an alert disposition therefore produces a different snapshot ID, even when the monitoring plan version and its event hash chain remain unchanged.

## Increment 49: frozen evidence inventory and combined report identity

PDF and ZIP generation now capture the selected plan's attachment metadata and metadata-event history in one read transaction against the evidence database. Each referenced file is read once, bounded to the 10 MiB attachment limit, and hashed from the captured bytes. ZIP exports use those captured bytes directly. They do not reopen the source files during archive assembly.

Three identifiers distinguish the report components:

- Plan snapshot ID: the plan record, version history and alert-review dispositions.
- Evidence snapshot ID: the captured attachment metadata, metadata-event integrity state, observation links, declared checksums and captured-byte digests.
- Combined report snapshot ID: a deterministic digest binding the plan snapshot ID to the evidence snapshot ID.

PDF metadata and response headers expose all three identifiers. ZIP export manifests include the same identifiers. The ZIP verifier independently recomputes the evidence and combined identities from the attachment manifest. Rebuilding the package checksum list does not hide a changed evidence inventory.

The consistency endpoint captures the same two components and returns the combined report snapshot ID. A later upload or file change produces a different evidence snapshot identity while leaving the plan snapshot ID unchanged.

The plan database and evidence database still use separate transactions. The filesystem does not provide a lock during file capture. The report uses the exact bytes captured and hashed during its evidence snapshot. This is not a globally atomic transaction across the plan database, evidence database and filesystem. A checksum does not prove authenticity, authorship or measurement truth.

Evidence snapshot capture is bounded to 100 MiB of aggregate attachment bytes per report. Each attachment remains limited to 10 MiB. Objects beyond the aggregate capture limit are listed with `capture_limit_exceeded` and omitted from the archive. This prevents report generation from loading an unbounded evidence collection into memory.

The evidence snapshot identity also includes each attachment's metadata-event count and ordered event hashes. The ZIP attachment manifest preserves these values alongside the metadata-chain verification result.


## Concurrent attachment registration

Evidence registration reads the monitoring plan version and record hash before
writing an attachment. It rechecks both while holding an immediate write
transaction in the evidence database, then checks the plan again before
committing the attachment metadata and its registration event. If either
recheck detects a plan revision or a missing observation, the evidence
transaction rolls back and the API returns a conflict requiring the operator
to reload and retry.

The attachment object is written to content-addressed storage before the
metadata transaction. A failed concurrent registration can therefore leave
an unreferenced object for later storage cleanup; it does not create a visible
attachment record. The monitoring database and evidence database are separate
SQLite databases, so these checks reduce and detect ordinary races but do not
provide a cross-database atomic transaction. A plan update immediately after
the final recheck is still possible. Report snapshot IDs continue to identify
the exact plan and evidence inventories captured for each report.


## Increment 50: client-bound attachment version precondition

The attachment form now submits the monitoring plan version displayed when the form was loaded. The API requires this `expected_version` field and returns HTTP 409 when the current plan version differs. This prevents a stale browser view from attaching source material to a newer revision merely because the same observation date and indicator ID still exist.

The registration service retains its server-side fingerprint checks before and during the evidence metadata transaction. A conflict leaves no visible attachment metadata or registration event. The content-addressed object is written before the metadata transaction, so a failed upload race can leave an unreferenced object for later cleanup. The separate monitoring and evidence databases still do not share one atomic transaction.


## Increment 51: evidence storage recovery and cleanup

The evidence store now has a conservative cleanup utility for content-addressed objects left behind when an upload writes a file but its metadata transaction later rolls back, plus stale temporary upload files left by interrupted writes. The utility inventories only unreferenced objects under the managed `objects` directory and temporary files matching the exact internal upload pattern (`.<sha256>.<random-hex>.tmp`). Other hidden or temporary-looking files are left untouched. It never removes an object referenced by an attachment metadata row.

Run `heatadapt-cleanup-monitoring-evidence` for a dry-run inventory. The default minimum age is 24 hours, and the utility refuses a lower threshold. Review the candidate paths and byte counts, then add `--apply` to delete them. The evidence database is held under an immediate write transaction during inventory and deletion so concurrent metadata registration cannot commit against an object being removed. The age threshold protects ordinary uploads that have written an object but have not yet registered metadata.

The operation does not remove empty directories, alter attachment metadata or event history, repair missing objects, or certify backups. The monitoring database and object filesystem remain separate systems. Back up both the evidence SQLite database and object store before cleanup. The command defaults to dry-run because deletion is irreversible.


## Increment 52: evidence-store backup and verification

Use `heatadapt-cleanup-monitoring-evidence --backup-to /secure/backups/evidence-YYYYMMDD` to create a new backup directory. The command uses SQLite's online backup API for the evidence metadata database and copies the content-addressed object store while holding the evidence database write lock. It writes `BACKUP-MANIFEST.json` with each file's relative path, byte size and SHA-256 checksum. The destination must not already exist and must be outside the live evidence store.

Verify a backup before any recovery operation with `heatadapt-cleanup-monitoring-evidence --verify-backup /secure/backups/evidence-YYYYMMDD`. Verification checks the manifest structure, missing and unexpected files, byte sizes, SHA-256 checksums and SQLite `PRAGMA integrity_check`. A verified status confirms these checks only. It does not prove a full restore, authenticity, off-site durability or consistency with the separate monitoring-plan database. A controlled restore drill is still required. Keep backups access-controlled because source attachments may contain sensitive operational records.


## Increment 53: isolated evidence restore validation

A verified evidence backup can now be restored into a new staging directory with `heatadapt-cleanup-monitoring-evidence --restore-to /secure/restore-test/evidence --from-backup /secure/backups/evidence-YYYYMMDD`. The restore refuses an existing destination and refuses a backup that fails its manifest, checksum, file-size or SQLite integrity checks. It copies into a temporary sibling directory, verifies the staged copy, opens the restored database read-only, checks the expected attachment table and validates every database storage reference against the restored object path, byte size and SHA-256. Only after all checks pass does it atomically rename the staging directory into place.

This operation never activates the restored evidence store or changes the live application configuration. The monitoring-plan database is not included and is not reconciled. A successful staged restore is a controlled storage-level recovery check, not a complete service restore drill. Do not point production services at the staging directory without a separately approved cutover, access-control review, compatibility check and coordinated restoration of the monitoring-plan database.


## Increment 54: attachment metadata history verification on restore

The staged restore now validates each attachment's append-only metadata event chain after checking database integrity and object checksums. It checks event ordering, previous-hash links, event hashes, attachment identity and agreement between the latest event metadata and the attachment row. Metadata events without a corresponding attachment record also stop restoration. A chain failure prevents the staging directory from being published. The restore report records the number of attachment chains checked. This is a local hash-chain consistency check, not a digital signature or proof of who created the records.


## Increment 55: consolidated evidence backup recovery assessment

Run `heatadapt-cleanup-monitoring-evidence --assess-backup /secure/backups/evidence-YYYYMMDD` before a staged restore. The report combines backup inventory and SQLite integrity results with per-attachment metadata-chain checks, orphan event detection and object existence, byte-size and SHA-256 checks. It returns `ready_for_staged_restore` only when all recorded attachments have intact metadata histories and matching stored objects. A hold identifies chain or object failures. This command is read-only and does not perform or activate a restore. The monitoring-plan database remains outside this backup scope.


## Increment 56: staged restore schema validation

Staged restore now opens the evidence database with named-column access and validates both required evidence tables and their required columns before reading attachment rows or event chains. Missing metadata-event tables or columns stop restoration before publication, even when the backup file inventory and SQLite integrity check pass. This avoids treating a structurally incomplete database as a valid evidence-store restore. A regression test rebuilds the backup checksum manifest after removing the event table and confirms the restore still rejects the database.


## Increment 57: attachment-to-observation reference validation

Backup recovery assessment cross-checks each attachment's plan ID, indicator ID and observation date against the separate monitoring-plan database. Missing plans, invalid manifests, missing indicators or absent observations produce a review hold. Supply the database with --monitoring-database /path/to/intervention_monitoring.sqlite3 when running --assess-backup. Staged restore performs the same check against the configured monitoring database and refuses publication when the reference cannot be confirmed. The monitoring-plan database is read-only during this check and is not included in the evidence backup or restored by this operation.


## Increment 58: monitoring-plan history verification during evidence recovery

The attachment linkage check now verifies the full append-only monitoring event chain for every referenced plan. It checks sequential versions, previous-hash links, recomputed event hashes, and agreement between the final event and the current record version, hash, manifest and assessment. Missing event tables or records, broken chains, and event rows without a corresponding monitoring record produce a review hold. Evidence backup assessment and staged restore both use this verification. The monitoring-plan database is read-only and remains separate from the evidence backup. This check does not restore the monitoring-plan database or prove external authenticity.


## Increment 59: unified cross-store recovery report

The recovery assessment now reads the referenced monitoring-plan records and event history inside one read-only SQLite transaction. It computes a deterministic SHA-256 fingerprint over the checked plan records, ordered events and orphan-event references. The report includes the number of plans and events checked, the monitoring snapshot fingerprint, evidence object and metadata-chain counts, cross-store linkage status and an overall recovery summary. Staged restore accepts an explicit monitoring database path and returns the same cross-store summary. The fingerprint identifies the exact checked record/event content; it is not a signature or proof of authenticity. The evidence backup still contains only the evidence store, so operators must preserve and back up the monitoring-plan database separately.


Recovery timing limitation: the evidence backup and monitoring-plan snapshot are captured separately. They are not one atomic cross-database transaction. Concurrent writes between captures can produce timing differences. For a controlled recovery assessment, pause writes to both stores, create the evidence backup, then run the cross-store assessment against the corresponding monitoring database. Repeat the assessment if either store changes.


### Coordinated monitoring recovery package

Pause writes to both the monitoring-plan database and evidence store before creating a coordinated package:

\`\`\`bash
heatadapt-backup-monitoring --backup-to /secure/backups/monitoring-YYYYMMDD --writes-paused
heatadapt-backup-monitoring --verify /secure/backups/monitoring-YYYYMMDD
\`\`\`

The package contains a SQLite online backup of monitoring plans and history, plus the evidence database and content-addressed objects. Verification checks the outer package inventory, evidence backup checksums and SQLite integrity, and monitoring database schema and SQLite integrity. The write-pause flag is an operator attestation. The stores are copied sequentially and do not share a global transaction. Keep writes paused throughout creation, verify the package, and complete an isolated restore drill before relying on recovery.


To restore both stores into one isolated directory, keep application writes paused and run:

\`\`\`bash
heatadapt-backup-monitoring \
  --restore-to /secure/restore-tests/monitoring-YYYYMMDD \
  --from-backup /secure/backups/monitoring-YYYYMMDD \
  --writes-paused
\`\`\`

The restore verifies the coordinated package first, stages the monitoring database, then restores the evidence database and objects. Attachment-to-observation links and the event histories of referenced plans are checked against the staged monitoring database before the combined directory is published. The restored stores are not activated. This is a staged validation, not a production cutover or full application recovery test.


#### Full monitoring-history verification

Coordinated backup creation, package verification and staged restore inspect every monitoring plan and every event. The verifier checks sequential versions, initial and subsequent event actions, previous-hash links, recalculated event hashes, and agreement between each current record and its latest event. It rejects orphan events and records with missing histories.

Alert-review rows are checked for valid dispositions, required review metadata, an existing plan and an indicator present in the current plan manifest. Plans without evidence attachments are still included. The verifier reports plan, event and alert-review counts plus specific failure categories. These checks establish database consistency, not reviewer identity or the truth of source evidence.


## Recovery validation of imports and alert reviews

The coordinated monitoring recovery verifier checks the full append-only monitoring event chain for every plan, including plans without evidence attachments. It also validates the separate alert-review history and staged CSV import-batch register.

Alert reviews are checked for stable alert-to-plan and alert-to-indicator identity, valid disposition values, reviewer notes and timestamps, and references to an existing plan and indicator. Historical dispositions are retained; a later disposition does not erase earlier entries.

Each CSV import batch is checked for an existing plan, a valid preview object, matching preview and batch SHA-256 values, the expected preview record type, and consistent pending or committed metadata. Committed batches require a commit timestamp, reviewer-entered name and approval note. Pending batches must not contain commit metadata. Pending previews expire after 30 days; expired previews remain in the audit register but cannot be committed.

These checks detect structural inconsistencies and broken references. They do not prove that a reviewer was authenticated, that an imported CSV was truthful, or that a measurement was independently verified. The original CSV bytes are not stored in the import-batch table, so the recorded checksum is checked for format and agreement with the saved preview, not against the original file.


## Increment 64: plan-scoped import batch audit export

The monitoring audit ZIP now includes `audit/import-batches.json`, containing only CSV import batches linked to the exported plan. Each entry preserves its batch ID, CSV checksum, saved preview, pending, expired or committed state, creation and expiry times, and commit metadata. Import batches and latest alert-review dispositions are read in the same SQLite snapshot as the current plan record and version history. Their content is included in the plan snapshot ID.

The offline export verifier checks import-batch IDs are unique, plan references match the package, preview record type and plan ID are correct, and preview checksum matches the batch checksum. It checks pending batches have no commit metadata and committed batches have a reviewer-entered name, approval note and valid timestamp. It also validates alert-review plan and indicator references, allowed dispositions and timestamps. A checksum-correct archive with altered import-batch or alert-review content fails snapshot verification.

The original CSV bytes are not retained in the import-batch table or audit ZIP. The verifier checks the recorded checksum's format and agreement with the stored preview. It does not recompute the checksum against the original CSV. Package verification does not authenticate the export creator or reviewer identities.


## Increment 65: committed CSV import reconciliation

A CSV import commit now writes a commit receipt into the saved batch preview in the same SQLite transaction as the monitoring-plan history event and batch status change. The receipt records the resulting plan version, event hash, selected CSV row numbers and imported observation count. A failed transaction does not leave a committed batch receipt detached from its plan update.

The audit export verifier checks each committed batch receipt against the corresponding immutable plan-history event. It requires the event version to follow the preview version, the event hash and timestamp to match the receipt and batch commit time, and every selected row to appear exactly once in the event manifest as a `recorded_unverified` observation with the expected batch ID, CSV checksum, source reference and value. Unselected preview rows are not treated as imported. The verifier rejects a committed batch when selected rows do not reconcile with the recorded plan version.

The receipt proves linkage between the saved preview, selected rows and recorded plan revision. It does not prove the original CSV source file is authentic or that imported measurements are accurate. Original CSV bytes are not retained, so the source checksum is not recomputed.


## Increment 66: staged CSV import expiry

New CSV import previews receive a 30-day expiry timestamp. The preview response and batch detail endpoint expose `expires_at`. A pending batch is reported as `expired` after its deadline and cannot be committed. The commit transaction independently checks the deadline under the SQLite write lock, so a stale API read cannot bypass expiry. Users must upload and review a fresh preview against the current plan version.

Expiry does not delete the original preview or its audit metadata. The database retains the batch in its pending state with its expiry timestamp, while API reads and frozen audit exports report the effective expired state. Export verification anchors that state to the frozen snapshot timestamp. Coordinated recovery checks lifecycle timestamps and rejects a batch committed at or after expiry.

Existing databases receive an `expires_at` migration based on each batch's original creation time. Expiry is a review-control boundary, not a data-retention or deletion policy. The current implementation does not automatically purge expired batches.


## Increment 67: reviewed cancellation of staged CSV imports

Pending CSV previews now support explicit cancellation through `POST /api/v1/monitoring-imports/{batch_id}/cancel`. The request requires a reviewer-entered name and a non-empty reason. The batch retains its original preview, checksum, creation and expiry timestamps, plus cancellation time, reviewer and reason. Cancellation is serialized in a SQLite write transaction.

A cancelled preview cannot be committed or cancelled again. Committed and expired previews cannot be cancelled. Cancellation does not create a monitoring-plan revision and does not alter observations. The audit export captures cancellation metadata in its frozen snapshot. The export verifier and coordinated recovery verifier check cancellation fields and timestamp ordering. Reviewer names are operator-entered and are not authenticated identities.

Cancellation is an audit lifecycle state, not deletion. Cancelled previews remain available for inspection and recovery verification.


## Increment 68: stale preview supersession

A pending CSV preview is now reported as `superseded` when its saved plan version differs from the current monitoring plan version. Expiry and explicit cancellation take precedence over supersession. The commit endpoint returns HTTP 409 with a fresh-preview instruction. The original preview and checksum remain available for audit.

The frozen monitoring snapshot records the derived superseded state. Portable export verification checks the state against the plan version captured in the same snapshot. Coordinated recovery reports the number of pending batches superseded by later plan revisions. Supersession does not alter the plan, observations or batch preview.


## Increment 69: persisted CSV preview integrity gate

The import commit transaction now validates the full saved preview inventory before applying any selected row. It checks batch and preview provenance, plan identity and version, the SHA-256 format, row inventory presence, unique positive CSV row numbers, row status and rejection reasons, finite numeric values, ISO observation dates, required source and method fields, and agreement between row totals and preview summary counts. The preview status must also agree with whether valid rows exist.

A selected row is accepted only when the complete persisted preview passes these checks and the row is marked valid. A malformed or altered preview is rejected before the plan revision or import receipt is written. This protects the commit boundary against inconsistent saved preview metadata; it does not independently re-read or authenticate the original CSV because the source bytes are not retained.

### Recovery verification of CSV import previews

Coordinated monitoring recovery validates the complete persisted CSV preview before accepting an import batch. It checks unique source row numbers, row status values, rejection reasons, valid and rejected row totals, total row count, and consistency between the preview status and the rows it contains. Committed batches must also reconcile every selected row to exactly one recorded-unverified observation in the committed plan-history event, using the saved date, value, source reference, verification method, reviewer and approval note.

A valid package checksum alone does not establish that the preview is internally consistent. The original CSV bytes are not retained, so recovery still cannot independently recreate the source file or prove source authenticity. These checks establish consistency among the stored preview, commit receipt and recorded plan history.

Recovery also inspects the latest saved observation review state. An observation still marked recorded-unverified must not carry reviewer decisions, reviewed attachments or correction history. Verified and rejected observations must retain reviewer, review timestamp and notes. Correction entries must contain their required attribution and reason, remain chronologically ordered and form a continuous value/source/method chain. The latest correction must agree with the current observation. These checks detect inconsistent audit metadata; they do not authenticate reviewers or establish measurement truth.
Recovery validates reviewed attachment references recorded on observations. Each reference must contain a unique attachment ID, filename, media type, 64-character lowercase SHA-256 and checksum-verification timestamp, and must remain linked to the same plan, indicator and observation date. This validates the saved reference metadata only. The coordinated evidence-store recovery separately verifies registered attachment objects and their metadata event chains. A checksum match does not prove source authenticity or measurement accuracy.
During coordinated staged restore, every reviewed attachment reference in the monitoring records is reconciled against the restored evidence database. The attachment ID must exist and its plan, indicator, observation date, filename, media type and SHA-256 must match the registered evidence metadata. Missing objects, duplicate references or metadata mismatches block publication of the staging directory. This cross-store check complements byte-level object checksum and metadata event-chain validation. It does not prove the source document is authentic or that the recorded measurement is correct.
The coordinated restore now checks reviewed attachment references in every retained monitoring-history revision, not only the current manifest. A reference removed from a later revision still has to resolve to the matching registered attachment in the restored evidence store. This prevents historical reviewer decisions from becoming unverifiable when their attachment object or metadata is missing. The check confirms cross-store consistency, not document authenticity or reviewer identity.
Recovery also validates reviewer decisions across every retained monitoring revision. Verified and rejected observations require a named reviewer, decision notes and timezone-aware review timestamp. Changes to an existing review record must advance its timestamp. A change between verified and rejected must have a distinct review record. Timezone-naive or malformed timestamps and inconsistent decision history block recovery. Reviewer names remain user-entered identities and are not independently authenticated.
Coordinated recovery also reconciles observation corrections across every retained plan revision. Each new correction must identify the exact value, source, method, verification status and reviewed attachments present in the preceding revision. Correction entries cannot be removed or rewritten, timestamps must be timezone-aware and no later than the event that records them, and corrected values must match the observation snapshot. A corrected observation may return to recorded-unverified status while retaining the correction reviewer and checklist; this is distinguished from an untouched unverified observation. A mismatch blocks recovery.
Staged recovery also reconciles attachments embedded in correction history. When a correction records the prior reviewed attachments, each reference is checked against the restored evidence database for plan, indicator, observation date, filename, media type and SHA-256. This includes attachments no longer present in the observation's current reviewed-attachment list. Missing objects, duplicate references or metadata mismatches block publication of the staged restore. The report separates current reviewed-attachment references from references preserved by corrections.


### Independent review after a correction

Recovery verification treats a correction as a return to an unverified state, not as acceptance of the corrected measurement. A later verified or rejected decision must have a timezone-aware timestamp later than the correction, identify a reviewer different from the correction author, and include a complete evidence checklist. Reviewed attachment references from the later event are reconciled against the restored evidence store, while attachments retained by earlier reviews and correction history are checked separately. This is a recovery-integrity rule; it does not authenticate reviewer identities or establish measurement truth.


### Correction and attachment chronology checks

Recovery validation now requires each correction to follow the reviewed decision it supersedes. Repeated corrections must have strictly increasing timezone-aware timestamps. For reviewed attachment references, the recorded checksum-verification time must not be later than the review or correction that relies on the attachment. These checks establish chronology within the saved records only. They do not authenticate the person, source file, clock or measurement.


### Audit export correction and review consistency

The portable audit-export verifier now checks correction and reviewer-decision semantics across every exported plan revision, in addition to verifying event hashes and the current record snapshot. It rejects corrections that do not match the prior observation state, rewritten or removed correction history, invalid correction ordering, and post-correction approvals that reuse the correction author's identity or fail the independent-review checklist. A valid hash chain alone is not sufficient to establish a coherent review history.

Reviewer names remain operator-entered and are not authenticated. These checks establish internal consistency across retained records, not reviewer identity, source authenticity or measurement accuracy.


### PDF assessment-to-manifest consistency gate

PDF generation now compares the compiled assessment against the frozen monitoring manifest before rendering. It checks indicator identity, observation dates, values, verification statuses, source references and measurement methods. It also reconciles the assessment summary's indicator, verified and rejected counts with the saved observation inventory. A mismatch stops PDF generation with a conflict response instead of publishing inconsistent totals or review labels.

This is a record-consistency check. It does not independently verify source evidence or measurement accuracy.


### Audit export assessment-to-manifest consistency gate

The portable ZIP verifier now reconciles the exported compiled assessment against the exact current observation manifest. It checks indicator identity and type, observation dates, values, verification statuses, source references and measurement methods. It also checks indicator totals and verified/rejected observation counts in the assessment summary. A package with rebuilt ZIP checksums but inconsistent assessment content is rejected.

The check confirms consistency between two saved representations. It does not independently verify source evidence or measurement accuracy.


### Historical reviewed-attachment reconciliation in audit exports

The portable audit-export verifier now traverses every retained plan-history snapshot. Each reviewed attachment and each correction's prior reviewed attachment must resolve to one unique entry in the exported evidence manifest. The verifier matches plan, indicator, observation date, filename, media type and SHA-256, and requires the referenced object and metadata history to be intact and included in the archive. Missing or mismatched reviewed evidence causes verification to fail rather than silently accepting an incomplete review trail.

This proves consistency of exported references and captured bytes. It does not authenticate the source document or prove the underlying measurement.


### PDF evidence coverage and review-count consistency

PDF generation now reconciles evidence coverage totals against the frozen monitoring observation inventory. Total observations and verified, rejected and awaiting-review counts must match the saved review statuses. Observations with and without attachments must sum to the full observation count. Attachment integrity categories must sum to the captured attachment total, and metadata issue counts must be within that total. Inconsistent report inputs are rejected before PDF rendering.

Coverage indicates whether an observation has an attachment. It does not establish that the attachment is relevant, authentic or sufficient to verify the measurement.


### PDF historical reviewer and correction validation

PDF generation now runs the same semantic reviewer-decision and correction-history checks used by coordinated recovery verification. It checks sequential history revisions, reviewer attribution, timezone-aware review timestamps, decision transitions, correction chronology and independent review after correction. A hash-valid history with inconsistent reviewer or correction semantics is rejected before report rendering.

The PDF therefore does not present an internally inconsistent decision trail as a valid report. This check does not authenticate reviewer identities.


### PDF attachment snapshot inventory

The PDF now includes a captured attachment inventory with observation linkage, original filename, media type, byte size, SHA-256 and integrity state. Before rendering, every reviewed attachment reference and every correction's prior attachment reference across retained history must match the same frozen evidence snapshot. The match includes plan, indicator, observation date, filename, media type and checksum. Referenced files must have intact captured bytes and intact metadata history.

Unreviewed attachments are still listed with their own integrity state. A listed attachment is not automatically treated as reviewed evidence. The report snapshot remains a separately captured evidence snapshot because the monitoring and evidence stores do not share one atomic database transaction.


### PDF and ZIP attachment snapshot parity

PDF and ZIP exports now use the same evidence snapshot identity and combined report snapshot ID. PDF generation recomputes the evidence digest from the full captured attachment identity rows, in their canonical capture order, and verifies the digest against the plan snapshot. The PDF inventory exposes attachment ID, observation, filename, media type, byte size, checksum, file integrity and metadata integrity. The ZIP verifier independently checks the same evidence inventory digest and archived bytes.

A regression test now uploads a source attachment before generating both formats, then checks matching snapshot identifiers and the ZIP's attachment manifest and archived object. This validates shared snapshot identity and archive inclusion, not source authenticity or measurement accuracy.


### Post-capture attachment deletion and replacement

PDF and ZIP report generation use the bytes captured during evidence snapshot creation. They do not reopen the live content-addressed object after the snapshot has been captured. A later deletion or replacement of the stored object therefore does not silently substitute different bytes into the same report. The captured checksum and snapshot identifiers continue to describe the bytes read at capture time. A later report request performs a new capture and will flag a missing or changed object.

Regression coverage simulates both deletion and replacement after capture for PDF and ZIP generation. The ZIP test checks the archived bytes against the original captured content. The PDF test checks its inventory retains the original captured checksum and integrity state. This does not make the two underlying databases part of one atomic transaction.



### Independent audit integrity-report reconciliation

The offline ZIP verifier now checks the exported integrity report against the exact frozen attachment manifest and current observation inventory. It recomputes attachment totals by integrity state, metadata-chain state, orphan status and export inclusion. It also recomputes observation coverage and review-state counts from the exported plan manifest. The report's plan, evidence and combined snapshot identifiers must match the export manifest, and its attachment detail rows must match the attachment manifest exactly.

This is independent of the ZIP checksum inventory. Rebuilding package checksums after changing a summary does not make inconsistent report totals valid. The checks establish consistency between exported representations; they do not authenticate the export creator or establish source-document authenticity or measurement accuracy.



### Independent PDF evidence-inventory validation

PDF generation now validates each captured attachment's integrity state, metadata-chain state, metadata event count and SHA-256 event hashes, observation-reference flag, duplicate-checksum flag and captured-content checksum. An attachment labelled intact must have captured bytes whose digest matches the registered checksum. The report's evidence and combined snapshot identifiers must also match the identifiers on the frozen plan record.

Malformed or internally inconsistent attachment metadata blocks PDF generation. These checks validate the captured inventory and its internal consistency. They do not authenticate uploaders, establish source-document authorship or prove measurement accuracy.



### Frozen-time PDF reproducibility

PDF report generation now validates the plan snapshot, evidence snapshot, combined report snapshot and record hashes as 64-character lowercase SHA-256 values. The plan snapshot capture timestamp must be a valid timezone-aware ISO timestamp. The displayed report-generation time is anchored to that captured timestamp, rather than the time of each download request.

Repeated generation from an unchanged plan snapshot therefore retains the same displayed report time and snapshot metadata. PDF container metadata and byte-for-byte output are not claimed to be identical across separate rendering runs. The snapshot identifiers and captured source inventory provide the reproducibility reference.



### PDF record-to-history content verification

Before rendering, the PDF builder compares the frozen record's manifest and assessment with the latest retained history event. It independently serializes those values using the monitoring store's canonical JSON representation, recomputes the event hash and compares the result with the frozen record hash. A mismatch blocks report generation, even when the supplied manifest and assessment are internally consistent with each other.

This binds displayed PDF content to the retained event-chain record. It does not create a digital signature or externally anchor the hash chain.


### Full historical PDF event-chain verification

PDF generation now independently recomputes the event hash for every retained plan revision, in version order. It checks sequential versions, expected create/update actions, previous-hash continuity and each event's canonical manifest and assessment payload. The final event must match the frozen record version, hash, manifest and assessment. PDF generation is refused when the snapshot's history verification flag is false.

This protects historical revisions as well as the latest record. Hash-chain verification detects internal alteration but does not provide external anchoring, signer identity or proof of source authenticity.


### PDF alert-review and CSV-import receipt verification

PDF generation validates the frozen alert-review inventory against the plan and indicator IDs. Review IDs and alert IDs must be unique, dispositions must be supported, reviewer and notes must be present, and review timestamps must include a timezone.

The PDF builder also validates each retained CSV import batch. It checks batch provenance, preview identity, status and commit receipt. For committed imports, each selected source row must map to exactly one recorded_unverified observation in the exact committed history revision, including date, value, source reference, measurement method and reviewer note. Non-committed batches must not carry commit receipts.

These checks bind displayed audit details to the captured monitoring snapshot. The original CSV bytes are not retained, so the saved preview checksum cannot independently prove the original file's authenticity.


### PDF, ZIP and plan-snapshot identity reconciliation

PDF generation now independently recomputes the plan snapshot digest from the same frozen inputs used by the monitoring store: plan ID, record version and hash, ordered history hashes, latest alert-review records and import-batch inventory. A changed review or batch record therefore invalidates the PDF snapshot identity. The PDF also includes a CSV import batch inventory with status, checksum, creation time and commit receipt summary. The ZIP export and PDF response expose the same plan, evidence and report snapshot identifiers and record version/hash.

The PDF snapshot digest binds the captured audit metadata. The ZIP verifier remains the portable package verification route for archived file contents and checksums. Neither format provides an external digital signature.


PDF snapshot validation also recomputes the monitoring-store plan digest over the exact ordered event hashes, alert-review rows and import-batch records. Import batch validation checks preview row-number uniqueness, lifecycle timestamps, commit version/hash, reviewer receipt metadata and exact event time. The PDF now presents the frozen import batch inventory alongside alert-review dispositions and plan history. PDF and ZIP exports continue to share the same plan/evidence/report snapshot identifiers and record version/hash.


### Independent ZIP audit timestamp and identity checks

The offline audit-package verifier now requires timezone-aware plan and evidence snapshot timestamps and timezone-aware alert-review timestamps. It rejects duplicate or invalid review IDs, malformed record hashes and an integrity-report capture time that differs from the frozen evidence snapshot. These checks run independently of ZIP checksum verification, so rebuilding the package checksum inventory does not bypass semantic validation.


### Recovery snapshot identity reconciliation

Coordinated backup creation records a per-plan monitoring snapshot inventory using the same canonical payload as the live monitoring snapshot: plan ID, current version and record hash, ordered event hashes, latest alert-review rows and import-batch records. The inventory also records the snapshot capture time used to classify pending imports as expired or superseded.

Coordinated backup verification and staged restore independently reconstruct every plan snapshot from the restored monitoring database and compare the complete inventory. A changed alert review, import batch, preview, history event or current record therefore blocks recovery readiness even when the outer file checksum inventory has been rebuilt. This is a consistency check between the backup manifest and database, not a digital signature or proof of backup authenticity.

Staged restoration repeats the snapshot comparison against the copied monitoring database before publishing the restore directory. The staged result reports the number of plan snapshots checked. A mismatch prevents publication, even after the source package passed its initial verification.


### Consolidated recovery verification report

`heatadapt-backup-monitoring --verify` returns a machine-readable `recovery_report` alongside the detailed component assessments. The report provides an overall `verified` or `hold` decision, a pass/hold count, individual checks for the package inventory, evidence store, monitoring SQLite integrity and schema, event/reviewer/import history, and per-plan snapshot identity. Failure details retain missing, unexpected and checksum-mismatched files plus evidence, history and snapshot errors.

A verified backup is eligible for a separate staged-restore drill. It is not proof of production recoverability. Staged restore produces its own consolidated report, adds cross-store observation and reviewed-attachment checks, and refuses publication if any check is held. Service startup, application/API integration, permissions and production cutover are not performed.


## Observation workspace response and audit-package checks

The browser observation workspace validates the monitoring-plan list before using it. It rejects duplicate plan and indicator IDs, invalid plan versions, missing site/indicator metadata, malformed calendar dates, non-finite observation values, missing source/method text and unsupported verification states. Duplicate observation dates within an indicator are rejected rather than silently rendered as separate measurements. These checks validate response structure and internal consistency; they do not authenticate the source or measurement.

Before offering an audit package as a ZIP download, the browser checks that the response is non-empty and begins with a recognised ZIP local-file, empty-archive or spanning signature. This is a format sanity check only. The package's manifest and integrity report still require the documented independent verifier; a ZIP signature does not establish archive integrity or evidence authenticity.


### Browser validation of review history metadata

The observation workspace now validates the nested review record before displaying it. Verified and rejected observations must include the reviewer fields required by the monitoring service. Timezone-aware timestamps, exact evidence-checklist keys, reviewed attachment references, SHA-256 digests, unique attachment IDs and correction-history fields are checked. Correction history is bounded to the service limit and its prior verification status must be recognised.

These browser checks reject malformed response structures. They do not independently verify the server's event hash chain, authenticate reviewer identities, or prove source authenticity or measurement accuracy. The server-side monitoring and audit-package verifiers remain authoritative for persisted history integrity.


### Correction-history continuity checks

The observation workspace now reconciles correction entries as an ordered chain. Each correction after the first must name the preceding corrected value, source reference and measurement method as its previous state. Later corrections must record the prior state as unverified. The latest correction must match the observation's current value, source, method and unverified status. Correction timestamps must increase, and the current review timestamp must not precede the latest correction.

These checks detect inconsistent snapshots and broken links between correction entries. They do not recompute server-side canonical hashes or prove who entered the correction. The API's persisted audit history remains the source for cryptographic integrity verification.

### Refresh consistency in observation review

Monitoring-plan records, the global evidence-integrity report and each observation's attachment list now use request sequencing. Only the most recent request for a given view is allowed to update its data or error state. A slower response from an earlier refresh cannot replace newer records or clear a newer error.

The observation attachment panel also has a manual list refresh control. This reloads the attachment register for the selected observation without changing the monitoring plan version. Upload and review actions continue to refresh the relevant records after the API confirms the operation.

These controls address browser request ordering and recovery from transient service failures. They do not provide database-level locking, authenticated user identity or proof of source authenticity.

### Actionable evidence-integrity findings

The observation review workspace now exposes the attachment-level rows behind the global integrity counts. Reviewers can inspect the attachment ID, plan, indicator, observation date, filename, content-integrity state, metadata-chain state, observation-link status and repeated-checksum flag. A separate expandable list identifies observations with no registered attachment.

Before displaying these details, the browser validates required identifiers, calendar dates, file metadata, checksum formats, allowed integrity states and unique IDs. It also reconciles metadata-chain failure counts and orphan-attachment counts against the returned attachment rows. Missing-attachment references must be unique and reconcile with the reported coverage total.

The lists are diagnostic aids for triage. An attachment without a linked observation is an orphan reference, not proof of misconduct. Repeated checksums mean identical file bytes, not necessarily duplicate evidence. The report remains a point-in-time screening result with status `review_required`.

For cross-origin deployments, the API exposes the `X-Content-SHA256` and `X-Evidence-Status` response headers through CORS. Browser clients need this explicit exposure to read the checksum and evidence state before accepting a downloaded file. The checksum comparison remains a byte-integrity check, not source authentication.


### Evidence-integrity summary-to-detail reconciliation

The browser now recomputes the four mutually exclusive content-integrity totals from attachment detail rows and checks them against the report summary. It also recomputes repeated-checksum counts using the backend rule of counting each occurrence after the first, and verifies every row's duplicate-checksum flag against the checksum frequencies. Metadata-chain issue counts and orphan-attachment counts continue to be reconciled against the same rows. These checks detect disagreement between a report summary and its detail inventory. They do not independently verify server-side storage or evidence authenticity. Runtime validation remains deferred.

The browser also requires the report capture timestamp to include an explicit UTC marker or numeric timezone offset. This matches the API's timezone-aware UTC timestamp and avoids treating a timezone-less date-time as an unambiguous capture time.


### Recovery inventory for unreferenced evidence objects

The evidence-backup recovery assessment now inventories files under the content-addressed object store that have no matching attachment metadata row. The report lists each unreferenced relative storage path and its total byte size, and carries the count into the recovery summary. The staged-restore result repeats the same inventory after copying and verifying the staged directory. These files are not treated as required attachment objects, so their presence does not by itself block a staged restore. Review them before cleanup. The cleanup command remains dry-run by default and only considers eligible unreferenced hash paths or stale temporary uploads after the configured minimum age.

This inventory helps distinguish recoverable attachment content from leftover files created by interrupted or concurrent storage operations. A clean attachment inventory does not establish application-level recovery or production durability.


### Strict evidence-backup manifest validation

Backup verification now validates the manifest creation timestamp as timezone-aware, checks the declared file count against the manifest entries, and restricts entries to the evidence SQLite database and canonical content-addressed object paths. The manifest must explicitly include the evidence database. Unexpected files, missing objects, unsafe paths, symbolic links, checksum mismatches and SQLite integrity failures keep the backup on hold. These checks validate the backup inventory and structure; they do not authenticate the manifest or establish off-site durability.


### Coordinated recovery package compatibility gates

The coordinated backup verifier now checks its own manifest before trusting the package inventory. The capture timestamp must include a timezone, the declared file count must match the entries, and snapshot records must have unique plan IDs, positive integer versions and valid SHA-256 identifiers. Inventory paths are restricted to the monitoring database, the evidence-store manifest, the evidence database and canonical content-addressed evidence objects. All three required database/manifest entries must be declared. The monitoring schema gate explicitly requires the import-batch table as well as records, events and alert reviews. A package with a missing table, unsafe path, missing required file or malformed capture metadata is held even if its SQLite file checksum is rebuilt. These checks establish structural compatibility with the current recovery workflow, not forward or backward compatibility across arbitrary application releases.


### Post-copy restore inventory reconciliation

After both stores are copied into the isolated restore directory, the recovery routine now rebuilds the staged file inventory and compares every relative path, byte size and SHA-256 digest with the verified coordinated backup manifest. The destination is published only after this post-copy inventory matches and the existing SQLite, history, snapshot, evidence-object and cross-store reference checks pass. A mismatch aborts the restore and removes the temporary staging directory. This narrows the verification-to-copy gap; the operator must still keep application writes paused and protect the backup directory from concurrent modification.


### Legacy monitoring import-batch schema migration

The SQLite monitoring-store initializer retains its additive migration path for older import-batch tables. A regression test now starts from a legacy table definition, migrates the existing row, checks expiry backfill from its original timezone-aware creation timestamp, confirms the newer commit/cancellation fields exist, and invokes initialization twice to cover repeat startup. This test is authored but has not been executed. The migration does not claim to upgrade arbitrary unknown schemas; recovery verification continues to hold packages missing required columns.


### Coordinated verification: schema columns and missing evidence stores

The coordinated verifier now checks the required columns in all four monitoring tables before declaring the monitoring schema valid. A table-name-only match is insufficient. When required columns are absent, the report records the missing table or column and holds history verification. Missing, unreadable or invalid evidence-store backups are also converted into an explicit evidence verification hold, while the outer inventory records missing package files. This gives operators a structured recovery report for incomplete packages instead of an unhandled evidence-verification exception. These checks do not establish authenticity of the backup manifest or prove a successful production restore.


### Unreadable coordinated database handling

Coordinated verification now treats SQLite open/read failures as a structured hold. The monitoring-store report marks the database unreadable and records the schema failure; history verification remains held. Evidence-store verification exceptions from missing, unreadable or malformed backup contents are likewise reported as an evidence-store hold, while the outer inventory continues to report missing or changed files. Operators receive a consolidated report instead of an uncaught SQLite or filesystem exception. This is a reporting safeguard, not a repair operation: damaged backups are not modified.


### Coordinated backup publication gate

A coordinated backup is now verified before its staging directory is renamed to the requested destination. The evidence-store backup receives its own immediate manifest, object-inventory, checksum and SQLite integrity verification. After the monitoring database snapshot and coordinated manifest are written, the complete package passes the coordinated verifier, including cross-store references and snapshot identity, before publication. If either verification holds or raises an error, the temporary package is removed and the requested destination is not published. The destination guard also rejects a pre-existing symbolic link. The caller must still pause writes across both stores; this attestation is not independently enforced, and verification does not provide off-site durability or manifest authenticity.


### Coordinated cross-store attachment verification

The coordinated backup verifier now reconciles reviewed attachment references in every monitoring history snapshot against the evidence database included in the same package. The check covers current reviewed attachments and prior attachments retained in correction history. It compares attachment identity and associated plan, indicator, observation date, filename, media type and checksum metadata. A missing attachment, metadata mismatch or reconciliation error holds the complete coordinated backup. This check complements file-level hashes: matching package bytes alone do not prove that monitoring history points to the correct evidence records. The staged restore repeats cross-store checks after copying.


### Restore destination and recovery failure detail safeguards

Backup and staged-restore destination paths are checked for existing files, directories and symbolic links before path resolution. This preserves the original path identity during the safety check and prevents a symlink destination from being mistaken for a new resolved path. The coordinated recovery report also retains detailed cross-store reviewed-attachment failures under its failure details, rather than exposing only a held check count. These controls do not eliminate filesystem races from an attacker with concurrent write access to the destination parent; run recovery in a controlled directory with restricted permissions.


### Live-store drift gate for coordinated backups

Coordinated backup creation now recomputes the monitoring snapshot identity from the live source database after the database copy. The snapshot is compared with the copied database at the same declared capture time. If the live monitoring state changes during the backup window, creation aborts and removes the unpublished staging package. This detects monitoring-store drift; it does not independently enforce the operator's write-pause attestation or provide a cross-database transaction. Regression coverage is added and remains unexecuted under the deferred validation plan.


### Evidence database and object-store snapshot lock

Evidence backup creation now finalizes schema setup, acquires an SQLite immediate writer reservation, and holds the reservation while it takes the database snapshot and copies content-addressed objects. A separate read connection performs the SQLite online backup while the lock connection blocks metadata writers and cleanup. This closes the gap where metadata could change after the database snapshot but before the object inventory was copied. The lock is released only after the backup manifest is written and the staged backup is ready for publication. A regression test attempts a competing metadata write during object copying and expects SQLite to reject the write. Tests remain deferred.
