'use strict';
// Typed coordinates in the report form (street.js parseCoords): the ways people write a pair, and what is not a pair.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const box = { window: {}, location: { search: '', href: 'http://x/' }, navigator: {}, localStorage: { getItem: () => null, setItem: () => {} } };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', '..', 'src', 'atlas', 'web', 'report', 'street.js'), 'utf8'), box);
const { parseCoords } = box.window.AtlasStreet;
const near = (got, lat, lon) => { assert.ok(got, 'not read as coordinates'); assert.ok(Math.abs(got.lat - lat) < 1e-4 && Math.abs(got.lon - lon) < 1e-4, JSON.stringify(got)); };

test('a decimal pair, however it is separated', () => {
  for (const t of ['39.10102, -84.51254', '39.10102,-84.51254', '39.10102 -84.51254', ' 39.10102;  -84.51254 ', '(39.10102, -84.51254)', '39.10102, −84.51254', 'lat 39.10102, lon -84.51254', 'Latitude: 39.10102 Longitude: -84.51254']) {
    near(parseCoords(t), 39.10102, -84.51254);
  }
});

test('north and west as letters, in either order', () => {
  near(parseCoords('39.10102 N, 84.51254 W'), 39.10102, -84.51254);
  near(parseCoords('N 39.10102 W 84.51254'), 39.10102, -84.51254);
  near(parseCoords('84.51254W 39.10102N'), 39.10102, -84.51254);
  assert.equal(parseCoords('39.10102 N, 84.51254 W').hemi, true);
  assert.equal(parseCoords('39.10102, -84.51254').hemi, false);
});

test('degrees with minutes, and with seconds', () => {
  near(parseCoords('39°06\'03.7"N 84°30\'45.1"W'), 39.101028, -84.512528);
  near(parseCoords('39 6.0612 N, 84 30.7524 W'), 39.10102, -84.51254);
  near(parseCoords('39° 6′ 3.7″ N, 84° 30′ 45.1″ W'), 39.101028, -84.512528);
});

test('longitude first is turned round when only one order can be right', () => {
  near(parseCoords('-122.41942, 37.77493'), 37.77493, -122.41942);
  near(parseCoords('-84.51254, 39.10102'), -84.51254, 39.10102);   // both orders are possible here: the form tries the other one
});

test('a map link that holds a pair', () => {
  near(parseCoords('https://www.google.com/maps/@39.10102,-84.51254,17z'), 39.10102, -84.51254);
  near(parseCoords('https://maps.apple.com/?ll=39.10102,-84.51254&z=16'), 39.10102, -84.51254);
  assert.equal(parseCoords('https://example.org/page'), null);
});

test('a missing minus is kept as typed: the form decides, not the reader', () => {
  near(parseCoords('39.10102, 84.51254'), 39.10102, 84.51254);
});

test('what is not a pair', () => {
  for (const t of ['', '   ', '39.10102', 'Main St and High St', '5th St', '123 Main St', '39.1, -84.5, 12', '95.2, 200.1', '39 75 N, 84 30 W', '39.1 N, 40.2 N', '39.1 N 84.5', 'north 39 west 84']) {
    assert.equal(parseCoords(t), null, t);
  }
});
