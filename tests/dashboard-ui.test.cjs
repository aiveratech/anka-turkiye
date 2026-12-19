const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const app = fs.readFileSync(path.join(__dirname, '..', 'app.js'), 'utf8');

test('dashboard DOM contains every statically referenced element id', () => {
  const ids = new Set([...html.matchAll(/\bid=["']([^"']+)["']/g)].map(match => match[1]));
  const referenced = [...app.matchAll(/getElementById\(["']([^"']+)["']\)/g)].map(match => match[1]);
  const missing = [...new Set(referenced.filter(id => !ids.has(id)))];
  assert.deepEqual(missing, [], 'Missing dashboard elements: ' + missing.join(', '));
});

test('dashboard element ids are unique', () => {
  const ids = [...html.matchAll(/\bid=["']([^"']+)["']/g)].map(match => match[1]);
  const duplicates = ids.filter((id, index) => ids.indexOf(id) !== index);
  assert.deepEqual([...new Set(duplicates)], [], 'Duplicate element ids: ' + [...new Set(duplicates)].join(', '));
});

test('comparison controls and geographic focus are present', () => {
  for (const id of ['compareMode', 'imageryCompare', 'compareDateA', 'compareDateB', 'regionFocus', 'applyRegionFocus']) {
    assert.match(html, new RegExp('id="' + id + '"'));
  }
});

test('satellite comparison date utility rejects invalid, out-of-range and identical dates', () => {
  const compare = require('../imagery-compare.js');
  assert.equal(compare.validateDatePair('2026-01-01', '2026-01-01', '2000-02-24', '2026-12-18').reason, 'same-date');
  assert.equal(compare.validateDatePair('1999-12-31', '2026-01-01', '2000-02-24', '2026-12-18').reason, 'out-of-range');
  assert.equal(compare.validateDatePair('2026-02-30', '2026-03-01', '2000-02-24', '2026-12-18').reason, 'invalid-date');
});

test('satellite comparison reports the exact UTC day gap independent of date order', () => {
  const compare = require('../imagery-compare.js');
  assert.deepEqual(compare.validateDatePair('2026-12-17', '2026-12-18', '2000-02-24', '2026-12-18'), {
    valid: true, daysApart: 1, earlier: 'A'
  });
  assert.deepEqual(compare.validateDatePair('2026-12-18', '2026-12-15', '2000-02-24', '2026-12-18'), {
    valid: true, daysApart: 3, earlier: 'B'
  });
});

test('pixel comparison ignores transparent pixels and reports valid coverage', () => {
  const compare = require('../pixel-compare.js');
  const a = { width: 2, height: 1, data: new Uint8ClampedArray([10, 10, 10, 255, 200, 200, 200, 0]) };
  const b = { width: 2, height: 1, data: new Uint8ClampedArray([80, 10, 10, 255, 0, 0, 0, 0]) };
  const result = compare.compareRgba(a, b, { threshold: 24, minCoverage: 0.5 });
  assert.equal(result.valid, true);
  assert.equal(result.validPixels, 1);
  assert.equal(result.ignoredPixels, 1);
  assert.equal(result.changedPixels, 1);
  assert.equal(result.changedPercent, 100);
});

test('pixel comparison refuses mismatched dimensions and insufficient valid coverage', () => {
  const compare = require('../pixel-compare.js');
  const a = { width: 1, height: 1, data: new Uint8ClampedArray([1, 2, 3, 255]) };
  const b = { width: 2, height: 1, data: new Uint8ClampedArray([1, 2, 3, 255, 1, 2, 3, 255]) };
  assert.equal(compare.compareRgba(a, b).reason, 'dimension-mismatch');
  const transparent = { width: 1, height: 1, data: new Uint8ClampedArray([0, 0, 0, 0]) };
  assert.equal(compare.compareRgba(transparent, transparent).reason, 'insufficient-valid-coverage');
});

