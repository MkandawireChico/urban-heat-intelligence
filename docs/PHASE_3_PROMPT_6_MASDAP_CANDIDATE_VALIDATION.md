# Phase 3 Prompt 6: MASDAP candidate validation

Date: 31 December 2026
Repository: MkandawireChico/urban-heat-intelligence
Branch: phase3/prompt-6-masdap-candidate-validation

## Objective

Validate the four MASDAP catalogue candidates already identified during the earlier source assessment. Test current metadata and service endpoint access from a clean GitHub Actions runner. Decide whether any source is suitable for the accepted Blantyre source package. Do not replace the provisional World Bank-derived 2018 boundary or silently treat catalogue metadata as acquired data.

## Four candidate decisions

| Candidate | Potential value | Decision | Reason |
|---|---|---|---|
| blantyre_boundary | Independent boundary comparison | Reject for geometry adoption | Licence, custodian confirmation, temporal validity and legal authority are not established. The 2019 publication date does not establish current authority. |
| SRTM Color Relief | Terrain context | Reject as DEM input | Metadata describes processed SRTM 90 m and a Malawi clip distributed by Mapbox, but does not establish a numerical elevation raster, exact source version, vertical units or a usable resource endpoint. A colour-relief image is not an elevation DEM. |
| Malawi Landcover 2010 Scheme I | Historical land-cover context | Retain as historical candidate, not acquired | 30 m Landsat-derived 2010 epoch. Catalogue reports Malawi-wide overall accuracy 83.0937% and kappa 0.7744. These are not Blantyre-specific accuracy statistics. Licence is unspecified and class definitions/resource bytes require verification. |
| Land Use, Land Cover 2016 | Historical land-cover comparison | Reject pending provenance and licence | Metadata says clipped from Sentinel-2 global land cover but does not identify exact source product/version, class schema, local validation or redistribution terms. |

All four catalogue records specify “Not Specified” for licence. No dataset is accepted or acquired in this prompt. This is a deliberate evidence and rights decision, not a claim that the resources do not exist.

## Existing evidence and links

- Blantyre boundary metadata: https://www.masdap.mw/catalogue/csw_to_extra_format/c874a25e-52a1-4fd0-b1a3-49dee9031ce7/blantyre_boundary.html
- SRTM Color Relief metadata: https://www.masdap.mw/catalogue/csw_to_extra_format/4bf92f18-584a-11e3-b58b-12313d0244c1/SRTM%20Color%20Relief.html
- Malawi Landcover 2010 Scheme I metadata: https://www.masdap.mw/catalogue/csw_to_extra_format/acf10dec-b97d-11e3-95bc-12313d0244c1/Malawi%20Landcover%202010%20Scheme%20I.html
- Land Use, Land Cover 2016 metadata: https://www.masdap.mw/catalogue/csw_to_extra_format/cd395340-ae21-11e9-a1cd-0242ac160003/Land%20Use%2C%20Land%20Cover%202016.html
- MASDAP current portal surfaced at https://masdap.gov.mw/
- Catalogue API and service endpoints are probed by the workflow. A runner-side TLS or HTTP failure is recorded as an access limitation, not proof that MASDAP is offline.

## Automated validation

The workflow tests the four stable resource identifiers, explicit rejection reasons, no automatic promotion on HTTP success, and preservation of the existing boundary. It then probes the four catalogue pages plus legacy and current portal endpoints, recording response status, final URL, content type, bounded response size, SHA-256 and errors. It emits a JSON report.

The workflow does not download candidate data binaries. It does not bypass TLS verification. It does not promote a candidate solely because a metadata page or service endpoint responds. Actual raster/vector validation and checksum registration require a direct resource, compatible licence and verified source lineage.

## Acceptance decision

Accepted MASDAP datasets: none.
Acquired MASDAP datasets: none.
Boundary replacement: not authorised.
World Bank-derived 2018 boundary: preserved.
WorldCover 2021: remains the current land-cover reference.

Before reconsidering a candidate, obtain the data custodian's written licence/permission, exact resource URL and version, then validate the downloaded bytes, CRS, extent, geometry or raster grid, class codes, temporal meaning and Blantyre coverage.


## Runtime verification result

The GitHub Actions workflow completed successfully on 31 December 2026.

- Run: https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53033246602
- Run ID: 53033246602
- Commit tested: 6550bb7373cc84835b3d052d7f2d74ae069adcb3
- Artifact: phase3-prompt6-masdap-candidate-validation
- Artifact ID: 18356644873
- Artifact ZIP SHA-256: 24a9bd45c33a4a32ae2ae7fc277349f1de256b21ed40036fcebc141c9586e640
- Artifact ZIP size: 2,727 bytes
- Artifact expires: 2027-03-31T20:27:09Z
- All six unit tests passed. The live endpoint probe and report upload steps also completed successfully.

The artifact was downloaded and inspected. Its JSON report covers all four catalogue records and seven service endpoint probes. All four candidate metadata requests failed TLS certificate validation because the legacy host certificate was reported expired. The current portal returned TLS hostname mismatch for the portal and catalogue API; the current WFS capabilities request timed out. The legacy catalogue API, WFS, WCS and CSW probes reported the expired-certificate error.

These are access failures from the GitHub Actions runner. They do not establish that the MASDAP service is offline or that the underlying datasets do not exist. No candidate resource binary was downloaded, and no source bytes, raster grids, vector geometry, class codes or elevation values were independently validated.

The runtime report confirms zero accepted datasets and zero acquired datasets. The World Bank-derived 2018 boundary remains unchanged, and WorldCover 2021 remains the primary land-cover reference. The four catalogue records still show unspecified licences.

The machine-readable receipt now records the actual workflow, artifact, candidate outcomes and endpoint failures. Prompt 6 is complete as a documented screening exercise with access and licensing limitations. It does not certify the four source datasets as validated or suitable for reuse.
