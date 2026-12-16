/* Street spot reports, helpers (D-134). The screens are part of the Rate or report form (report.js): this file holds what a
   street spot needs: its categories, the street name from the walking network, the typed-corner search, photo shrinking and
   the call to Supabase. Exposes window.AtlasStreet.
   With ?streetdemo=1 in the page address nothing is sent: the report is kept on this device only.
   Talks to Supabase through submit_street_report (supabase/street_reports.sql). */
(function () {
  'use strict';
  const CFG = window.__RATECFG || null;
  const DEMO = /[?&]streetdemo=1/.test(location.search);
  const STREET_REGIONS = ['cincinnati', 'oxford'];   // supabase/street_reports.sql allows only these

  // the City of Cincinnati 311 categories (the code is what the database stores). QUICK are the four most reported ones:
  // code, a short word, the words in the list. MORE: code, the City's name for it (kept for the team's lists), the words in the list.
  const QUICK = [
    ['curb_ramps', 'Curb ramp', 'Curb ramp broken or missing'],
    ['sidewalk_repair', 'Sidewalk', 'Sidewalk cracked or uneven'],
    ['sidewalk_obstructions', 'Blocked', 'Sidewalk blocked'],
    ['audible_signal', 'Crossing', 'Crossing signal broken'],
  ];
  const MORE = [
    ['handrails', 'Handrails, repair', 'Handrail'], ['public_wall', 'Wall, Public', 'Public wall'], ['water_ponding', 'Water ponding', 'Water ponding'],
    ['signal_timing', 'Signal Timing Request', 'Signal timing'], ['traffic_signal', 'Traffic Signal, New or Change', 'Traffic signal'],
    ['accessible_parking_sign', 'Sign, accessible parking', 'Accessible parking sign'], ['street_sign', 'Street sign, New/Change', 'Street sign'], ['streetcar', 'Streetcar, accessibility issue', 'Streetcar'],
    ['accessibility_complaint', 'Accessibility Complaint', 'Accessibility complaint'], ['reasonable_accommodation', 'Reasonable Accommodation Request', 'Accommodation request'],
    ['trash_cart_exemption', 'Trash cart - Exemption', 'Trash cart exemption'], ['trash_cart_pickup', 'Trash cart - Pickup Service', 'Trash cart pickup'],
  ];
  // the "What is wrong?" dropdown lists all sixteen under these headings (the City app's own groups; signs, parking and the streetcar share one)
  const GROUPS = [
    ['Ramps and sidewalks', ['curb_ramps', 'sidewalk_repair', 'sidewalk_obstructions', 'handrails', 'public_wall', 'water_ponding']],
    ['Crossings and signals', ['audible_signal', 'signal_timing', 'traffic_signal']],
    ['Signs, parking and transit', ['accessible_parking_sign', 'street_sign', 'streetcar']],
    ['People and services', ['accessibility_complaint', 'reasonable_accommodation', 'trash_cart_exemption', 'trash_cart_pickup']],
  ];
  // a small line picture for each type, in the foundation's style; "@name" is one the foundation sprite already has
  const ICON = {
    curb_ramps: '<path d="M3 19h18M3 19l11-9h7"/><path d="M14 10V5"/>',
    sidewalk_repair: '<circle cx="13" cy="4.5" r="1.8"/><path d="M12 8l-3 5 3 2v5M12 8l3 3 3 1M9 13l-2 4"/>',
    sidewalk_obstructions: '<circle cx="12" cy="12" r="9"/><path d="M5.6 5.6l12.8 12.8"/>',
    handrails: '<path d="M4 19V9a3 3 0 013-3h2M4 13l13-6M17 19V7M10.5 19v-9"/>',
    public_wall: '<rect x="3" y="6" width="18" height="12" rx="1"/><path d="M3 12h18M9 6v6M15 12v6"/>',
    water_ponding: '<path d="M12 3s6 6.2 6 10.5a6 6 0 01-12 0C6 9.2 12 3 12 3z"/>',
    audible_signal: '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 9a4 4 0 010 6"/>',
    signal_timing: '@clock',
    traffic_signal: '<rect x="8" y="2.5" width="8" height="19" rx="3"/><circle cx="12" cy="7.5" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="12" cy="16.5" r="1.3"/>',
    accessible_parking_sign: '@parking',
    street_sign: '<path d="M12 3v18M5 6h11l3 2.5-3 2.5H5z"/>',
    streetcar: '<rect x="5" y="5" width="14" height="12" rx="3"/><path d="M5 11h14M9 20l1.5-3M15 20l-1.5-3M10 2.5l2 2.5 2-2.5"/>',
    accessibility_complaint: '<circle cx="15" cy="4.5" r="1.4"/><path d="M17.5 19l1-6.5-5.5.8M6 8.5l3-3 5 3-2.3 3.7M4.4 14.6a5 5 0 006.8 5.9M13.6 17.4a5 5 0 00-6.8-5.9"/>',
    reasonable_accommodation: '<path d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
    trash_cart_exemption: '@trash', trash_cart_pickup: '@trash',
  };
  const typeIcon = (c) => { const d = ICON[c] || ''; return d[0] === '@' ? atlas.ui.icon(d.slice(1)) : '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + d + '</svg>'; };
  // how severe: the code the database and the routes keep, and the word the form shows (D-139). High is "can't get past".
  const SEVERITY = [['annoying', 'Low'], ['hard', 'Moderate'], ['blocked', 'High']];
  const NAMEOF = {}, LABEL = {};   // the name kept with a sent report, and the words in the dropdown
  QUICK.forEach((q) => { NAMEOF[q[0]] = q[2]; LABEL[q[0]] = q[2]; });
  MORE.forEach((q) => { NAMEOF[q[0]] = q[1]; LABEL[q[0]] = q[2]; });
  const ok = (region) => STREET_REGIONS.includes(region);
  const viewOf = (region) => { const v = ((window.__MAPCFG || {}).view || {})[region]; return v ? { c: v[0], z: v[1] } : { c: [39.103, -84.512], z: 14 }; };

  // ---- the street name: from the walking network the routes use (no outside service)
  const graphs = {};
  function core() {
    if (!window.AtlasRoutingCore && window.__ROUTECORE) { try { (0, eval)(window.__ROUTECORE); } catch (e) { /* no routing core */ } }
    return window.AtlasRoutingCore || null;
  }
  function graph(region) {
    if (graphs[region]) return graphs[region];
    const C = core();
    const base = (((window.__MAPCFG || {}).routing || {}).base) || 'routing/';
    graphs[region] = C ? fetch(new URL(base + region + '.graph.json', location.href).href)
      .then((r) => { if (!r.ok) throw new Error('no graph'); return r.json(); })
      .then((j) => ({ G: C.loadGraph(j), C, id: j.id })) : Promise.reject(new Error('no routing core'));
    graphs[region].catch(() => { delete graphs[region]; });
    return graphs[region];
  }
  const cleanName = (n) => String(n || '').replace(/^the\s+(.+?)\s+sidewalk$/i, '$1').trim();
  // names of the streets that meet at the nearest network point: "A at B", "A", or a plain fallback
  function labelFor(G, C, lat, lon) {
    const s = C.snap(G, lat, lon, 60);
    if (!s) return { label: 'No mapped street within 60 m', node: null };
    const count = {};
    for (let k = G.adjStart[s.node]; k < G.adjStart[s.node + 1]; k++) {
      const n = cleanName(G.names[G.nameIdx[G.adjEdge[k]]]);
      if (n) count[n] = (count[n] || 0) + 1;
    }
    const names = Object.keys(count).sort((a, b) => count[b] - count[a]).slice(0, 2);
    return { label: names.length > 1 ? names[0] + ' at ' + names[1] : names.length ? names[0] : 'Unnamed path', node: s.node };
  }
  async function spotAt(region, lat, lon) {
    try { const { G, C, id } = await graph(region), r = labelFor(G, C, lat, lon); return { label: r.label, node: r.node, graphId: id }; }
    catch (e) { return { label: 'Pinned spot', node: null, graphId: null }; }
  }

  // ---- typed street or corner: matched against the street names of the same walking network
  const ABBR = { st: 'street', str: 'street', ave: 'avenue', av: 'avenue', rd: 'road', dr: 'drive', blvd: 'boulevard', ln: 'lane', ct: 'court', pl: 'place', pkwy: 'parkway', hwy: 'highway', cir: 'circle', n: 'north', s: 'south', e: 'east', w: 'west' };
  const norm = (t) => String(t).toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').split(/\s+/).filter(Boolean).map((w) => ABBR[w] || w);
  function streetIndex(G) {
    if (G._streets) return G._streets;
    const byName = new Map();
    const add = (n, node) => { let r = byName.get(n); if (!r) { r = { tokens: norm(n), nodes: new Set() }; byName.set(n, r); } r.nodes.add(node); };
    for (let e = 0; e < G.u.length; e++) { const n = cleanName(G.names[G.nameIdx[e]]); if (n) { add(n, G.u[e]); add(n, G.v[e]); } }
    G._streets = byName;
    return byName;
  }
  const namesMatching = (idx, term) => {
    const q = norm(term); if (!q.length) return [];
    const out = [];
    idx.forEach((r, name) => { if (q.every((w) => r.tokens.some((t) => t.startsWith(w)))) out.push(name); });
    return out.sort((a, b) => a.length - b.length).slice(0, 12);
  };
  // up to five spots: corners of two streets, or the spot on one street nearest to `near`
  function findSpotsIn(G, query, near) {
    const idx = streetIndex(G), terms = String(query).split(/\s*(?:&|\band\b|\bat\b|\/|,|\+)\s*/i).map((t) => t.trim()).filter(Boolean).slice(0, 2);
    if (!terms.length) return [];
    const d2 = (n) => { const dy = G.latDeg[n] - near[0], dx = (G.lonDeg[n] - near[1]) * Math.cos(near[0] * Math.PI / 180); return dx * dx + dy * dy; };
    const best = new Map();   // one spot per label: the nearest one
    const push = (label, node) => { const d = d2(node), cur = best.get(label); if (!cur || d < cur.d) best.set(label, { label, node, d }); };
    const A = namesMatching(idx, terms[0]);
    if (terms.length === 2) {
      const B = namesMatching(idx, terms[1]);
      A.forEach((a) => B.forEach((b) => { if (a === b) return; idx.get(a).nodes.forEach((n) => { if (idx.get(b).nodes.has(n)) push(a + ' at ' + b, n); }); }));
    } else {
      A.forEach((a) => { let bn = -1, bd = Infinity; idx.get(a).nodes.forEach((n) => { const d = d2(n); if (d < bd) { bd = d; bn = n; } }); if (bn >= 0) push(a, bn); });
    }
    return Array.from(best.values()).sort((a, b) => a.d - b.d).slice(0, 5).map((f) => ({ label: f.label, lat: G.latDeg[f.node], lon: G.lonDeg[f.node], node: f.node }));
  }
  async function findSpots(region, query, near) { const { G } = await graph(region); return findSpotsIn(G, query, near); }

  // ---- typed coordinates: "39.1031, -84.5120", "39.1031 N 84.5120 W", degrees and minutes, degrees minutes seconds, or a
  // map link that holds a pair. Returns { lat, lon, hemi } or null; `hemi` says the text named north/south and east/west.
  function parseCoords(text) {
    let t = String(text || '').replace(/[−–—]/g, '-').trim();
    if (!t) return null;
    if (/^https?:/i.test(t)) { const m = t.match(/(-?\d{1,2}\.\d+)\s*(?:,|%2C)\s*(-?\d{1,3}\.\d+)/i); if (!m) return null; t = m[1] + ', ' + m[2]; }
    t = t.replace(/\b(latitude|longitude|lat|lon|lng|long|deg)\b\.?:?/gi, ' ');
    const hemi = (t.match(/[NSEW]/gi) || []).map((h) => h.toUpperCase());
    if (/[a-z]/i.test(t.replace(/[NSEW]/gi, ''))) return null;   // other words: a street name, not numbers
    const nums = (t.match(/-?\d+(?:\.\d+)?/g) || []).map(Number);
    if (![2, 4, 6].includes(nums.length) || hemi.length === 1 || hemi.length > 2) return null;
    const half = nums.length / 2;
    // degrees, then minutes and seconds if given; minutes and seconds must be 0 to 59 and carry no sign of their own
    const deg = (a) => { if (a.slice(1).some((x) => x < 0 || x >= 60)) return NaN; const v = Math.abs(a[0]) + (a[1] || 0) / 60 + (a[2] || 0) / 3600; return a[0] < 0 ? -v : v; };
    let lat = deg(nums.slice(0, half)), lon = deg(nums.slice(half));
    const swap = () => { const x = lat; lat = lon; lon = x; };
    if (hemi.length === 2) {
      const ns = (h) => h === 'N' || h === 'S';
      if (ns(hemi[0]) === ns(hemi[1])) return null;
      if (!ns(hemi[0])) { swap(); hemi.reverse(); }   // "84.51 W, 39.10 N"
      lat = Math.abs(lat) * (hemi[0] === 'S' ? -1 : 1); lon = Math.abs(lon) * (hemi[1] === 'W' ? -1 : 1);
    } else if (Math.abs(lat) > 90 && Math.abs(lon) <= 90) swap();   // longitude first
    if (!isFinite(lat) || !isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
    return { lat, lon, hemi: hemi.length === 2 };
  }
  // is the point on this city's map? The walking network's own extent plus about 500 m; null when the network cannot be read
  async function inArea(region, lat, lon) {
    try {
      const { G } = await graph(region);
      if (!G._box) { let s = 90, n = -90, w = 180, e = -180; for (let k = 0; k < G.latDeg.length; k++) { const y = G.latDeg[k], x = G.lonDeg[k]; if (y < s) s = y; if (y > n) n = y; if (x < w) w = x; if (x > e) e = x; } G._box = [s - 0.005, n + 0.005, w - 0.006, e + 0.006]; }
      const b = G._box;
      return lat >= b[0] && lat <= b[1] && lon >= b[2] && lon <= b[3];
    } catch (e) { return null; }
  }

  // ---- photos (same shrinking as the place report: JPEG, no metadata, at most 200 KB)
  async function shrinkPhoto(file) {
    if (!/^image\//.test(file.type) && !/\.(jpe?g|png|webp|gif|heic|heif)$/i.test(file.name)) throw new Error('That file is not a photo.');
    let bmp;
    try { bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }); }
    catch (e) { bmp = await new Promise((ok2, no) => { const im = new Image(); im.onload = () => ok2(im); im.onerror = () => no(new Error('This photo format cannot be used here. Try a JPEG or PNG.')); im.src = URL.createObjectURL(file); }); }
    const W = bmp.width || bmp.naturalWidth, H = bmp.height || bmp.naturalHeight;
    for (const max of [1280, 960, 720]) {
      const k = Math.min(1, max / Math.max(W, H)), cv = document.createElement('canvas');
      cv.width = Math.max(1, Math.round(W * k)); cv.height = Math.max(1, Math.round(H * k));
      const g = cv.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height); g.drawImage(bmp, 0, 0, cv.width, cv.height);
      for (const q of [0.75, 0.6, 0.45, 0.35]) {   // re-encoding drops every kind of metadata, including GPS position
        const blob = await new Promise((r) => cv.toBlob(r, 'image/jpeg', q));
        if (blob && blob.size <= 200000) return blob;
      }
    }
    throw new Error('Photo too large. Try a smaller one.');
  }
  const b64 = (blob) => new Promise((ok2, no) => { const f = new FileReader(); f.onload = () => ok2(String(f.result).split(',')[1]); f.onerror = no; f.readAsDataURL(blob); });

  // ---- sending
  const hdr = (extra) => Object.assign({ apikey: CFG ? CFG.key : '' }, CFG && CFG.key.startsWith('eyJ') ? { Authorization: 'Bearer ' + CFG.key } : {}, extra || {});
  async function readError(r) { let t = ''; try { t = (await r.json()).message || ''; } catch (x) { /* not json */ } return t || 'the server said ' + r.status; }
  const mineKey = 'atlas-my-street-reports';
  const remember = (rec) => { try { const l = JSON.parse(localStorage.getItem(mineKey) || '[]'); l.unshift(rec); localStorage.setItem(mineKey, JSON.stringify(l.slice(0, 100))); } catch (e) { /* storage off */ } };
  // r: {id, device, region, category, severity, spot:{lat,lon,source,accuracy,label,node,graphId}, note, photos:[Blob]} -> the code to show
  async function submit(r) {
    const photos = await Promise.all((r.photos || []).map(b64)), s = r.spot;
    const body = {
      p_report_id: r.id, p_device_id: r.device, p_category: r.category, p_severity: r.severity || 'hard',
      p_lat: s.lat, p_lon: s.lon, p_region: r.region, p_street_label: s.label || null, p_location_source: s.source || 'tapped',
      p_accuracy_m: s.accuracy == null ? null : Math.round(s.accuracy), p_note: (r.note || '').trim() || null, p_photos_b64: photos.length ? photos : null,
      p_node_id: s.node == null ? null : s.node, p_graph_id: s.graphId || null, p_page_url: location.href.split('#')[0].slice(0, 300), p_user_agent: (navigator.userAgent || '').slice(0, 300), p_website: '',
    };
    let ref;
    if (DEMO) { await new Promise((res) => setTimeout(res, 500)); ref = r.id.slice(0, 8).toUpperCase(); }
    else {
      if (!CFG) throw new Error('404 no database');
      const resp = await fetch(CFG.url + '/rest/v1/rpc/submit_street_report', { method: 'POST', headers: hdr({ 'Content-Type': 'application/json' }), body: JSON.stringify(body) });
      if (!resp.ok) throw new Error(await readError(resp));
      ref = String(await resp.json());
    }
    remember({ id: r.id, ref, category: r.category, label: s.label, lat: s.lat, lon: s.lon, photos: photos.length, demo: DEMO || undefined, ts: Date.now() });
    return ref;
  }
  const friendly = (msg, offline) => offline ? 'You are offline. Your report is still here: try again when you are back online.'
    : /Could not find the function|404/i.test(msg) ? 'Street reports are not switched on yet. The team still needs to run supabase/street_reports.sql.'
    : /Too many reports/i.test(msg) ? 'Too many reports from this device today. Please try again tomorrow.'
    : /very busy/i.test(msg) ? 'The report form is very busy right now. Please try again in an hour.'
    : /not open for this city/i.test(msg) ? 'Street reports are not open for this city yet.'
    : /photo/i.test(msg) ? msg : 'The report was not sent (' + msg + '). Your answers are still here: try again.';

  window.AtlasStreet = { QUICK, MORE, GROUPS, LABEL, typeIcon, SEVERITY, NAMEOF, STREET_REGIONS, DEMO, ok, viewOf, spotAt, labelFor, findSpots, findSpotsIn, parseCoords, inArea, cleanName, shrinkPhoto, b64, submit, friendly };
})();
