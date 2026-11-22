# Equity metric calculation specification

This specification defines the contract for future quantitative equity calculations. It does not implement calculations or assert that required Blantyre data is available.

## Common calculation contract

Every metric request must declare metric ID and version; decision question and intervention type; numerator and denominator definitions; unit and reference period; population/group definition and eligibility rule; analysis geography and boundary version; source dataset IDs and versions; spatial allocation or aggregation method; missing-data policy; uncertainty method; privacy review status; reviewer and approval state.

A calculation must fail closed when a required field, source gate or denominator is missing. Never substitute zero for missing data.

## Candidate metric catalogue

| Metric ID | Name | Calculation | Main risk |
|---|---|---|---|
| EQ-01 | Population coverage | Eligible population meeting declared access rule / eligible population | Proximity may overstate usable access |
| EQ-02 | Benefit incidence | Modelled benefit allocated to group / modelled benefit total | Benefit model may lack local validation |
| EQ-03 | Need-allocation ratio | Resource share for group / validated need share | Sensitive to need definition and zero denominators |
| EQ-04 | Access gap | Coverage rate A minus coverage rate B | Group comparability and small samples |
| EQ-05 | Cost burden share | Direct or monetised burden by group / total burden | Non-monetary burdens may be omitted |
| EQ-06 | Participation coverage | Participants represented / defined eligible stakeholder set | Attendance is not influence or consent |
| EQ-07 | Maintenance burden distribution | Assigned maintenance hours or cost by responsible group | Unpaid work may be unrecorded |

## Required validation

- Denominator greater than zero and independently checked.
- Numerator is a subset of the declared denominator where required.
- Units match and conversions are explicit.
- No double counting across overlapping service areas.
- Spatial joins report unmatched and multiply matched records.
- Population surfaces are not summed across overlapping boundaries without a defined allocation method.
- Group definitions are stable across compared periods.
- Small-cell disclosure risk is assessed.
- Sensitivity to access threshold and spatial resolution is reported.
- Source hashes and calculation parameters are retained.

## Special cases

### Zero denominators

Return a not-calculable state with a reason. Never return zero coverage or zero inequality when the denominator is absent or zero.

### Missing groups

Report unavailable group data. Do not infer group membership from neighbourhood characteristics.

### Overlapping catchments

A person or population cell served by multiple facilities must not be counted repeatedly unless the metric explicitly measures overlapping service availability.

### Modelled benefit

Label the result modelled benefit incidence. Do not call it observed or realised benefit. If the model is not validated locally, do not use the metric for a policy-facing ranking.

### Composite indices

A composite equity index is deferred. Any future composite requires a published theory of change, indicator rationale, normalisation, weights, directionality, missing-data policy, sensitivity analysis and stakeholder review. Individual component measures must remain visible.

## Output states

- not_assessed: no calculation has been attempted;
- blocked_missing_data: required input is unavailable;
- blocked_quality_gate: one or more source checks failed or remain pending;
- not_calculable: mathematical preconditions are not met;
- calculated_provisional: structural checks passed but substantive review is pending;
- reviewed: a named reviewer accepted the specified method and inputs for the declared use.

A reviewed status is scoped to a use case and version. It is not universal certification.
