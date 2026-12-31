# Phase 1 Prompt 14: Original raster and analytical reproducibility

Audit date: 31 December 2026
Audit base: `142c420108360a24fd90e4c27f99d9914b3a9b24`
Working branch: `phase1/prompt-14-original-raster-reproducibility`

## Decision

**PARTIAL PASS.** The repository now has a consolidated original-raster reproducibility register at `data/original_raster_reproducibility_register.json`. The register consolidates source identifiers, acquisition windows, recorded checksums, processing-sidecar references, key raster metadata and known limitations.

This is a metadata and provenance reconciliation. It is not a fresh binary-integrity audit or a successful end-to-end raster rebuild. No original raster bytes were downloaded or re-hashed in this prompt.

## Scope and evidence

The audit reviewed the current source provenance register, analytical asset inventory, WorldPop acquisition record, Landsat scene-selection record, Landsat processing sidecar, all four Sentinel-2 processing sidecars, the WorldCover processing sidecar, and the live Supabase Storage inventory.

The live `uhi-datasets` bucket contains 22 objects totalling 14,867,350 bytes. It contains no TIFF or GeoTIFF object. The repository analytical inventory records zero tracked raster binaries and six tracked raster sidecars.

The connected Supabase project exposes read-only SQL and project metadata through the available connector. It exposes no Storage object download/export operation. The Edge Functions listing is empty. The current bucket policies permit reads under `published/` but do not grant access to incoming source rasters. No policy was changed.

## Findings by source

### WorldPop 2024

The register records the WorldPop Global2 R2025A v1 2024 constrained raster, 29,076,731 bytes, with SHA-256 `44a4f8a9ead22000bcfdf0df81861194cffe55757a02c1ebc5289f572bc06b88`.

The provenance record contains a detailed technical validation summary for a 3,895 × 9,314 Float32 GeoTIFF in EPSG:4326. It records 4,994,848 valid cells and a NoData value of -99999. The source is an alpha-release modelled estimate, not a census.

The acquisition and validation are documented as having occurred in the user's earlier local workflow. This prompt did not repeat the download or validation. The original raster is absent from Git and Storage.

### Landsat 8/9 Collection 2 Level-2

Five L2SP scenes are recorded for the 1 September to 30 November 2025 discovery window. The standard scene cloud threshold is 20%.

The tracked 14 September scene sidecar records hashes for its four processing inputs and its derived LST output. The central provenance register records successful local download and validation statuses for all five scenes. It does not preserve individual input hashes for the other four scenes in the current Git tree.

The five-scene thermal audit reports 946 raw ST_B10 union cells (0.3602%), 362 post-QA union cells (0.1378%), and zero common post-QA pixels across 262,667 diagnostic grid cells. The documented 0.99% coverage target is not met. The source grids differ and need an explicit alignment method. Thermal publication remains held.

### Sentinel-2 L2A

All four tracked NDVI processing sidecars contain B04, B08 and SCL source checksums, scene identifiers, acquisition dates, reflectance scaling declarations, SCL exclusions, resampling method and derived NDVI output checksums.

The source bands and derived NDVI TIFFs are absent from Git and Storage. The sidecars provide recorded checksum declarations, not a fresh byte-level check.

The 28 November scene has 29.646868% cloud cover. It came from a separate expanded search with an 80% threshold and is excluded from the current integrated join. All four summaries remain review_required.

### ESA WorldCover 2021

The tracked WorldCover processing sidecar and the current `source_provenance_current.json` record agree on the clipped-raster SHA-256:
`fd3695cf9c3d799dd8174f6e4c7baef4577186baed6eeed286e7f705498d8f66`.

The source tile checksum is recorded as `10c42fbe66adeed913f2649ad0414e1f70382df46df616c5b7f89b98e5bca819`. The older analytical asset inventory snapshot still reports a null value for the provenance field. Treat that snapshot field as stale. The current source provenance and sidecar agree.

The source and clipped raster binaries are absent from Git and Storage. Local Blantyre thematic accuracy has not been assessed. The indicator remains review_required.

## Reproducibility gaps

1. Original source and derived raster binaries are not retained in Git or the live Storage bucket.
2. The original WorldPop raster has a recorded checksum and prior local validation evidence, but no fresh binary verification was possible in this prompt.
3. Four Landsat scenes lack persisted per-asset SHA-256 values in the current repository. Their earlier local validation statuses do not replace an accessible checksum manifest.
4. Sentinel-2 checksum declarations are present in tracked sidecars, but source and derived raster bytes are not available for re-verification.
5. The current analytical asset inventory contains a stale WorldCover provenance-null finding. The current source provenance file and processing sidecar agree.
6. No raster pipeline was re-executed. No claim of reproducible end-to-end regeneration is made.

## Change control

- Work was performed through the connected GitHub and Supabase project tools. No terminal commands were requested from the user's Mac.
- Supabase access was read-only.
- No Storage objects, registry rows, bucket settings or policies were changed.
- No manual deployment or production promotion was triggered. Vercel Git integration later auto-created preview builds for commits on the working branch; see Prompt 16.
- The connected branch `redesign/blue-interface-foundation` was not updated.
- No tests or raster rebuilds were executed.

## Result

The repository now has a consolidated, source-specific reproducibility register. Metadata consistency improved, and the stale WorldCover inventory finding has been identified.

**Original raster byte integrity and end-to-end analytical reproducibility remain unverified.** The next technical requirement is to preserve the missing Landsat per-scene checksums and provide a server-side path to the original raster bytes without changing private Storage access controls.
