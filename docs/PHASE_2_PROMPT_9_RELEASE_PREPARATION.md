# Phase 2 Prompt 9: Release preparation and deployment configuration

Date: 2026-12-26
Branch: redesign/blue-interface-foundation
Reviewed commit: a2bea7bc37d4ad31d4423ea5c4e664b1bfa63651

## Release decision

Status: NOT READY FOR PRODUCTION RELEASE.

The branch is suitable for continued integration and controlled staging verification only. This is not a deployment approval. No deployment, merge, migration, secret update or production configuration change was performed.

## CI evidence

The push of commit a2bea7bc37d4ad31d4423ea5c4e664b1bfa63651 triggered:
- Web application run 51974552612: failed.
- Python checks run 51974552580: failed.

GitHub returned job records without step details or downloadable log URLs. The failing commands and root causes are therefore unknown. Do not infer dependency, code, infrastructure or configuration causes from the failure status alone. No passing test or build is claimed.

The repository also contains several manual workflow_dispatch safeguards for analytical screening, acquisition, Landsat processing and population screening. Their manual trigger configuration is documented as an intentional validation pause. They still require coordinated execution and evidence capture before release.

## Pull request and branch state

Pull request #21 remains open and draft, with no merge recorded. The redesign branch was previously measured at 161 commits ahead and zero behind the delivery branch after Prompt 8. Recheck the compare immediately before any merge decision. This phase does not approve merging.

## Deployment architecture and required configuration

The existing project record identifies Vercel for the frontend, Render for FastAPI and Supabase PostgreSQL for persistence. The current repository tree has no checked-in Render or Vercel deployment manifest. Hosting build settings, root directories, start commands, persistent disks, environment scopes and domain bindings must be verified in the provider dashboards rather than inferred from source.

### Frontend build

- Working directory: web/
- Runtime: Node.js 22 in CI.
- Install: npm ci, using web/package-lock.json.
- Type check: npm run typecheck.
- Build: npm run build (TypeScript then Vite).
- Required browser configuration: VITE_SUPABASE_URL, VITE_SUPABASE_PUBLISHABLE_KEY, VITE_API_BASE_URL.
- The checked-in web/.env.example uses a Supabase publishable key. Publishable keys are intended for browser use and are not service-role secrets. Confirm the live project's publishable key and URL match the target environment.
- VITE_API_BASE_URL must resolve to the deployed API origin in production. Empty value relies on same-origin routing and must not be assumed correct for a separately hosted API.
- No Supabase service-role key, database URL or server credential belongs in VITE_* variables or the browser bundle.

### API service

- Python requirement: >=3.11. CI targets Python 3.11.
- Install: python -m pip install -e ".[api]" for runtime, and ".[dev,geo]" for the full verification suite.
- Start command: heatadapt-api, as documented in README and API setup instructions.
- Configure HEATADAPT_CORS_ORIGINS with the exact production frontend origin(s), comma-separated. Do not use wildcard origins.
- Configure HEATADAPT_SUPABASE_URL and HEATADAPT_SUPABASE_SERVICE_ROLE_KEY server-side only where administrative Auth operations require them.
- Configure DATABASE_URL with the restricted application database role. Do not use a superuser or service-role database credential for routine API traffic.
- Configure HEATADAPT_INTAKE_DIR to a persistent, access-controlled directory if uploaded artifacts or review files must survive restarts.

### Spatial and analytical files

The API supports explicit path configuration for the boundary, integrated dataset, indicator profile/review/readiness, vegetation, WorldCover, OSM and analytical-screening reports. The variables found in source include:
- HEATADAPT_BOUNDARY_GEOJSON
- HEATADAPT_INTEGRATED_DATASET_PATH
- HEATADAPT_INDICATOR_PROFILE_PATH
- HEATADAPT_INDICATOR_REVIEW_PATH
- HEATADAPT_INDICATOR_READINESS_PATH
- HEATADAPT_VEGETATION_INDICATORS_PATH
- HEATADAPT_WORLDCOVER_INDICATORS_PATH
- HEATADAPT_OSM_CONTEXT_EXTRACT_PATH
- HEATADAPT_OSM_AREA_INDICATORS_PATH
- HEATADAPT_ANALYTICAL_SCREENING_PATH

Any published report must be mounted with its exact matching boundary and validated provenance. The API returns unavailable or conflict responses when required files are missing or the boundary checksum differs. Do not place large source rasters or persistent reports on an ephemeral container filesystem. Do not publish the analytical screening report as a validated citywide heat-risk product; its current indicators remain review_required and the Landsat/ASTER support is inadequate for citywide inference.

### Database and governance

- Confirm the target Supabase project ID and migration history before any release.
- Confirm the governance migration is present and that the app connects through the restricted uhi_app role.
- The current live database review found RLS disabled on seven governance tables. Direct grants for anon/authenticated were absent in the inspected checks, but this remains a defense-in-depth gap and Supabase advisor warning. Resolve through a reviewed migration and regression tests before activating governance workflows.
- No administrator MFA factors were enrolled in the last recorded Auth review. Privileged API operations require AAL2 and verified MFA. Complete the MFA enrollment and challenge workflow, test it with an authorized account, and enable leaked-password protection before administrator activation.
- Verify invitation and recovery delivery processes. The reviewed implementation still depends on manual token delivery.
- Reconcile cross-system partial failures between Supabase Auth and PostgreSQL. Do not blindly retry bootstrap, suspension, recovery or succession operations after a timeout.
- Confirm database backup, restore and retention procedures. A successful database connection check alone does not prove all application workflows persist correctly.

## Release-blocking items

1. Obtain the actual logs or rerun CI with accessible logs; fix both failed workflows and secure passing Python and frontend checks.
2. Run the manual analytical, acquisition, Landsat, population and API contract workflows and retain their artifacts and logs.
3. Run backend, frontend, database transaction, API integration and browser end-to-end tests against a controlled staging environment.
4. Verify the production Vercel, Render and Supabase environment values, build/start commands, CORS allowlist, secret scopes and deployment domains.
5. Verify persistent storage for the exact boundary, published reports, SQLite stores where still used, uploaded artifacts and backups. Test restart persistence and restore.
6. Resolve the governance RLS defense-in-depth gap and complete MFA/leaked-password configuration before enabling platform administration.
7. Reconcile the stale project status roadmap. Its older sections state that data has not been acquired and that no Landsat scenes were downloaded, while later acquisition records and Prompt 8 report prior downloads and compiled indicators. The roadmap also carries an old 20 December status date and older branch/deployment claims.
8. Keep the 26-area geography provisional. Do not label the areas as official wards or publish a ranking. Scientific approval remains outstanding for all 15 indicators.
9. Confirm an operational rollback path for both frontend and API, including database migration compatibility and persistent data backups.

## Recommended release sequence

1. Recover CI logs and fix failures.
2. Complete controlled staging test execution and evidence capture.
3. Review and apply any required database security migration through change control.
4. Configure and verify MFA, Auth email delivery and server-side secrets.
5. Mount and checksum the exact boundary and approved report artifacts on persistent storage.
6. Run staging smoke tests for health, project metadata, sign-in, protected routes, data APIs, exports, uploads and restart persistence.
7. Update the project status and release documentation to match verified evidence.
8. Obtain explicit approval before merging or deploying.

## Outcome

Release preparation review completed. The project has a documented deployment architecture and identifiable environment requirements, but the current branch does not have successful CI evidence or a completed end-to-end staging acceptance record. Production release is blocked. No secrets were read or exposed, no hosting settings were changed, and no deployment or merge was performed.
