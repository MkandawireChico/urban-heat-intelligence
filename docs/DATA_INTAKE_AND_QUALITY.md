# Data intake and quality assessment

## Scope

The intake pipeline separates source discovery, file acquisition, structural validation, quality screening and analytical approval. These are different states. A file being downloaded or having a well-formed checksum string does not establish that the file is authentic, authoritative, complete or suitable for a specific analysis.

## Frontend response validation and assessment export

The source-readiness dashboard validates the API response before showing counts. The listed source count must match the total, dataset identifiers must be unique, and the verified, downloaded, assessed and planned counts must reconcile with the corresponding records. These states describe acquisition and review progress; they do not independently establish source authority or analytical fitness.

The unified quality workbench validates the compiled assessment envelope, check count, unique check identifiers, check status values, per-status totals, source-report SHA-256 digests and optional manifest digest. The JSON export includes the compiled report, export timestamp and a statement of its limits. The compiler aggregates reviewer-supplied attestations and does not inspect source files.


## Acquisition states

| State | Meaning |
| --- | --- |
| planned | Source identified; no local copy recorded |
| assessed | Source metadata and intended use reviewed |
| downloaded | Local copy obtained; validation remains pending |
| verified | Documented checks for a named purpose have passed |
| rejected | Source is not approved for the registered purpose |

The catalogue status is not changed automatically by the metadata assessment endpoint.

## Existing intake commands

The `heatadapt-data-intake` CLI supports:

- `worldpop`: request modelled population aggregates for polygon features.
- `worldpop-raster`: retrieve a clipped WorldPop people-per-cell GeoTIFF.
- `landsat`: discover Landsat Collection 2 Level-2 scenes through STAC without downloading imagery.

The CLI records input boundary hashes and retrieval metadata in generated outputs. Do not interpret a successful request as validation of source authority or suitability. Network retrieval and large raster processing are separate from the metadata-only API assessment.

## Metadata quality assessment API

`POST /api/v1/data-quality/assess` accepts file identity metadata and optional summary counts from an independent validation process.

Required fields:
- `dataset_id`
- `file_name`
- `file_size_bytes`
- `sha256` (64 hexadecimal characters)
- `retrieved_date`

Optional fields:
- `data_start`, `data_end`
- `declared_crs`, `expected_crs`
- `feature_count`, `invalid_geometry_count`
- `missing_required_count`, `required_value_count`
- `nodata_cell_count`, `total_cell_count`

The endpoint returns individual checks as pass, warning, fail or not assessed. It does not calculate a single quality score.

### Decision gate

- `hold`: a blocking issue was identified, such as an invalid digest format, non-positive file size, reversed/future observation dates, CRS mismatch, zero reported features, invalid geometries or impossible count relationships.
- `review_required`: no blocking issue was identified in the supplied fields. A human review is still required.

Missing checks remain `not_assessed`. A non-zero missing-value or NoData count is reported as a warning with its denominator. Thresholds are not silently assumed.

## Verification boundaries

The current endpoint does not receive file bytes. It does not:
- Recompute SHA-256 from the file.
- Open GeoTIFF, GeoPackage, shapefile, CSV or GeoJSON content.
- Inspect coordinate metadata, geometry topology, raster masks or actual attribute values.
- Check source signatures, authority, licensing or chain of custody.
- Persist an immutable report or update catalogue status.

The digest is recorded and its string format checked only. A CRS comparison is based on supplied labels. Geometry, attribute and NoData counts are user-submitted summaries. The UI therefore calls the result a metadata assessment, not file verification.

## Required next-stage file validators

Before a dataset is promoted to verified, a file-aware validator should independently:
1. Read file bytes and recompute SHA-256.
2. Identify the actual format and reject extension/content mismatches.
3. Read CRS from the file and compare the full CRS definition, not only an untrusted label.
4. Inspect spatial bounds, geometry validity, feature IDs, duplicates and required fields.
5. Check raster dimensions, transform, resolution, band units, masks, NoData and scale/offset metadata.
6. Check temporal coverage, duplicate observations and gaps.
7. Compare coverage against the approved study boundary and record the method.
8. Confirm licence, attribution, source version and permitted reuse.
9. Produce a versioned report with tool versions, parameters, timestamps and file hash.
10. Obtain reviewer approval for a named analytical purpose.

