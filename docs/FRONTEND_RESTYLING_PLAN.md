# Frontend Restyling Plan

Updated: 2026-12-29
Working branch: `frontend/professional-restyle`
Base branch: `redesign/blue-interface-foundation`

## Objective

Present Urban Heat Intelligence as a credible, carefully designed research and decision-support product suitable for a professional portfolio and 2027 job applications.

The interface must communicate analytical discipline, clear information architecture, strong implementation quality and respect for evidence limitations. Visual polish must not imply scientific validation which the project has not achieved.

## Design direction

- Light, research-oriented interface using restrained blue, white and blue-grey neutrals.
- Clear typographic hierarchy with Manrope headings and DM Sans interface text.
- Strong page structure, consistent spacing and readable data density.
- Borders and subtle elevation instead of decorative shadows or gradient-heavy surfaces.
- Solid blue primary actions and restrained status colours.
- Consistent interaction states, keyboard focus, loading, empty, error and review-required states.
- Responsive behaviour across mobile, tablet and desktop.
- No fabricated metrics, map layers, data completeness, intervention outcomes or approval states.

## Existing frontend inventory

The application already includes:
- Shared sidebar, top bar, route-aware breadcrumb, footer and account controls.
- Dashboard with API-backed metrics, spatial overview, data readiness and analytical publication status.
- Heat and exposure, population, planning-area profiles and integrated indicator workspaces.
- Adaptation library, feasibility assessment, scenario analysis and equity assessment.
- Evidence library, decision register, intervention monitoring, data sources and methodology.
- Reviewer access, invitations, administrator governance, audit and dataset storage.
- Shared map, table, card, form, status, loading, empty and error components.
- Playwright smoke coverage for public routes, protected routes, administrator gates, MFA setup, data-intake storage states and responsive overflow.

## Source audit findings

- The shared design system is extensive and contains repeated refinement sections. Changes should consolidate existing rules where practical rather than adding endless override layers.
- The legacy stylesheet contains the component-specific styles for many analytical and governance workspaces. Preserve these behaviours while refining the shared visual language.
- The application has meaningful route coverage and existing responsive layouts. Preserve the route map, authorization guards and mobile drawer.
- The latest Vercel preview is READY for commit `2ce0e7fa`. The current branch includes newer administrator error-state refinements. A fresh preview attempt was blocked by Vercel's daily deployment limit (`api-deployments-free-per-day`, retry after 24 hours). The current preview therefore does not include the final administrator error-state changes.
- GitHub Actions is the verification environment for this pass. The current branch has passed TypeScript, production build, Playwright visual checks and Python checks.
- Vercel reported its daily deployment limit on 2026-12-29. Do not claim a new preview is live until a deployment succeeds.

## Work sequence

### 1. Visual foundation
- [x] Create a separate working branch.
- [x] Refine the core palette toward restrained blue-grey tones.
- [x] Remove gradient treatment from the primary action and metric surfaces.
- [x] Refine the dashboard introduction copy.
- [x] Align browser theme and social-sharing metadata.
- [x] Consolidate the most repetitive shell and MFA styling sections; continue reducing legacy duplication during page-by-page review.
- [x] Review and refine shared typography, spacing, borders, focus and hover states.

### 2. Dashboard and application shell
- [x] Refine sidebar grouping, active state and mobile drawer; verify drawer position and width.
- [x] Refine top bar and page context; account-control review remains.
- [x] Reframe the dashboard hierarchy around evidence, coverage and publication status.
- [x] Refine metric strip, spatial overview, readiness and publication surfaces without inventing values.
- [x] Review footer and application identity.

### 3. Spatial and analytical workspaces
- [x] Refine the shared map frame and no-data presentation; continue detailed layer-control review.
- [x] Separate population analysis from cross-source evidence and refine planning-area empty states.
- [x] Refine population table columns, pixel-coverage labelling, export wording and filtered-result count; populated-state visual review remains.
- [x] Centralise cross-source evidence in the integrated workspace and preserve source panels when the integrated map service fails; populated map review remains.
- [ ] Tables, filters, source metadata and provenance disclosures.
- [ ] Preserve all coverage gates and review-required labels.

