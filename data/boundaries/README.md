# Blantyre boundary data

The user supplied `blantyre_boundary_package.zip`. The package was inspected on 2026-12-21. Its embedded original source archive SHA-256 matches the checksum already recorded in this repository. The archive is therefore verified against the previously recorded source file. The data remains a 2018 provisional boundary, not a current legally authoritative boundary.

The archive contains one polygon layer, `MWI_BlantyreCity`, with 26 polygon features in EPSG:32736. The source package describes them as wards, but the 26 features have not been reconciled to the 23 wards listed in the NSO 2018 census table. Do not join NSO ward population to these polygons or label results as census-ward results until a reviewed crosswalk exists. The archive does not contain a separate city-outline feature. The delivered city outline is a dissolved union of the 26 polygons.

Source provenance, archive integrity verification, feature counts, geometry checks and limitations are recorded in `BOUNDARY_QA_REPORT.json`. The uploaded package contains the full-resolution GeoJSON and GeoPackage files. The package itself is retained as a conversation upload; the binary GeoPackage and source ZIP are not committed to Git. Extract the package into `data/boundaries/` from the repository root. The API looks for `data/boundaries/processed/blantyre_wards_2018.geojson` by default.

The user-facing processed package includes (provided in the verified upload):
- `blantyre_wards_2018.geojson` (26 ward polygons, EPSG:4326)
- `blantyre_city_2018.geojson` (derived city outline, EPSG:4326)
- `blantyre_boundaries_2018.gpkg` (wards and city_boundary layers, EPSG:32736)
- `BOUNDARY_QA_REPORT.json`

The source `TOTAL` field is zero for every feature. Do not interpret it as population. Use `TA_NAME` for ward display names; preserve all original attributes for provenance.

Attribution: World Bank. Malawi City Extents. Blantyre City shapefile, last updated 24 February 2018. Licensed under CC BY 4.0.

Structural geometry checks were independently reproduced against the uploaded files. The processed ward union exactly equals the derived city polygon. This does not establish legal authority, completeness, positional accuracy, absence of gaps or equivalence with the 23 NSO census wards. Compare with current Blantyre City Council and National Spatial Data Centre records before policy-facing use.


## API integration

The read-only API returns this ward GeoJSON only after structural validation. If the extracted file is stored elsewhere, set `HEATADAPT_BOUNDARY_GEOJSON` to its path. The dashboard draws the ward polygons as a boundary-only layer. No heat, population or exposure values are inferred from the boundary file.

## Rebuilding the provisional geometry in a fresh checkout

The full-resolution vector files and source ZIP are intentionally not committed to Git. If the separately supplied boundary delivery package is not present in the working copy, reacquire the original World Bank archive and verify its recorded SHA-256 before processing:

```bash
mkdir -p data/raw/boundaries data/boundaries/processed
curl -L --fail --retry 3 \
  "https://datacatalogfiles.worldbank.org/ddh-published/0042046/1/DR0052566/mwi_blantyrecity.zip" \
  -o data/raw/boundaries/mwi_blantyrecity.zip
shasum -a 256 data/raw/boundaries/mwi_blantyrecity.zip
```

The expected archive SHA-256 is `8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7`. Stop if the checksum differs. If it matches, run:

```bash
python scripts/prepare_world_bank_boundary.py \
  --archive data/raw/boundaries/mwi_blantyrecity.zip \
  --output data/boundaries/processed/blantyre_city_2018.geojson \
  --planning-areas-output data/boundaries/processed/blantyre_wards_2018.geojson
```

The preparation script independently checks the archive checksum, source layer name, 26-feature count, EPSG:32736 CRS and geometry validity. It creates a dissolved provisional city outline and preserves the 26 source polygons as separate provisional planning areas. This does not resolve their mismatch with the 23 NSO 2018 census wards or establish current legal boundary status. Do not use the output as an official boundary.