## Dataset-specific checks

### Administrative boundaries
Confirm custodian, legal or planning status, administrative hierarchy, effective date, CRS, feature count, unique identifiers, geometry validity, topology, gaps, overlaps and boundary lineage. A structurally valid polygon file is not proof of legal authority.

### WorldPop
Record product release, year, population type, age/sex layer where relevant, pixel resolution, CRS, NoData, units, download endpoint, file hash and dataset DOI. Modelled population counts are not household registers or real-time counts.

### Landsat
Record sensor, collection, processing level, product ID, acquisition time, cloud cover, QA_PIXEL and QA_RADSAT handling, scale and offset, pixel size, projection, valid-pixel fraction and compositing method. Land-surface temperature is not air temperature or personal heat exposure.

### Tabular indicators
Record encoding, delimiter, decimal convention, units, missing-value codes, duplicate keys, geographic join keys, reference period, disclosure constraints and source definitions.

## Reproducibility and retention

Every production transformation should record:
- Input dataset IDs and SHA-256 hashes.
- Source versions and retrieval timestamps.
- Code commit and dependency versions.
- CRS and resampling method.
- Spatial and temporal filters.
- NoData and QA masking rules.
- Aggregation and denominator definitions.
- Output hash and validation report reference.

Do not overwrite source files. Preserve raw inputs as immutable originals and write derived outputs to versioned locations. Access controls and retention periods must follow source licence and applicable data governance requirements.

## File-aware GeoJSON inspection

The `heatadapt-validate inspect-geojson` command reads the local file bytes, calculates SHA-256 and runs the existing Polygon/MultiPolygon structural checks. It also reports feature count, geometry types, WGS84 bounds, unique identifier count, missing identifier count, missing name count and duplicate IDs.

Example:

```bash
heatadapt-validate inspect-geojson data/boundaries/processed/blantyre_wards_2018.geojson \
  --id-field source_id --name-field ward_name
```

The identifier and name field names must match the source file. Feature-level `id` takes precedence over the configured identifier property. Missing IDs and names are reported rather than silently generated.

This inspection reads the actual GeoJSON bytes and recomputes the digest. It does not check polygon self-intersections, topology, overlaps, gaps, positional accuracy, legal authority or the correctness of the chosen identifier fields. These require separate checks and review. The metadata assessment API described above does not perform this file inspection; the CLI does.

## File-aware CSV inspection

The `heatadapt-validate inspect-csv` command reads a local CSV file, calculates SHA-256 from its bytes and reports:
- Detected or explicitly selected delimiter.
- Header names, empty headers and duplicate header rejection.
- Data row count and blank-row count.
- Rows with a different number of cells than the header.
- Missing and extra cell counts.
- Blank cell count without imputing values.
- Missing required columns supplied by the reviewer.
- Duplicate values for one or more supplied key columns, excluding rows with incomplete keys.

Example:

```bash
heatadapt-validate inspect-csv data/ward_population.csv \
  --required-column ward_code \
  --required-column population_count \
  --key-column ward_code
```

The command returns a non-zero exit code when required columns are missing, row widths are malformed or supplied key values are duplicated. Blank cells are reported, not automatically rejected or filled. Choose required columns and key columns based on the dataset definition and intended join. A unique key is not proof that geographic identifiers are correct.

The validator assumes UTF-8 or UTF-8 with BOM. It does not infer units, validate numeric ranges, interpret missing-value codes, prove geographic joins, assess disclosure risk or establish source authority. Those checks must be defined for each dataset and documented separately.


## File-aware GeoJSON upload API

The web quality workspace now includes a real polygon GeoJSON upload path:

`POST /api/v1/data-intake/geojson` (multipart form data)

