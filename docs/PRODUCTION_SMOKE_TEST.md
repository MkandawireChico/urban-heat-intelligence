# Production smoke test

The read-only smoke test checks the deployed API and, optionally, the frontend. It verifies service responses and stable response fields. It does not create records, alter data, validate analytical outputs or certify production readiness.

## Run

From the repository root:

```bash
python scripts/production_smoke_test.py
```

Check the deployed frontend as well:

```bash
python scripts/production_smoke_test.py --frontend-url https://urban-heat-intelligence-chico-mkandawires-projects.vercel.app
```

Check the database connection separately:

```bash
python scripts/production_smoke_test.py --check-database
```

The database option calls the existing read-only `/health/database` endpoint. It checks connectivity and the expected application schema. It does not test record persistence or audit-history durability.

Use a different API deployment when needed:

```bash
python scripts/production_smoke_test.py --api-base https://your-api.example.com --frontend-url https://your-frontend.example.com
```

## Checks

- `/health`: API process responds with the expected service identity.
- `/api/v1/project`: project identity and scientific notice are present.
- `/api/v1/datasets`: the source register returns a non-empty array with required metadata.
- `/api/v1/data-readiness`: readiness counts and source items are structurally consistent.
- `/api/v1/boundary`: boundary endpoint responds with a recognised state. A missing or invalid boundary is reported as a warning, not a successful spatial-data check.
- Optional frontend request: deployed frontend returns a successful HTTP response.
- Optional database request: database health endpoint confirms connectivity to schema `uhi`.

## Exit behaviour

- Exit code `0`: all checked endpoints responded and their response contracts passed. Boundary availability warnings are permitted.
- Exit code `1`: at least one endpoint failed, returned invalid JSON or violated its response contract.

A passing smoke test confirms basic service availability only. It does not establish that user workflows persist data, that authentication is configured, or that Blantyre datasets are scientifically approved.
