# Equity assessment engine

The API calculation endpoint implements the seven candidate metrics in the equity metric specification. It accepts explicitly supplied numerator and denominator values; it does not retrieve, spatially join, validate or persist source files.

## Endpoint

POST /api/v1/equity/metrics/calculate

Supported IDs:
- EQ-01 population coverage
- EQ-02 modelled benefit incidence
- EQ-03 need-allocation ratio
- EQ-04 access gap between two declared groups
- EQ-05 cost burden share
- EQ-06 participation coverage
- EQ-07 maintenance burden distribution

Every request records source IDs and versions, geography, boundary version and reference period. The caller must declare that quality, privacy and spatial-temporal compatibility checks passed. These declarations are not independently verified by this endpoint.

## Output states

- blocked_missing_data: required provenance or values are absent.
- blocked_quality_gate: one or more declared review gates have not passed.
- not_calculable: denominators or arithmetic preconditions are invalid.
- calculated_provisional: arithmetic completed; independent review is still required.

A missing or zero denominator never produces a zero metric. EQ-03 is a ratio of shares and is not constrained to 0..1. EQ-04 returns the difference between two coverage proportions and may be negative.

The endpoint does not calculate a composite equity score, infer individual characteristics, establish realised benefits, or generate ward rankings. No Blantyre metric is calculated until real inputs pass the required review.