Required fields:
- `file`: a `.geojson` or `.json` FeatureCollection containing Polygon or MultiPolygon features.
- `dataset_id`: letters, numbers, dots, underscores or hyphens; unique within the intake store.
- `source_name`, `source_url` (HTTPS), `licence` and `intended_use`.
- `id_field` and `name_field`: the property names used for completeness inspection.

The API enforces a 10 MiB upload limit, parses the actual file, checks polygon ring structure and WGS84 coordinate ranges, counts features and geometry types, checks identifier/name completeness and duplicate identifiers, and recomputes SHA-256 from uploaded bytes. The original bytes are stored under their content hash. A JSON manifest records the dataset declaration, original filename, checksum, inspection timestamp and pending-review state.

Set `HEATADAPT_INTAKE_DIR` to configure the storage directory. The default development location is `data/intake/uploads`. Keep this directory outside a public web root and apply access controls, backup and retention policies before production use.

An upload is recorded as `uploaded_pending_review`. It does not change the source catalogue, set a dataset to downloaded or verified, or authorize use in analysis. The API rejects duplicate dataset IDs and identical file content. A file with missing or duplicate join identifiers receives a hold decision gate; other structurally accepted files still require independent review.

This first upload path supports polygon GeoJSON only. It does not inspect shapefile archives, GeoPackages, CSV tables or rasters. Coordinate ranges are not proof of the file's declared CRS. The validator does not test topology, self-intersections, overlaps, gaps, legal boundary status, positional accuracy, source authenticity or licence compliance. Production deployment also requires authenticated access, role permissions, malware/content scanning, quotas, persistent storage, backups and operational monitoring.

The matching `GET /api/v1/data-intake/geojson` endpoint lists persisted manifests for the current intake store. The web workspace reloads this inventory after upload and displays each dataset ID, original filename, source declaration, licence, checksum prefix and pending-review state. The inventory exposes metadata only; original files remain in the configured storage directory and are not served as public downloads.


## File-aware WorldPop raster inspection

The `heatadapt-validate inspect-worldpop-raster` command reads the GeoTIFF itself. It computes SHA-256 from the original bytes, records file size, raster driver, CRS, dimensions, band count, data type, WGS84 bounds, affine transform, pixel size, NoData value and band/dataset tags. It processes raster blocks rather than loading the full grid into memory.

For each valid cell, the inspector checks for negative population values and calculates the sum, minimum, maximum and valid-zero count. NoData and non-finite cells are excluded. A valid zero remains a valid observation. If every cell is NoData, the report has zero valid cells and the decision gate is `hold`; a numeric sum of zero is not interpreted as evidence of zero population.

Example:

```bash
heatadapt-validate inspect-worldpop-raster data/intake/worldpop_blantyre_2025.tif \
  --expected-total-population 250000 \
  --expected-bounds 33.55 -15.95 33.95 -15.65
```

The optional expected total is a comparison value supplied by the operator, not a target used to alter raster values. The difference is reported without an assumed tolerance. Optional expected bounds must overlap the raster bounds. These checks do not prove exact pixel alignment or complete coverage of the study area.

The inspector requires a single-band floating-point raster with EPSG:4326, a declared NoData value and a finite north-up grid. It does not reproject, resample, aggregate by ward, clip, repair, impute or promote a catalogue record. CRS metadata does not establish positional accuracy. Population estimates remain modelled people-per-cell values, not census counts. The checksum does not authenticate the publisher. Source authority, licence compliance, product release, year, age/sex layer, pixel interpretation and fitness for the intended planning use still require independent review.

The WorldPop raster download sidecar also binds the requested geometry to the original boundary file path and SHA-256 when invoked through `heatadapt-data-intake worldpop-raster`. This links the downloaded population surface to the exact boundary file used for the request. A file path is contextual metadata; the checksum is the content identity. The API request geometry is retained in the sidecar for reproducibility.


## WorldPop population aggregation by planning area

