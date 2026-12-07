'use strict';
// Visitors' street reports in routes (D-137, D-138): the latest report about a spot counts, a report is tied to the
// sidewalk it is on, a "can't get past" spot is closed (the route takes any other way and says so when there is none), a
// "hard to get past" spot costs more, and the walking network's own costs are never changed.
const test = require('node:test');
const assert = require('node:assert/strict');
const core = require('../../src/atlas/web/routing.js');
const D = require('../../src/atlas/web/directions.js');
const RR = require('../../src/atlas/web/routereports.js');
const { loadGolden, loadJson, SKIP } = require('./helpers.js');

const opts = { skip: SKIP };
const G = SKIP ? null : core.loadGraph(loadJson());
const pairs = SKIP ? [] : loadGolden().pairs;
const args = (p) => [p.from[0], p.from[1], p.to[0], p.to[1], 'wheelchair'];
const mid = (e) => ({ lat: (G.latDeg[G.u[e]] + G.latDeg[G.v[e]]) / 2, lon: (G.lonDeg[G.u[e]] + G.lonDeg[G.v[e]]) / 2 });
// a report in the middle of the middle edge of the direct route of a pair
function reportOn(p, extra) {
  const plain = D.route(G, ...args(p));
  if (!plain || plain.error || plain.edges.length < 6) return null;
  const e = plain.edges[Math.floor(plain.edges.length / 2)];
  return { plain, e, row: Object.assign({ ref: 'AAAA0001', category: 'sidewalk_obstructions', severity: 'blocked' }, mid(e), extra || {}) };
}

test('a report is tied to the edges it lies on, and a far one to nothing', opts, () => {
  const c = pairs.map((p) => reportOn(p)).find(Boolean);
  assert.ok(RR.edgesAt(G, c.row.lat, c.row.lon).includes(c.e));
  assert.deepEqual(RR.edgesAt(G, c.row.lat + 0.5, c.row.lon), []);
  const got = RR.bind(G, [c.row, Object.assign({}, c.row, { ref: 'FAR', lat: c.row.lat + 0.5 })]);
  assert.equal(got.bound, 1);
  assert.equal(got.closed, RR.edgesAt(G, c.row.lat, c.row.lon).length);
  assert.equal(got.priced, 0);
  // a report at a corner touches every sidewalk that meets there
  const n = G.u[c.e];
  const corner = RR.edgesAt(G, G.latDeg[n], G.lonDeg[n]);
  assert.equal(corner.length, G.adjStart[n + 1] - G.adjStart[n]);
});

// is there any way from a to b that uses none of the closed edges? (plain search over the network, no costs)
function reachable(a, b, closed) {
  const seen = new Uint8Array(G.n);
  const todo = [a];
  seen[a] = 1;
  while (todo.length) {
    const n = todo.pop();
    if (n === b) return true;
    for (let k = G.adjStart[n]; k < G.adjStart[n + 1]; k++) {
      const e = G.adjEdge[k];
      if (closed.has(e)) continue;
      const o = G.u[e] === n ? G.v[e] : G.u[e];
      if (!seen[o]) {
        seen[o] = 1;
        todo.push(o);
      }
    }
  }
  return false;
}

