# Intervention feasibility and lifecycle-cost assessment

## Purpose

The feasibility engine structures site-specific checks before an adaptation option enters scenario planning. It does not assign local feasibility from a generic intervention catalogue. Each assessment refers to a specific intervention, site, geography and boundary version.

## Required criteria

Each criterion receives one verdict:

- `verified`: evidence was reviewed and supports the stated condition.
- `partial`: evidence identifies a condition that is only partly met.
- `unverified`: the condition has not been established.
- `failed`: evidence shows the condition is not met.
- `not_applicable`: the assessor gives a written justification.

The eight criteria are land access and permission, water supply, maintenance capacity, delivery responsibility, infrastructure and safety, community acceptance, environmental suitability, and equity safeguards.

Verified, partial and failed verdicts require an evidence reference. A criterion omitted from the manifest is returned as unverified. A failed criterion produces `not_feasible`. Partial, unverified, not-applicable or missing criteria require further review. Only complete verified criteria and a complete lifecycle-cost schedule produce `feasible_for_review`.

The status is a screening result. It is not a construction permit, funding decision, procurement approval or proof of delivery capacity.

## Lifecycle cost model

The operator supplies a cost unit and planning horizon from 1 to 50 years. The categories are:

- One-time: installation, land and access, replacement.
- Annual: maintenance, water and operations, staffing, monitoring.

The known subtotal is:

`installation + land/access + replacement + years × (maintenance + water/operations + staffing + monitoring)`

Each amount is a non-negative number or `null`. Null means unknown, not zero. If any category is unknown, the output reports an incomplete known subtotal and cannot receive the fully reviewable status. The model is undiscounted and does not automatically add inflation, contingency, financing, residual value or unlisted costs. Analysts must avoid double-counting costs already included in another category.

## Manifest example

```json
{
  "schema_version": "1.0",
  "assessment_id": "FA-001",
  "intervention_id": "urban-tree-canopy",
  "site_id": "SITE-001",
  "geography": "Blantyre, Malawi",
  "boundary_version": "boundary-version-under-review",
  "lifecycle_years": 10,
  "cost_unit": "MWK",
  "criteria": [
    {
      "criterion_id": "land_access",
      "verdict": "verified",
      "rationale": "Written permission reviewed for the proposed site",
      "evidence_reference": "document-register:LAND-01"
    }
  ],
  "lifecycle_costs": {
    "installation": null,
    "annual_maintenance": null,
    "water_and_operations": null,
    "staffing": null,
    "replacement": null,
    "land_and_access": null,
    "monitoring": null
  }
}
```

The example is an incomplete template, not a Blantyre assessment or cost estimate.

## CLI and API

```bash
heatadapt-assess-intervention-feasibility feasibility-manifest.json \
  --output reports/feasibility-assessment.json
```

API: `POST /api/v1/interventions/feasibility-assess` with a JSON body containing the manifest under `manifest`.

## Governance and limits

Evidence references are identifiers supplied by the assessor. The engine does not retrieve, inspect or authenticate referenced documents. Reviewers must check source authority, dates, scope and permission. The engine does not estimate cooling, exposure reduction, health outcomes, project benefits, engineering safety or community consent. These require separate evidence and responsible professional review.

Feasibility assessments are not automatically passed into scenario rankings or decision approvals. Keep each assessment versioned with its underlying evidence and site conditions.
