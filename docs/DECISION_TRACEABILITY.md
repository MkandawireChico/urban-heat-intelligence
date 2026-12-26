# Decision traceability protocol

## Purpose

Every planning recommendation, shortlist, exclusion or scenario selection should be traceable to its evidence, assumptions, missing data, constraints and accountable reviewer. A score alone is not an explanation.

The decision log is an auditable record. It does not turn an unverified assumption into evidence or replace statutory, engineering, environmental or community approval.


## Monitoring cross-link controls

A monitoring plan linked to a decision record resolves the current decision envelope and records its version and record hash in the monitoring JSON snapshot. The workspace checks boundary-version consistency and compares entered evidence references with the decision's evidence-link IDs. The decision register displays current monitoring plans that point back to the decision, including plan version, site, indicator count and record-hash prefix. These are live cross-references, not reciprocal immutable audit events.

Feasibility IDs are explicitly marked operator-supplied and unverified because feasibility results are not yet stored in a versioned assessment register. Do not treat an ID alone as evidence of a completed or approved assessment.

## Decision lifecycle

1. Proposed: a question or option is entered with an owner and intended decision date.
2. Evidence assembled: source IDs and versions are linked. Evidence quality and local relevance are separate judgements.
3. Assumptions declared: each has an owner, rationale, range or value, and validation status.
4. Constraints checked: legal authority, land control, access, water, maintenance, budget, safety and displacement risks are reviewed as relevant.
5. Alternatives compared: methods, weights, cost horizon and exclusions are recorded. Sensitivity is reported.
6. Equity reviewed: expected reach, benefit, burden and participation are assessed using the equity protocol.
7. Reviewed: a named reviewer records comments, unresolved issues and review date.
8. Decision recorded: decision-maker, outcome, rationale, conditions and dissent are captured.
9. Monitored: implementation evidence and actual outcomes are linked without overwriting the original decision.

A decision may remain on hold. A missing approval is not approval.

## Required record fields

| Field | Requirement |
|---|---|
| decision_id | Stable, unique identifier |
| title and question | Specific decision under consideration |
| status | Proposed, evidence review, on hold, reviewed, approved, rejected, superseded |
| geography | Analysis unit and boundary dataset/version |
| options | All considered options, including status quo where relevant |
| evidence_links | Evidence IDs, source versions and limitations |
| data_links | Dataset IDs, file hashes, processing run IDs and validation states |
| assumptions | Value or range, unit, rationale, owner and status |
| method | Formula, model version, parameters and software version |
| constraints | Feasibility, legal, environmental, financial and operational checks |
| equity_assessment | Linked assessment and unresolved distributional impacts |
| uncertainty | Sensitivity, confidence and material unknowns |
| missing_data | Specific gaps and implications |
| exclusions | Excluded options or groups, with reason |
| reviewer | Named role/person and review date |
| decision | Outcome, decision-maker, rationale and conditions |
| monitoring | Indicator, owner, cadence and review trigger |
| supersedes | Prior decision record, if applicable |


### Monitoring evidence in decision traceability

Monitoring snapshots preserve plan IDs, versions, record hashes, observations, alert records and reviewer dispositions. The monitoring JSON export includes the selected plan's audit events and API-reported hash-chain verification state when loaded. These records provide operational traceability, but a monitoring record or reviewer disposition is not evidence of causal intervention impact. Decision records should cite the exact monitoring plan version and record hash used, rather than relying on an unversioned summary.


## Monitoring cross-register links

### Immutable monitoring-to-decision pins

New monitoring records preserve the linked decision's version and record hash in the monitoring manifest. Matched evidence references also preserve the source version, appraisal state, Blantyre relevance state and reciprocal decision-link state observed when the monitoring record was saved. The monitoring API validates these optional snapshot fields and includes them in the record's canonical hash and audit history.

Evidence snapshots retain both the source version referenced by the decision and the current evidence-register source version. Version conflicts remain visible. When a decision changes after a monitoring plan was saved, the workspace reports the pinned historical version alongside the current decision version and hash comparison.

Decision Register cards compare the pinned decision version and hash with the current decision envelope. A monitoring plan linked to an older decision version stays linked to that historical version; the record is not silently rewritten when the decision changes. Older monitoring records without version pins remain visible and are labelled as unpinned.



Decision Register cards now display linked monitoring plan IDs, plan versions, site IDs, indicator counts, boundary-version comparison, feasibility assessment references, evidence-reference counts and record-hash prefixes. The workspace validates monitoring envelope identity, manifest identity, site and geography metadata, boundary version, feasibility reference and unique evidence references before showing these links.

Monitoring evidence links should be interpreted as cross-register references, not proof that an intervention was implemented or effective. A boundary-version mismatch is displayed for review. Monitoring record hashes identify a saved version; they do not independently establish the truth of the record contents.

## Evidence and source linkage

Link to source IDs rather than copying claims without provenance. Preserve source version, retrieval date, checksum where relevant, licence, processing history and exact field or result used.

A source can be technically valid but unsuitable for a particular decision. Record methodological quality, geographic relevance, temporal relevance and decision fitness separately.

## Assumption register

Each assumption needs a stable ID; plain-language description; numeric value or bounded range where appropriate; unit and reference period; origin (user supplied, literature derived, expert elicited or scenario-only); source or rationale; owner and date; validation status; and consequence if wrong.

Do not silently replace an assumption. Create a new version and preserve the prior record.

## Uncertainty and sensitivity