test("a can't-get-past spot is closed: the route takes any other way, and says so when there is none", opts, () => {
  let around = 0;
  let stuck = 0;
  for (const p of pairs) {
    const c = reportOn(p);
    if (!c) continue;
    const before = G.cost.slice();
    RR.bind(G, [c.row]);
    const r = RR.route(G, D, args(p));
    assert.deepEqual(Array.from(G.cost), Array.from(before)); // the network's own costs are untouched
    assert.equal(G.reports.cost[c.e], G.cost[c.e] + RR.CLOSED);
    const open = reachable(c.plain.nodes[0], c.plain.nodes[c.plain.nodes.length - 1], G.reports.closed);
    if (open) {
      // another way exists, so the route never touches the closed spot, however much longer it is
      around += 1;
      assert.deepEqual(r.avoided.refs, ['AAAA0001']);
      assert.ok(r.edges.every((e) => !G.reports.closed.has(e)));
      // the easier way can be shorter in feet (it costs more for another reason), so the extra is never below zero
      assert.equal(r.avoided.extra_feet, Math.max(0, r.length_feet - c.plain.length_feet));
      assert.deepEqual(r.reports, []);
      assert.equal(r.stuck, undefined);
      // "Use the shorter way": the direct way, with the report named on it and what going around would skip
      const direct = RR.route(G, D, args(p), { plain: true });
      assert.deepEqual(direct.directions, c.plain.directions);
      assert.deepEqual(direct.avoidable, r.avoided);
      assert.deepEqual(direct.reports.map((x) => x.ref), ['AAAA0001']);
      assert.equal(direct.stuck, undefined);
      assert.ok(RR.edgesAt(G, c.row.lat, c.row.lon).includes(direct.edges[direct.reports[0].at]));
    } else {
      // no other way at all: a route is still given, and it says which closed spot it passes
      stuck += 1;
      assert.deepEqual(r.stuck, ['AAAA0001']);
      assert.deepEqual(r.reports.map((x) => x.ref), ['AAAA0001']);
      assert.equal(r.avoided, undefined);
    }
  }
  assert.ok(around >= 10, 'expected most pairs to have another way, got ' + around + ' (stuck ' + stuck + ')');
});

test('a hard-to-get-past spot costs more: gone around when the other way is not much worse, never closed', opts, () => {
  let around = 0;
  let through = 0;
  for (const p of pairs) {
    const c = reportOn(p, { severity: 'hard' });
    if (!c) continue;
    const got = RR.bind(G, [c.row]);
    assert.equal(got.closed, 0);
    assert.equal(G.reports.cost[c.e], G.cost[c.e] * 1.5);
    const r = RR.route(G, D, args(p));
    assert.equal(r.stuck, undefined);
    if (r.avoided) around += 1;
    else {
      through += 1;
      assert.deepEqual(r.directions, c.plain.directions);
      assert.deepEqual(r.reports.map((x) => x.ref), ['AAAA0001']);
    }
  }
  assert.ok(around >= 1 && through >= 1, `around ${around}, through ${through}`);
});

test("can't get past closes the spot whatever the kind; other levels of a caution-only kind are only named", opts, () => {
  const p = pairs.find((x) => reportOn(x));
  let c = reportOn(p, { category: 'water_ponding', severity: 'blocked' });
  assert.ok(RR.bind(G, [c.row]).closed >= 1);
  for (const extra of [{ severity: 'annoying' }, { category: 'water_ponding', severity: 'hard' }]) {
    c = reportOn(p, extra);
    assert.deepEqual(RR.bind(G, [c.row]), { bound: 1, priced: 0, closed: 0 });
    assert.equal(G.reports.cost, null);
    const r = RR.route(G, D, args(p));
    assert.deepEqual(r.directions, c.plain.directions);
    assert.equal(r.avoided, undefined);
    assert.deepEqual(r.reports.map((x) => x.ref), ['AAAA0001']);
  }
});

test('the latest report about a spot is the one that counts', () => {
  const at = (ref, category, severity, hoursAgo, north) => ({ ref, category, severity, lat: 39.51 + (north || 0) / 111320, lon: -84.74, observed_at: new Date(Date.UTC(2026, 11, 7, 12) - hoursAgo * 3600e3).toISOString() });
  const refs = (rows) => RR.latest(rows).map((r) => r.ref);
  // a later report of the same kind at the same spot replaces the earlier one, whichever way the level changed
  assert.deepEqual(refs([at('OLD', 'sidewalk_obstructions', 'blocked', 72), at('NEW', 'sidewalk_obstructions', 'annoying', 2, 6)]), ['NEW']);
  assert.deepEqual(refs([at('NEW', 'sidewalk_repair', 'blocked', 1), at('OLD', 'sidewalk_repair', 'hard', 30)]), ['NEW']);
  // three visits to one spot: only the last
  assert.deepEqual(refs([at('A', 'curb_ramps', 'hard', 100), at('B', 'curb_ramps', 'blocked', 50), at('C', 'curb_ramps', 'annoying', 3)]), ['C']);
  // another kind of problem, a spot farther than 10 m, or two findings of one visit (minutes apart) all stay
  assert.deepEqual(refs([at('X', 'sidewalk_obstructions', 'blocked', 72), at('Y', 'curb_ramps', 'annoying', 2)]), ['X', 'Y']);
  assert.deepEqual(refs([at('X', 'sidewalk_repair', 'blocked', 72), at('Y', 'sidewalk_repair', 'annoying', 2, 14)]), ['X', 'Y']);
  assert.deepEqual(refs([at('X', 'sidewalk_repair', 'hard', 2), at('Y', 'sidewalk_repair', 'hard', 1.5, 5)]), ['X', 'Y']);
  assert.deepEqual(refs([]), []);
});

