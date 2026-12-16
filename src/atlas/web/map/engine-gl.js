/* The map engine adapter (D-151). The app (map.js, nav.js, streets.js, report.js) was written against Leaflet 1.9 and
   calls about 90 of its functions. This file answers the same calls with MapLibre GL JS, so the app runs unchanged on a
   vector basemap that stays sharp at every zoom. Only the functions the app uses exist here; it is not a general Leaflet
   replacement. When the Leaflet pages are retired, callers can move to MapLibre's own calls one at a time.

   What is the same for the app: zoom numbers (Leaflet's zoom z is MapLibre's z - 1), [lat, lng] order, the pin markup
   (pins stay HTML, so map.css styles them as before), the cluster options, and "a tap on a pin is not a tap on the map".
   What is new: the basemap follows the Light and Dark theme, and a device that cannot draw the map keeps the list,
   search, cards and written directions, with one line in place of the map. Plain ES2019, no build step. */
(function () {
  'use strict';
  const G = window.maplibregl;
  const ZOFF = 1, D2R = Math.PI / 180;
  const REDUCED = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  const MAPS = new Set();
  let SEQ = 0;

  // ---------------------------------------------------------------- values: a place on earth, a point on screen, a box
  function LL(a, b) {
    if (a == null) return null;
    if (Array.isArray(a)) return { lat: +a[0], lng: +a[1] };
    if (typeof a === 'object') return { lat: +a.lat, lng: +(a.lng != null ? a.lng : a.lon) };
    return { lat: +a, lng: +b };
  }
  function Pt(x, y) {
    return {
      x, y,
      add(o) { const p = Array.isArray(o) ? { x: o[0], y: o[1] } : o; return Pt(x + p.x, y + p.y); },
      subtract(o) { const p = Array.isArray(o) ? { x: o[0], y: o[1] } : o; return Pt(x - p.x, y - p.y); },
      distanceTo(o) { return Math.hypot(x - o.x, y - o.y); },
    };
  }
  function Bounds(pts) {
    const b = {
      s: 90, w: 180, n: -90, e: -180,
      extend(p) { const q = LL(p); if (q && isFinite(q.lat) && isFinite(q.lng)) { b.s = Math.min(b.s, q.lat); b.n = Math.max(b.n, q.lat); b.w = Math.min(b.w, q.lng); b.e = Math.max(b.e, q.lng); } return b; },
      isValid() { return b.s <= b.n && b.w <= b.e; },
      contains(p) { const q = LL(p); return q.lat >= b.s && q.lat <= b.n && q.lng >= b.w && q.lng <= b.e; },
      pad(r) { const dy = (b.n - b.s) * r, dx = (b.e - b.w) * r; return Bounds([[b.s - dy, b.w - dx], [b.n + dy, b.e + dx]]); },
      getCenter() { return { lat: (b.s + b.n) / 2, lng: (b.w + b.e) / 2 }; },
      getSouthWest() { return { lat: b.s, lng: b.w }; },
      getNorthEast() { return { lat: b.n, lng: b.e }; },
    };
    (pts || []).forEach(b.extend);
    return b;
  }
  // the whole world as one square of pixels at a Leaflet zoom (256 px at zoom 0): the app shifts a view by pixels with it
  function worldPx(ll, z) {
    const s = 256 * Math.pow(2, z), sin = Math.max(-0.9999, Math.min(0.9999, Math.sin(ll.lat * D2R)));
    return Pt(((ll.lng + 180) / 360) * s, (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * s);
  }
  function worldLL(p, z) {
    const s = 256 * Math.pow(2, z), n = Math.PI - (2 * Math.PI * p.y) / s;
    return { lat: (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n))), lng: (p.x / s) * 360 - 180 };
  }
  const theme = () => (window.atlasTheme && window.atlasTheme.get() === 'dark' ? 'dark' : 'light');
  const basemap = () => (window.__BASEMAP || {})[theme()] || (window.__BASEMAP || {}).light || { version: 8, sources: {}, layers: [] };
  // the colour behind the tiles is the ground colour of the basemap, so a tile that is still loading does not flash
  const ground = () => { const b = (basemap().layers || []).find((l) => l.type === 'background'); return (b && b.paint && b.paint['background-color']) || '#e9edf0'; };

  // ---------------------------------------------------------------- the map
  class LMap {
    constructor(target, o) {
      o = o || {};
      this._el = typeof target === 'string' ? document.getElementById(target) : target;
      this._h = {}; this._vecs = new Set(); this._hits = new Map(); this._waiting = []; this._loaded = false; this._popup = null;
      this._animate = o.zoomAnimation !== false && !REDUCED.matches;
      this._center = { lat: 39.5, lng: -84.7 }; this._zoom = 12; this._goal = null;
      this._el.classList.add('leaflet-container', 'atlas-gl');
      this._el.style.background = ground();
      try {
        if (!G) throw new Error('no map library');
        this._gl = new G.Map({
          container: this._el, style: basemap(), center: [this._center.lng, this._center.lat], zoom: this._zoom - ZOFF, minZoom: 2, maxZoom: 19,
          attributionControl: false, dragRotate: false, pitchWithRotate: false, touchPitch: false, maxPitch: 0, keyboard: o.keyboard !== false,
          fadeDuration: this._animate ? 250 : 0,
        });
      } catch (e) {
        this._gl = null;                                   // no WebGL: the list, search, cards and directions carry the app
        this._el.classList.add('atlas-nomap');
        const p = document.createElement('p'); p.className = 'nomap'; p.textContent = 'The map cannot be drawn on this device. The list, search and directions still work.';
        this._el.appendChild(p);
        return;
      }
      const gl = this._gl;
      gl.touchZoomRotate.disableRotation();
      if (gl.keyboard && gl.keyboard.disableRotation) gl.keyboard.disableRotation();
      MAPS.add(this);
      gl.on('load', () => { this._loaded = true; const w = this._waiting; this._waiting = []; w.forEach((f) => f()); });
      gl.on('style.load', () => {                           // a new basemap (Light or Dark): put our own layers back on it
        if (!this._loaded) return;
        this._vecs.forEach((v) => v._add(gl));
        this._fire('styleload', {});
      });
      gl.on('moveend', () => { if (!gl.isMoving()) this._goal = null; });
      ['zoomend', 'moveend', 'zoomstart', 'movestart', 'move', 'zoom'].forEach((t) => gl.on(t, () => this._fire(t, {})));
      gl.on('dragstart', () => this._fire('dragstart', {}));
      gl.on('click', (e) => {
        const ids = [...this._hits.keys()].filter((id) => gl.getLayer(id));
        if (ids.length) {                                   // a tap on one of our lines is not a tap on the map
          const f = gl.queryRenderedFeatures([[e.point.x - 6, e.point.y - 6], [e.point.x + 6, e.point.y + 6]], { layers: ids });
          if (f.length) { const v = this._hits.get(f[0].layer.id); if (v) v._fire('click', { latlng: LL(e.lngLat), target: v }); return; }
        }
        this._fire('click', { latlng: LL(e.lngLat), containerPoint: Pt(e.point.x, e.point.y), originalEvent: e.originalEvent });
      });
    }
    // events
    on(type, fn) { (this._h[type] = this._h[type] || []).push(fn); return this; }
    once(type, fn) { const g = (e) => { this.off(type, g); fn(e); }; return this.on(type, g); }
    off(type, fn) { if (this._h[type]) this._h[type] = fn ? this._h[type].filter((f) => f !== fn) : []; return this; }
    _fire(type, e) { (this._h[type] || []).slice().forEach((f) => f(Object.assign({ type, target: this }, e))); }
    fire(type, e) { this._fire(type, e || {}); return this; }
    _ready(fn) { if (!this._gl) return; if (this._loaded) fn(); else this._waiting.push(fn); }
    whenReady(fn) { this._ready(fn); return this; }
    // view
    setView(c, z, o) {
      const ll = LL(c); this._center = ll; if (z != null) this._zoom = z;
      if (!this._gl) { this._fire('zoomend', {}); this._fire('moveend', {}); return this; }   // no map drawn: the app still hears that the view changed
      if (this._gl) {
        const v = { center: [ll.lng, ll.lat], zoom: this._zoom - ZOFF };
        if ((o && o.animate === false) || !this._animate || !this._loaded) { this._goal = null; this._gl.jumpTo(v); } else { this._goal = { zoom: this._zoom, center: ll }; this._gl.easeTo(Object.assign({ duration: 350 }, v)); }
      }
      return this;
    }
    getZoom() { if (!this._gl) return this._zoom; if (this._goal && this._gl.isMoving()) return this._goal.zoom; return Math.round((this._gl.getZoom() + ZOFF) * 100) / 100; }
    getCenter() { if (!this._gl) return this._center; if (this._goal && this._gl.isMoving()) return this._goal.center; return LL(this._gl.getCenter()); }
    getBounds() { if (!this._gl) return Bounds([this._center]); const b = this._gl.getBounds(); return Bounds([[b.getSouth(), b.getWest()], [b.getNorth(), b.getEast()]]); }
    getSize() { return Pt(this._el.clientWidth, this._el.clientHeight); }
    getContainer() { return this._el; }
    _step(d) { if (!this._gl) return this; const z = Math.max(2, Math.min(19, Math.round(this._gl.getZoom()) + d)); if (this._animate) { this._goal = { zoom: z + ZOFF, center: LL(this._gl.getCenter()) }; this._gl.easeTo({ zoom: z, duration: 250 }); } else this._gl.jumpTo({ zoom: z }); return this; }
    zoomIn() { return this._step(1); }
    zoomOut() { return this._step(-1); }
    invalidateSize() { if (this._gl) this._gl.resize(); return this; }
    fitBounds(b, o) {
      o = o || {};
      if (!this._gl || !b || !b.isValid()) return this;
      const tl = o.paddingTopLeft || o.padding || [0, 0], br = o.paddingBottomRight || o.padding || [0, 0], sz = this.getSize();
      // MapLibre refuses padding larger than the map; Leaflet shrank it silently, so do the same
      const fx = Math.min(1, Math.max(0, sz.x - 40) / Math.max(1, tl[0] + br[0])), fy = Math.min(1, Math.max(0, sz.y - 40) / Math.max(1, tl[1] + br[1]));
      const pad = { left: tl[0] * fx, top: tl[1] * fy, right: br[0] * fx, bottom: br[1] * fy };
      const cam = this._gl.cameraForBounds([[b.w, b.s], [b.e, b.n]], { padding: pad, maxZoom: (o.maxZoom != null ? o.maxZoom : 19 + ZOFF) - ZOFF });
      if (!cam) return this;
      const v = { center: cam.center, zoom: Math.floor(cam.zoom * 4 + 1e-6) / 4, padding: { top: 0, bottom: 0, left: 0, right: 0 } };   // quarter steps: a little air around the fit
      if (o.animate === false || !this._animate || !this._loaded) { this._goal = null; this._gl.jumpTo(v); }
      else { this._goal = { zoom: v.zoom + ZOFF, center: LL(cam.center) }; this._gl.easeTo(Object.assign({ duration: 350 }, v)); }
      return this;
    }
    project(c, z) { return worldPx(LL(c), z == null ? this.getZoom() : z); }
    unproject(p, z) { return worldLL(p, z == null ? this.getZoom() : z); }
    latLngToContainerPoint(c) { if (!this._gl) return Pt(0, 0); const ll = LL(c), p = this._gl.project([ll.lng, ll.lat]); return Pt(p.x, p.y); }
    containerPointToLatLng(p) { if (!this._gl) return this._center; return LL(this._gl.unproject([p.x, p.y])); }
    get _animatingZoom() { return !!this._gl && this._gl.isZooming(); }
    // layers
    createPane() { return { style: {} }; }                 // panes were Leaflet's drawing order; here markers carry their own
    addLayer(l) { l.addTo(this); return this; }
    removeLayer(l) { if (l && l.remove) l.remove(); return this; }
    hasLayer(l) { return !!l && l._map === this; }
    closePopup() { if (this._popup) { this._popup.remove(); this._popup = null; } return this; }
    remove() { MAPS.delete(this); if (this._gl) this._gl.remove(); this._gl = null; }
  }
  // the basemap follows the theme switch; our own layers are put back by the style.load handler above
  document.addEventListener('atlas:theme-changed', () => MAPS.forEach((m) => { if (m._gl) { m._el.style.background = ground(); m._gl.setStyle(basemap(), { diff: false }); } }));

  // ---------------------------------------------------------------- things with events that sit on a map or in a group
  class Layer {
    constructor() { this._h = {}; this._map = null; this._group = null; }
    on(type, fn) { (this._h[type] = this._h[type] || []).push(fn); return this; }
    off(type, fn) { if (this._h[type]) this._h[type] = fn ? this._h[type].filter((f) => f !== fn) : []; return this; }
    _fire(type, e) { (this._h[type] || []).slice().forEach((f) => f(Object.assign({ type, target: this }, e))); }
    addTo(t) { if (t instanceof LMap) this._attach(t); else t.addLayer(this); return this; }
    remove() { if (this._group) { const g = this._group; this._group = null; g.removeLayer(this); } this._detach(); return this; }
    _attach(m) { this._map = m; }
    _detach() { this._map = null; }
  }

  // ---------------------------------------------------------------- HTML markers: the pin markup of the app, unchanged
  function divIcon(o) { return Object.assign({ className: '', html: '', iconSize: [12, 12] }, o, { _div: true }); }
  class Marker extends Layer {
    constructor(c, o) { super(); this.options = o || {}; this._ll = LL(c); this._mk = null; this._el = null; this._in = null; }
    _build() {
      const o = this.options, el = document.createElement('div'), inn = document.createElement('div');
      el.className = 'axgl-marker'; el.appendChild(inn); this._el = el; this._in = inn;
      el.style.zIndex = String((o.pane === 'you' ? 650 : 600) + (o.zIndexOffset || 0));
      if (o.title) el.title = o.title;
      if (o.keyboard === false || o.interactive === false) { el.setAttribute('aria-hidden', 'true'); el.setAttribute('role', 'presentation'); el.setAttribute('aria-label', ''); el.tabIndex = -1; }
      else { el.setAttribute('role', 'button'); el.setAttribute('aria-label', o.alt || o.title || 'Marker'); el.tabIndex = 0; el.addEventListener('keydown', (e) => { if (e.key === 'Enter') this._fire('click', { latlng: this._ll }); }); }
      if (o.interactive === false) el.style.pointerEvents = 'none';
      else el.addEventListener('click', (e) => { e.stopPropagation(); this._fire('click', { latlng: this._ll, originalEvent: e }); });   // not a tap on the map
      this._mk = new G.Marker({ element: el, anchor: 'top-left', draggable: !!o.draggable }).setLngLat([this._ll.lng, this._ll.lat]);
      if (o.draggable) this._mk.on('dragend', () => { this._ll = LL(this._mk.getLngLat()); this._fire('dragend', { target: this }); });
      this._paint();
    }
    _paint() {
      const ic = this.options.icon || divIcon({}), size = ic.iconSize || [12, 12], a = ic.iconAnchor || [size[0] / 2, size[1] / 2];
      this._in.className = 'leaflet-marker-icon ' + (ic.className || '');
      this._in.style.width = size[0] + 'px'; this._in.style.height = size[1] + 'px';
      this._in.innerHTML = ic.html || '';
      this._mk.setOffset([-a[0], -a[1]]);
    }
    _attach(m) { this._map = m; if (!m._gl) return; if (!this._mk) this._build(); this._mk.addTo(m._gl); }
    _detach() { this._map = null; if (this._mk) this._mk.remove(); }
    setIcon(ic) { this.options.icon = ic; if (this._mk) this._paint(); return this; }
    setLatLng(c) { this._ll = LL(c); if (this._mk) this._mk.setLngLat([this._ll.lng, this._ll.lat]); return this; }
    getLatLng() { return this._ll; }
    bindTooltip(t) { this.options.title = t; if (this._el) this._el.title = t; return this; }
    getElement() { return this._el; }
  }
  function circleMarker(c, o) {                              // a small round dot, drawn as SVG like Leaflet drew it (the report form's place picker)
    o = o || {}; const r = o.radius || 8, w = o.weight == null ? 2 : o.weight, d = 2 * (r + w), m = r + w;
    const path = 'M' + (m - r) + ',' + m + 'a' + r + ',' + r + ' 0 1,0 ' + 2 * r + ',0a' + r + ',' + r + ' 0 1,0 ' + -2 * r + ',0';
    return new Marker(c, { keyboard: false, icon: divIcon({ className: 'axgl-dot', iconSize: [d, d], html: '<svg width="' + d + '" height="' + d + '" aria-hidden="true" style="display:block;cursor:pointer"><path class="leaflet-interactive" d="' + path + '" fill="' + (o.fillColor || '#0B6E75') + '" fill-opacity="' + (o.fillOpacity == null ? 1 : o.fillOpacity) + '" stroke="' + (o.color || '#11181D') + '" stroke-width="' + w + '"/></svg>' }) });
  }

  // ---------------------------------------------------------------- groups
  class LayerGroup extends Layer {
    constructor() { super(); this._items = new Set(); }
    addLayer(l) { if (!this._items.has(l)) { this._items.add(l); l._group = this; if (this._map) l._attach(this._map); } return this; }
    removeLayer(l) { if (this._items.delete(l)) { l._group = null; l._detach(); } return this; }
    clearLayers() { [...this._items].forEach((l) => this.removeLayer(l)); return this; }
    hasLayer(l) { return this._items.has(l); }
    _attach(m) { this._map = m; this._items.forEach((l) => l._attach(m)); }
    _detach() { this._items.forEach((l) => l._detach()); this._map = null; }
  }
  // Pins that sit close together are shown as one counted group until the zoom named in disableClusteringAtZoom.
  // Groups are worked out at whole zoom levels from pixel distance, and only what is in view is on the page.
  class ClusterGroup extends Layer {
    constructor(o) { super(); this.options = Object.assign({ maxClusterRadius: 80 }, o); this._items = new Set(); this._shown = new Set(); this._bubbles = []; this._due = false; this._tick = () => this._refresh(); }
    addLayer(l) { if (!this._items.has(l)) { this._items.add(l); l._group = this; this._later(); } return this; }
    addLayers(a) { a.forEach((l) => { if (!this._items.has(l)) { this._items.add(l); l._group = this; } }); this._later(); return this; }
    removeLayer(l) { if (this._items.delete(l)) { l._group = null; if (this._shown.delete(l)) l._detach(); this._later(); } return this; }
    clearLayers() { this._items.forEach((l) => { l._group = null; }); this._items.clear(); this._later(); return this; }
    hasLayer(l) { return this._items.has(l); }
    _attach(m) { this._map = m; m.on('moveend', this._tick); m.on('styleload', this._tick); this._refresh(); }
    _detach() { if (this._map) this._map.off('moveend', this._tick); this._clear(); this._map = null; }
    _later() { if (this._due) return; this._due = true; Promise.resolve().then(() => { this._due = false; this._refresh(); }); }
    _clear() { this._shown.forEach((l) => l._detach()); this._shown.clear(); this._bubbles.forEach((b) => b._detach()); this._bubbles = []; }
    _refresh() {
      const m = this._map; if (!m || !m._gl) return;
      const o = this.options, z = m.getZoom(), zc = Math.floor(z + 1e-6), view = m.getBounds().pad(0.25), show = new Set(), groups = [];
      if (o.disableClusteringAtZoom != null && z >= o.disableClusteringAtZoom) this._items.forEach((l) => { if (view.contains(l._ll)) show.add(l); });
      else {
        const R = o.maxClusterRadius, grid = new Map();
        this._items.forEach((l) => {
          const p = worldPx(l._ll, zc), gx = Math.floor(p.x / R), gy = Math.floor(p.y / R);
          let hit = null;
          for (let i = gx - 1; i <= gx + 1 && !hit; i++) for (let j = gy - 1; j <= gy + 1 && !hit; j++) { const c = grid.get(i + ':' + j); if (c) hit = c.find((g) => Math.hypot(g.x - p.x, g.y - p.y) <= R); }
          if (hit) { hit.kids.push(l); return; }
          const g = { x: p.x, y: p.y, kids: [l] }, k = gx + ':' + gy;
          if (!grid.has(k)) grid.set(k, []); grid.get(k).push(g); groups.push(g);
        });
        groups.forEach((g) => { if (g.kids.length === 1) { if (view.contains(g.kids[0]._ll)) show.add(g.kids[0]); } });
      }
      this._shown.forEach((l) => { if (!show.has(l)) { l._detach(); this._shown.delete(l); } });
      show.forEach((l) => { if (!this._shown.has(l)) { l._attach(m); this._shown.add(l); } });
      this._bubbles.forEach((b) => b._detach()); this._bubbles = [];
      groups.filter((g) => g.kids.length > 1).forEach((g) => {
        const b = Bounds(g.kids.map((k) => k._ll)), c = { lat: g.kids.reduce((s, k) => s + k._ll.lat, 0) / g.kids.length, lng: g.kids.reduce((s, k) => s + k._ll.lng, 0) / g.kids.length };
        if (!view.contains(c)) return;
        const api = { getChildCount: () => g.kids.length, getAllChildMarkers: () => g.kids.slice() };
        const mk = new Marker(c, { keyboard: false, icon: o.iconCreateFunction ? o.iconCreateFunction(api) : divIcon({ html: String(g.kids.length) }) });
        mk.on('click', () => {                               // open the group: zoom until its pins separate
          if (b.s === b.n && b.w === b.e) m.setView(c, Math.max(z + 2, o.disableClusteringAtZoom || z + 2));
          else m.fitBounds(b, { padding: [60, 60], maxZoom: o.disableClusteringAtZoom || 18 });
        });
        mk._attach(m); this._bubbles.push(mk);
      });
    }
  }

  // ---------------------------------------------------------------- lines and areas, drawn by the map itself
  class Vec extends Layer {
    constructor(o) { super(); this.options = o || {}; this._id = 'ax' + (++SEQ); }
    _ids() { return [this._id]; }
    _attach(m) { this._map = m; if (!m._gl) return; m._vecs.add(this); m._ready(() => { if (this._map === m) this._add(m._gl); }); }
    _detach() { const m = this._map; this._map = null; if (!m) return; m._vecs.delete(this); this._ids().forEach((id) => m._hits.delete(id)); if (m._gl) this._rm(m._gl); }
    _rm(gl) { try { this._ids().forEach((id) => { if (gl.getLayer(id)) gl.removeLayer(id); }); if (gl.getSource(this._id)) gl.removeSource(this._id); } catch (e) { /* the map is being removed */ } }
    _src(gl, data) { if (gl.getSource(this._id)) gl.getSource(this._id).setData(data); else gl.addSource(this._id, { type: 'geojson', data }); }
    _line(gl, id, o) {
      if (gl.getLayer(id)) return;
      const w = o.weight == null ? 3 : o.weight, paint = { 'line-color': o.color || '#3388ff', 'line-width': w, 'line-opacity': o.opacity == null ? 1 : o.opacity };
      if (o.dashArray) paint['line-dasharray'] = String(o.dashArray).split(/[ ,]+/).map((n) => +n / w);   // Leaflet counts pixels, MapLibre line widths
      gl.addLayer({ id, type: 'line', source: this._id, layout: { 'line-cap': o.lineCap || 'round', 'line-join': o.lineJoin || 'round' }, paint });
    }
  }
  class Polyline extends Vec {
    constructor(pts, o) { super(o); this._pts = pts.map((p) => LL(p)); }
    _add(gl) { this._src(gl, { type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: this._pts.map((p) => [p.lng, p.lat]) } }); this._line(gl, this._id, this.options); }
    getBounds() { return Bounds(this._pts); }
  }
  class GeoJSON extends Vec {                                  // a trail: the line, and a wider unseen line that takes the tap
    constructor(data, o) { super((o && o.style) || {}); this._data = data; }
    _ids() { return [this._id, this._id + 'h']; }
    _add(gl) {
      this._src(gl, this._data); this._line(gl, this._id, this.options);
      if (!gl.getLayer(this._id + 'h')) gl.addLayer({ id: this._id + 'h', type: 'line', source: this._id, layout: { 'line-cap': 'round' }, paint: { 'line-color': '#000', 'line-opacity': 0.01, 'line-width': (this.options.weight || 3) + 18 } });
      if (this._map) this._map._hits.set(this._id + 'h', this);
    }
  }
  class Circle extends Vec {                                   // radius in metres (the accuracy ring around "you are here")
    constructor(c, o) { super(o); this._ll = LL(c); }
    _ids() { return [this._id, this._id + 'o']; }
    _add(gl) {
      const o = this.options, r = o.radius || 10, ring = [], dLat = r / 111320, dLng = r / (111320 * Math.cos(this._ll.lat * D2R));
      for (let i = 0; i <= 48; i++) { const a = (i / 48) * 2 * Math.PI; ring.push([this._ll.lng + dLng * Math.cos(a), this._ll.lat + dLat * Math.sin(a)]); }
      this._src(gl, { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [ring] } });
      if (!gl.getLayer(this._id)) gl.addLayer({ id: this._id, type: 'fill', source: this._id, paint: { 'fill-color': o.fillColor || o.color || '#3388ff', 'fill-opacity': o.fillOpacity == null ? 0.2 : o.fillOpacity } });
      if (!gl.getLayer(this._id + 'o')) gl.addLayer({ id: this._id + 'o', type: 'line', source: this._id, paint: { 'line-color': o.color || '#3388ff', 'line-width': o.weight == null ? 2 : o.weight } });
    }
  }

  // ---------------------------------------------------------------- a small window over the map
  class Popup {
    constructor(o) { this.options = o || {}; this._ll = null; this._html = ''; this._p = null; }
    setLatLng(c) { this._ll = LL(c); return this; }
    setContent(h) { this._html = h; return this; }
    getElement() { return this._p ? this._p.getElement() : null; }
    remove() { if (this._p) this._p.remove(); this._p = null; return this; }
    openOn(m) {
      if (!m._gl) return this;
      m.closePopup();
      this._p = new G.Popup({ className: this.options.className || '', offset: 10, maxWidth: '260px', focusAfterOpen: false }).setLngLat([this._ll.lng, this._ll.lat]).setHTML(this._html).addTo(m._gl);
      m._popup = this; m._fire('popupopen', { popup: this });
      return this;
    }
  }

  const nothing = () => ({ addTo() { return this; }, remove() { return this; } });
  window.L = {
    atlasEngine: 'maplibre', version: 'atlas-gl',
    map: (t, o) => new LMap(t, o),
    tileLayer: nothing,                                       // the basemap is the style, not a layer of pictures
    control: { zoom: (o) => ({ addTo(m) { if (m._gl) m._gl.addControl(new G.NavigationControl({ showCompass: false }), (o && o.position === 'topright') ? 'top-right' : 'top-left'); return this; } }) },
    latLng: LL, latLngBounds: function (a, b) { return Bounds(arguments.length === 2 && !Array.isArray(a[0]) && typeof a[0] !== 'object' ? [a, b] : a); },
    divIcon, marker: (c, o) => new Marker(c, o), circleMarker,
    layerGroup: () => new LayerGroup(), markerClusterGroup: (o) => new ClusterGroup(o),
    polyline: (p, o) => new Polyline(p, o), geoJSON: (d, o) => new GeoJSON(d, o), circle: (c, o) => new Circle(c, o),
    popup: (o) => new Popup(o),
  };

  // The map credit has to stay readable (OpenStreetMap asks for it). On a phone the bottom sheet lies over the foot of
  // the map, so the credit moves up to sit just above the sheet. When the sheet leaves almost no map, it stays put.
  document.addEventListener('DOMContentLoaded', () => {
    const c = document.querySelector('.credit'), p = document.getElementById('panel');
    if (!c || !p || !window.ResizeObserver) return;
    const phone = window.matchMedia('(max-width: 899px)');
    const place = () => {
      const m = c.offsetParent; c.style.bottom = '';
      if (!m || !phone.matches) return;
      const mr = m.getBoundingClientRect(), pr = p.getBoundingClientRect(), over = pr.height ? mr.bottom - pr.top : 0;
      if (over > 0 && mr.height - over > 160) c.style.bottom = Math.round(over + 6) + 'px';
    };
    new ResizeObserver(place).observe(p);
    new MutationObserver(place).observe(p, { attributes: true, attributeFilter: ['class', 'hidden', 'style'] });
    window.addEventListener('resize', place); place();
  });
})();
