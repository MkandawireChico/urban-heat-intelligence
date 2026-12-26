# Phase 2, Prompt 2: Environment and dependency review

Date: 26 December 2026
Branch: `redesign/blue-interface-foundation`

## Changes made

1. Removed the duplicate `heatadapt.monitoring_import` import from `src/heatadapt/api.py`.
2. Changed the web CI install command in `.github/workflows/web.yml` from `npm install` to `npm ci`. The repository has a committed npm lockfile, so CI now installs from the lockfile rather than resolving fresh versions.

Commits:
- API import cleanup: `ce2ea459385e7b92804ef1bfe74ce7a3375c866a`
- Web CI lockfile install: `5c52a3c53d8db4e531f3d6911b8fa4e35d7e2f3b`

## Dependency review

### Python

- `pyproject.toml` declares Python `>=3.11`.
- CI selects Python 3.11.
- CI installs editable project extras `[dev,geo]`.
- Development and geospatial requirements use lower/upper version ranges, not exact pins.
- No Python lockfile or constraints file is present in the repository.

This means Python dependency resolution is not fully reproducible across dates. Do not invent exact pins without a verified environment and successful test run. Prompt 3 should first capture a successful Python 3.11 resolution, then decide whether to add a constraints or lock strategy.

### Web

- Node CI uses Node 22.
- `web/package-lock.json` uses lockfile version 3.
- The root lockfile package entries match the dependency declarations in `web/package.json`.
- CI now uses `npm ci`.

The repository's web dependencies are locked. A successful install, type check and build have not yet been demonstrated.

## CI evidence

Pushes associated with both commits triggered Python and web workflows. All four run records completed with failure, but GitHub returned no job step details. The jobs had `steps: null`; job log retrieval was unavailable in the prior runs. These records do not identify a package-resolution, test, lint, type-check or build failure.

No local checkout or executable project environment was available during this remote repository operation. Therefore pytest, Ruff, mypy, npm ci, TypeScript and Vite build were not run locally and are not claimed as passing.

## Remaining work

- Obtain usable CI runner logs or run the commands in a real checkout.
- Resolve and record the Python 3.11 dependency set before introducing exact constraints.
- Run Python checks in order: install, focused governance tests, full pytest, Ruff and mypy.
- Run web checks in order: npm ci, typecheck and production build.
- Confirm Python 3.14 support separately before advertising it as a tested runtime. The declared minimum is 3.11, while CI currently tests 3.11 only.

## Disposition

Prompt 2 source and workflow changes are committed to the redesign branch. No merge or deployment was performed.