test('a newer report that the spot is passable again reopens it for routes', opts, () => {
  const p = pairs.find((x) => reportOn(x) && RR.bind(G, [reportOn(x).row]) && RR.route(G, D, args(x)).avoided);
  const c = reportOn(p);
  const old = Object.assign({}, c.row, { observed_at: '2026-12-01T12:00:00Z' });
  const now = Object.assign({}, c.row, { ref: 'AAAA0002', severity: 'annoying', observed_at: '2026-12-06T12:00:00Z' });
  const kept = RR.latest([old, now]);
  assert.deepEqual(kept.map((r) => r.ref), ['AAAA0002']);
  assert.deepEqual(RR.bind(G, kept), { bound: 1, priced: 0, closed: 0 });
  const r = RR.route(G, D, args(p));
  assert.deepEqual(r.directions, c.plain.directions);
  assert.deepEqual(r.reports.map((x) => x.ref), ['AAAA0002']);
});

test('kinds that are not street problems are left out, and no reports means the plain result', opts, () => {
  const p = pairs.find((x) => reportOn(x));
  const c = reportOn(p, { category: 'trash_cart_pickup' });
  assert.deepEqual(RR.bind(G, [c.row]), { bound: 0, priced: 0, closed: 0 });
  const r = RR.route(G, D, args(p));
  assert.deepEqual(r.directions, c.plain.directions);
  assert.equal(r.reports, undefined);
  RR.bind(G, []);
  assert.equal(RR.route(G, D, args(p)).reports, undefined);
});

test('two reports on one edge: the worse one decides, and closed wins over costly', opts, () => {
  const p = pairs.find((x) => reportOn(x));
  const c = reportOn(p, { severity: 'hard' });
  RR.bind(G, [c.row, Object.assign({}, c.row, { ref: 'AAAA0002', severity: 'blocked', category: 'curb_ramps' })]);
  assert.equal(G.reports.cost[c.e], G.cost[c.e] * 1.5 + RR.CLOSED);
  assert.ok(G.reports.closed.has(c.e));
  assert.deepEqual(G.reports.byEdge.get(c.e).map((x) => x.ref), ['AAAA0001', 'AAAA0002']);
});

test("a report on a sidewalk also counts for the same street's roadway line beside it, not for another street", opts, () => {
  const name = (e) => String(G.names[G.nameIdx[e]] || '');
  let found = 0;
  for (let e = 0; e < G.m && found < 5; e++) {
    const m = /^the (.+) sidewalk$/.exec(name(e));
    if (!m) continue;
    const p = mid(e);
    const at = RR.edgesAt(G, p.lat, p.lon);
    assert.ok(at.includes(e));
    for (const f of at) {
      // every edge tied to this spot is the sidewalk itself, touches it at the same point, or is the same street
      const same = name(f).replace(/^the /, '').replace(/ sidewalk$/, '') === m[1];
      const touching = [G.u[f], G.v[f]].some((n) => n === G.u[e] || n === G.v[e]);
      assert.ok(f === e || same || touching, `${name(f)} is tied to a report on ${name(e)}`);
    }
    if (at.some((f) => name(f) === m[1])) found += 1;
  }
  assert.ok(found >= 1, 'expected a sidewalk with its roadway line beside it');
});
