# Evidence governance framework

## Browser-side register validation and export

The evidence library validates the register envelope and each record before rendering. It checks unique evidence IDs, required citation metadata, HTTPS source links, controlled appraisal states, review-date shape, the documented-review requirement for appraised records and the geography requirement for direct Blantyre relevance. Invalid records fail closed and the page provides a retry control. A JSON snapshot export preserves the complete register and records the export time and interpretation limits. The export does not authenticate publishers or certify study quality.


## Purpose

The evidence register links claims used in heat-exposure analysis and adaptation planning to their original sources. The register is a traceability tool. It is not a systematic review and does not certify that a source is correct.

## Record structure

Every record should include:

- Stable evidence identifier and exact source title.
- Authors, publication year, publisher and original source URL.
- Evidence type and study geography.
- Climate context, spatial scale and observation period.
- Study method and population or setting.
- A concise, source-faithful finding summary.
- Explicit limitations and uncertainty.
- Blantyre relevance assessment.
- Review status, source version, reviewer notes and review date.
- Decisions or analytical claims supported by the source.

Do not create a record from a search-result snippet alone. Inspect the original paper, report, dataset documentation or official source. Record a DOI or stable landing page where available. Preserve the version actually reviewed.

## Separate judgements

### Review status

| Status | Meaning |
| --- | --- |
| unreviewed | Source has been identified but not screened |
| screened | Basic eligibility and source identity have been checked |
| appraised | Methodological strengths, limitations and risk of bias have been assessed |
| excluded | Source is retained for auditability but not used to support the registered claim |

An appraised source is not automatically high quality. Store the appraisal reasoning in reviewer notes and limitations.

### Blantyre relevance

| Value | Meaning |
| --- | --- |
| direct | Evidence is from Blantyre and matches the relevant population, outcome and spatial or temporal scope |
| contextual | Evidence informs regional or methodological context but is not direct local evidence |
| uncertain | Available information is insufficient to judge transferability |
| not_assessed | Local relevance has not yet been reviewed |

Do not mark a source direct solely because it concerns Malawi. District, city, rural, national and regional contexts are not interchangeable.

## Critical appraisal prompts

Choose appraisal criteria appropriate to the study design. Record the framework and version used. Consider:

1. Is the research question and measured outcome clear?
2. Is the sampling frame appropriate and representative of the target setting?
3. Are exposure and outcome measures valid for the claim being made?
4. Are spatial and temporal resolutions appropriate?
5. Are confounding, selection bias and missing data addressed?
6. Are uncertainty and sensitivity analyses reported?
7. Are methods reproducible and data provenance clear?
8. Are conclusions proportionate to the study design?
9. Are limitations and conflicts of interest disclosed?
10. Is the study transferable to Blantyre's climate, built form, institutions and service conditions?

For systematic reviews, assess search coverage, duplicate screening, synthesis methods and publication bias. For observational studies, assess confounding and selection. For remote-sensing studies, assess sensor characteristics, atmospheric and cloud masking, validation data, spatial resolution and overpass timing. For intervention evaluations, assess comparator, implementation fidelity, duration, outcome measurement and unintended effects.

## Claim-to-source rules

- A source must support the specific claim, not merely discuss the same topic.
- Distinguish measured outcomes from modelled estimates and scenario assumptions.
- Distinguish land-surface temperature from air temperature, indoor temperature and personal heat exposure.
- A correlation between vegetation and surface temperature does not establish the causal cooling effect of a proposed intervention.
- Do not convert a reported association into a health benefit or mortality reduction.
- Record null, mixed and adverse findings. Do not register only favourable results.
- If a source reports a range, preserve the range and its context rather than selecting a convenient point estimate.
- Record the geographic, seasonal and population limits of every claim.

## Evidence synthesis

Do not calculate a pooled effect or assign a universal quality score until a protocol defines eligible designs, outcomes, effect measures and appraisal methods. Heterogeneous studies should be compared narratively with differences made explicit. Do not count studies as votes when their methods, populations or outcomes differ.

## Future workflow

1. Identify candidate source and original publisher.
2. Capture citation, version, date and access location.
3. Screen eligibility and source authenticity.
4. Extract methods, setting, outcomes and limitations.
5. Appraise methodological quality using a design-appropriate framework.
6. Assess transferability to Blantyre separately.
7. Link evidence to the exact indicator, intervention criterion or planning decision.
8. Record reviewer, date and any disagreement.
9. Revisit records when source versions or local evidence change.

The current API exposes the register as read-only. Record creation, editing, reviewer identity, audit history and systematic-review exports are future capabilities. The initial dataset is deliberately empty.


## Dataset acquisition provenance register

The dataset catalogue describes candidate sources and intended uses. It does not prove that a local copy exists. Acquisition lineage is recorded separately in `data/source_provenance.json` and exposed through `GET /api/v1/source-provenance`.

Each source record is keyed to an existing catalogue `dataset_id` and records, where available:

- Exact product or source version.
- Timezone-aware acquisition timestamp.
- SHA-256 of the acquired source artifact.
- Safe relative artifact reference.
- Validation disposition and validation-report SHA-256.
- Reviewer identity, review timestamp and review notes.

The API rejects unknown or duplicate dataset IDs, malformed checksums, unsafe artifact references, timezone-naive timestamps and a passed validation without a report checksum. A reviewer and review timestamp must be recorded together.

The API reports each catalogue source as `not_recorded`, `partial` or `complete`. Complete requires the source version, acquisition timestamp, source checksum, artifact reference, validation disposition and review identity/timestamp. `not_applicable` is an explicit validation disposition, not a successful validation. Missing metadata stays missing.

The initial manifest contains no acquisition records. This is intentional. No source version, download date, file checksum, validation result or reviewer is inferred from catalogue status or from the presence of processing code. The Data Sources page displays missing lineage fields and supports a JSON snapshot export.

This register is a traceability control, not independent source authentication, a scientific quality grade or an access-controlled approval workflow. Editing, authenticated reviewer roles, immutable event history and artifact existence/hash verification at read time remain separate implementation requirements.
