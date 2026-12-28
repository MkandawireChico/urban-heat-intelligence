# Urban Heat Intelligence

An open-source decision-support platform for equitable, locally feasible urban heat adaptation, beginning with Blantyre, Malawi.

## Why this project exists

Urban heat maps show where conditions are hot. City teams also need to understand where interventions are feasible, what they cost to install and maintain, who benefits, and how to prioritise limited budgets. This project focuses on that decision gap.

This is not intended to reproduce existing global heat-mapping platforms. The project will investigate how locally grounded constraints, distributional equity, lifecycle costs, uncertainty, and transparent evidence can support better neighbourhood-level adaptation decisions.

## Initial objectives

- Build a reproducible urban heat and exposure data workflow for Blantyre.
- Combine heat-related indicators with population, vulnerability, land cover, and intervention feasibility.
- Compare intervention portfolios under explicit budget and equity constraints.
- Show assumptions, data quality, uncertainty, and evidence provenance.
- Provide an accessible map-based interface and exportable planning reports.

## Scientific limits

Satellite land-surface temperature is not the same as air temperature, indoor temperature, personal heat exposure, or clinical heat risk. A spatial association between vegetation and surface temperature does not prove the cooling effect of a proposed intervention. Early versions will label screening indicators and scenario assumptions clearly. Claims about real-world cooling require suitable local validation.

## Methodology and interpretation

The detailed spatial, temporal and measurement assumptions for the current integrated screening release are documented in [Methodology and Interpretation](docs/METHODOLOGY_AND_INTERPRETATION.md). This reference covers the study geography, population estimates, satellite vegetation, land cover, OpenStreetMap context, thermal evidence and indicator comparison rules.

## Project status

The platform supports a local React + TypeScript frontend and FastAPI service. Package 3/4 delivery includes a 26-area integrated planning dataset, a 15-indicator registered profile, review and readiness reports, and a read-only integrated-indicator workspace. These outputs are exploratory and remain review-required. The project should not be presented as a validated heat-risk or vulnerability prediction system.

The repository contains substantial data intake, geospatial processing, decision-support, evidence governance, equity, scenario, portfolio, decision-log and monitoring foundations. The World Bank Blantyre boundary remains provisional: its 26 polygons have not been reconciled to the 23 NSO 2018 census wards. No approved Blantyre Landsat composite, validated ward-level population result or evidence-based ward ranking is currently claimed. WorldPop 2024, Sentinel-2 September/October NDVI, ESA WorldCover 2021 and a clipped OSM extract have been acquired or compiled for exploratory planning-area analysis. Independent validation and boundary reconciliation remain outstanding.

See the [audited 20-hour delivery plan](docs/20_HOUR_DELIVERY_PLAN.md) for the current implementation audit, verified data status, remaining work, release gates and execution sequence. Follow the [20-hour execution log](docs/20_HOUR_EXECUTION_LOG.md) for the dated record of inspections, changes, test results, deployments and blockers. The [historical project status and roadmap](docs/PROJECT_STATUS_AND_ROADMAP.md) retains the earlier delivery record.

The decision register workspace includes validated record loading, audit-history integrity checks, searchable and status-filtered records, and CSV export. Exports apply spreadsheet-formula safeguards and preserve the distinction between record integrity and approval or factual validity. These workflows are implemented but still require integrated testing.

## Repository guide

- `docs/RESEARCH_AND_SCOPE.md`: research gap, boundaries, and validation questions.
- `docs/ARCHITECTURE.md`: planned system design.
- `docs/DATA_CATALOGUE.md`: source inventory, resolution, use and limitations.
- `docs/DATA_STORAGE_AND_PUBLICATION.md`: Supabase Storage layout, access controls, upload limits and publication workflow.
- `docs/GEOSPATIAL_PROCESSING.md`: satellite indicator formulas, QA rules, zonal summaries and raster workflow.
- `docs/GEOJSON_BOUNDARY_WORKFLOW.md`: boundary intake and validation rules.
- `data/catalogue.json`: machine-readable dataset provenance register.
- `src/heatadapt/`: core Python decision-support, input-validation and FastAPI service package.
- `web/`: React + TypeScript application, responsive workspace and data-readiness interface.
- `docs/API.md`: API setup, endpoint contract and data semantics.
- `docs/DEPLOYMENT_DATA_PROVISIONING.md`: immutable API data bundle, checksum verification and Render setup.
- `tests/`: automated tests.

## Development

