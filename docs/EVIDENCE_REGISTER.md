# Evidence register and appraisal protocol

## Purpose

The evidence register links original research and authoritative datasets to the planning decisions they inform. A registered citation is not automatically credible, locally relevant or sufficient to justify an intervention.

The initial register is intentionally empty. Do not add placeholder citations or summaries from search snippets. A reviewer must inspect the original publication, report or dataset before recording its findings.

## Required record fields

Each record stores:
- Stable evidence ID, title, authors, publication year, publisher and HTTPS source URL.
- Evidence type, geography, climate context and spatial/temporal scope.
- Method summary, population or setting and a concise findings summary.
- Explicit limitations and source version.
- Separate Blantyre relevance and review status.
- Linked planning decisions, review date and reviewer notes.

Evidence IDs must be unique. Publication year must be plausible. A source URL must use HTTPS. A record labelled appraised requires a review date and documented reviewer notes. A record labelled direct Blantyre evidence must identify Blantyre in its geographic scope. These schema checks improve traceability but do not prove source authenticity or the quality of the appraisal.

## Review status

| Status | Meaning |
| --- | --- |
| unreviewed | Source metadata has been entered; no screening decision recorded |
| screened | Basic relevance and eligibility screening completed |
| appraised | Critical appraisal documented; this is not a quality grade or endorsement |
| excluded | Source excluded from the evidence base with a reason recorded in reviewer notes |

Review status and evidence quality are separate. An appraised study might have serious risk of bias. A screened source might be useful background but unsuitable for causal claims.

## Blantyre relevance

| Label | Use |
| --- | --- |
| direct | Study or dataset explicitly covers Blantyre |
| contextual | Evidence from Malawi or a setting with defensible similarities, with transfer limits stated |
| uncertain | Available information is insufficient to judge transferability |
| not_assessed | No local relevance assessment has been completed |

Do not label evidence direct merely because it comes from Malawi. Do not transfer effect sizes between cities without considering climate, urban form, intervention design, population, measurement method, scale and implementation context.

## Critical appraisal checklist

### Source integrity
- Confirm the original publication or dataset, not only an abstract or secondary citation.
- Confirm authorship, publisher, publication date, version and persistent identifier.
- Check corrections, retractions, supplementary materials and licence terms.

### Design and methods
- Identify study design and whether the design supports descriptive, associational or causal claims.
- Assess sampling frame, selection bias, sample size and representativeness.
- Assess exposure and outcome measurement validity.
- Record confounding, missing data, exclusions and analytical choices.
- Check whether validation is independent, temporally separated and geographically relevant.

### Heat outcome interpretation
Keep these constructs separate:
- Land-surface temperature from satellite thermal observations.
- Near-surface outdoor air temperature.
- Indoor temperature and thermal conditions.
- Personal heat exposure and physiological stress.
- Health outcomes, morbidity and mortality.

One measure does not establish another. A reduction in satellite land-surface temperature alone does not establish a reduction in personal exposure or health risk.

### Transferability and implementation
- Compare climate zone, seasonality, urban morphology, density and land cover.
- Compare population characteristics and vulnerability definitions.
- Compare intervention specification, maintenance, water requirements and implementation scale.
- Record local institutional, land tenure, financing and operational constraints.
- Identify what additional Blantyre evidence is needed before a decision.

### Decision linkage
For each linked decision, record:
- The exact claim or parameter supported.
- The evidence design and strength relevant to that claim.
- Limitations and plausible alternative explanations.
- Whether evidence is descriptive, predictive, associational or causal.
- What local validation or consultation is still required.

## Interpretation safeguards

- Do not average heterogeneous findings without a documented synthesis method.
- Do not interpret publication count as evidence strength.
- Do not treat a model's predictive accuracy as proof of intervention effectiveness.
- Do not convert associations into causal effects.
- Do not report health benefits unless health outcomes were measured with a suitable design.
- Preserve conflicting findings and uncertainty rather than selecting only supportive studies.
- Record negative, null and adverse findings.
- Review records when a new version, correction or retraction appears.

## Current implementation boundary

The API validates record structure, HTTPS URL format, unique IDs, review-date logic and minimum appraisal documentation. The UI exposes methods, scope, source version, linked decisions and reviewer notes. The repository does not yet provide authenticated evidence editing, multi-reviewer approval, immutable audit history, automated DOI resolution or scheduled retraction checks. Do not treat the current read-only register as a complete systematic-review management system.