test('pixel comparison validates options and pixel buffer length', () => {
  const compare = require('../pixel-compare.js');
  const image = { width: 1, height: 1, data: new Uint8ClampedArray([1, 2, 3, 255]) };
  assert.equal(compare.compareRgba(image, image, { threshold: -1 }).reason, 'invalid-options');
  assert.equal(compare.compareRgba({ ...image, data: new Uint8ClampedArray([1, 2]) }, image).reason, 'invalid-pixel-data');
});

test('raster comparison requires matching extent, CRS, dimensions and resolution', () => {
  const compare = require('../pixel-compare.js');
  const base = { date: '2026-12-17', crs: 'EPSG:3857', width: 2, height: 2, bbox: [0, 0, 100, 100], resolutionX: 50, resolutionY: 50 };
  const aligned = { ...base, date: '2026-12-18' };
  assert.equal(compare.validateRasterPair(base, aligned).valid, true);
  assert.equal(compare.validateRasterPair(base, { ...aligned, bbox: [1, 0, 100, 100] }).reason, 'extent-mismatch');
  assert.equal(compare.validateRasterPair(base, { ...aligned, crs: 'EPSG:4326' }).reason, 'crs-mismatch');
  assert.equal(compare.validateRasterPair(base, { ...aligned, resolutionX: 25 }).reason, 'resolution-mismatch');
  assert.equal(compare.validateRasterPair(base, { ...aligned, width: 4 }).reason, 'dimension-mismatch');
});

test('raster comparison rejects invalid and identical dates and gates pixel analysis', () => {
  const compare = require('../pixel-compare.js');
  const metaA = { date: '2026-12-17', crs: 'EPSG:3857', width: 1, height: 1, bbox: [0, 0, 1, 1], resolutionX: 1, resolutionY: 1 };
  const metaB = { ...metaA, date: '2026-12-18' };
  assert.equal(compare.validateRasterPair(metaA, { ...metaB, date: '2026-02-30' }).reason, 'invalid-or-identical-dates');
  assert.equal(compare.validateRasterPair(metaA, { ...metaB, date: '2026-12-17' }).reason, 'invalid-or-identical-dates');
  const pixels = { width: 1, height: 1, data: new Uint8ClampedArray([10, 20, 30, 255]) };
  const result = compare.compareRasterPair({ metadata: metaA, image: pixels }, { metadata: metaB, image: pixels });
  assert.equal(result.valid, true);
  assert.equal(result.changedPixels, 0);
  assert.equal(result.crs, 'EPSG:3857');
});

test('pixel comparison excludes externally masked quality pixels', () => {
  const compare = require('../pixel-compare.js');
  const a = { width: 3, height: 1, data: new Uint8ClampedArray([
    10, 10, 10, 255, 20, 20, 20, 255, 30, 30, 30, 255
  ]) };
  const b = { width: 3, height: 1, data: new Uint8ClampedArray([
    100, 10, 10, 255, 120, 20, 20, 255, 30, 30, 30, 255
  ]) };
  const result = compare.compareRgba(a, b, {
    threshold: 24, minCoverage: 0.3,
    maskA: new Uint8Array([1, 0, 1]),
    maskB: new Uint8Array([1, 1, 1])
  });
  assert.equal(result.valid, true);
  assert.equal(result.validPixels, 2);
  assert.equal(result.maskedPixels, 1);
  assert.equal(result.changedPixels, 1);
  assert.equal(result.changedPercent, 50);
});

test('pixel comparison rejects malformed external quality masks', () => {
  const compare = require('../pixel-compare.js');
  const image = { width: 1, height: 1, data: new Uint8ClampedArray([1, 2, 3, 255]) };
  assert.equal(compare.compareRgba(image, image, { maskA: new Uint8Array([1, 1]) }).reason, 'invalid-mask-data');
});