Record parameter ranges and alternative plausible choices. State whether analysis is deterministic, probabilistic or qualitative. The current ranking sensitivity engine is deterministic and non-probabilistic. Counts of first-place ranks across a finite set of user-defined scenarios are not probabilities.

Identify rank reversals, ties and options sensitive to uncertain inputs. Avoid false precision.

## Review and accountability

The analyst who prepares a recommendation should not be the only approver for high-impact decisions. Record technical, operational, financial, environmental and community review as applicable. Preserve dissent and unresolved conditions.

Approval applies only to the specific evidence, assumptions and method version reviewed. Material changes require a new review.

## Monitoring and learning

Predefine indicators, baselines, responsible parties and review dates before implementation. Distinguish outputs (such as shade structures installed), service outcomes (such as accessible shaded waiting space) and measured environmental outcomes.

Record maintenance failures and unintended effects. Do not claim a causal intervention effect from before/after comparison alone where weather, seasonality, land-use change or other confounders are unaddressed.

## Publication and privacy

Publish enough information to reproduce a decision while protecting personal data, sensitive locations and confidential community submissions. Use aggregated or redacted records where needed. Keep a controlled internal audit trail for restricted materials.

## Starter template

The machine-readable empty template is in data/decision_log_template.json. It contains no decisions or fabricated examples.

## Application ledger implementation

The API exposes create, list, read, revise and history endpoints under `/api/v1/decisions`. Each complete record is validated against `schemas/decision-log.schema.json` before storage. The SQLite ledger stores the current snapshot and append-only version events. Each event includes a SHA-256 hash linked to the previous event. A history endpoint verifies the chain and current snapshot.

Updates require an expected version. A stale version returns a conflict instead of silently overwriting a newer review. Decision status changes follow the declared lifecycle. An approved record requires a named reviewer, a dated review, an approved outcome, a named decision-maker and date, and no unresolved failed or pending constraints.

### Deployment controls

The database location is configured with `HEATADAPT_DECISION_DB`. The default path is inside the repository data directory and is suitable only for local development. Production deployment must mount persistent storage, restrict database access, back up the ledger, and protect write endpoints with authenticated role-based permissions. The hash chain is tamper-evident, not a substitute for access control, digital signatures, external audit anchoring or backups. The current API does not yet implement user authentication or role permissions.



## Browser-side audit history reconciliation

The decision workbench validates the audit event sequence before display or export. Event versions must be contiguous from version 1, each event's previous hash must match the preceding event hash, event hashes must be unique and well-formed, timestamps must be chronological, and every event must belong to the selected decision. When the current decision register envelope is available, the final history version and event hash must also match the current snapshot version and record hash. The API remains responsible for cryptographic chain verification; browser-side structural checks do not recompute the canonical event hash and do not establish author identity or factual accuracy.

### Scenario-analysis linkage

The scenario workbench can append a completed ranking sensitivity comparison to an eligible decision record. The appended version preserves:
- The exact user-supplied planning-area, intervention and weighting inputs.
- The API response, including scenario-specific ranks, scores, rank summaries and lifecycle-cost assumptions.
- A unique analysis-run identifier and recording timestamp.
- An interpretation notice explaining that scenario counts are not probabilities and inputs are not verified measurements.

The linkage is stored under `method.parameters.scenario_sensitivity`. A corresponding `scenario_only` assumption is added with `unvalidated` status. The attachment creates a new version and audit event; it does not modify earlier versions or create a data-source claim. Only proposed and active review records are eligible in the interface.

Approved, rejected and superseded records are terminal. The API rejects edits which preserve a terminal status. A new decision record or an allowed superseding transition is required instead.

Equity assessment results can also be attached from the equity workbench. The complete request and response are appended under `method.parameters.equity_assessments`. The corresponding assumption is marked `user_supplied` and `unvalidated`, because provenance and quality-gate declarations are not independently checked by the calculation endpoint. Blocked and non-calculable assessments are retained too, so missing evidence and failed gates remain visible in the decision trail.


## Decision register cross-register exports

The Decision Register now exports CSV and JSON snapshots with linked monitoring-plan references. The CSV emits one row per linked plan and preserves a decision with an empty monitoring-link row when no plan is linked. It includes decision and monitoring versions and hashes, site, boundary comparison, operator-supplied feasibility reference, evidence IDs, evidence-version conflict count and whether the monitoring plan's pinned decision version matches the current decision envelope.

The JSON export retains the full decision envelopes and adds the matching monitoring-plan metadata. Both formats identify when the monitoring register was unavailable at export time. The export includes interpretation limits: these are current cross-register lookups, not reciprocal immutable audit events; feasibility IDs are not proof of an approved assessment; evidence links do not prove source authenticity or scientific validity; and hashes do not authenticate users or decision authority. CSV cells are quoted, formula-prefixed text is neutralised, UTF-8 BOM is included and records use CRLF line endings.

### Decision Register monitoring-link refresh and export status

The Decision Register now treats monitoring-link refreshes as versioned requests. When a refresh starts, the previous link snapshot is cleared. Only the latest request is allowed to update the displayed links or loading/error state, so a slower earlier response cannot overwrite a newer refresh.

Linked decision exports now use one explicit monitoring-register status in both JSON and CSV: `loading`, `unavailable` or `loaded`. A refresh in progress no longer appears as a successfully loaded empty register, and a failed refresh does not leave stale links presented as current. The export remains a snapshot of the client state at export time; use the status field to interpret whether monitoring links were available.

These changes improve interface consistency and prevent stale cross-register data from being presented as current. They do not create reciprocal immutable audit events or verify the truth of the referenced monitoring records.

