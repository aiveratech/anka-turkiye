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
