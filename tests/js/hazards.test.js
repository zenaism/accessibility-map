'use strict';
// The 311 overlay: the browser must price, route and word it exactly as Python's routing.route(hazards=...) does
// (tests/golden_hazards_oxford.json, written by scripts/make_golden_hazards.py).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const core = require('../../src/atlas/web/routing.js');
const D = require('../../src/atlas/web/directions.js');
const { ROOT, loadJson, SKIP } = require('./helpers.js');

const opts = { skip: SKIP };
const golden = JSON.parse(fs.readFileSync(path.join(ROOT, 'tests', 'golden_hazards_oxford.json'), 'utf8'));
const fresh = () => core.loadGraph(loadJson());

for (const c of golden.cases) {
  for (const profile of ['wheelchair', 'blind']) {
    test(`${c.label} with open city reports [${profile}]`, opts, () => {
      const G = fresh();
      assert.equal(core.applyHazards(G, c.overlay), true);
      const want = c.results[profile];
      const got = D.route(G, c.from[0], c.from[1], c.to[0], c.to[1], profile);
      assert.deepEqual(got.directions, want.directions);
      assert.equal(got.length_feet, want.length_feet);
      assert.equal(got.confidence_text, want.confidence_text);
      assert.deepEqual(got.hazards || [], want.hazards);
    });
  }
}

test('an overlay built for another graph is ignored', opts, () => {
  const G = fresh();
  const h = { ...golden.cases[0].overlay, graph_id: 'not-this-graph' };
  assert.equal(core.applyHazards(G, h), false);
  assert.equal(G.hazardNote, undefined);
});

test('an expired overlay is ignored, and still counts on its last day', opts, () => {
  const h = { ...golden.cases[0].overlay, valid_until: '2026-12-07' };
  assert.equal(core.applyHazards(fresh(), h, Date.parse('2026-12-08T00:00:00Z')), false);
  assert.equal(core.applyHazards(fresh(), h, Date.parse('2026-12-07T12:00:00Z')), true);
});

test('applying twice does not price twice', opts, () => {
  const G = fresh();
  const o = golden.cases[0].overlay;
  core.applyHazards(G, o);
  const e = o.edges[0];
  const once = G.cost[e];
  core.applyHazards(G, o);
  assert.equal(G.cost[e], once);
});

test('a missing overlay changes nothing', opts, () => {
  const G = fresh();
  const c = golden.cases[0];
  const before = D.route(G, c.from[0], c.from[1], c.to[0], c.to[1], 'wheelchair');
  assert.equal(core.applyHazards(G, null), false);
  const after = D.route(G, c.from[0], c.from[1], c.to[0], c.to[1], 'wheelchair');
  assert.deepEqual(after.directions, before.directions);
  assert.equal(after.hazards, undefined);
});
