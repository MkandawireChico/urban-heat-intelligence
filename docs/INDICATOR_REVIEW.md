# Indicator selection and review framework

The review engine provides a documented screening gate for each area-level indicator before a planning profile is used in analytical comparisons. It does not independently verify source quality and does not turn reviewer judgement into a statistical score.

## Ten review criteria

| Criterion | Review question |
|---|---|
| Source authority | Are the source, custodian, authority, licence and version documented? |
| Construct validity | Does the measure represent the stated concept without overclaiming? |
| Geographic allocation | Is the method assigning values to areas defensible and reproducible? |
| Temporal relevance | Does the reference period fit the planning decision? |
| Denominator integrity | Are numerator, denominator, eligibility and zero/missing rules explicit? |
| Privacy and ethics | Have disclosure, consent and sensitive-data risks been reviewed? |
| Uncertainty and missingness | Are uncertainty, coverage and missingness documented? |
| Representativeness | Are sampling, coverage and exclusions assessed? |
| Transferability | Are context differences and geographic transfer limits documented? |
| Decision relevance | Does the indicator inform a defined planning question without implying causality? |

## Verdicts and outcomes

Each criterion receives one verdict:

- `pass`: notes and an evidence reference are required.
- `concern`: explanatory notes are required and approval is withheld.
- `fail`: explanatory notes are required.
- `not_assessed`: no evidence-backed conclusion has been reached.

Failure of a critical criterion (source authority, construct validity, geographic allocation, denominator integrity, or privacy and ethics) rejects the indicator for the profile version under review. Any concern, non-critical failure, unassessed criterion, or missing reviewer/date leaves the indicator in `review_required`. Only a complete set of passes with a named reviewer, non-future ISO review date and non-empty overall rationale receives `approved_for_screening`.

Approval is not scientific validation, policy endorsement, permission to publish sensitive data, or proof that indicators from different years are comparable.

## Review manifest

The review JSON references the exact compiled profile using its SHA-256 checksum. Each review identifies an indicator, reviewer, review date, rationale and criterion-level verdicts. Evidence references should point to source documentation, appraisal notes, data dictionaries, ethics determinations or other retained review artefacts. Keep those artefacts under the project's access and retention controls.

Example structure:

```json
{
  "schema_version": "1.0",
  "profile_sha256": "REPLACE_WITH_64_CHARACTER_PROFILE_SHA256",
  "reviews": [
    {
      "indicator_id": "ward_heat_indicator",
      "reviewer": "Reviewer role or accountable name",
      "review_date": "2026-11-23",
      "rationale": "Brief overall assessment.",
      "criteria": {
        "source_authority": {
          "verdict": "pass",
          "evidence_reference": "source-register#record-01",
          "notes": "Custodian, licence and version are documented."
        }
      }
    }
  ]
}
```

Omitted criteria remain not assessed. The example date is illustrative and must be replaced with the actual review date.

## Command

```bash
heatadapt-review-indicators \
  reports/heat-vulnerability-profile.json \
  indicator-review.json \
  --output reports/indicator-review-assessment.json
```

The output preserves every criterion verdict, note and evidence reference, lists missing/concern/fail criteria, and summarises indicator-level outcomes. Existing output files are protected from accidental overwrite.

## Safeguards

- The review manifest checksum binds the assessment to one exact profile file.
- Review IDs must match indicators in the profile and be unique.
- A pass requires both notes and an evidence reference.
- A reviewer and review date are required for screening approval.
- Future review dates are rejected.
- No review result is automatically written back to the source indicator profile.
- No composite score, ward ranking or intervention recommendation is generated.
- Area-level proxies do not establish individual characteristics.
- Social vulnerability indicators require careful ethical, privacy and contextual review.
