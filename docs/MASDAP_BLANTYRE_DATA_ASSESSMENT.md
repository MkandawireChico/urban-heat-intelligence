# MASDAP dataset assessment for Blantyre Urban Heat Intelligence

Assessment date: 2026-12-21

## Portal and access

MASDAP (Malawi Spatial Data Platform) is the National Spatial Data Center's public spatial data platform. The portal advertises boundaries, buildings, climate, elevation, health, land cover, nature, places, population, transportation and water.

Portal: https://www.masdap.mw/
Developer documentation: https://www.masdap.mw/developer/

The developer page documents GeoNode/GeoServer services: WMS for map display, WFS for vector features, WCS for raster coverages and CSW for catalogue metadata search. WFS supports outputs such as GeoJSON and GML.

Published service endpoints:
- Dataset API: https://www.masdap.mw/api/datasets/
- WMS: https://www.masdap.mw/geoserver/ows?service=WMS&version=1.1.1&request=GetCapabilities
- WFS: https://www.masdap.mw/geoserver/ows?service=WFS&version=1.1.0&request=GetCapabilities
- WCS: https://www.masdap.mw/geoserver/ows?service=WCS&version=1.1.1&request=GetCapabilities
- CSW: https://www.masdap.mw/catalogue/csw?service=CSW&version=2.0.2&request=GetCapabilities

## Candidate records verified in catalogue metadata

### 1. Blantyre boundary

- Record: blantyre_boundary
- Metadata: https://www.masdap.mw/catalogue/csw_to_extra_format/c874a25e-52a1-4fd0-b1a3-49dee9031ce7/blantyre_boundary.html
- Resource ID: c874a25e-52a1-4fd0-b1a3-49dee9031ce7
- Publication date: 2019-01-16.
- Extent: EPSG:32736, approximately 684256 to 729506 east and 8228404 to 8302343.5 north.
- Licence: not specified.
- Assessment: priority candidate for independent boundary comparison only. Metadata does not establish legal authority, current status, ward structure, source lineage or positional accuracy. Do not replace the provisional World Bank boundary until geometry and custodian are verified.

### 2. SRTM Color Relief

- Metadata: https://www.masdap.mw/catalogue/csw_to_extra_format/4bf92f18-584a-11e3-b58b-12313d0244c1/SRTM%20Color%20Relief.html
- Resource ID: 4bf92f18-584a-11e3-b58b-12313d0244c1
- Publication date: 2013-11-28.
- Description: processed SRTM elevation, described as 90 m; Malawi extent; EPSG:4326.
- Licence: not specified.
- Assessment: possible terrain-context reference, not the primary fine-scale urban terrain input without verifying underlying raster, source version, void filling, vertical units and local coverage.

### 3. Malawi Landcover 2010 Scheme I

- Metadata: https://www.masdap.mw/catalogue/csw_to_extra_format/acf10dec-b97d-11e3-95bc-12313d0244c1/Malawi%20Landcover%202010%20Scheme%20I.html
- Resource ID: acf10dec-b97d-11e3-95bc-12313d0244c1
- Publication date: 2014-04-01.
- Description: Landsat-derived 30 m land-cover product for the 2010 epoch, temporal extent 2009-2011; EPSG:32736.
- Metadata reports Malawi overall accuracy 83.0937% (1445/1739) and kappa 0.7744.
- Licence: not specified.
- Assessment: historical comparison candidate only. Accuracy figures are product-level metadata, not a Blantyre-specific accuracy assessment. Confirm class schema, validation sample, source files, exact epoch and permission before use.

### 4. Land Use, Land Cover 2016

- Metadata: https://www.masdap.mw/catalogue/csw_to_extra_format/cd395340-ae21-11e9-a1cd-0242ac160003/Land%20Use%2C%20Land%20Cover%202016.html
- Resource ID: cd395340-ae21-11e9-a1cd-0242ac160003
- Publication date: 2019-07-24.
- Description: 2016 land-cover map clipped from Sentinel-2 global land-cover data; EPSG:4326.
- Licence: not specified.
- Assessment: candidate historical comparison only. Metadata does not identify exact source product/version, classification scheme, local validation or redistribution terms.

## Relevance ranking

| Candidate | Potential use | Decision |
|---|---|---|
| Blantyre boundary | Independent geometry comparison | Inspect geometry and lineage; do not adopt as authoritative yet |
| SRTM Color Relief | Regional terrain context | Low priority; seek original DEM and validate resolution/vertical metadata |
| Malawi Landcover 2010 | Historical land-cover context | Optional after licence and class review |
| Land Use, Land Cover 2016 | Historical land-cover comparison | Optional; metadata and licence gaps prevent adoption |

MASDAP also lists health, transportation, water, population and hazard categories. This assessment did not verify specific current Blantyre health-facility, road, water-network, population or flood dataset records with usable metadata. Treat those themes as catalogue search targets, not confirmed available downloads.

## Download and validation protocol

1. Record title, resource ID, publication/update date, owner, responsible organisation, contact, geographic extent, CRS, scale/resolution, temporal coverage, quality statement and licence.
2. Confirm public access and obtain a direct downloadable resource or functioning WFS/WCS endpoint.
3. Record exact service URL, layer name, request parameters, retrieval UTC timestamp, response status, content type and file size.
4. Save the original response unchanged and calculate SHA-256.
5. Validate actual geometry/raster: CRS, bounds, feature/pixel count, geometry validity, NoData, units, class codes and overlap with provisional Blantyre boundary.
6. Compare candidate boundary geometry with the existing 2018 World Bank-derived boundary. Investigate differences rather than automatically selecting the newest record.
7. Obtain custodian clarification where licence, legal status, provenance or redistribution terms are missing.
8. Keep source files, processed outputs and metadata sidecars separate. Never overwrite the original download.
9. Record why each layer was accepted, rejected or retained only as contextual evidence.

## Current status

MASDAP portal, service documentation and four candidate catalogue metadata records were located. Direct data binaries and service responses were not downloaded or validated in this assessment. No MASDAP layer is marked acquired. Licence status is unspecified on the four reviewed candidate records. The Blantyre boundary record is not evidence of an authoritative current city boundary.

Portal pages are discoverable through indexed metadata, but direct page/API opening was not successful in the research interface. Test the published endpoints from the project environment before acquisition. This is an access limitation, not evidence the services are offline.