test('quality mask descriptors distinguish missing data from cloud and shadow masks', () => {
  const compare = require('../pixel-compare.js');
  const noData = compare.createQualityMaskDescriptor('NASA GIBS MODIS_Terra_Data_No_Data', 'no-data');
  assert.equal(noData.valid, true);
  assert.equal(noData.claimsCloudDetection, false);
  assert.match(noData.description, /bulut tespiti yapmaz/);
  assert.equal(compare.createQualityMaskDescriptor('NASA GIBS', 'no-data', { claimsCloudDetection: true }).reason, 'no-data-is-not-cloud-mask');
  assert.equal(compare.createQualityMaskDescriptor('NASA MOD35_L2', 'cloud-shadow').claimsCloudDetection, true);
  assert.equal(compare.createQualityMaskDescriptor('unknown', 'invented-mask').reason, 'unsupported-mask-kind');
});

test('quality masks combine conservatively and report excluded coverage', () => {
  const compare = require('../pixel-compare.js');
  const result = compare.combineQualityMasks(new Uint8Array([1, 0, 1, 1]), new Uint8Array([1, 1, 0, 1]), 4);
  assert.equal(result.valid, true);
  assert.deepEqual([...result.mask], [1, 0, 0, 1]);
  assert.equal(result.excludedPixels, 2);
  assert.equal(result.coverage, 0.5);
  assert.equal(compare.combineQualityMasks(null, null, 4).reason, 'missing-quality-mask');
  assert.equal(compare.combineQualityMasks(new Uint8Array([1]), null, 4).reason, 'invalid-mask-data');
});

test('MODIS cloud mask byte decoder follows documented first-byte fields', () => {
  const modis = require('../modis-cloud-mask.js');
  const decoded = modis.decodeCloudMaskByte0(1 | (3 << 1) | (1 << 3) | (1 << 4) | (1 << 6));
  assert.equal(decoded.valid, true);
  assert.equal(decoded.determined, true);
  assert.equal(decoded.confidence, 'confident-clear');
  assert.equal(decoded.dayNight, 'day');
  assert.equal(decoded.sunglint, false);
  assert.equal(decoded.landWater, 'coastal');
  assert.equal(modis.decodeCloudMaskByte0(256).reason, 'invalid-byte');
});

test('MODIS clear-pixel policy excludes uncertain and undetermined observations', () => {
  const modis = require('../modis-cloud-mask.js');
  const pixels = [1, 7, 0, 3].map(value => modis.decodeCloudMaskByte0(value));
  const result = modis.createClearPixelMask(pixels, { acceptedConfidence: ['confident-clear'] });
  assert.equal(result.valid, true);
  assert.deepEqual([...result.mask], [0, 1, 0, 0]);
  assert.equal(result.clearPixels, 1);
  assert.equal(result.undeterminedPixels, 1);
  assert.equal(result.coverage, 0.25);
  assert.equal(modis.createClearPixelMask(pixels, { acceptedConfidence: ['unknown'] }).reason, 'invalid-confidence-policy');
});

test('MODIS cloud mask byte-array ingestion supports explicit offsets and strides', () => {
  const modis = require('../modis-cloud-mask.js');
  const bytes = new Uint8Array([99, 7, 99, 1, 99, 3]);
  const result = modis.decodeCloudMaskBytes(bytes, { byteOffset: 1, pixelStride: 2, pixelCount: 3 });
  assert.equal(result.valid, true);
  assert.deepEqual(result.pixels.map(pixel => pixel.confidence), ['confident-clear', 'confident-cloudy', 'probably-cloudy']);
  assert.equal(modis.decodeCloudMaskBytes(bytes, { byteOffset: -1 }).reason, 'invalid-layout');
  assert.equal(modis.decodeCloudMaskBytes(new Uint8Array()).reason, 'invalid-byte-array');
});

