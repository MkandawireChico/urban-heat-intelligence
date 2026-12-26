# Package 4 Final Delivery Audit

## Executive assessment

The project is suitable for a local demonstration and portfolio presentation
after the remaining evidence-gap and browser-visual limitations are stated.
It is not ready for public production deployment or scientific policy use.

## Integrated API audit

The six new endpoints are public read-only endpoints, consistent with the
existing public project, boundary, vegetation, WorldCover and OSM APIs. They
do not expose filesystem paths, secrets or write operations.

| Endpoint | Audit result |
|---|---|
| `/api/v1/integrated-dataset` | 26 unique records; JSON and source checksums validated |
| `/api/v1/planning-areas/{area_id}` | Exact ID lookup; unknown IDs return 404 |
| `/api/v1/indicator-catalogue` | 15 unique indicator definitions; review statuses preserved |
| `/api/v1/indicator-review` | 15 review items; profile snapshot checksum enforced |
| `/api/v1/indicator-readiness` | 15 audits and 26 areas; source checksum provenance enforced |
| `/api/v1/integrated-dataset.csv` | 113 stable columns; 26 rows; nested values serialized safely |

## Data integrity

- Integrated JSON and CSV contain 26 records and 26 unique `ID_` values.
- JSON and CSV planning-area ID sets match.
- The integrated CSV SHA-256 matches the registry execution report.
- Profile, review and readiness report counts reconcile.
- Blank CSV cells represent missing category observations and are not coerced
  to zero.
- No non-finite numeric values were found in the integrated CSV.

## Source evidence

- WorldPop: 13 of 26 planning areas are below 95% valid-pixel coverage.
- September NDVI: 25 of 26 planning areas meet 95% coverage.
- October NDVI: 26 of 26 planning areas meet 95% coverage.
- WorldCover: 100% valid classified-pixel coverage and 11 ESA legend keys.
- OSM: completeness and positional accuracy remain unverified.

## Scientific safeguards

The application retains these distinctions:

- WorldPop is modelled population, not census population.
- NDVI is spectral greenness, not canopy, shade or cooling.
- September and October are separate single scenes.
- WorldCover is modelled classification, not local ground truth.
- OSM is volunteered geographic information.
- The 26 planning areas are provisional, not official wards.
- None of the 15 indicators is approved for screening.

## Frontend

The `/integrated-indicators` route uses:

- a planning-area selector/map;
- indicator selection;
- selected-area detail;
- missing-value and coverage warnings;
- review and readiness warnings;
- source and scientific limitations.

The workspace is lazy-loaded. The initial bundle remains above 500 KB because
the existing application is a large single bundle with several workspaces,
authentication and monitoring dependencies. Further optimization is optional
and should be route-level rather than broad refactoring.

## Verification

- Focused integrated API tests passed.
- Registry, profile, review and readiness tests passed.
- Frontend production build passed.
- Targeted Ruff checks passed for the new readiness/registry modules.
- Browser-based visual testing was not available in the audit environment.

## Release classification

**READY FOR LOCAL DEMONSTRATION**

**READY FOR PORTFOLIO PRESENTATION**

**NOT READY FOR PUBLIC PRODUCTION DEPLOYMENT**

Public production use requires independent source validation, access-control
review, operational testing and explicit approval workflows.
