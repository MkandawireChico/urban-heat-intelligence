# Phase 3 Prompt 5: OpenStreetMap extract and attribution verification

Date: 31 December 2026
Repository: MkandawireChico/urban-heat-intelligence
Branch: phase3/prompt-5-osm-extract-attribution-verification

## Source lineage

The existing sidecar identifies an Overpass API acquisition, not a Geofabrik Malawi PBF. It records OpenStreetMap contributors as provider, endpoint https://overpass-api.de/api/interpreter, 16 spatial batches, OSM base timestamp 2026-12-26T06:32:34Z and retrieval timestamp 2026-12-26T06:38:15.397752+00:00. The selected tag groups are building, highway, amenity, healthcare, leisure, landuse, natural and waterway. The acquisition queries tagged nodes and ways. It does not query relations or relation-only multipolygons.

Recorded uncompressed GeoJSON SHA-256: 43a942438268325c9b43c8551186dc4a1d9293cc21260b5ff463a96f33a4a9f5.
Recorded compressed payload SHA-256: dcde81000c030a06bb4a8e68a7c1ab28091e4f7dc26283b3827e3f297a1515cd.
Recorded sidecar SHA-256: 836e065d44dcd774801d89b53853868f8512919ee96c1870e4c1bc1b1e9a65dc.

The raw payload and sidecar are runtime files installed from the checksum-pinned deployment data bundle. They are not tracked in Git.

## Boundary and clipping

The source sidecar records the dissolved Blantyre boundary SHA-256 b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73 and marks the boundary provisional and non-authoritative. The acquisition code queries the exact boundary bounding box, then intersects supported node/way geometries with the dissolved boundary before writing the GeoJSON. The verifier checks active boundary lineage, unique OSM type/ID references, tags, geometry validity, non-empty geometries, boundary containment, payload checksums and sidecar counts.

## Licence and attribution

Licence: Open Database License (ODbL).
Required attribution: © OpenStreetMap contributors.
Public-facing outputs should retain this attribution and link to https://www.openstreetmap.org/copyright. Review ODbL database-rights and share-alike obligations before redistributing an OSM-derived database. Attribution alone does not determine the legal status of a combined or derivative database.

## Interpretation limits

OSM is volunteered geographic information. Geometry checks do not establish positional accuracy, completeness or update frequency. Missing mapped features do not establish real-world absence. Building footprints are not a building registry. Roads are not a road-condition or accessibility survey. Amenities are not a service-capacity inventory. The provisional World Bank-derived 2018 boundary is not an authoritative current city boundary or legal ward layer.

## Execution

The workflow tests the verifier with synthetic fixtures for gzip decoding, successful validation, duplicate references, outside-boundary geometry, sidecar category counts and checksum rejection. It installs the checksum-pinned bundle into an isolated temporary data root so pre-existing repository files cannot conflict with immutable bundle contents. It then verifies the actual compressed OSM payload, sidecar and boundary and emits a JSON artifact.

A successful commit does not establish data-byte verification. If bundle secrets or installation fail, report data verification as blocked.

No source data was refreshed. No branch was merged and no deployment was performed.