### 4. Planning workspaces
- [x] Refine feasibility assessment forms and result presentation; adaptation catalogue review remains.
- [x] Refine scenario builder sections, assumption fields, responsive grids and result presentation.
- [x] Refine equity assessment inputs, result cards and review disclosures.
- [x] Refine decision creation, record cards and warning hierarchy; full history review remains.

### 5. Evidence, governance and administration
- [x] Refine evidence summary, search/filter toolbar, record cards and appraisal guide.
- [x] Extend evidence search to methods, geography, scope and source identifiers; add appraisal-status filtering and clear-filter recovery.
- [x] Intervention monitoring, imports, analytics and review workflows.
- [x] Refine source-register interpretation disclosure and reject non-HTTPS source links; detailed populated-state visual review remains.
- [ ] Quality workbench and account access flows.
- [ ] Reviewer access, invitations, audit and governance screens.
- [x] Align private dataset storage administration surfaces with the shared design system.
- [x] Refine the signed-in account identity, avatar, compact account controls and footer treatment.
- [ ] Account sign-in, MFA setup, verification and recovery states.

### 6. Quality and release checks
- [x] TypeScript check and production build (latest run passed).
- [x] Playwright smoke tests (latest run passed).
- [ ] Route-by-route browser review.
- [ ] Check 375px, 768px and 1440px layouts for horizontal overflow on the latest branch commit.
- [ ] Keyboard navigation and visible focus review.
- [ ] Verify loading, empty, error, disabled and review-required states.
- [ ] Confirm all visible controls perform their stated actions.
- [ ] Verify a successful preview deployment before claiming visual completion.

## Acceptance criteria

The restyle is complete only when:
1. The major workspaces share one coherent visual language.
2. The interface reads as a professional research product rather than a generic dashboard template.
3. Dense information remains readable and correctly prioritised.
4. Maps, charts, tables and forms remain usable on small screens.
5. No horizontal overflow occurs at the target viewport sizes.
6. No route, permission gate, API integration or existing workflow is broken.
7. Scientific caveats, source provenance and review states remain visible where decisions depend on them.
8. Typecheck, production build and browser smoke tests pass.
9. A live preview has been inspected at desktop and mobile sizes.

## Change control

This branch is for frontend presentation and usability. Do not change backend calculations, database schemas, authentication policy, permission rules, source data, analytical thresholds or API contracts as part of this restyling work. Any required functional correction must be documented separately and tested on its own merits.

Do not merge or deploy without explicit approval.

## Implementation log: 2026-12-29

- Created the isolated `frontend/professional-restyle` branch from `redesign/blue-interface-foundation`.
- Refined the core blue-grey palette, sidebar, city selector, active navigation, support surface and top bar.
- Replaced the dashboard's four separate metric cards with a single responsive data strip. Desktop uses four columns, compact desktop and tablet use two columns, and narrow mobile uses one column.
- Removed decorative gradients from primary actions, brand mark, metric surfaces, progress indicator and empty map canvas. Data legend ramps remain because they encode visual scales.
- Reframed the dashboard heading around Blantyre urban-climate research.
- Improved text contrast for secondary labels and metadata across shared and legacy component styles.
- Consolidated the repeated administrator MFA style block and aligned the dialog with the refined palette.
- Added styles for integrated-indicator method disclosures and review-required population status.