Python 3.11 or later is recommended.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
python -m pip install -e ".[dev,geo]"
pytest
ruff check .
mypy
```

The geo extra includes GeoPandas, NumPy, Rasterio and the STAC client. Install it for the complete test suite and geospatial processing.

Validate the source catalogue with `heatadapt-validate catalogue data/catalogue.json`.
Validate a candidate WGS84 GeoJSON boundary with `heatadapt-validate boundary path/to/boundary.geojson`.

## Principles

1. Evidence before claims.
2. Equity is explicit, not an afterthought.
3. Local feasibility matters as much as theoretical cooling potential.
4. Every score must be explainable.
5. Uncertainty and missing data must be visible.
6. Community and municipal knowledge must inform the model.

## Licence

MIT. See [LICENSE](LICENSE).


### Blantyre data intake

After extracting the supplied boundary package into `data/boundaries/`, run
the following commands from the repository root when network access is
available:

```bash
heatadapt-data-intake worldpop \
  --boundary data/boundaries/processed/blantyre_wards_2018.geojson \
  --year 2025 \
  --output data/processed/worldpop_blantyre_wards_2025.json

heatadapt-data-intake landsat \
  --boundary data/boundaries/processed/blantyre_city_2018.geojson \
  --start 2025-09-01 \
  --end 2025-11-30 \
  --max-cloud 20 \
  --output data/interim/landsat_blantyre_2025_scenes.json
```

The first command retrieves modelled ward-level polygon aggregates from
WorldPop. The second discovers Landsat scenes only; it does not download
imagery. Both outputs record the boundary checksum and query provenance.
See [the geospatial processing guide](docs/GEOSPATIAL_PROCESSING.md) for
interpretation limits and next processing steps. No live query results are
committed yet.


To download the gridded population surface for pixel-level analysis, use the
dissolved city outline rather than the ward collection:

```bash
heatadapt-data-intake worldpop-raster \
  --boundary data/boundaries/processed/blantyre_city_2018.geojson \
  --year 2025 \
  --resolution 100m \
  --output data/processed/worldpop_blantyre_2025_100m.tif
```

The command writes a GeoTIFF and a JSON provenance sidecar. Inspect the raster
grid, nodata and valid-cell population sum before using it in exposure
calculations. See the geospatial processing guide for the interpretation
limits.

## Web application and API

Start the API from the repository root:

```bash
python -m pip install -e ".[dev,api]"
heatadapt-api
```

In a second terminal, start the frontend:

```bash
cd web
npm install
npm run dev
```

The web application runs at `http://localhost:5173`. The API runs at `http://127.0.0.1:8000`.

The frontend includes data-readiness, planning-area screening, heat and exposure, population, scenario, equity, decision and monitoring workspaces. Published spatial indicators appear only after a compiled report passes API provenance checks. Intervention scenario outputs remain user-assumption-based and are not measured cooling or health effects. See [the API contract](docs/API.md) and [the analytical screening workflow](docs/ANALYTICAL_SCREENING_WORKFLOW.md).

The integrated indicator workspace is available at
`http://localhost:5173/integrated-indicators`. It displays 26 provisional
planning areas and 15 registered indicators with review, coverage and scientific
limitations. It does not provide approved comparisons, composite vulnerability
scores or heat-risk rankings.


## Planning and scenario workspaces

The adaptation workspace reads the generic intervention reference catalogue from `data/interventions.json`. It documents planning requirements, lifecycle obligations, equity considerations, evidence needs and monitoring indicators. The catalogue is a planning checklist, not a systematic evidence review or a Blantyre-specific recommendation.

The scenario workspace accepts user-entered normalised planning indicators, intervention assumptions and at least two alternative weight sets. It reports rank variation and undiscounted lifecycle cost using the entered cost unit. All values are user-supplied assumptions unless independently sourced and verified. Scenario counts are not probabilities, and the screening score is not a measured cooling or health effect.

See `docs/SCENARIO_SENSITIVITY.md` for the formula, interpretation rules and known limitations.

## File-level intake checks

Inspect a candidate GeoJSON boundary and record its SHA-256, feature IDs, duplicate identifiers and spatial bounds:

```bash
heatadapt-validate inspect-geojson path/to/wards.geojson \
  --id-field ward_code --name-field ward_name
```

Inspect a CSV table for row-width errors, missing values, required columns and duplicate join keys:

```bash
heatadapt-validate inspect-csv path/to/ward_indicators.csv \
  --required-column ward_code \
  --required-column indicator_value \
  --key-column ward_code
```

These commands inspect local file bytes and structural properties. They do not certify administrative authority, positional accuracy, semantic correctness, units, source licence or analytical fitness. Review the detailed [data intake and quality protocol](docs/DATA_INTAKE_AND_QUALITY.md) before promoting any dataset.

The [evidence register protocol](docs/EVIDENCE_REGISTER.md) defines how original publications and datasets are recorded, critically appraised and linked to planning decisions. The register starts empty until sources are checked.


## Equity and decision governance

The equity assessment protocol defines distributional need, reach, benefit incidence, cost burden, procedural participation and distributional change. Quantitative measures remain blocked until their source, denominator, spatial, temporal, uncertainty and privacy gates pass. No Blantyre ward equity scores are pre-populated.