test('MODIS swath and imagery must share date, CRS and exact pixel grid before masking', () => {
  const modis = require('../modis-cloud-mask.js');
  const grid = { date: '2026-12-17', crs: 'EPSG:3857', width: 2, height: 2, bbox: [0, 0, 100, 100], resolutionX: 50, resolutionY: 50 };
  assert.equal(modis.validateSwathAlignment(grid, { ...grid }).valid, true);
  assert.equal(modis.validateSwathAlignment(grid, { ...grid, date: '2026-12-18' }).reason, 'date-mismatch');
  assert.equal(modis.validateSwathAlignment(grid, { ...grid, bbox: [1, 0, 100, 100] }).reason, 'extent-mismatch');
  assert.equal(modis.validateSwathAlignment(grid, { ...grid, crs: 'EPSG:4326' }).reason, 'crs-mismatch');
  assert.equal(modis.validateSwathAlignment(grid, { ...grid, width: 4 }).reason, 'dimension-mismatch');
});


test('Earth Watch exposes MODIS GeoJSON import and layer controls', () => {
  const earthHtml = fs.readFileSync(path.join(__dirname, '..', 'earth-watch.html'), 'utf8');
  const earthJs = fs.readFileSync(path.join(__dirname, '..', 'earth-watch.js'), 'utf8');
  for (const id of ['modisGeoJsonFile', 'modisGeoJsonStatus', 'clearModisGeoJson']) {
    assert.match(earthHtml, new RegExp('id="' + id + '"'));
  }
  assert.match(earthHtml, /accept="[^"]*geojson/);
  assert.match(earthJs, /GeoJsonDataSource\.load\(collection/);
  assert.match(earthJs, /cloud_mask_byte0/);
  assert.match(earthJs, /gibs_aligned===true/);
  assert.match(earthJs, /100000/);
});

test('MODIS Cloud_Mask display labels decode NASA byte-zero flags in Turkish', () => {
  const modis = require('../modis-cloud-mask.js');
  const value = 1 | (3 << 1) | (1 << 3) | (1 << 4) | (1 << 6);
  const decoded = modis.describeCloudMaskByte0(value);
  assert.equal(decoded.valid, true);
  assert.equal(decoded.confidenceLabel, 'Yüksek güvenle açık');
  assert.equal(decoded.dayNightLabel, 'Gündüz');
  assert.equal(decoded.sunglintLabel, 'Güneş parlaması yok');
  assert.equal(decoded.snowIceLabel, 'Kar/buz arka planı var');
  assert.equal(decoded.landWaterLabel, 'Kıyı');
  assert.equal(modis.describeCloudMaskByte0(256).reason, 'invalid-byte');
});

test('Earth Watch loads MODIS decoder before map UI and displays decoded flags', () => {
  const earthHtml = fs.readFileSync(path.join(__dirname, '..', 'earth-watch.html'), 'utf8');
  const earthJs = fs.readFileSync(path.join(__dirname, '..', 'earth-watch.js'), 'utf8');
  assert.ok(earthHtml.indexOf('modis-cloud-mask.js') < earthHtml.indexOf('earth-watch.js'));
  assert.match(earthJs, /describeCloudMaskByte0/);
  assert.match(earthJs, /ham MODIS bayraklarıdır/);
});

