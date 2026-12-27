# Technical architecture

## Design goals

- Reproducible analysis with explicit data lineage.
- Separate data ingestion, geospatial processing, decision logic, API, and presentation.
- Keep the decision engine testable without downloading large spatial datasets.
- Make assumptions configurable and visible.
- Avoid coupling scientific calculations to frontend components.

## Planned components

### Data catalogue and provenance

A registry of input datasets with source, licence, spatial and temporal coverage, resolution, processing steps, known limitations, and retrieval date.

### Evidence governance

The evidence register stores traceable source metadata, study methods, limitations, spatial and temporal scope, review status, Blantyre relevance and linked decisions. Source quality and local transferability are separate judgements. The initial register is empty until original sources are inspected. API validation enforces unique IDs, HTTPS URLs and minimum documentation for appraised records; it does not verify source authenticity or certify evidence quality.

### Data quality governance

A metadata-led quality assessment module evaluates submitted file identity and independent validation summaries. It reports each check separately and returns either a hold or a manual-review gate. It does not receive file bytes, recompute checksums, inspect raster/vector contents, persist reports or promote catalogue states. File-aware verification remains a distinct pipeline stage and must record reproducible tool versions, parameters and input/output hashes.

### Geospatial pipeline

The initial input layer is implemented. A JSON catalogue records each dataset's provider, source URL, licence, spatial and temporal coverage, intended use, limitations and acquisition status. A validator rejects incomplete records and duplicate identifiers.

A dependency-light GeoJSON validator checks Polygon and MultiPolygon FeatureCollections, WGS84 coordinate ranges, non-empty geometries and closed linear rings. It reports feature counts, geometry types and bounds. This is a structural check only. It does not establish administrative authority, topology, positional accuracy or completeness.

GeoPandas and Rasterio are optional dependencies. Python 3.11 compatibility is retained by constraining Rasterio below 1.5; the base package does not install the geospatial stack. Candidate later tools include Xarray, Rioxarray and DuckDB. Final choices depend on source formats and deployment constraints.


The first pixel-level processing helpers are implemented in `heatadapt.landsat`. They apply the documented Landsat Collection 2 surface-temperature scale and offset, mask selected QA_PIXEL conditions and optionally mask saturated pixels. A normalized-difference helper supports pre-scaled reflectance inputs. Raster I/O, compositing and reprojection remain separate future stages.

### Decision engine

A pure Python package will represent candidate interventions and planning areas, calculate transparent screening indicators, apply explicit budget and feasibility constraints, compare alternative equity and cost assumptions, and report why a candidate was ranked or excluded.

The first implementation is deliberately data-agnostic. It does not pretend to estimate physical cooling effects from unvalidated proxies.

### API and interface

A first read-only FastAPI service is implemented in `heatadapt.api`. It exposes project metadata, the dataset provenance register and acquisition-readiness summaries. The service does not expose unvalidated heat measurements, population totals, ward rankings or intervention benefits.

A React + TypeScript application foundation is implemented under `web/`. It provides responsive navigation, a Blantyre overview dashboard, API-connected data-readiness panels, a provenance-rich searchable dataset register, a source-backed ward inventory, an intervention reference library, a user-input scenario ranking workbench with weight sensitivity summaries, and initial workspaces for heat exposure, population, equity, evidence and methodology. The spatial API now exposes a provenance-aware boundary contract with missing, invalid and available states. It returns GeoJSON only after structural validation. The React dashboard renders validated Polygon and MultiPolygon ward geometry as an SVG layer when a local boundary file is configured. The current World Bank boundary is explicitly provisional; no raster, heat or population layers are rendered.

### Quality and reproducibility

- Pytest for unit and integration tests.
- Ruff for linting and formatting.
- Type hints for core interfaces.
- GitHub Actions for automated checks.
- Versioned configuration and generated reports.

## Initial repository layout

```text
.
├── data/
│   ├── catalogue.json
│   └── README.md
├── docs/
├── src/
│   └── heatadapt/
├── tests/
├── pyproject.toml
├── README.md
└── .gitignore
```

## Development sequence

1. Research scope, data inventory, and scientific safeguards.
2. Transparent decision-engine primitives and tests.
3. Dataset provenance register and boundary intake validation.
4. Confirm an authoritative Blantyre study boundary and analysis units.
5. Acquire and quality-check source datasets.
6. Geospatial indicator pipeline.
7. Scenario and uncertainty analysis.
8. API and map interface.
9. Local review, validation, and deployment.


### Equity assessment and decision traceability

The equity assessment is governed by explicit metric definitions, population denominators, source and spatial compatibility gates, privacy checks and review states. No equity metric is calculated from missing or unverified inputs. Composite equity scoring is deferred. The decision traceability protocol links evidence and data versions, assumptions, methods, constraints, equity review, uncertainty, exclusions, accountable decisions and monitoring. A JSON Schema defines the machine-readable decision-log contract. These additions are protocol and schema foundations; runtime API persistence and interface workflows are future work.


### WorldPop population surface aggregation

The WorldPop zonal aggregation path is implemented in `heatadapt.zonal`. It reads each planning polygon using a bounded raster window, applies the cell-centre inclusion rule, excludes NoData and non-finite cells, retains valid zero-valued cells and sums people-per-cell estimates. Output records include valid-cell coverage, population summaries and SHA-256 identities for the raster and optional boundary input. When an acquisition sidecar is supplied, its raster checksum and population-layer declaration are checked, and the supplied boundary checksum must match the sidecar.

This path is distinct from generic indicator zonal summaries. It enforces the expected WorldPop single-band floating-point EPSG:4326 grid and does not reproject or resample population pixels. The command-line report is a reproducible screening output. It does not prove polygon authority, resolve overlaps, allocate partial pixels or turn modelled estimates into census counts. No ward-level population outputs are committed because no validated Blantyre population raster and approved ward boundary have been ingested.


## Dataset object storage

The deployed API and web application use Supabase project `project_curious`. Spatial source and derived files are stored in the private `uhi-datasets` Storage bucket rather than on the Render service filesystem, which is ephemeral on the current service plan.

The bucket separates administrator-only `incoming/` objects from read-only `published/` objects. Storage row-level security checks the trusted `app_metadata.heatadapt_roles` claim for platform-administrator writes. Anonymous read access is restricted to the `published/` prefix. The browser uses the signed-in Supabase session and publishable key; service-role credentials must never enter frontend code.

The current Free plan limits storage to 1 GB and individual uploads to 50 MB. The administrator interface applies a 45 MB file cap. Full original satellite scenes therefore remain in their source archives. The application storage is intended for compact study-area clips, validated boundaries and map-ready derivatives.

See [Dataset storage and publication](DATA_STORAGE_AND_PUBLICATION.md) for object paths, upload workflow, access policy and current limitations. The API now resolves the configured published boundary, integrated-indicator, Sentinel-2, WorldCover and OSM JSON/GeoJSON products from Supabase Storage when local files are absent. Retrieved files are cached temporarily on Render and revalidated by the existing provenance checks. Automatic provenance-register updates, raw GeoTIFF tile serving and dataset manifests remain separate tasks.
