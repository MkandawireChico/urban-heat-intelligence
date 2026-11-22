# API service

The FastAPI service exposes read-only project metadata and the dataset catalogue. It is the first contract between the Python geospatial package and the React application.

## Local setup

Install the API and development dependencies from the repository root:

```bash
python -m pip install -e ".[dev,api]"
heatadapt-api
```

The local service listens on `http://127.0.0.1:8000`. Interactive API documentation is available at `/docs`.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Service health only |
| GET | `/api/v1/project` | Project identity and scientific notice |
| GET | `/api/v1/datasets` | Full dataset provenance register |
| GET | `/api/v1/data-readiness` | Acquisition-status summary and source-level readiness notes |

## Data semantics

Catalogue status describes source acquisition and review state. A downloaded dataset is not automatically verified, authoritative, complete, or suitable for a specific analysis. The readiness endpoint preserves that distinction.

The service does not return heat measurements, population totals, ward rankings, cooling benefits, or health outcomes. Those endpoints will be added only after reproducible processing and validation workflows produce the required outputs.

## CORS

The default development origin is `http://localhost:5173`. Set `HEATADAPT_CORS_ORIGINS` to a comma-separated allowlist when using another frontend origin. Credentials and non-GET methods are disabled.