The `heatadapt-validate summarise-worldpop-by-area` command aggregates the WorldPop people-per-cell raster against a polygon layer. It reprojects polygon geometries to the raster CRS for the spatial operation, then uses a bounded raster window for each polygon. A cell contributes when its centre falls inside the polygon (`all_touched=False`). The function does not resample, interpolate, allocate partial cells or fill NoData.

Example:

```bash
heatadapt-validate summarise-worldpop-by-area \
  data/intake/worldpop_blantyre_2025.tif \
  data/boundaries/processed/blantyre_wards.geojson \
  --id-field ward_code \
  --metadata-sidecar data/intake/worldpop_blantyre_2025.tif.json \
  --output reports/blantyre_ward_population_2025.json
```

Each polygon record includes its identifier, valid pixel count, NoData count, valid-pixel fraction, sum of modelled people-per-cell estimates, valid zero-cell count, minimum and maximum cell values, raster SHA-256, boundary SHA-256 and data year when the sidecar is supplied. A polygon with no valid pixels receives a null population estimate. Null is not converted to zero. A valid population estimate of zero is retained when valid cells are present and their values are zero.

When a sidecar is supplied, its raster checksum must match the actual raster bytes and it must identify the population layer. If a boundary file is supplied, its checksum must match the boundary hash recorded in the sidecar. This prevents silently pairing a raster with a different boundary file. The sidecar is optional for exploratory aggregation, but production analysis should retain and validate acquisition provenance.

The operation does not prove that polygons are authoritative, current or mutually exclusive. Overlapping polygons can count the same cells more than once. Coverage is a cell-centre count, not fractional area coverage. A low valid fraction needs investigation and no universal acceptance threshold is assumed. Results are provisional until source release, reference year, boundary lineage, CRS, resolution, NoData handling and analytical fitness are reviewed. Population estimates are not census counts, household registers or real-time population.


## Unified data-quality assessment

The quality compiler combines independently produced and reviewed check reports.
It does not rerun raster, vector, temporal or provenance inspections. Create a
JSON manifest with one entry per required category:

```json
{
  "checks": [
    {
      "check_id": "boundary-qa-v1",
      "category": "boundary",
      "status": "passed",
      "source_sha256": "REPLACE_WITH_64_CHARACTER_LOWERCASE_SHA256",
      "summary": "Boundary structural and partition report reviewed.",
      "limitations": ["Boundary authority is not established."],
      "reviewed_by": "Reviewer name",
      "reviewed_at": "2026-11-23"
    }
  ]
}
```

Required categories are boundary, raster compatibility, provenance, temporal
consistency, units, coverage and analytical fitness. Each category appears once.
Each supporting report requires a SHA-256 digest. A passed check also requires
a named reviewer and ISO date. Missing categories, incomplete review or a
not-assessed check produce review_required. Any explicit hold produces hold.
The CLI returns a non-zero exit code for either status.

```bash
heatadapt-validate compile-data-quality \
  reports/quality-manifest.json \
  --output reports/unified-data-quality.json
```

The compiler hashes the exact manifest bytes and records the digest in the
output. Supporting report hashes are supplied by the operator and are not
recomputed by this command. A ready_for_analysis result means only that all
seven required attestations were supplied as passed and reviewed. It does not
certify scientific validity, legal boundary authority, data licence compliance,
or catalogue promotion. Preserve each original diagnostic report alongside
the manifest and compiled report.


### Intake storage integrity and source-version preservation

The GeoJSON upload form now requires a publisher-declared source version or release identifier. The API stores this value alongside the original filename, source URL, licence declaration, intended use, acquisition timestamp and SHA-256 digest. A source version is a declaration supplied by the uploader; the API does not independently authenticate the publisher's release label.

Before storage, the API computes SHA-256 from the uploaded bytes and inspects the GeoJSON content. It writes the artifact to a temporary file, recomputes the digest from the temporary stored bytes, and only then creates the content-addressed artifact and intake manifest. Exclusive file creation prevents a concurrent intake from silently replacing an existing artifact or dataset manifest.

