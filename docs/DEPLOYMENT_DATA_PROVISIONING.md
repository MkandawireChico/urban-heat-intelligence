# Deployment data provisioning

The API reads immutable processed data from `data/`, while raw and processed
datasets are excluded from Git. Render therefore installs a checksum-pinned ZIP
before starting Uvicorn. The installer refuses missing, unexpected, altered or
conflicting files and verifies the OSM gzip payload against its provenance
sidecar and the provisional study boundary. No database or evidence files are
included in the bundle.

The approved file list, source checksums and three reproducible CSV outputs are
recorded in `data/deployment_data_manifest.json`. It covers:

- The provisional city and 26-area boundaries, with sidecars.
- The integrated dataset, WorldPop planning-area summary, Sentinel-2 summaries
  and CSVs, WorldCover summary and CSV, and OSM area report and CSV.
- The indicator profile, review and readiness reports, the registry manifest
  and all 15 source CSVs.
- The compressed OSM geometry extract and its matching sidecar.
- The source and provenance JSON files used by the API.

The separate `/api/v1/analytical-screening` report is not present in the
verified local data set. That endpoint will continue to return its explicit
503 response until a genuine, provenance-checked screening report is supplied;
the provisioning process does not create one.

## Build the immutable bundle

Run this from a checkout containing the locally verified processing inputs.
The source rasters, raster reports, boundaries and all non-generated runtime
files must match the pinned hashes in the manifest.

```sh
python -m pip install -e ".[api,geo]"
python -m heatadapt.deployment_data build --output /tmp/uhi-deployment-data.zip
```

The build command reruns:

- `heatadapt-compile-sentinel2-ndvi` for 4 September and 16 October 2025 using
  the pinned NDVI rasters/reports, provisional planning areas and city
  boundary.
- `heatadapt-compile-worldcover` using the pinned clipped WorldCover raster
  and report with the same boundary inputs.

It compares the resulting records with the existing verified JSON summaries,
serializes the CSVs deterministically, enforces their pinned output checksums
and `review_required` status, validates the other runtime assets, then creates
a ZIP containing only the manifest-approved paths. The command prints
`bundle_sha256`; retain that exact value with the immutable artifact.

The existing private Supabase Storage bucket is `uhi-datasets`. An operator
uploads a verified bundle to the immutable object path
`deployment/uhi-deployment-data-<sha256>.zip`. The object name includes the
archive checksum, and uploads do not overwrite existing objects. The uploader
and downloader both verify the pinned archive SHA-256; installation verifies it
again before extraction.

The existing bucket has a 45 MB per-file limit. The provisioning command
enforces that limit before upload. Do not make the bucket public or change its
Storage policies. Supabase's current `sb_secret_...` key is an opaque API key,
not a JWT: send it in the `apikey` header only, never as `Authorization:
Bearer`. Secret keys bypass Storage RLS policies and have broad server-side
privileges, so use a dedicated key, keep it only in server-side secret stores,
and rotate it if exposed. See Supabase's [API key
guide](https://supabase.com/docs/guides/getting-started/api-keys),
[private-download guide](https://supabase.com/docs/guides/storage/serving/downloads),
[resumable-upload guide](https://supabase.com/docs/guides/storage/uploads/resumable-uploads),
and [Storage access-control
guide](https://supabase.com/docs/guides/storage/security/access-control).
The uploader uses Supabase's TUS endpoint in 6 MiB chunks because the verified
bundle is larger than the 6 MB threshold for which standard uploads are
recommended. It validates the returned upload location before sending the
secret key to it.

For an authorized manual upload, configure `SUPABASE_URL` with the project URL
and `SUPABASE_SECRET_KEY` with a current `sb_secret_...` key in the shell's
environment, then run:

```sh
python -m heatadapt.deployment_data upload \
  --bundle /tmp/uhi-deployment-data.zip \
  --sha256 ACTUAL_64_CHARACTER_BUNDLE_SHA256
```

The command prints the object path but never prints the key. It refuses to
upload a bundle whose local checksum differs from the supplied SHA-256 and
does not replace an existing object.

## Configure Render

Set the following environment values in the Render service. `render.yaml`
declares them as unsynced values; do not put credentials in the repository:

- `SUPABASE_URL`: the HTTPS project URL shown in the Supabase dashboard.
- `SUPABASE_SECRET_KEY`: a current `sb_secret_...` key, stored as a secret.
- `HEATADAPT_DATA_BUNDLE_SHA256`: the bundle SHA-256 printed by `build`.

`render.yaml` installs the API dependencies and runs
`python -m heatadapt.deployment_data fetch-and-install` before Uvicorn. The
downloader retrieves the private object from `uhi-datasets` at the
checksum-derived path under `deployment/`. It sends the secret key in the
`apikey` header only and rejects redirects. Startup fails clearly if
configuration is missing, authentication fails, the object is missing, the
download fails, the ZIP digest is wrong, any file is absent/altered, OSM gzip
or sidecar provenance fails, or a destination already contains different
bytes. The same preflight can be run locally with:

```sh
python -m heatadapt.deployment_data verify
```

For a local bundle installation, pin the archive digest explicitly:

```sh
python -m heatadapt.deployment_data install \
  --bundle /path/to/uhi-deployment-data.zip \
  --sha256 ACTUAL_64_CHARACTER_BUNDLE_SHA256
```

The full Python GitHub Actions workflow downloads the same private object
before testing. Configure these repository Actions secrets:

- `SUPABASE_URL`
- `SUPABASE_SECRET_KEY`
- `HEATADAPT_DATA_BUNDLE_SHA256`

The workflow does not upload artifacts. Its provisioning step fails if any
required secret is missing, the object cannot be downloaded, or checksum and
manifest validation fail.

The bundle includes the data required by the integrated-dataset, indicator,
vegetation, WorldCover and OSM endpoints. Dataset statuses remain
`review_required`; boundary and OSM source limitations are not promoted or
changed. This provisioning does not make the provisional geography or source
products authoritative.

## Release boundary

The deployment bundle was uploaded to the existing private bucket and
independently downloaded and checksum-verified on 2026-12-28:

- Object: `deployment/uhi-deployment-data-a2268cb20946b1911342d6e5f6d04bf5626bb781194cb3ac90d87cbaa1bdcd27.zip`
- Size: 12,499,813 bytes.
- SHA-256: `a2268cb20946b1911342d6e5f6d04bf5626bb781194cb3ac90d87cbaa1bdcd27`.

Deployment remains pending until the matching
`SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and
`HEATADAPT_DATA_BUNDLE_SHA256` values are configured in Render and GitHub
Actions and startup is verified. The bucket remains private; no bucket or
policy changes were made. No Render deployment, Git commit or push is performed
by the provisioning process.