- Kept heat and population workspaces focused on their own evidence. Moved land-cover, vegetation, OpenStreetMap and cross-indicator source reports into the integrated workspace, including its service-error state.
- Added compact shared error states for spatial screening, evidence, integrated indicators and planning-area profiles.
- Refined scenario, equity, evidence-register, decision-record and private dataset-storage surfaces using the shared blue-grey system.
- Added a Playwright visual-review test for dashboard desktop/mobile, heat workspace and methodology screenshots. GitHub Actions now publishes the screenshots as a short-lived artifact.
- Updated route assertions and browser metadata.
- Moved analytical publication into the dashboard's right-hand stack beside data readiness; decision principles now use the full-width row below.
- Kept the dashboard eyebrow on one line at mobile widths.
- Refined the signed-in account treatment with a restrained initial avatar, bounded email identity, role metadata and compact mobile controls; improved footer spacing and metadata hierarchy.
- Reviewed desktop and 375px dashboard captures. The dashboard hierarchy and responsive metric layout are clear; the spatial map retains a truthful service-unavailable state rather than substituting sample geography.
- Added authenticated Adaptation workspace captures at desktop and 375px mobile. The signed-in identity is legible on desktop; mobile reduces the identity to an initial avatar with the email available as its title, keeping the header compact.
- Added a visible instruction above the feasibility manifest to identify its IDs as starter placeholders and require site-boundary confirmation and evidence before submission.
- Extended authenticated visual coverage across scenario analysis, equity assessment, the decision register and intervention monitoring. The suite verifies the page-level heading and signed-in account identity before capturing each workspace.
- Replaced native-looking monitoring retry actions with shared secondary buttons; styled the CSV file selector and evidence-integrity refresh actions to match the blue-grey interface.
- Removed a literal escaped newline from the Decision register's monitoring cross-link empty state; added a browser assertion so the stray text cannot return.
- Reviewed platform administrator screens for reviewer access, invitations, governance, audit and dataset storage. Refined service failures so account, invitation, governance and audit pages show concise recovery guidance instead of raw API payloads.
- Suppressed misleading empty-list and zero-pagination states when administrator data fails to load. Browser assertions cover the reviewer directory, invitations, governance and audit error states.
- Replaced empty governance panels with explicit unavailable notices and replaced the audit table's false empty result with a service-unavailable row. Audit metrics now display `Unavailable` rather than zero or default values when the service fails.
- Matched the private dataset upload file selector to the shared blue upload control.
- Refined the population workspace table to focus on population estimates, density, valid-pixel coverage and WorldPop review status. Removed the unrelated NDVI column, renamed the coverage field accurately, clarified the CSV export label and added a visible filtered-result count.
- Added a browser regression check for the population service-unavailable state and ensured the export action stays hidden when the dataset has not loaded.
- Strengthened source-register URL validation to accept HTTPS links only and added an interpretation note distinguishing workflow verification from scientific fitness. Added a browser assertion for the disclosure.
- Removed misleading `0 registered` and `Showing 0 of 0` values from the source register while its API request is loading or has failed. The register now shows an explicit unavailable count, with a regression assertion.
- Added a clear-filters action to the source register when a search or status filter returns no records.
- Expanded evidence search across source identifiers, methods, geography, climate context, scope and linked decisions. Added an appraisal-status filter, visible result count and a clear-filters action for empty search results.
- Corrected the population and evidence browser checks to target their actual semantic strong-text labels rather than assuming those labels are heading elements. Latest browser and Python workflows are running on commit `3fc7e8d8`.
- Reviewed the authenticated monitoring and decision screenshots after the changes. Monitoring retry controls and CSV selection now use the shared control system, and the Decision register empty state no longer shows stray characters.

