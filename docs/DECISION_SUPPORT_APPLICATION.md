# Urban Heat Intelligence Decision-Support Application

## Architecture

The application uses FastAPI for read-only project and spatial APIs and React
with Vite for the frontend. Existing workspaces remain authoritative for
dataset, OSM, WorldCover, vegetation, ward and intervention workflows.

Package 3 adds a dedicated integrated-indicator workspace instead of creating
a separate analytical engine.

## API endpoints

- `GET /api/v1/integrated-dataset`
- `GET /api/v1/planning-areas/{area_id}`
- `GET /api/v1/indicator-catalogue`
- `GET /api/v1/indicator-review`
- `GET /api/v1/indicator-readiness`
- `GET /api/v1/integrated-dataset.csv`

All integrated endpoints validate the JSON shape and 26 unique `ID_` keys.
The dataset and catalogue remain review-required. The API returns no composite
score or heat-vulnerability ranking.

## Frontend routes

- `/integrated-indicators`
- Existing `/`, `/heat-exposure`, `/population`, `/wards`, `/evidence`,
  `/methodology`, `/data` and adaptation routes remain available.

The integrated workspace provides:

- a planning-area choropleth,
- indicator selection,
- selected-area detail,
- mapped indicator coverage labels,
- review status,
- missing-value handling,
- comparison eligibility,
- source and scientific limitations.

The page is read-only and does not mark any indicator as approved. The CSV
export is available from the same workspace and preserves the 26-area
integrated data with missing values blank in the CSV.

## Data flow

The integrated dataset is joined once in `planning_area_integration.py`.
The indicator registry creates source-specific CSVs and a checksum-bound
manifest. `indicator_profile.py` creates the profile and `indicator_review.py`
creates the review report. The analytical-readiness report describes
technical, scientific and comparison readiness without a numerical score.

## Scientific safeguards

The application:

- does not replace missing values with zero;
- does not treat WorldPop estimates as census counts;
- does not treat NDVI as canopy, shade or cooling;
- does not treat WorldCover as locally validated ground truth;
- does not treat OSM mappings as complete infrastructure;
- does not call provisional planning areas official census wards;
- does not expose unapproved comparisons as validated conclusions;
- does not calculate composite heat-risk or vulnerability scores.

## Local development

Backend:

```bash
heatadapt-api
```

Frontend:

```bash
cd web
npm install
npm run dev
```

Build:

```bash
cd web
npm run build
```
