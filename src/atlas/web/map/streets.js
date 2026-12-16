  // ------------------------------------------------------------------ street problems reported by visitors (D-137)
  // Signs on the map, one per open report: a red no-entry disc (high severity: can't get past), an amber triangle (moderate: hard to get past), a
  // small yellow diamond (annoying). They merge into a counted group when zoomed out. A tap opens the problem card: what it
  // is, how bad, where, when it was seen, the visitor's photos and note. "Street problems" on Start lists the same reports,
  // so nothing is on the map only. Routes use the same list (routereports.js): see nav.js.
  // The page asks the database once for the whole city (street_reports_open in supabase/street_reports.sql), so it is not
  // told where you look or walk; only a photo is asked for by report. Nothing shows when there are no reports, when the
  // database does not answer, or before the script has been run. With ?reportsdemo=1 sample reports show and nothing is asked.
  // "Is this still a problem?" (D-144): the card asks it, and a small card over the map asks it when you are at the spot.
  // Yes keeps the report (and shows when it was last seen); No takes it off the map and out of the routes at once, with Undo.
  const STR_KIND = {   // the kinds that are about a place on the street, in plain words (the code is what the database stores)
    curb_ramps: 'Curb ramp broken or missing', sidewalk_repair: 'Sidewalk cracked or uneven', sidewalk_obstructions: 'Sidewalk blocked',
    audible_signal: 'Crossing signal broken', handrails: 'Handrail needs repair', public_wall: 'Public wall problem', water_ponding: 'Water ponding',
    signal_timing: 'Crossing time too short', traffic_signal: 'Traffic signal problem', streetcar: 'Streetcar stop problem',
    accessible_parking_sign: 'Accessible parking sign problem', street_sign: 'Street sign problem', accessibility_complaint: 'Accessibility problem',
  };
  const STR_SEV = { blocked: 'High', hard: 'Moderate', annoying: 'Low' };   // the report form's own words (D-139, D-141): High = can't get past
  const strSev = (sev) => STR_SEV[sev] + ' severity';
  const STR_RANK = { blocked: 0, hard: 1, annoying: 2 };
  const STR_SIGN = {
    blocked: '<circle cx="16" cy="16" r="13.5" fill="#B42318" stroke="#fff" stroke-width="2.5"/><rect x="8" y="13.2" width="16" height="5.6" rx="1" fill="#fff"/>',
    hard: '<path d="M16 3.5 30 28H2z" fill="#F5B301" stroke="#10212B" stroke-width="2" stroke-linejoin="round"/><path d="M16 12v8" stroke="#10212B" stroke-width="3" stroke-linecap="round"/><circle cx="16" cy="24" r="1.7" fill="#10212B"/>',
    annoying: '<rect x="8" y="8" width="16" height="16" rx="2" transform="rotate(45 16 16)" fill="#FFE45C" stroke="#10212B" stroke-width="2"/><circle cx="16" cy="16" r="2.2" fill="#10212B"/>',
  };
  const strSign = (sev) => '<svg class="sgn ' + sev + '" viewBox="0 0 32 32" aria-hidden="true" focusable="false">' + STR_SIGN[sev] + '</svg>';
  const STR_DEMO = /[?&]reportsdemo=1/.test(location.search);
  const STR_KEEP_MS = 5 * 60 * 1000, STR_LIST_MAX = 60;
  const strAgo = (iso) => window.AtlasPlaceReports.ago(iso);
  const strWhere = (r) => r.street_label || 'On the map';
  const SR = { region: null, rows: [], byRef: new Map(), lists: new Map(), photos: new Map(), markers: new Map(), sel: null, off: false, sheet: null, gone: new Set(), askOn: false, askOff: false, askAt: 0, busy: false };
  const strLayer = L.markerClusterGroup({
    showCoverageOnHover: false, maxClusterRadius: 38, disableClusteringAtZoom: 16,
    iconCreateFunction: (c) => {
      const worst = c.getAllChildMarkers().reduce((w, m) => (STR_RANK[m.options.sev] < STR_RANK[w] ? m.options.sev : w), 'annoying');
      return L.divIcon({ className: 'pinwrap', iconSize: [44, 44], iconAnchor: [22, 22], html: '<div class="strgroup">' + strSign(worst) + '<b>' + c.getChildCount() + '</b></div>' });
    },
  }).addTo(map);
  const strIcon = (r, sel) => L.divIcon({ className: 'pinwrap', iconSize: [44, 44], iconAnchor: [22, 22], html: '<div class="strsign ' + r.severity + (sel ? ' sel' : '') + '">' + strSign(r.severity) + '</div>' });

  // ---- the list of one city: asked once, kept five minutes
  // routereports.js lives in the routing worker's code; the page needs its "latest report per spot" rule too
  const strCore = () => { if (!window.AtlasRouteReports && window.__ROUTECORE) { try { (0, eval)(window.__ROUTECORE); } catch (e) { /* no routing code on this page */ } } return window.AtlasRouteReports || null; };
  // keep only rows we understand and, of several reports about one spot, the latest (D-138); the worst first, then the newest
  function strClean(rows) {
    const RR = strCore(), keep = (list) => (RR ? RR.latest(list) : list);
    return keep((Array.isArray(rows) ? rows : []).filter((r) => r && r.ref && !SR.gone.has(String(r.ref)) && STR_KIND[r.category] && STR_SEV[r.severity] && r.lat != null && r.lon != null && isFinite(+r.lat) && isFinite(+r.lon) && !isNaN(new Date(r.observed_at)))
      .map((r) => ({ ref: String(r.ref), category: r.category, severity: r.severity, lat: +r.lat, lon: +r.lon, street_label: typeof r.street_label === 'string' ? r.street_label.trim() : '', observed_at: r.observed_at, note: typeof r.note === 'string' ? r.note.trim() : '', photo_count: Math.max(0, Math.min(3, +r.photo_count || 0)), photos: Array.isArray(r.photos) ? r.photos : null, confirmed_at: r.confirmed_at && !isNaN(new Date(r.confirmed_at)) ? r.confirmed_at : null, title: STR_KIND[r.category] })))
      .sort((a, b) => STR_RANK[a.severity] - STR_RANK[b.severity] || new Date(b.observed_at) - new Date(a.observed_at));
  }
  const strDay = (n) => new Date(Date.now() - n * 864e5).toISOString();
  const strDemoRows = (region) => {
    if (window.__STREET_DEMO) return window.__STREET_DEMO[region] || [];
    const at = { oxford: [[39.510585, -84.74278, 'West High Street'], [39.510722, -84.742414, 'North Main Street'], [39.510152, -84.740939, 'South Poplar Street'], [39.511467, -84.742857, 'West Church Street'], [39.510142, -84.739338, 'South Campus Avenue']],
      cincinnati: [[39.112223, -84.517339, 'Race Street'], [39.112483, -84.515741, 'Vine Street'], [39.112189, -84.519014, 'Elm Street'], [39.112742, -84.515481, 'East Liberty Street'], [39.113166, -84.514316, 'Walnut Street']] }[region];
    if (!at) return [];
    const what = [['sidewalk_obstructions', 'blocked', 2, 'Scaffolding covers the whole sidewalk. I had to go back to the corner.', 2], ['sidewalk_repair', 'hard', 6, 'Slabs lifted by a tree root. My front wheels caught on the edge.', 1], ['curb_ramps', 'hard', 11, '', 1], ['water_ponding', 'annoying', 4, 'A deep puddle at the bottom of the ramp after rain.', 0], ['sidewalk_repair', 'annoying', 19, '', 0]];
    return at.map((p, k) => ({ ref: 'DEMO000' + (k + 1), category: what[k][0], severity: what[k][1], lat: p[0], lon: p[1], street_label: p[2], observed_at: strDay(what[k][2]), note: what[k][3], photo_count: what[k][4], confirmed_at: k === 1 ? strDay(1) : null }));
  };
  function strDemoPhoto(r, pos) {
    const c = document.createElement('canvas'); c.width = 640; c.height = 480;
    const g = c.getContext('2d'), hue = { blocked: 8, hard: 38, annoying: 52 }[r.severity];
    g.fillStyle = 'hsl(' + hue + ',35%,' + (70 - pos * 6) + '%)'; g.fillRect(0, 0, 640, 480);
    g.fillStyle = 'hsl(' + hue + ',25%,38%)'; g.fillRect(0, 330, 640, 150);
    g.fillStyle = '#fff'; g.font = '600 30px system-ui, sans-serif'; g.fillText('Sample photo ' + pos, 28, 56); g.font = '24px system-ui, sans-serif'; g.fillText(r.title, 28, 96);
    return c.toDataURL('image/jpeg', 0.8);
  }
  const strCfg = () => window.__RATECFG || null;
  const strRpc = (name, bodyObj) => { const c = strCfg(); return fetch(c.url + '/rest/v1/rpc/' + name, { method: 'POST', headers: Object.assign({ apikey: c.key, 'Content-Type': 'application/json' }, c.key.startsWith('eyJ') ? { Authorization: 'Bearer ' + c.key } : {}), body: JSON.stringify(bodyObj) }); };
  const strOpenFor = (region) => !window.AtlasStreet || window.AtlasStreet.ok(region);
  // the first city is shown while the page is still being read, before the database settings and the form's script exist: wait for them
  const strPageReady = document.readyState === 'loading' ? new Promise((res) => document.addEventListener('DOMContentLoaded', res, { once: true })) : Promise.resolve();
  /** The open street reports of a city (a promise of rows; empty when there are none or the database does not answer). */
  function streetRows(region) {
    const have = SR.lists.get(region);
    if (have && Date.now() - have.at < STR_KEEP_MS) return have.wait;
    let wait;
    if (STR_DEMO) wait = Promise.resolve(strClean(strDemoRows(region)));
    else wait = strPageReady.then(() => (!strCfg() || SR.off || !strOpenFor(region) ? [] : strRpc('street_reports_open', { p_region: region }).then((resp) => { if (resp.status === 404) SR.off = true; return resp.ok ? resp.json() : []; }).then((rows) => { if (Array.isArray(rows) && rows.some((x) => x && 'confirmed_at' in x)) SR.askOn = true; return strClean(rows); }))).catch(() => []);
    SR.lists.set(region, { at: Date.now(), wait });
    return wait;
  }
  /** The same, but a route never waits long for it: after `ms` the route is found without the reports. */
  const streetRowsSoon = (region, ms) => Promise.race([streetRows(region), new Promise((res) => setTimeout(() => res([]), ms || 1500))]);
  function strPhoto(r, pos) {
    const key = r.ref + ':' + pos;
    if (SR.photos.has(key)) return SR.photos.get(key);
    let wait;
    if (r.photos) wait = Promise.resolve(r.photos[pos - 1] || null);
    else if (STR_DEMO) wait = Promise.resolve(strDemoPhoto(r, pos));
    else wait = strRpc('street_report_photo', { p_ref: r.ref, p_position: pos }).then((resp) => (resp.ok ? resp.json() : null)).then((b) => (typeof b === 'string' && b ? 'data:image/jpeg;base64,' + b.replace(/\s+/g, '') : null)).catch(() => null);
    SR.photos.set(key, wait);
    return wait;
  }

  // ---- the signs
  function strDraw(rows) {
    SR.rows = rows; SR.byRef = new Map(rows.map((r) => [r.ref, r])); SR.markers = new Map();
    strLayer.clearLayers();
    strLayer.addLayers(rows.map((r) => {
      const m = L.marker([r.lat, r.lon], { icon: strIcon(r, false), keyboard: false, title: r.title + ', ' + strSev(r.severity).toLowerCase(), sev: r.severity, zIndexOffset: 400 - 100 * STR_RANK[r.severity] });
      m.on('click', () => openStreet(r));
      SR.markers.set(r.ref, m);
      return m;
    }));
    document.documentElement.setAttribute('data-street-reports', String(rows.length));
  }
  function strSelect(r) {
    const mark = (x, on) => { const m = x && SR.markers.get(x.ref); if (m) m.setIcon(strIcon(x, on)); };
    mark(SR.sel, false); SR.sel = r || null; mark(SR.sel, true);
  }
  async function streetsLoad(region, fresh) {
    if (fresh) SR.lists.delete(region);
    if (SR.region !== region) { SR.region = region; SR.sel = null; SR.key = null; strDraw([]); }
    const rows = await streetRows(region);
    if (SR.region !== region) return;
    strApply(rows);
  }
  /** Show this list of the city's reports: from the database, or the list we have less a report just answered "gone". */
  function strApply(rows) {
    const key = rows.map((r) => r.ref + r.severity + r.photo_count + (r.confirmed_at || '')).join(',');
    if (key === SR.key && SR.rows.length === rows.length) return;   // nothing new: leave the map and the panel as they are
    const had = SR.key !== null, known = SR.byRef, added = rows.filter((r) => !known.has(r.ref));
    const now = new Set(rows.map((r) => r.ref)), removed = SR.rows.filter((r) => !now.has(r.ref));
    SR.key = key;
    strDraw(rows);
    if (askPop && !SR.byRef.has(askPop.r.ref)) askClose(false);
    if (S.view === 'start' || S.view === 'streets') render();   // the "Street problems" row and its count
    if (had && S.view === 'route' && typeof navReportsChanged === 'function') navReportsChanged(added, removed);   // an open route is found again with the new list
  }
  atlas.on('atlas:region-changed', (d) => { if (d && d.region) streetsLoad(d.region); });
  // reports show as soon as they are sent (D-137): a page left open asks again every five minutes while it is on screen,
  // and when you come back to it (the list is kept five minutes, so this is never more than one request in that time)
  setInterval(() => { if (!document.hidden && SR.region) streetsLoad(SR.region); }, STR_KEEP_MS + 5000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden && SR.region) streetsLoad(SR.region); });
  // a street report sent or deleted from this page: show it (or take it away) at once
  atlas.on('atlas:street-report-sent', (d) => { if (d && d.region === SR.region) streetsLoad(d.region, true); });

  // ---- the problem card
  const strWhen = (r) => 'Reported ' + strAgo(r.observed_at).toLowerCase() + (r.confirmed_at ? ' · still there ' + strAgo(r.confirmed_at).toLowerCase() : '');
  const strPhotosHtml = (r) => !r.photo_count ? '' : '<ul class="repstrip" aria-label="Photos from the visitor">' + Array.from({ length: r.photo_count }, (_, k) => '<li><button type="button" class="repphoto" data-str-photo="' + esc(r.ref) + ':' + (k + 1) + '" aria-label="Photo ' + (k + 1) + ' of ' + r.photo_count + ': ' + esc(r.title.toLowerCase()) + '. Open">' + icon('image') + '<img alt=""></button></li>').join('') + '</ul>';
  const strCardHtml = (r, hid) => '<div class="place strcard">'
    + '<div class="phead" style="display:flex;gap:12px;align-items:center"><span class="strtile">' + strSign(r.severity) + '</span><div style="display:grid;gap:6px;min-width:0"><h2 class="name" tabindex="-1" id="' + hid + '">' + esc(r.title) + '</h2><span class="badge strsev ' + r.severity + '">' + esc(strSev(r.severity)) + '</span></div></div>'
    + '<p class="conf">' + icon('pin') + '<span>' + esc(strWhere(r)) + '</span></p>'
    + '<p class="conf">' + icon('clock') + '<span data-str-when>' + esc(strWhen(r)) + '</span></p>'
    + strPhotosHtml(r)
    + (r.note ? '<p class="strnote">' + esc(r.note) + '</p>' : '') + strAskHtml(r, hid + '-ask') + '</div>';
  function strFillPhotos(root, r) {
    root.querySelectorAll('[data-str-photo]').forEach((b) => {
      const pos = +b.dataset.strPhoto.split(':')[1];
      strPhoto(r, pos).then((src) => { if (!src) { b.closest('li').remove(); if (!root.querySelector('[data-str-photo]')) { const s = root.querySelector('.repstrip'); if (s) s.remove(); } return; } b.querySelector('img').src = src; b.closest('li').classList.add('ready'); });
    });
  }
  function viewStreet(r) {
    show(strCardHtml(r, 'h-street'), { label: r.title, title: 'Street problem' });
    strFillPhotos(body, r);
  }
  function openStreet(r) {
    if (S.view === 'route') {   // while a route is open the card comes as a sheet, so the route stays where it is
      const node = document.createElement('div');
      node.innerHTML = strCardHtml(r, 'h-street-sheet');
      SR.sheet = ui.sheet.open({ title: 'Street problem', node, onClose: () => { SR.sheet = null; } });
      SR.sheet.el.addEventListener('keydown', (e) => { if (e.key === 'Escape') e.stopPropagation(); });   // Escape closes the sheet only: the route under it stays open
      strFillPhotos(node, r);
      return;
    }
    select(null); strSelect(r); S.street = r;
    if (S.view === 'street') render(); else go('street');
    const z = Math.max(map.getZoom(), 17), target = map.project(L.latLng(r.lat, r.lon), z).add([0, panelHeight() / 2 - 20]);
    const move = () => map.setView(map.unproject(target, z), z, { animate: !REDUCED.matches });
    if (map._animatingZoom) map.once('zoomend', move); else move();   // Leaflet drops a move asked for while it is still zooming (the list has just fitted the map)
  }
  // ---- the list: every report of the city, the worst first
  const strRowHtml = (r) => '<li><button type="button" class="listrow strrow' + (r === SR.sel ? ' sel' : '') + '" data-street="' + esc(r.ref) + '">' + strSign(r.severity) + '<span class="nm">' + esc(r.title) + '</span><span class="badge strsev ' + r.severity + '">' + esc(strSev(r.severity)) + '</span><span class="sub">' + esc(strWhere(r)) + ' · ' + esc(strAgo(r.observed_at)) + '</span></button></li>';
  function viewStreets() {
    syncMap([]); strSelect(null);
    const n = SR.rows.length, shown = SR.rows.slice(0, STR_LIST_MAX);
    if (n && map.getZoom() < 14) map.fitBounds(L.latLngBounds(SR.rows.map((r) => [r.lat, r.lon])), { paddingTopLeft: [40, PHONE.matches ? 150 : 40], paddingBottomRight: [40, panelHeight() + 20], maxZoom: 17, animate: !REDUCED.matches });   // from the whole city: show where they are
    show('<h2 id="h-streets" tabindex="-1">Street problems</h2>'
      + (n ? '<p class="muted">' + n + ' reported by visitors' + (n > shown.length ? '. Showing the ' + shown.length + ' worst and newest.' : '.') + '</p><ul class="plain" id="strrows">' + shown.map(strRowHtml).join('') + '</ul>'
        : ui_state('No street problems', 'Nobody has reported one here yet.', 'check')), { label: 'Street problems' });
  }
  // The way to the list of street problems. It is not shown on the Start sheet (owner, 2026-12-08: a compact screen); it
  // appears when it gets the keyboard focus and a screen reader finds it, so the list is never on the map only.
  const streetsRowHtml = () => !SR.rows.length ? '' : '<button type="button" class="strlink" data-go="streets">' + strSign(SR.rows[0].severity) + '<span>Street problems</span><span class="cnt">' + SR.rows.length + ' reported</span>' + icon('right') + '</button>';
  document.addEventListener('click', (e) => {
    const ans = e.target.closest('[data-str-ans]');
    if (ans) { const box = ans.closest('[data-str-ask]'), r = box && SR.byRef.get(box.dataset.strAsk); if (r) strAnswer(r, ans.dataset.strAns, box); return; }
    if (e.target.closest('[data-str-later]')) { askClose(true); return; }
    const row = e.target.closest('[data-street]');
    if (row) { const r = SR.byRef.get(row.dataset.street); if (r) openStreet(r); return; }
    const ph = e.target.closest('[data-str-photo]');
    if (ph) {
      const p = ph.dataset.strPhoto.split(':'), r = SR.byRef.get(p[0]); if (!r) return;
      const strip = ph.closest('.repstrip'), all = [...strip.querySelectorAll('[data-str-photo]')], at = all.indexOf(ph);
      if (SR.sheet) SR.sheet.close();   // one sheet at a time: the photo takes the place of the card over the route
      window.AtlasPlaceReports.openViewer(all.map((b) => { const pos = +b.dataset.strPhoto.split(':')[1]; return { title: r.title, when: strAgo(r.observed_at), note: r.note, sign: strSign(r.severity), load: () => strPhoto(r, pos) }; }), at);
    }
  });

  // ---- "Is this still a problem?" (D-144)
  // Asked on the problem card, and by a small card over the map when your position is within ASK_M of a report (while you
  // follow a route, or after Show my location or Near me). Yes: the report stays and shows when it was last seen. No: it
  // leaves the map and the routes at once, and an open route is found again; Undo puts it back. The answer goes to
  // answer_street_report with the report's code and this browser's random id, never a position. What this browser
  // answered is remembered here, so the same report is not asked about twice in a day.
  const ASK_M = 30, ASK_ACC_M = 50, ASK_AWAY_M = 80, ASK_AGAIN_MS = 24 * 3600 * 1000, ASK_GAP_MS = 60 * 1000, ASK_KEY = 'atlas-street-answers';
  const askAll = () => { try { return JSON.parse(localStorage.getItem(ASK_KEY) || '{}') || {}; } catch (e) { return SR.askMem || {}; } };
  function askSet(ref, a) {
    const all = askAll(), old = Date.now() - 60 * 864e5;
    if (a) all[ref] = { a, t: Date.now() }; else delete all[ref];
    Object.keys(all).forEach((k) => { if (!all[k] || !(all[k].t > old)) delete all[k]; });
    SR.askMem = all;
    try { localStorage.setItem(ASK_KEY, JSON.stringify(all)); } catch (e) { /* private mode: remembered for this visit */ }
  }
  const askGet = (ref) => { const x = askAll()[ref]; return x && Date.now() - x.t < ASK_AGAIN_MS ? x : null; };
  const askOn = () => STR_DEMO || (!!strCfg() && SR.askOn && !SR.askOff);
  // a report this browser sent in the last day is not asked about: its sender has just seen it
  const strMine = (r) => { try { return JSON.parse(localStorage.getItem('atlas-my-street-reports') || '[]').some((x) => x && x.ref === r.ref && Date.now() - x.ts < ASK_AGAIN_MS); } catch (e) { return false; } };
  const askDoneHtml = (a) => '<p class="strask done" tabindex="-1">' + icon('check') + '<span>' + (a === 'gone' ? 'Thank you. You said it is gone.' : 'Thank you. You said it is still there.') + '</span></p>';
  function strAskHtml(r, id) {
    if (!askOn()) return '';
    const x = askGet(r.ref);
    if (x && x.a !== 'later') return askDoneHtml(x.a);
    return '<div class="strask" role="group" aria-labelledby="' + id + '" data-str-ask="' + esc(r.ref) + '"><p class="q" id="' + id + '">Is this still a problem?</p>'
      + '<div class="rowbtns"><button type="button" class="btn btn-secondary" data-str-ans="still_there">' + icon('yes') + '<span>Yes</span></button><button type="button" class="btn btn-secondary" data-str-ans="gone">' + icon('no') + '<span>No</span></button></div>'
      + '<p class="muted small" role="status" hidden></p></div>';
  }
  async function strSendAnswer(r, a) {
    if (STR_DEMO) { await new Promise((res) => setTimeout(res, 250)); return a === 'gone' ? 'closed' : 'open'; }
    const resp = await strRpc('answer_street_report', { p_ref: r.ref, p_region: SR.region, p_device_id: deviceId(), p_answer: a });
    if (resp.status === 404) return 'off';
    if (!resp.ok) { let t = ''; try { t = (await resp.json()).message || ''; } catch (e) { /* not json */ } throw new Error(t || 'HTTP ' + resp.status); }
    return String(await resp.json());
  }
  /** Send one answer about report `r` (`still_there` or `gone`) from the question in `box`, and show what it did. */
  async function strAnswer(r, a, box) {
    if (SR.busy) return;
    SR.busy = true;
    const note = box.querySelector('[role=status]'), btns = [...box.querySelectorAll('[data-str-ans]')];
    const tell = (t) => { note.textContent = t; note.hidden = !t; };
    btns.forEach((b) => b.setAttribute('aria-disabled', 'true')); tell('Saving…');
    let res;
    try { res = await strSendAnswer(r, a); }
    catch (e) {
      SR.busy = false; btns.forEach((b) => b.removeAttribute('aria-disabled'));
      const t = /Too many/i.test(e.message) ? 'Too many answers from this device today. Please try again tomorrow.' : 'Your answer was not saved. Check your connection and try again.';
      tell(t); say(t); return;
    }
    SR.busy = false;
    if (res === 'off') {   // the database does not have the question yet: stop asking on this page
      SR.askOff = true;
      const head = box.contains(document.activeElement) && (box.closest('.strcard') || document).querySelector('h2[tabindex="-1"]');
      askClose(false);
      document.querySelectorAll('[data-str-ask]').forEach((el) => el.remove());
      if (head && head.isConnected) head.focus({ preventScroll: true });   // the buttons are gone: keep the keyboard on the card
      toast('This question is not switched on yet.'); return;
    }
    const off = res === 'closed' || res === 'missing';   // the database no longer lists it
    if (a === 'still_there' && off) {   // someone else said it is gone a moment ago: show the list as it now is
      askClose(false); if (SR.sheet) SR.sheet.close();
      const onCard = S.view === 'street' && S.street && S.street.ref === r.ref;
      await streetsLoad(SR.region, true);
      if (onCard && !SR.byRef.has(r.ref)) back();
      toast('This report was just removed from the map.'); return;
    }
    askSet(r.ref, a);
    if (a === 'gone' && off) { strGone(r); return; }
    if (a === 'still_there') r.confirmed_at = new Date().toISOString();
    const root = box.closest('.strcard, .strpop') || document, when = root.querySelector('[data-str-when]');
    if (when) when.textContent = strWhen(r);
    const inPop = !!box.closest('.strpop'), had = box.contains(document.activeElement);
    box.outerHTML = askDoneHtml(a);
    const done = root.querySelector('.strask.done');
    if (had && done) done.focus({ preventScroll: true });
    say(a === 'gone' ? 'Thank you. You said it is gone.' : 'Thank you. You said it is still there.');
    if (inPop) setTimeout(() => { if (askPop && askPop.r === r) askClose(false); }, 2500);
  }
  /** The visitor says the problem is gone and the database closed the report: off the map, out of the routes, with Undo. */
  function strGone(r) {
    SR.gone.add(r.ref);
    askClose(false);
    if (SR.sheet) SR.sheet.close();
    const rows = SR.rows.filter((x) => x.ref !== r.ref);
    SR.lists.set(SR.region, { at: Date.now(), wait: Promise.resolve(rows) });   // routes read the list from here
    const onCard = S.view === 'street' && S.street && S.street.ref === r.ref;
    strApply(rows);
    if (onCard) back();
    say('Removed from the map. Thank you.');
    toast('Removed from the map. Thank you.', { label: 'Undo', onClick: () => strUndo(r) });
  }
  async function strUndo(r) {
    let res = '';
    try { res = await strSendAnswer(r, 'undo'); } catch (e) { /* said below */ }
    if (res !== 'open') { toast('Could not put it back. You can report it again.'); return; }
    SR.gone.delete(r.ref); askSet(r.ref, null);
    await streetsLoad(SR.region, true);
    say('Back on the map.'); toast('Back on the map.');
  }
  // ---- the question over the map, when you are at the spot: one slim bar at the top of the map. On a phone it lies over
  // the search field (as large maps do), unless the search is in use; while a route is followed it is under the next step.
  // It never takes the focus and never covers the next step; what it would overlap moves down (map.css, .strasking).
  let askPop = null;
  function askClose(later) {
    const p = askPop; if (!p) return;
    askPop = null; SR.askAt = Date.now();
    if (later) askSet(p.r.ref, 'later');   // not now: ask again another day
    if (p.watch) p.watch.disconnect();
    const had = p.el.contains(document.activeElement);
    p.el.remove();
    document.body.classList.remove('strasking', 'strcover'); document.body.style.removeProperty('--strpop-h');
    if (p.off) p.off();
    if (had) body.focus({ preventScroll: true });
  }
  function askOpen(r) {
    const wrap = $('.mapwrap'), el = document.createElement('section');
    el.className = 'strpop'; el.setAttribute('aria-labelledby', 'strpop-h');
    el.innerHTML = strSign(r.severity) + '<div class="txt"><h2 class="t" id="strpop-h">' + esc(r.title) + '</h2><p class="q" id="strpop-q">Is this still a problem?</p></div>'
      + '<div class="strask mini" role="group" aria-labelledby="strpop-q" data-str-ask="' + esc(r.ref) + '"><button type="button" class="btn btn-secondary" data-str-ans="still_there">Yes</button><button type="button" class="btn btn-secondary" data-str-ans="gone">No</button><p class="muted small" role="status" hidden></p></div>'
      + '<button type="button" class="btn btn-icon btn-ghost" data-str-later aria-label="Not now">' + icon('close') + '</button>';
    // phone: over the search field; under it while the search is in use; under the Back button or the next step on a route
    const box = (n) => { const b = n && n.getBoundingClientRect(); return b && b.height && getComputedStyle(n).visibility !== 'hidden' ? b : null; };
    const place = () => {
      const base = wrap.getBoundingClientRect(), search = $('.topstack .search'), sb = PHONE.matches && box(search);
      const cover = !!sb && !search.contains(document.activeElement);
      let top = 12;
      el.style.left = el.style.right = el.style.minHeight = '';
      if (cover) {   // the same place and at least the same size as the search field
        top = sb.top - base.top; el.style.left = (sb.left - base.left) + 'px'; el.style.minHeight = sb.height + 'px';
        el.style.right = Math.max(base.right - sb.right, sb.left - base.left) + 'px';   // on a 320 px phone the field runs past the edge: the bar does not
      } else if (PHONE.matches) ['.topstack', '#navtop', '.navback'].forEach((q) => { const b = box($(q)); if (b) top = Math.max(top, b.bottom - base.top + 8); });
      // the map's own buttons move down by as much as the bar would reach over them (offsetTop: where they are without that move)
      const under = ['.zoom', '.legend-btn', '.regionpill'].map((q) => $(q)).filter((n) => n && box(n)).map((n) => n.offsetTop);
      const push = under.length ? Math.max(0, top + el.offsetHeight + 8 - Math.min(...under)) : 0;
      el.style.top = Math.round(top) + 'px';
      document.body.classList.toggle('strcover', cover);
      document.body.style.setProperty('--strpop-h', Math.round(push) + 'px');
    };
    wrap.appendChild(el);
    document.body.classList.add('strasking');
    place();
    askPop = { r, el, watch: typeof ResizeObserver === 'function' ? new ResizeObserver(place) : null };
    if (askPop.watch) ['.topstack', '#navtop', '.strpop'].forEach((q) => { const n = $(q); if (n) askPop.watch.observe(n); });
    const top = $('.topstack');   // someone starts to use the search: the bar steps aside
    if (top) { top.addEventListener('focusin', place); top.addEventListener('focusout', place); askPop.off = () => { top.removeEventListener('focusin', place); top.removeEventListener('focusout', place); }; }
    hear('You are at a reported problem: ' + strWords(r) + '. Is this still a problem? Answer Yes or No on the screen.');
  }
  window.AtlasStreetAsk = { near: (pos, acc) => strAskNear(pos, acc), rested: () => { SR.askAt = 0; } };   // for tests: a position, and "a minute has passed"
  /** Your position is known (`acc` metres, when the device says): ask about the nearest report within ASK_M, once a day each. */
  function strAskNear(pos, acc) {
    if (!pos || !askOn() || !SR.rows.length || (acc != null && acc > ASK_ACC_M)) return;
    if (askPop) { if (metres(pos, [askPop.r.lat, askPop.r.lon]) > ASK_AWAY_M) askClose(true); return; }   // you have passed it
    if (Date.now() - SR.askAt < ASK_GAP_MS || SR.busy || document.querySelector('.sheet.modal, dialog[open]')) return;
    let best = null, bd = ASK_M;
    for (const r of SR.rows) {
      const d = metres(pos, [r.lat, r.lon]);
      if (d <= bd && !askGet(r.ref) && !strMine(r) && !(S.view === 'street' && S.street && S.street.ref === r.ref)) { bd = d; best = r; }
    }
    if (best) askOpen(best);
  }

  // ---- routes: what the route passes and what it goes around (the search itself is in routereports.js, in the worker)
  const strWords = (r) => r.title.charAt(0).toLowerCase() + r.title.slice(1) + ', ' + strSev(r.severity).toLowerCase();
  /** Put the reports of a routed result on its model: a sentence on the step where each one is, and the lists for the summary. */
  function strOnRoute(m, r) {
    const rowsOf = (refs) => (refs || []).map((ref) => SR.byRef.get(ref)).filter(Boolean);
    m.problems = [];
    (r.reports || []).forEach((p) => {
      const row = SR.byRef.get(p.ref); if (!row) return;
      let j = m.steps.findIndex((s) => p.at >= s.fromIdx && p.at < s.toIdx); if (j < 0) j = m.steps.length - 1;
      const st = m.steps[j];
      (st.problems = st.problems || []).push(row);
      m.problems.push(row);
    });
    // one or two reports on a step are said in their own words; more are counted, so a step stays one short sentence
    m.steps.forEach((st) => {
      const ps = st.problems; if (!ps || !ps.length) return;
      const n = (sev) => ps.filter((x) => x.severity === sev).length;
      const levels = [n('blocked') ? n('blocked') + ' high severity' : '', n('hard') ? n('hard') + ' moderate' : ''].filter(Boolean);
      const add = ps.length <= 2 ? ps.map((x) => '; reported: ' + strWords(x)).join('') : '; ' + ps.length + ' reported problems on this stretch' + (levels.length ? ': ' + levels.join(', ') : '');
      st.text = st.text.replace(/\.\s*$/, '') + add + '.';
    });
    const side = (x) => (x && rowsOf(x.refs).length ? { rows: rowsOf(x.refs), extra: x.extra_feet } : null);
    m.avoided = side(r.avoided); m.avoidable = side(r.avoidable);
    m.stuck = rowsOf(r.stuck);   // closed spots the route passes because there is no other way
    if (m.avoided && /^This is also the shortest way/.test(m.compare || '')) m.compare = '';   // it is not: it goes around a report
    return m;
  }
  // "sidewalk blocked on Elm Street" for one report; "5 reported problems on Elm Street and Green Street" for more
  function strNames(rows) {
    const streets = [...new Set(rows.map((x) => x.street_label.split(' at ')[0]).filter(Boolean))];
    const on = !streets.length ? '' : ' on ' + (streets.length <= 2 ? streets.join(' and ') : streets.length + ' streets');
    const shut = rows.filter((x) => x.severity === 'blocked').length;
    const level = !shut ? '' : rows.length === 1 ? ', high severity' : ' (' + shut + ' high severity)';
    return (rows.length === 1 ? rows[0].title.charAt(0).toLowerCase() + rows[0].title.slice(1) : rows.length + ' reported problems') + on + level;
  }
  /** The lines under the route's summary: what it goes around (with the way back to the shorter route) and what it passes. */
  function strRouteHtml(m, feetText) {
    if (!m || m.source !== 'graph') return '';
    let h = '';
    const worst = (rows) => rows.reduce((w, x) => (STR_RANK[x.severity] < STR_RANK[w] ? x.severity : w), 'annoying');
    if (m.stuck && m.stuck.length) h += '<div class="strroute stuck">' + strSign('blocked') + '<p><b>No way around.</b> This route passes ' + esc(strNames(m.stuck)) + '.</p></div>';
    if (m.avoided) h += '<div class="strroute">' + strSign(worst(m.avoided.rows)) + '<p><b>Goes around ' + esc(strNames(m.avoided.rows)) + '.</b>' + (m.avoided.extra > 20 ? ' ' + feetText(m.avoided.extra) + ' longer.' : '') + '</p><button type="button" class="linkbtn" data-nav="direct">Use the shorter way</button></div>';
    if (m.avoidable) h += '<div class="strroute">' + strSign(worst(m.avoidable.rows)) + '<p><b>The shorter way.</b> It passes ' + esc(strNames(m.avoidable.rows)) + '. Another way goes around' + (m.avoidable.rows.length === 1 ? ' it' : ' them') + (m.avoidable.extra > 20 ? ', ' + feetText(m.avoidable.extra) + ' longer' : '') + '.</p><button type="button" class="linkbtn" data-nav="around">Go around</button></div>';
    if (m.problems && m.problems.length) h += '<h3 class="sec">Reported on this route</h3><ul class="plain strlist">' + m.problems.slice(0, 3).map((x) => '<li><button type="button" class="listrow strrow" data-street="' + esc(x.ref) + '">' + strSign(x.severity) + '<span class="nm">' + esc(x.title) + '</span><span class="badge strsev ' + x.severity + '">' + esc(strSev(x.severity)) + '</span><span class="sub">' + esc(strWhere(x)) + ' · ' + esc(strAgo(x.observed_at)) + '</span></button></li>').join('') + '</ul>' + (m.problems.length > 3 ? '<p class="muted small">' + (m.problems.length - 3) + ' more, named in the steps below.</p>' : '');
    return h;
  }