The intake inventory recomputes the digest of each stored artifact on every inventory request. It reports one of:
- `stored_bytes_match`: current stored bytes match the manifest digest.
- `stored_file_missing`: the manifest points to an absent artifact.
- `stored_bytes_mismatch`: the stored bytes differ from the manifest digest.

A matching digest verifies consistency with the upload-time manifest. It does not authenticate the original publisher or prove source authority, licence compliance, CRS correctness, topology or analytical suitability.

Every upload remains `uploaded_pending_review`. Neither successful storage nor a matching checksum promotes the dataset catalogue or authorises analytical use. A separate controlled publication workflow must inspect the artifact, validate its intended use, preserve the validation report and obtain an authorised review before any catalogue status change. The current upload endpoint does not provide a publication or approval action.


## File-aware CSV and raster artifact intake

The data workspace accepts CSV and GeoTIFF candidates through:

- `POST /api/v1/data-intake/artifacts` (multipart form data)
- `GET /api/v1/data-intake/artifacts` (persisted inventory)

Required provenance fields are dataset ID, source or custodian, HTTPS source URL, licence, source version and intended use. Uploads are limited to 50 MiB. Dataset IDs and content hashes are checked for duplicates. Original bytes are stored under a content-addressed filename in the dedicated `artifacts` intake directory. The API verifies the stored checksum before writing the manifest and recomputes stored-file checksums when listing the inventory.

CSV inspection reads UTF-8 or UTF-8-BOM content and reports delimiter, headers, duplicate or empty header rejection, row count, blank rows, malformed row widths and blank cells. Malformed row widths produce a hold decision gate. Blank cells are reported without imputation.

GeoTIFF intake currently checks the TIFF or BigTIFF container signature only. It does not parse raster dimensions, CRS, transform, bounds, bands, pixel type, scale/offset, NoData masks or cell values. A TIFF candidate therefore remains pending review and must pass the existing file-aware raster inspection workflow before analytical use.

Neither intake path authenticates the publisher, establishes licence compliance, interprets units, validates geographic joins or promotes catalogue status. A matching checksum proves only that stored bytes match the inspected upload. Production use still requires authentication, role-based access, malware scanning, quotas, persistent storage, backup and retention controls.


## Dataset-specific WorldPop and Landsat intake profiles

The artifact intake endpoint accepts an optional `profile` value. The web intake form exposes five choices:

| Profile | File | Checks |
| --- | --- | --- |
| `generic` | CSV or TIFF | Basic file structure only |
| `worldpop_population_raster` | GeoTIFF | Product release, year, resolution, population variable, people-per-cell units, NoData declaration and source-boundary hash |
| `worldpop_population_table` | CSV | Area-key and population columns, duplicate area IDs, missing key/value cells, numeric population values, finite values and non-negative values |
| `landsat_lst_raster` | GeoTIFF | Collection/product, scene ID, acquisition date, platform, surface-temperature variable, declared units, QA asset declaration and source-boundary hash |
| `landsat_scene_table` | CSV | Required STAC scene columns, unique non-empty item IDs, ISO acquisition dates and cloud-cover percentages between 0 and 100 |

WorldPop raster declarations must identify Global2 R2025A, a supported year from 2015 to 2030, and 100 m or 1 km resolution. Population table profiles require a source population type declaration. Missing population values are reported as failures and are never converted to zero.

The Landsat raster profile accepts declared units of scaled DN, Kelvin or degrees Celsius. The uploader must identify the STAC band asset as `lwir11` and list all three QA assets: `qa_pixel`, `qa_radsat` and `st_qa`. The declarations do not apply scaling or QA masks. The existing processing workflow uses the Collection 2 Level-2 ST_B10 surface-temperature asset, QA_PIXEL, QA_RADSAT and ST_QA. A raw band, processed LST output and uncertainty layer are different artifacts and must be identified correctly.

Profile reports distinguish file-structure checks from declarations supplied by the uploader. A declaration is marked `declared_unverified`; the API does not independently inspect raster metadata. The current lightweight API runtime does not open uploaded TIFF pixels. CRS, dimensions, affine transform, pixel size, band count/type, scale and offset tags, masks, NoData semantics, grid alignment, spatial coverage and pixel QA still require the dedicated raster-processing environment and a versioned validation report.