test('MODIS observation filters combine confidence, day/night, surface and geographic bounds', () => {
  const filter = require('../modis-observation-filter.js');
  const modis = require('../modis-cloud-mask.js');
  const features = [
    { type:'Feature', geometry:{type:'Point',coordinates:[35,39]}, properties:{cloud_mask_byte0:1|(3<<1)|(1<<3)|(1<<4)|(1<<6),swath_row:0,swath_column:0} },
    { type:'Feature', geometry:{type:'Point',coordinates:[36,40]}, properties:{cloud_mask_byte0:1|(0<<1)|(0<<3)|(1<<4)|(3<<6),swath_row:0,swath_column:1} },
    { type:'Feature', geometry:{type:'Point',coordinates:[50,10]}, properties:{cloud_mask_byte0:0,swath_row:0,swath_column:2} }
  ];
  const result=filter.filterFeatures(features,{confidence:'confident-clear',dayNight:'day',surface:'coastal',minLatitude:35,maxLatitude:42,minLongitude:25,maxLongitude:45},modis.decodeCloudMaskByte0);
  assert.equal(result.valid,true);
  assert.equal(result.total,3);
  assert.equal(result.matched,1);
  assert.equal(result.features[0],features[0]);
  const determined=filter.filterFeatures(features,{determinedOnly:true},modis.decodeCloudMaskByte0);
  assert.equal(determined.matched,2);
  assert.ok(determined.features.every(feature=>modis.decodeCloudMaskByte0(feature.properties.cloud_mask_byte0).determined));
  assert.equal(filter.filterFeatures(features,{minLatitude:50,maxLatitude:10},modis.decodeCloudMaskByte0).reason,'latitude-order');
  assert.equal(filter.filterFeatures(features,{minLongitude:60,maxLongitude:20},modis.decodeCloudMaskByte0).reason,'longitude-order');
});

test('Earth Watch exposes MODIS observation and geographic filters', () => {
  const earthHtml=fs.readFileSync(path.join(__dirname,'..','earth-watch.html'),'utf8');
  const earthJs=fs.readFileSync(path.join(__dirname,'..','earth-watch.js'),'utf8');
  for(const id of ['modisConfidence','modisDeterminedOnly','modisDayNight','modisSurface','modisMinLat','modisMaxLat','modisMinLon','modisMaxLon','resetModisFilters','modisFilterCount'])assert.match(earthHtml,new RegExp('id="'+id+'"'));
  assert.ok(earthHtml.indexOf('modis-observation-filter.js')<earthHtml.indexOf('earth-watch.js'));
  assert.match(earthJs,/applyModisFilters/);
});

test('MODIS filtered summary counts confidence, determination, day/night, surface and extent', () => {
  const filter=require('../modis-observation-filter.js'),modis=require('../modis-cloud-mask.js');
  const features=[
   {type:'Feature',geometry:{type:'Point',coordinates:[35,39]},properties:{cloud_mask_byte0:1|(3<<1)|(1<<3)|(1<<4)|(1<<6)}},
   {type:'Feature',geometry:{type:'Point',coordinates:[36,40]},properties:{cloud_mask_byte0:1|(0<<1)|(0<<3)|(1<<4)|(3<<6)}},
   {type:'Feature',geometry:{type:'Point',coordinates:[37,41]},properties:{cloud_mask_byte0:0}}
  ];
  const s=filter.summarizeFeatures(features,modis.decodeCloudMaskByte0);
  assert.equal(s.total,3);assert.equal(s.determined,2);assert.equal(s.undetermined,1);
  assert.equal(s.confidence['confident-clear'],1);assert.equal(s.confidence['confident-cloudy'],1);
  assert.equal(s.dayNight.day,1);assert.equal(s.dayNight.night,2);
  assert.deepEqual(s.bounds,{minLongitude:35,maxLongitude:37,minLatitude:39,maxLatitude:41});
});

test('MODIS CSV and GeoJSON exports preserve decoded fields and non-alignment metadata', () => {
  const filter=require('../modis-observation-filter.js'),modis=require('../modis-cloud-mask.js');
  const features=[{type:'Feature',geometry:{type:'Point',coordinates:[35,39]},properties:{cloud_mask_byte0:7,swath_row:2,swath_column:3,granule_id:'MOD35.A2026352.1030',acquisition_date:'2026-12-18',acquisition_time_utc:'10:30',source_file:'sample.hdf'}}];
  const csv=filter.exportCsv(features,modis.decodeCloudMaskByte0);
  assert.match(csv,/longitude,latitude,cloud_mask_byte0/);assert.match(csv,/confident-clear/);assert.ok(csv.startsWith('\uFEFF'));assert.ok(csv.includes('\r\n'));assert.match(csv,/sample.hdf/);assert.match(csv,/granule_id/);assert.match(csv,/MOD35\.A2026352\.1030/);assert.match(csv,/2026-12-18/);assert.match(csv,/10:30/);
  const geo=filter.exportGeoJson(features,{source:'test'});
  assert.equal(geo.features.length,1);assert.equal(geo.metadata.reprojected,false);assert.equal(geo.metadata.gibs_aligned,false);
});

