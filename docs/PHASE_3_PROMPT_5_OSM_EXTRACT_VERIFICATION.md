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


## Verified runtime result

The GitHub Actions verification completed successfully on 31 December 2026.

- Workflow run: https://github.com/MkandawireChico/urban-heat-intelligence/actions/runs/53030549534
- Run ID: 53030549534
- Verified commit: bee51ecee96ad9c2b7a89e82a8402819c1680fff
- Artifact: phase3-prompt5-osm-extract-verification
- Artifact ID: 18357367053
- Artifact SHA-256: f7091b07ed3b12e92abb32be1ae1b92298c41a5c7d1fa6f49aae60ace6e71db8
- Artifact expires: 2027-03-31T20:06:59Z
- Result: passed_with_scope_limitations

The verified uncompressed GeoJSON payload is 12,422,806 bytes and contains 198,545 features: 184,479 Polygon, 5 MultiPolygon, 13,906 LineString, 67 MultiLineString and 88 Point features. The selected category counts are amenity 236, building 184,150, healthcare 39, highway 13,524, landuse 212, leisure 133, natural 91 and waterway 343.

The uncompressed payload SHA-256 matched the pinned value and the sidecar output checksum. The boundary checksum matched. All nine emitted checks passed. The verifier reported zero duplicate OSM references, invalid identities, empty geometries, invalid geometries or geometries outside the boundary.

The recorded compressed payload checksum and sidecar file checksum remain provenance metadata; the verifier's explicit payload hash comparison is against the uncompressed GeoJSON bytes. The bundle installer separately validates the pinned deployment bundle. The emitted verification report does not claim a separate direct comparison of the sidecar file's own SHA-256.

The verification artifact was downloaded and its JSON report inspected. The machine-readable reference receipt was updated with the actual run, artifact and payload results.

Prompt 5 is complete with the documented scope limitations. No source data was refreshed. No branch was merged and no deployment was performed.