A profile status of `review_required` is not approval. A `hold` status blocks progression within the profile report when required declarations or structural checks fail. Neither status changes catalogue state. Do not use an uploaded file in a Blantyre analysis until the actual source, study-boundary compatibility, licence, product release and relevant scientific checks have been independently reviewed.


### Sentinel-2 vegetation indicator profiles

The file intake profiles now include Sentinel-2 NDVI raster and planning-area table candidates.

- `sentinel2_ndvi_raster` requires a Sentinel-2 source declaration, scene ID, acquisition date, NDVI variable, B04 red asset, B08 near-infrared asset, SCL cloud-mask asset and source-boundary SHA-256.
- `sentinel2_ndvi_table` requires planning-area IDs, mean, median, p10, p90, valid-pixel count, polygon-pixel count and valid fraction. Checks enforce unique non-empty area IDs, finite NDVI values within -1 to 1, ordered quantiles, non-negative pixel counts and valid-pixel counts no greater than polygon-pixel counts.
- The table profile records the stated index definition `(B08-B04)/(B08+B04)` and SCL mask declaration.

These are intake consistency checks. They do not establish that B04/B08 assets are from the same scene, that SCL classes were masked correctly, that reflectance scaling was applied, or that the raster is aligned to an approved Blantyre boundary. NDVI measures spectral greenness and is not canopy cover, shade, cooling, surface temperature or heat exposure.

### ESA WorldCover profiles

The intake profiles include the historical ESA WorldCover 2021 v200 classification.

- `worldcover_class_raster` requires 2021, v200, 10 m resolution, categorical land-cover variable and the 11-class ESA scheme.
- `worldcover_class_table` requires planning-area ID, class code/name, pixel count, area in km² and area fraction. Checks reject unsupported class codes, negative counts/areas, invalid fractions and duplicate area/class pairs.

WorldCover 2021 v200 is a historical classification, not a current land-cover survey. A valid class code or summary table does not confirm local classification accuracy, current vegetation, canopy, shade or cooling. Pixel-area summaries require correct projection, boundary clipping, valid-pixel denominator and treatment of NoData. Raster metadata and pixel values remain uninspected by the lightweight intake endpoint.


## GeoTIFF metadata inspection

The artifact intake endpoint now opens TIFF uploads with Rasterio's in-memory reader. The API dependency profile installs Rasterio, so the inspection does not need to write a temporary raster copy. The 50 MiB upload limit remains in force. Intake rejects invalid raster dimensions, zero-band files, more than 64 bands, and rasters exceeding 250 million grid cells.

The stored inspection report records:
- Driver, width, height, band count and band data types.
- CRS identifier, whether the CRS is projected, and projected linear units.
- Bounds and six affine transform coefficients.
- Pixel resolution in the raster CRS units.
- Per-band NoData values, scale, offset, descriptions and units.
- A small allowlist of source identity tags when present.
- Explicit confirmation that pixel values were not inspected.

Dataset profile checks compare selected metadata against declarations:
- WorldPop raster: one band, numeric data, declared 100 m or 1 km resolution within 5%, and declared NoData agreement.
- Landsat surface-temperature raster: one derived surface-temperature band.
- Sentinel-2 NDVI raster: one floating-point NDVI band.
- WorldCover raster: one integer classification band and 10 m resolution within 0.5 m.

A mismatch places the profile on hold. Passing metadata checks does not prove correct source provenance, pixel values, calibration, mask application, boundary overlap, grid alignment or analytical suitability. CRS and resolution are expressed in the raster's own coordinate units. Geographic degree grids do not pass projected-metre checks. No pixel blocks are read and no values are rewritten.

If Rasterio is unavailable in a runtime, generic TIFF intake records metadata inspection as unavailable. Dataset-specific raster profiles are held rather than treated as verified. The API install extra includes Rasterio to provide the supported inspection path.


## Raster-to-boundary alignment screening

