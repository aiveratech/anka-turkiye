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
