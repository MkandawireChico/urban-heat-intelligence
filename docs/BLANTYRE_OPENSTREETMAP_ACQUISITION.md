# Blantyre OpenStreetMap context acquisition

## Source decision

Use the public Geofabrik Malawi PBF as the reproducible country-level source snapshot, then extract Blantyre features locally. Keep the existing Overpass workflow as a lighter alternative for a focused feature query. Neither source is an authoritative inventory.

Official source: https://download.geofabrik.de/africa/malawi.html
Technical extract notes: https://download.geofabrik.de/technical.html
OpenStreetMap licence and attribution: https://www.openstreetmap.org/copyright

Geofabrik publishes a public Malawi .osm.pbf extract and documents a daily update process. The latest-file page changes over time. Record the exact file URL, byte size, HTTP Last-Modified value where supplied, OSM replication timestamp, retrieval time and SHA-256 at acquisition. Prefer a dated snapshot over a moving latest URL when reproducibility matters. Geofabrik's country clipping polygon is a distribution boundary, not a Blantyre study boundary.

## Intended Blantyre feature groups

- Buildings: building footprints and mapped building types.
- Transport: roads, paths, rail and other mapped transport ways.
- Green and blue context: parks, recreation grounds, grass, natural vegetation, waterways and water bodies.
- Services: health, education, community and other amenity points or polygons.
- Supporting context: land use and natural features relevant to interpreting urban form.

Preserve original OSM identifiers and tags. Do not infer building occupancy, roof material, population, service quality, shade, access quality or heat exposure from feature presence alone. Category counts may overlap.

## Existing focused Overpass workflow

Run:

```bash
python -m pip install -e ".[geo]"
python scripts/acquire_blantyre_osm_context.py \
  --boundary data/boundaries/processed/blantyre_city_2018.geojson \
  --output data/raw/blantyre_osm_context.geojson
```

The command writes a GeoJSON FeatureCollection and a JSON sidecar. The sidecar records retrieval time, Overpass base timestamp when returned, query categories, provisional boundary checksum, feature counts and output checksum.

This workflow is a focused, smaller download. Its limitations:
- It queries tagged nodes and ways, not relations or relation-only multipolygon geometries.
- It queries a padded bounding box and clips locally to the provisional boundary.
- It includes building, highway, amenity, landuse and natural tags only. It is not a complete OSM extract.
- Category counts overlap when one feature has multiple queried tags.

Do not describe the Overpass result as a complete Blantyre OSM database.

## Country PBF acquisition and extraction

Download the public malawi-latest.osm.pbf from the official Geofabrik Malawi page. Inspect the page for current size and OSM data timestamp first. Store the PBF under data/raw/osm/ and create a sidecar containing:

- Exact source URL and retrieval UTC timestamp.
- Geofabrik file modification date and OSM data timestamp.
- Downloaded byte size and SHA-256.
- Tool name and version used for extraction.
- Exact Blantyre boundary filename, status and SHA-256.
- Extraction command, selected tags and resulting feature counts.
- ODbL licence and attribution.

Use Osmium or another documented OSM PBF processor to extract the provisional Blantyre polygon. Keep the original PBF immutable. Convert the clipped result to a project-friendly format only after validating geometry and retaining OSM type, ID and tags. Confirm the extraction method retains ways and multipolygon relations crossing the clipping boundary.

Do not use Geofabrik's Malawi polygon as the study-area boundary. Use the project boundary only for local extraction, and label all outputs provisional until the Blantyre boundary is reconciled with an authoritative custodian.

## Quality checks before analytical use

1. Verify the download checksum and metadata sidecar.
2. Confirm the PBF parses without errors and record processor warnings.
3. Confirm output CRS, geometry validity, non-empty geometries and study-area intersection.
4. Check feature IDs for duplicates and preserve OSM object type.
5. Report counts by geometry type and tag family, with overlapping categories identified.
6. Compare mapped building and road patterns against independent imagery or authoritative references where available. Visual agreement is not a formal accuracy assessment.
7. Inspect edge clipping, multipart geometries, invalid geometries and features crossing the study boundary.
8. Record the OSM base timestamp. OSM is continuously edited, so the snapshot is time-specific.
9. Display OpenStreetMap attribution and identify the Open Database License (ODbL) for public outputs. Review share-alike obligations before redistributing a derived database.

## Interpretation limits

OpenStreetMap is volunteered geographic information. Coverage, positional accuracy, tagging practice and update frequency vary by place and feature class. Missing mapped features do not establish real-world absence. OSM-derived counts and densities describe mapped content, not population, accessibility, service quality, heat exposure or intervention priority.

The current Blantyre boundary is a provisional 2018 World Bank-derived geometry. It is not an authoritative current city or ward boundary. Do not publish ward-level OSM comparisons until official geography is reconciled.

## Current acquisition status

Source and licence have been checked. The repository already contains the focused Overpass acquisition command. No Malawi PBF, Blantyre-clipped PBF, OSM GeoJSON, feature counts or file checksum have been acquired or validated in this work session. Keep acquisition pending until files and sidecars exist and pass the checks above.
