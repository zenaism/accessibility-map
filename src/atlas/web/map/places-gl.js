/* "All places" layer for the MapLibre map (D-150; the Leaflet page uses places.js). Every open, confident Overture place
   in the city, read from one PMTiles file per city with range requests and drawn by the map itself as a dot with a name.
   More places appear with each zoom step (the tier in the tile, scripts/make_place_tiles.py): landmarks first, then
   places people visit, then everything. Names never overlap; from close zoom every place has a dot. A tap opens the
   same card as before. Places with nothing known about access stay soft grey (D-146); a place the other sources know
   wears its rating badge (D-133). Same interface as places.js, so map.js does not change. Plain ES2019. */
(function () {
  'use strict';
  const T = window.AtlasTiles, G = window.maplibregl;
  const TIER_ZOOM = { 1: 13, 2: 15, 3: 17 };          // MapLibre zoom at which each tier first shows (the app's zoom is one more)
  const ALL_DOTS = 17;                               // from here every place has a dot, even where names would overlap
  const FONT = ['Noto Sans Regular'];
  const ARCH = {};                                   // city -> PMTiles archive, read by the "atlaspl" tile protocol below
  if (G && T && !G.__atlaspl) {
    G.__atlaspl = true;
    G.addProtocol('atlaspl', (req) => {
      const m = /^atlaspl:\/\/([^/]+)\/(\d+)\/(\d+)\/(\d+)/.exec(req.url), a = m && ARCH[m[1]];
      if (!a) return Promise.resolve({ data: new Uint8Array() });
      return a.getZxy(+m[2], +m[3], +m[4]).then((r) => ({ data: r && r.data ? new Uint8Array(r.data) : new Uint8Array() }));
    });
  }

  window.AtlasPlaces = function (map, urls, opts) {
    opts = opts || {};
    if (!T || !urls || !Object.keys(urls).length) return null;
    const names = Object.keys(urls), gl = map._gl || null;
    const stem = (r) => new URL(urls[r].replace(/(_v2)?\.pmtiles$/, ''), location.href).href;    // .../tiles/cincinnati_places
    // links (<region>_places_links.json): places the other sources know, found automatically by name and location (D-133)
    const links = {};
    let linksDone; const linksReady = new Promise((res) => { linksDone = res; });
    let on = true;
    const headers = {}, hover = new Set();
    const css = (n, f) => (getComputedStyle(document.body).getPropertyValue(n).trim() || f);
    const dark = () => !!window.atlasTheme && window.atlasTheme.get() === 'dark';
    const lid = (r, t) => 'axpl-' + r + '-' + t;
    const layerIds = () => { const out = []; names.forEach((r) => [1, 2, 3].forEach((t) => { if (gl.getLayer(lid(r, t))) out.push(lid(r, t)); })); return out; };

    // ---- the four small pictures: a soft grey dot, and the look of a rated pin with its badge (symbol and colour)
    function picture(kind) {
      const R = 2, S = kind === 'dot' ? 14 : 30, cv = document.createElement('canvas'); cv.width = cv.height = S * R;
      const g = cv.getContext('2d'), c = S / 2; g.scale(R, R);
      if (kind === 'dot') {
        const soft = dark() ? '#9AA7B0' : '#7B8891';
        g.beginPath(); g.arc(c, c, 5.5, 0, 6.2832); g.fillStyle = dark() ? '#232E36' : '#fff'; g.fill(); g.lineWidth = 1.5; g.strokeStyle = soft; g.stroke();
        g.beginPath(); g.arc(c, c, 1.8, 0, 6.2832); g.fillStyle = soft; g.fill();
      } else {
        const edge = css('--pin-edge', '#10212B'), col = { yes: css('--pin-yes', '#0072B2'), partial: css('--pin-partial', '#E69F00'), no: css('--pin-no', '#B84A00') }[kind];
        g.beginPath(); g.arc(c, c, 8, 0, 6.2832); g.fillStyle = '#fff'; g.fill(); g.lineWidth = 2.5; g.strokeStyle = edge; g.stroke();
        g.beginPath(); g.arc(c, c, 2.6, 0, 6.2832); g.fillStyle = edge; g.fill();
        const x = c + 7, y = c - 7;
        g.beginPath(); g.arc(x, y, 5.4, 0, 6.2832); g.fillStyle = col; g.fill(); g.lineWidth = 1.5; g.strokeStyle = '#fff'; g.stroke();
        g.lineWidth = 1.7; g.lineCap = 'round'; g.beginPath();
        if (kind === 'yes') { g.moveTo(x - 2.4, y); g.lineTo(x - 0.6, y + 2); g.lineTo(x + 2.6, y - 2); }
        else if (kind === 'no') { g.moveTo(x - 2, y - 2); g.lineTo(x + 2, y + 2); g.moveTo(x + 2, y - 2); g.lineTo(x - 2, y + 2); }
        else { g.moveTo(x - 2.4, y); g.lineTo(x + 2.4, y); }
        g.stroke();
      }
      return g.getImageData(0, 0, S * R, S * R);
    }
    function pictures() { ['dot', 'yes', 'partial', 'no'].forEach((k) => { const n = 'axpl-' + k; if (gl.hasImage(n)) gl.removeImage(n); gl.addImage(n, picture(k), { pixelRatio: 2 }); }); }

    // ---- what the links change: a place already drawn as an atlas pin is left out, a place with a known rating wears it
    const twins = () => Object.keys(links).filter((id) => links[id].a);
    const known = () => Object.keys(links).filter((id) => !links[id].a && ({ yes: 1, partial: 1, no: 1 })[links[id].k]);
    function iconOf() {
      const e = ['match', ['get', 'i']];
      ['yes', 'partial', 'no'].forEach((k) => { const ids = known().filter((id) => links[id].k === k); if (ids.length) e.push(ids, 'axpl-' + k); });
      if (e.length === 2) return 'axpl-dot';
      e.push('axpl-dot'); return e;
    }
    function filterOf(t) { const f = ['all', ['==', ['get', 't'], t]], tw = twins(); if (tw.length) f.push(['!', ['in', ['get', 'i'], ['literal', tw]]]); return f; }
    const orderOf = () => (known().length ? ['case', ['in', ['get', 'i'], ['literal', known()]], -1, ['get', 'k']] : ['get', 'k']);

    function draw(r) {
      const h = headers[r]; if (!gl || !h) return;
      const src = 'axpl-' + r;
      if (!gl.getSource(src)) gl.addSource(src, { type: 'vector', tiles: ['atlaspl://' + r + '/{z}/{x}/{y}'], minzoom: h.minZoom, maxzoom: h.maxZoom, bounds: [h.minLon, h.minLat, h.maxLon, h.maxLat] });
      const under = gl.getLayer('poi_transit') ? 'poi_transit' : undefined;      // street and town names keep priority over place names
      [3, 2, 1].forEach((t) => {                                                 // later layers are placed first: landmarks win
        const id = lid(r, t);
        if (gl.getLayer(id)) return;
        gl.addLayer({
          id, type: 'symbol', source: src, 'source-layer': 'places', minzoom: TIER_ZOOM[t], filter: filterOf(t),
          layout: {
            visibility: on ? 'visible' : 'none', 'symbol-sort-key': orderOf(),
            'icon-image': iconOf(), 'icon-padding': 2, 'icon-allow-overlap': ['step', ['zoom'], false, ALL_DOTS, true],
            'text-field': ['get', 'n'], 'text-font': FONT, 'text-size': t === 1 ? 12.5 : 12, 'text-max-width': 9, 'text-padding': 3,
            'text-variable-anchor': ['left', 'right', 'top', 'bottom'], 'text-radial-offset': 0.85, 'text-justify': 'auto', 'text-optional': true,
          },
          paint: { 'text-color': dark() ? '#D5DEE4' : '#33424C', 'text-halo-color': dark() ? 'rgba(17,24,29,.92)' : 'rgba(255,255,255,.92)', 'text-halo-width': 1.4 },
        }, under);
        if (!hover.has(id)) {
          hover.add(id);
          gl.on('mouseenter', id, () => { gl.getCanvas().style.cursor = 'pointer'; });
          gl.on('mouseleave', id, () => { gl.getCanvas().style.cursor = ''; });
        }
      });
    }
    function drawAll() { if (!gl) return; pictures(); names.forEach(draw); }
    function relink() {                                                           // the links arrived after the layers were drawn
      if (!gl) return;
      names.forEach((r) => [1, 2, 3].forEach((t) => {
        const id = lid(r, t); if (!gl.getLayer(id)) return;
        gl.setFilter(id, filterOf(t)); gl.setLayoutProperty(id, 'icon-image', iconOf()); gl.setLayoutProperty(id, 'symbol-sort-key', orderOf());
      }));
    }
    // A city's files are asked for when the map first comes within 40 km of it, not all cities at the start:
    // the tile file (its header says where and which zooms), the links, and later the search index.
    const started = new Set(), VIEW = (window.__MAPCFG && window.__MAPCFG.view) || {};
    function near(r) { const v = VIEW[r]; if (!v) return false; const c = map.getCenter(); return Math.hypot((v[0][0] - c.lat) * 111, (v[0][1] - c.lng) * 85) < 40; }
    function start(r) {
      if (started.has(r)) return;
      started.add(r);
      fetch(stem(r) + '_links.json').then((x) => x.json()).then((j) => { Object.assign(links, j.links || {}); if (gl) map._ready(relink); }).catch(() => null).then(linksDone);
      if (!gl) return;
      ARCH[r] = new T.PMTiles(new T.FetchSource(new URL(urls[r], location.href).href));
      ARCH[r].getHeader().then((h) => { headers[r] = h; map._ready(() => { if (!gl.hasImage('axpl-dot')) pictures(); draw(r); }); }).catch(() => {});
    }
    const wake = () => names.forEach((r) => { if (near(r)) start(r); });
    map.on('moveend', wake); wake();
    if (gl) map.on('styleload', drawAll);                                         // Light or Dark was switched: the basemap is new

    // ---- tap: every place within 12 px of the dot that was tapped (offices share buildings), nearest first
    const human = (s) => (s || '').replace(/_/g, ' ');
    const E = (s) => String(s).replace(/[&<>"]/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[m]));
    const asDot = (f) => ({ n: f.properties.n, c: f.properties.c || '', a: f.properties.a || '', lat: f.geometry.coordinates[1], lng: f.geometry.coordinates[0], id: String(f.properties.i) });
    function nearby(pt) {
      const ids = layerIds(); if (!ids.length) return [];
      const hit = gl.queryRenderedFeatures([[pt.x - 10, pt.y - 10], [pt.x + 10, pt.y + 10]], { layers: ids });
      if (!hit.length) return [];
      const first = hit[0], at = gl.project(first.geometry.coordinates), z = gl.getZoom(), tw = new Set(twins()), seen = new Set([String(first.properties.i)]), out = [{ d: 0, f: first }];
      names.forEach((r) => {
        if (!gl.getSource('axpl-' + r)) return;
        gl.querySourceFeatures('axpl-' + r, { sourceLayer: 'places' }).forEach((f) => {
          const id = String(f.properties.i);
          if (seen.has(id) || tw.has(id) || TIER_ZOOM[f.properties.t] > z) return;
          const p = gl.project(f.geometry.coordinates), d = Math.hypot(p.x - at.x, p.y - at.y);
          if (d < 12) { seen.add(id); out.push({ d, f }); }
        });
      });
      return out.sort((a, b) => a.d - b.d).map((o) => asDot(o.f));
    }
    let shown = [];
    function popupHtml(fs) {
      shown = fs.slice(0, 6);
      const row = (f, i) => '<li><button type="button" class="plrow" data-pl="' + i + '"><strong>' + E(f.n) + '</strong>' + (f.c ? '<span>' + E(human(f.c)) + '</span>' : '') + (f.a ? '<span>' + E(f.a) + '</span>' : '') + '</button></li>';
      return '<div class="plpop"><ul>' + shown.map(row).join('') + '</ul>' + (fs.length > 6 ? '<span>and ' + (fs.length - 6) + ' more here. Zoom in to separate them.</span>' : '') + '</div>';
    }
    if (gl) {
      map.on('click', (e) => {
        if (!on || !e.containerPoint) return;
        const fs = nearby(e.containerPoint);
        if (!fs.length) return;
        if (fs.length === 1 && opts.open) { opts.open(fs[0]); return; }
        L.popup({ offset: [0, -4], className: 'plpopwrap', autoPan: true }).setLatLng([fs[0].lat, fs[0].lng]).setContent(popupHtml(fs)).openOn(map);
      });
      map.on('popupopen', (e) => {
        const el = e.popup.getElement(); if (!el) return;
        el.querySelectorAll('[data-pl]').forEach((b) => b.addEventListener('click', () => { map.closePopup(); if (opts.open) opts.open(shown[+b.dataset.pl]); }));
      });
    }

    // ---- search: the name index (<region>_places.json) loads the first time someone types, then is matched on this device
    const indexes = {};
    let failed = false;                              // no index (for example the page was opened from disk): stop trying
    const mine = () => names.filter((r) => started.has(r));                      // the cities the map has been near
    const loadAll = () => Promise.all(mine().map((r) => indexes[r] || (indexes[r] = fetch(stem(r) + '.json')
      .then((x) => x.json()).then((j) => ({ cats: j.c, rows: j.r, lc: j.r.map((x) => x[0].toLowerCase()) })).catch(() => { failed = true; return null; }))));
    const ready = () => failed || mine().every((r) => indexes[r] && indexes[r].then === undefined);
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
    const load = () => { const rs = mine(); return loadAll().then((all) => { rs.forEach((r, i) => { if (all[i]) indexes[r] = all[i]; }); }); };

    return {
      layer: null, load, ready, search, human, linkOf: (id) => links[id], linksReady,
      add() { this.set(true); },
      isOn() { return on; },
      set(v) { on = !!v; if (!gl) return; if (!on) map.closePopup(); map._ready(() => layerIds().forEach((id) => gl.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none'))); },
    };
  };
})();