The decision traceability protocol records evidence, datasets, assumptions, methods, constraints, equity review, uncertainty, missing data, exclusions, accountability and monitoring. An empty decision-log template and JSON Schema are provided in data/decision_log_template.json and schemas/decision-log.schema.json.

See docs/EQUITY_ASSESSMENT.md, docs/EQUITY_METRIC_SPECIFICATION.md and docs/DECISION_TRACEABILITY.md. These are governance specifications, not evidence of measured local equity or approved interventions.


## Equity assessment

The equity assessment workspace implements provisional calculations for seven candidate indicators. See [the equity assessment engine specification](docs/EQUITY_ASSESSMENT_ENGINE.md) for endpoint contracts, provenance requirements and calculation safeguards. No Blantyre equity values are preloaded; missing and zero denominators block calculation.

## Decision traceability

The decision register supports schema-validated record creation, versioned revisions, current-record listing and audit-history verification. Records are stored in a SQLite ledger with append-only events linked by SHA-256 hashes. See [the decision traceability protocol](docs/DECISION_TRACEABILITY.md) for lifecycle rules, API endpoints and deployment limitations. The development API does not yet enforce authentication or role-based permissions.


To aggregate a downloaded WorldPop raster into polygon planning areas, use
the file-aware zonal command:

```bash
heatadapt-validate summarise-worldpop-by-area \
  data/processed/worldpop_blantyre_2025_100m.tif \
  data/boundaries/processed/blantyre_wards_2018.geojson \
  --id-field source_id \
  --metadata-sidecar data/processed/worldpop_blantyre_2025_100m.tif.json \
  --output reports/blantyre_ward_population_2025.json
```

The report preserves raster and boundary hashes, valid and NoData cell counts,
zero-valued cells, valid-cell fraction and modelled population sums. Cell
centres determine polygon inclusion. NoData is not imputed and a polygon with
no valid cells receives a null estimate. The sidecar checksum must match the
raster bytes and, when the boundary is supplied, its recorded boundary hash
must match. Overlapping polygons can double-count cells. This is a screening
aggregation, not an authoritative census or proof of ward boundary status.


Ward-level Landsat surface-temperature summaries:

```bash
heatadapt-validate summarise-lst-by-area \
  data/processed/blantyre-lst-median.tif \
  data/boundaries/blantyre-wards.geojson \
  --id-field ward_code \
  --output data/processed/ward-lst-summary.json
```

This command requires a processed Celsius LST raster with explicit pipeline metadata. It reports valid-pixel coverage and distribution statistics by polygon. Satellite land-surface temperature is not air temperature or personal heat exposure.


## Landsat median composites

Create a per-pixel median from at least two quality-masked, aligned single-band rasters:

```bash
heatadapt-validate median-composite \
  --inputs data/processed/scene_1_lst.tif data/processed/scene_2_lst.tif \
  --output data/processed/lst-median.tif \
  --observation-count-output data/processed/lst-observation-count.tif \
  --minimum-observations 2
```

The minimum observation count is an explicit analyst choice. Pixels below the threshold are NoData in the median, while the count raster retains their valid observation counts. The command records input checksums and available scene identifiers. It does not select a season, harmonise sensors, or establish temporal comparability. Review acquisition dates, cloud and QA masks, sensor and processing-level consistency before interpreting a composite. A median of satellite land-surface temperature is not air temperature or personal heat exposure.


For an optional, analyst-defined coverage screen, add `--minimum-valid-fraction 0.75` to the LST summary command. This marks areas below the supplied valid-pixel fraction as `insufficient_coverage`. No default threshold is applied. The threshold is a screening choice, not a universal quality standard.


Inspect polygon overlaps and, when an independent study-area extent is available, gaps:

```bash
heatadapt-validate inspect-boundary-partition \
  data/boundaries/wards.geojson \
  --id-field ward_code \
  --study-area data/boundaries/study-area.geojson \
  --output reports/boundary-partition.json
```

Without `--study-area`, the command reports positive-area overlaps but does not infer gaps. Diagnostics do not establish boundary authority or positional accuracy.


### Raster and boundary compatibility

Run `heatadapt-validate inspect-raster-boundary raster.tif wards.geojson --id-field ward_code --output reports/alignment.json` before spatial aggregation. The report records CRS, grid metadata and per-area footprint coverage. It never resamples or modifies either input. `aligned` means spatial footprints and CRS match under the documented checks, not that the data are validated or approved for analysis. See `docs/GEOSPATIAL_PROCESSING.md`.


### Unified data-quality assessment

