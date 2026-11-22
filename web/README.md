# Urban Heat Intelligence web application

This is the React + TypeScript application layer for the Urban Heat Intelligence platform.

## Run locally

From this directory:

```bash
npm install
npm run dev
```

Open the local URL printed by Vite (normally http://localhost:5173).

## Quality checks

```bash
npm run typecheck
npm run build
```

## Current implementation status

The first application foundation includes responsive navigation, a Blantyre overview dashboard, reusable status and metric patterns, data-readiness reporting, and initial workspaces for heat exposure, population, wards, adaptation options, scenario analysis, equity, evidence, data sources and methodology.

The UI deliberately shows unavailable values until validated data is connected. The map panel is a clearly labelled placeholder. It does not draw fictional ward boundaries or imply that heat or population layers have been loaded.

The Python geospatial package remains the source of truth for data intake and processing. The web application will consume validated outputs through a documented API in a later integration phase.
