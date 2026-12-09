/* Rate or report (session B2): the one-screen form, built on the B0 foundation. Plain ES2019.
   Needs: window.__RATECFG {url, key} (public Supabase values) or null; atlas events and atlas.ui from the foundation.
   Optional: window.__MAPDATA (places for "Change place"), window.atlasRegion() (the region the page is showing).
   Opens from the event atlas:open-report {placeId, region}. Two separate calls: submit_rating and submit_problem_report;
   a part that saved is never sent again. Everything that is kept stays in this browser: draft, ids, "my reports". */
(function () {
  'use strict';
  const CFG = window.__RATECFG || null, ui = atlas.ui, icon = ui.icon, esc = ui.esc;
  const $ = (s, r) => (r || document).querySelector(s);
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } },
  };
  const json = (k, d) => { try { return JSON.parse(store.get(k)) || d; } catch (e) { return d; } };
  const newId = () => (crypto.randomUUID ? crypto.randomUUID() : '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c) => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16)));
  let DEVICE = store.get('atlas-device');
  if (!DEVICE) { DEVICE = newId(); store.set('atlas-device', DEVICE); }
  const RATING_REGIONS = ['cincinnati', 'oxford'];   // ratings.sql allows only these (owner decision: not widened yet)
  const CITY = {};   // short city names come from the catalog of cities the page was built with
  (window.__REGIONS || []).forEach((r) => { CITY[r.id] = r.short; });
  const STAR_WORDS = ['', 'Not accessible', 'Hard to use', 'Usable with effort', 'Mostly accessible', 'Fully accessible'];
  const PARTS = [['entrance', 'Entrance'], ['restroom', 'Restroom'], ['parking', 'Parking'], ['inside', 'Inside']];
  const WHO = [['wheelchair', 'Wheelchair'], ['mobility_aid', 'Cane or walker'], ['blind_low_vision', 'Blind or low vision'], ['deaf_hoh', 'Deaf or hard of hearing'], ['companion', 'Companion'], ['other', 'Other'], ['none', 'None']];
  // chip -> database category (Blocked and Broken lift both send blocked_or_broken)
  const PROBLEMS = [['blocked', 'Blocked', 'blocked_or_broken', 'alert'], ['lift', 'Broken lift', 'blocked_or_broken', 'door'], ['wrong', 'Wrong info', 'wrong_info', 'info'], ['other', 'Other', 'other', 'plus']];
  const LEVELS = [['low', 'Low'], ['moderate', 'Moderate'], ['high', 'High']];   // how severe a problem at a place is (a street spot has its own list in street.js)
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const BADGE = { accessible: 'yes', partial: 'partial', not_accessible: 'no', unknown: 'unknown' };
  const WORD = { yes: 'Accessible', partial: 'Partly accessible', no: 'Not accessible', unknown: 'Not known' };
  const LAYER = { culture: 'Museum', park: 'Park', restroom: 'Restroom', adaptive_recreation: 'Recreation', lodging: 'Lodging', event: 'Event venue', building: 'Building', food_drink: 'Food and drink', service: 'Shop', trail: 'Trail' };

  // ---- places for "Change place"
  const PLACES = [];
  for (const region of Object.keys(window.__MAPDATA || {})) {
    for (const f of window.__MAPDATA[region].features) {
      const p = f.properties;
      if (p.layer === 'event') continue;
      const c = f.geometry.type === 'Point' ? [f.geometry.coordinates[1], f.geometry.coordinates[0]] : null;
      PLACES.push({ id: p.link_id, name: p.name, region: p.region || region, rating: BADGE[p.access_rating] || 'unknown', layer: LAYER[p.layer] || 'Place', pt: c });
    }
  }
  const placeById = (id) => PLACES.find((p) => p.id === id) || null;
  // pages without the map's data (the chat page) hand over their places after they load
  function setPlaces(list) { PLACES.length = 0; list.forEach((p) => PLACES.push(p)); }
  const currentRegion = () => (window.atlasRegion && window.atlasRegion()) || Object.keys(window.__MAPDATA || {})[0] || null;

  // ---- state
  let R = null, root = null, opener = null, lastTab = null, held = [];
  const fresh = () => ({ view: 'form', place: null, noPlace: false, stars: 0, parts: {}, visit: '', who: '', problem: '', sev: '', comment: '', contact: '', photo: null, photoUrl: null, photoMsg: '', photoErr: '', openMore: false, openExtra: false, spot: null, whereOpen: false, whatOpen: false, wEdit: false, sTouched: false, mapOpen: false, wq: '', here: null, sCat: '', sSev: 'hard', sNote: '', sPhotos: [], sOpen: false, sId: newId(), sBusy: false, typedOpen: false, tq: '', tres: null, coordOpen: false, cq: '', cErr: '', cBusy: false, cNew: false, pop: null, sErr: '', errors: [], banner: null, busy: false, sent: { rating: false, problem: false }, ids: { problem: newId() }, ref: null, limit: { rating: false, problem: false }, existing: null, outcome: null, prev: 'form', deleted: false });
  const draftKey = () => 'atlas-report-draft-v2-' + (R.noPlace ? 'map' : R.place ? R.place.id : 'none');
  const saveDraft = () => store.set(draftKey(), JSON.stringify({ stars: R.stars, parts: R.parts, visit: R.visit, who: R.who, problem: R.problem, sev: R.sev, comment: R.comment, contact: R.contact, pid: R.ids.problem }));
  const rated = (id) => json('atlas-rated-' + id, null);
  const mine = () => json('atlas-my-reports', []);
  const setMine = (l) => store.set('atlas-my-reports', JSON.stringify(l.slice(0, 100)));
  const rateable = () => !R.noPlace && R.place && RATING_REGIONS.includes(R.place.region);
  const region = () => (R.place ? R.place.region : currentRegion());
  const wantRating = () => rateable() && R.stars > 0 && !R.sent.rating && !R.limit.rating;
  const wantProblem = () => !!R.problem && !R.sent.problem;
  const limit = () => (R.stars > 0 ? 500 : 1000);

  // ---- open and close
  function open(ctx, op) {
    if (root) return;
    opener = op || document.activeElement;
    R = fresh();
    const place = ctx && ctx.placeId ? placeById(ctx.placeId) : null;
    if (place) R.place = place;
    else if (ctx && ctx.text && !ctx.placeId) R.noPlace = true;   // a problem with an answer is about the assistant, not one place
    else if (ctx && ctx.placeId) R.place = { id: ctx.placeId, name: ctx.name || 'this place', region: ctx.region || currentRegion(), rating: 'unknown', layer: 'Place' };
    else R.noPlace = false;
    const ex = R.place && rated(R.place.id);
    if (ex && ex.overall) { R.existing = ex; R.stars = ex.overall; R.parts = { entrance: ex.entrance, restroom: ex.restroom, parking: ex.parking, inside: ex.inside }; R.visit = ex.visited || ''; R.who = ex.profile || ''; R.comment = ex.comment || ''; R.banner = { kind: 'info', icon: 'check', text: 'You rated this place ' + ex.overall + ' of 5. You can change it.' }; }
    const d = json(draftKey(), null);
    if (d && !ex) { R.stars = d.stars || 0; R.parts = d.parts || {}; R.visit = d.visit || ''; R.who = d.who || ''; R.problem = d.problem || ''; R.sev = d.sev || ''; R.comment = d.comment || ''; R.contact = d.contact || ''; if (d.pid) R.ids.problem = d.pid; R.openMore = Object.values(R.parts).some(Boolean) || !!R.visit || !!R.who; R.openExtra = !!(R.comment || R.contact); }
    else if (d && ex) { R.problem = d.problem || ''; R.sev = d.sev || ''; R.contact = d.contact || ''; if (d.pid) R.ids.problem = d.pid; }
    if (ctx && ctx.text) { R.comment = String(ctx.text).slice(0, 500); R.openExtra = true; }
    if (ctx && ctx.stars >= 1 && ctx.stars <= 5 && !ex) R.stars = ctx.stars | 0;                       // from the stars on the place card
    if (ctx && ctx.problem && PROBLEMS.some((p) => p[0] === ctx.problem)) R.problem = ctx.problem;     // from a problem chip on the place card
    const sent = mine().find((m) => m.k === 'problem' && m.id === R.ids.problem);
    if (sent) { R.sent.problem = true; R.ref = sent.ref; R.banner = { kind: 'info', icon: 'check', text: 'Already sent. Your code is ' + sent.ref + '.', action: ['See my report', 'mine'] }; }
    root = document.createElement('div');
    root.className = 'ax rp';
    root.setAttribute('role', 'dialog'); root.setAttribute('aria-modal', 'true'); root.setAttribute('aria-labelledby', 'rp-title');
    document.body.appendChild(root);
    held = [];
    // a page can name what to freeze with data-rp-inert (the chat page keeps its tab bar usable); else every other child of <body>
    const marked = [...document.querySelectorAll('[data-rp-inert]')];
    (marked.length ? marked : [...document.body.children].filter((c) => c !== root && !c.classList.contains('only-phone') && !c.classList.contains('portal') && c.id !== 'live' && c.tagName !== 'SCRIPT')).forEach((c) => { if (!c.inert) { c.inert = true; held.push(c); } });
    lastTab = $('.tabbar .tab[aria-current="page"]');
    ui.setTab('report');
    document.addEventListener('keydown', onKey, true);
    render(null, true);
    probe();
    if (ctx && ctx.startSpot && spotOk()) locate();
  }
  function close(opts) {
    if (!root) return;
    document.removeEventListener('keydown', onKey, true);
    if (R.photoUrl) URL.revokeObjectURL(R.photoUrl);
    (R.sPhotos || []).forEach((x) => URL.revokeObjectURL(x.url)); closeMap();
    root.remove(); root = null;
    held.forEach((c) => { c.inert = false; }); held = [];
    ui.setTab(lastTab ? lastTab.getAttribute('data-tab') : 'map');
    if (!(opts && opts.noFocus) && opener && document.contains(opener)) opener.focus();
    R = null;
  }
  function onKey(e) {
    if (document.querySelector('.sheet.modal')) return;   // a sheet on top handles its own keys
    if (e.key === 'Escape' && R && R.whatOpen) { e.preventDefault(); R.whatOpen = false; render('[data-what]'); return; }
    if (e.key === 'Escape' && R && R.whereOpen) { e.preventDefault(); R.whereOpen = false; render(spotMode() ? '[data-places]' : '#rp-place [data-change]'); return; }
    if (e.key === 'Escape' && R && R.wEdit) { e.preventDefault(); R.wEdit = false; render('#rp-place [data-change]'); return; }
    if (e.key === 'Escape') { e.preventDefault(); close(); return; }
    if (e.key !== 'Tab' || !root) return;
    const f = [...root.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]):not(.rp-hp *),select:not([disabled]),textarea:not([disabled]),summary')].filter((n) => n.offsetParent !== null && !n.closest('.rp-hp'));
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (!root.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
    else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
  let probed = null;
  async function probe() {
    if (probed === true) return;
    const at = +(store.get('atlas-report-ok') || 0);
    if (at && Date.now() - at < 600000) { probed = true; return; }
    try { const r = await fetch(CFG.url + '/rest/v1/rpc/report_ping', { method: 'POST', headers: hdr({ 'Content-Type': 'application/json' }), body: '{}' }); probed = r.ok; if (r.ok) store.set('atlas-report-ok', String(Date.now())); } catch (e) { probed = null; }
    if (probed === false && R) { R.banner = { kind: 'warn', icon: 'alert', text: 'Reporting is not available right now. Please try again later.' }; render(); }
  }
  const hdr = (extra) => Object.assign({ apikey: CFG.key }, CFG.key.startsWith('eyJ') ? { Authorization: 'Bearer ' + CFG.key } : {}, extra || {});

  // ---- rendering
  const starsHtml = () => {
    const off = R.limit.rating;
    return '<fieldset class="group" id="rp-stars"' + (off ? ' disabled' : '') + ' aria-describedby="rp-stars-err" aria-labelledby="rp-stars-l"><div class="rate-row"><span class="h2s" id="rp-stars-l">How accessible was it?</span><div class="stars">'
      + [1, 2, 3, 4, 5].map((n) => '<label class="star"><input type="radio" name="rp-star" value="' + n + '" aria-label="' + n + ' of 5, ' + STAR_WORDS[n] + '"' + (R.stars === n ? ' checked' : '') + '>' + icon('star') + '<span class="n" aria-hidden="true">' + n + '</span></label>').join('')
      + '</div></div><p class="starword" id="rp-starword" aria-live="polite">' + (R.stars ? R.stars + ' of 5, ' + STAR_WORDS[R.stars] : '') + (R.sent.rating ? ' <span class="saved">' + icon('check') + 'Saved</span>' : '') + '</p>'
      + errFor('stars') + '</fieldset>';
  };
  const errFor = (k) => { const e = R.errors.find((x) => x[0] === k); return '<p class="err" id="rp-' + k + '-err"' + (e ? '' : ' hidden') + '>' + icon('alert') + '<span>' + (e ? esc(e[1]) : '') + '</span></p>'; };
  const chip = (attrs, ic, label, on) => '<button type="button" class="chip" ' + attrs + ' aria-pressed="' + !!on + '">' + icon('check', 'tick') + (ic ? icon(ic) : '') + '<span>' + label + '</span></button>';
  function moreHtml() {
    const months = []; const now = new Date();
    for (let i = 0; i < 12; i++) { const d = new Date(now.getFullYear(), now.getMonth() - i, 1); months.push([d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-01', MON[d.getMonth()] + ' ' + d.getFullYear()]); }
    return '<details class="disc rp-more" id="rp-more"' + (R.openMore ? ' open' : '') + '><summary><span><b>Rate more</b><small>Entrance, restroom, parking, inside</small></span>' + icon('down') + '</summary><div class="body">'
      + '<p class="hint">Tap any. Skip what you did not use.</p>'
      + PARTS.map(([k, l]) => '<div class="part" role="group" aria-label="' + l + '"><span>' + l + '</span>' + chip('data-part="' + k + '" data-v="5"', null, 'Good', R.parts[k] === 5).replace('<span>Good</span>', '<span>Good<span class="vh"> ' + l.toLowerCase() + '</span></span>') + chip('data-part="' + k + '" data-v="1"', 'no', 'Hard', R.parts[k] === 1).replace('<span>Hard</span>', '<span>Hard<span class="vh"> ' + l.toLowerCase() + '</span></span>') + '</div>').join('')
      + '<div class="field"><label for="rp-visit" class="lbl">Visit month</label><select class="select" id="rp-visit"><option value="">Not sure</option>' + months.map(([v, t]) => '<option value="' + v + '"' + (R.visit === v ? ' selected' : '') + '>' + t + '</option>').join('') + '</select></div>'
      + '<div class="stack"><span class="lbl" id="rp-who-l">I use</span><div class="chip-wrap" role="group" aria-labelledby="rp-who-l">' + WHO.map(([k, l]) => chip('data-who="' + k + '"', null, l, R.who === k)).join('') + '</div></div></div></details>';
  }
  function extraHtml() {
    const over = R.comment.length > limit();
    const photoPart = '<div class="field"><span class="lbl" id="rp-photo-l">Photo <span class="tag">Problem only</span></span>'
      + '<div class="rowbtns" role="group" aria-labelledby="rp-photo-l">' + (matchMedia('(pointer:coarse)').matches ? '<button type="button" class="btn btn-secondary" data-cam>' + icon('camera') + '<span>Take photo</span></button>' : '') + '<button type="button" class="btn btn-secondary" data-pick>' + icon('image') + '<span>Choose photo</span></button></div>'
      + '<input type="file" accept="image/*" capture="environment" id="rp-cam" hidden><input type="file" accept="image/*" id="rp-file" hidden>'
      + '<p class="hint" id="rp-photo-hint">Goes with a problem. Shrinks to about 200 KB. No location data.' + (R.place ? ' Shown on this place\u2019s page.' : '') + '</p>'
      + (R.photoErr ? '<p class="err" id="rp-photo-err">' + icon('alert') + '<span>' + esc(R.photoErr) + '</span></p>' : errFor('photo'))
      + (R.photo ? '<div class="photo-prev"><div class="thumb"><img alt="Preview of the photo you added" src="' + R.photoUrl + '" style="width:56px;height:56px;object-fit:cover;border-radius:10px"></div><div style="flex:1"><b>Photo ready</b><div class="muted small">' + Math.round(R.photo.size / 1024) + ' KB</div></div><button type="button" class="btn btn-secondary" data-rm>' + icon('trash') + '<span>Remove</span></button></div>' : '')
      + '<p class="small muted" id="rp-pmsg" role="status" aria-live="polite">' + esc(R.photoMsg) + '</p></div>';
    return '<details class="disc rp-more" id="rp-extra"' + (R.openExtra ? ' open' : '') + '><summary><span><b>Add photo or comment</b></span>' + icon('down') + '</summary><div class="body">'
      + '<div class="field"><label class="lbl" for="rp-comment">Comment <span class="tag">Optional</span></label><textarea class="textarea" id="rp-comment" rows="3" aria-describedby="rp-comment-hint rp-comment-err"' + (over ? ' aria-invalid="true"' : '') + '>' + esc(R.comment) + '</textarea>'
      + '<div class="hint rp-hint-row"><span id="rp-comment-hint">' + (R.problem && R.place ? 'Shown with your problem on this place\u2019s page. No names or phone numbers.' : 'Saved with your rating. Not published.') + '</span><span id="rp-count" aria-live="off">' + R.comment.length + ' of ' + limit() + '</span></div>'
      + errFor('comment') + '</div>' + photoPart
      + '<div class="field"><label class="lbl" for="rp-contact">Want a reply? <span class="tag">Problem only</span></label><input class="input" id="rp-contact" maxlength="200" autocomplete="off" placeholder="Email or phone" value="' + esc(R.contact) + '"></div>'
      + '<div class="rp-hp vh" aria-hidden="true"><label>Website<input type="text" id="rp-web" tabindex="-1" autocomplete="off"></label></div></div></details>';
  }
  // ---- where: one dropdown (my location, a spot on the map, or a place); the form below follows the choice
  const ST = () => window.AtlasStreet || null;
  const spotOk = () => !!(ST() && ST().ok(R && R.place ? R.place.region : currentRegion()));
  // a street spot, or nothing chosen yet in a city with street reports: the form shows the street types (D-155)
  // (only on a page that has the map library: the chat page keeps the place form's opening, its form has no map to tap)
  const spotMode = () => !!R.spot || (!R.place && !R.noPlace && (R.mapOpen || (spotOk() && !!window.L)));
  const distM = (a, b) => { const r = Math.PI / 180, dLa = (b[0] - a[0]) * r, dLo = (b[1] - a[1]) * r, h = Math.sin(dLa / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLo / 2) ** 2; return 12742000 * Math.asin(Math.sqrt(h)); };
  const fmtD = (m) => (m < 300 ? Math.max(50, Math.round(m * 3.28084 / 50) * 50) + ' ft' : (m / 1609.34).toFixed(1) + ' mi');
  function nearestPlace(lat, lon) {
    let best = null;
    PLACES.forEach((p) => { if (!p.pt) return; const d = distM([lat, lon], p.pt); if (d <= 30 && (!best || d < best.d)) best = { id: p.id, name: p.name, d }; });
    return best;
  }
  function spotSub(sp) { return sp.source === 'gps' ? 'from your location' : sp.via === 'coords' ? 'from coordinates' : sp.source === 'typed' ? 'typed' : 'from the map'; }
  function whereHtml() {   // the place form's "Where is it?": one dropdown (the street form has its own first step, whereStep)
    const main = R.noPlace ? 'The map, not one place' : R.place ? R.place.name : 'Choose where';
    const sub = R.noPlace ? 'Problem only' : R.place ? 'Place' : '';
    const aria = R.place ? 'Change place, now ' + R.place.name : R.noPlace ? 'Change place' : 'Choose where';
    return '<p class="lbl rp-wl" id="rp-wl">Where is it? <span class="tag req">required</span></p><div class="rp-place" id="rp-place">'
      + '<button type="button" class="rp-dd' + (R.whereOpen ? ' open' : '') + '" data-change aria-expanded="' + !!R.whereOpen + '" aria-label="' + esc(aria) + '"><span class="rp-tile">' + icon('pin') + '</span><span class="n">' + esc(main) + (sub ? '<small>' + esc(sub) + '</small>' : '') + '</span>' + icon('down') + '</button>'
      + (R.whereOpen ? '<div class="rp-menu" id="rp-menu">' + menuHtml() + '</div>' : '') + '</div>' + errFor('place');
  }
  function menuHtml(placesOnly) {
    const t = (n) => '<span class="rp-tile">' + icon(n) + '</span>';
    const top = spotOk() && !placesOnly ? '<button type="button" class="rp-opt top" data-w="locate">' + t('near') + '<span class="nm">Use my location</span></button><button type="button" class="rp-opt top" data-w="map">' + t('map') + '<span class="nm">Choose on map</span></button><button type="button" class="rp-opt top" data-w="coords">' + t('pin') + '<span class="nm">Enter coordinates</span></button><div class="rp-sep">Or pick a place</div>' : '';
    return top + '<div class="search" role="search" aria-label="Search a place">' + icon('search') + '<input type="search" id="rp-pq" value="' + esc(R.wq) + '" placeholder="Search a place" aria-label="Search a place" autocomplete="off"></div><div class="pl-list" role="group" aria-label="Places">' + placeRows() + '</div>';
  }
  function placeRows() {
    let l = PLACES.slice(); const q = R.wq.trim().toLowerCase(), here = R.here;
    if (q) l = l.filter((p) => p.name.toLowerCase().includes(q) || p.layer.toLowerCase().includes(q));
    if (here) { l.forEach((p) => { p.d = p.pt ? distM(here, p.pt) : 1e9; }); l.sort((a, b) => a.d - b.d); } else l.sort((a, b) => a.name.localeCompare(b.name));
    return '<button type="button" class="rp-opt" data-pid="__none"><span class="nm">Not about one place</span><small>Problem only</small></button>'
      + l.slice(0, 80).map((p) => '<button type="button" class="rp-opt" data-pid="' + esc(p.id) + '"><span class="nm">' + esc(p.name) + '</span><small>' + esc(here && p.d < 1e9 ? fmtD(p.d) : p.layer) + '</small></button>').join('');
  }
  function usePick(pick) {
    R.spot = null; R.mapOpen = false; R.coordOpen = false; R.whereOpen = false; R.wEdit = false; R.wq = ''; R.sCat = '';
    if (pick === '__none') { R.noPlace = true; R.place = null; R.stars = 0; R.parts = {}; }
    else if (pick) { R.noPlace = false; R.place = placeById(pick); const ex = rated(pick); R.existing = ex && ex.overall ? ex : null; if (R.existing) { R.stars = ex.overall; R.parts = { entrance: ex.entrance, restroom: ex.restroom, parking: ex.parking, inside: ex.inside }; R.banner = { kind: 'info', icon: 'check', text: 'You rated this place ' + ex.overall + ' of 5. You can change it.' }; } }
    R.errors = R.errors.filter((x) => x[0] !== 'place');
    render('#rp-place [data-change]');
  }
  let spotSeq = 0;
  const fmtLL = (lat, lon) => lat.toFixed(5) + ', ' + lon.toFixed(5);
  // source is what the database keeps (gps, tapped, typed); via 'coords' only changes the words under the street name
  function setSpot(lat, lon, source, acc, via) {
    const rg = currentRegion();
    R.place = null; R.noPlace = false; R.stars = 0; R.parts = {}; R.existing = null; R.whereOpen = false; R.wEdit = false; R.problem = '';
    R.spot = { lat, lon, source, accuracy: acc == null ? null : acc, label: '', node: null, graphId: null, near: nearestPlace(lat, lon), region: rg, seq: ++spotSeq, via: via || null };
    if (R.coordOpen) { R.cq = fmtLL(lat, lon); R.cErr = ''; }   // the box always shows where the pin is
    R.errors = R.errors.filter((x) => x[0] !== 'place');
    render(source === 'tapped' ? null : '#rp-place [data-change]');
    if (leaf && source !== 'tapped') leaf.setView([lat, lon], Math.max(leaf.getZoom(), 17));
    const my = R.spot.seq;
    ST().spotAt(rg, lat, lon).then((r) => {
      if (!R || !R.spot || R.spot.seq !== my) return;
      Object.assign(R.spot, r);
      const n = $('#rp-place .n', root); if (n) n.textContent = r.label;
      const dd = $('#rp-place [data-change]', root); if (dd) dd.setAttribute('aria-label', 'Change where, now ' + r.label);
    });
  }
  function locate() {
    if (!navigator.geolocation) { R.whereOpen = false; R.banner = { kind: '', icon: 'alert', text: 'This browser cannot share a location. Choose on the map instead.' }; render(); return; }
    R.whereOpen = false; R.coordOpen = false; R.banner = { kind: 'info', icon: 'spinner', text: 'Finding your location…' }; render();
    navigator.geolocation.getCurrentPosition((p) => {
      if (!R) return;
      R.banner = null; R.here = [p.coords.latitude, p.coords.longitude];
      const c = ST().viewOf(currentRegion()).c;
      if (distM(R.here, c) > 60000) { R.banner = { kind: '', icon: 'alert', text: 'Your location is far from this city. Choose on the map instead.' }; render(); return; }
      setSpot(p.coords.latitude, p.coords.longitude, 'gps', p.coords.accuracy);
    }, () => { if (!R) return; R.banner = { kind: '', icon: 'alert', text: 'Your location is off. Choose on the map instead.' }; render(); }, { enableHighAccuracy: true, timeout: 8000, maximumAge: 30000 });
  }
  // the map: built once, moved into the form each time the form is drawn
  let mapEl = null, leaf = null, pinMk = null;
  function closeMap() { if (leaf) { leaf.remove(); } leaf = null; mapEl = null; pinMk = null; }
  function ensureMap() {
    if (leaf) return;
    mapEl = document.createElement('div'); mapEl.className = 'rp-map'; mapEl.setAttribute('role', 'application'); mapEl.setAttribute('aria-label', 'Map. Tap a place to choose it, or tap the street for a street spot, or drag the pin.');
    const v = ST().viewOf(currentRegion()), at = R.spot ? [R.spot.lat, R.spot.lon] : R.here;
    leaf = L.map(mapEl, { zoomControl: false, attributionControl: false, zoomAnimation: false, fadeAnimation: false }).setView(at || v.c, at ? 17 : Math.max(v.z, 15));
    L.tileLayer('https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}', { maxZoom: 18, maxNativeZoom: 16 }).addTo(leaf);
    L.control.zoom({ position: 'topright' }).addTo(leaf);
    leaf.on('click', (e) => setSpot(e.latlng.lat, e.latlng.lng, 'tapped', null));
    const layer = L.layerGroup().addTo(leaf);
    const draw = () => {   // places are drawn only when zoomed in, and only those in view
      layer.clearLayers();
      if (leaf.getZoom() < 16) return;
      const bd = leaf.getBounds().pad(0.2);
      PLACES.filter((p) => p.pt && bd.contains(p.pt)).slice(0, 200).forEach((p) => {
        L.circleMarker(p.pt, { radius: 9, color: '#11181D', weight: 2, fillColor: '#0B6E75', fillOpacity: .9, bubblingMouseEvents: false }).bindTooltip(p.name).on('click', () => usePick(p.id)).addTo(layer);
      });
    };
    leaf.on('moveend', draw); draw();
    pinMk = null;
  }
  function syncPin() {
    if (!leaf) return;
    if (!R.spot) { if (pinMk) { pinMk.remove(); pinMk = null; } return; }
    const ll = L.latLng(R.spot.lat, R.spot.lon);
    if (!pinMk) {
      pinMk = L.marker(ll, { draggable: true, keyboard: true, title: 'Problem spot. Drag to move.', alt: 'Problem spot', icon: L.divIcon({ className: 'rp-pin', html: '<span></span>', iconSize: [44, 44], iconAnchor: [22, 22] }) }).addTo(leaf);
      pinMk.on('dragend', () => { const q = pinMk.getLatLng(); setSpot(q.lat, q.lng, 'tapped', null); });
    } else pinMk.setLatLng(ll);
  }
  function mountMap() {
    const slot = $('#rp-mapslot', root);
    if (slot && R.mapOpen) { ensureMap(); slot.appendChild(mapEl); leaf.invalidateSize(); syncPin(); } else if (leaf && !R.mapOpen) closeMap();
  }
  function typedHtml() {
    if (!R.typedOpen) return '<button type="button" class="link" data-typed>Type a street or corner instead</button>';
    return '<div class="rp-typed"><label class="lbl" for="rp-tq">Street or corner <span class="tag">for example: Main St and High St</span></label><div class="rp-qrow"><input type="search" id="rp-tq" class="input" value="' + esc(R.tq) + '" autocomplete="off" enterkeyhint="search"><button type="button" class="btn btn-secondary" data-tfind>Find</button></div><div id="rp-tres" aria-live="polite">' + tresHtml() + '</div></div>';
  }
  function tresHtml() {
    const r = R.tres;
    if (r === 'busy') return '<p class="hint">Searching…</p>';
    if (r === 'empty') return '<p class="err">' + icon('alert') + '<span>Type a street, or two streets joined with "and".</span></p>';
    if (r === 'fail') return '<p class="err">' + icon('alert') + '<span>The street list could not be loaded. Tap the map instead.</span></p>';
    if (Array.isArray(r)) return r.length ? '<ul class="plain rp-tlist">' + r.map((x, i) => '<li><button type="button" class="rp-opt" data-tres="' + i + '"><span class="rp-tile">' + icon('pin') + '</span><span class="nm">' + esc(x.label) + '</span></button></li>').join('') + '</ul>' : '<p class="hint">Nothing found for "' + esc(R.tq) + '". Check the spelling, or tap the map.</p>';
    return '';
  }
  async function runTyped() {
    if (!R.tq.trim()) { R.tres = 'empty'; paintTres(); return; }
    R.tres = 'busy'; paintTres();
    try { const c = leaf ? leaf.getCenter() : null, at = c ? [c.lat, c.lng] : ST().viewOf(currentRegion()).c; R.tres = await ST().findSpots(currentRegion(), R.tq, at); } catch (e) { R.tres = 'fail'; }
    if (R) paintTres();
  }
  // ---- typed coordinates: one box that takes a typed or pasted pair and puts the pin there (D-147)
  const coordExample = () => { const c = ST().viewOf(currentRegion()).c; return c[0].toFixed(4) + ', ' + c[1].toFixed(4); };
  function coordHtml() {
    return '<div class="rp-coord' + (R.cNew ? ' in' : '') + '" id="rp-coord"><label class="lbl" for="rp-cq">Coordinates <span class="tag">latitude, longitude</span></label>'
      + '<div class="rp-qrow"><input type="text" id="rp-cq" class="input" value="' + esc(R.cq) + '" placeholder="Example: ' + coordExample() + '" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="go"' + (R.cErr ? ' aria-invalid="true" aria-describedby="rp-cq-err"' : '') + '>'
      + '<button type="button" class="btn btn-secondary" data-cfind' + (R.cBusy ? ' aria-busy="true" disabled' : '') + '>' + (R.cBusy ? icon('spinner', 'spin') : '') + '<span>Find</span></button></div>'
      + (R.cErr ? '<p class="err" id="rp-cq-err" role="alert">' + icon('alert') + '<span>' + esc(R.cErr) + '</span></p>' : '') + '</div>';
  }
  function paintCoord(focus) {
    const el = $('#rp-coord', root); if (!el) return;
    const had = focus || root.contains(document.activeElement) && ['rp-cq'].includes(document.activeElement.id);
    el.outerHTML = coordHtml();
    if (had) { const q = $('#rp-cq', root); q.focus({ preventScroll: true }); q.setSelectionRange(q.value.length, q.value.length); }
  }
  const openCoords = () => { R.whereOpen = false; R.wEdit = false; R.mapOpen = true; R.coordOpen = true; R.typedOpen = false; R.cErr = ''; if (R.spot) R.cq = fmtLL(R.spot.lat, R.spot.lon); R.cNew = true; render('#rp-cq'); R.cNew = false; };
  // on this city's map? the walking network's extent, or within 60 km of the centre when the network cannot be read
  async function inCity(rg, lat, lon) { const a = await ST().inArea(rg, lat, lon); return a == null ? distM([lat, lon], ST().viewOf(rg).c) <= 60000 : a; }
  async function runCoords() {
    if (R.cBusy) return;
    const me = R, rg = currentRegion(), p = ST().parseCoords(R.cq);
    if (!p) { R.cErr = (R.cq.trim() ? 'Write the latitude, then the longitude. For example: ' : 'Type the coordinates. For example: ') + coordExample(); paintCoord(true); return; }
    R.cBusy = true; R.cErr = ''; paintCoord();
    // as written first; then, unless the text named the hemispheres, with west for a missing minus and the other way round
    const tries = [[p.lat, p.lon]];
    if (!p.hemi) { tries.push([p.lat, -p.lon]); if (Math.abs(p.lon) <= 90) tries.push([p.lon, p.lat], [p.lon, -p.lat]); }
    let hit = null;
    for (const c of tries) { if (await inCity(rg, c[0], c[1])) { hit = c; break; } }
    if (R !== me) return;
    R.cBusy = false;
    if (!hit) { R.cErr = 'These coordinates are outside ' + (CITY[rg] || 'this city') + '. Check the numbers.'; paintCoord(true); return; }
    setSpot(hit[0], hit[1], 'typed', null, 'coords');
    say('Pin placed.');
  }
  const paintTres = () => { const el = $('#rp-tres', root); if (el) el.innerHTML = tresHtml(); };
  // ---- the street form (D-156): three numbered steps. The one to answer next is tinted, a finished one shows its answer
  // and Change, the ones after it wait (off). Where it is, then what is wrong, then how severe; a photo and a note are extra.
  const stepState = () => { const a = !!R.spot, b = a && !!R.sCat; return [a ? 'done' : 'cur', !a ? 'wait' : b ? 'done' : 'cur', !b ? 'wait' : R.sTouched ? 'done' : 'cur']; };
  const stepHtml = (n, st, body) => '<li class="rp-step s-' + st + '"><span class="rp-dot">' + (st === 'done' ? icon('check') + '<span class="vh">Step ' + n + ', done</span>' : '<span class="vh">Step </span>' + n) + '</span><div class="rp-sbody">' + body + '</div></li>';
  function whereStep() {
    const s = R.spot, pick = !s || R.wEdit;
    const b = (w, ic, t) => '<button type="button" class="rp-b" data-w="' + w + '">' + icon(ic) + '<span>' + t + '</span></button>';
    const ans = !s ? '' : '<div class="rp-ans" id="rp-place"><span class="n">' + esc(s.label || 'Finding the street…') + '</span><small>' + esc(spotSub(s)) + '</small>'
      + '<button type="button" class="link" data-change aria-expanded="' + !!R.wEdit + '" aria-label="Change where, now ' + esc(s.label || 'a street spot') + '">Change</button></div>'
      + (s.near ? '<p class="hint rp-near">' + esc(s.near.name) + ' is ' + fmtD(s.near.d) + ' away. <button type="button" class="link" data-pid="' + esc(s.near.id) + '">Rate it instead</button></p>' : '');
    // the two common ways are buttons; a place and typed coordinates are one line under them
    const chooser = !pick ? '' : '<div class="rp-pick"' + (s ? '' : ' id="rp-place"') + '><div class="rp-two">' + b('locate', 'near', 'My location') + b('map', 'map', 'On the map') + '</div>'
      + '<p class="rp-alt">or <button type="button" class="link" data-places aria-expanded="' + !!R.whereOpen + '">pick a place</button> · <button type="button" class="link" data-w="coords">type coordinates</button></p>'
      + (R.whereOpen ? '<div class="rp-menu rp-plist" id="rp-menu">' + menuHtml(true) + '</div>' : '') + '</div>';
    const map = (R.coordOpen ? coordHtml() : '') + (R.mapOpen ? '<div id="rp-mapslot"></div><p class="hint">' + (s ? 'Tap the street to move the spot, or zoom in and tap a place to rate it.' : 'Tap the map to place the pin, or zoom in and tap a place to rate it.') + '</p>' + (R.coordOpen && !R.typedOpen ? '' : typedHtml()) : '');
    return '<p class="lbl" id="rp-wl">Where is it?</p>' + ans + chooser + map;
  }
  // what is wrong: one dropdown with the sixteen City 311 types under four headings (D-155), each with a small picture
  function whatStep(st) {
    const A = ST(), head = '<p class="lbl" id="rp-swl">What is wrong?</p>';
    if (R.sCat && !R.whatOpen) return head + '<div class="rp-ans" id="rp-what"><span class="n">' + esc(A.LABEL[R.sCat]) + '</span><button type="button" class="link" data-what aria-expanded="false" aria-label="Change what is wrong, now ' + esc(A.LABEL[R.sCat]) + '">Change</button></div>';
    return head + '<div class="rp-what" id="rp-what"><button type="button" class="rp-wd' + (R.whatOpen ? ' open' : '') + '" data-what aria-labelledby="rp-swl rp-wdn" aria-expanded="' + !!R.whatOpen + '"' + (st === 'wait' ? ' disabled' : '') + '>' + icon('alert') + '<span class="n' + (R.sCat ? '' : ' ph') + '" id="rp-wdn">' + esc(R.sCat ? A.LABEL[R.sCat] : 'Choose a problem') + '</span>' + icon('down') + '</button>'
      + (R.whatOpen ? '<div class="rp-menu rp-types" id="rp-wmenu">' + A.GROUPS.map((g, i) => '<div class="rp-sep" id="rp-gh' + i + '">' + esc(g[0]) + '</div><div role="group" aria-labelledby="rp-gh' + i + '">'
        + g[1].map((c) => '<button type="button" class="rp-opt" data-sq="' + c + '" aria-pressed="' + (R.sCat === c) + '">' + A.typeIcon(c) + '<span class="nm">' + esc(A.LABEL[c]) + '</span>' + (R.sCat === c ? icon('check', 'tick') : '') + '</button>').join('') + '</div>').join('') + '</div>' : '') + '</div>';
  }
  function toggleWhat() {
    R.whatOpen = !R.whatOpen; if (R.whatOpen) { R.whereOpen = false; R.wEdit = false; }
    render(R.whatOpen ? null : '[data-what]');
    const m = $('#rp-wmenu', root); if (!m) return;
    (m.querySelector('[aria-pressed="true"]') || m.querySelector('.rp-opt')).focus();   // the chosen type, or the first one
    m.scrollIntoView({ block: 'nearest' });
  }
  const sevStep = (st) => '<p class="lbl" id="rp-sevl">How severe is it?</p><div class="rp-seg" role="radiogroup" aria-labelledby="rp-sevl">'
    + ST().SEVERITY.map((v) => '<label><input type="radio" name="rp-sev" value="' + v[0] + '"' + (R.sSev === v[0] ? ' checked' : '') + (st === 'wait' ? ' disabled' : '') + '><span>' + esc(v[1]) + '</span></label>').join('') + '</div>';
  // a photo and a note are extra: one line, open from the start, never needed for Submit
  function extrasHtml() {
    return '<div class="rp-extra"><p class="lbl" id="rp-xl">Photo or note <span class="tag">optional</span></p><div class="rp-xrow">'
      + R.sPhotos.map((p, i) => '<div class="rp-slot"><img src="' + p.url + '" alt="Photo ' + (i + 1) + '"><button type="button" data-srm="' + i + '" aria-label="Remove photo ' + (i + 1) + '">' + icon('close') + '</button></div>').join('')
      + (R.sPhotos.length >= 3 ? '' : '<button type="button" class="rp-ph" data-spick>' + icon('camera') + '<span>' + (R.sPhotos.length ? 'Add another' : 'Add photo') + '</span></button>') + '<input type="file" id="rp-sfile" accept="image/*" multiple hidden>'
      + '<textarea class="textarea rp-note" id="rp-snote" rows="2" maxlength="1000" aria-label="Note, optional" placeholder="Anything else we should know?">' + esc(R.sNote) + '</textarea></div>'
      + (R.sErr ? '<p class="err" role="alert">' + icon('alert') + '<span>' + esc(R.sErr) + '</span></p>' : '') + '</div>';
  }
  function spotForm() {
    const st = stepState();
    return bannerHtml() + '<ol class="rp-steps">' + stepHtml(1, st[0], whereStep()) + stepHtml(2, st[1], whatStep(st[1])) + stepHtml(3, st[2], sevStep(st[2])) + '</ol>' + extrasHtml()
      + (R.spot ? '' : '<p><button type="button" class="btn btn-ghost rp-mine" data-act="mine">' + icon('list') + '<span>My ratings and reports on this device</span></button></p>');   // Report opens here: the list stays one tap away
  }
  async function addSpotFiles(files) {
    R.sErr = '';
    for (const f of Array.from(files).slice(0, 3 - R.sPhotos.length)) {
      try { const blob = await ST().shrinkPhoto(f); R.sPhotos.push({ blob, url: URL.createObjectURL(blob) }); } catch (e) { R.sErr = e.message || 'The photo could not be used.'; }
    }
    if (R) render(R.sPhotos.length >= 3 ? '#rp-snote' : '[data-spick]');
  }
  async function sendSpot() {
    if (R.sBusy || !R.spot || !R.sCat) return;
    if (navigator.onLine === false && !ST().DEMO) { R.banner = { kind: 'info', icon: 'offline', text: ST().friendly('', true), tryAgain: true }; render('#rp-send'); return; }
    R.sBusy = true; R.banner = null; render('#rp-send');
    try {
      const ref = await ST().submit({ id: R.sId, device: DEVICE, region: R.spot.region, category: R.sCat, severity: R.sSev, spot: R.spot, note: R.sNote, photos: R.sPhotos.map((x) => x.blob) });
      atlas.emit('atlas:street-report-sent', { region: R.spot.region });   // the map shows the new sign at once (D-137)
      R.sBusy = false; R.pop = { ref }; render('#rp-pop-h'); say('Report sent. Your code is ' + ref);
    } catch (e) { R.sBusy = false; R.banner = { kind: 'error', icon: 'alert', text: ST().friendly(String(e.message || e), false) }; render('#rp-send'); }
  }
  const popHtml = () => !R.pop ? '' : '<div class="rp-scrim"><div class="rp-pop" role="alertdialog" aria-modal="true" aria-labelledby="rp-pop-h"><span class="bigcheck sm">' + icon('check') + '</span><h2 id="rp-pop-h" tabindex="-1">Report sent</h2><p class="muted">Thank you. Your code is <b>' + esc(R.pop.ref) + '</b>.' + (ST().DEMO ? ' (Demo: kept on this device only.)' : '') + '</p><button type="button" class="btn btn-primary block" data-act="done">Done</button></div></div>';
  const spotSend = () => { const ok = !!(R.spot && R.sCat); return '<button type="submit" class="btn btn-primary block" id="rp-send"' + (R.sBusy ? ' aria-busy="true"' : '') + (R.sBusy || !ok ? ' disabled' : '') + '>' + icon(R.sBusy ? 'spinner' : 'send', R.sBusy ? 'spin' : '') + '<span>' + (R.sBusy ? 'Sending' : 'Submit') + '</span></button>' + (!ok && !R.sBusy ? '<p class="small muted rp-need" id="rp-need">' + (R.spot ? 'Now choose what is wrong' : 'Start with where it is') + '</p>' : ''); };
  function bannerHtml() {
    const parts = [];
    if (R.errors.length) {
      parts.push('<div class="banner errsum" id="rp-errsum" tabindex="-1" aria-labelledby="rp-errsum-h">' + icon('alert') + '<div><b id="rp-errsum-h">Fix ' + R.errors.length + ' thing' + (R.errors.length > 1 ? 's' : '') + ' to send</b><ul>' + R.errors.map((e) => '<li><a href="#" data-fix="' + e[0] + '">' + esc(e[2] || e[1]) + '</a></li>').join('') + '</ul></div></div>');
    }
    if (R.banner) { const b = R.banner; parts.push('<div class="banner ' + (b.kind === 'info' ? 'info' : b.kind === 'error' ? 'errsum' : '') + '" role="status">' + icon(b.icon || 'alert') + '<span>' + esc(b.text) + '</span>' + (b.action ? '<button type="button" class="btn btn-secondary" data-act="' + b.action[1] + '">' + esc(b.action[0]) + '</button>' : '') + '</div>'); }
    return parts.join('');
  }
  function sendLabel() {
    if (R.busy) return 'Sending';
    if (R.banner && (R.banner.kind === 'error' || R.banner.tryAgain)) return 'Try again';
    if (R.sent.problem && !wantRating() && !wantProblem()) return 'See my report';
    const r = wantRating() || (R.stars > 0 && !R.place && !R.noPlace && !R.sent.rating), p = wantProblem();
    return r && p ? 'Send both' : p ? 'Send report' : r ? (R.existing || R.sent.rating ? 'Update rating' : 'Send rating') : 'Send';
  }
  function formHtml() {
    const rateOk = rateable();
    if (spotMode()) return spotForm();
    return whereHtml() + bannerHtml()
      + (R.noPlace ? '' : rateOk ? starsHtml() + moreHtml() : (R.place ? '<div class="banner info" role="note">' + icon('info') + '<span>Ratings are not open for ' + esc(CITY[R.place.region] || R.place.region) + ' yet. You can still report a problem.</span></div>' : starsHtml() + moreHtml()))
      + '<fieldset class="group" id="rp-problem"' + (R.limit.problem ? ' disabled' : '') + ' aria-describedby="rp-problem-err"><legend class="h2s">Something is wrong? <span class="tag">Optional</span></legend><div class="chip-grid">'
      + PROBLEMS.map(([k, l, c, ic]) => chip('data-problem="' + k + '"', ic, l, R.problem === k)).join('') + '</div>' + errFor('problem')
      + (R.problem ? '<div class="rp-sevrow"><p class="lbl" id="rp-psevl">How severe is it? <span class="tag">Optional</span></p><div class="rp-seg" role="radiogroup" aria-labelledby="rp-psevl">' + LEVELS.map(([k, l]) => '<label><input type="radio" name="rp-psev" value="' + k + '"' + (R.sev === k ? ' checked' : '') + '><span>' + l + '</span></label>').join('') + '</div></div>' : '') + '</fieldset>'
      + extraHtml()
      + '<p><button type="button" class="btn btn-ghost" data-act="mine">' + icon('list') + '<span>My ratings and reports on this device</span></button></p>';
  }
  const fmtDate = (t) => { const d = new Date(t), n = new Date(); return d.toDateString() === n.toDateString() ? 'today' : d.getDate() + ' ' + MON[d.getMonth()]; };
  function minesHtml() {
    const l = mine();
    return '<div class="banner info" role="note">' + icon('alert') + '<span>This list is only on this device. Clearing browser data removes it.</span></div>'
      + (l.length ? '<ul class="plain">' + l.map((m) => m.k === 'rating'
        ? '<li class="mine"><span class="tile-ic">' + icon('star') + '</span><div><b>Rating: ' + m.stars + ' of 5</b><div class="muted small">' + esc(m.name) + '</div><div class="muted small">Sent ' + fmtDate(m.ts) + '</div></div><button type="button" class="btn btn-secondary" data-change-rating="' + esc(m.id) + '">Change<span class="vh"> rating for ' + esc(m.name) + '</span></button></li>'
        : '<li class="mine"><span class="tile-ic">' + icon('alert') + '</span><div><b>Problem: ' + esc(m.label) + '</b><div class="muted small">' + esc(m.name || 'The map') + '</div><div class="muted small">Sent ' + fmtDate(m.ts) + ' · Code ' + esc(m.ref) + (m.photo ? ' · Photo' : '') + '</div></div><button type="button" class="btn btn-danger" data-del="' + esc(m.id) + '">' + icon('trash') + '<span>Delete<span class="vh"> problem ' + esc(m.ref) + '</span></span></button></li>').join('') + '</ul>'
        : '<div class="state"><span class="big">' + icon('list') + '</span><p class="lead">Nothing here yet</p><p class="muted">Ratings and problems you send from this device show up here.</p></div>')
      + '<p class="muted small">Problems are kept up to 24 months. Delete removes the text and photo. A rating can be changed, not deleted.</p>';
  }
  function doneHtml() {
    const o = R.outcome, name = R.place ? R.place.name : 'the map';
    const sub = o.rating && o.problem ? 'Rating saved. Problem sent. Code <b>' + esc(R.ref) + '</b>' : o.rating ? 'Your rating is saved.' : 'Your code is <b>' + esc(R.ref) + '</b>';
    const tl = [];
    if (o.rating) tl.push(['check', 'Rating saved', o.stars + ' of 5 · ' + name]);
    if (o.problem) tl.push(['check', 'Problem sent', o.label + ' · code ' + R.ref]);
    tl.push(o.problem ? ['clock', 'The team reads it', 'No update shows here'] : ['map', 'Counts in the visitor average', 'Comments are never published']);
    if (o.problem) tl.push(['map', 'The place is checked', 'The map may change later']);
    return '<div class="done"><span class="bigcheck">' + icon('check') + '</span><h2 id="rp-done-h" tabindex="-1" class="h1">Thank you</h2><p class="muted">' + sub + '</p>'
      + '<ol class="timeline">' + tl.map(([ic, a, b]) => '<li>' + icon(ic) + '<div><b>' + esc(a) + '</b><div class="muted small">' + esc(b) + '</div></div></li>').join('') + '</ol>'
      + '<button type="button" class="btn btn-primary block" data-act="again">' + icon('plus') + '<span>' + (o.problem ? 'Report another' : 'Rate another') + '</span></button>'
      + (o.problem ? '<button type="button" class="btn btn-secondary block" data-act="done">Done</button>' : '<button type="button" class="btn btn-secondary block" data-act="again-place">' + icon('report') + '<span>Report a problem here</span></button>')
      + '<div class="rowbtns" style="justify-content:center">' + (o.rating ? '<button type="button" class="btn btn-ghost" data-act="change">Change rating</button>' : '') + (o.problem ? '<button type="button" class="btn btn-danger" data-del="' + esc(R.ids.problem) + '">' + icon('trash') + '<span>Delete report</span></button>' : '') + '</div></div>';
  }
  function render(focus, first) {
    if (!root) return;
    const scrollTop = (root.querySelector('.rp-scroll') || {}).scrollTop || 0;
    const titles = { form: spotMode() ? 'Report a problem' : 'Rate or report', done: 'Sent', mine: 'My ratings and reports', deleted: 'Report deleted' };
    const view = R.view;
    const send = spotMode() ? spotSend() : '<button type="submit" class="btn btn-primary block" id="rp-send"' + (R.busy ? ' aria-busy="true" disabled' : '') + '>' + icon(R.busy ? 'spinner' : 'send', R.busy ? 'spin' : '') + '<span>' + sendLabel() + '</span></button>';
    root.innerHTML = '<header class="appbar"><button type="button" class="btn btn-icon btn-ghost" data-act="back" aria-label="' + (view === 'form' ? 'Back' : 'Back to the form') + '">' + icon('back') + '</button><h1 class="title" id="rp-title" tabindex="-1">' + titles[view] + '</h1><button type="button" class="btn btn-icon btn-ghost" data-act="close" aria-label="Close">' + icon('close') + '</button></header>'
      + '<form class="rp-form" novalidate><div class="rp-scroll">'
      + (view === 'form' ? formHtml() : view === 'mine' ? minesHtml() : view === 'done' ? doneHtml() : '<div class="done"><span class="bigcheck off">' + icon('trash') + '</span><h2 id="rp-done-h" tabindex="-1" class="h1">Report deleted</h2><p class="muted">The text and photo are gone.</p><button type="button" class="btn btn-primary block" data-act="again">' + icon('plus') + '<span>Report another</span></button><button type="button" class="btn btn-secondary block" data-act="done">Done</button></div>')
      + '</div>'
      + (view === 'form' ? '<div class="rp-foot">' + (R.busy ? '<p class="small muted" role="status" aria-live="polite">' + icon('spinner', 'spin') + ' Sending your ' + (wantRating() && wantProblem() ? 'rating and report' : wantRating() ? 'rating' : 'report') + '</p>' : '') + (spotMode() ? send + '<p class="rp-priv short">' + icon('yes') + '<span>No name needed. <button type="button" class="link" data-act="keep">What we keep</button></span></p>' : '<p class="rp-priv">' + icon('yes') + '<span>No name needed. We keep your report, device type and page address. <button type="button" class="link" data-act="keep">What we keep</button></span></p>' + send) + '</div>' : view === 'mine' ? '<div class="rp-foot"><button type="button" class="btn btn-primary block" data-act="form">' + icon('report') + '<span>Rate or report</span></button></div>' : '')
      + '</form>' + popHtml();
    mountMap();
    const sc = root.querySelector('.rp-scroll'); sc.scrollTop = first ? 0 : scrollTop;
    if (focus) { const el = typeof focus === 'string' ? $(focus, root) : focus; if (el) { el.focus({ preventScroll: true }); if (focus === '#rp-errsum') sc.scrollTop = 0; } }
    else if (first || view !== 'form') { const h = $('#rp-done-h', root) || $('#rp-title', root); if (h) h.focus({ preventScroll: true }); }
  }

  // ---- changing things
  function setBanner(b) { R.banner = b; }
  function validate() {
    const errs = [];
    if (!R.noPlace && !R.place) errs.push(['place', 'Choose a place, or use Not about one place.', 'Choose a place']);
    if (!R.stars && !R.problem) errs.push(['stars', 'Rate it or choose a problem.', 'Choose stars or a problem']);
    if (R.stars && R.place && !rateable() && !R.problem) errs.push(['problem', 'Ratings are not open for this city yet. Choose a problem to report.', 'Choose a problem']);
    if (R.comment.length > limit()) { const n = R.comment.length - limit(); errs.push(['comment', R.comment.length + ' of ' + limit() + '. Remove ' + n + ' characters.', 'Shorten the comment by ' + n + ' characters']); }
    if (R.photo && !R.problem) errs.push(['photo', 'A photo goes with a problem. Choose one above, or remove the photo.', 'A photo needs a problem']);
    return errs;
  }
  async function shrinkPhoto(file) {
    if (!/^image\//.test(file.type) && !/\.(jpe?g|png|webp|gif|heic|heif)$/i.test(file.name)) throw new Error('That file is not a photo.');
    let bmp;
    try { bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }); }
    catch (e) { bmp = await new Promise((ok, no) => { const im = new Image(); im.onload = () => ok(im); im.onerror = () => no(new Error('This photo format cannot be used here. Try a JPEG or PNG, or take a new photo.')); im.src = URL.createObjectURL(file); }); }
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
  const b64 = (blob) => new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(String(f.result).split(',')[1]); f.onerror = no; f.readAsDataURL(blob); });
  async function takePhoto(file) {
    if (!file) return;
    R.photoErr = ''; R.photoMsg = 'Preparing your photo…'; const t = $('#rp-pmsg', root); if (t) t.textContent = R.photoMsg;
    try { const blob = await shrinkPhoto(file); if (R.photoUrl) URL.revokeObjectURL(R.photoUrl); R.photo = blob; R.photoUrl = URL.createObjectURL(blob); R.photoMsg = 'Photo added.'; R.openExtra = true; }
    catch (e) { R.photoMsg = ''; R.photoErr = e.message || 'The photo could not be used.'; R.openExtra = true; }
    render('#rp-photo-hint');
  }

  // ---- sending (two calls; what saved is never sent again)
  const rpc = (name, body) => fetch(CFG.url + '/rest/v1/rpc/' + name, { method: 'POST', headers: hdr({ 'Content-Type': 'application/json' }), body: JSON.stringify(body) });
  async function readError(r) { let t = ''; try { t = (await r.json()).message || ''; } catch (x) { /* not json */ } return t || 'the server said ' + r.status; }
  async function sendRating() {
    const body = { p_link_id: R.place.id, p_region: R.place.region, p_device_id: DEVICE, p_overall: R.stars, p_entrance: R.parts.entrance || null, p_restroom: R.parts.restroom || null, p_parking: R.parts.parking || null, p_inside: R.parts.inside || null, p_profile: R.who || null, p_visited: R.visit || null, p_comment: R.comment.trim() || null };
    let r = await rpc('submit_rating', body), why = r.ok ? '' : await readError(r);
    if (!r.ok && /profile/i.test(why)) { body.p_profile = null; r = await rpc('submit_rating', body); why = r.ok ? '' : await readError(r); }   // a database older than the page does not know "None" yet: the stars still go
    if (!r.ok) throw new Error(why);
    store.set('atlas-rated-' + R.place.id, JSON.stringify({ overall: R.stars, entrance: R.parts.entrance || null, restroom: R.parts.restroom || null, parking: R.parts.parking || null, inside: R.parts.inside || null, profile: R.who || null, visited: R.visit || null, comment: R.comment.trim() || null }));
    const l = mine().filter((m) => !(m.k === 'rating' && m.id === R.place.id)); l.unshift({ k: 'rating', id: R.place.id, name: R.place.name, region: R.place.region, stars: R.stars, ts: Date.now() }); setMine(l);
    R.sent.rating = true;
  }
  async function sendProblem() {
    const chipName = PROBLEMS.find((p) => p[0] === R.problem);
    let text = R.comment.trim();
    if (!text) text = chipName[1]; else if (text.length < 5) text = chipName[1] + ': ' + text;   // the database needs 5 to 1000 characters
    const body = { p_report_id: R.ids.problem, p_device_id: DEVICE, p_category: chipName[2], p_severity: R.sev || null, p_description: text.slice(0, 1000), p_link_id: R.place ? R.place.id : null, p_place_name: R.place ? R.place.name : null, p_region: region(), p_contact: R.contact.trim() || null, p_photo_b64: R.photo ? await b64(R.photo) : null, p_page_url: location.href.split('#')[0].slice(0, 300), p_user_agent: navigator.userAgent.slice(0, 300), p_website: ($('#rp-web', root) || {}).value || '' };
    let r = await rpc('submit_problem_report', body);
    if (r.status === 404) { delete body.p_severity; r = await rpc('submit_problem_report', body); }   // a database older than the page has no severity yet: the report still goes
    if (!r.ok) throw new Error(await readError(r));
    R.ref = String(await r.json());
    // the note and photo of a place report show on the place card (D-136): the form says so, and only then is the report marked public
    if (R.place) { try { await rpc('publish_report', { p_report_id: R.ids.problem, p_device_id: DEVICE }); } catch (e) { /* it stays private */ } }
    if (R.place) atlas.emit('atlas:report-sent', { placeId: R.place.id, region: R.place.region });
    const l = mine(); l.unshift({ k: 'problem', id: R.ids.problem, ref: R.ref, name: R.place ? R.place.name : '', label: chipName[1], photo: !!R.photo, region: region(), ts: Date.now() }); setMine(l);
    R.sent.problem = true;
    store.set(draftKey(), '');
  }
  const kindOf = (msg, offline) => offline ? 'offline' : /Too many ratings/i.test(msg) ? 'limit-rating' : /Too many reports/i.test(msg) ? 'limit-problem' : /very busy/i.test(msg) ? 'busy' : /photo is too large|photo must be/i.test(msg) ? 'photo' : 'fail';
  async function send() {
    if (spotMode()) return sendSpot();
    if (R.busy) return;
    if (R.sent.problem && !wantRating() && !wantProblem() && R.banner && R.banner.action) { R.view = 'mine'; render(); return; }
    R.errors = validate(); R.banner = R.banner && R.banner.kind === 'info' && !R.banner.tryAgain ? R.banner : null;
    if (R.errors.length) { render('#rp-errsum'); return; }
    if (navigator.onLine === false) { saveDraft(); R.banner = { kind: 'info', icon: 'offline', text: 'You are offline. Your answers are saved on this device.', tryAgain: true }; render('#rp-send'); return; }
    R.busy = true; R.banner = null; render('#rp-send');
    const todo = { rating: wantRating(), problem: wantProblem() }, failed = [];
    let firstMsg = '', kind = '';
    const firstMsgOf = {};
    if (todo.rating) { try { await sendRating(); } catch (e) { failed.push('rating'); firstMsg = e.message; kind = kindOf(e.message, navigator.onLine === false || e instanceof TypeError); if (kind === 'limit-rating') R.limit.rating = true; } }
    if (todo.problem) { try { await sendProblem(); } catch (e) { failed.push('problem'); firstMsgOf.problem = e.message; if (!firstMsg) { firstMsg = e.message; kind = kindOf(e.message, navigator.onLine === false || e instanceof TypeError); } if (kindOf(e.message) === 'limit-problem') R.limit.problem = true; if (kindOf(e.message) === 'photo') R.photoErr = 'The photo was too large for the server. Remove it or try a smaller one.'; } }
    R.busy = false;
    if (failed.length) saveDraft();
    if (!failed.length) {
      store.set(draftKey(), ''); R.outcome = { rating: todo.rating, problem: todo.problem, stars: R.stars, label: (PROBLEMS.find((p) => p[0] === R.problem) || [])[1] }; R.view = 'done'; render(); say('Sent. ' + (todo.rating && todo.problem ? 'Rating saved. Problem sent.' : todo.rating ? 'Rating saved.' : 'Problem sent.')); return; }
    const savedRating = todo.rating && !failed.includes('rating'), savedProblem = todo.problem && !failed.includes('problem');
    const left = failed.includes('rating') ? 'Rating' : 'Problem';
    const probKind = failed.includes('problem') ? kindOf(firstMsgOf.problem || '', false) : '';
    if (savedRating && probKind === 'limit-problem') R.banner = { kind: 'warn', icon: 'clock', text: 'Rating saved. You sent 10 problems today, so the problem is not sent. Try again tomorrow.' };
    else if (savedRating && probKind === 'busy') R.banner = { kind: 'warn', icon: 'clock', text: 'Rating saved. The report form is very busy right now. Please try the problem again in an hour.' };
    else if (savedRating || savedProblem) R.banner = { kind: 'error', icon: 'alert', text: (savedRating ? 'Rating saved. Problem' : 'Problem sent. Rating') + ' not ' + (savedRating ? 'sent' : 'saved') + '. Try again.' };
    else if (kind === 'limit-rating') R.banner = { kind: 'warn', icon: 'clock', text: 'You rated 40 places today. Stars are back tomorrow. You can still report a problem.' };
    else if (kind === 'limit-problem') R.banner = { kind: 'warn', icon: 'clock', text: 'You sent 10 problems today. Your rating can still go.' };
    else if (kind === 'busy') R.banner = { kind: 'warn', icon: 'clock', text: 'The report form is very busy right now. Please try again in an hour. Your answers are saved.' };
    else if (kind === 'offline') R.banner = { kind: 'info', icon: 'offline', text: 'You are offline. Your answers are saved on this device.', tryAgain: true };
    else R.banner = { kind: 'error', icon: 'alert', text: 'Not sent. Your answers are saved. Try again.' };
    if (left === 'Rating' && kind === 'limit-rating' && todo.problem && savedProblem) R.banner = { kind: 'warn', icon: 'clock', text: 'Problem sent. You rated 40 places today, so the stars are not saved. They are back tomorrow.' };
    render('#rp-send'); say(R.banner.text);
  }
  function say(t) { const l = $('#live') || $('#ch-live'); if (!l) return; l.textContent = ''; setTimeout(() => { l.textContent = t; }, 30); }

  function keepSheet() {
    const row = (ic, t) => '<li>' + icon(ic) + '<span>' + t + '</span></li>';
    ui.sheet.open({ title: 'What we keep', html: '<h3 class="sec">A rating</h3><ul class="keep">' + row('star', 'Your stars, for the whole place and any parts you tap') + row('clock', 'Visit month and who you are, if you add them') + row('settings', 'Your comment: saved for research, never published') + row('list', 'A random code for this device, to keep one rating per place') + '</ul><h3 class="sec">A problem</h3><ul class="keep">' + row('alert', 'The problem, your comment and the place') + row('image', 'Your photo, if you add one, without location data') + row('pin', 'The problem, your comment and your photo show on the place\u2019s page') + row('map', 'A street problem shows on the map and in routes, with your note and photos') + row('settings', 'Your device type and the page address') + row('send', 'Your email or phone, only if you add it') + '</ul><h3 class="sec">We do not keep</h3><ul class="keep">' + row('no', 'No name or account') + row('no', 'No IP address in our tables') + row('no', 'Your contact and a rating\u2019s comment are never shown to the public') + '</ul><p class="muted small">The average of all stars is public, and so is a problem at a place or on a street: its type, date, comment and photos. The team and researchers read everything else. Problems are deleted after 24 months, and you can delete one right after sending.</p><button type="button" class="btn btn-primary block" data-sheet-close data-autofocus>Got it</button>' });
  }
  function deleteSheet(id) {
    const m = mine().find((x) => x.k === 'problem' && x.id === id);
    let s;
    s = ui.sheet.open({ title: 'Delete this report?', html: '<p class="muted">We remove the text and photo. ' + (R.outcome && R.outcome.rating ? 'Your rating stays. ' : '') + 'This cannot be undone.</p><p class="small muted" id="rp-del-msg" role="status" aria-live="polite"></p><button type="button" class="btn btn-secondary block" data-sheet-close data-autofocus>Keep report</button><button type="button" class="btn btn-danger block" data-really>' + icon('trash') + '<span>Delete report</span></button>' });
    $('[data-really]', s.el).addEventListener('click', async (e) => {
      const b = e.currentTarget; b.disabled = true;
      try {
        const r = await rpc('delete_problem_report', { p_report_id: id, p_device_id: DEVICE });
        if (!r.ok) throw new Error('delete failed');
        await r.json();
        setMine(mine().filter((x) => !(x.k === 'problem' && x.id === id)));
        if (R && R.place) atlas.emit('atlas:report-sent', { placeId: R.place.id, region: R.place.region });
        s.close();
        if (R) { R.view = R.view === 'mine' ? 'mine' : 'deleted'; render(); }
      } catch (err) { b.disabled = false; $('#rp-del-msg', s.el).textContent = 'It could not be deleted just now. Please try again.'; }
    });
    void m;
  }

  // ---- events
  document.addEventListener('click', (e) => {
    if (!root || !root.contains(e.target)) return;
    // a tap on a severity, also on the one already chosen, answers the third step
    if (e.target.name === 'rp-sev' && !R.sTouched) { R.sTouched = true; R.sSev = e.target.value; render('input[name=rp-sev]:checked'); return; }
    const t = e.target.closest('[data-act],[data-w],[data-pid],[data-places],[data-what],[data-sq],[data-spick],[data-srm],[data-typed],[data-tfind],[data-tres],[data-cfind],[data-change],[data-part],[data-who],[data-problem],[data-cam],[data-pick],[data-rm],[data-fix],[data-del],[data-change-rating]');
    if (!t) return;
    const d = t.dataset;
    if (d.act === 'close' || d.act === 'done') { close(); return; }
    if (d.act === 'back') { if (R.view === 'form') close(); else { R.view = 'form'; render(); } return; }
    if (d.act === 'keep') { keepSheet(); return; }
    if (d.act === 'mine') { R.view = 'mine'; render(); return; }
    if (d.act === 'form') { R.view = 'form'; render(); return; }
    if (d.act === 'again') { const keep = opener; close({ noFocus: true }); open(null, keep); return; }
    if (d.act === 'again-place') { const p = R.place, keep = opener; close({ noFocus: true }); open(p ? { placeId: p.id, name: p.name, region: p.region } : null, keep); const pr = $('[data-problem="blocked"]', root); if (pr) pr.focus(); return; }
    if (d.act === 'change') { const p = R.place, keep = opener; close({ noFocus: true }); open(p ? { placeId: p.id, name: p.name, region: p.region } : null, keep); return; }
    if ('what' in d) { toggleWhat(); return; }
    if ('places' in d) { R.whereOpen = !R.whereOpen; R.whatOpen = false; render(R.whereOpen ? '#rp-pq' : '[data-places]'); return; }
    if ('change' in d && R.spot) { R.wEdit = !R.wEdit; R.whereOpen = false; R.whatOpen = false; render(R.wEdit ? '[data-w="locate"]' : '#rp-place [data-change]'); return; }   // the street form: the ways to choose show again
    if ('change' in d) { R.whereOpen = !R.whereOpen; R.whatOpen = false; render(R.whereOpen ? '#rp-pq' : '#rp-place [data-change]'); return; }
    if ('w' in d) { if (d.w === 'locate') locate(); else if (d.w === 'coords') openCoords(); else { R.whereOpen = false; R.wEdit = false; R.mapOpen = true; R.coordOpen = false; render(); } return; }
    if ('pid' in d) { usePick(d.pid); return; }
    if ('sq' in d) { R.sCat = d.sq; R.whatOpen = false; render('#rp-what [data-what]'); return; }
    if ('spick' in d) { $('#rp-sfile', root).click(); return; }
    if ('srm' in d) { const [x] = R.sPhotos.splice(+d.srm, 1); if (x) URL.revokeObjectURL(x.url); render('[data-spick]'); return; }
    if ('typed' in d) { R.typedOpen = true; render('#rp-tq'); return; }
    if ('tfind' in d) { runTyped(); return; }
    if ('cfind' in d) { runCoords(); return; }
    if ('tres' in d) { const x = (R.tres || [])[+d.tres]; if (x) { R.typedOpen = false; R.tres = null; setSpot(x.lat, x.lon, 'typed', null); } return; }
    if ('changeRating' in d) { const keep = opener; close({ noFocus: true }); open({ placeId: d.changeRating }, keep); return; }
    if ('del' in d) { deleteSheet(d.del); return; }
    if ('part' in d) { const k = d.part, v = +d.v; R.parts[k] = R.parts[k] === v ? null : v; saveDraft(); render('[data-part="' + k + '"][data-v="' + v + '"]'); return; }
    if ('who' in d) { R.who = R.who === d.who ? '' : d.who; saveDraft(); render('[data-who="' + d.who + '"]'); return; }
    if ('problem' in d) { R.problem = R.problem === d.problem ? '' : d.problem; R.errors = R.errors.filter((x) => x[0] !== 'problem' && x[0] !== 'photo' && !(x[0] === 'stars' && R.problem)); saveDraft(); render('[data-problem="' + d.problem + '"]'); return; }
    if ('cam' in d) { $('#rp-cam', root).click(); return; }
    if ('pick' in d) { $('#rp-file', root).click(); return; }
    if ('rm' in d) { if (R.photoUrl) URL.revokeObjectURL(R.photoUrl); R.photo = R.photoUrl = null; R.photoMsg = 'Photo removed.'; R.photoErr = ''; R.errors = R.errors.filter((x) => x[0] !== 'photo'); render('[data-pick]'); return; }
    if ('fix' in d) {
      e.preventDefault();
      const map = { place: '#rp-place [data-change]', stars: 'input[name=rp-star]', problem: '[data-problem]', comment: '#rp-comment', photo: '[data-pick]' };
      if (d.fix === 'comment' || d.fix === 'photo') { R.openExtra = true; const ex = $('#rp-extra', root); if (ex) ex.open = true; }
      const el = $(map[d.fix], root); if (el) el.focus();
    }
  });
  // ui.sheet binds only the first [data-sheet-close]: make every close button in a modal sheet close it (B0 gap, see docs/ui_components.md)
  document.addEventListener('click', (e) => { const b = e.target.closest('.sheet.modal [data-sheet-close]'); if (!b) return; const first = b.closest('.sheet.modal').querySelector('[data-sheet-close]'); if (first !== b) first.click(); });
  document.addEventListener('submit', (e) => { if (root && root.contains(e.target)) { e.preventDefault(); send(); } });
  document.addEventListener('change', (e) => {
    if (!root || !root.contains(e.target)) return;
    const t = e.target;
    if (t.name === 'rp-star') { R.stars = +t.value; R.errors = R.errors.filter((x) => x[0] !== 'stars'); saveDraft(); render('input[name=rp-star]:checked'); }
    else if (t.id === 'rp-visit') { R.visit = t.value; saveDraft(); }
    else if (t.name === 'rp-sev') { R.sSev = t.value; if (!R.sTouched) { R.sTouched = true; render('input[name=rp-sev]:checked'); } }
    else if (t.name === 'rp-psev') { R.sev = t.value; saveDraft(); }
    else if (t.id === 'rp-sfile') { addSpotFiles(t.files); t.value = ''; }
    else if (t.id === 'rp-cam' || t.id === 'rp-file') { takePhoto(t.files[0]); t.value = ''; }
  });
  document.addEventListener('input', (e) => {
    if (!root || !root.contains(e.target)) return;
    if (e.target.id === 'rp-comment') { R.comment = e.target.value; saveDraft(); const c = $('#rp-count', root); if (c) c.textContent = R.comment.length + ' of ' + limit(); e.target.toggleAttribute('aria-invalid', R.comment.length > limit()); if (R.comment.length > limit()) e.target.setAttribute('aria-invalid', 'true'); else e.target.removeAttribute('aria-invalid'); }
    else if (e.target.id === 'rp-contact') { R.contact = e.target.value; saveDraft(); }
    else if (e.target.id === 'rp-pq') { R.wq = e.target.value; const l = $('#rp-menu .pl-list', root); if (l) l.innerHTML = placeRows(); }
    else if (e.target.id === 'rp-tq') { R.tq = e.target.value; }
    else if (e.target.id === 'rp-cq') { R.cq = e.target.value; if (R.cErr) { R.cErr = ''; paintCoord(true); } }
    else if (e.target.id === 'rp-snote') { R.sNote = e.target.value; }
  });
  document.addEventListener('keydown', (e) => { if (!root || !R || e.key !== 'Enter') return; if (e.target.id === 'rp-tq') { e.preventDefault(); runTyped(); } else if (e.target.id === 'rp-cq') { e.preventDefault(); runCoords(); } else if (e.target.id === 'rp-pq') e.preventDefault(); });
  // a pasted pair needs no second tap: the pin goes there at once
  document.addEventListener('paste', (e) => { if (!root || !R || e.target.id !== 'rp-cq') return; setTimeout(() => { if (!R || !R.coordOpen) return; const q = $('#rp-cq', root); if (!q) return; R.cq = q.value; if (ST().parseCoords(R.cq)) runCoords(); }, 0); });
  document.addEventListener('toggle', (e) => { if (!root || !R) return; if (e.target.id === 'rp-more') R.openMore = e.target.open; if (e.target.id === 'rp-extra') R.openExtra = e.target.open; }, true);
  ['atlas:open-saved', 'atlas:open-ask'].forEach((n) => document.addEventListener(n, () => { if (root) close({ noFocus: true }); }));
  if (CFG) atlas.on('atlas:open-report', (d) => open(d || {}));
  window.AtlasReport = { open, close, setPlaces, state: () => R, PLACES, validate: () => R && validate() };
})();