Compile independent, reviewed diagnostics into one auditable screening report with `heatadapt-validate compile-data-quality reports/quality-manifest.json --output reports/unified-data-quality.json`. The manifest requires boundary, raster compatibility, provenance, temporal, units, coverage and analytical-fitness checks. Missing or unreviewed checks require review. Any explicit hold blocks progression. The compiler hashes the manifest and preserves supporting-report checksums, but does not inspect source files or promote catalogue status. See `docs/DATA_INTAKE_AND_QUALITY.md` and `schemas/data-quality-manifest.schema.json`.

Population-weighted satellite surface-temperature screening is implemented as a separate, provenance-checked command. It requires a prepared population raster and Landsat LST raster with exactly matching CRS, dimensions and affine transform. The command does not align or resample inputs. Its output is a modelled population-weighted satellite surface-temperature indicator, not personal exposure or health risk. See [the processing specification](docs/GEOSPATIAL_PROCESSING.md) for requirements and limitations.

The geospatial pipeline now includes a conservative population-grid alignment command. It uses sum resampling for people-per-cell values, requires the target grid to contain the transformed source footprint, checks population-sum conservation and writes updated provenance. This prepares a modelled population raster for a matched-grid population-weighted satellite surface-temperature screening analysis. See [the geospatial processing specification](docs/GEOSPATIAL_PROCESSING.md).

The geospatial pipeline also aggregates quality-masked Landsat surface temperature onto a same-or-coarser projected analysis grid. It produces a companion valid-source-support fraction raster and provenance sidecar. This allows population and LST indicators to share an explicit grid without treating missing satellite pixels as zero. See [the geospatial processing specification](docs/GEOSPATIAL_PROCESSING.md).


### Analysis-grid readiness assessment

Before combining aligned population and Landsat surface-temperature data, run the provenance and spatial-support gate:

```bash
heatadapt-assess-analysis-readiness \
  data/processed/analysis_grid.tif \
  data/boundaries/approved_wards.geojson \
  data/processed/population_aligned.tif \
  data/processed/population_aligned.tif.json \
  data/processed/lst_aggregated.tif \
  data/processed/lst_aggregated.tif.json \
  data/processed/lst_aggregated_valid_fraction.tif \
  --id-field ward_code \
  --output reports/analysis-readiness.json
```

The assessment requires exact grid equality across the template, population, LST and LST support-fraction rasters. It verifies sidecar checksums and target-grid provenance, then reports per-area valid population cells, valid LST cells and source-pixel support. `ready_for_review` is not scientific approval. Missing support triggers review or hold. See [the analysis readiness specification](docs/ANALYSIS_READINESS.md).


### Planning-area analytical screening dataset

After preparing the shared analysis grid and running the spatial readiness assessment, compile the descriptive planning-area dataset:

```bash
heatadapt-compile-planning-area-dataset \
  data/processed/analysis_grid.tif \
  data/boundaries/approved_wards.geojson \
  data/processed/population_aligned.tif \
  data/processed/population_aligned.tif.json \
  data/processed/lst_aggregated.tif \
  data/processed/lst_aggregated.tif.json \
  data/processed/lst_aggregated_valid_fraction.tif \
  --id-field ward_code \
  --json-output reports/planning-area-screening.json \
  --csv-output reports/planning-area-screening.csv
```

The compiler joins modelled population, satellite LST and population-weighted LST summaries by the declared unique planning-area identifier. Polygon labels and feature counts do not establish census-ward equivalence. It preserves missingness, valid-cell support, source year, units and checksums. A spatial hold stops compilation. Review-required datasets are retained but the command exits non-zero. See [the planning-area dataset specification](docs/WARD_ANALYTICAL_DATASET.md).


### Season-matched temporal comparison

Compare two Landsat surface-temperature composites from the same calendar months using an exact shared grid and explicit minimum observation support:

```bash
heatadapt-compare-lst-periods \
  baseline_lst.tif baseline_count.tif \
  comparison_lst.tif comparison_count.tif \
  comparison_minus_baseline.tif \
  --baseline-start 2020-06-01 --baseline-end 2020-08-31 \
  --comparison-start 2024-06-01 --comparison-end 2024-08-31 \
  --minimum-observations 3
```

The output is comparison minus baseline and retains only pixels with sufficient valid observations in both periods. Same-month windows reduce seasonal mismatch but do not establish a long-term trend or causal cooling effect. See [the temporal comparison specification](docs/TEMPORAL_COMPARISON.md).


### Multi-year Landsat surface-temperature trend screening

Prepare annual composites from the same calendar window and create a manifest referencing each annual LST raster and its observation-count raster. Then calculate per-pixel descriptive linear slopes:

```bash
heatadapt-trend-lst \
  annual-periods.json \
  lst_trend_celsius_per_year.tif \
  valid_year_count.tif \
  trend_r_squared.tif \
  --minimum-observations 3 \
  --minimum-years 4
```

The engine requires at least three annual periods, identical date-window boundaries, exact shared raster grids and Celsius satellite-LST tags. It emits slope, valid-year count and R-squared rasters. R-squared is a fit descriptor, not a significance test. The output is not climate attribution or causal cooling evidence. See [the temporal trend specification](docs/TEMPORAL_TREND.md).


