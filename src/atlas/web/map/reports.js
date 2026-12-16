/* Reported problems on the place card, shown like reviews (D-136). A strip of the visitors' photos to swipe through, then
   the newest report with the problem type, how long ago and the visitor's note; "See more" opens the rest in the card, and
   Place details lists all of them.
   A photo opens large with its note, with Previous and Next.
   The database gives only the place, the type, the date, and the note and photo of reports whose form said they would be
   shown (place_reports and place_report_photo in supabase/problem_reports.sql); the contact never comes to the browser.
   The page asks once for the whole city, so the database is not told which place you open; only a photo is asked for by
   place. Nothing shows when a place has no reports, when the database does not answer, or before the script has been run.
   With ?reportsdemo=1 in the page address every place shows four sample reports and nothing is asked of the database.
   Plain ES2019. */
(function () {
  'use strict';
  const ui = atlas.ui, icon = ui.icon, esc = ui.esc;
  const DEMO = /[?&]reportsdemo=1/.test(location.search);
  const KIND = {   // the five categories of the database, in the words of the form
    blocked_or_broken: ['Blocked or broken', 'alert'],
    wrong_info: ['Wrong information', 'info'],
    less_accessible: ['Harder to use than shown', 'alert'],
    missing_info: ['Something missing', 'info'],
    other: ['Other problem', 'info'],
  };
  const CARD_MAX = 1, STRIP_MAX = 12, KEEP_MS = 5 * 60 * 1000;
  const CHIP = /^(Blocked|Broken lift|Wrong info|Other)(?::\s*([\s\S]*))?$/i;   // the form sends the chip's name when no note was typed
  const cfg = () => window.__RATECFG || null;
  const hdr = (c) => Object.assign({ apikey: c.key, 'Content-Type': 'application/json' }, c.key.startsWith('eyJ') ? { Authorization: 'Bearer ' + c.key } : {});
  const rpc = (name, body) => { const c = cfg(); return fetch(c.url + '/rest/v1/rpc/' + name, { method: 'POST', headers: hdr(c), body: JSON.stringify(body) }); };
  const lists = new Map();    // city -> { at, by (place id -> its reports, once answered), wait (the request) }
  const photos = new Map();   // place id + report code -> the request for its picture
  let off = false;            // the database has no place_reports yet: stop asking on this page

  function ago(iso) {
    const d = Math.floor((Date.now() - new Date(iso).getTime()) / 864e5);
    if (!(d > 0)) return 'Today';
    if (d === 1) return 'Yesterday';
    if (d < 14) return d + ' days ago';
    if (d < 60) return Math.floor(d / 7) + ' weeks ago';
    return Math.floor(d / 30) + ' months ago';
  }
  function row(r) {
    let title = KIND[r.category][0], note = typeof r.note === 'string' ? r.note.trim() : '';
    const m = CHIP.exec(note);
    if (m) { if (/^broken lift$/i.test(m[1])) title = 'Broken lift'; note = (m[2] || '').trim(); }
    return { ref: String(r.ref), category: r.category, title, when: ago(r.created_at), note, has_photo: !!r.has_photo };
  }
  function byPlace(rows) {   // keep only rows we understand, grouped by place, newest first as the database sent them
    const by = new Map();
    (Array.isArray(rows) ? rows : []).forEach((r) => {
      if (!r || !r.link_id || !r.ref || !KIND[r.category] || isNaN(new Date(r.created_at))) return;
      if (!by.has(r.link_id)) by.set(r.link_id, []);
      by.get(r.link_id).push(row(r));
    });
    return by;
  }
  const NONE = new Map();

  // ---- demo: four sample reports for every place, pictures drawn here
  const demoRows = () => [
    [3, 'blocked_or_broken', true, 'The automatic door at the north entrance does not open. I waited until someone held it for me.'],
    [15, 'blocked_or_broken', true, 'Broken lift'],
    [38, 'wrong_info', true, 'The accessible restroom is on the second floor, not the first.'],
    [52, 'other', false, 'Other'],
  ].map(([d, c, p, n], i) => row({ ref: 'DEMO000' + (i + 1), category: c, created_at: new Date(Date.now() - d * 864e5).toISOString(), has_photo: p, note: n }));
  function demoPhoto(ref) {
    const c = document.createElement('canvas'); c.width = 640; c.height = 480;
    const g = c.getContext('2d'), n = +ref.slice(-1);
    g.fillStyle = ['#8FA3AD', '#A89F91', '#9DB09A'][n - 1] || '#8FA3AD'; g.fillRect(0, 0, 640, 480);
    g.fillStyle = ['#5E7078', '#7C7468', '#667A64'][n - 1] || '#5E7078'; g.fillRect(0, 300, 640, 180);
    g.fillStyle = '#F2C14E'; g.fillRect(250 - n * 40, 190, 180, 150);
    g.fillStyle = '#1B2A30'; g.font = '600 30px sans-serif'; g.fillText('Sample photo ' + n, 24, 48);
    return c.toDataURL('image/jpeg', 0.7);
  }

  // ---- data
  function load(region) {
    const hit = lists.get(region);
    if (hit && Date.now() - hit.at < KEEP_MS) return hit.wait;
    const e = { at: Date.now(), by: null, wait: null };
    e.wait = (DEMO ? Promise.resolve({ get: demoRows })
      : !cfg() || off || !region ? Promise.resolve(NONE)
        : rpc('place_reports', { p_region: region }).then((r) => { if (r.status === 404) off = true; return r.ok ? r.json() : []; }).then(byPlace))
      .catch(() => { lists.delete(region); return NONE; })   // offline or blocked: show nothing now, ask again next time
      .then((by) => { e.by = by; return by; });
    lists.set(region, e);
    return e.wait;
  }
  function photo(id, ref) {
    const k = id + ' ' + ref;
    if (!photos.has(k)) {
      photos.set(k, (DEMO ? Promise.resolve(demoPhoto(ref))
        : rpc('place_report_photo', { p_link_id: id, p_ref: ref }).then((r) => (r.ok ? r.json() : null))
          .then((b) => (typeof b === 'string' && b.length > 100 ? 'data:image/jpeg;base64,' + b.replace(/\s+/g, '') : null)))
        .catch(() => { photos.delete(k); return null; }));
    }
    return photos.get(k);
  }

  // ---- drawing
  const photoName = (r, n, of) => 'Photo ' + n + ' of ' + of + ': ' + r.title.toLowerCase() + ', ' + r.when.toLowerCase();
  function stripHtml(rows) {
    const withPhoto = rows.filter((r) => r.has_photo).slice(0, STRIP_MAX);
    if (!withPhoto.length) return '';
    return '<ul class="repstrip" aria-label="Photos from visitors">' + withPhoto.map((r, n) => '<li data-ref="' + esc(r.ref) + '"><button type="button" class="repphoto" data-rep-photo="' + esc(r.ref) + '" aria-label="' + esc(photoName(r, n + 1, withPhoto.length)) + '. Open"><img alt="">' + icon('image') + '</button></li>').join('') + '</ul>';
  }
  const rowHtml = (r, hide) => '<li' + (hide ? ' hidden' : '') + '>' + icon(KIND[r.category][1]) + '<div><p class="h"><span class="w">' + esc(r.title) + '</span><span class="t">' + r.when + '</span></p>'
    + (r.note ? '<p class="n">' + esc(r.note) + '</p>' : '') + '</div></li>';
  function html(rows, o) {
    if (!rows.length) return '';
    const more = o.max ? Math.max(0, rows.length - o.max) : 0;   // on the card the rest waits behind "See more"
    const list = '<ul class="replist' + (o.max ? '' : ' lines') + '" id="' + o.lid + '-l" aria-labelledby="' + o.lid + '">' + rows.map((r, n) => rowHtml(r, o.max && n >= o.max)).join('') + '</ul>';
    if (!o.max) return '<h3 class="sec" id="' + o.lid + '">Reported by visitors</h3>' + stripHtml(rows) + list;
    return '<div class="repbox"><p class="lbl" id="' + o.lid + '">Reported by visitors</p>' + stripHtml(rows) + list
      + (more > 0 ? '<button type="button" class="linkbtn" data-rep-more="' + more + '" aria-expanded="false" aria-controls="' + o.lid + '-l"><span>See ' + more + ' more</span>' + icon('down') + '</button>' : '') + '</div>';
  }
  function draw(el, id, rows, o) {
    el.innerHTML = html(rows, o);
    el.hidden = !rows.length;
    el.__rows = rows;
    const strip = el.querySelector('.repstrip');
    if (!strip) return;
    const fill = (li) => photo(id, li.dataset.ref).then((src) => {
      if (!li.isConnected) return;
      if (!src) { li.remove(); if (!strip.children.length) strip.remove(); return; }   // the photo is gone: no empty tile
      li.querySelector('img').src = src; li.classList.add('ready');
    });
    // a photo is fetched when its tile comes near the visible part of the strip, so a long strip costs nothing until it is swiped
    const io = 'IntersectionObserver' in window ? new IntersectionObserver((seen) => seen.forEach((x) => { if (x.isIntersecting) { io.unobserve(x.target); fill(x.target); } }), { root: strip, rootMargin: '0px 300px' }) : null;
    strip.querySelectorAll('li').forEach((li) => (io ? io.observe(li) : fill(li)));
  }
  /** Fill a slot in the panel with the reports of one place. o: { region, i: the place's index, max: how many rows (0 = all) }. */
  function mount(el, id, o) {
    if (!el || !id) return;
    o = Object.assign({ max: CARD_MAX, lid: 'rep-h-' + (o && o.max === 0 ? 'd' : 'c') }, o);
    el.dataset.forPlace = id; el.dataset.repMax = o.max; el.dataset.repI = o.i; el.dataset.repRegion = o.region || '';
    const hit = lists.get(o.region);
    if (hit && hit.by && Date.now() - hit.at < KEEP_MS) { draw(el, id, hit.by.get(id) || [], o); return; }   // already known: no flicker
    load(o.region).then((by) => { if (el.isConnected && el.dataset.forPlace === id) draw(el, id, by.get(id) || [], o); });
  }

  // ---- the large photo: a sheet with the picture, its report and note, and Previous / Next when there are more.
  // `list` is [{ title, when, note, ic (icon name) or sign (svg), load() -> the picture's address }]; street reports use it too.
  function openViewer(list, at) {
    at = Math.max(0, Math.min(list.length - 1, at || 0));
    const node = document.createElement('div');
    node.className = 'repview';
    const sheet = ui.sheet.open({ title: 'Photo from a visitor', node });
    const name = (r, n) => 'Photo ' + n + ' of ' + list.length + ': ' + r.title.toLowerCase() + ', ' + r.when.toLowerCase();
    function show(focus) {
      const r = list[at], n = list.length;
      node.innerHTML = '<div class="pic"><img alt="' + esc(name(r, at + 1)) + '"></div>'
        + '<p class="h">' + (r.sign || icon(r.ic)) + '<span class="w">' + esc(r.title) + '</span><span class="t">' + esc(r.when) + '</span></p>'
        + (r.note ? '<p class="n">' + esc(r.note) + '</p>' : '')
        + (n > 1 ? '<div class="repnav"><button type="button" class="btn btn-secondary" data-rep-step="-1"' + (at === 0 ? ' disabled' : '') + '>' + icon('back') + '<span>Previous</span></button><p class="muted small" role="status" aria-live="polite">Photo ' + (at + 1) + ' of ' + n + '</p><button type="button" class="btn btn-secondary" data-rep-step="1"' + (at === n - 1 ? ' disabled' : '') + '><span>Next</span>' + icon('right') + '</button></div>' : '');
      r.load().then((src) => { const img = node.querySelector('.pic img'); if (img && list[at] === r && src) img.src = src; });
      if (focus) { const b = node.querySelector('[data-rep-step="' + focus + '"]:not([disabled])') || node.querySelector('[data-rep-step]:not([disabled])'); if (b) b.focus(); }
    }
    node.addEventListener('click', (e) => { const b = e.target.closest('[data-rep-step]'); if (!b || b.disabled) return; at += +b.dataset.repStep; show(b.dataset.repStep); });
    sheet.el.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { e.stopPropagation(); return; }   // Escape closes the photo only: the card under it stays open
      const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (step && list[at + step]) { at += step; show(String(step)); }
    });
    show();
  }
  function viewer(id, rows, ref) {
    const list = rows.filter((r) => r.has_photo).slice(0, STRIP_MAX);
    openViewer(list.map((r) => ({ title: r.title, when: r.when, note: r.note, ic: KIND[r.category][1], load: () => photo(id, r.ref) })), list.findIndex((r) => r.ref === ref));
  }
  // "See more" opens the rest of the reports in the card, and "Show fewer" folds them away again
  document.addEventListener('click', (e) => {
    const b = e.target.closest && e.target.closest('[data-rep-more]');
    if (!b) return;
    const open = b.getAttribute('aria-expanded') !== 'true', box = b.closest('.repbox');
    [...box.querySelectorAll('.replist li')].slice(CARD_MAX).forEach((li) => { li.hidden = !open; });
    box.classList.toggle('open', open);
    b.setAttribute('aria-expanded', String(open));
    b.firstChild.textContent = open ? 'Show fewer' : 'See ' + b.dataset.repMore + ' more';
  });
  document.addEventListener('click', (e) => {
    const b = e.target.closest && e.target.closest('[data-rep-photo]');
    const slot = b && b.closest('[data-reps]');
    if (slot && slot.__rows) viewer(slot.dataset.forPlace, slot.__rows, b.dataset.repPhoto);
  });
  // a report was sent or deleted here: ask again and redraw the slots on screen
  document.addEventListener('atlas:report-sent', (e) => {
    const id = e.detail && e.detail.placeId;
    if (!id) return;
    lists.delete(e.detail.region);
    document.querySelectorAll('[data-reps]').forEach((el) => { if (el.dataset.forPlace === id) { lists.delete(el.dataset.repRegion); mount(el, id, { region: el.dataset.repRegion, i: el.dataset.repI, max: +el.dataset.repMax }); } });
  });

  window.AtlasPlaceReports = { mount, load, photo, ago, openViewer, KIND, DEMO, CARD_MAX };
})();