Every dataset-specific raster intake now requires a validated active boundary. The API reads the configured boundary through the existing boundary validation path and hashes the exact active GeoJSON file. The uploaded raster declaration must carry the same boundary SHA-256. A missing boundary or checksum mismatch places the profile on hold.

The API transforms validated WGS84 boundary geometries into the raster CRS and rasterizes the polygon geometry in bounded 512 by 512 windows. It counts pixel centres inside the actual study boundary and determines how many of those centres fall within the raster extent. The report records both counts, the coverage fraction and the overlap window. A profile is held when fewer than 99% of boundary pixel centres fall within the raster grid. The API also reads band 1 in the same bounded windows. Within the boundary, it counts valid, NoData and non-finite pixels and records the observed minimum and maximum. It screens WorldPop values for non-negative counts, Sentinel-2 NDVI for the -1 to 1 range, WorldCover for the 11 documented class codes, and Landsat LST against broad physical bounds when units are Celsius or Kelvin. At least one finite, non-NoData pixel must be present.

Grid checks also require a finite, non-degenerate affine transform and a north-up, unrotated, square-pixel grid. Landsat LST and Sentinel-2 NDVI require projected metre grids and are screened against 30 m and 10 m resolution respectively. Native WorldPop and ESA WorldCover grids are allowed to use geographic CRS. For geographic grids, approximate horizontal and vertical pixel sizes in metres are calculated geodesically at the raster centre. WorldPop is compared with its declared 100 m or 1 km nominal resolution, and WorldCover with 10 m, using a 15% tolerance to account for geographic grid scale variation. Projected grids use tighter product-specific tolerances.

The value checks read only band 1 cells whose centres fall inside the active boundary, using bounded 512 by 512 windows. They do not validate all bands, scale/offset calibration, QA masks, source scene identity, exact alignment with another dataset, or a valid ward/planning-area crosswalk. A valid-pixel count is not a measure of population or land area. These checks do not authorize administrative rankings or publication. Rasters remain pending independent review.


## Cross-dataset raster grid compatibility

When a dataset-specific raster is uploaded, the API compares its CRS and affine grid with up to 25 previously stored raster artifacts. A reference is eligible only when its stored bytes still match its SHA-256, its intake profile records a passed active-boundary checksum check, and the checksum matches the candidate's active study boundary.

Comparison outcomes are deliberately distinct:

- `grid_aligned`: equivalent CRS and pixel vectors, with origins separated by whole pixel offsets.
- `resampling_required`: same CRS but different pixel vectors or pixel size.
- `origin_mismatch`: same CRS and pixel vectors, but origins do not fall on the same pixel lattice.
- `reprojection_required`: different CRSs.
- `hold_*`: missing or invalid CRS/transform metadata.

The result records both CRS values, pixel resolutions, affine transforms, origin offsets when relevant, and the next required preparation step. It also records raster dimensions, full bounds, and the intersection of the two raster extents. A matching pixel lattice with disjoint extents is reported separately as `grid_aligned_no_overlap`. The API does not reproject, resample, snap, aggregate or combine raster values. Different native resolutions are not treated as a failed source dataset; they require an explicit target grid and resampling method before cell-wise analysis.

Grid alignment alone does not establish equivalent units, temporal comparability, matching NoData masks, calibration, pixel semantics or scientific validity. The comparison is a preparation gate, not permission to combine indicators.


### Shared raster valid-data support

For raster pairs with the same native pixel vectors, aligned origins and overlapping extents, intake also performs a bounded comparison of finite, non-NoData support. It reads band 1 in row chunks, with a 20-million-cell overlap ceiling. The report includes overlap pixel count, valid pixel counts for each raster, pixels valid in both, pixels valid in either, shared-valid fraction, and Jaccard overlap of valid masks.

This comparison evaluates masks only. It never compares or combines pixel values. Different resolutions, CRSs, origin lattices or disjoint extents do not receive a mask comparison. A matching valid-data mask does not establish equivalent units, calibration, time periods, QA policy or scientific meaning.