test('Earth Watch exposes MODIS summary and filtered data exports', () => {
 const html=fs.readFileSync(path.join(__dirname,'..','earth-watch.html'),'utf8');
 const js=fs.readFileSync(path.join(__dirname,'..','earth-watch.js'),'utf8');
 for(const id of ['modisSummaryTotal','modisSummaryDetermined','modisSummaryClear','modisSummaryCloudy','exportModisCsv','exportModisGeoJson'])assert.match(html,new RegExp('id="'+id+'"'));
 assert.match(js,/exportModisCsv/);assert.match(js,/exportModisGeoJson/);assert.match(js,/summarizeFeatures/);
});

test('Earth Watch displays MODIS acquisition time and granule identity when present', () => {
 const js=fs.readFileSync(path.join(__dirname,'..','earth-watch.js'),'utf8');
 assert.match(js,/metadata\.acquisition_date/);
 assert.match(js,/metadata\.granule_id/);
 assert.match(js,/acquisition_time_utc/);
 assert.match(js,/inventory\.granules\.forEach/);
});


test('MODIS granule inventory sorts acquisition times and counts observations', () => {
 const filter=require('../modis-observation-filter.js');
 const features=[
  {properties:{granule_id:'later',acquisition_date:'2026-12-18',acquisition_time_utc:'10:30'}},
  {properties:{granule_id:'earlier',acquisition_date:'2026-12-18',acquisition_time_utc:'09:55'}},
  {properties:{granule_id:'earlier',acquisition_date:'2026-12-18',acquisition_time_utc:'09:55'}},
  {properties:{granule_id:'unknown'}}
 ];
 const result=filter.summarizeGranules(features);
 assert.equal(result.valid,true);
 assert.deepEqual(result.granules.map(g=>g.granule_id),['earlier','later','unknown']);
 assert.equal(result.granules[0].feature_count,2);
 assert.equal(result.total,4);
});

test('MODIS granule filter isolates one pass without changing other filters', () => {
 const filter=require('../modis-observation-filter.js'),modis=require('../modis-cloud-mask.js');
 const byte=1|(3<<1)|(1<<3)|(1<<4)|(1<<6);
 const features=[
  {type:'Feature',geometry:{type:'Point',coordinates:[35,39]},properties:{cloud_mask_byte0:byte,granule_id:'pass-a'}},
  {type:'Feature',geometry:{type:'Point',coordinates:[36,40]},properties:{cloud_mask_byte0:byte,granule_id:'pass-b'}}
 ];
 const result=filter.filterFeatures(features,{granuleId:'pass-b',confidence:'confident-clear'},modis.decodeCloudMaskByte0);
 assert.equal(result.matched,1);
 assert.equal(result.features[0].properties.granule_id,'pass-b');
});

test('Earth Watch supports bounded multi-granule upload and selection', () => {
 const html=fs.readFileSync(path.join(__dirname,'..','earth-watch.html'),'utf8');
 const js=fs.readFileSync(path.join(__dirname,'..','earth-watch.js'),'utf8');
 assert.match(html,/id="modisGeoJsonFile"[^>]*multiple/);
 for(const id of ['modisGranuleFilter','modisGranuleCount'])assert.match(html,new RegExp('id="'+id+'"'));
 assert.match(js,/files\.length>10/);
 assert.match(js,/combined\.length>100000/);
 assert.match(js,/summarizeGranules/);
 assert.match(js,/granuleId:\$\('modisGranuleFilter'\)\.value/);
});