### Planning-area summaries of multi-year Landsat trends

Summarise the pixel-level slope, valid-year count and R-squared rasters by reviewed polygon IDs:

```bash
heatadapt-summarise-lst-trends \
  lst_trend_celsius_per_year.tif \
  valid_year_count.tif \
  trend_r_squared.tif \
  approved_areas.geojson \
  --id-field ward_code \
  --minimum-years 4 \
  --minimum-valid-fraction 0.8 \
  --json-output reports/area-trend-summary.json \
  --csv-output reports/area-trend-summary.csv
```

The report includes slope distributions, positive/negative/near-zero pixel counts, mean R-squared, valid trend coverage and raster-footprint coverage. Coverage is spatial raster support, not population coverage. Partial raster footprints and insufficient valid pixels are flagged. See [planning-area trend summaries](docs/TREND_AREA_SUMMARIES.md).


### Multi-source heat and vulnerability indicator profile

Compile source-backed heat hazard, population exposure, social vulnerability, adaptive capacity and access indicators into a provenance-linked area profile:

```bash
heatadapt-compile-indicator-profile \
  indicator-manifest.json \
  reviewed_areas.geojson \
  --id-field ward_code \
  --json-output reports/heat-vulnerability-profile.json \
  --csv-output reports/heat-vulnerability-profile.csv
```

Each indicator retains its unit, source/version, reference period, spatial method, boundary version, missingness and coverage. The compiler verifies source and boundary checksums and stable area IDs. It deliberately does not normalise, impute, weight, rank or calculate a composite risk score. See [indicator profile specification](docs/INDICATOR_PROFILES.md) and [manifest schema](schemas/indicator-profile-manifest.schema.json).


### Indicator appraisal and screening gate

Review each compiled indicator against source authority, construct validity, geographic allocation, temporal relevance, denominator integrity, privacy and ethics, uncertainty, representativeness, transferability and decision relevance.

```bash
heatadapt-review-indicators \
  reports/heat-vulnerability-profile.json \
  indicator-review.json \
  --output reports/indicator-review-assessment.json
```

A failed critical criterion rejects the indicator for the reviewed profile. Concerns or unassessed criteria prevent approval. Complete documented passes with a named reviewer and review date produce `approved_for_screening`, not scientific validation or policy endorsement. See [indicator review framework](docs/INDICATOR_REVIEW.md) and [review manifest schema](schemas/indicator-review-manifest.schema.json).


### Indicator comparability assessment

Compare approved indicator snapshots only after checking units, domains, spatial methods, boundary identity, temporal scope, denominator definitions and coverage.

```bash
heatadapt-compare-indicator-profiles \
  profile-2020.json profile-2025.json comparison-request.json \
  review-2020.json review-2025.json \
  --output reports/indicator-comparison.json
```

Temporal comparisons require matching construct, numerator, denominator, spatial resolution, aggregation method and temporal granularity. Area differences are calculated only where both values are observed and both coverage fractions meet the declared threshold. See [indicator comparability specification](docs/INDICATOR_COMPARABILITY.md) and [request schema](schemas/indicator-comparison-request.schema.json).


### Intervention feasibility and lifecycle costs

Assess a specific site against land access, water, maintenance, delivery ownership, infrastructure safety, community acceptance, environmental suitability and equity safeguards. Record unknown lifecycle costs as null, never as zero.

```bash
heatadapt-assess-intervention-feasibility feasibility-manifest.json \
  --output reports/feasibility-assessment.json
```

API: `POST /api/v1/interventions/feasibility-assess`. The result is a screening gate, not project approval or a measured benefit estimate. Start from [the blank assessment template](data/templates/intervention-feasibility-template.json). See [intervention feasibility specification](docs/INTERVENTION_FEASIBILITY.md) and [manifest schema](schemas/intervention-feasibility-manifest.schema.json).


## Intervention portfolio optimisation

The portfolio engine enumerates budget-constrained combinations of screened interventions, applies explicit area-coverage and budget-concentration constraints, and reports a Pareto frontier of cost-benefit trade-offs. Candidate benefit scores are analyst-supplied assumptions, not measured cooling or health outcomes. The engine does not choose or approve a policy winner. See [the portfolio optimisation protocol](docs/INTERVENTION_PORTFOLIO.md) and `schemas/intervention-portfolio-request.schema.json`.


## Portfolio uncertainty stress testing

Compare intervention portfolio alternatives under declared changes to budget, lifecycle cost, benefit assumptions, feasibility and geographic constraints. Scenario recurrence is a count of declared scenarios, not a probability. See [portfolio stress testing](docs/PORTFOLIO_STRESS_TESTING.md) and `schemas/intervention-portfolio-stress.schema.json`.



