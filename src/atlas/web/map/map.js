/* Map app (session B1). Plain ES2019, no build step. Uses the B0 foundation (atlas.ui, atlasTheme, atlas events).
   Data: DATA = {region: FeatureCollection}. Location, saved places and the current view never leave the device. */
(function () {
  'use strict';
  const CFG = window.__MAPCFG, DATA = window.__MAPDATA;
  const ui = atlas.ui, icon = ui.icon, esc = ui.esc;
  const $ = (s, r) => (r || document).querySelector(s);
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } },
  };
  const RK = { accessible: 'yes', partial: 'partial', not_accessible: 'no', unknown: 'unknown' };
  const WORD = { yes: 'Accessible', partial: 'Partly accessible', no: 'Not accessible', unknown: 'Not known' };
  const HELP = {
    yes: 'Step-free entry and an accessible restroom are stated, or the trail is paved.',
    partial: 'Some access features are stated.',
    no: 'A source says it is not accessible.',
    unknown: 'No source yet. This does not mean it is inaccessible.',
  };
  const LAYER = { culture: 'Museum or attraction', park: 'Park or garden', restroom: 'Restroom', adaptive_recreation: 'Adaptive recreation', lodging: 'Lodging', event: 'Event venue', building: 'Building', food_drink: 'Food and drink', service: 'Shop or service', trail: 'Trail' };
  const RANK = { yes: 0, partial: 1, no: 2, unknown: 3 };
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const rating = (it) => RK[it.p.access_rating] || 'unknown';
  const badge = (k) => ui.badge(k, WORD[k]);

  // ------------------------------------------------------------------ items
  const ITEMS = [], byId = new Map();
  let n = 0, markersReady = false;
  function addItems(region, fc) {
    for (const f of fc.features) {
      const p = f.properties;
      const pts = p.layer === 'trail'
        ? (f.geometry.type === 'LineString' ? [f.geometry.coordinates] : (f.geometry.coordinates || [])).flat().map((c) => [c[1], c[0]])
        : [[f.geometry.coordinates[1], f.geometry.coordinates[0]]];
      p.region = p.region || region;
      const it = { i: n++, p, f, pts, dist: null, marker: null, text: (p.name + ' ' + (p.summary || '') + ' ' + (LAYER[p.layer] || '')).toLowerCase() };
      ITEMS.push(it); byId.set(p.link_id, it);
      if (markersReady) makeMarker(it);
    }
    if (markersReady) adoptFavRegions();
  }
  for (const region of Object.keys(DATA)) addItems(region, DATA[region]);
  const asOf = Object.values(DATA)[0].generated;

  // ------------------------------------------------------------------ small helpers
  function metres(a, b) {
    const R = 6371000, r = Math.PI / 180, dLa = (b[0] - a[0]) * r, dLo = (b[1] - a[1]) * r;
    const h = Math.sin(dLa / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLo / 2) ** 2;
    return 2 * R * Math.asin(Math.sqrt(h));
  }
  const fmtDist = (m) => (m < 300 ? Math.max(50, Math.round((m * 3.28084) / 50) * 50) + ' ft' : (m / 1609.34).toFixed(m < 16000 ? 1 : 0) + ' mi');
  const fmtMonth = (s) => { const m = /^(\d{4})-(\d{2})/.exec(s || ''); return m ? MON[+m[2] - 1] + ' ' + m[1] : ''; };
  const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch (e) { return ''; } };
  const layerLabel = (it) => LAYER[it.p.layer] || 'Place';
  const keyVal = (it, name) => { const k = (it.p.keys || []).find((x) => x[0].toLowerCase() === name); return k ? k[1] : null; };
  const factsFor = (it, re) => (it.p.facts || []).filter((f) => re.test(f.attribute));

  // "Open now" from OSM-style hours. Only simple patterns are understood; anything else means "not known", never "open".
  const DAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'];
  function openNow(hours, when) {
    if (!hours) return null;
    const h = String(hours).trim();
    if (h === '24/7') return true;
    const d = (when.getDay() + 6) % 7, minutes = when.getHours() * 60 + when.getMinutes();
    let open = null;
    for (const seg of h.split(';').map((s) => s.trim()).filter(Boolean)) {
      const m = /^((?:Mo|Tu|We|Th|Fr|Sa|Su)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?(?:,(?:Mo|Tu|We|Th|Fr|Sa|Su)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?)*)\s+(off|closed|\d{1,2}:\d{2}-\d{1,2}:\d{2}(?:,\d{1,2}:\d{2}-\d{1,2}:\d{2})*)$/i.exec(seg);
      if (!m) return null;
      let hit = false;
      for (const part of m[1].split(',')) {
        const [a, b] = part.split('-'), i = DAYS.indexOf(a), j = b ? DAYS.indexOf(b) : i;
        hit = hit || (i <= j ? d >= i && d <= j : d >= i || d <= j);
      }
      if (!hit) continue;
      if (/^(off|closed)$/i.test(m[2])) { open = false; continue; }
      open = m[2].split(',').some((r) => {
        const [s, e] = r.split('-').map((t) => { const [x, y] = t.split(':'); return +x * 60 + +y; });
        return s <= e ? minutes >= s && minutes < e : minutes >= s || minutes < e;
      });
    }
    return open;
  }

  // ------------------------------------------------------------------ place types (tiles and chips)
  const TYPES = [
    { id: 'restrooms', label: 'Restrooms', icon: 'toilet', test: (it) => it.p.layer === 'restroom' },
    { id: 'parking', label: 'Parking', icon: 'parking', test: (it) => factsFor(it, /parking/i).some((f) => f.value === 'yes') || keyVal(it, 'parking') === 'yes' },
    { id: 'entrances', label: 'Entrances', icon: 'door', test: (it) => keyVal(it, 'entrance') === 'yes' },
    { id: 'parks', label: 'Parks', icon: 'map', test: (it) => it.p.layer === 'park' },
    { id: 'trails', label: 'Trails', icon: 'route', test: (it) => it.p.layer === 'trail' },
    { id: 'open', label: 'Open now', icon: 'clock', test: (it) => openNow(it.p.details && it.p.details.hours, new Date()) === true },
  ];

  // ------------------------------------------------------------------ saved places (device only)
  const FAV_KEY = 'atlas-favs', FAV2_KEY = 'atlas-favs-v2', SNAP_KEY = 'atlas-fav-snap', LINK_KEY = 'atlas-fav-link';
  const readJson = (k, d) => { try { return JSON.parse(store.get(k)) || d; } catch (e) { return d; } };
  // saved places are {id, region} in atlas-favs-v2; atlas-favs keeps the plain ids for the old page. Old lists are migrated:
  // the region of an old id is looked up in the loaded data (see adoptFavRegions) and is filled in as soon as it is known.
  const FREG = {};
  let FAVS = [];
  (function readFavs() {
    const v2 = readJson(FAV2_KEY, null);
    if (Array.isArray(v2)) { for (const x of v2) if (x && typeof x.id === 'string') { FAVS.push(x.id); if (x.region) FREG[x.id] = x.region; } }
    else FAVS = readJson(FAV_KEY, []).filter((x) => typeof x === 'string');
  })();
  function adoptFavRegions() {
    let changed = false;
    for (const id of FAVS) { if (!FREG[id] && byId.has(id)) { FREG[id] = byId.get(id).p.region; changed = true; } }
    if (changed) persist();
  }
  const favRegion = (id) => FREG[id] || (SNAP[id] && SNAP[id].g) || null;
  let SNAP = readJson(SNAP_KEY, {});
  let storageOk = true;
  const isFav = (it) => FAVS.includes(it.p.link_id);
  const snapOf = (it) => ({ n: it.p.name, r: it.p.access_rating, g: it.p.region, t: Date.now(), k: JSON.stringify(it.p.keys || []) });
  function persist() {
    storageOk = store.set(FAV2_KEY, JSON.stringify(FAVS.map((id) => ({ id, region: FREG[id] || null })))) && store.set(FAV_KEY, JSON.stringify(FAVS)) && store.set(SNAP_KEY, JSON.stringify(SNAP));
  }
  function setFav(it, on) {
    const id = it.p.link_id;
    if (on && !FAVS.includes(id)) { FAVS.push(id); FREG[id] = it.p.region; SNAP[id] = snapOf(it); bumpChanges(); }
    if (!on && FAVS.includes(id)) { FAVS = FAVS.filter((x) => x !== id); delete SNAP[id]; delete FREG[id]; bumpChanges(); }
    persist();
    refreshPins();
  }
  function bumpChanges() { const l = readJson(LINK_KEY, null); if (l) { l.c = (l.c || 0) + 1; store.set(LINK_KEY, JSON.stringify(l)); } }
  // what changed since the place was saved: shown as "Needs a look"
  function lookReason(id) {
    const it = byId.get(id), s = SNAP[id];
    if (!it && favRegion(id) && !LOADED.has(favRegion(id))) return '';   // that city is not loaded yet: nothing is known to have changed
    if (!it) return s ? 'No longer in the data. Report if wrong.' : 'No longer in the data.';
    if (!s) return '';
    if (s.r !== it.p.access_rating) return 'Rating changed from ' + (WORD[RK[s.r]] || 'Not known') + ' to ' + WORD[rating(it)] + '.';
    if (s.k !== JSON.stringify(it.p.keys || [])) return 'Details changed since you saved it.';
    return '';
  }
  function restoreLink() {
    return location.href.split('#')[0] + '#saved=' + FAVS.map(encodeURIComponent).join(',');   // restore links carry ids only; the cities are looked up on the device
  }

  // ------------------------------------------------------------------ map
  const PHONE = window.matchMedia('(max-width: 899px)');
  const REDUCED = window.matchMedia('(prefers-reduced-motion: reduce)');
  const map = L.map('map', { zoomControl: false, keyboard: true, zoomAnimation: !REDUCED.matches, fadeAnimation: !REDUCED.matches });
  const firstRegion = Object.keys(DATA)[0];
  map.setView(CFG.view[firstRegion] ? CFG.view[firstRegion][0] : [39.5, -84.7], CFG.view[firstRegion] ? CFG.view[firstRegion][1] : 12);
  L.tileLayer('https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}', { maxZoom: 18, maxNativeZoom: 16 }).addTo(map);
  const cluster = L.markerClusterGroup({
    showCoverageOnHover: false, maxClusterRadius: 45, disableClusteringAtZoom: 15,
    iconCreateFunction: (c) => L.divIcon({ className: 'pinwrap', iconSize: [44, 44], html: '<div class="cluster">' + c.getChildCount() + '</div>' }),
  }).addTo(map);
  const trails = L.layerGroup().addTo(map);
  // All places in the city as grey dots (D-128): background context only, not part of the list or the ratings.
  const places = window.AtlasPlaces ? window.AtlasPlaces(map, CFG.tiles, { open: (d) => openDot(d) }) : null;
  if (places) {
    const btn = $('#places-toggle'), PK = 'atlas.allplaces';
    const apply = (v, say) => {
      places.set(v);
      if (btn) { btn.hidden = false; btn.setAttribute('aria-pressed', String(v)); btn.setAttribute('aria-label', v ? 'Hide all places' : 'Show all places'); btn.title = btn.getAttribute('aria-label'); btn.classList.toggle('on', v); }
      if (say) toast(v ? 'Showing all places as grey dots. Zoom in to see them.' : 'All places hidden.');
    };
    apply(store.get(PK) !== '0', false);
    if (btn) btn.onclick = () => { const v = !places.isOn(); store.set(PK, v ? '1' : '0'); apply(v, true); };
  }
  const paneRoute = map.createPane('route'); paneRoute.style.zIndex = 450;
  const paneYou = map.createPane('you'); paneYou.style.zIndex = 650;
  let selected = null, shownKey = '', youMarker = null, youRing = null, routeLayers = [];

  // Pin: a white disc with the kind of place inside and the rating as a small coloured badge with its symbol. The name shows beside it from zoom 16.
  const CAT = { restroom: 'toilet', park: 'map', trail: 'route', food_drink: 'utensils', lodging: 'bed', culture: 'building', building: 'building', service: 'building', event: 'building', adaptive_recreation: 'building' };
  const catIcon = (it) => CAT[it.p.layer] || 'pin';
  function pinIcon(it, sel) {
    const k = rating(it), fav = isFav(it);
    return L.divIcon({
      className: 'pinwrap', iconSize: [30, 30], iconAnchor: [15, 15],
      html: '<div class="pinc ' + k + (sel ? ' sel' : '') + '"><span class="pk">' + icon(catIcon(it)) + '</span><span class="pr">' + icon(k) + '</span></div><span class="pinlabel">' + esc(it.p.name) + '</span>' + (fav ? '<span class="pinfav" style="position:absolute;left:-6px;top:-6px;width:18px;height:18px;border-radius:50%;background:#fff;border:2px solid #11181D;display:grid;place-items:center;color:#B3167B">' + icon('save').replace('class="ic"', 'class="ic" style="width:11px;height:11px;fill:currentColor"') + '</span>' : ''),
    });
  }
  function makeMarker(it) {
    if (it.p.layer === 'trail') {
      const col = { yes: '#0072B2', partial: '#E69F00', no: '#B84A00', unknown: '#59646C' }[rating(it)];
      it.marker = L.geoJSON(it.f, { style: { color: col, weight: 5, opacity: 0.9 } });
      it.marker.on('click', () => openPlace(it));
    } else {
      it.marker = L.marker(it.pts[0], { icon: pinIcon(it, false), keyboard: false, title: it.p.name });
      it.marker.on('click', () => openPlace(it));
    }
  }
  map.on('zoomend', () => map.getContainer().classList.toggle('zlab', map.getZoom() >= 16));
  ITEMS.forEach(makeMarker);
  markersReady = true;
  adoptFavRegions();
  function syncMap(list) {
    const key = list.map((it) => it.i).join(',');
    if (key === shownKey) return;
    shownKey = key;
    const on = new Set(list);
    cluster.clearLayers();
    cluster.addLayers(ITEMS.filter((it) => it.p.layer !== 'trail' && on.has(it)).map((it) => it.marker));
    ITEMS.filter((it) => it.p.layer === 'trail').forEach((it) => (on.has(it) ? trails.addLayer(it.marker) : trails.removeLayer(it.marker)));
  }
  function refreshPins() { ITEMS.forEach((it) => { if (it.p.layer !== 'trail') it.marker.setIcon(pinIcon(it, it === selected)); }); }
  function select(it) {
    const prev = selected; selected = it;
    if (prev && prev.p.layer !== 'trail') prev.marker.setIcon(pinIcon(prev, false));
    if (it && it.p.layer !== 'trail') it.marker.setIcon(pinIcon(it, true));
  }
  function panelHeight() { return PHONE.matches ? ($('#panel').offsetHeight || 260) : 0; }
  function fit(list, maxZoom) {
    const pts = list.flatMap((it) => it.pts);
    if (!pts.length) return;
    const b = L.latLngBounds(pts);
    const opt = { paddingTopLeft: [30, PHONE.matches ? 150 : 40], paddingBottomRight: [30, panelHeight() + 20], maxZoom: maxZoom || 16, animate: !REDUCED.matches };
    if (pts.length === 1) map.setView(pts[0], Math.max(map.getZoom(), 16), { animate: !REDUCED.matches });
    else map.fitBounds(b, opt);
  }
  function centreOn(it) {
    if (it.p.layer === 'trail') return fit([it], 15);
    const z = Math.max(map.getZoom(), 16);
    const target = map.project(L.latLng(it.pts[0]), z).add([0, panelHeight() / 2 - 20]);
    map.setView(map.unproject(target, z), z, { animate: !REDUCED.matches });
  }
  function drawYou(pos, acc, heading) {
    if (youMarker) map.removeLayer(youMarker);
    youMarker = L.marker(pos, { pane: 'you', keyboard: false, interactive: false, icon: L.divIcon({ className: 'pinwrap', iconSize: [1, 1], html: '<div class="you">' + (heading != null ? '<div class="cone" style="transform:rotate(' + Math.round(heading) + 'deg)"></div>' : '') + '<div class="dot"></div></div>' }) }).addTo(map);
    if (youRing) map.removeLayer(youRing);
    if (acc) youRing = L.circle(pos, { radius: acc, color: '#B3167B', weight: 1.5, fillColor: '#B3167B', fillOpacity: 0.12, pane: 'you', interactive: false }).addTo(map);
  }
  $('#zin').onclick = () => map.zoomIn();
  // Show my location: one tap puts your dot on the map and centres it. It does not change the list; "Places near me" in the search does that.
  $('#locate').onclick = () => {
    if (!navigator.geolocation) return toast('This browser cannot share a location.');
    say('Finding your location.');
    navigator.geolocation.getCurrentPosition((p) => {
      const pos = [p.coords.latitude, p.coords.longitude];
      S.here = pos; drawYou(pos, p.coords.accuracy);
      map.setView(pos, Math.max(map.getZoom(), 16), { animate: !REDUCED.matches });
      say('Your location is on the map.');
      strAskNear(pos, p.coords.accuracy);
    }, () => toast('Location not shared. Allow location in the browser to use this.'), { enableHighAccuracy: true, timeout: 8000, maximumAge: 30000 });
  };
  $('#zout').onclick = () => map.zoomOut();
  // markers are mouse and touch only: keyboard and screen-reader users get the list, which has the same content
  new MutationObserver(() => document.querySelectorAll('#map .leaflet-marker-icon:not([data-q])').forEach((e) => { e.setAttribute('tabindex', '-1'); e.setAttribute('aria-hidden', 'true'); e.dataset.q = 1; })).observe($('#map'), { childList: true, subtree: true });

  // ------------------------------------------------------------------ state and panel
  const S = { region: null, regionFrom: null, kept: null, linkBanner: null, savedFilter: false, chooseWhy: '', useCity: null, prevView: 'start', view: 'start', q: '', type: null, shown: 10, here: null, near: false, az: false, edit: false, prev: [], it: null, more: false, step: 0, f: { r: [], need: [], open: false, near: false } };
  const panel = $('#panel'), body = $('#panel-body'), live = $('#live');
  const say = (t) => { live.textContent = ''; setTimeout(() => { live.textContent = t; }, 30); };
  // Desktop: close or reopen the places column. It reopens by itself when something new is shown in it.
  const mainEl = document.querySelector('.main'), lcBtn = $('#lc-toggle');
  function setLc(closed) {
    mainEl.classList.toggle('lc-closed', closed);
    lcBtn.setAttribute('aria-expanded', String(!closed));
    const label = closed ? 'Show places' : 'Hide places';
    lcBtn.setAttribute('aria-label', label); lcBtn.setAttribute('data-label', label);
    lcBtn.innerHTML = icon(closed ? 'right' : 'back');
    setTimeout(() => map.invalidateSize(), 50);
  }
  lcBtn.addEventListener('click', () => setLc(!mainEl.classList.contains('lc-closed')));
  // Phone: any panel view can be minimized to its heading (tap or drag the handle) and opened again the same way.
  function markKeep() {
    [...body.children].forEach((c) => c.classList.remove('keep'));
    const k = [...body.children].find((c) => c.querySelector('.phead, h2') || c.matches('h2, .phead'));
    if (k) k.classList.add('keep');
  }
  const canMini = () => !!$('.keep', body);
  function setMini(m) { panel.classList.toggle('mini', m && canMini()); }
  panel.addEventListener('click', (e) => {
    if (e.target.closest('.grab')) { if (typeof navGrab === 'function' && navGrab()) return; if (canMini() || panel.classList.contains('mini')) setMini(!panel.classList.contains('mini')); return; }
    if (panel.classList.contains('mini') && e.target.closest('.keep')) setMini(false);
  });
  (function () {
    const g = $('.grab', panel); if (!g) return; let y0 = null;
    g.addEventListener('touchstart', (e) => { y0 = e.touches[0].clientY; }, { passive: true });
    g.addEventListener('touchend', (e) => { if (y0 === null) return; const dy = e.changedTouches[0].clientY - y0; y0 = null; if (typeof navGrab === 'function' && navGrab(dy > 30 ? false : dy < -30 ? true : null)) return; if (dy > 30) setMini(true); else if (dy < -30) setMini(false); });
  })();
  function show(html, o) {
    o = o || {};
    { const r = S.view === 'route'; if (document.body.classList.contains('routing') !== r) { document.body.classList.toggle('routing', r); map.invalidateSize(); } }   // phone: a route hides the search and the bars (map.css)
    if (mainEl.classList.contains('lc-closed')) setLc(false);
    body.innerHTML = html;
    markKeep();
    const showBack = !(S.view === 'start' || S.view === 'results' && !S.prev.length);
    if (showBack) body.insertAdjacentHTML('afterbegin', '<div class="backrow only-desktop"><button type="button" class="btn btn-ghost" data-back>' + icon('back') + '<span>Back</span></button></div>');
    updateFilterBadge();
    setMini(false);
    panel.classList.toggle('tall', !!o.tall);
    panel.setAttribute('aria-label', o.label || 'Places');
    $('#appbar-title').textContent = o.title || 'Accessibility Map';
    $('#back').hidden = S.view === 'start' || S.view === 'results' && !S.prev.length;
    ui.setTab(S.view === 'saved' ? 'saved' : 'map');
    body.scrollTop = 0;
    const h = $('h2[tabindex="-1"]', body);
    if (h && o.focus !== false) h.focus({ preventScroll: true });
  }
  function go(view, o) {
    o = o || {};
    if (o.push !== false && S.view !== view) S.prev.push({ view: S.view, it: S.it, q: S.q, type: S.type });
    S.view = view;
    render();
  }
  function back() {
    if (S.view === 'route' && typeof navLeave === 'function') navLeave();
    const p = S.prev.pop();
    if (!p) { S.view = 'start'; S.q = ''; S.type = null; clearSel(); strSelect(null); render(); return; }
    S.view = p.view; S.it = p.it; S.q = p.q; S.type = p.type; $('#q').value = S.q;
    if (S.view !== 'card' && S.view !== 'details' && S.view !== 'route') clearSel();
    if (S.view !== 'street') strSelect(null);
    if ((S.view === 'card' || S.view === 'details') && S.it) select(S.it);
    render();
  }
  function clearSel() { select(null); if (typeof navLeave === 'function') navLeave(); }

  // ------------------------------------------------------------------ filter (the button next to Search)
  const NEEDS = [['entrance', 'Step-free entrance'], ['restroom', 'Accessible restroom'], ['parking', 'Accessible parking']];
  const RATE_LABEL = { yes: 'Accessible', partial: 'Partly', no: 'Not accessible', unknown: 'Not known' };
  const MILE = 1609;
  const fCount = () => S.f.r.length + S.f.need.length + (S.f.open ? 1 : 0) + (S.f.near ? 1 : 0) + (S.type ? 1 : 0);
  function passFilters(it) {
    const f = S.f;
    if (f.r.length && !f.r.includes(rating(it))) return false;
    if (f.need.some((n) => keyVal(it, n) !== 'yes')) return false;
    if (f.open && openNow(it.p.details && it.p.details.hours, new Date()) !== true) return false;
    if (f.near) { const c = S.here || (() => { const m = map.getCenter(); return [m.lat, m.lng]; })(); if (Math.min(...it.pts.map((p) => metres(c, p))) > MILE) return false; }
    return true;
  }
  function clearFilter(key) {
    if (key === 'all') { S.f = { r: [], need: [], open: false, near: false }; S.type = null; return; }
    const [k, v] = key.split(':');
    if (k === 'r') S.f.r = S.f.r.filter((x) => x !== v);
    else if (k === 'n') S.f.need = S.f.need.filter((x) => x !== v);
    else if (k === 'open') S.f.open = false;
    else if (k === 'near') S.f.near = false;
  }
  function updateFilterBadge() {
    const b = $('#filter'), n = fCount();
    if (!b) return;
    let tag = b.querySelector('.fbadge');
    if (n && !tag) { tag = document.createElement('span'); tag.className = 'fbadge'; tag.setAttribute('aria-hidden', 'true'); b.appendChild(tag); }
    if (tag) { tag.textContent = n; tag.hidden = !n; }
    b.setAttribute('aria-label', n ? 'Filter, ' + n + ' on' : 'Filter by type');
  }
  const fChip = (key, ic, label, on) => '<button type="button" class="chip" data-f="' + key + '" aria-pressed="' + on + '">' + icon(ic || 'check', ic ? '' : 'tick') + '<span>' + label + '</span></button>';
  function filterHtml() {
    return '<div class="filterform" style="display:grid;gap:var(--s3)">'
      + '<fieldset class="group"><legend>How accessible</legend><div class="chip-row wrap">' + ['yes', 'partial', 'no', 'unknown'].map((k) => fChip('r:' + k, k, RATE_LABEL[k], S.f.r.includes(k))).join('') + '</div></fieldset>'
      + '<fieldset class="group"><legend>Kind of place</legend><div class="chip-row wrap">' + TYPES.filter((t) => t.id !== 'open').map((t) => fChip('t:' + t.id, t.icon, t.label, S.type === t.id)).join('') + '</div></fieldset>'
      + '<fieldset class="group"><legend>Must have</legend><div class="chip-row wrap">' + NEEDS.map(([k, l]) => fChip('n:' + k, 'check', l, S.f.need.includes(k))).join('') + '</div></fieldset>'
      + '<div class="chip-row wrap">' + fChip('open', 'clock', 'Open now', S.f.open) + fChip('near', 'near', 'Within 1 mile', S.f.near) + '</div>'
      + '<p class="muted small">Within 1 mile counts from you, or from the middle of the map.</p>'
      + '<div class="rowbtns" style="display:grid;grid-template-columns:auto 1fr"><button type="button" class="btn btn-ghost" data-f-reset>Reset</button><button type="button" class="btn btn-primary" data-f-show></button></div></div>';
  }
  function openFilter() {
    const node = document.createElement('div');
    const paint = () => { node.innerHTML = filterHtml(); const n = results().length; node.querySelector('[data-f-show]').textContent = n === 0 ? 'No places match' : 'Show ' + n + ' place' + (n === 1 ? '' : 's'); updateFilterBadge(); };
    paint();
    const sh = ui.sheet.open({ title: 'Filters', node });
    sh.el.classList.add('filtersheet');   // D-107: a panel under the search box on desktop, a capped sheet on phones
    node.addEventListener('click', (e) => {
      const b = e.target.closest('[data-f],[data-f-reset],[data-f-show]');
      if (!b) return;
      if ('fShow' in b.dataset) { sh.close(); S.az = false; S.near = false; S.shown = 10; clearSel(); go('results', { push: S.view !== 'results' }); fit(results()); return; }
      if ('fReset' in b.dataset) { clearFilter('all'); paint(); return; }
      const key = b.dataset.f, [k, v] = key.split(':');
      const flip = (arr) => (arr.includes(v) ? arr.filter((x) => x !== v) : arr.concat(v));
      if (k === 'r') S.f.r = flip(S.f.r);
      else if (k === 'n') S.f.need = flip(S.f.need);
      else if (k === 't') S.type = S.type === v ? null : v;
      else if (k === 'open') S.f.open = !S.f.open;
      else if (k === 'near') S.f.near = !S.f.near;
      paint();
      const again = node.querySelector('[data-f="' + key + '"]'); if (again) again.focus();
    });
  }

  // ------------------------------------------------------------------ search and results
  function results() {
    const t = S.q.trim().toLowerCase();
    let list = ITEMS.filter((it) => !it.p.dot && it.p.region === S.region && (!S.type || TYPES.find((x) => x.id === S.type).test(it)) && (!t || t.split(/\s+/).every((w) => it.text.includes(w))));
    list = list.filter(passFilters);
    if (S.here) list.forEach((it) => { it.dist = Math.min(...it.pts.map((p) => metres(S.here, p))); });
    const nameCmp = (a, b) => a.p.name.localeCompare(b.p.name, undefined, { sensitivity: 'base', numeric: true });
    if (S.az) list.sort(nameCmp);
    else list.sort((a, b) => RANK[rating(a)] - RANK[rating(b)] || (S.here ? a.dist - b.dist : 0) || nameCmp(a, b));
    if (S.near && S.here) list.sort((a, b) => a.dist - b.dist);
    return list;
  }
  const rowSub = (it) => layerLabel(it) + (it.dist != null ? ' · ' + fmtDist(it.dist) + (S.near ? '' : ' straight line') : '');
  function viewStart() {
    syncMap([]);
    show('<h2 class="vh" id="h-start" tabindex="-1">Start</h2>' + linkBannerHtml() + limitedNotice()
      + streetsRowHtml()
      + '<div class="pick-row"><p class="lead">Search, or pick a type.</p><button type="button" class="btn btn-ghost" data-az>Browse A to Z</button></div>'
      + '<div class="tile-grid three" role="group" aria-label="Place types">' + TYPES.map((t) => '<button type="button" class="tile sm" data-type="' + t.id + '">' + icon(t.icon) + '<span>' + t.label + '</span></button>').join('') + '</div>', { label: 'Start', focus: false });
  }
  function activeFilters() {
    const on = [].concat(S.f.r.map((v) => ['r:' + v, RATE_LABEL[v]]), S.f.need.map((v) => ['n:' + v, NEEDS.find((n) => n[0] === v)[1]]), S.f.open ? [['open', 'Open now']] : [], S.f.near ? [['near', 'Within 1 mile']] : []);
    if (!on.length) return '';
    return '<div class="chip-row wrap" role="group" aria-label="Filters on">' + on.map(([k, l]) => '<button type="button" class="chip on" data-unf="' + k + '" aria-label="Remove filter: ' + esc(l) + '">' + esc(l) + icon('close') + '</button>').join('') + '<button type="button" class="chip" data-unf="all">Reset all</button></div>';
  }
  function viewResults() {
    const list = results();
    syncMap(list);
    if (!list.length) {
      show('<h2 class="vh" id="h-res" tabindex="-1">No places</h2>' + ui_state('No places match', S.q ? 'Nothing matches “' + esc(S.q) + '”. Try fewer words, or pick a type.' : 'Nothing in this type yet. Try another type.', 'search')
        + (fCount() ? '<button type="button" class="btn btn-primary block" data-unf="all">' + icon('close') + '<span>Reset filters</span></button>' : '') + '<button type="button" class="btn btn-secondary block" data-clear>' + icon('close') + '<span>Clear search</span></button>', { label: 'Results', focus: false });
      say('No places match.');
      return;
    }
    const shown = list.slice(0, S.shown);
    show('<div class="head-row"><h2 id="h-res" tabindex="-1">' + list.length + ' place' + (list.length === 1 ? '' : 's') + '</h2><button type="button" class="btn btn-ghost" data-go="legend">' + icon('list') + '<span>Legend</span></button></div>'
      + (S.kept ? '<div class="banner info" role="status">' + icon('check') + '<span>Showing ' + esc(cityName(S.region)) + '. Your search stays. Results are for ' + esc(cityName(S.region)) + ' now.</span><button type="button" class="btn btn-secondary" data-search-other="' + S.kept.from + '">Search ' + esc(cityName(S.kept.from)) + ' instead</button></div>' : '')
      + activeFilters()
      + '<p class="muted small">' + (S.az ? 'A to Z.' : S.near ? 'Nearest first.' : 'Best known first' + (S.here ? ', then nearest.' : '.')) + '</p>'
      + '<div class="chip-row" role="group" aria-label="Place types">' + TYPES.map((t) => ui_chip(t, S.type === t.id)).join('') + '</div>'
      + '<ul class="plain" id="rows">' + shown.map((it) => '<li><button type="button" class="listrow' + (it === selected ? ' sel' : '') + '" data-open="' + it.i + '"><span class="nm">' + esc(it.p.name) + '</span>' + badge(rating(it)) + '<span class="sub">' + esc(rowSub(it)) + '</span></button></li>').join('') + '</ul>'
      + (list.length > shown.length ? '<button type="button" class="btn btn-secondary block" data-more>Show ' + Math.min(10, list.length - shown.length) + ' more</button>' : ''), { label: 'Results', focus: false, tall: true });
    say(list.length + ' place' + (list.length === 1 ? '' : 's') + (S.q ? ' matching ' + S.q : '') + '.');
  }
  const ui_chip = (t, on) => '<button type="button" class="chip" data-type="' + t.id + '" aria-pressed="' + on + '">' + icon('check', 'tick') + '<span>' + t.label + '</span></button>';
  const ui_state = (title, text, ic) => '<div class="state"><span class="big">' + icon(ic) + '</span><p class="lead">' + title + '</p><p class="muted">' + text + '</p></div>';

  // ------------------------------------------------------------------ place card and details
  function sourceLine(it) {
    if (window.AtlasSources) return window.AtlasSources.line(it);   // sources.js: "3 sources, newest Nov 2026"
    const hosts = [...new Set((it.p.facts || []).map((f) => host(f.source)).filter(Boolean))];
    const when = fmtMonth(it.p.newest_source);
    return hosts.length || when ? (hosts[0] || 'Sources') + ', ' + (when || 'no date given') : 'No source yet';
  }
  const confLine = (it) => { const s = new Set((it.p.facts || []).map((f) => f.source).filter(Boolean)); return s.size ? 'Confirmed by ' + s.size + ' source' + (s.size > 1 ? 's' : '') + '.' : ''; };
  const KEYWORD = { yes: 'Yes', partly: 'Partly', no: 'No', 'not known': 'Not known' };
  function stat(it, label, icn, re) {
    const f = factsFor(it, re)[0], k = keyVal(it, label.toLowerCase());
    let v = k ? KEYWORD[k] : 'Not known';
    if (label === 'Entrance' && k === 'yes') v = 'Step-free';
    if (f && f.detail && label === 'Parking' && k === 'yes') { const m = /(\d+)\s+(?:accessible|reserved|designated)/i.exec(f.detail); if (m) v = m[1] + ' reserved'; }
    return '<div class="stat">' + icon(icn) + '<span class="k">' + label + '</span><span class="v">' + esc(v) + '</span></div>';
  }
  // Route here works for every place in a city that has a walking graph (Oxford): the graph finds the route from where you are or the middle of the map.
  const routeOn = (it) => CFG.routing.regions.includes(it.p.region);
  const gmapsHref = (it) => 'https://www.google.com/maps/dir/?api=1&destination=' + it.pts[0][0] + ',' + it.pts[0][1] + '&travelmode=walking';
  // short label on a small button; the full words stay as the accessible name
  const gmapsBtn = (it, kind, wide) => '<a class="btn btn-' + (kind || 'secondary') + (wide ? ' block' : '') + '" target="_blank" rel="noopener" href="' + gmapsHref(it) + '" aria-label="Directions in Google Maps (opens in a new tab)">' + icon('route') + '<span>' + (wide ? 'Directions in Google Maps' : 'Google Maps') + '</span></a>';
  const saveBtn = (it) => it.p.dot ? '' : '<button type="button" class="btn btn-secondary" data-save="' + it.i + '" aria-pressed="' + isFav(it) + '">' + icon('save').replace('class="ic"', 'class="ic" ' + (isFav(it) ? 'style="fill:currentColor"' : '')) + '<span>' + (isFav(it) ? 'Saved' : 'Save') + '</span></button>';
  // Rate or report from the card: a star or a problem chip opens the one-screen form with the place and your choice already set.
  const PROBS = [['blocked', 'Blocked', 'alert'], ['lift', 'Broken lift', 'door'], ['wrong', 'Wrong info', 'info'], ['other', 'Other', 'plus']];
  const rateBlock = (it) => window.AtlasReport ? '<div class="rateblock" style="display:grid;gap:0">'
    + '<div class="rate-line"><p class="lbl" id="rt-' + it.i + '">How was it?</p>'
    + '<div class="stars" role="group" aria-labelledby="rt-' + it.i + '">' + [1, 2, 3, 4, 5].map((n) => '<button type="button" class="star" data-rate="' + n + '" data-for="' + it.i + '" aria-label="' + n + (n === 1 ? ' star' : ' stars') + '">' + icon('star') + '</button>').join('') + '</div></div>'
    + '<div class="rate-line wrong-line"><p class="lbl">Something wrong?</p><button type="button" class="linkbtn" data-report="' + it.i + '">Report' + icon('right') + '</button></div></div>' : '';
  // A place from the city-wide list (grey dots, search) becomes a real place the first time it is opened: the same card, rating form,
  // report form and route as any other. Its id is "ov-" and the first 12 characters of the Overture id; no access facts yet.
  const dotNote = (it) => !it.p.dot ? '' : it.p.linked ? '<div class="banner info" role="note">' + icon('info') + '<span><b>Matched automatically</b><br>The place list is Overture Maps. The access tag is from OpenStreetMap and was matched by name and location, so it can be wrong. Rate it or report a problem if it is.</span></div>' : it.p.web ? '' : '<div class="banner info" role="note">' + icon('info') + '<span><b>No accessibility information yet</b><br>This place is from Overture Maps, a list of businesses and public places. Be the first to rate it or report a problem.</span></div>';
  // Reported problems of the place (reports.js, D-136): an empty slot that fills when the database answers; nothing when there are none.
  // The page asks for the reports of the whole city once, so opening a place still tells nobody which place it was.
  const repSlot = () => window.AtlasPlaceReports ? '<div class="repslot" data-reps hidden></div>' : '';
  const repFill = (it, max) => { if (window.AtlasPlaceReports) window.AtlasPlaceReports.mount($('[data-reps]', body), it.p.link_id, { region: it.p.region, i: it.i, max }); };
  // Facts the crawler read on the place's own website (links file, key f; atlas.web_facts, D-152): added once, when the place opens.
  function addWeb(p, fs) {
    if (!fs || p.web) return;
    p.web = true; p.facts = (p.facts || []).concat(fs); p.keys = (p.keys || []).slice();
    fs.forEach((f) => {
      const label = /entrance|door/i.test(f.attribute) ? 'Entrance' : /restroom/i.test(f.attribute) ? 'Restroom' : /parking/i.test(f.attribute) ? 'Parking' : null, v = { yes: 'yes', limited: 'partly', no: 'no' }[f.value];
      if (!label || !v) return;
      const k = p.keys.find((x) => x[0] === label);
      if (!k) p.keys.push([label, v]); else if (k[1] === 'not known') k[1] = v;
    });
    if (f0(p) && (!p.newest_source || f0(p) > p.newest_source)) p.newest_source = f0(p);
  }
  const f0 = (p) => (p.facts || []).map((f) => (f.date || '').slice(0, 7)).sort().pop() || '';
  function openDot(d) {
    const lk = places.linkOf(d.id);
    if (lk && lk.a && byId.get(lk.a)) { openPlace(byId.get(lk.a)); return; }   // the same place is already in the atlas: open that one
    const id = 'ov-' + d.id;
    let it = byId.get(id);
    if (!it) {
      const region = S.region || (window.atlasRegion && window.atlasRegion()) || Object.keys(DATA)[0];
      const p = { link_id: id, name: d.n, layer: 'service', access_rating: 'unknown', summary: [places.human(d.c), d.a].filter(Boolean).join(' \u00b7 '), dot: true, region };
      if (lk && lk.w) {   // an OpenStreetMap wheelchair tag matched to this place by name and location
        p.access_rating = { partial: 'partial', no: 'not_accessible' }[lk.k] || 'unknown';
        p.keys = [['Entrance', { yes: 'yes', designated: 'yes', limited: 'partly', no: 'no' }[lk.w] || 'not known']];
        p.facts = [{ attribute: 'wheelchair', value: lk.w, detail: 'OpenStreetMap place "' + lk.n + '", matched to this place by name and location (' + (lk.m === 'h' ? 'close match' : 'likely match') + ')', quote: '', source: lk.u, date: '' }];
        p.linked = true;
      }
      if (lk && lk.f) { addWeb(p, lk.f); if (p.access_rating === 'unknown') p.access_rating = { partial: 'partial', no: 'not_accessible' }[lk.k] || 'unknown'; }
      addItems(region, { features: [{ type: 'Feature', geometry: { type: 'Point', coordinates: [d.lng, d.lat] }, properties: p }] });
      it = byId.get(id);
    }
    cluster.addLayer(it.marker);
    openPlace(it);
  }
  function viewCard(it) {
    const k = rating(it);
    show(linkBannerHtml() + placeNotice(it) + dotNote(it) + '<div class="place">'
      + '<div class="phead" style="display:flex;gap:12px;align-items:center"><span class="ratetile ' + k + '">' + icon(k) + '</span><div style="display:grid;gap:6px;min-width:0"><h2 class="name" tabindex="-1" id="h-card">' + esc(it.p.name) + '</h2>' + badge(k) + '</div></div>'
      + '<div class="stat3">' + stat(it, 'Entrance', 'door', /entrance|door/i) + stat(it, 'Restroom', 'toilet', /restroom|toilet/i) + stat(it, 'Parking', 'parking', /parking/i) + '</div>'
      + '<p class="conf">' + icon('clock') + '<span>' + esc(sourceLine(it)) + '</span></p>'
      + repSlot()
      + (routeOn(it) ? '<div class="rowbtns" style="display:grid;grid-template-columns:1fr 1fr"><button type="button" class="btn btn-primary" data-route="' + it.i + '">' + icon('route') + '<span>Route here</span></button>' + gmapsBtn(it) + '</div>' : gmapsBtn(it, 'primary', true))
      + rateBlock(it)
      + '<div class="rowbtns" style="display:grid;grid-template-columns:1fr 1fr auto">' + saveBtn(it) + '<button type="button" class="btn btn-secondary" data-details="' + it.i + '">' + icon('info') + '<span>More details</span></button><button type="button" class="btn btn-secondary btn-icon" data-copy="' + it.i + '" aria-label="Copy link to ' + esc(it.p.name) + '">' + icon('share') + '</button></div></div>', { label: it.p.name });
    repFill(it, 1);
  }
  function dfact(it, label, icn, re) {
    const f = factsFor(it, re)[0], k = keyVal(it, label.toLowerCase());
    if (!f && (!k || k === 'not known')) {
      return '<div class="dfact">' + icon(icn) + '<div><div class="k">' + label + '</div><div class="v">Not known</div></div><span></span><div class="nx">Call to ask, or report what you saw.</div></div>';
    }
    const word = f ? (f.detail || f.value) : KEYWORD[k];
    return '<div class="dfact">' + icon(icn) + '<div><div class="k">' + label + '</div><div class="v">' + esc(String(word).slice(0, 120)) + '</div></div><span></span>'
      + (f && f.quote ? '<div class="q">“' + esc(f.quote.slice(0, 200)) + '” ' + esc((f.source ? host(f.source) : '') + (f.date ? ', ' + fmtMonth(f.date) : '')) + '</div>' : '') + '</div>';
  }
  function moreHtml(it) {
    const p = it.p, g = p.getting_there || {}, d = p.details || {};
    let h = '';
    const other = (p.facts || []).filter((f) => window.AtlasSources ? !window.AtlasSources.shown(f) : !/entrance|door|restroom|toilet|parking/i.test(f.attribute));
    if (other.length) h += '<h3 class="sec">Other facts</h3>' + other.map((f) => '<div class="dfact">' + icon('info') + '<div><div class="k">' + esc(f.attribute) + '</div><div class="v">' + esc(f.detail || f.value) + '</div></div><span></span>' + (f.source ? '<div class="q"><a href="' + esc(f.source) + '" target="_blank" rel="noopener">' + esc(host(f.source)) + '<span class="vh"> (opens in a new tab)</span></a>' + (f.date ? ', ' + esc(fmtMonth(f.date)) : '') + '</div>' : '') + '</div>').join('');
    const r = g.route;
    if (r && r.directions) h += '<h3 class="sec">Route steps from ' + esc(r.from) + '</h3><p class="muted small">About ' + r.length_feet.toLocaleString() + ' feet. ' + esc(r.compared_with_shortest || '') + '</p><ol class="routelist">' + r.directions.map((s) => '<li>' + esc(s) + '</li>').join('') + '</ol><p class="muted small">Suggested from map data, not checked on site.</p>';
    const ns = nearStop(it);   // the nearest stop marked for wheelchair boarding (the route panel can start there)
    if (g.arrival || g.bus_stop || ns) h += '<h3 class="sec">Getting there</h3><ul class="plain">' + (g.arrival ? '<li>' + esc(g.arrival) + '</li>' : '') + (g.bus_stop ? '<li>Nearest bus stop: ' + esc(g.bus_stop.name) + ', about ' + Math.round(g.bus_stop.metres * 3.28084 / 50) * 50 + ' ft</li>' : '') + (ns ? '<li>Nearest stop with wheelchair boarding: ' + esc(ns.name) + ', about ' + stopFeet(ns) + '</li>' : '') + '</ul>';
    const rows = [];
    if (d.address) rows.push('<li>Address: ' + esc(d.address) + '</li>');
    if (d.phone) rows.push('<li>Phone: <a href="tel:' + esc(String(d.phone).replace(/[^+\d]/g, '')) + '">' + esc(d.phone) + '</a></li>');
    if (d.website) rows.push('<li><a href="' + esc(d.website) + '" target="_blank" rel="noopener">Website<span class="vh"> (opens in a new tab)</span></a></li>');
    if (d.hours) rows.push('<li>Hours: ' + esc(d.hours) + '</li>');
    if (rows.length) h += '<h3 class="sec">Address, phone and hours</h3><ul class="plain">' + rows.join('') + '</ul><p class="muted small">Check before you go.</p>';
    if (p.notice) h += '<div class="banner" role="note">' + icon('alert') + '<span>Notice: ' + esc(p.notice) + '</span></div>';
    h += '<div class="rowbtns"><button type="button" class="btn btn-secondary" data-copy="' + it.i + '">' + icon('share') + '<span>Copy link</span></button></div>';
    return h;
  }
  function viewDetails(it) {
    const k = rating(it);
    show(linkBannerHtml() + placeNotice(it) + '<div style="display:flex;gap:12px;align-items:center"><span class="ratetile ' + k + '">' + icon(k) + '</span><div style="display:grid;gap:6px;min-width:0"><h2 class="name" tabindex="-1" id="h-det">' + esc(it.p.name) + '</h2>' + badge(k) + '</div></div>'
      + (!window.AtlasSources && confLine(it) ? '<p class="conf">' + icon('check') + '<span>' + esc(confLine(it)) + '</span></p>' : '')
      + '<p class="conf">' + icon('clock') + '<span>' + esc(sourceLine(it)) + '</span></p>'
      + '<div class="rowbtns" style="display:grid;grid-template-columns:' + (routeOn(it) ? '1fr 1fr auto' : '1fr auto') + '">' + (routeOn(it) ? '<button type="button" class="btn btn-primary" data-route="' + it.i + '">' + icon('route') + '<span>Route here</span></button>' + gmapsBtn(it) : gmapsBtn(it, 'primary')) + saveBtn(it) + '</div>'
      + (window.AtlasSources ? window.AtlasSources.details(it)   // sources.js (D-151): answer rows, then one box per source
        : '<h3 class="sec">Access facts</h3>' + dfact(it, 'Entrance', 'door', /entrance|door/i) + dfact(it, 'Restroom', 'toilet', /restroom|toilet/i) + dfact(it, 'Parking', 'parking', /parking/i))
      + '<button type="button" class="btn btn-secondary block" data-more-details aria-expanded="' + S.more + '" aria-controls="more-det">' + icon(S.more ? 'down' : 'plus') + '<span>' + (S.more ? 'Fewer details' : 'More details') + '</span></button>'
      + '<div id="more-det" class="stack3"' + (S.more ? '' : ' hidden') + '>' + (S.more ? moreHtml(it) : '') + '</div>'
      + repSlot()
      + '<button type="button" class="btn btn-ghost" data-report="' + it.i + '" style="justify-self:start">' + icon('report') + '<span>Report a problem here</span></button>', { label: it.p.name + ' details', tall: true, title: 'Place details' });
    repFill(it, 0);
  }
  function openPlace(it, o) {
    o = o || {};
    S.it = it; S.more = false;
    if (places && !it.p.dot) addWeb(it.p, (places.linkOf('@' + it.p.link_id) || {}).f);
    select(it);
    if (o.centre !== false) centreOn(it);
    go(o.details ? 'details' : 'card');
  }

