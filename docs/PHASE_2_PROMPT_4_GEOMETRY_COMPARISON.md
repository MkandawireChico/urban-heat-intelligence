# Phase 2, Prompt 4: Acquire and compare Blantyre administrative geometries

Review date: 31 December 2026  
Working branch: `phase2/prompt-4-geometry-comparison`  
Baseline: `phase2/prompt-3-national-boundary-sources`

## Objective

Acquire the COD-AB version 02 national administrative dataset and compare its Blantyre City ADM2 outer extent with the preserved World Bank 2018 city outline. Keep the 23 NSO census wards and 26 World Bank provisional planning areas separate.

## Work completed

- Created `scripts/compare_cod_ab_blantyre.py`. The script reads the current HDX CKAN package metadata, selects a GeoJSON resource, downloads and hashes the source archive, identifies the Blantyre ADM2 feature, validates its geometry, and computes area, intersection, coverage, IoU, symmetric difference and Hausdorff distance against the preserved World Bank outline in EPSG:32736.
- Created `.github/workflows/phase2-cod-ab-geometry-comparison.yml` to run the acquisition and comparison in GitHub-hosted Actions and retain the JSON report as an artifact.
- Confirmed the workflow file is registered as an active GitHub Actions workflow.
- Confirmed the preserved World Bank city outline and 26-area GeoJSON remain the comparison baseline. No source or baseline geometry has been modified.

## Acquisition and execution status

**The actual COD-AB source archive has not yet been acquired in this execution.**

The connected web reader could retrieve catalogue descriptions but could not open the HDX CKAN API endpoint. The available execution container also failed DNS resolution for `data.humdata.org`. The GitHub workflow is present on this branch, but no workflow run was returned for the latest workflow commit. Therefore no source archive hash, feature inspection, geometry validation or spatial comparison result is claimed.

The acquisition script and workflow are prepared for a hosted run. The report file `data/reference/cod_ab_blantyre_geometry_comparison.json` will be generated only after a successful run. Do not populate it with catalogue-derived or estimated geometry metrics.

## Interpretation guardrails

- COD-AB ADM2 is a candidate for the Blantyre City outer administrative extent.
- COD-AB ADM3 is not to be treated as the 23 NSO urban wards.
- The 26 World Bank polygons remain provisional planning areas.
- Do not calculate a ward crosswalk or attach the 23 NSO population records to the 26 polygons.
- Do not replace the World Bank baseline or select the final analysis boundary from an unexecuted workflow.
- SALB geometry and current MASDAP ward-layer availability remain uninspected.

## Acceptance

| Requirement | Result |
|---|---|
| Create reproducible COD-AB acquisition and comparison script | Complete |
| Add hosted execution workflow | Complete |
| Confirm workflow registration | Complete |
| Download and hash COD-AB source archive | Blocked; not executed |
| Inspect Blantyre ADM2 feature, fields, codes and CRS | Pending |
| Validate source geometry | Pending |
| Compare COD-AB city outline with World Bank outline | Pending |
| Acquire and inspect SALB geometry | Pending |
| Verify any public 23-ward vector | Not established |
| Authorise crosswalk or boundary substitution | No |
| Update connected branch or deploy | Not performed |

**Prompt 4 is in progress, not complete.** The remaining blocker is a successful hosted acquisition and execution of the COD-AB workflow. The next work should resolve that run and inspect the resulting source metadata before making any geographic decision.
