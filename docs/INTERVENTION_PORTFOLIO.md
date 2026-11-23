# Intervention portfolio optimisation

The portfolio engine enumerates combinations of intervention candidates under
an explicit budget and analyst-declared geographic constraints. It reports
feasible combinations and a Pareto frontier rather than selecting a single
winner.

## Eligibility

A candidate is eligible only when its feasibility assessment status is
`feasible_for_review` and its separate screening status is
`approved_for_portfolio_screening`. The first status is not project approval.
The second is an accountable gate supplied by the analyst and must be backed
by the project's review process. Each candidate needs a lifecycle cost in one
common declared cost unit, a 0-to-1 screening benefit assumption and an
evidence reference.

## Constraints

The request declares the total budget, minimum number of distinct areas,
maximum number of options per area and maximum share of total portfolio cost
allocated to any one area. Defaults are used only for the two count constraints
and budget share in the Python function; operational requests should set all
three explicitly. No hidden budget, cost horizon or equity threshold is
inferred.

## Outputs

The engine reports all feasible portfolio counts and a Pareto frontier
non-dominated on summed screening benefit and lifecycle cost. It also reports
area coverage, budget remaining, utilisation and area cost shares. A Pareto
frontier presents trade-offs; it does not identify a universal optimum.

Exact enumeration is limited to 18 eligible candidates to keep runtime bounded.
The output does not model interactions, diminishing returns, spatial overlap,
benefit displacement or uncertainty distributions. Summed benefit assumes
additivity and is only a screening assumption. The geographic constraints are
not a complete equity assessment and do not replace benefit-incidence,
participation or burden analysis.

## Command

```bash
heatadapt-optimise-portfolios portfolio-request.json \
  --output reports/portfolio-options.json
```

The JSON request structure is specified in
`schemas/intervention-portfolio-request.schema.json`. The engine never
overwrites an existing output. It does not fetch local data, approve projects,
change the decision register or promote candidates automatically.