Verification:
- The complete Web workflow passed on commit `2a1d966f`: TypeScript check, production build, Playwright smoke suite and visual screenshot capture.
- The mobile navigation drawer passed its open-state, position, width and horizontal-overflow assertions.
- The public visual suite covers dashboard desktop/mobile, mobile navigation, heat, population, planning-area profiles, integrated indicators, evidence, data sources and methodology. An authenticated reviewer suite now captures Adaptation, Scenario analysis, Equity assessment, Decision register and Intervention monitoring at desktop, plus the account shell and Adaptation at 375px mobile.
- The account-control and footer refinement on commit `637a2fbb` passed TypeScript, production build and Playwright visual smoke tests; Python checks also passed.
- Added authenticated desktop/mobile screenshot coverage for the signed-in account and Adaptation workspace. Both viewport checks passed on commit `3d857890`.
- Clarified the feasibility JSON editor's starter-template values and restyled the editor for legibility. Commit `e4bc8cfc` passed TypeScript, production build, Playwright visual checks and Python checks.
- Extended authenticated captures to scenario, equity, decision and monitoring workspaces. Commit `315a683e` passed after correcting a strict-mode test selector.
- The monitoring control refinements and Decision register escaped-newline fix passed TypeScript, production build, Playwright and Python checks on commit `8f89a2c2`.
- Added administrator MFA dialog desktop/mobile captures, verified the full mobile dialog width, and extended screenshot coverage to reviewer access, invitations, governance, audit and dataset storage.
- Sanitized administrator service errors and removed false empty-result states from reviewer access, invitations, governance and audit. The current code and regression assertions passed TypeScript, production build, Playwright and Python checks on commit `aecd981b`.
- Replaced empty governance and audit states with explicit service-unavailable messages and removed default zero metrics during failed audit loads. Commit `fc064044` passed TypeScript, production build, Playwright and Python checks.
- Vercel preview `https://urban-heat-intelligence-git-f-967413-chico-mkandawires-projects.vercel.app` is READY for commit `c6867107`. The latest branch commit `e4bc8cfc` is newer and has not yet been confirmed on a fresh preview.


## Visual review notes (2026-12-29)

- GitHub Actions generated desktop dashboard, mobile dashboard, heat workspace and methodology screenshots from the Playwright visual-review workflow.
- Source review of these captures shows a consistent light-blue shell, clear page hierarchy and readable research disclosures.
- The initial mobile dashboard stacked all four metric blocks. The latest CSS changes keep the summary in a compact two-column layout on narrow screens.
- The heat workspace and methodology page retain visible coverage caveats, withheld-data notices and provenance context.
- The current visual capture set covers dashboard desktop/mobile, mobile navigation, heat, population, planning-area profiles, integrated indicators, evidence, data sources and methodology. Planning and administrator workspaces remain protected and need a separate authenticated visual review.
- Visual review found overly tall no-data panels in population workspaces and a native-looking retry control in the evidence error state. These now have compact, consistent styles.
- The mobile navigation test waits for the drawer transition and checks its position, width and horizontal overflow before capture.
- API-dependent map and source-register errors shown in CI captures are environment/service states, not fabricated sample data. They must remain honest failure states.
- The integrated-indicators workspace now owns the supporting land-cover, vegetation, OpenStreetMap and cross-source alignment sections, avoiding repeated evidence panels on the population and heat screens.
- Spatial data tables now use right-aligned, tabular numeric values with restrained row banding.

## Additional frontend quality pass (2026-12-29 evening)

- Population workspace validation now checks only population fields. Vegetation NDVI is handled in the integrated-indicator workspace and no longer blocks population data from loading.
- Population loading accessibility now reflects the real request state. The `aria-busy` attribute clears after either a successful response or a failed request, including the retry path.
- Integrated indicator map selection now has a visible selected-area outline and an accessible pressed state. Keyboard users can select polygons with Enter or Space.
- Added concise map guidance and a distinct missing-value legend key. Grey polygons are explicitly identified as missing values for the selected indicator.
- Added Playwright checks for the population unavailable-state loading flag, integrated-map keyboard selection, and map interpretation guidance.
- Fixed the dataset storage visual test to scope its unavailable-count assertion to the source register, avoiding collision with the separate provenance completion count.
- The earlier browser failure was a test-selector ambiguity, not a production-build or TypeScript failure. The corrected selector is in commit `3675da3c`; its full browser workflow still needs confirmation.
- Latest TypeScript and production build checks passed on commit `d96f445f`. Browser verification of the subsequent integrated-map and selector refinements is pending.

## Preview status

The READY Vercel preview at `https://urban-heat-intelligence-git-f-967413-chico-mkandawires-projects.vercel.app` is behind the current branch. A new preview attempt was blocked by Vercel's daily deployment quota (more than 100 deployments in 24 hours; retry after 24 hours). Do not treat the older preview as verification of the current branch.