test('MODIS pass comparison reports aggregate clear and cloudy percentage-point changes', () => {
 const filter=require('../modis-observation-filter.js'),modis=require('../modis-cloud-mask.js');
 const clear=1|(3<<1)|(1<<3)|(1<<4)|(1<<6);
 const cloudy=1|(0<<1)|(1<<3)|(1<<4)|(1<<6);
 const features=[
  {geometry:{type:'Point',coordinates:[35,39]},properties:{granule_id:'pass-a',cloud_mask_byte0:clear}},
  {geometry:{type:'Point',coordinates:[35.1,39.1]},properties:{granule_id:'pass-a',cloud_mask_byte0:clear}},
  {geometry:{type:'Point',coordinates:[36,40]},properties:{granule_id:'pass-a',cloud_mask_byte0:cloudy}},
  {geometry:{type:'Point',coordinates:[35,39]},properties:{granule_id:'pass-b',cloud_mask_byte0:clear}},
  {geometry:{type:'Point',coordinates:[36,40]},properties:{granule_id:'pass-b',cloud_mask_byte0:cloudy}}
 ];
 const result=filter.compareGranules(features,'pass-a','pass-b',modis.decodeCloudMaskByte0);
 assert.equal(result.valid,true);
 assert.ok(Math.abs(result.first.clear_percent-(200/3))<1e-9);
 assert.equal(result.second.clear_percent,50);
 assert.ok(Math.abs(result.delta.clear_percent-(50-200/3))<1e-9);
 assert.equal(result.method,'same geographic bounds; per-granule aggregate; not pixel-aligned change detection');
 const regional=filter.compareGranules(features,'pass-a','pass-b',modis.decodeCloudMaskByte0,{minLatitude:38,maxLatitude:39.5,minLongitude:34,maxLongitude:35.5});
 assert.equal(regional.valid,true);assert.equal(regional.first.total,2);assert.equal(regional.second.total,1);
 assert.equal(regional.method,'same geographic bounds; per-granule aggregate; not pixel-aligned change detection');
 assert.equal(filter.compareGranules(features,'pass-a','pass-b',modis.decodeCloudMaskByte0,{minLatitude:95}).reason,'invalid-bounds');
 assert.equal(filter.compareGranules(features,'pass-a','pass-a',modis.decodeCloudMaskByte0).reason,'invalid-comparison');
 assert.equal(filter.compareGranules(features,'pass-a','missing',modis.decodeCloudMaskByte0).reason,'granule-not-found');
});

test('MODIS pass comparison excludes observations outside shared bounds and handles invalid samples', () => {
 const filter=require('../modis-observation-filter.js'),modis=require('../modis-cloud-mask.js');
 const clear=1|(3<<1)|(1<<3)|(1<<4)|(1<<6);
 const features=[
  {geometry:{type:'Point',coordinates:[35,39]},properties:{granule_id:'a',cloud_mask_byte0:clear}},
  {geometry:{type:'Point',coordinates:[35,39]},properties:{granule_id:'b',cloud_mask_byte0:clear}},
  {geometry:{type:'Point',coordinates:[80,39]},properties:{granule_id:'a',cloud_mask_byte0:clear}},
  {geometry:{type:'Point',coordinates:[35,39]},properties:{granule_id:'b',cloud_mask_byte0:256}},
  {geometry:{type:'Point',coordinates:[null,39]},properties:{granule_id:'b',cloud_mask_byte0:clear}}
 ];
 const result=filter.compareGranules(features,'a','b',modis.decodeCloudMaskByte0,{minLatitude:38,maxLatitude:40,minLongitude:34,maxLongitude:36});
 assert.equal(result.valid,true);
 assert.equal(result.first.total,1);
 assert.equal(result.second.total,2);
 assert.equal(result.second.determined,1);
 assert.equal(result.second.invalid,1);
 assert.equal(result.second.clear_percent,100);
 assert.equal(result.bounds.minLongitude,34);
 assert.equal(filter.compareGranules(features,'a','b',modis.decodeCloudMaskByte0,{minLongitude:37,maxLongitude:36}).reason,'invalid-bounds');
});

