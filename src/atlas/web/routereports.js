/* Visitors' street reports in routes (D-137, D-138): keep the latest report about each spot, tie each one to the piece of
 * sidewalk it is on, close a "can't get past" spot, make a "hard to get past" spot cost more, and say which reports a
 * route goes around or still passes.
 *
 * Browser only: reports are live data, so nothing here is in the Python router, and routing.js and directions.js (which
 * must match Python) are not changed. "Closed" is a cost higher than any walk across a city, not a removed edge: the
 * search then takes any other way, however long, and still returns a route (marked `stuck`) when there is none, so the
 * page can say so instead of showing nothing. Runs in the page, in the routing worker and in Node tests.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AtlasRouteReports = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const M_PER_DEG = 111320; // the projection routing.js uses
  const CELL_M = 100; // the size of a square in routing.js's grid
  const MAX_BIND_M = 30; // a report farther than this from any mapped path is shown on the map but not used in routes
  const SAME_M = 1; // edges this close to the closest one count as the same spot
  const STREET_M = 12; // the same street's other mapped line (its roadway or its sidewalk) within this is the same spot
  // "can't get past" closes the spot (D-138): this is added to its cost, more than any walk across a city costs
  const CLOSED = 1e7;
  // "hard to get past" makes the spot cost this much more, for the three kinds about the walking surface itself
  const MULT = { hard: 1.5 };
  const PRICED = ['curb_ramps', 'sidewalk_repair', 'sidewalk_obstructions'];
  // the latest report about a spot is the one that counts (D-138): a report replaces an older one of the same kind
  // within SPOT_M when it was seen at least LATER_MS after it (reports minutes apart are one visit's separate findings)
  const SPOT_M = 10;
  const LATER_MS = 60 * 60 * 1000;
  const MENTIONED = PRICED.concat(['audible_signal', 'handrails', 'public_wall', 'water_ponding', 'signal_timing', 'traffic_signal', 'streetcar']);

  function segDist(px, py, ax, ay, bx, by) {
    const dx = bx - ax;
    const dy = by - ay;
    const l2 = dx * dx + dy * dy;
    const t = l2 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / l2)) : 0;
    return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
  }

  /** Which edges pass through each 100 m square of the network's grid (built once per network, on first use). */
  function edgeCells(G) {
    if (G.edgeCells) return G.edgeCells;
    const g = G.grid;
    const cells = new Array(g.w * g.h);
    const cx = (x) => Math.max(0, Math.min(g.w - 1, Math.floor((x - g.x0) / CELL_M)));
    const cy = (y) => Math.max(0, Math.min(g.h - 1, Math.floor((y - g.y0) / CELL_M)));
    for (let e = 0; e < G.m; e++) {
      const ax = G.x[G.u[e]];
      const ay = G.y[G.u[e]];
      const bx = G.x[G.v[e]];
      const by = G.y[G.v[e]];
      for (let j = cy(Math.min(ay, by)); j <= cy(Math.max(ay, by)); j++) {
        for (let i = cx(Math.min(ax, bx)); i <= cx(Math.max(ax, bx)); i++) {
          const c = j * g.w + i;
          if (!cells[c]) cells[c] = [];
          cells[c].push(e);
        }
      }
    }
    G.edgeCells = { cells, cx, cy };
    return G.edgeCells;
  }

  // "the Elm Street sidewalk" and "Elm Street" are the same street
  const street = (G, e) => String(G.names[G.nameIdx[e]] || '').toLowerCase().replace(/^the\s+/, '').replace(/\s+sidewalk$/, '');

  /** The edges a point lies on: the closest edge; any other edge just as close (two mapped lines can share a stretch, and
   *  a report at a corner touches every sidewalk meeting there); and the same street's other line within STREET_M (a street
   *  is often mapped as a roadway line and a sidewalk line a few metres apart, and a phone's position cannot tell which one
   *  the visitor stood on). Empty when nothing is within MAX_BIND_M. */
  function edgesAt(G, lat, lon) {
    const px = lon * Math.cos(G.lat0) * M_PER_DEG;
    const py = lat * M_PER_DEG;
    const g = G.grid;
    if (px < g.x0 - MAX_BIND_M || py < g.y0 - MAX_BIND_M || px > g.x0 + g.w * CELL_M + MAX_BIND_M || py > g.y0 + g.h * CELL_M + MAX_BIND_M) return [];
    const ix = edgeCells(G);
    const dist = new Map();
    let bd = Infinity;
    for (let j = ix.cy(py - MAX_BIND_M); j <= ix.cy(py + MAX_BIND_M); j++) {
      for (let i = ix.cx(px - MAX_BIND_M); i <= ix.cx(px + MAX_BIND_M); i++) {
        for (const e of ix.cells[j * g.w + i] || []) {
          if (dist.has(e)) continue;
          const d = segDist(px, py, G.x[G.u[e]], G.y[G.u[e]], G.x[G.v[e]], G.y[G.v[e]]);
          dist.set(e, d);
          if (d < bd) bd = d;
        }
      }
    }
    if (bd > MAX_BIND_M) return [];
    const out = [];
    const streets = new Set();
    dist.forEach((d, e) => {
      if (d <= bd + SAME_M) {
        out.push(e);
        if (street(G, e)) streets.add(street(G, e));
      }
    });
    dist.forEach((d, e) => {
      if (d > bd + SAME_M && d <= STREET_M && streets.has(street(G, e))) out.push(e);
    });
    return out.sort((a, b) => a - b);
  }

  /** The reports that count: each one unless a later report of the same kind was made at the same spot.
   *  Rows are [{ref, category, lat, lon, observed_at}]; the order is kept. */
  function latest(rows) {
    const list = (rows || []).filter(Boolean);
    const t = list.map((r) => new Date(r.observed_at).getTime());
    const k = Math.cos(((list.length ? +list[0].lat : 0) * Math.PI) / 180) * M_PER_DEG;
    return list.filter((r, i) => {
      for (let j = 0; j < list.length; j++) {
        const s = list[j];
        if (j === i || s.category !== r.category || !(t[j] - t[i] >= LATER_MS)) continue;
        if (Math.hypot((+s.lon - +r.lon) * k, (+s.lat - +r.lat) * M_PER_DEG) <= SPOT_M) return false;
      }
      return true;
    });
  }

  /** Tie the reports [{ref, category, severity, lat, lon}] to edges of G. Replaces what an earlier call set.
   *  Returns how many reports were tied, how many edges cost more and how many are closed. G.cost is never changed. */
  function bind(G, rows) {
    const byEdge = new Map();
    const mult = new Map();
    const closed = new Set();
    let bound = 0;
    for (const r of rows || []) {
      if (!r || !MENTIONED.includes(r.category)) continue;
      const es = edgesAt(G, +r.lat, +r.lon);
      if (!es.length) continue;
      bound += 1;
      const m = PRICED.includes(r.category) ? MULT[r.severity] || 1 : 1;
      for (const e of es) {
        if (!byEdge.has(e)) byEdge.set(e, []);
        byEdge.get(e).push({ ref: String(r.ref), category: r.category, severity: r.severity });
        if (r.severity === 'blocked') closed.add(e);
        else if (m > 1) mult.set(e, Math.max(m, mult.get(e) || 1));
      }
    }
    let cost = null;
    let blind = null;
    if (mult.size || closed.size) {
      cost = G.cost.slice();
      blind = G.blind.slice();
      mult.forEach((m, e) => {
        cost[e] *= m;
        blind[e] *= m;
      });
      closed.forEach((e) => {
        cost[e] += CLOSED;
        blind[e] += CLOSED;
      });
    }
    G.reports = { byEdge, mult, closed, cost, blind };
    return { bound, priced: mult.size, closed: closed.size };
  }

  /** The reports met along a list of edges, in the order met: [{ref, at (index in the list), edge}]. */
  function onPath(G, edges) {
    const out = [];
    const seen = new Set();
    edges.forEach((e, k) => {
      for (const r of G.reports.byEdge.get(e) || []) {
        if (seen.has(r.ref)) continue;
        seen.add(r.ref);
        out.push({ ref: r.ref, at: k, edge: e });
      }
    });
    return out;
  }

  /** A route that takes the reports into account. `D` is AtlasDirections; `args` are D.route's after G.
   *  Adds to D.route's result: `reports` [{ref, at}] the route passes; `avoided` {refs, extra_feet} when the route goes
   *  around closed or costly spots; `stuck` [refs] when it passes a closed spot because there is no other way; with
   *  opts.plain the direct route is kept and `avoidable` says what going around would skip. */
  function route(G, D, args, opts) {
    const plain = D.route.apply(null, [G].concat(args));
    const R = G.reports;
    if (!R || !R.byEdge.size || !plain || plain.error) return plain;
    let res = plain;
    if (R.cost) {
      const c = G.cost;
      const b = G.blind;
      let around = null;
      G.cost = R.cost;
      G.blind = R.blind;
      try {
        around = D.route.apply(null, [G].concat(args));
      } finally {
        G.cost = c;
        G.blind = b;
      }
      if (around && !around.error) {
        const on = new Set(around.edges);
        const skipped = onPath(G, plain.edges).filter((p) => (R.mult.has(p.edge) || R.closed.has(p.edge)) && !on.has(p.edge));
        if (skipped.length) {
          const info = { refs: skipped.map((p) => p.ref), extra_feet: Math.max(0, around.length_feet - plain.length_feet) };
          if (opts && opts.plain) plain.avoidable = info;
          else {
            res = around;
            res.avoided = info;
          }
        }
      }
    }
    const met = onPath(G, res.edges);
    res.reports = met.map((p) => ({ ref: p.ref, at: p.at }));
    if (!(opts && opts.plain)) {
      const stuck = met.filter((p) => R.closed.has(p.edge)).map((p) => p.ref);
      if (stuck.length) res.stuck = stuck;
    }
    return res;
  }

  return { MAX_BIND_M, CLOSED, MULT, PRICED, MENTIONED, SPOT_M, LATER_MS, latest, edgesAt, bind, onPath, route };
});