## Intervention monitoring and evaluation

Register output and outcome indicators for a specific intervention site,
link the plan to its feasibility assessment and optional decision record,
and track dated baselines, targets and observations:

```bash
heatadapt-assess-intervention-monitoring monitoring-plan.json \
  --output reports/monitoring-assessment.json
```

The monitoring compiler preserves unavailable baselines as null, records
observation verification status and identifies the latest observation. It
does not claim delivery, target attainment, cooling benefit or health impact.
The API endpoint is `POST /api/v1/interventions/monitoring-assess`. See
[the monitoring and evaluation framework](docs/INTERVENTION_MONITORING.md)
and [the manifest schema](schemas/intervention-monitoring-manifest.schema.json).

Persistent monitoring records are available through the API and Monitoring
workspace. SQLite stores versioned plans and append-only hash-chained history.
Configure `HEATADAPT_MONITORING_DB` to point to persistent deployment storage.
The endpoints currently lack authentication and site-level authorisation, so
do not use them for confidential or personal information. See
[monitoring storage and governance](docs/INTERVENTION_MONITORING.md).
Monitoring plans support multiple independently defined output and outcome
indicators, each with its own baseline, target and observation log. Plans
retain up to 50 indicators and 500 observations per indicator. See
[monitoring and evaluation](docs/INTERVENTION_MONITORING.md).
The Monitoring workspace includes site and indicator summaries, single-indicator observation timelines, verification and missing-data reporting, and a CSV extract of saved monitoring records. See [monitoring analytics](docs/INTERVENTION_MONITORING.md).
Monitoring follow-up alerts now flag missing observations, overdue supported collection intervals, unverified submissions and directional changes for human review. Reviewer dispositions are stored as append-only records. These prompts do not establish intervention failure or effectiveness. See [monitoring alerts and review workflow](docs/INTERVENTION_MONITORING.md).

Field monitoring observations now support controlled CSV intake. Uploads receive a row-level preview, plan and indicator matching, duplicate checks, source validation and named reviewer approval before selected rows are appended. Imported measurements always enter as unverified and retain the CSV checksum and batch reference. See [monitoring CSV import](docs/INTERVENTION_MONITORING.md).

Saved monitoring observations now have a separate reviewer workflow for acceptance, rejection and correction. Review decisions create hash-chained plan versions. Corrections preserve previous values and source details, then return the revised measurement to unverified status. See [observation verification](docs/INTERVENTION_MONITORING.md).

Field monitoring records include a reviewer workspace for accepting, rejecting or correcting individual observations. Every action creates a new hash-chained plan version; corrections preserve the previous measurement and return the corrected record to unverified status. See [observation verification and correction](docs/INTERVENTION_MONITORING.md).

Observation acceptance and correction now require a five-part reviewer checklist covering source inspection, site/date match, indicator/unit match, method suitability and transcription reconciliation. The checklist is stored with the reviewed observation and retained in the version history. Checklist entries are reviewer attestations, not automated evidence validation.

Observation records support content-addressed source attachments with provenance metadata and SHA-256 checksums. The evidence workspace reports missing files, checksum failures, duplicate hashes and observations awaiting review. A plan-level audit ZIP export includes version history, reviewer decisions, correction history, attachment manifests, integrity reports and checksum-verified source files. Exported files remain unverified until reviewed. See [monitoring evidence governance](docs/INTERVENTION_MONITORING.md) and [API contract](docs/API.md).

Observation review decisions now retain the specific source attachments selected by the reviewer. The API rechecks each selected file's SHA-256 and records the attachment ID, filename, media type and verification timestamp in the hash-chained plan version. Corrections preserve earlier attachment references. This confirms file integrity at review time, not source authenticity or measurement truth.

Portable monitoring audit ZIPs include a checksum inventory, plan history, latest alert-review dispositions and plan-scoped CSV import-batch previews. Pending CSV previews expire after 30 days, become superseded after a later plan revision, and remain in the audit register. Reviewers may cancel pending previews with a recorded reason; cancellation does not change the plan or its observations. Import commits validate the complete persisted preview inventory, including row numbering, statuses, dates, finite values and summary counts. Committed batches include receipts reconciled against the exact plan-history revision and imported observations. Verify them offline with `heatadapt-verify-monitoring-export package.zip`. The command checks package entries, attachment references, snapshot identity, alert-review metadata, import-batch provenance and the plan hash chain. The original CSV bytes are not retained, so the saved import checksum cannot be recomputed. See [monitoring audit export verification](docs/INTERVENTION_MONITORING.md).