## Raster comparison validation evidence snapshots

Each eligible cross-dataset raster comparison now includes a versioned validation-evidence snapshot. The snapshot records both artifact IDs and SHA-256 values, source-version declarations, profile screening states, active-boundary checksum, file-derived profile checks, grid-comparison disposition and valid-data support metrics when available. It includes a capture timestamp and a canonical JSON SHA-256 digest.

The snapshot status is explicitly `screening_evidence_only`; `approval_granted` is always false. The digest detects later changes to the snapshot content but is not a digital signature, trusted timestamp, reviewer identity or proof of source authenticity. Profile checks and declarations remain screening evidence. A human reviewer must assess source authority, licence, temporal alignment, scientific suitability and intended analytical use before approval.


## Reviewer sign-off for raster comparison evidence

The artifact intake API provides an append-only reviewer-decision history for each uploaded dataset. Review actions require an active Supabase Auth access token verified against the project's Auth user endpoint:

- `GET /api/v1/data-intake/artifacts/{dataset_id}/reviews` returns the ordered event history and verifies the event hash chain.
- `POST /api/v1/data-intake/artifacts/{dataset_id}/reviews` records a decision against one exact stored comparison-evidence SHA-256 and candidate artifact SHA-256.
- Decisions are `approve_screening_evidence`, `reject_screening_evidence` or `request_revision`. A reason and expected history version are required. The API derives the reviewer subject and roles from the verified Supabase user record, never from browser-supplied role fields.
- `artifact_reviewer` accounts can reject evidence or request revision. `artifact_approver` accounts can approve, reject or request revision. Approval requires an approver role.
- The uploader identity is captured from the verified Supabase user record when a session is present. Review actions are blocked for legacy or anonymous uploads without a verified submitter. The uploader cannot review their own artifact.
- An approver must differ from the most recent reviewer of the same evidence snapshot. Stale review versions remain rejected.
- A held profile cannot receive an approval disposition. Missing, changed or mismatched artifact bytes and stale evidence snapshots are rejected.
- Each event records the authenticated subject, resolved roles, verified-identity flag, timestamp, decision, rationale, candidate/reference hashes, intended use, previous event hash and its own event hash. Event files are created exclusively and are not overwritten.
- The expected-version check rejects stale submissions. The event chain detects altered, removed, reordered or inconsistent records.

The browser signs in through the project's Supabase Auth service using the pinned `@supabase/supabase-js` client. The browser forwards the current Supabase access token to the API. The API calls the project's `/auth/v1/user` endpoint with the publishable key and bearer token on every protected upload or review request. It does not accept the old project-minted HS256 reviewer tokens.

- Frontend configuration uses `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`. The current project URL and publishable key are public client configuration, not service credentials.
- Backend configuration uses `HEATADAPT_SUPABASE_URL` and `HEATADAPT_SUPABASE_PUBLISHABLE_KEY`. The API never uses a service-role key to verify an end-user session.
- The API records the verified Supabase user UUID as the submitter or reviewer. It reads permissions only from `user.app_metadata.heatadapt_roles`, an array containing `artifact_reviewer` and/or `artifact_approver`. It ignores `user_metadata` for authorization.
- Assign or revoke roles only through a trusted Supabase Auth administrative process. Never let the browser update `app_metadata` or grant its own roles. Do not add these roles to public user-editable profile fields.
- The frontend stores the session in tab-scoped `sessionStorage`, refreshes access tokens through the Supabase SDK, and validates the restored account through Supabase Auth.
- Auth verification calls the Auth user endpoint for each protected request. Invalid, expired, revoked or suspended sessions are rejected. If Supabase Auth is unavailable, the API fails closed.
- The repository does not expose a service-role key or provide a self-service role-grant interface. An administrator must provision the account roles before reviewers can act.

The hash chain is not a digital signature or trusted timestamp. Approval applies only to the identified screening-evidence snapshot and intended use. It does not approve scientific validity, certify source authority, promote the catalogue or authorize policy rankings. Durable transactional storage and operational key/session management remain production requirements.
