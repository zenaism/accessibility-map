'use strict';
// Phase 9: what the data says about a route. Same cases as tests/test_routing_why.py: the JavaScript must
// give the same numbers and the same words as Python.
const test = require('node:test');
const assert = require('node:assert/strict');
const D = require('../../src/atlas/web/directions.js');

const edge = (lengthM, slopeModels = 2, o = {}) => ({ lengthM, slopeModels, crossing: false, ramp: 0, ...o });

test('crossing words say what is known about the ramp, before tactile paving', () => {
  const words = (c) => D.crossingWords(c)[1];
  assert.equal(words({ kind: 'marked', ramp: 0 }), 'no signal');
  assert.equal(words({ kind: 'marked', ramp: 1 }), 'no signal; curb ramp on file');
  assert.equal(words({ kind: 'marked', ramp: 2 }), 'no signal; no curb ramp on file');
  assert.equal(words({ kind: 'marked', ramp: 3 }), 'no signal; curb mapped as raised');
  assert.equal(words({ kind: 'marked', ramp: 4 }), 'no signal; curb ramp failed the ADA check');
  assert.equal(words({ kind: 'marked', ramp: 5 }), 'no signal; City inventory: no curb ramp here');
  assert.equal(
    words({ signals: true, audible: true, tactile: true, ramp: 1 }),
    'audible signal; curb ramp on file; tactile paving at the curb'
  );
});

test('each crossing counts once, by its worst kerb end, and slope shares are of the length', () => {
  const path = [
    edge(50),
    edge(10, 2, { crossing: true, ramp: 1 }),
    edge(10, 2, { crossing: true, ramp: 2 }),
    edge(50),
    edge(12, 2, { crossing: true, ramp: 1 }),
    edge(30, 1),
    edge(8, 0),
  ];
  const c = D.confidence(path);
  assert.deepEqual(c.ramps, { assessed: 2, on_file: 1, none: 1, raised: 0, failed: 0, missing: 0 });
  assert.equal(c.slope_two_pct, 78);
  assert.equal(c.slope_known_pct, 95);
});

test('with no ramp inventory it says so instead of pretending', () => {
  const c = D.confidence([edge(40, 1, { crossing: true }), edge(40, 1)]);
  assert.equal(c.ramps.assessed, 0);
  assert.equal(c.slope_two_pct, 0);
  assert.equal(c.slope_known_pct, 100);
  assert.equal(D.confidenceSentence(c, 1, 0), 'Curb ramps are not in the data for this area. Slope from one elevation model.');
  assert.equal(D.confidenceSentence(c, 0, 0), 'Slope from one elevation model.');
});

test('the full sentence, singular and plural, and an unknown slope', () => {
  const conf = { ramps: { assessed: 9, on_file: 7, none: 2, raised: 0, failed: 0, missing: 0 }, slope_two_pct: 98, slope_known_pct: 100 };
  assert.equal(
    D.confidenceSentence(conf, 9, 1),
    'Curb ramp on file at 7 of 9 street crossings. Slope checked with two elevation models for 98% of the route. ' +
      'Open City report on 1 stretch of the route.'
  );
  const one = { ...conf, ramps: { ...conf.ramps, assessed: 1, on_file: 1 } };
  assert.ok(D.confidenceSentence(one, 1, 2).startsWith('Curb ramp on file at 1 of 1 street crossing. '));
  assert.ok(D.confidenceSentence(one, 1, 2).endsWith('Open City report on 2 stretches of the route.'));
  assert.equal(D.confidenceSentence(D.confidence([edge(40, 0)]), 0, 0), 'Slope not known for this route.');
  assert.deepEqual(D.confidence([]), {
    ramps: { assessed: 0, on_file: 0, none: 0, raised: 0, failed: 0, missing: 0 },
    slope_two_pct: 0,
    slope_known_pct: 0,
  });
});

test('a failed or missing ramp is not read as no ramp', () => {
  const conf = {
    ramps: { assessed: 34, on_file: 11, none: 5, raised: 0, failed: 15, missing: 3 },
    slope_two_pct: 0,
    slope_known_pct: 100,
  };
  assert.equal(
    D.confidenceSentence(conf, 34, 0),
    "Curb ramp on file at 11 of 34 street crossings; the City's inventory marks 15 as failing the ADA check " +
      'and 3 as having no ramp. Slope from one elevation model.'
  );
  const one = { ...conf, ramps: { assessed: 4, on_file: 1, none: 0, raised: 2, failed: 1, missing: 0 } };
  assert.ok(
    D.confidenceSentence(one, 4, 0).startsWith(
      "Curb ramp on file at 1 of 4 street crossings; the City's inventory marks 1 as failing the ADA check; " +
        '2 mapped as raised curbs.'
    )
  );
});
