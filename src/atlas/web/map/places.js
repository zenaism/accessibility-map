/* "All places" background layer (D-128). Every open, confident Overture place in the city as a small grey dot, read from one
   PMTiles file with range requests. These places carry no accessibility facts, so they never join the list or the ratings:
   tap one and it says "No accessibility information yet". The atlas places (pins with ratings) are drawn above. Plain ES2019. */
(function () {
  'use strict';
  const T = window.AtlasTiles;
  const FEAT_ZOOM = { min: 11, label: 17 };          // dots from zoom 11 (the city opens at 12), names from zoom 17 (and only where they do not overlap)
  const NATIVE = 16;                                 // the tiles stop at zoom 16; deeper zooms stretch them

  window.AtlasPlaces = function (map, urls, opts) {
    opts = opts || {};
    if (!T || !urls || !Object.keys(urls).length) return null;
    const archives = {};
    Object.keys(urls).forEach((r) => { archives[r] = new T.PMTiles(new T.FetchSource(new URL(urls[r], location.href).href)); });
    const names = Object.keys(archives);
    // links (<region>_places_links.json): places the other sources know, found automatically by name and location (D-133)
    const links = {};
    const linksReady = Promise.all(names.map((r) => fetch(new URL(urls[r].replace(/\.pmtiles$/, '_links.json'), location.href).href)
      .then((x) => x.json()).then((j) => Object.assign(links, j.links || {})).catch(() => null)));
    const loaded = new Map();                        // "z/x/y" -> [{lat, lng, p}] for tap lookup
    let on = true;

    const css = (n, f) => (getComputedStyle(document.body).getPropertyValue(n).trim() || f);

    // which archive covers a tile: the first whose header bounds contain the tile centre
    const headers = {};
    names.forEach((r) => archives[r].getHeader().then((h) => { headers[r] = h; layer.redraw(); }).catch(() => {}));
    function archiveFor(z, x, y) {
      const n = Math.pow(2, z), lng = ((x + 0.5) / n) * 360 - 180;
      const lat = (Math.atan(Math.sinh(Math.PI * (1 - (2 * (y + 0.5)) / n))) * 180) / Math.PI;
      return names.find((r) => { const h = headers[r]; return h && lng >= h.minLon - 0.1 && lng <= h.maxLon + 0.1 && lat >= h.minLat - 0.1 && lat <= h.maxLat + 0.1; });
    }

    const BADGE = { yes: ['--pin-yes', '#0072B2'], partial: ['--pin-partial', '#E69F00'], no: ['--pin-no', '#B84A00'] };
    function badge(g, x, y, k, grey) {              // coloured disc with a symbol, so colour is never the only signal
      const b = BADGE[k], r = b ? 5.4 : 4.2;
      g.beginPath(); g.arc(x, y, r, 0, 6.2832); g.fillStyle = b ? css(b[0], b[1]) : grey; g.fill(); g.lineWidth = 1.5; g.strokeStyle = '#fff'; g.stroke();
      if (!b) return;
      g.strokeStyle = '#fff'; g.lineWidth = 1.7; g.lineCap = 'round'; g.beginPath();
      if (k === 'yes') { g.moveTo(x - 2.4, y); g.lineTo(x - 0.6, y + 2); g.lineTo(x + 2.6, y - 2); }
      else if (k === 'no') { g.moveTo(x - 2, y - 2); g.lineTo(x + 2, y + 2); g.moveTo(x + 2, y - 2); g.lineTo(x - 2, y + 2); }
      else { g.moveTo(x - 2.4, y); g.lineTo(x + 2.4, y); }
      g.stroke();
    }
    const Layer = L.GridLayer.extend({
      createTile(c, done) {
        const size = this.getTileSize(), cv = document.createElement('canvas');
        cv.width = size.x; cv.height = size.y; cv.setAttribute('aria-hidden', 'true');
        const key = c.z + '/' + c.x + '/' + c.y, r = on && c.z >= FEAT_ZOOM.min ? archiveFor(c.z, c.x, c.y) : null;
        if (!r) { setTimeout(() => done(null, cv), 0); return cv; }
        const d = Math.max(0, c.z - NATIVE), z0 = c.z - d, ax = c.x >> d, ay = c.y >> d, s = Math.pow(2, d);
        Promise.all([archives[r].getZxy(z0, ax, ay), linksReady]).then(([res]) => {
          if (!res || !res.data) { done(null, cv); return; }
          const tile = new T.VectorTile(new T.PbfReader(new Uint8Array(res.data))), lyr = tile.layers.places;
          if (!lyr) { done(null, cv); return; }
          const g = cv.getContext('2d'), k = (size.x / lyr.extent) * s, scale = Math.pow(2, c.z), list = [], boxes = [];
          const ox = (c.x - (ax << d)) * size.x, oy = (c.y - (ay << d)) * size.y;
          // SOFT: places with nothing known about access are quiet grey (3.6:1 on white, enough to see the shape), so the
          // places with facts stand out (owner, 2026-12-08: "more grey, smoother")
          const SOFT = '#7B8891', fill = css('--pin-unknown', '#59646C'), edge = css('--pin-edge', '#10212B'), label = c.z >= FEAT_ZOOM.label, rad = c.z < 13 ? 2.2 : c.z < 15 ? 3 : 3.6;
          g.font = '500 11px system-ui, sans-serif'; g.textBaseline = 'middle'; g.lineJoin = 'round';
          const seen = new Set(), pending = [];
          for (let i = 0; i < lyr.length; i++) {
            const f = lyr.feature(i), p = f.properties, pt = f.loadGeometry()[0][0], px = pt.x * k - ox, py = pt.y * k - oy;
            if (px < -40 || py < -12 || px > size.x + 40 || py > size.y + 12) continue;
            const tx = c.x + px / size.x, ty = c.y + py / size.y;
            list.push({ px, py, id: String(p.i).replace(/-/g, '').slice(0, 12), lat: (Math.atan(Math.sinh(Math.PI * (1 - (2 * ty) / scale))) * 180) / Math.PI, lng: (tx / scale) * 360 - 180, p });
            const spot = Math.round(px) + ',' + Math.round(py);     // many places share one building: draw one dot
            if (!seen.has(spot)) {
              seen.add(spot);
              if (c.z >= 15) {
                const lk = links[String(p.i).replace(/-/g, '').slice(0, 12)], k = lk && lk.k !== 'unknown' ? lk.k : 'unknown';
                if (k === 'unknown') {                              // nothing known: a small white disc with a thin grey edge
                  g.beginPath(); g.arc(px, py, 5.5, 0, 6.2832); g.fillStyle = '#fff'; g.fill(); g.lineWidth = 1.5; g.strokeStyle = SOFT; g.stroke();
                  g.beginPath(); g.arc(px, py, 1.8, 0, 6.2832); g.fillStyle = SOFT; g.fill();
                } else {                                            // something known: the look of a rated pin, with its badge
                  g.beginPath(); g.arc(px, py, 8, 0, 6.2832); g.fillStyle = '#fff'; g.fill(); g.lineWidth = 2.5; g.strokeStyle = edge; g.stroke();
                  g.beginPath(); g.arc(px, py, 2.6, 0, 6.2832); g.fillStyle = edge; g.fill();
                  badge(g, px + 7, py - 7, k, fill);
                }
              } else {
                g.beginPath(); g.arc(px, py, rad, 0, 6.2832);
                g.fillStyle = SOFT; g.fill(); g.lineWidth = rad < 3 ? 1 : 1.5; g.strokeStyle = '#fff'; g.stroke();
              }
              if (label && p.n) pending.push({ px, py, n: p.n });
            }
          }
          pending.forEach((o) => {                                  // names, first come first placed, skipping any that would overlap
            const t = o.n.length > 26 ? o.n.slice(0, 25) + '\u2026' : o.n, w = g.measureText(t).width + 4, x0 = o.px + 6, y0 = o.py - 7;
            if (boxes.some((b) => x0 < b[0] + b[2] && x0 + w > b[0] && y0 < b[1] + b[3] && y0 + 14 > b[1])) return;
            boxes.push([x0, y0, w, 14]);
            g.lineWidth = 3; g.strokeStyle = 'rgba(255,255,255,.92)'; g.strokeText(t, o.px + 7, o.py);
            g.fillStyle = '#33424C'; g.fillText(t, o.px + 7, o.py);
          });
          loaded.set(key, list); done(null, cv);
        }).catch(() => done(null, cv));
        return cv;
      },
    });
    const layer = new Layer({ minZoom: FEAT_ZOOM.min, maxZoom: 19, zIndex: 5, className: 'places-layer', keepBuffer: 1 });
    map.on('tileunload', (e) => { if (e.coords && e.tile && e.tile.parentNode === null) loaded.delete(e.coords.z + '/' + e.coords.x + '/' + e.coords.y); });

    // tap: every place within 12 px of the tap (offices share buildings), nearest first, on the tiles loaded at this zoom
    function nearby(latlng) {
      const z = map.getZoom(), here = map.latLngToContainerPoint(latlng), out = [], seen = new Set();
      loaded.forEach((list, key) => {
        if (+key.split('/')[0] !== z) return;
        list.forEach((f) => {
          if (seen.has(f.p.i)) return; const d = here.distanceTo(map.latLngToContainerPoint([f.lat, f.lng]));
          if (d < 12) { seen.add(f.p.i); out.push({ d, f }); }
        });
      });
      return out.sort((a, b) => a.d - b.d).map((o) => o.f);
    }
    const human = (s) => (s || '').replace(/_/g, ' ');
    const E = (s) => String(s).replace(/[&<>"]/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[m]));
    let shown = [];
    function popupHtml(fs) {
      shown = fs.slice(0, 6);
      const row = (f, i) => '<li><button type="button" class="plrow" data-pl="' + i + '"><strong>' + E(f.n) + '</strong>' + (f.c ? '<span>' + E(human(f.c)) + '</span>' : '') + (f.a ? '<span>' + E(f.a) + '</span>' : '') + '</button></li>';
      return '<div class="plpop"><ul>' + shown.map(row).join('') + '</ul>' + (fs.length > 6 ? '<span>and ' + (fs.length - 6) + ' more here. Zoom in to separate them.</span>' : '') + '</div>';
    }
    map.on('click', (e) => {
      if (!on || map.getZoom() < FEAT_ZOOM.min) return;
      const fs = nearby(e.latlng).map((f) => ({ n: f.p.n, c: f.p.c, a: f.p.a || '', lat: f.lat, lng: f.lng, id: f.id }));
      if (!fs.length) return;
      if (fs.length === 1 && opts.open) { opts.open(fs[0]); return; }
      L.popup({ offset: [0, -4], className: 'plpopwrap', autoPan: true }).setLatLng([fs[0].lat, fs[0].lng]).setContent(popupHtml(fs)).openOn(map);
    });
    map.on('popupopen', (e) => {
      const el = e.popup.getElement(); if (!el) return;
      el.querySelectorAll('[data-pl]').forEach((b) => b.addEventListener('click', () => { map.closePopup(); if (opts.open) opts.open(shown[+b.dataset.pl]); }));
    });

    // search: the name index (<region>_places.json) loads the first time someone types, then is matched on this device
    const indexes = {};
    let failed = false;                              // no index (for example the page was opened from disk): stop trying
    const loadAll = () => Promise.all(names.map((r) => indexes[r] || (indexes[r] = fetch(new URL(urls[r].replace(/\.pmtiles$/, '.json'), location.href).href)
      .then((x) => x.json()).then((j) => ({ cats: j.c, rows: j.r, lc: j.r.map((x) => x[0].toLowerCase()) })).catch(() => { failed = true; return null; }))));
    const ready = () => failed || names.every((r) => indexes[r] && indexes[r].then === undefined);
    function search(term, centre, limit, skip) {
      const t = term.trim().toLowerCase(), out = [];
      if (t.length < 2) return out;
      names.forEach((r) => {
        const ix = indexes[r]; if (!ix || ix.then) return;
        for (let i = 0; i < ix.rows.length; i++) {
          const lc = ix.lc[i], start = lc.startsWith(t);
          if (!start && !lc.includes(' ' + t)) continue;
          if (skip && skip.has(lc)) continue;
          const x = ix.rows[i], d = Math.hypot((x[3] - centre.lat) * 111, (x[4] - centre.lng) * 85);
          out.push({ n: x[0], c: ix.cats[x[1]], a: x[2], lat: x[3], lng: x[4], id: x[5], k: (links[x[5]] || {}).k, link: links[x[5]], rank: (start ? 0 : 1000) + d });
        }
      });
      return out.sort((a, b) => a.rank - b.rank).slice(0, limit);
    }
    // swap resolved promises for their value so ready() and search() can read them without waiting
    const load = () => loadAll().then((all) => { names.forEach((r, i) => { if (all[i]) indexes[r] = all[i]; }); });

    return {
      layer, load, ready, search, human, linkOf: (id) => links[id], linksReady,
      add() { layer.addTo(map); },
      isOn() { return on; },
      set(v) { on = !!v; if (on) { if (!map.hasLayer(layer)) layer.addTo(map); else layer.redraw(); } else { loaded.clear(); layer.redraw(); map.closePopup(); } },
    };
  };
})();
