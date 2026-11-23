# Intervention monitoring and evaluation

The monitoring register links an intervention and site to its feasibility
assessment, optional decision record, evidence references, indicators,
baseline, target, collection method, responsible party and dated observations.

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

## Baselines and observations

A baseline is measured, unavailable or not applicable. Unavailable baselines
stay null; they are not replaced with zero. A measured baseline requires a
date, value and source reference.

Observations require a date, numeric value, source reference and verification
method. An observation starts as recorded_unverified. The verified state
requires a named reviewer, but the compiler does not inspect source material.
The reviewer remains accountable for verification.

The output preserves every observation and reports the latest observation by
date. It does not calculate target attainment or label an intervention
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

The Monitoring page provides a guided form for one indicator per assessment.
It captures intervention and site identifiers, feasibility and optional
decision references, evidence references, indicator definition, baseline,
target and dated observations. Observations can be removed before submission.
The response displays baseline, target, latest observation, verification
state and interpretation limits.

Assessment history is held in the browser session only. Refreshing or closing
the page clears the displayed history and unsaved observations. The API
currently validates and returns assessments without persistent monitoring
storage. Do not treat the browser history as an official project record.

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

The Monitoring workspace now lists saved plans, loads the latest version,
shows version history and lets an operator append a new version. A New plan
action starts a separate record. Site identity fields (intervention, site,
geography and boundary version) are immutable after creation. Observations
and indicator definitions are retained in each prior version.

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