/*__VOICE__*/
/*__STREETS__*/
/*__NAV__*/
/*__REGION__*/
  // ------------------------------------------------------------------ legend
  // A small pop-up over the map (the old compact legend): four ratings, kinds of place, groups. Opens from the Legend button.
  let legendEl = null;
  function closeLegend() {
    if (!legendEl) return;
    legendEl.remove(); legendEl = null;
    const b = $('#legend-open'); if (b) { b.setAttribute('aria-expanded', 'false'); b.focus({ preventScroll: true }); }
  }
  function openLegend() {
    if (legendEl) { closeLegend(); return; }
    const SYM = { yes: '\u2713', partial: '~', no: '\u2715', unknown: '?' };
    const SHORT = { yes: 'Step-free entry, accessible restroom', partial: 'Some features stated', no: 'A source says so', unknown: 'No source yet' };
    legendEl = document.createElement('div');
    legendEl.className = 'legend-pop'; legendEl.setAttribute('role', 'dialog'); legendEl.setAttribute('aria-labelledby', 'legend-h'); legendEl.tabIndex = -1;
    legendEl.innerHTML = '<div class="legend-head"><h2 id="legend-h">Legend</h2><button type="button" class="btn btn-icon btn-ghost" id="legend-x" aria-label="Close legend">' + icon('close') + '</button></div>'
      + '<ul class="legend-list">' + ['yes', 'partial', 'no', 'unknown'].map((k) => '<li><span class="ld ' + k + '" aria-hidden="true">' + SYM[k] + '</span><b>' + WORD[k] + '</b><span class="muted small">' + SHORT[k] + '</span></li>').join('') + '</ul>'
      + (SR.rows.length ? '<h3 class="legend-sub" id="legend-str-h">Street problems</h3><ul class="legend-list legend-str" aria-labelledby="legend-str-h">' + ['blocked', 'hard', 'annoying'].map((k) => '<li>' + strSign(k) + '<b>' + strSev(k) + '</b></li>').join('') + '</ul>' : '')
      + '<button type="button" class="legend-toggle" id="legend-more-btn" aria-expanded="false" aria-controls="legend-more">More</button>'
      + '<div class="legend-more" id="legend-more"><div class="legend-more-in">'
      + '<ul class="legend-kinds" aria-label="Kinds of place">' + [['building', 'Building'], ['toilet', 'Restroom'], ['utensils', 'Food'], ['bed', 'Lodging'], ['map', 'Park'], ['route', 'Trail']].map(([ic, l]) => '<li>' + icon(ic) + '<span>' + l + '</span></li>').join('') + '</ul>'
      + '<p class="legend-group"><span class="legend-c" aria-hidden="true">5</span><span>Group of places. Zoom in to separate.</span></p>'
      + '<p class="legend-src">Map: USGS. Data: OpenStreetMap, Overture Maps, venue and agency websites. Updated ' + esc(asOf) + '.</p></div></div>';
    $('.mapwrap').appendChild(legendEl);
    const b = $('#legend-open'); if (b) b.setAttribute('aria-expanded', 'true');
    $('#legend-x', legendEl).onclick = closeLegend;
    const mb = $('#legend-more-btn', legendEl);
    mb.onclick = () => { const o = legendEl.classList.toggle('more-open'); mb.setAttribute('aria-expanded', String(o)); mb.textContent = o ? 'Less' : 'More'; };
    legendEl.focus({ preventScroll: true });
  }
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && legendEl) { e.preventDefault(); closeLegend(); } });
  document.addEventListener('click', (e) => { if (legendEl && !e.target.closest('.legend-pop, #legend-open, [data-go=legend]')) closeLegend(); });

  // ------------------------------------------------------------------ saved places
  const cityTag = (id) => { const r = favRegion(id); return r ? '<span class="citytag">' + esc(cityName(r)) + '</span>' : ''; };
  function favRow(id) {
    const it = byId.get(id), reason = lookReason(id), s = SNAP[id];
    const name = it ? it.p.name : (s && s.n) || 'A saved place';
    const k = it ? rating(it) : s ? (RK[s.r] || 'unknown') : null;
    const sub = (k ? badge(k) : '') + (it ? '<span>' + esc(layerLabel(it) + (S.here ? ' · ' + fmtDist(Math.min(...it.pts.map((p) => metres(S.here, p)))) : '')) + '</span>' : '');
    const other = !it && favRegion(id) && !LOADED.has(favRegion(id));
    const openBtn = it ? '<button type="button" class="btn btn-icon btn-ghost" data-open="' + it.i + '" aria-label="Open ' + esc(name) + '">' + icon('right') + '</button>'
      : other ? '<button type="button" class="btn btn-icon btn-ghost" data-open-saved="' + esc(id) + '" aria-label="Open ' + esc(name) + ' in ' + esc(cityName(favRegion(id))) + '">' + icon('right') + '</button>' : '<span></span>';
    return '<li class="favrow' + (reason ? ' look' : '') + '"><span class="nm">' + esc(name) + cityTag(id) + '</span>'
      + (S.edit ? '<button type="button" class="btn btn-icon btn-ghost" data-unsave="' + esc(id) + '" aria-label="Remove ' + esc(name) + '">' + icon('trash') + '</button>' : openBtn)
      + (reason ? '<span class="sub" style="flex-wrap:nowrap;align-items:flex-start">' + icon('alert') + '<span>' + esc(reason) + '</span></span>' : '<span class="sub">' + sub + '</span>') + '</li>';
  }
  const isSafari = /^((?!chrome|android|crios|fxios).)*safari/i.test(navigator.userAgent);
  function viewSaved() {
    const cities = [...new Set(FAVS.map(favRegion).filter(Boolean))];
    const shownIds = S.savedFilter && S.region ? FAVS.filter((id) => favRegion(id) === S.region || !favRegion(id)) : FAVS, hiddenN = FAVS.length - shownIds.length;
    const look = shownIds.filter(lookReason), rest = shownIds.filter((id) => !look.includes(id));
    const link = readJson(LINK_KEY, null);
    let h = '<h2 class="vh" id="h-saved" tabindex="-1">Saved places</h2>';
    if (!storageOk) h += '<div class="banner" role="status">' + icon('alert') + '<span>This browser would not keep your saved places.</span></div>';
    else if (isSafari && FAVS.length) h += '<div class="banner" role="status">' + icon('alert') + '<span>Safari may clear saved places after 7 days away.</span></div>';
    if (!FAVS.length) {
      h += ui_state('No saved places yet', 'Tap Save on a place to keep it here, on this device only.', 'save');
    } else {
      h += '<p class="muted" role="status">' + (S.savedFilter && S.region ? shownIds.length + ' saved in ' + esc(cityName(S.region)) : FAVS.length + ' saved place' + (FAVS.length > 1 ? 's' : '') + (cities.length > 1 ? ' in ' + cities.length + ' cities' : '')) + '</p>';
      if (S.region && (cities.length > 1 || S.savedFilter)) h += '<div class="chip-row" role="group" aria-label="City filter"><button type="button" class="chip" data-saved-filter aria-pressed="' + S.savedFilter + '">' + icon('check', 'tick') + '<span>Show only ' + esc(cityName(S.region)) + '</span></button></div>';
      if (look.length) h += '<h3 class="groupt">' + icon('alert') + 'Needs a look · ' + look.length + '</h3><ul class="plain">' + look.map(favRow).join('') + '</ul>';
      h += '<h3 class="groupt">All places · ' + rest.length + '</h3><ul class="plain' + (FAVS.length > 12 ? ' compact' : '') + '">' + rest.map(favRow).join('') + '</ul>'
        + '<div class="rowbtns" style="display:grid;grid-template-columns:1fr 1fr"><button type="button" class="btn btn-secondary" data-edit aria-pressed="' + S.edit + '">' + icon(S.edit ? 'check' : 'list') + '<span>' + (S.edit ? 'Done' : 'Edit list') + '</span></button><button type="button" class="btn btn-secondary" data-sketch>' + icon('map') + '<span>Sketch map</span></button></div>'
        + (hiddenN ? '<p class="note">' + icon('info') + '<span>' + hiddenN + ' saved in another city ' + (hiddenN > 1 ? 'are' : 'is') + ' hidden.</span></p>' : '') + (cities.length > 1 || hiddenN ? '<p class="note">' + icon('info') + '<span>Open a place in another city and the map switches to that city.</span></p>' : '');
    }
    show(h, { label: 'Saved places', title: 'Saved places', tall: true });
    $('#back').hidden = false;
  }
  function ago(t) { const d = Math.floor((Date.now() - t) / 864e5); return d <= 0 ? 'today' : d === 1 ? 'yesterday' : d + ' days ago'; }
  function viewRestore(ids) {
    const have = new Set(FAVS), fresh = ids.filter((x) => !have.has(x)), known = ids.filter((x) => byId.has(x));
    S.restore = { ids: known, mode: 'add' };
    show('<h2 id="h-restore" tabindex="-1">Restore saved places?</h2><p class="muted">Your list has ' + FAVS.length + '. The link has ' + ids.length + ': ' + fresh.length + ' new' + (known.length < ids.length ? ', ' + (ids.length - known.length) + ' no longer in the data' : '') + '.</p>'
      + '<div role="radiogroup" aria-label="How to restore" class="stack"><button type="button" class="choice" role="radio" data-value="add" aria-checked="true" tabindex="0"><span>Add to my list</span><span class="mark">' + icon('check') + '</span></button><button type="button" class="choice" role="radio" data-value="replace" aria-checked="false" tabindex="-1"><span>Replace my list</span><span class="mark">' + icon('check') + '</span></button></div>'
      + '<div class="rowbtns" style="display:grid;grid-template-columns:1fr 1fr"><button type="button" class="btn btn-secondary" data-restore-cancel>' + icon('close') + '<span>Cancel</span></button><button type="button" class="btn btn-primary" data-restore-do>' + icon('check') + '<span>Restore</span></button></div>', { label: 'Restore saved places', title: 'Restore' });
  }
  function parseRestore(text) {
    const m = /#saved=([^#\s]*)/.exec(text) || (/^[\w%.,~-]+$/.test(text.trim()) ? [0, text.trim()] : null);
    return m ? m[1].split(',').map((x) => { try { return decodeURIComponent(x); } catch (e) { return ''; } }).filter(Boolean) : null;
  }

  // ------------------------------------------------------------------ suggestions (combobox)
  const q = $('#q'), sug = $('#sug');
  let sugIdx = -1, sugRows = [];
  // "Places near me" is the first suggestion: when the field is empty (it opens on focus) and when the words typed fit it
  const NEAR_ROW = { kind: 'near', label: 'Places near me', sub: 'Nearest first, from your location', icon: 'near' };
  const nearFits = (t) => !t || ['places near me', 'near me', 'nearby', 'me', 'close to me', 'around me'].some((w) => w.startsWith(t));
  function suggest() {
    const t = q.value.trim().toLowerCase();
    if (!t) { sugRows = [NEAR_ROW]; return drawSug(); }
    const types = TYPES.filter((x) => x.label.toLowerCase().includes(t)).map((x) => ({ kind: 'type', id: x.id, label: x.label, sub: ITEMS.filter((it) => it.p.region === S.region && x.test(it)).length + ' places', icon: x.icon }));
    const layers = [...new Set(ITEMS.filter((it) => it.p.region === S.region).map((it) => it.p.layer))].filter((l) => LAYER[l].toLowerCase().includes(t)).map((l) => ({ kind: 'layer', id: l, label: LAYER[l], sub: ITEMS.filter((it) => it.p.region === S.region && it.p.layer === l).length + ' places', icon: 'search' }));
    const places_ = results().slice(0, 4).map((it) => ({ kind: 'place', it, label: it.p.name, sub: it.dist != null ? fmtDist(it.dist) : layerLabel(it), icon: 'pin' }));
    // other places in the city (grey dots with no accessibility facts), from the name index; loads on the first keystrokes
    let dots = [];
    if (places && t.length >= 2) {
      if (!places.ready()) places.load().then(() => { if (q.value.trim().toLowerCase() === t) suggest(); });
      else { const have = new Set(ITEMS.map((it) => it.p.name.toLowerCase())); const c = map.getCenter(); dots = places.search(t, c, 12, have).filter((d) => !(d.link && d.link.a)).slice(0, 4).map((d) => ({ kind: 'dot', d, label: d.n, sub: [places.human(d.c), d.a].filter(Boolean).join(' \u00b7 '), icon: 'pin' })); }
    }
    sugRows = [...(nearFits(t) ? [NEAR_ROW] : []), ...types, ...layers, ...places_, ...dots];
    drawSug();
  }
  function drawSug() {
    if (!sugRows.length) return closeSug();
    sugIdx = 0;
    const nr = sugRows.filter((r) => r.kind === 'near');
    const tp = sugRows.filter((r) => r.kind === 'type' || r.kind === 'layer'), pl = sugRows.filter((r) => r.kind === 'place'), od = sugRows.filter((r) => r.kind === 'dot');
    const row = (r) => '<div class="opt-row" role="option" id="o' + sugRows.indexOf(r) + '" aria-selected="' + (sugRows.indexOf(r) === sugIdx) + '" data-sug="' + sugRows.indexOf(r) + '">' + icon(r.icon) + '<span><b>' + esc(r.label) + '</b><small>' + esc(r.sub) + '</small></span>' + (r.kind === 'place' ? badge(rating(r.it)) : r.kind === 'dot' && r.d.k && r.d.k !== 'unknown' ? badge(r.d.k) : '<span></span>') + '</div>';
    sug.innerHTML = nr.map(row).join('') + (tp.length ? '<div class="gh" role="presentation">Types</div>' + tp.map(row).join('') : '') + (pl.length ? '<div class="gh" role="presentation">Places</div>' + pl.map(row).join('') : '') + (od.length ? '<div class="gh" role="presentation">Other places in the city</div>' + od.map(row).join('') : '');
    sug.hidden = false; q.setAttribute('aria-expanded', 'true'); q.setAttribute('aria-activedescendant', 'o' + sugIdx);
  }
  function closeSug() { sug.hidden = true; sug.innerHTML = ''; q.setAttribute('aria-expanded', 'false'); q.removeAttribute('aria-activedescendant'); sugRows = []; sugIdx = -1; }
  function chooseSug(i) {
    const r = sugRows[i]; if (!r) return;
    closeSug();
    if (r.kind === 'near') { q.value = ''; $('#qclear').hidden = true; $('#filter').hidden = false; q.blur(); nearMe(); return; }
    if (r.kind === 'dot') { q.value = r.label; S.q = ''; S.type = null; openDot(r.d); return; }
    if (r.kind === 'place') { q.value = r.label; S.q = r.label; S.type = null; openPlace(r.it); return; }
    if (r.kind === 'type') { S.type = r.id; S.q = ''; q.value = ''; } else { S.q = r.label.split(' ')[0]; q.value = S.q; }
    S.shown = 10; S.near = false; S.az = false; S.it = null; clearSel(); go('results'); fit(results());
  }
  function runSearch() {
    closeSug(); S.q = q.value; S.shown = 10; S.near = false; S.az = false; S.type = null; clearSel();
    if (!S.q.trim()) { S.prev = []; go('start', { push: false }); return; }
    go('results', { push: false }); fit(results());
  }
  q.addEventListener('focus', () => { if (!q.value.trim() && sug.hidden) suggest(); });
  q.addEventListener('blur', () => setTimeout(() => { if (document.activeElement !== q) closeSug(); }, 0));
  q.addEventListener('input', () => { $('#qclear').hidden = !q.value; $('#filter').hidden = !!q.value; suggest(); });
  q.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (sug.hidden) return; e.preventDefault();
      sugIdx = (sugIdx + (e.key === 'ArrowDown' ? 1 : -1) + sugRows.length) % sugRows.length;
      sug.querySelectorAll('[role=option]').forEach((o, i) => o.setAttribute('aria-selected', String(i === sugIdx)));
      q.setAttribute('aria-activedescendant', 'o' + sugIdx);
    } else if (e.key === 'Enter') { e.preventDefault(); if (!sug.hidden && sugIdx >= 0 && sugRows.length && e.shiftKey === false && document.activeElement === q && q.dataset.pick === '1') chooseSug(sugIdx); else runSearch(); }
    else if (e.key === 'Escape') { if (!sug.hidden) { e.preventDefault(); closeSug(); } }
    else q.dataset.pick = '0';
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') q.dataset.pick = '1';
  });
  sug.addEventListener('mousedown', (e) => e.preventDefault());
  sug.addEventListener('click', (e) => { const r = e.target.closest('[data-sug]'); if (r) chooseSug(+r.dataset.sug); });
  $('#qclear').addEventListener('click', () => { q.value = ''; $('#qclear').hidden = true; $('#filter').hidden = false; closeSug(); S.q = ''; S.type = null; clearFilter('all'); S.prev = []; S.it = null; clearSel(); S.view = 'start'; render(); q.focus(); });
  $('#filter').addEventListener('click', openFilter);

  // ------------------------------------------------------------------ near me
  function nearMe() {
    const done = (pos, acc, note) => { S.here = pos; S.near = true; S.az = false; S.q = ''; q.value = ''; S.type = null; S.shown = 10; drawYou(pos, acc); clearSel(); go('results'); fit(results().slice(0, 6), 16); say(note); };
    const centre = () => { const c = map.getCenter(); done([c.lat, c.lng], 0, 'Location not shared. Distances are from the middle of the map.'); };
    // Near me asks before the map jumps to another city (the check is on this device)
    const check = (p) => {
      const c = AtlasRegion.closest(CATALOG, p.coords.latitude, p.coords.longitude);
      if (c && c.id === S.region) { done([p.coords.latitude, p.coords.longitude], p.coords.accuracy, 'Measured from your location. Distances are straight lines.'); strAskNear([p.coords.latitude, p.coords.longitude], p.coords.accuracy); return; }
      S.nearCity = c ? c.id : null; S.prevView = S.view; S.view = 'nearfar'; render();
    };
    if (!navigator.geolocation) return centre();
    say('Finding your location.');
    navigator.geolocation.getCurrentPosition(check, centre, { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 });
  }
  function viewNearFar() {
    const c = S.nearCity;
    show(c ? '<h2 id="h-far" tabindex="-1">You are far from ' + esc(cityName(S.region)) + '. Switch to ' + esc(cityName(c)) + '?</h2><div class="stack"><button type="button" class="btn btn-primary" data-switch-near="' + c + '">' + icon('check') + '<span>Switch to ' + esc(cityName(c)) + '</span></button><button type="button" class="btn btn-secondary" data-stay-city>Stay in ' + esc(cityName(S.region)) + '</button></div>'
      : '<h2 id="h-far" tabindex="-1">You are outside our cities.</h2><p class="muted">Near me works inside a covered city.</p><div class="stack"><button type="button" class="btn btn-primary" data-choose-city>' + icon('list') + '<span>Choose a city</span></button><button type="button" class="btn btn-secondary" data-stay-city>Stay in ' + esc(cityName(S.region)) + '</button></div>', { label: 'Near me', title: 'Near me' });
  }

  // ------------------------------------------------------------------ rendering and events
  function render() {
    { const sc = $('#saved-count'); if (sc) sc.textContent = FAVS.length ? ' (' + FAVS.length + ')' : ''; }
    const it = S.it;
    if (S.view === 'start') { select(null); viewStart(); }
    else if (S.view === 'results') viewResults();
    else if (S.view === 'card' && it) viewCard(it);
    else if (S.view === 'details' && it) viewDetails(it);
    else if (S.view === 'route' && it) navRender();
    else if (S.view === 'streets') viewStreets();
    else if (S.view === 'street' && S.street) viewStreet(S.street);
    else if (S.view === 'locating') viewLocating();
    else if (S.view === 'choose') viewChoose(S.chooseWhy);
    else if (S.view === 'usecity' && S.useCity) viewUseCity(S.useCity);
    else if (S.view === 'nearfar') viewNearFar();
    else if (S.view === 'saved') { syncMap(FAVS.map((id) => byId.get(id)).filter((x) => x && x.p.region === S.region)); viewSaved(); }
    else viewStart();
  }
  function toast(msg, action) { ui.toast(msg, action ? { action } : {}); }
  function shareUrl(it) { const u = new URL(location.href); u.search = ''; u.searchParams.set('region', it.p.region); u.hash = '#place=' + encodeURIComponent(it.p.link_id); return u.href; }
  function copyText(text, ok) {
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(() => toast(ok), () => toast('Copy this: ' + text));
  }
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-back],[data-go],[data-type],[data-az],[data-open],[data-open-saved],[data-saved-filter],[data-more],[data-clear],[data-save],[data-details],[data-route],[data-more-details],[data-report],[data-rate],[data-prob],[data-unf],[data-copy],[data-unsave],[data-edit],[data-sketch],[data-copy-restore],[data-restore-paste],[data-restore-do],[data-restore-cancel],#back,#settings');
    if (!t) return;
    const d = t.dataset;
    if (t.id === 'back' || 'back' in d) { back(); return; }
    if ('go' in d) { e.preventDefault(); if (d.go === 'legend') { openLegend(); return; } if (d.go === 'saved') S.edit = false; go(d.go); return; }
    if ('type' in d) { S.type = S.type === d.type && S.view === 'results' ? null : d.type; S.shown = 10; S.az = false; S.near = false; S.q = ''; q.value = ''; clearSel(); go('results', { push: S.view !== 'results' }); fit(results()); return; }
    if ('az' in d) { S.az = true; S.type = null; S.q = ''; S.shown = 10; go('results'); return; }
    if ('open' in d) { const it = ITEMS[+d.open]; if (it.p.region !== S.region) { switchTo(it.p.region, { silent: true }).then(() => openPlace(it)); } else openPlace(it); return; }
    if ('openSaved' in d) { const id = d.openSaved, r = favRegion(id); switchTo(r, { silent: true }).then((ok) => { const it = byId.get(id); if (ok && it) openPlace(it); }); return; }
    if ('savedFilter' in d) { S.savedFilter = !S.savedFilter; viewSaved(); const b = $('[data-saved-filter]'); if (b) b.focus(); return; }
    if ('more' in d) { S.shown += 10; viewResults(); const rows = $('#rows'); const nxt = rows && rows.children[S.shown - 10]; if (nxt) nxt.querySelector('button').focus(); return; }
    if ('clear' in d) { S.q = ''; q.value = ''; S.type = null; S.prev = []; go('start', { push: false }); return; }
    if ('save' in d) { const it = ITEMS[+d.save], was = isFav(it); setFav(it, !was); render(); say((!was ? 'Saved ' : 'Removed ') + it.p.name + '.'); toast(!was ? 'Saved ' + it.p.name : 'Removed ' + it.p.name, was ? { label: 'Undo', onClick: () => { setFav(it, true); render(); } } : null); return; }
    if ('unsave' in d) { const it = byId.get(d.unsave), name = it ? it.p.name : (SNAP[d.unsave] || {}).n || 'place'; const snap = SNAP[d.unsave]; FAVS = FAVS.filter((x) => x !== d.unsave); delete SNAP[d.unsave]; bumpChanges(); persist(); refreshPins(); render(); toast('Removed ' + name, { label: 'Undo', onClick: () => { FAVS.push(d.unsave); if (snap) SNAP[d.unsave] = snap; persist(); refreshPins(); render(); } }); return; }
    if ('details' in d) { S.it = ITEMS[+d.details]; S.more = false; go('details'); return; }
    if ('moreDetails' in d) { S.more = !S.more; viewDetails(S.it); const b = $('[data-more-details]'); if (b) b.focus(); return; }
    if ('route' in d) { navOpen(ITEMS[+d.route]); return; }
    if ('rate' in d || 'prob' in d) { const it = ITEMS[+d.for]; atlas.emit('atlas:open-report', { placeId: it.p.link_id, name: it.p.name, region: it.p.region, stars: 'rate' in d ? +d.rate : undefined, problem: 'prob' in d ? d.prob : undefined }); return; }
    if ('unf' in d) { clearFilter(d.unf); viewResults(); return; }
    if ('report' in d) { atlas.emit('atlas:open-report', { placeId: ITEMS[+d.report].p.link_id, name: ITEMS[+d.report].p.name, region: ITEMS[+d.report].p.region }); return; }
    if ('copy' in d) { const it = ITEMS[+d.copy]; copyText(shareUrl(it), 'Link copied.'); return; }
    if ('edit' in d) { S.edit = !S.edit; viewSaved(); const b = $('[data-edit]'); if (b) b.focus(); return; }
    if ('sketch' in d) { const list = FAVS.map((id) => byId.get(id)).filter(Boolean); if (list.length) { fit(list, 16); say('Showing your saved places on the map.'); } return; }
    if ('copyRestore' in d) { store.set(LINK_KEY, JSON.stringify({ t: Date.now(), c: 0 })); copyText(restoreLink(), 'Restore link copied.'); viewSaved(); return; }
    if ('restorePaste' in d) { const ids = parseRestore($('#rl').value); if (!ids || !ids.length) { toast('That link has no saved places.'); return; } S.prev.push({ view: 'saved' }); S.view = 'restore'; viewRestore(ids); return; }
    if ('restoreCancel' in d) { S.restore = null; history.replaceState(null, '', location.pathname + location.search); back(); return; }
    if ('restoreDo' in d) { const r = S.restore; if (!r) return; const mode = $('[role=radio][aria-checked=true]').dataset.value; const next = mode === 'replace' ? [] : FAVS.slice(); r.ids.forEach((id) => { if (!next.includes(id)) { next.push(id); SNAP[id] = snapOf(byId.get(id)); } }); if (mode === 'replace') SNAP = Object.fromEntries(next.map((id) => [id, SNAP[id] || snapOf(byId.get(id))])); const before = FAVS.length; FAVS = next; persist(); refreshPins(); history.replaceState(null, '', location.pathname + location.search); S.restore = null; S.prev = []; S.view = 'saved'; render(); toast('Restored ' + Math.max(0, FAVS.length - before) + ' place' + (FAVS.length - before === 1 ? '' : 's') + '.'); return; }
  });
  document.addEventListener('atlas:open-saved', () => { S.edit = false; if (S.view !== 'saved') go('saved'); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !document.querySelector('.sheet.modal') && S.view !== 'start' && document.activeElement !== q && body.contains(document.activeElement)) { back(); } });
  $('#legend-open') && ($('#legend-open').onclick = openLegend);
  $('#asof').textContent = asOf;

  // ------------------------------------------------------------------ start
  function openFromHash(initial) {
    const h = location.hash;
    let m = /^#place=(.+)$/.exec(h);
    if (m) {
      const it = byId.get(decodeURIComponent(m[1]));
      if (it) {
        // a link to one place: the map shows that place's pin (the map of the start page is empty)
        const open = () => { (it.p.layer === 'trail' ? trails : cluster).addLayer(it.marker); shownKey = '#' + it.i; openPlace(it, { details: true }); };
        S.prev = [];
        if (it.p.region !== S.region) switchTo(it.p.region, { save: false, silent: true, url: false }).then(open); else open();
      }
      return;
    }
    if (h === '#saved' && initial === true) { S.prev = []; S.edit = false; go('saved', { push: false }); return; }   // the Saved tab of the other pages links here
    m = /^#saved=(.*)$/.exec(h);
    if (m) { const ids = parseRestore(h); if (ids && ids.length) { S.prev = [{ view: 'start' }]; S.view = 'restore'; viewRestore(ids); } }
  }
  window.addEventListener('hashchange', () => openFromHash());
  // ------------------------------------------------------------------ chat in this window
  // Ask opens the assistant in the same window (no page change). Desktop: a column on the right of the map, the places panel stays on the left.
  // Phone: a full-screen layer. The chat code is already in the page; its data files load on the first open.
  const dock = $('#chat-dock');
  let chatApi = null, chatOpener = null;
  const wide = window.matchMedia('(min-width: 900px)');
  // what the open chat covers: nothing on desktop (it is a column on the right), everything on a phone (inert = no focus, not read out)
  const setBehind = (on) => document.querySelectorAll('.phone-bar, .only-desktop, .topstack, #panel, .mapwrap, .only-phone').forEach((el) => { el.inert = on && !wide.matches; });
  const resizeMap = () => setTimeout(() => map.invalidateSize(), 0);
  const chatOpen = () => !!dock && !dock.hidden;
  function openChat() {
    if (!dock || chatOpen()) { if (chatApi) chatApi.focus(); return; }
    chatOpener = document.activeElement;
    closeLegend();
    if (!chatApi && window.Openway && window.Openway.chat) chatApi = window.Openway.chat.mount(dock, { base: 'assistant/', keepPlaces: true });
    dock.hidden = false; setBehind(true); resizeMap(); ui.setTab('ask');
    if (chatApi) chatApi.focus();
  }
  function closeChat(o) {
    if (!chatOpen()) return;
    dock.hidden = true; setBehind(false); resizeMap(); ui.setTab(S.view === 'saved' ? 'saved' : 'map');
    if (!(o && o.noFocus)) { const back = chatOpener && document.contains(chatOpener) && chatOpener.offsetParent !== null ? chatOpener : document.querySelector('[data-atlas-emit="atlas:open-ask"]'); if (back) back.focus({ preventScroll: true }); }
  }
  wide.addEventListener('change', () => { if (chatOpen()) setBehind(true); });
  if (dock) {
    atlas.on('atlas:open-ask', (d) => { if (chatOpen() && !(d && d.placeId)) closeChat(); else openChat(); });   // Ask again closes it
    $('#ch-close', dock).addEventListener('click', () => closeChat());
    dock.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !e.defaultPrevented && !document.querySelector('.sheet.modal')) { e.preventDefault(); closeChat(); } });
    // the chat asks for these with cancelable window events; preventDefault tells it the map handled them (so it does not leave the page)
    const showItem = (it, then) => { const go_ = () => { openPlace(it); then(); }; if (it.p.region !== S.region) switchTo(it.p.region, { silent: true }).then(go_); else go_(); };
    window.addEventListener('atlas:show-places', (e) => {
      const items = (((e.detail && e.detail.ids) || []).map((id) => byId.get(id))).filter(Boolean);
      if (!items.length) return;
      e.preventDefault();
      if (items.length === 1) { showItem(items[0], () => { if (!wide.matches) closeChat({ noFocus: true }); }); return; }
      if (items.every((it) => it.p.region !== S.region)) { switchTo(items[0].p.region, { silent: true }); }
      syncMap(items); fit(items);
      if (!wide.matches) closeChat({ noFocus: true });
    });
    window.addEventListener('atlas:route-to', (e) => {
      const it = byId.get(e.detail && e.detail.placeId);
      if (!it) return;
      e.preventDefault();
      if (!wide.matches) closeChat({ noFocus: true });   // on a phone the chat covers the route steps; on desktop they show on the left
      showItem(it, () => { if (routeOn(it)) navOpen(it); });
    });
  }

  window.AtlasMap = { S, ITEMS, map, openPlace, go, results, openNow, nearMe, REG, CATALOG, switchTo, cityName };
  updateCityButtons();
  bootRegion().then(() => openFromHash(true));
  document.documentElement.setAttribute('data-map-ready', '1');
})();