test('Earth Watch exposes bounded aggregate MODIS pass comparison with caveat', () => {
 const html=fs.readFileSync(path.join(__dirname,'..','earth-watch.html'),'utf8');
 const js=fs.readFileSync(path.join(__dirname,'..','earth-watch.js'),'utf8');
 for(const id of ['modisCompareFirst','modisCompareSecond','compareModisGranules','modisCompareResult'])assert.match(html,new RegExp('id="'+id+'"'));
 assert.match(html,/piksel hizalı değişim/);
 assert.match(js,/compareGranules/);
 assert.match(js,/Açık oranı farkı/);assert.match(js,/minLatitude:\$\('modisMinLat'\)\.value/);
});


test('Earth Watch exposes the stored cross-source fusion layer and explicit scope limits', () => {
 const earthHtml=fs.readFileSync(path.join(__dirname,'..','earth-watch.html'),'utf8');
 const earthJs=fs.readFileSync(path.join(__dirname,'..','earth-watch.js'),'utf8');
 for(const id of ['fusionToggle','fusionStatus'])assert.match(earthHtml,new RegExp('id="'+id+'"'));
 assert.match(earthJs,/\/observations\/fusion/);
 assert.match(earthJs,/limit:'500'/);
 assert.match(earthJs,/max_distance_km:'25'/);
 assert.match(earthJs,/max_time_delta_seconds:'3600'/);
 assert.match(earthJs,/Kaynaklar arası gözlem/);
 assert.match(earthJs,/nedensellik veya risk tahmini değildir/);
 assert.match(earthJs,/fusionObservationIndex/);
});

test('dashboard exposes recent ingestion history with honest AFAD scope', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  const script = fs.readFileSync(path.join(__dirname, '..', 'ingestion-history.js'), 'utf8');
  const css = fs.readFileSync(path.join(__dirname, '..', 'ingestion-history.css'), 'utf8');
  for (const id of ['ingestionHistoryList', 'ingestionHistoryUpdated']) assert.match(html, new RegExp('id="' + id + '"'));
  assert.match(html, /ingestion-history\.js/);
  assert.match(html, /ingestion-history\.css/);
  assert.match(script, /\/sources\/ingestion-runs\?source_id=afad-earthquake&limit=8/);
  assert.match(script, /records_fetched/);
  assert.match(script, /records_inserted/);
  assert.match(script, /duration_ms/);
  assert.match(script, /run\.error_message/);
  assert.match(script, /setInterval\(refresh,60000\)/);
  assert.match(css, /\.ingestion-state\.failed/);
});

test('ingestion history labels partial runs distinctly from running and unknown states', () => {
  const script = fs.readFileSync(path.join(__dirname, '..', 'ingestion-history.js'), 'utf8');
  const css = fs.readFileSync(path.join(__dirname, '..', 'ingestion-history.css'), 'utf8');
  assert.match(script, /run\.status==='partial'\?'Kısmi başarı'/);
  assert.match(script, /run\.status==='partial'\?'partial'/);
  assert.match(css, /\.ingestion-state\.partial/);
});

test('dashboard reads stored AFAD observations and never triggers ingestion from the browser', () => {
  assert.match(html, /window\.ANKA_API_BASE_URL="https:\/\/anka-api-preview\.onrender\.com"/);
  assert.match(app, /\/observations\?source_id=afad-earthquake&measurement_type=earthquake&limit=100&min_magnitude=2/);
  assert.doesNotMatch(app, /\/sources\/afad\/earthquakes\/sync\?limit=100/);
});
