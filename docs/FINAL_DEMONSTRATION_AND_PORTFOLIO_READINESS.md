# Final Demonstration and Portfolio Readiness

## A. Executive assessment

**READY FOR LOCAL DEMONSTRATION AND PORTFOLIO PRESENTATION**

The application is suitable for a local research demonstration and portfolio
presentation. It is not ready for public production deployment or scientific
policy use until source validation and evidence approval are completed.

## B. Environment

Backend:

```bash
python -m pip install -e ".[api]"
heatadapt-api
```

Frontend:

```bash
cd web
npm install
npm run dev -- --host 127.0.0.1
```

Verified local endpoints:

- API health: `http://127.0.0.1:8000/health`
- Frontend: `http://127.0.0.1:5173`
- Integrated workspace: `http://127.0.0.1:5173/integrated-indicators`

## C. Browser verification

Browser verification used the integrated browser interface.

Verified:

- Main integrated workspace route loads.
- Navigation exposes the integrated indicators route.
- Indicator selector changes the selected indicator and map legend.
- Planning-area map exposes 26 keyboard-addressable SVG polygons.
- Selecting an area updates the planning-area detail panel.
- Population coverage warning appears below 95%.
- September and October NDVI values and review status are visible.
- WorldCover, OSM and source limitations are visible in the lower indicator
  details.
- The CSV export control is visible and the endpoint returns a 27-line CSV
  response, including the header.
- No browser console errors were observed in the tested interactions.
- No failed API request affected normal use during the integrated workspace
  check.

The browser automation did not capture a native OS download event, but the
browser-side fetch of `/api/v1/integrated-dataset.csv` returned:

- HTTP 200
- `text/csv; charset=utf-8`
- `attachment; filename="blantyre_26_area_integrated_dataset.csv"`
- 27 total lines

## D. API verification

Verified in the live local environment:

- `GET /api/v1/integrated-dataset`: 200
- `GET /api/v1/planning-areas/AFRMWI31531`: 200
- `GET /api/v1/planning-areas/NOT-A-PLANNING-AREA`: 404
- `GET /api/v1/indicator-catalogue`: 200
- `GET /api/v1/indicator-review`: 200
- `GET /api/v1/indicator-readiness`: 200
- `GET /api/v1/integrated-dataset.csv`: 200

The integrated endpoints are public read-only endpoints, consistent with
existing public project and spatial APIs.

## E. Responsive testing

Approximate viewport checks:

- 1280 x 800: no horizontal document overflow
- 768 x 1024: no horizontal document overflow
- 390 x 844: no horizontal document overflow
- Desktop browser view: integrated grid, detail panel and long-page content
  remained usable

The 1280 × 800 browser automation setting was constrained by the embedded
browser panel, which reported a 646 px document width during one capture.
Accordingly, the 1280 × 800 and desktop captures should be read as desktop
layout observations, while 768 × 1024 and 390 × 844 viewport measurements
were direct.

Captured screenshots:

- [Desktop screenshot](/Users/chico/Documents/GitHub/urban-heat-intelligence/docs/screenshots/integrated-indicators-desktop.png)
- [Tablet screenshot](/Users/chico/Documents/GitHub/urban-heat-intelligence/docs/screenshots/integrated-indicators-tablet.png)
- [Mobile screenshot](/Users/chico/Documents/GitHub/urban-heat-intelligence/docs/screenshots/integrated-indicators-mobile.png)
- [Laptop screenshot](/Users/chico/Documents/GitHub/urban-heat-intelligence/docs/screenshots/integrated-indicators-laptop.png)

## F. Accessibility

Verified:

- Main navigation is labeled.
- Indicator selection uses a labeled combobox.
- Map polygons expose accessible button names.
- Map polygons support Enter/Space selection.
- Status and scientific warning text is visible in the document.
- The integrated workspace has headings and semantic detail fields.

Not performed:

- Automated WCAG conformance audit.
- Full screen-reader testing.
- Full keyboard traversal audit.

These remain future verification items.

## G. Performance

The integrated workspace is lazy-loaded.

Final build:

- Integrated workspace chunk: 9.84 KB
- Integrated workspace gzip: 3.11 KB
- Main JavaScript chunk: 890.88 KB
- Main JavaScript gzip: 237.48 KB
- CSS: 109.39 KB

Vite continues to warn that the main chunk exceeds 500 KB. The warning is
explained by the existing application-wide workspace, authentication and
monitoring dependency graph. A future package may route-split existing
workspaces; no broad refactor was performed here.

## H. Scientific integrity

The application preserves:

- WorldPop is modelled population, not census population.
- Sentinel-2 NDVI is spectral greenness.
- September and October are separate single scenes.
- November 2025 is not presented as citywide temporal comparison.
- WorldCover is modelled classification without local validation.
- OSM is volunteered geographic information.
- Zero mapped OSM features are not presented as proof of real-world absence.
- The 26 planning areas are provisional, not official wards.
- All 15 indicators remain `review_required`.
- No composite score or heat-risk ranking is displayed.

## I. Defect register

### MEDIUM: misleading loading notice

The integrated workspace previously showed "Analysis module awaiting
validated inputs" after the integrated data loaded. It was replaced with
"Integrated evidence loaded" and a review-status notice.

### MEDIUM: CSV export control

The integrated workspace now provides an explicit download link and filename.

### MEDIUM: initial bundle size

The 890 KB main chunk remains above 500 KB. The integrated workspace itself
is only 9.84 KB and lazy-loaded. Future route splitting may reduce initial
payload size.

### ACCEPTED: browser native download event

The browser automation did not capture a native OS download event, but the
browser fetch returned HTTP 200 and the correct CSV headers and 27 lines.

### ACCEPTED: browser visual testing

Desktop, tablet and mobile layouts were inspected. A complete automated
cross-browser visual suite was not available.

## J. Test evidence

Focused API tests:

```text
11 passed, 82 deselected
```

Analytical and registry tests:

```text
35 passed
```

Python compilation:

```text
src/heatadapt/api.py
src/heatadapt/indicator_analytical_readiness.py
src/heatadapt/integrated_indicator_registry.py
```

compiled successfully.

Targeted Ruff checks passed for the new readiness and registry modules.

Production build passed.

## K. Remaining future research

- Independent population census validation.
- WorldPop coverage sensitivity.
- Seasonal and atmospheric review of Sentinel-2 observations.
- Independent WorldCover reference validation.
- OSM completeness and positional validation.
- Evidence-based indicator approval.
- Comparison approval and future pairwise analysis.
- Public-production authentication and operational verification.

## L. Final recommendation

**READY FOR LOCAL DEMONSTRATION AND PORTFOLIO PRESENTATION**

**NOT READY FOR PUBLIC PRODUCTION DEPLOYMENT OR SCIENTIFIC POLICY USE**
