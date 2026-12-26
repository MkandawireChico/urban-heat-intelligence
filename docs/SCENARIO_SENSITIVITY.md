# Scenario ranking sensitivity

## Purpose

The scenario workbench compares the ordering of user-entered adaptation options when decision weights change. It is a transparent screening exercise. It does not estimate physical cooling, reduced heat exposure, avoided illness or causal intervention impact.

## Required inputs

Each planning area receives normalised values between 0 and 1 for:

- Heat exposure indicator
- Population exposure indicator
- Social vulnerability indicator
- Evidence confidence

Each intervention option receives:

- Planning area identifier
- Intervention type
- Capital cost and annual maintenance cost
- Assumed benefit potential from 0 to 1
- Feasibility from 0 to 1
- Co-benefit from 0 to 1

The workbench does not source or verify these inputs. Its form captures a source reference, source date or version, and normalisation note for each planning area. It also captures a cost source and rationale for each intervention option. These are analyst-entered declarations, not verified source records. The ranking API ignores provenance metadata when calculating scores. The metadata is preserved with the exact request snapshot when the analysis is attached to a decision record.

## Weighted screening index

For an option in planning area (a), the component values are:

[
x_H = H_a B_o,quad
x_P = P_a B_o,quad
x_V = V_a B_o,quad
x_F = F_o,quad
x_C = C_o
]

The weighted screening index for scenario (s) is:

\[
S_{o,s} =
\frac{
w_{H,s}x_H + w_{P,s}x_P + w_{V,s}x_V +
w_{F,s}x_F + w_{C,s}x_C
}{
w_{H,s}+w_{P,s}+w_{V,s}+w_{F,s}+w_{C,s}
}
\]

All weights must be non-negative and the sum must be greater than zero. The score is a relative screening index under the supplied assumptions. The index is not a physical unit and should not be described as a cooling or health benefit.

## Lifecycle cost

The current simple lifecycle cost is:

[
L_o = K_o + Y M_o
]

Where (K_o) is user-entered capital cost, (M_o) is user-entered annual maintenance cost and (Y) is the selected maintenance period in years.

This is an undiscounted sum. It excludes inflation, discount rates, replacement cycles, water, staffing, land, energy and other operating costs unless the user incorporates them in the supplied inputs. The selected cost unit is user-defined and must be consistent across all options.

## Sensitivity summaries

For each option, the engine reports:

- Rank under each named weighting scenario
- Best and worst rank across supplied scenarios
- Mean rank across supplied scenarios
- Number of scenarios in which the option ranks first
- Scenario-specific screening scores
- Evidence confidence for the planning area

Scenarios are equally counted in the descriptive summary. The top-rank count is not a probability. Mean rank is not a forecast. Users choose the alternative weights; the platform does not assign probabilities to them.

## Interpretation and governance

1. Use at least two substantively different, documented weighting scenarios.
2. Do not present user-entered values as observed measurements.
3. Complete the source, date or version, transformation and rationale fields in the workbench. Retain original source files separately and verify them before decision use.
4. Treat low evidence confidence as a reason for further investigation, not as proof that a place has low priority.
5. Check distributional effects and implementation burdens separately. A high score does not establish equitable outcomes.
6. Confirm land access, water, maintenance, replacement, delivery responsibility and community acceptability before advancing an option.
7. Do not use the ranking as a budget allocation decision without local validation, stakeholder review and a documented decision process.

## Known limitations

The current engine does not yet model uncertainty intervals for input indicators, spatial spillovers, intervention interactions, discounting, budget-constrained portfolio selection or distributional outcomes. Those require additional evidence and separately validated methods.


## Scenario provenance capture

The scenario form records the following contextual metadata alongside the submitted inputs:

- Planning area: source reference or URL, source date or version, and normalisation or transformation note.
- Intervention option: cost source or reference, plus the rationale and limitations for benefit, feasibility and co-benefit assumptions.
- Analysis attachment: the full input payload, provenance declarations, calculated results, analysis run ID and interpretation notice are appended to the selected decision record as a new version.

The provenance fields do not change the scoring formula and do not authenticate a source. A blank or weak reference is not repaired by the application. Decision reviewers must inspect source material, confirm units and transformations, and record unresolved assumptions before treating the scenario as decision evidence.


## API response integrity

The Scenario Workbench validates the response structure before displaying results. It checks the declared scenario count, required identifiers, finite numeric values, per-option scenario rank and score maps, rank ranges, evidence-confidence bounds, top-rank counts, lifecycle costs and duplicate option identifiers.

A malformed or internally inconsistent response is rejected with an error instead of being presented as a valid analysis. This client-side check supplements API schema validation. It does not verify the underlying user-entered measurements, source documents, assumptions or scientific validity of the calculated model.

## Scenario workbench state and decision-link safeguards

The workbench validates decision-register responses before presenting records for attachment. It rejects malformed envelopes, invalid record hashes, mismatched record identifiers, invalid versions and duplicate decision IDs. A successful attachment response must identify the selected decision and advance its version.

A new scenario request invalidates any previously displayed result while the request is in progress. Older responses are ignored when a newer request supersedes them. Resetting the form also invalidates an in-flight response. Editing any planning-area value, intervention assumption, scenario weight or name, maintenance period, or cost unit clears the previous result and its request snapshot. Users must rerun the comparison before exporting or attaching results after changing inputs.

These controls reduce accidental use of stale results and mismatched decision records. They do not replace server-side concurrency controls, authentication, authorisation, or integrated testing.

## Request-to-response reconciliation

Before displaying a scenario response, the workbench compares the returned result with the exact submitted request. It confirms that every submitted option appears once, each option retains its submitted planning-area ID and intervention type, and the response repeats the requested scenario names, maintenance period and cost unit.

For each option, the workbench checks that scenario scores remain within the normalised 0–1 range, the best and worst ranks match the detailed ranks, the mean rank agrees within the API's two-decimal rounding precision, the top-rank count matches the number of first-place results, and lifecycle cost agrees with the submitted capital and maintenance costs within floating-point tolerance. Across each scenario, ranks must form a unique sequence from 1 through the number of submitted options.

These checks detect mismatched, incomplete or internally inconsistent responses. They do not independently reproduce the scoring model or validate the truth of the submitted assumptions.