Saved monitoring plans now have a reproducible PDF report download in the Monitoring workspace and at `GET /api/v1/monitoring-plans/{plan_id}/report.pdf`. Reports include indicator definitions, baselines, targets, dated observations, verification states, reviewer decisions, correction history, plan version hashes, alert dispositions and plan-scoped evidence integrity counts. Missing baselines stay unavailable. Unverified and rejected observations remain distinct. Target attainment is not calculated, and no intervention cooling or health effect is inferred. See [monitoring report specification](docs/INTERVENTION_MONITORING.md).


### Monitoring report consistency

PDF reports and ZIP audit exports now share a frozen plan/version-history snapshot. Both downloads expose a snapshot ID, record version and record hash. The PDF and ZIP manifest retain this identity for cross-checking. The report-consistency API also lists observation verification counts, attachment checksums, integrity states and orphan references. See [Intervention Monitoring](docs/INTERVENTION_MONITORING.md) and [API documentation](docs/API.md).

The plan snapshot is atomic within the monitoring SQLite database. Evidence attachments use a separate store, so their inventory is independently checked rather than claimed as a cross-database atomic transaction. There is no CSV report export yet. Snapshot IDs and SHA-256 checksums do not authenticate authors or source measurements.


The monitoring audit verifier now checks snapshot identity and observation-count consistency independently of the ZIP checksum inventory. PDF metadata also carries the shared plan snapshot identity.

Monitoring PDF and ZIP exports now include alert-review dispositions from the same SQLite snapshot as the plan and version history. Concurrent revision tests verify each artefact retains its captured version and hash even when a newer plan revision is committed during report generation. Evidence attachments remain in a separate store and are not part of the SQLite transaction.

Snapshot identity also covers the latest alert-review dispositions captured with the plan history. A change to an alert disposition changes the snapshot ID even if the plan version itself does not change.

Monitoring reports now carry separate plan and evidence snapshot IDs plus a combined report snapshot ID. Evidence metadata is captured in one evidence-database read transaction. Attachment bytes are read once, hashed and retained for ZIP assembly. The ZIP verifier recomputes the evidence inventory identity. Plan and evidence databases remain separate, so the combined ID identifies both captured components without claiming a globally atomic transaction.
Evidence snapshot capture is bounded to 100 MiB of aggregate attachment bytes per report. Each attachment remains limited to 10 MiB. Objects beyond the aggregate capture limit are listed with `capture_limit_exceeded` and omitted from the archive. This prevents report generation from loading an unbounded evidence collection into memory.


Abandoned monitoring evidence uploads can be inspected with `heatadapt-cleanup-monitoring-evidence`. The command defaults to a dry run and considers only unreferenced content-addressed objects and temporary upload files at least 24 hours old. Add `--apply` to remove listed candidates after reviewing the report. Back up the evidence database and object store first.


Create an evidence-store backup with `heatadapt-cleanup-monitoring-evidence --backup-to /secure/backups/evidence-YYYYMMDD`, then verify it with `heatadapt-cleanup-monitoring-evidence --verify-backup /secure/backups/evidence-YYYYMMDD` before relying on the copy. The backup covers the evidence database and object store, not the separate monitoring-plan database.


Restore an evidence backup into an isolated new directory for validation with `heatadapt-cleanup-monitoring-evidence --restore-to /secure/restore-test/evidence --from-backup /secure/backups/evidence-YYYYMMDD`. This does not activate the restored store or restore the separate monitoring-plan database.


Staged evidence restoration also validates each attachment metadata event chain and rejects orphan metadata events. A checksum-valid SQLite file with altered event history is not accepted as a verified restore.


Assess an evidence backup before a restore drill with `heatadapt-cleanup-monitoring-evidence --assess-backup /secure/backups/evidence-YYYYMMDD`. The read-only report checks backup inventory, SQLite integrity, attachment metadata chains, orphan events and object checksums. A ready status is not a full application recovery test.


Staged restore validates the required evidence tables and columns before checking attachment metadata histories. A checksum-valid SQLite database with a missing metadata event table is rejected.


Before a staged restore, cross-check evidence attachment references against the monitoring-plan database using --monitoring-database /path/to/intervention_monitoring.sqlite3. The check matches plan, indicator and observation date. It does not restore or modify the monitoring-plan database.


Evidence recovery also verifies each referenced monitoring plan's append-only history, including event order, hash links and consistency between the latest event and the current record. Broken history produces a hold before staged restore publication.


Evidence backup assessment now emits a unified recovery summary with evidence object integrity, attachment metadata-chain integrity, cross-store observation linkage, monitoring plan/event counts and a deterministic fingerprint of the read-only monitoring database snapshot. The monitoring-plan database remains a separate backup responsibility.


Recovery timing note: evidence backup and monitoring database snapshots are separate, not atomic across stores. Pause writes to both stores during a controlled recovery assessment and repeat checks after any changes.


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


Coordinated recovery also verifies every monitoring plan's complete event hash chain, current-record consistency, orphan/missing events and alert-review references. This includes plans with no evidence attachments.


