// Phase 4 Prompt 2: export native ASTER GED evidence for Blantyre.
// Run in the Earth Engine Code Editor under project urban-heat-intelligence-malawi.
// Source: NASA/ASTER_GED/AG100_003 (ASTER GED V003, 2000-2008).
var studyArea = ee.FeatureCollection(
  'projects/urban-heat-intelligence-malawi/assets/blantyre_city_2018_earth_engine'
);
var geometry = studyArea.geometry();
var ged = ee.Image('NASA/ASTER_GED/AG100_003');
var nativeProjection = ged.select('emissivity_band13').projection();

var band13 = ged.select('emissivity_band13');
var band14 = ged.select('emissivity_band14');
var numObs = ged.select('num_obs');
var sdev13 = ged.select('emissivity_sdev_band13');
var sdev14 = ged.select('emissivity_sdev_band14');

// ASTER GED stores emissivity as integer values scaled by 0.001.
// num_obs records the number of ASTER observations contributing to a pixel.
// Retain both native masks and the explicit joint-valid flag in the export.
var jointValid = band13.gt(0)
  .and(band14.gt(0))
  .and(numObs.gt(0))
  .rename('ged_joint_valid')
  .toByte();

var exportImage = ee.Image.cat([
  band13.rename('emissivity_band13'),
  band14.rename('emissivity_band14'),
  numObs.rename('num_obs'),
  sdev13.rename('emissivity_sdev_band13'),
  sdev14.rename('emissivity_sdev_band14'),
  jointValid
]).unmask(-9999);

print('ASTER GED dataset', ged);
print('ASTER GED bands', ged.bandNames());
print('Native projection', nativeProjection);
print('Native nominal scale (m)', nativeProjection.nominalScale());
print('Study boundary area (m2)', geometry.area(1));
print('Joint-valid native cell count', jointValid.reduceRegion({
  reducer: ee.Reducer.sum(),
  geometry: geometry,
  crs: nativeProjection,
  crsTransform: nativeProjection.transform(),
  maxPixels: 1e8,
  tileScale: 4
}));
print('Joint-valid native area (m2)', ee.Image.pixelArea()
  .updateMask(jointValid.eq(1))
  .reduceRegion({
    reducer: ee.Reducer.sum(),
    geometry: geometry,
    crs: nativeProjection,
    crsTransform: nativeProjection.transform(),
    maxPixels: 1e8,
    tileScale: 4
  }));

Map.centerObject(studyArea, 11);
Map.addLayer(jointValid.selfMask(), {palette: ['f28e2b']}, 'ASTER GED joint-valid support');
Map.addLayer(studyArea, {color: '4b83c3'}, 'Blantyre study boundary', false);

Export.image.toDrive({
  image: exportImage,
  description: 'Blantyre_ASTER_GED_AG100_003_native_support',
  folder: 'urban_heat_intelligence',
  fileNamePrefix: 'blantyre_aster_ged_ag100_003_native',
  region: geometry,
  crs: nativeProjection.crs(),
  crsTransform: nativeProjection.transform(),
  maxPixels: 1e8,
  fileFormat: 'GeoTIFF',
  formatOptions: {
    cloudOptimized: true,
    noData: -9999
  }
});
