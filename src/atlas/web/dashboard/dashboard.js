/* Team dashboard: one page for every city. Two tabs: Map reports (what visitors reported on places and streets, as a list
   or on a map; the team can take a report off the public map) and App feedback (a board: To do, Working on it, Fixed).
   Filters by city, dates and words; sorting; details with photo and a team note; export to CSV and to Excel with the photos.
   Who gets in: a team link (#team=<key>) opened once on the device; the key stays in this browser and every call to the
   database carries it (supabase/team_dashboard.sql). ?dashdemo=1 shows made-up rows and sends nothing. */
(function () {
  'use strict';
  const CFG = window.__RATECFG || null, REG = window.__DASHREGIONS || {}, ui = atlas.ui, icon = ui.icon, esc = ui.esc;
  const $ = (s, r) => (r || document).querySelector(s), $$ = (s, r) => [...(r || document).querySelectorAll(s)];
  const DEMO = /[?&]dashdemo=1/.test(location.search);
  const root = $('#dash');
  if (!root) return;

  const SVG = {
    idea: '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/>',
    down: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
    grip: '<circle cx="9" cy="6" r="1"/><circle cx="15" cy="6" r="1"/><circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="18" r="1"/><circle cx="15" cy="18" r="1"/>',
    road: '<path d="M4 19 8 5"/><path d="m20 19-4-14"/><path d="M12 6v2"/><path d="M12 11v2"/><path d="M12 16v2"/>',
  };
  const svg = (n) => '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + SVG[n] + '</svg>';

  // the words for what the database stores
  const CAT = {
    blocked_or_broken: 'Blocked or broken', wrong_info: 'Wrong information', less_accessible: 'Harder to use than shown', missing_info: 'Something missing', other: 'Other problem',
    curb_ramps: 'Curb ramp', sidewalk_repair: 'Sidewalk repair', sidewalk_obstructions: 'Sidewalk blocked', audible_signal: 'Crossing signal', accessibility_complaint: 'Accessibility complaint',
    handrails: 'Handrails', public_wall: 'Public wall', water_ponding: 'Water ponding', accessible_parking_sign: 'Accessible parking sign', street_sign: 'Street sign', traffic_signal: 'Traffic signal',
    signal_timing: 'Signal timing', streetcar: 'Streetcar', reasonable_accommodation: 'Reasonable accommodation', trash_cart_exemption: 'Trash cart exemption', trash_cart_pickup: 'Trash cart pickup',
  };
  const SEV = { high: 'High', moderate: 'Moderate', low: 'Low' }, SEV_RANK = { high: 0, moderate: 1, low: 2 };
  const ST = { new: ['To do', 'list', 'sent'], doing: ['Working on it', 'clock', 'list'], done: ['Fixed', 'check', 'done'] };
  const cityName = (r) => (r ? (REG[r] ? REG[r].name : r.charAt(0).toUpperCase() + r.slice(1).replace(/_/g, ' ')) : 'No city');
  const catName = (r) => CAT[r.category] || r.category || 'Problem';
  const kindWord = (f) => (f.kind === 'idea' ? 'An idea' : f.kind === 'problem' ? 'A problem' : 'Feedback');
  const kindIcon = (r) => (r.kind === 'idea' ? svg('idea') : r.kind === 'street' ? svg('road') : r.kind === 'place' ? icon('building') : icon('alert'));

  // ---- dates
  const pad = (n) => String(n).padStart(2, '0');
  const day = (d) => { const x = new Date(d); return x.getFullYear() + '-' + pad(x.getMonth() + 1) + '-' + pad(x.getDate()); };
  const MONTH = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const clock = (x) => { const h = x.getHours(); return (h % 12 || 12) + ':' + pad(x.getMinutes()) + ' ' + (h < 12 ? 'AM' : 'PM'); };
  function when(d) {   // Today, 2:14 PM · Yesterday · 6 Dec · 6 Dec 2025
    const x = new Date(d), now = new Date(), y = new Date(); y.setDate(y.getDate() - 1);
    if (day(x) === day(now)) return 'Today, ' + clock(x);
    if (day(x) === day(y)) return 'Yesterday';
    return x.getDate() + ' ' + MONTH[x.getMonth()] + (x.getFullYear() === now.getFullYear() ? '' : ' ' + x.getFullYear());
  }
  const whenDay = (d) => { const w = when(d); return /^Today/.test(w) ? 'today' : w === 'Yesterday' ? 'yesterday' : w; };   // after "Resolved" and "until"
  const whenFull = (d) => { const x = new Date(d); return x.getDate() + ' ' + MONTH[x.getMonth()] + ' ' + x.getFullYear() + ', ' + clock(x); };
  const stamp = (d) => { const x = new Date(d); return day(x) + ' ' + pad(x.getHours()) + ':' + pad(x.getMinutes()); };
  function device(ua) {
    if (!ua) return '';
    const os = /iPad/.test(ua) ? 'iPad' : /iPhone/.test(ua) ? 'iPhone' : /Android/.test(ua) ? 'Android' : /Windows/.test(ua) ? 'Windows' : /Mac OS X/.test(ua) ? 'Mac' : /Linux/.test(ua) ? 'Linux' : '';
    const br = /Edg\//.test(ua) ? 'Edge' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : '';
    return [os, br].filter(Boolean).join(', ');
  }

  // ---- the team key and the database
  const KEY_RE = /^[0-9a-f]{64}$/;
  function takeKey() {
    const m = /[#&]team=([0-9a-f]{64})(?![0-9a-f])/.exec(location.hash);
    if (m) { try { localStorage.setItem('atlas-team', m[1]); } catch (e) { /* private mode: the key works for this visit only */ } history.replaceState(null, '', location.pathname + location.search); }
    let k = m ? m[1] : ''; try { k = localStorage.getItem('atlas-team') || k; } catch (e) { /* ignore */ }
    return KEY_RE.test(k) ? k : '';
  }
  const KEY = takeKey();
  const hdr = () => Object.assign({ apikey: CFG.key, 'Content-Type': 'application/json' }, CFG.key.startsWith('eyJ') ? { Authorization: 'Bearer ' + CFG.key } : {});
  async function rpc(name, body) {
    const r = await fetch(CFG.url + '/rest/v1/rpc/' + name, { method: 'POST', headers: hdr(), body: JSON.stringify(Object.assign({ p_key: KEY }, body || {})) });
    if (!r.ok) { let m = ''; try { m = (await r.json()).message || ''; } catch (e) { /* not JSON */ } const err = new Error(m || 'HTTP ' + r.status); err.off = /switched off/i.test(m); throw err; }
    return r.json();
  }

  // ---- state
  const WIDE = matchMedia('(min-width: 900px)');
  const S = { tab: 'reports', view: 'list', city: '', dates: 'all', from: '', to: '', okFrom: '', okTo: '', dateErr: null, sort: 'new', q: '', kind: [], sev: [], col: 'new', page: 1, per: 10, colPage: { new: 1, doing: 1, done: 1 },
    fb: [], rp: [], open: null, opener: null, loading: true, error: '', locked: false, busy: '', map: null, mini: null };
  try { const p = JSON.parse(localStorage.getItem('atlas-dash') || '{}'); if (p.tab === 'feedback' || p.tab === 'reports') S.tab = p.tab; if (p.view === 'map' || p.view === 'list') S.view = p.view; } catch (e) { /* ignore */ }
  const remember = () => { try { localStorage.setItem('atlas-dash', JSON.stringify({ tab: S.tab, view: S.view })); } catch (e) { /* ignore */ } };
  const say = (t) => { const n = $('#bd-status'); if (n) { n.textContent = ''; setTimeout(() => { n.textContent = t; }, 30); } };
  const rowsOf = (tab) => (tab === 'reports' ? S.rp : S.fb);
  const find = (id) => S.rp.find((r) => r.id === id) || S.fb.find((r) => r.id === id);
  const isReport = (r) => r.kind === 'street' || r.kind === 'place';

  // ---- filters and sorting
  function dateRange() {
    if (S.dates === '7' || S.dates === '30') { const d = new Date(); d.setDate(d.getDate() - (+S.dates - 1)); return [day(d), day(Date.now())]; }
    if (S.dates === 'custom') return [S.okFrom, S.okTo];
    return ['', ''];
  }
  function checkDates() {   // the two fields -> S.dateErr, and the last range that made sense
    const f = $('#f-from'), t = $('#f-to'), today = day(Date.now());
    if (!f || !t) return;
    S.from = f.value; S.to = t.value;
    let e = null;
    if (f.validity.badInput) e = ['from', 'The From date is not complete. Enter a day, a month and a year.'];
    else if (t.validity.badInput) e = ['to', 'The To date is not complete. Enter a day, a month and a year.'];
    else if (S.from && S.from > today) e = ['from', 'The From date is in the future. Pick today or an earlier day.'];
    else if (S.to && S.to > today) e = ['to', 'The To date is in the future. Pick today or an earlier day.'];
    else if (S.from && S.to && S.from > S.to) e = ['from', 'The From date is after the To date. Pick an earlier From date.'];
    S.dateErr = e;
    if (!e) { S.okFrom = S.from; S.okTo = S.to; }
  }
  function matches(r, skipCity) {
    if (!skipCity && S.city && (r.region || '') !== S.city) return false;
    const [f, t] = dateRange(), d = day(r.created_at);
    if ((f && d < f) || (t && d > t)) return false;
    if (S.tab === 'feedback' && S.kind.length && !S.kind.includes(r.kind)) return false;
    if (S.tab === 'reports' && S.sev.length && !S.sev.includes(SEV[r.severity] ? r.severity : 'none')) return false;
    if (S.q) {
      const hay = [r.body, r.location, isReport(r) ? catName(r) : kindWord(r), cityName(r.region), r.ref, r.team_reply, r.team_notes].filter(Boolean).join(' ').toLowerCase();
      if (!S.q.toLowerCase().split(/\s+/).every((w) => hay.includes(w))) return false;
    }
    return true;
  }
  function visible() {
    const city = S.tab === 'reports' && S.view === 'map' ? mapCity() : S.city;
    const l = rowsOf(S.tab).filter((r) => matches(r, true) && (!city || (r.region || '') === city));
    const t = (r) => +new Date(r.created_at);
    const by = { new: (a, b) => t(b) - t(a), old: (a, b) => t(a) - t(b),
      sev: (a, b) => (SEV_RANK[a.severity] ?? 3) - (SEV_RANK[b.severity] ?? 3) || t(b) - t(a),
      city: (a, b) => cityName(a.region).localeCompare(cityName(b.region)) || t(b) - t(a) };
    return l.sort(by[S.sort] || by.new);
  }
  function cityCounts() {   // region -> how many rows of this tab (after the dates and the words, before the city)
    const m = new Map();
    rowsOf(S.tab).filter((r) => matches(r, true)).forEach((r) => m.set(r.region || '', (m.get(r.region || '') || 0) + 1));
    return [...m.entries()].sort((a, b) => cityName(a[0]).localeCompare(cityName(b[0])));
  }
  function mapCity() {   // the map shows one city: the chosen one, else the one with the most reports
    if (S.city) return S.city;
    const c = cityCounts().sort((a, b) => b[1] - a[1]);
    return c.length ? c[0][0] : '';
  }

  // ---- pages: the report list has pages of 10, 25 or 50; each column of the board has pages of 5 cards
  const PER = [10, 25, 50], COL_PER = 5;
  const pageCount = (n, per) => Math.max(1, Math.ceil(n / per));
  const firstPage = () => { S.page = 1; S.colPage = { new: 1, doing: 1, done: 1 }; };
  const span = (page, per, total) => ((page - 1) * per + 1) + '\u2013' + Math.min(total, page * per) + ' of ' + total;
  function pageOf(l) { S.page = Math.min(Math.max(1, S.page), pageCount(l.length, S.per)); return l.slice((S.page - 1) * S.per, S.page * S.per); }
  const turn = (id, attr, label, off) => '<button type="button" class="btn btn-secondary" id="' + id + '" ' + attr + (off ? ' disabled' : '') + '>' + label + '</button>';
  const arrow = (dir, label, off) => '<button type="button" class="bd-pgb ' + dir + '" id="pg-' + dir + '" data-page="' + dir + '" aria-label="' + label + '"' + (off ? ' disabled' : '') + '>' + icon('right') + '</button>';
  function pager(total, mini) {
    if (total <= PER[0]) return '';
    const n = pageCount(total, S.per), info = '<span class="muted" id="pg-info">' + span(S.page, S.per, total) + '</span><span class="sp"></span>';
    if (mini) return '<nav class="bd-pager mini" aria-label="Pages of map reports">' + info + arrow('prev', 'Previous page', S.page <= 1) + arrow('next', 'Next page', S.page >= n) + '</nav>';
    return '<nav class="bd-pager" aria-label="Pages of map reports">' + info
      + '<label class="vh" for="f-per">Reports per page</label><select class="bd-pick" id="f-per">' + PER.map((v) => '<option value="' + v + '"' + (v === S.per ? ' selected' : '') + '>' + v + ' per page</option>').join('') + '</select>'
      + turn('pg-prev', 'data-page="prev"', 'Previous', S.page <= 1) + '<span class="bd-pg-now">Page ' + S.page + ' of ' + n + '</span>' + turn('pg-next', 'data-page="next"', 'Next', S.page >= n) + '</nav>';
  }
  function colPager(st, total) {
    if (total <= COL_PER) return '';
    const at = S.colPage[st], n = pageCount(total, COL_PER);
    return '<nav class="bd-pager col" aria-label="Pages of ' + ST[st][0] + '">' + turn('cp-' + st + '-prev', 'data-colpage="prev" data-col="' + st + '"', 'Previous', at <= 1)
      + '<span class="bd-pg-now">' + span(at, COL_PER, total) + '</span>' + turn('cp-' + st + '-next', 'data-colpage="next" data-col="' + st + '"', 'Next', at >= n) + '</nav>';
  }

  // ---- small pieces
  const cityTag = (r) => '<span class="bd-city">' + icon('pin') + esc(cityName(r.region)) + '</span>';
  const sevPill = (s) => (SEV[s] ? '<span class="bd-sev ' + s + '">' + (s === 'high' ? icon('alert') : '') + SEV[s] + '</span>' : '');
  const stPill = (st) => '<span class="bd-st ' + ST[st][2] + '">' + icon(ST[st][1]) + ST[st][0] + '</span>';
  const photoTag = (r) => (r.photo_count ? '<span class="bd-ph">' + icon('image') + (r.photo_count > 1 ? r.photo_count + ' photos' : 'Photo') + '</span>' : '');
  const about = (r) => esc((isReport(r) ? catName(r) + (r.location ? ', ' + r.location : '') : kindWord(r) + ' ' + r.ref));
  // resolving is a small round tick, named on hover and to a screen reader; a report that is off the map says why instead
  const offText = (r) => '<span class="muted small bd-gone">' + (r.taken_off ? 'Resolved ' + esc(whenDay(r.updated_at)) : 'Not on the map') + '</span>';
  const tick = (r, words) => '<button type="button" class="bd-offi" data-off="' + r.id + '" title="Mark as resolved"' + (words ? '>' + icon('check') + '<span class="vh">Mark as resolved: ' + about(r) + '</span>' : ' aria-label="Mark as resolved: ' + about(r) + '">' + icon('check')) + '</button>';
  const cornerAction = (r) => (r.on_map ? tick(r) : offText(r));
  const detailsBtn = (r) => '<button type="button" class="btn btn-ghost bd-open" data-open="' + r.id + '">Details<span class="vh">: ' + about(r) + '</span></button>';
  const empty = (title, text) => '<div class="state"><span class="big">' + icon(S.tab === 'reports' ? 'report' : 'list') + '</span><p class="lead">' + title + '</p><p class="muted">' + text + '</p>'
    + (filtering() ? '<button type="button" class="btn btn-secondary" data-clear>Clear filters</button>' : '') + '</div>';

  // ---- the frame
  // the top: the same bar and logo as the map, in the same corner, and it leads back to the map; the name of this page under it
  const TOP = '<header class="appbar top bd-app"><a class="brand" href="index.html" title="Back to the map">' + icon('map') + '<span>Accessibility Map</span></a></header>'
    + '<div class="bd-head"><h1 id="bd-h" tabindex="-1">Team dashboard</h1></div>';
  function frame() {
    const exp = (id, label) => '<button type="button" class="bd-expb" id="' + id + '">' + svg('down') + '<span>' + label + '</span></button>';
    root.innerHTML = '<div class="bd">' + TOP
      + '<div class="bd-sub"><div class="bd-tabs" role="tablist" aria-label="What to show" id="bd-tabs"></div><span class="sp"></span>'
      + '<div class="bd-exp" role="group" aria-label="Export what is shown">' + exp('bd-csv', 'Export CSV') + exp('bd-xlsx', 'Export Excel') + '</div></div>'
      + '<div class="bd-bar" id="bd-bar"></div><p class="vh" id="bd-status" role="status" aria-live="polite"></p>'
      + '<main class="bd-mainw"><div class="bd-main" id="bd-main" role="tabpanel" tabindex="-1"></div></main><div id="bd-side-host"></div></div>';
  }
  function gate(title, text, again) {   // no key, a key that was switched off, or nothing could be loaded
    root.innerHTML = '<div class="bd">' + TOP
      + '<main class="bd-mainw"><div class="bd-main"><div class="state"><span class="big">' + icon(again ? 'offline' : 'info') + '</span><p class="lead">' + title + '</p><p class="muted">' + text + '</p>'
      + (again ? '<button type="button" class="btn btn-secondary" id="bd-again">Try again</button>' : '') + '</div></div></main></div>';
    const b = $('#bd-again'); if (b) b.addEventListener('click', load);
  }

  function drawTabs() {
    $('#bd-tabs').innerHTML = [['reports', 'Map reports'], ['feedback', 'App feedback']].map(([id, l]) => '<button type="button" role="tab" class="bd-tab" id="tab-' + id + '" data-tab="' + id + '" aria-selected="' + (S.tab === id) + '" aria-controls="bd-main" tabindex="' + (S.tab === id ? 0 : -1) + '">' + l + '</button>').join('');
    $('#bd-main').setAttribute('aria-labelledby', 'tab-' + S.tab);
  }

  // ---- the filters: search and menus in one row; a filter that is on is tinted, and one button clears them all
  const filtering = () => !!(S.city || S.dates !== 'all' || S.q || (S.tab === 'reports' ? S.sev.length : S.kind.length));
  function countText() {
    const all = rowsOf(S.tab).length, n = visible().length, one = S.tab === 'reports' ? 'report' : 'feedback message';
    return (n === all ? all : n + ' of ' + all) + ' ' + one + (all === 1 ? '' : 's');
  }
  function drawCount() { const c = $('#bd-count'), x = $('#f-clear'); if (c) c.textContent = countText(); if (x) x.hidden = !filtering(); }
  function clearFilters() {
    Object.assign(S, { city: '', dates: 'all', from: '', to: '', okFrom: '', okTo: '', dateErr: null, q: '', sev: [], kind: [] });
    firstPage(); draw('f-q'); say('Filters cleared. ' + countText() + '.');
  }
  function drawBar() {   // one slim row: search, four menus, the count, and List / Map
    const rp = S.tab === 'reports', mapView = rp && S.view === 'map', today = day(Date.now()), bad = S.dateErr ? S.dateErr[0] : '';
    const pick = (id, label, opts, val, on) => '<label class="vh" for="' + id + '">' + label + '</label><select class="bd-pick bd-pill' + (on ? ' on' : '') + '" id="' + id + '">'
      + opts.map(([v, l]) => '<option value="' + esc(v) + '"' + (v === val ? ' selected' : '') + '>' + esc(l) + '</option>').join('') + '</select>';
    const regions = [...new Set(rowsOf(S.tab).map((r) => r.region || '').concat(S.city ? [S.city] : []))].sort((x, y) => cityName(x).localeCompare(cityName(y)));
    const cities = (mapView ? [] : [['', 'All cities']]).concat(regions.map((r) => [r, cityName(r)]));
    const dateIn = (id, label, val, k) => '<label class="bd-pickl" for="' + id + '"><span>' + label + '</span><input type="date" class="bd-pick bd-pill" id="' + id + '" value="' + esc(val) + '" max="' + today + '"' + (bad === k ? ' aria-invalid="true" aria-describedby="f-derr"' : '') + '></label>';
    const sorts = rp ? [['new', 'Newest first'], ['old', 'Oldest first'], ['sev', 'Highest severity first'], ['city', 'City, A to Z']] : [['new', 'Newest first'], ['old', 'Oldest first']];
    if (!sorts.some((x) => x[0] === S.sort)) S.sort = 'new';
    const sevs = [['', 'Any severity'], ['high', 'High'], ['moderate', 'Moderate'], ['low', 'Low']].concat(S.rp.some((r) => !SEV[r.severity]) || S.sev.includes('none') ? [['none', 'N/A']] : []);
    $('#bd-bar').innerHTML = '<div class="bd-filters"><span class="bd-find">' + icon('search') + '<input type="search" class="bd-pick bd-search" id="f-q" placeholder="' + (rp ? 'Search' : 'Search the feedback') + '" aria-label="' + (rp ? 'Search a street, a place or words' : 'Search the feedback') + '" value="' + esc(S.q) + '"></span>'
      + pick('f-city', 'City', cities, mapView ? mapCity() : S.city, mapView || !!S.city)
      + pick('f-dates', 'Dates', [['all', 'Any date'], ['7', 'Last 7 days'], ['30', 'Last 30 days'], ['custom', 'Choose dates']], S.dates, S.dates !== 'all')
      + (S.dates === 'custom' ? '<span class="bd-range" role="group" aria-label="Dates to show">' + dateIn('f-from', 'From', S.from, 'from') + dateIn('f-to', 'To', S.to, 'to') + '</span>' : '')
      + (rp ? pick('f-sev', 'Severity', sevs, S.sev[0] || '', !!S.sev.length) : pick('f-kind', 'Kind', [['', 'Any kind'], ['problem', 'Problems'], ['idea', 'Ideas']], S.kind[0] || '', !!S.kind.length))
      + pick('f-sort', 'Sort', sorts, S.sort, false)
      + '<span class="bd-res"><span class="muted bd-count" id="bd-count">' + countText() + '</span>'
      + '<button type="button" class="btn btn-ghost bd-clear" id="f-clear" aria-label="Clear filters"' + (filtering() ? '' : ' hidden') + '>' + icon('close') + '<span>Clear</span></button></span>'
      + (rp ? '<div class="bd-view" role="group" aria-label="View">' + [['list', 'List', icon('list')], ['map', 'Map', icon('pin')]].map(([v, l, ic]) => '<button type="button" data-view="' + v + '" aria-pressed="' + (S.view === v) + '">' + ic + '<span>' + l + '</span></button>').join('') + '</div>' : '')
      + (S.dateErr ? '<p class="bd-err" id="f-derr" role="alert">' + icon('alert') + '<span>' + esc(S.dateErr[1]) + '</span></p>' : '') + '</div>';
  }

  // ---- Map reports: the list
  function tiles(l) {
    const weekAgo = Date.now() - 7 * 864e5, on = l.filter((r) => r.on_map);
    const tile = (n, label, ic) => '<div class="bd-tile"><b>' + n + '</b><span>' + (ic || '') + label + '</span></div>';
    return '<div class="bd-tiles">' + tile(on.length, 'On the map now') + tile(on.filter((r) => r.severity === 'high').length, 'High', icon('alert'))
      + tile(l.filter((r) => +new Date(r.created_at) >= weekAgo).length, 'New this week') + tile(l.filter((r) => r.taken_off).length, 'Resolved') + '</div>';
  }
  const reportCard = (r, n) => '<li class="bd-card' + (r.on_map ? '' : ' gone') + '" data-row="' + r.id + '"' + (S.open === r.id ? ' data-cur' : '') + '><div class="bd-ct"><span class="bd-k">'
    + (n ? '<span class="bd-num ' + (r.on_map ? r.severity || '' : 'off') + '">' + n + '</span>' : kindIcon(r)) + '<span class="bd-name">' + esc(catName(r)) + '</span>' + sevPill(r.severity) + '</span>' + cornerAction(r) + '</div>'
    + (r.body ? '<p class="bd-t">' + esc(r.body) + '</p>' : '') + (r.location ? '<p class="small bd-w">' + esc(r.location) + '</p>' : '')
    + '<p class="muted small bd-m">' + cityTag(r) + '<span>' + esc(when(r.created_at)) + '</span>' + photoTag(r) + '<span class="sp"></span>' + detailsBtn(r) + '</p></li>';
  function drawList(l) {
    if (!l.length) return tiles(l) + empty(S.rp.length ? 'No reports match' : 'No reports yet', S.rp.length ? 'Nothing fits these filters.' : 'Problems people report on the map show up here.');
    const part = pageOf(l);
    if (!WIDE.matches) return tiles(l) + '<ul class="bd-list">' + part.map((r) => reportCard(r)).join('') + '</ul>' + pager(l.length, true);
    return tiles(l) + '<div class="bd-tw"><table class="bd-table"><caption class="vh">Map reports</caption><thead><tr><th scope="col">Problem</th><th scope="col">Severity</th><th scope="col">Location</th><th scope="col">Reported</th><th scope="col" class="bd-rs">Resolve</th></tr></thead><tbody>'
      + part.map((r) => '<tr data-row="' + r.id + '"' + (S.open === r.id ? ' data-cur' : '') + (r.on_map ? '' : ' class="gone"') + '><td><span class="bd-k">' + kindIcon(r)   // two calm lines; the name is the button that opens the details, and so is a click anywhere on the row
        + '<button type="button" class="bd-open bd-nameb bd-name" data-open="' + r.id + '"><span class="vh">Details: </span>' + esc(catName(r)) + '</button></span>' + (r.body ? '<div class="bd-tt">' + esc(r.body) + '</div>' : '') + '</td>'
        + '<td>' + (SEV[r.severity] ? '<span class="bd-sevd"><i class="bd-dot ' + r.severity + '"></i>' + SEV[r.severity] + '</span>' : '<abbr class="muted bd-na" title="Not available">N/A</abbr>') + '</td>'
        + '<td>' + (r.location ? '<span class="bd-loc">' + esc(r.location) + '</span>' : '') + '<div class="muted small">' + esc(cityName(r.region)) + '</div></td>'
        + '<td>' + esc(when(r.created_at)) + (r.photo_count ? '<div class="muted small">' + photoTag(r) + '</div>' : '') + '</td><td class="bd-rs">' + (r.on_map ? tick(r, true) : offText(r)) + '</td></tr>').join('')
      + '</tbody></table></div>' + pager(l.length);
  }

  // ---- Map reports: the map
  function mapList(l, num) {   // the list beside the map, one page of it; the map itself shows every pin
    return l.length ? '<ul class="bd-list" tabindex="0" aria-label="Reports on this page">' + pageOf(l).map((r) => reportCard(r, num.get(r.id))).join('') + '</ul>' + pager(l.length, true)
      : empty('No reports here', 'Nothing in this city fits these filters.');
  }
  function drawMap(l) {
    let n = 0; const num = new Map(l.filter((r) => r.lat != null && r.lon != null).map((r) => [r.id, ++n]));
    S.mapRows = l; S.mapNum = num;
    return '<div class="bd-split"><div class="bd-splitl" id="bd-splitl">' + mapList(l, num) + '</div>'
      + '<div class="bd-map" id="bd-map" role="application" aria-label="Map of ' + esc(cityName(mapCity())) + ' with a numbered pin for each street problem in the list"></div></div>';
  }
  function redrawRows() {   // a new page: in the map view only the list changes, the map keeps its place
    if (S.tab === 'reports' && S.view === 'map' && $('#bd-splitl')) $('#bd-splitl').innerHTML = mapList(S.mapRows, S.mapNum);
    else drawMain();
  }
  const TILES = 'https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}';
  function leaflet(el, opts) {
    const m = L.map(el, Object.assign({ zoomControl: true, attributionControl: true }, opts || {}));
    L.tileLayer(TILES, { maxZoom: 18, maxNativeZoom: 16, attribution: 'USGS The National Map' }).addTo(m);
    if (m.attributionControl) m.attributionControl.setPrefix(false);
    return m;
  }
  const pinIcon = (n, sev, cur) => L.divIcon({ className: '', html: '<span class="bd-pin ' + (sev || '') + (cur ? ' cur' : '') + '">' + n + '</span>', iconSize: [34, 34], iconAnchor: [17, 17] });
  function mountMap(l) {
    if (S.map) { S.map.remove(); S.map = null; }
    const el = $('#bd-map'); if (!el || !window.L) return;
    const pins = l.filter((r) => r.lat != null && r.lon != null), reg = REG[mapCity()];
    S.map = leaflet(el);
    el.addEventListener('wheel', (e) => { if (!e.ctrlKey && !e.metaKey) e.stopImmediatePropagation(); }, true);
    S.marks = new Map();
    pins.forEach((r, i) => {
      const mk = L.marker([r.lat, r.lon], { icon: pinIcon(i + 1, r.on_map ? r.severity : 'off', S.open === r.id), title: catName(r) + (r.location ? ', ' + r.location : ''), alt: (i + 1) + ': ' + catName(r) + (r.location ? ', ' + r.location : '') + (r.on_map ? '' : ', not on the public map'), keyboard: true }).addTo(S.map);
      mk.on('click', () => {
        const at = Math.floor(l.indexOf(r) / S.per) + 1;   // the card may be on another page of the list
        if (at !== S.page) { S.page = at; redrawRows(); }
        const li = $('.bd-list [data-row="' + r.id + '"]'); if (li) { $$('.bd-list [data-cur]').forEach((x) => x.removeAttribute('data-cur')); li.setAttribute('data-cur', ''); li.scrollIntoView({ block: 'nearest' }); const b = $('.bd-open', li); if (b) b.focus(); } });
      S.marks.set(r.id, mk);
    });
    // open on the city: one report pinned far away would otherwise shrink the rest into a blob (it is still on the map)
    const km = (r) => Math.hypot((r.lat - reg.center[0]) * 111, (r.lon - reg.center[1]) * 111 * Math.cos(reg.center[0] * Math.PI / 180));
    const near = reg ? pins.filter((r) => km(r) <= 30) : [], fit = near.length ? near : pins;
    if (fit.length) S.map.fitBounds(L.latLngBounds(fit.map((r) => [r.lat, r.lon])).pad(0.25), { maxZoom: 16 });
    else if (reg) S.map.setView(reg.center, reg.zoom);
    else S.map.setView([39.5, -84.5], 6);
  }

  // ---- App feedback: the board
  const fbCard = (f) => '<li class="bd-card" data-row="' + f.id + '"' + (S.open === f.id ? ' data-cur' : '') + (WIDE.matches ? ' draggable="true"' : '') + '><div class="bd-ct"><span class="bd-k">' + kindIcon(f) + '<span class="bd-name">' + kindWord(f) + '</span></span>'
    + '<label class="bd-move"><span class="vh">Status of ' + about(f) + '</span><select class="bd-pick bd-st" data-status="' + f.id + '">' + Object.keys(ST).map((s) => '<option value="' + s + '"' + (s === f.status ? ' selected' : '') + '>' + ST[s][0] + '</option>').join('') + '</select></label></div>'
    + '<p class="bd-t clamp">' + esc(f.body) + '</p>' + (f.team_reply ? '<p class="small bd-reply">' + esc(f.team_reply) + '</p>' : '')
    + '<p class="muted small bd-m">' + cityTag(f) + '<span>' + esc(when(f.created_at)) + '</span>' + photoTag(f) + '<span class="sp"></span>' + detailsBtn(f) + '</p></li>';
  function drawBoard(l) {
    if (!S.fb.length) return empty('No feedback yet', 'What testers send from the Feedback button shows up here.');
    if (!l.length) return empty('No feedback matches', 'Nothing fits these filters.');
    const col = (st) => { const all = l.filter((f) => (ST[f.status] ? f.status : 'new') === st); S.colPage[st] = Math.min(Math.max(1, S.colPage[st]), pageCount(all.length, COL_PER));
      const c = all.slice((S.colPage[st] - 1) * COL_PER, S.colPage[st] * COL_PER); return '<section class="bd-col' + (S.col === st ? ' on' : '') + '" data-col="' + st + '" aria-labelledby="c-' + st + '"><h2 id="c-' + st + '" class="bd-ch">' + stPill(st) + '<span class="muted">' + all.length + '</span></h2><ul class="bd-list">' + c.map(fbCard).join('') + '</ul>' + (all.length ? '' : '<p class="muted small bd-none">Nothing here.</p>') + colPager(st, all.length) + '</section>'; };
    const chips = '<div class="bd-seg bd-colpick" role="group" aria-label="Column">' + Object.keys(ST).map((s) => '<button type="button" class="chip" data-colpick="' + s + '" aria-pressed="' + (S.col === s) + '">' + icon('check', 'tick') + '<span>' + ST[s][0] + ' ' + l.filter((f) => f.status === s).length + '</span></button>').join('') + '</div>';
    return chips + '<p class="muted small bd-help">Drag a card to another column, or use its Status menu. The tester sees the new status under their feedback.</p><div class="bd-cols">' + col('new') + col('doing') + col('done') + '</div>';
  }

  function drawMain() {
    const l = visible(), main = $('#bd-main');
    $('.bd').classList.toggle('fit', S.tab === 'reports' && S.view === 'map');   // map view: the page does not scroll, the list does
    if (S.tab === 'feedback') main.innerHTML = drawBoard(l);
    else if (S.view === 'map') { main.innerHTML = drawMap(l); mountMap(l); }
    else { if (S.map) { S.map.remove(); S.map = null; } main.innerHTML = drawList(l); }
    main.classList.toggle('with-side', !!S.open);
  }
  function draw(keep) {   // keep: the id of the control that should have the focus afterwards
    const id = keep === true ? (document.activeElement || {}).id : keep;
    drawTabs(); drawBar(); drawMain();
    if (id) { const n = document.getElementById(id); if (n) n.focus(); }
  }

  // ---- details
  const photos = new Map();   // "kind:id:pos" -> base64 (or '' when there is none)
  async function getPhoto(r, pos) {
    const k = (isReport(r) ? r.kind : 'feedback') + ':' + r.id + ':' + pos;
    if (photos.has(k)) return photos.get(k);
    let b = '';
    if (DEMO) b = demoPhoto(r, pos);
    else b = (await rpc('team_photo', { p_kind: isReport(r) ? r.kind : 'feedback', p_id: r.id, p_position: pos })) || '';
    photos.set(k, b);
    return b;
  }
  function openDetails(id, opener) {
    const r = find(id); if (!r) return;
    S.open = id; S.opener = opener || S.opener; S.photos = null; S.zoom = null; drawZoom();
    const rep = isReport(r), host = $('#bd-side-host');
    const fields = (rep
      ? [['Severity', SEV[r.severity] ? sevPill(r.severity) : 'N/A'], ['Location', esc(r.location || '')], ['City', esc(cityName(r.region))], ['Reported', esc(whenFull(r.created_at))], ['Code', esc(r.ref || '')]]
      : [['<label for="bd-fstatus">Status</label>', '<select class="bd-pick bd-st" id="bd-fstatus">' + Object.keys(ST).map((s) => '<option value="' + s + '"' + (s === (ST[r.status] ? r.status : 'new') ? ' selected' : '') + '>' + ST[s][0] + '</option>').join('') + '</select>'],
        ['City', esc(cityName(r.region))], ['Sent', esc(whenFull(r.created_at))], ['Page', esc((r.page_url || '').replace(/^https?:\/\/[^/]+/, '') + (r.view ? ' (' + r.view + ')' : ''))], ['Device', esc(device(r.user_agent))]]).filter((f) => f[1]);
    const link = rep && r.kind === 'place' && r.link_id ? '<a class="bd-golink" href="index.html?region=' + encodeURIComponent(r.region || '') + '#place=' + encodeURIComponent(r.link_id) + '"><span class="bd-goic">' + icon('map') + '</span><span class="bd-got">Open this place on the map</span>' + icon('right') + '</a>' : '';
    // the top of the pane holds the one main action, as a task pane does: resolve a report, or reopen it
    const top = !rep ? '<span class="muted small">Feedback ' + esc(r.ref) + '</span>'
      : r.on_map ? '<button type="button" class="bd-done" data-off="' + r.id + '" title="Hides it from the public map. Use this when the problem is gone or the report is a mistake.">' + icon('check') + '<span>Mark as resolved</span></button>'
        : r.taken_off ? '<span class="bd-donetag">' + icon('check') + '<span>Resolved ' + esc(whenDay(r.updated_at)) + '</span></span><button type="button" class="btn btn-ghost bd-reopen" data-on="' + r.id + '" title="Shows it on the public map again.">Reopen</button>'
          : '<span class="muted small">Not on the map</span>';
    host.innerHTML = '<div class="bd-pop' + ($('.bd-pop') ? '' : ' in') + '"><div class="bd-side" role="dialog" aria-modal="true" aria-labelledby="bd-side-h"><div class="bd-sh"><div class="bd-shl">' + top + '</div><button type="button" class="btn btn-icon btn-ghost" data-side-close aria-label="Close details">' + icon('close') + '</button></div>'
      + '<div class="bd-sb"><h2 class="bd-title" id="bd-side-h" tabindex="-1">' + esc(rep ? catName(r) : kindWord(r)) + '</h2>'
      + '<dl class="bd-facts">' + fields.map(([k, v]) => '<dt>' + k + '</dt><dd>' + v + '</dd>').join('') + '</dl>'
      + '<div class="bd-sec"><h3 class="bd-lab">Description</h3>' + (r.body ? '<p class="bd-body">' + esc(r.body) + '</p>' : '<p class="bd-body">No words were added.</p>') + '</div>'
      + (r.photo_count ? '<div class="bd-photos" id="bd-photos" aria-live="polite"><span class="muted small">' + icon('spinner', 'spin') + ' Getting the photo</span></div>' : '')
      + (rep && r.lat != null ? '<div class="bd-mini" id="bd-mini" role="img" aria-label="Small map of the spot' + (r.location ? ': ' + esc(r.location) : '') + '"></div>' : '') + link
      + (rep ? '' : '<div class="field"><label for="bd-reply">Reply the tester sees <span class="bd-opt">Optional</span></label><input class="input" id="bd-reply" maxlength="200" value="' + esc(r.team_reply || '') + '" aria-describedby="bd-reply-h"><div class="hint" id="bd-reply-h">One line, shown under their feedback on their device.</div></div>')
      + '<div class="field"><label for="bd-note">Team note <span class="bd-opt">Only the team</span></label><textarea class="textarea" id="bd-note" rows="3" maxlength="2000">' + esc(r.team_notes || '') + '</textarea></div></div>'
      + '<div class="bd-sf"><button type="button" class="btn btn-primary" id="bd-save">Save</button></div></div></div>';
    $$('[data-cur]').forEach((n) => n.removeAttribute('data-cur'));
    $$('[data-row="' + id + '"]').forEach((n) => n.setAttribute('data-cur', ''));
    $('#bd-main').classList.add('with-side');
    $('#bd-side-h').focus();
    if (S.mini) { S.mini.remove(); S.mini = null; }
    if (rep && r.lat != null && window.L) {
      S.mini = leaflet($('#bd-mini'), { zoomControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false, boxZoom: false, keyboard: false, touchZoom: false });
      S.mini.setView([r.lat, r.lon], 16);
      L.marker([r.lat, r.lon], { icon: pinIcon('', r.severity), keyboard: false, interactive: false }).addTo(S.mini);
    }
    if (r.photo_count) {
      Promise.all(Array.from({ length: r.photo_count }, (_, i) => getPhoto(r, i + 1))).then((list) => {
        const box = $('#bd-photos'); if (!box || S.open !== id) return;
        const got = list.filter(Boolean); S.photos = got;
        box.innerHTML = got.length ? got.map((b, i) => '<button type="button" class="bd-pbtn" data-zoom="' + i + '" title="Show bigger"><img alt="Photo ' + (i + 1) + ' of ' + got.length + ' the person added. Show bigger" src="data:image/jpeg;base64,' + b + '"></button>').join('') : '<span class="muted small">The photo is no longer there.</span>';
      }, () => { const box = $('#bd-photos'); if (box) box.innerHTML = '<span class="muted small">The photo could not be loaded.</span>'; });
    }
  }
  // ---- a photo, big: over the whole page; Escape, the X or a click beside the photo closes it, arrows go to the next one
  function drawZoom() {
    let z = $('#bd-zoom');
    if (S.zoom == null || !S.photos || !S.photos[S.zoom]) { if (z) z.remove(); return; }
    const n = S.photos.length, many = n > 1, name = 'Photo ' + (S.zoom + 1) + ' of ' + n;
    if (!z) { z = document.createElement('div'); z.id = 'bd-zoom'; z.className = 'bd-zoom'; z.setAttribute('role', 'dialog'); z.setAttribute('aria-modal', 'true'); $('.bd').appendChild(z); }
    z.setAttribute('aria-label', name);
    z.innerHTML = '<button type="button" class="bd-zb close" data-zoom-close aria-label="Close photo">' + icon('close') + '</button>'
      + (many ? '<button type="button" class="bd-zb prev" data-zoom-step="-1" aria-label="Previous photo">' + icon('right') + '</button>' : '')
      + '<img alt="' + name + ' the person added" src="data:image/jpeg;base64,' + S.photos[S.zoom] + '">'
      + (many ? '<button type="button" class="bd-zb next" data-zoom-step="1" aria-label="Next photo">' + icon('right') + '</button><p class="bd-zn" aria-hidden="true">' + (S.zoom + 1) + ' / ' + n + '</p>' : '');
  }
  function openZoom(i) { S.zoom = i; drawZoom(); const b = $('#bd-zoom [data-zoom-close]'); if (b) b.focus(); }
  function stepZoom(d) {
    const n = S.photos.length; S.zoom = (S.zoom + d + n) % n; drawZoom();
    const b = $('#bd-zoom [data-zoom-step="' + d + '"]'); if (b) b.focus();
    say('Photo ' + (S.zoom + 1) + ' of ' + n + '.');
  }
  function closeZoom() { const i = S.zoom; S.zoom = null; drawZoom(); const b = $('[data-zoom="' + i + '"]'); if (b) b.focus(); }
  function closeDetails() {
    if (!S.open) return;
    const id = S.open; S.open = null; S.photos = null; S.zoom = null; drawZoom();
    if (S.mini) { S.mini.remove(); S.mini = null; }
    $('#bd-side-host').innerHTML = '';
    $('#bd-main').classList.remove('with-side');
    $$('[data-cur]').forEach((n) => n.removeAttribute('data-cur'));
    const back = $('[data-row="' + id + '"] .bd-open') || $('#bd-h');
    if (back) back.focus();
  }

  // ---- changes
  const failed = () => ui.toast('Not saved. Check the connection and try again.');
  async function saveFeedback(id, patch, quiet) {
    const f = S.fb.find((x) => x.id === id); if (!f) return;
    const old = { status: f.status, team_reply: f.team_reply, team_notes: f.team_notes };
    Object.assign(f, patch);
    try {
      if (!DEMO) await rpc('team_feedback_update', { p_id: id, p_status: ST[f.status] ? f.status : 'new', p_reply: f.team_reply || '', p_notes: f.team_notes || '' });
      if (!quiet) say('Saved. ' + kindWord(f) + ' ' + f.ref + ' is ' + ST[f.status][0] + '.');
      return true;
    } catch (e) { Object.assign(f, old); failed(); return false; }
  }
  async function setOnMap(id, on, undo) {
    const r = S.rp.find((x) => x.id === id); if (!r) return;
    const old = { on_map: r.on_map, taken_off: r.taken_off, updated_at: r.updated_at };
    Object.assign(r, { on_map: on && (!r.expires_at || +new Date(r.expires_at) > Date.now()), taken_off: !on, updated_at: new Date().toISOString() });
    try {
      if (!DEMO) await rpc('team_report_update', { p_kind: r.kind, p_id: id, p_on_map: on, p_notes: r.team_notes || '' });
    } catch (e) { Object.assign(r, old); failed(); refresh(id); return; }
    refresh(id);
    say(on ? 'Reopened. It is back on the map.' : 'Marked as resolved. It is hidden from the map.');
    if (!undo) ui.toast(on ? 'Reopened' : 'Marked as resolved', { action: { label: 'Undo', onClick: () => setOnMap(id, !on, true) } });
  }
  function refresh(id) {   // after a change: redraw, and keep the place of the reader
    const side = S.open, focusSide = side && $('#bd-side-host').contains(document.activeElement);
    draw();
    if (side) { openDetails(side); if (!focusSide) { const b = $('[data-row="' + id + '"] .bd-open'); if (b) b.focus(); } }
    else { const b = $('[data-row="' + id + '"] .bd-open'); if (b) b.focus(); }
  }
  async function saveDetails() {
    const r = find(S.open); if (!r) return;
    const note = $('#bd-note').value.trim(), btn = $('#bd-save');
    btn.disabled = true;
    let ok = true;
    if (isReport(r)) {
      const old = r.team_notes; r.team_notes = note;
      try { if (!DEMO) await rpc('team_report_update', { p_kind: r.kind, p_id: r.id, p_on_map: !r.taken_off, p_notes: note }); } catch (e) { r.team_notes = old; ok = false; failed(); }
    } else {
      const st = $('#bd-fstatus');
      ok = await saveFeedback(r.id, { status: st ? st.value : r.status, team_reply: $('#bd-reply').value.trim(), team_notes: note }, true);
    }
    if (btn.isConnected) btn.disabled = false;
    if (ok) { ui.toast('Saved'); say('Saved.'); const id = r.id; draw(); openDetails(id); const s = $('#bd-save'); if (s) s.focus(); }
  }

  // ---- export
  function exportColumns() {
    if (S.tab === 'reports') {
      return [['Code', (r) => r.ref, 11], ['Reported', (r) => stamp(r.created_at), 17], ['City', (r) => cityName(r.region), 14], ['Location', (r) => r.location || '', 26], ['Kind', (r) => (r.kind === 'street' ? 'Street' : 'Place'), 8],
        ['Problem', (r) => catName(r), 24], ['Severity', (r) => SEV[r.severity] || '', 10], ['What they wrote', (r) => r.body || '', 50], ['On the map', (r) => (r.on_map ? 'Yes' : 'No'), 11],
        ['Resolved', (r) => (r.taken_off ? stamp(r.updated_at) : ''), 17], ['Latitude', (r) => (r.lat == null ? '' : r.lat), 11], ['Longitude', (r) => (r.lon == null ? '' : r.lon), 11], ['Team note', (r) => r.team_notes || '', 30]];
    }
    return [['Code', (f) => f.ref, 11], ['Sent', (f) => stamp(f.created_at), 17], ['City', (f) => cityName(f.region), 14], ['Kind', (f) => (f.kind === 'idea' ? 'Idea' : f.kind === 'problem' ? 'Problem' : ''), 9],
      ['What they wrote', (f) => f.body || '', 60], ['Status', (f) => ST[ST[f.status] ? f.status : 'new'][0], 14], ['Reply', (f) => f.team_reply || '', 30], ['Team note', (f) => f.team_notes || '', 30],
      ['Page', (f) => f.page_url || '', 30], ['Device', (f) => device(f.user_agent), 16]];
  }
  const fileName = (ext) => (S.tab === 'reports' ? 'map-reports-' : 'app-feedback-') + day(Date.now()) + '.' + ext;
  function download(blob, name) {
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  }
  function exportCsv() {
    const l = visible(), cols = exportColumns().concat([['Photos', (r) => r.photo_count || 0]]);
    // a cell that starts like a formula would run in a spreadsheet: a leading apostrophe keeps it as words
    const cell = (v) => { let s = String(v == null ? '' : v); if (/^[=+\-@\t\r]/.test(s) && typeof v !== 'number') s = "'" + s; return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const text = [cols.map((c) => cell(c[0])).join(',')].concat(l.map((r) => cols.map((c) => cell(c[1](r))).join(','))).join('\r\n') + '\r\n';
    download(new Blob(['﻿' + text], { type: 'text/csv;charset=utf-8' }), fileName('csv'));
    say('CSV file with ' + l.length + (l.length === 1 ? ' row' : ' rows') + ' saved.');
    return l.length;
  }

  // a small .xlsx writer: one sheet of text and numbers, a bold first row that stays in view, and pictures in the last columns
  const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
  const crc32 = (u) => { let c = 0xFFFFFFFF; for (let i = 0; i < u.length; i++) c = CRC[(c ^ u[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
  function zip(files) {   // [[name, Uint8Array]] -> Blob, stored without compression (the photos are JPEG already)
    const enc = new TextEncoder(), parts = [], dir = []; let off = 0;
    const d = new Date(), time = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1), date = ((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
    files.forEach(([name, data]) => {
      const n = enc.encode(name), crc = crc32(data), h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true); h.setUint16(8, 0, true); h.setUint16(10, time, true); h.setUint16(12, date, true);
      h.setUint32(14, crc, true); h.setUint32(18, data.length, true); h.setUint32(22, data.length, true); h.setUint16(26, n.length, true); h.setUint16(28, 0, true);
      parts.push(new Uint8Array(h.buffer), n, data);
      const c = new DataView(new ArrayBuffer(46));
      c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true); c.setUint16(10, 0, true); c.setUint16(12, time, true); c.setUint16(14, date, true);
      c.setUint32(16, crc, true); c.setUint32(20, data.length, true); c.setUint32(24, data.length, true); c.setUint16(28, n.length, true); c.setUint32(42, off, true);
      dir.push(new Uint8Array(c.buffer), n);
      off += 30 + n.length + data.length;
    });
    const dirSize = dir.reduce((s, p) => s + p.length, 0), e = new DataView(new ArrayBuffer(22));
    e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, dirSize, true); e.setUint32(16, off, true);
    return new Blob(parts.concat(dir, [new Uint8Array(e.buffer)]), { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  }
  const xml = (s) => String(s).replace(/[^\x09\x0A\x0D\x20-퟿-�\u{10000}-\u{10FFFF}]/gu, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const colName = (i) => { let s = ''; for (i += 1; i > 0; i = Math.floor((i - 1) / 26)) s = String.fromCharCode(65 + ((i - 1) % 26)) + s; return s; };
  const b64bytes = (b) => { const s = atob(b), u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i); return u; };
  function forSheet(b) {   // a photo for the sheet: its size, and a smaller copy when it is large (a sheet of full photos gets heavy fast)
    return new Promise((res) => {
      const im = new Image();
      im.onerror = () => res({ b, w: 4, h: 3 });
      im.onload = () => {
        const w = im.naturalWidth, h = im.naturalHeight, k = Math.min(1, 480 / Math.max(w, h));
        if (k === 1) { res({ b, w, h }); return; }
        try {
          const c = document.createElement('canvas'); c.width = Math.round(w * k); c.height = Math.round(h * k);
          c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
          res({ b: c.toDataURL('image/jpeg', 0.78).split(',')[1], w, h });
        } catch (e) { res({ b, w, h }); }
      };
      im.src = 'data:image/jpeg;base64,' + b;
    });
  }
  function xlsx(sheetName, heads, widths, rows, pics) {   // pics: [{row, col, bytes, w, h}] with row and col counted from 0
    const NS = 'http://schemas.openxmlformats.org/', X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n', enc = new TextEncoder();
    const cellXml = (v, r, c, s) => (typeof v === 'number' && isFinite(v) ? '<c r="' + colName(c) + (r + 1) + '" s="' + s + '"><v>' + v + '</v></c>'
      : '<c r="' + colName(c) + (r + 1) + '" s="' + s + '" t="inlineStr"><is><t xml:space="preserve">' + xml(v == null ? '' : v) + '</t></is></c>');
    const tall = new Set(pics.map((p) => p.row));
    const sheet = X + '<worksheet xmlns="' + NS + 'spreadsheetml/2006/main" xmlns:r="' + NS + 'officeDocument/2006/relationships"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
      + '<cols>' + widths.map((w, i) => '<col min="' + (i + 1) + '" max="' + (i + 1) + '" width="' + w + '" customWidth="1"/>').join('') + '</cols><sheetData>'
      + '<row r="1">' + heads.map((h, c) => cellXml(h, 0, c, 1)).join('') + '</row>'
      + rows.map((row, i) => '<row r="' + (i + 2) + '"' + (tall.has(i + 1) ? ' ht="84" customHeight="1"' : '') + '>' + row.map((v, c) => cellXml(v, i + 1, c, 2)).join('') + '</row>').join('')
      + '</sheetData>' + (pics.length ? '<drawing r:id="rId1"/>' : '') + '</worksheet>';
    const EMU = 9525;
    const drawing = X + '<xdr:wsDr xmlns:xdr="' + NS + 'drawingml/2006/spreadsheetDrawing" xmlns:a="' + NS + 'drawingml/2006/main" xmlns:r="' + NS + 'officeDocument/2006/relationships">'
      + pics.map((p, i) => '<xdr:oneCellAnchor><xdr:from><xdr:col>' + p.col + '</xdr:col><xdr:colOff>' + 4 * EMU + '</xdr:colOff><xdr:row>' + p.row + '</xdr:row><xdr:rowOff>' + 4 * EMU + '</xdr:rowOff></xdr:from><xdr:ext cx="' + p.w * EMU + '" cy="' + p.h * EMU + '"/>'
        + '<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="' + (i + 2) + '" name="Photo ' + (i + 1) + '"/><xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr></xdr:nvPicPr><xdr:blipFill><a:blip r:embed="rId' + (i + 1) + '"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill>'
        + '<xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="' + p.w * EMU + '" cy="' + p.h * EMU + '"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic><xdr:clientData/></xdr:oneCellAnchor>').join('') + '</xdr:wsDr>';
    const rel = (id, type, target) => '<Relationship Id="rId' + id + '" Type="' + NS + 'officeDocument/2006/relationships/' + type + '" Target="' + target + '"/>';
    const rels = (list) => X + '<Relationships xmlns="' + NS + 'package/2006/relationships">' + list.join('') + '</Relationships>';
    const files = [
      ['[Content_Types].xml', X + '<Types xmlns="' + NS + 'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="jpeg" ContentType="image/jpeg"/>'
        + '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + (pics.length ? '<Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>' : '') + '</Types>'],
      ['_rels/.rels', rels([rel(1, 'officeDocument', 'xl/workbook.xml')])],
      ['xl/workbook.xml', X + '<workbook xmlns="' + NS + 'spreadsheetml/2006/main" xmlns:r="' + NS + 'officeDocument/2006/relationships"><bookViews><workbookView/></bookViews><sheets><sheet name="' + xml(sheetName) + '" sheetId="1" r:id="rId1"/></sheets></workbook>'],
      ['xl/_rels/workbook.xml.rels', rels([rel(1, 'worksheet', 'worksheets/sheet1.xml'), rel(2, 'styles', 'styles.xml')])],
      ['xl/styles.xml', X + '<styleSheet xmlns="' + NS + 'spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
        + '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        + '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'],
      ['xl/worksheets/sheet1.xml', sheet],
    ];
    if (pics.length) {
      files.push(['xl/worksheets/_rels/sheet1.xml.rels', rels([rel(1, 'drawing', '../drawings/drawing1.xml')])], ['xl/drawings/drawing1.xml', drawing],
        ['xl/drawings/_rels/drawing1.xml.rels', rels(pics.map((p, i) => rel(i + 1, 'image', '../media/image' + (i + 1) + '.jpeg')))]);
      pics.forEach((p, i) => files.push(['xl/media/image' + (i + 1) + '.jpeg', p.bytes]));
    }
    return zip(files.map(([n, v]) => [n, typeof v === 'string' ? enc.encode(v) : v]));
  }
  async function exportXlsx() {
    if (S.busy) return;
    const l = visible(), cols = exportColumns(), btn = $('#bd-xlsx'), label = btn.innerHTML;
    const maxPh = Math.max(1, ...l.map((r) => r.photo_count || 0)), total = l.reduce((s, r) => s + (r.photo_count || 0), 0);
    S.busy = 'xlsx'; btn.disabled = true;
    const pics = []; let done = 0, missing = 0;
    try {
      for (let i = 0; i < l.length; i++) {
        for (let p = 1; p <= (l[i].photo_count || 0); p++) {
          btn.innerHTML = icon('spinner', 'spin') + '<span>Photo ' + (++done) + ' of ' + total + '</span>';
          let b = ''; try { b = await getPhoto(l[i], p); } catch (e) { b = ''; }
          if (!b) { missing++; continue; }
          const im = await forSheet(b), pw = Math.max(20, Math.min(150, Math.round(100 * im.w / im.h)));
          pics.push({ row: i + 1, col: cols.length + p - 1, bytes: b64bytes(im.b), w: pw, h: Math.round(pw * im.h / im.w) });
        }
      }
      const heads = cols.map((c) => c[0]).concat(Array.from({ length: maxPh }, (_, i) => (maxPh > 1 ? 'Photo ' + (i + 1) : 'Photo')));
      const widths = cols.map((c) => c[2]).concat(Array.from({ length: maxPh }, () => 23));
      const rows = l.map((r) => cols.map((c) => c[1](r)).concat(Array.from({ length: maxPh }, () => '')));
      download(xlsx(S.tab === 'reports' ? 'Map reports' : 'App feedback', heads, widths, rows, pics), fileName('xlsx'));
      say('Excel file with ' + l.length + (l.length === 1 ? ' row' : ' rows') + ' and ' + pics.length + (pics.length === 1 ? ' photo' : ' photos') + ' saved.');
      if (missing) ui.toast(missing + (missing === 1 ? ' photo' : ' photos') + ' could not be loaded and ' + (missing === 1 ? 'is' : 'are') + ' not in the file.');
      window.__dashLastExport = { rows: l.length, photos: pics.length };
    } finally { S.busy = ''; btn.disabled = false; btn.innerHTML = label; }
  }

  // ---- events
  function wire() {
    root.addEventListener('click', (e) => {
      const b = e.target.closest('button, a');
      if (!b && e.target.id === 'bd-zoom') { closeZoom(); return; }   // a click beside the big photo
      if (!b && e.target.classList.contains('bd-pop')) { closeDetails(); return; }   // a click beside the pop-up window
      if (b && b.dataset.zoom != null) { openZoom(+b.dataset.zoom); return; }
      if (b && 'zoomClose' in b.dataset) { closeZoom(); return; }
      if (b && b.dataset.zoomStep) { stepZoom(+b.dataset.zoomStep); return; }
      if (!b) {   // a click anywhere on a card opens its details (not on its menu, and not while picking words to copy)
        const card = e.target.closest('.bd-card[data-row], tr[data-row]');
        if (card && !e.target.closest('select, label, input') && !String(window.getSelection()).trim()) openDetails(card.dataset.row, card.querySelector('[data-open]'));
        return;
      }
      if (b.dataset.page) {
        S.page += b.dataset.page === 'next' ? 1 : -1; redrawRows();
        const same = $('#pg-' + b.dataset.page), other = $('#pg-' + (b.dataset.page === 'next' ? 'prev' : 'next'));
        (same && !same.disabled ? same : other).focus(); say('Page ' + S.page + ' of ' + pageCount(visible().length, S.per) + '.'); return;
      }
      if (b.dataset.colpage) {
        const st = b.dataset.col; S.colPage[st] += b.dataset.colpage === 'next' ? 1 : -1; drawMain();
        const same = $('#cp-' + st + '-' + b.dataset.colpage), other = $('#cp-' + st + '-' + (b.dataset.colpage === 'next' ? 'prev' : 'next'));
        (same && !same.disabled ? same : other).focus(); say(ST[st][0] + ', page ' + S.colPage[st] + '.'); return;
      }
      if (b.dataset.tab) { firstPage(); S.tab = b.dataset.tab; closeDetails(); remember(); draw('tab-' + S.tab); return; }
      if (b.dataset.view) { firstPage(); S.view = b.dataset.view; closeDetails(); remember(); draw(); const v = $('[data-view="' + S.view + '"]'); if (v) v.focus(); return; }
      if (b.id === 'f-clear' || b.hasAttribute('data-clear')) { clearFilters(); return; }
      if (b.dataset.colpick) { S.col = b.dataset.colpick; drawMain(); const k = $('[data-colpick="' + S.col + '"]'); if (k) k.focus(); return; }
      if (b.dataset.open) { openDetails(b.dataset.open, b); return; }
      if (b.dataset.off) { setOnMap(b.dataset.off, false); return; }
      if (b.dataset.on) { setOnMap(b.dataset.on, true); return; }
      if (b.hasAttribute('data-side-close')) { closeDetails(); return; }
      if (b.id === 'bd-save') { saveDetails(); return; }
      if (b.id === 'bd-csv') { exportCsv(); return; }
      if (b.id === 'bd-xlsx') { exportXlsx(); }
    });
    root.addEventListener('change', (e) => {
      const t = e.target;
      if (t.id === 'f-per') { S.per = +t.value || PER[0]; S.page = 1; redrawRows(); const n = $('#f-per'); if (n) n.focus(); return; }
      if (/^f-/.test(t.id)) firstPage();   // a new filter or order starts at the first page
      if (t.id === 'f-city') { S.city = t.value; draw('f-city'); }
      else if (t.id === 'f-dates') { S.dates = t.value; S.dateErr = null; if (S.dates === 'custom') { S.from = S.okFrom; S.to = S.okTo; } draw(S.dates === 'custom' ? 'f-from' : 'f-dates'); }
      else if (t.id === 'f-from' || t.id === 'f-to') { checkDates(); draw(t.id); if (S.dateErr) say(S.dateErr[1]); }
      else if (t.id === 'f-sort') { S.sort = t.value; draw('f-sort'); }
      else if (t.id === 'f-sev' || t.id === 'f-kind') { S[t.id.slice(2)] = t.value ? [t.value] : []; draw(t.id); }
      if (/^f-/.test(t.id) && !S.dateErr) say(countText() + '.');
      if (t.dataset.status) { const id = t.dataset.status; saveFeedback(id, { status: t.value }).then(() => { draw(); if (S.open === id) openDetails(id); const s = $('[data-status="' + id + '"]'); if (s) s.focus(); }); }
    });
    root.addEventListener('input', (e) => { if (e.target.id === 'f-q') { firstPage(); S.q = e.target.value.trim(); drawMain(); drawCount(); } });
    root.addEventListener('keydown', (e) => {
      if (S.zoom != null) {   // the big photo is open: its keys come first, and Tab stays inside it
        const many = S.photos && S.photos.length > 1;
        if (e.key === 'Escape') { e.preventDefault(); closeZoom(); }
        else if (many && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) { e.preventDefault(); stepZoom(e.key === 'ArrowRight' ? 1 : -1); }
        else if (e.key === 'Tab') { const f = Array.from(document.querySelectorAll('#bd-zoom button')), i = f.indexOf(document.activeElement); e.preventDefault(); f[(i + (e.shiftKey ? -1 : 1) + f.length) % f.length].focus(); }
        return;
      }
      if (e.key === 'Tab' && S.open && $('.bd-side')) {   // Tab stays inside the pop-up window
        const box = $('.bd-side'), f = Array.from(box.querySelectorAll('button, a[href], input, select, textarea')).filter((x) => !x.disabled && x.offsetParent !== null);
        const a = document.activeElement, first = f[0], last = f[f.length - 1];
        if (!box.contains(a) || (e.shiftKey ? a === first : a === last)) { e.preventDefault(); (e.shiftKey ? last : first).focus(); }
        return;
      }
      if (e.key === 'Escape' && S.open) { e.preventDefault(); closeDetails(); return; }
      const tab = e.target.closest && e.target.closest('[role="tab"]');
      if (tab && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) { e.preventDefault(); firstPage(); S.tab = S.tab === 'reports' ? 'feedback' : 'reports'; closeDetails(); remember(); draw('tab-' + S.tab); }
    });
    // dragging a feedback card to another column
    let dragId = '';
    root.addEventListener('dragstart', (e) => { const li = e.target.closest && e.target.closest('.bd-col .bd-card'); if (!li) return; dragId = li.dataset.row; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', dragId); li.classList.add('drag'); });
    root.addEventListener('dragend', () => { dragId = ''; $$('.bd-col.over, .bd-card.drag').forEach((n) => n.classList.remove('over', 'drag')); });
    root.addEventListener('dragover', (e) => { const c = e.target.closest && e.target.closest('.bd-col'); if (!c || !dragId) return; e.preventDefault(); $$('.bd-col.over').forEach((n) => n !== c && n.classList.remove('over')); c.classList.add('over'); });
    root.addEventListener('drop', (e) => {
      const c = e.target.closest && e.target.closest('.bd-col'); if (!c || !dragId) return;
      e.preventDefault(); const id = dragId, f = S.fb.find((x) => x.id === id); dragId = '';
      if (f && f.status !== c.dataset.col) saveFeedback(id, { status: c.dataset.col }).then(() => { draw(); if (S.open === id) openDetails(id); const s = $('[data-status="' + id + '"]'); if (s) s.focus(); });
      else $$('.bd-col.over, .bd-card.drag').forEach((n) => n.classList.remove('over', 'drag'));
    });
    WIDE.addEventListener('change', () => { if (!S.loading && !S.locked) drawMain(); });
  }

  // ---- made-up rows for ?dashdemo=1
  function demoPhoto(r, pos) {
    const c = document.createElement('canvas'); c.width = 320; c.height = 240;
    const g = c.getContext('2d'); g.fillStyle = ['#DAF0F1', '#E8EFF1', '#FFF3E0'][(pos - 1) % 3]; g.fillRect(0, 0, 320, 240); g.fillStyle = '#07565C'; g.font = '600 20px sans-serif'; g.fillText('Sample photo ' + pos, 24, 44); g.fillText(r.ref, 24, 76);
    return c.toDataURL('image/jpeg', 0.8).split(',')[1];
  }
  function demoData() {
    const ago = (days, h) => new Date(Date.now() - days * 864e5 - (h || 0) * 36e5).toISOString(), id = (n) => '00000000-0000-4000-8000-' + String(n).padStart(12, '0');
    const rep = (n, kind, category, severity, body, location, region, days, extra) => Object.assign({ id: id(n), ref: (n * 7919 + 0x1A2B3C4D).toString(16).slice(0, 8).toUpperCase(), kind, category, severity, body, location, region, created_at: ago(days, n), on_map: true, taken_off: false, photo_count: 0, team_notes: '', lat: null, lon: null, link_id: kind === 'place' ? 'sample-place-' + n : null, expires_at: new Date(Date.now() + (60 - days) * 864e5).toISOString(), updated_at: ago(days, n) }, extra || {});
    S.rp = [
      rep(1, 'street', 'sidewalk_obstructions', 'high', 'Construction fence across the whole sidewalk, no way around.', '6th St at Vine St', 'cincinnati', 0, { lat: 39.1019, lon: -84.5129, photo_count: 2 }),
      rep(2, 'place', 'wrong_info', 'moderate', 'Listed as step-free but there are two steps at the front door.', 'Sample Cafe', 'oxford', 0),
      rep(3, 'street', 'curb_ramps', 'high', 'No curb ramp on the north corner.', 'High St at Poplar St', 'oxford', 1, { lat: 39.5103, lon: -84.7427 }),
      rep(4, 'street', 'water_ponding', 'low', 'Large puddle at the crossing after rain.', 'Elm St at 12th St', 'cincinnati', 2, { lat: 39.1083, lon: -84.5183 }),
      rep(5, 'place', 'blocked_or_broken', 'high', 'The elevator has been out of order all week.', 'Sample Parking Garage', 'cincinnati', 3, { photo_count: 1 }),
      rep(6, 'street', 'audible_signal', 'moderate', 'The crossing signal makes no sound.', 'Main St at 5th St', 'dayton', 4, { lat: 39.7572, lon: -84.1916 }),
      rep(7, 'street', 'sidewalk_repair', 'moderate', 'Broken slab lifted by a tree root.', 'Race St at 14th St', 'cincinnati', 7, { lat: 39.1105, lon: -84.5166, on_map: false, taken_off: true, updated_at: ago(6) }),
    ];
    [['curb_ramps', 'moderate', 'The curb ramp is too steep.', 'Walnut St at 7th St'], ['handrails', 'low', 'Loose handrail on the steps.', 'Main St at 12th St'], ['sidewalk_repair', 'moderate', 'Cracked slabs along the block.', 'Central Pkwy at Elm St'],
      ['street_sign', 'low', 'The sign hangs low over the sidewalk.', 'Plum St at 8th St'], ['traffic_signal', 'high', 'The walk signal never comes on.', 'Liberty St at Vine St'], ['sidewalk_obstructions', 'moderate', 'Scooters left across the sidewalk.', 'Court St at Walnut St'],
      ['water_ponding', 'low', 'Water collects at the curb ramp.', '9th St at Race St']].forEach(([c, sv, body, loc], i) => S.rp.push(rep(8 + i, 'street', c, sv, body, loc, 'cincinnati', 8 + i * 2, { lat: 39.103 + i * 0.0016, lon: -84.512 - (i % 3) * 0.003 })));
    const fb = (n, kind, status, body, region, days, extra) => Object.assign({ id: id(100 + n), ref: (n * 104729 + 0x5E6F7A8B).toString(16).slice(0, 8).toUpperCase(), kind, status, body, region, created_at: ago(days, n), view: 'results', page_url: 'https://example.org/data/map/' + region + '.html', user_agent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1', team_reply: '', team_notes: '', photo_count: 0, updated_at: ago(days, n) }, extra || {});
    S.fb = [
      fb(1, 'problem', 'new', 'The map goes blank when I turn my tablet sideways.', 'cincinnati', 0, { photo_count: 1 }),
      fb(2, 'idea', 'new', 'Let me save a route so I can open it again tomorrow.', 'cincinnati', 0),
      fb(3, 'problem', 'new', 'Search does not find the market unless I type the full name.', 'oxford', 2),
      fb(4, 'problem', 'doing', 'The Send button is hidden behind the keyboard on my phone.', 'cincinnati', 1, { photo_count: 1, team_reply: 'We are fixing the form so it scrolls above the keyboard.' }),
      fb(5, 'idea', 'doing', 'Read the route steps aloud more slowly.', 'dayton', 3),
      fb(6, 'problem', 'done', 'The legend covers the zoom buttons on a small phone.', 'cincinnati', 5, { team_reply: 'Fixed. The legend now opens above the buttons.' }),
      fb(7, 'idea', 'new', 'Show which bus stops have a shelter.', 'cincinnati', 3), fb(8, 'problem', 'new', 'The photo button does nothing on my tablet.', 'dayton', 4),
      fb(9, 'idea', 'new', 'A larger text setting would help me.', 'oxford', 6), fb(10, 'problem', 'new', 'The route line is hard to see in dark mode.', 'cincinnati', 7),
    ];
  }

  // ---- start
  async function load() {
    if (DEMO) { demoData(); S.loading = false; frame(); draw(); return; }
    if (!CFG || !KEY) { S.locked = true; gate('This page is for the team', 'Open your team link on this device once. After that, this address works here.'); return; }
    gate('Getting the reports', 'One moment.');
    try {
      const [fb, rp] = await Promise.all([rpc('team_feedback_list'), rpc('team_reports_list')]);
      S.fb = fb || []; S.rp = rp || []; S.loading = false; S.locked = false;
      frame(); draw();
    } catch (e) {
      if (e.off) { S.locked = true; gate('This team link is switched off', 'Ask for a new team link for this device.'); }
      else gate('The reports could not be loaded', 'Check the connection and try again.', true);
    }
  }
  wire();
  load();
  window.AtlasDashboard = { S, visible, exportCsv, exportXlsx, xlsx, DEMO };
})();