Recovery verification now includes CSV import-batch provenance and state consistency, plus alert-review identity continuity and references to current monitoring plans and indicators.

Coordinated backup verification also reconstructs each plan's frozen snapshot identity from the restored database, including event hashes, latest alert reviews and import batches. A mismatch blocks verification and staged restore, even if the outer file checksum inventory has been rebuilt.

Coordinated backup verification returns a consolidated `recovery_report` with an overall pass/hold decision, check counts and detailed failure references. Staged restoration returns its own report and blocks publication when snapshot identity, monitoring history, evidence integrity or cross-store attachment checks fail. A verified staged restore is not a production cutover test.

## 100-prompt build review

The implementation-cycle review records delivered foundations, the coordinated recovery operator procedure and outstanding release gates. See [the build completion review](docs/BUILD_COMPLETION_REVIEW.md). The review does not certify production readiness or scientific validation.

## Blantyre data source inventory

The Phase 2 source-discovery register documents candidate authoritative boundaries, WorldPop population products, NSO census references and USGS Landsat Collection 2 products, including vintages, licences, caveats and acquisition gates. No source is treated as downloaded or validated by the inventory. See [Blantyre data source inventory](docs/BLANTYRE_DATA_SOURCE_INVENTORY.md).

The current boundary decision is documented separately. Blantyre City, Blantyre District and electoral ward geographies are not interchangeable; no ward-level analysis is approved until an authoritative city boundary and ward layer are acquired and reviewed. See [Blantyre boundary decision note](docs/BLANTYRE_BOUNDARY_DECISION.md).

A structured reference extract of NSO's 2018 Blantyre City ward population table is available at `data/reference/blantyre_city_2018_ward_population.csv`. Its provenance and historical-use restrictions are documented in [data/reference/README.md](data/reference/README.md). The 23 ward totals reconcile to the NSO city total of 800,264; this is a historical census reference, not current population data or a substitute for ward polygons.

The official boundary acquisition route is documented in [the Blantyre GIS data request template](docs/BLANTYRE_GIS_DATA_REQUEST_TEMPLATE.md). The template is a draft only and has not been sent.

The reproducible acquisition sequence for an approved city boundary, WorldPop raster and Landsat scene discovery is documented in the [Blantyre data acquisition runbook](docs/BLANTYRE_DATA_ACQUISITION_RUNBOOK.md). The runbook contains example commands, validation gates and provenance requirements; it does not claim that source data have been acquired.


## Public-data-only Blantyre analysis

The active acquisition plan no longer depends on a Blantyre City Council data request. It uses the public World Bank Blantyre City ward archive as the primary historical boundary candidate, MapAction's 2023 map as a names/codes cross-check, NSO 2018 ward population as historical context, WorldPop population rasters and USGS Landsat Collection 2 surface temperature. Optional Blantyre District residential-place data are documented separately and are not treated as city wards or population counts.

The World Bank boundary archive is dated 2018 and has not yet been retrieved or validated. MapAction's PDF is not a GIS vector and does not confer official endorsement. Ward-level outputs stay disabled until a usable vector passes geometry, topology, identity and crosswalk checks. If no valid ward vector is obtainable, the project will restrict analysis to a defensible city-wide extent rather than fabricate wards.

See the [public-data-only Blantyre analysis plan](docs/BLANTYRE_PUBLIC_DATA_ONLY_PLAN.md). The earlier Council GIS request template is retained as historical project documentation only and is not part of the active plan.


A reproducible descriptive baseline is now available from the transcribed NSO 2018 ward table: [ward population profile](analysis/reference/BLANTYRE_2018_POPULATION_PROFILE.md) and [ranked ward indicators](analysis/reference/blantyre_2018_population_profile.csv). Rebuild the CSV with `python scripts/build_blantyre_2018_population_profile.py`. These are historical population descriptors only, not heat or vulnerability findings.

The public-data plan now identifies the NSO/OCHA COD-AB version 02 Level 2 Blantyre City polygon, valid from 5 April 2023, as a city-wide fallback if the 2018 World Bank ward archive cannot be retrieved and validated. This boundary is a city-district polygon, not a ward layer. See [public-data-only plan](docs/BLANTYRE_PUBLIC_DATA_ONLY_PLAN.md).


For a public city-wide boundary, the repository includes `scripts/export_blantyre_city_boundary.R`. It exports the NSO/OCHA COD-AB v02 Blantyre City city-district polygon from the `mwmapdata` package after checking the feature count, identifiers, CRS, geometry validity/type, non-empty geometry, positive projected area and broad coordinate bounds. The script records area, bounds and a representative point in a metadata sidecar. Install R packages `mwmapdata` and `sf`, then run `Rscript scripts/export_blantyre_city_boundary.R`. This does not produce ward polygons. See the [public-data-only plan](docs/BLANTYRE_PUBLIC_DATA_ONLY_PLAN.md).
