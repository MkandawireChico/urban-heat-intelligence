# Uncertainty-aware intervention portfolio stress testing

The stress-test engine reruns the constrained portfolio enumerator under
multiple named, analyst-declared scenarios. It supports changes to available
budget, lifecycle costs, benefit assumptions, feasibility conditions and
geographic constraints.

## Scenario assumptions

Each scenario has a unique ID and optional factors:
- `budget_factor`: multiplies the base budget.
- `cost_factor`: multiplies every candidate lifecycle cost.
- `benefit_factor`: scales each benefit score, capped at 1.
- `feasibility_overrides`: candidates placed back into review-required status.
- `constraints`: explicit overrides to minimum ward coverage, maximum
  interventions per ward and maximum ward budget share.

Factors default to 1.0 when omitted. These are deterministic stress
assumptions, not distributions or forecasts. At least two scenarios are
required. Each scenario runs through the same feasibility and portfolio
screening gates as the base optimiser.

## Outputs

For each scenario the report contains the adjusted assumptions, budget,
feasible portfolio count, Pareto frontier and excluded candidates. The
cross-scenario recurrence table shows how often each exact portfolio appears
on a scenario frontier.

A recurrence fraction is a count of declared scenarios, not a probability or
confidence estimate. A recurring portfolio is not automatically equitable,
optimal, feasible in practice or approved for delivery.

## Command

```bash
heatadapt-stress-test-portfolios portfolio-stress-request.json \
  --output reports/portfolio-stress.json
```

The request is described in
`schemas/intervention-portfolio-stress.schema.json`. Existing output files
are protected. The engine does not fetch measurements, infer uncertainty
distributions, model interaction or spatial spillovers, approve decisions or
modify the decision register.
