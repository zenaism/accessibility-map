/* App feedback: a Feedback button on the map for every visitor, and a one-screen form about the app itself (what is not
   working, or an idea). Plain ES2019. Loads after report.js and street.js and reuses the form's screen (the .ax.rp styles),
   the photo shrinking of AtlasStreet and the device id of the report form.
   Who sees the button: everybody, while the open code 'everyone' is switched on in the database (feedback_ping); it is a
   row of partner_links like any other (D-157). A browser that once opened a partner link (?partner=code) sends under
   that partner's code while it is switched on. Before supabase/app_feedback.sql has been run there is no button.
   With ?feedbackdemo=1 in the page address the button shows and nothing is sent: the feedback is kept on this device only.
   Talks to Supabase through submit_app_feedback, app_feedback_status and delete_app_feedback. Exposes window.AtlasFeedback. */
(function () {
  'use strict';
  const CFG = window.__RATECFG || null, ui = atlas.ui, icon = ui.icon, esc = ui.esc, ST = window.AtlasStreet;
  const DEMO = /[?&]feedbackdemo=1/.test(location.search);
  const $ = (s, r) => (r || document).querySelector(s);
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } },
  };
  const json = (k, d) => { try { return JSON.parse(store.get(k)) || d; } catch (e) { return d; } };
  const newId = () => (crypto.randomUUID ? crypto.randomUUID() : '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c) => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16)));
  let DEVICE = store.get('atlas-device');
  if (!DEVICE) { DEVICE = newId(); store.set('atlas-device', DEVICE); }
  const SVG = {   // two icons the foundation sprite does not have (Lucide megaphone and lightbulb, same stroke style)
    megaphone: '<path d="m3 11 18-5v12L3 14v-3z"/><path d="M11.6 16.8a3 3 0 1 1-5.8-1.6"/>',
    idea: '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/>',
  };
  const svg = (n) => '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + SVG[n] + '</svg>';
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const fmtDate = (ts) => { const d = new Date(ts); return d.getDate() + ' ' + MON[d.getMonth()]; };
  const LIMIT = 500, MIN = 5;
  const KINDS = [['problem', 'A problem'], ['idea', 'An idea']];
  const kindLabel = (k) => (KINDS.find((x) => x[0] === k) || [0, 'Feedback'])[1];
  const kindIcon = (k) => (k === 'idea' ? svg('idea') : k === 'problem' ? icon('alert') : svg('megaphone'));
  // what the team sets in the database -> the words a person reads next to their feedback
  const STATUS = { new: ['Sent', 'send', 'sent'], doing: ['Working on it', 'clock', 'list'], done: ['Fixed', 'check', 'done'] };
  const statusOf = (m) => {
    const s = STATUS[m.st] || STATUS.new;
    return s;
  };

  // ---- the partner link: the code is remembered by this browser and leaves the address bar
  const CODE = /^[a-z0-9][a-z0-9-]{2,39}$/;
  (function takeCode() {
    const m = /[?&]partner=([^&#]*)/.exec(location.search);
    if (!m) return;
    let c = '';
    try { c = decodeURIComponent(m[1]).toLowerCase(); } catch (e) { /* not a code */ }
    if (CODE.test(c)) store.set('atlas-partner', c);
    try { const u = new URL(location.href); u.searchParams.delete('partner'); history.replaceState(history.state, '', u.pathname + u.search + u.hash); } catch (e) { /* the address stays as it is */ }
  })();
  // Feedback is open to every visitor under the code OPEN. A browser with a partner link of its own sends under that
  // code while it is switched on, so the team still sees which partner a message came from.
  const OPEN = 'everyone';
  const linked = () => { const c = store.get('atlas-partner') || ''; return CODE.test(c) ? c : ''; };
  let using = '';                                                   // the code the database said yes to
  const partner = () => using || linked() || OPEN;
  const hdr = (extra) => Object.assign({ apikey: CFG.key }, CFG.key.startsWith('eyJ') ? { Authorization: 'Bearer ' + CFG.key } : {}, extra || {});
  const rpc = (name, body) => fetch(CFG.url + '/rest/v1/rpc/' + name, { method: 'POST', headers: hdr({ 'Content-Type': 'application/json' }), body: JSON.stringify(body) });
  async function readError(r) { let t = ''; try { t = (await r.json()).message || ''; } catch (x) { /* not json */ } return t || 'the server said ' + r.status; }
  async function ping(c) {
    const all = json('atlas-fb-ok', null) || {}, v = all[c] && typeof all[c] === 'object' ? all[c] : null;
    if (v && Date.now() - v.t < 600000) return !!v.ok;
    try {
      const r = await rpc('feedback_ping', { p_partner: c });
      if (!r.ok) return false;                                    // the database script has not been run yet
      const ok = (await r.json()) === true, keep = {};
      Object.keys(all).forEach((k) => { if (all[k] && typeof all[k] === 'object') keep[k] = all[k]; });
      keep[c] = { ok, t: Date.now() };
      store.set('atlas-fb-ok', JSON.stringify(keep));
      return ok;
    } catch (e) { return !!(v && v.ok); }                         // offline: what we knew last time
  }
  async function allowed() {
    if (DEMO) return true;
    if (!CFG) return false;
    const own = linked();
    if (own && await ping(own)) { using = own; return true; }
    if (await ping(OPEN)) { using = OPEN; return true; }
    return false;
  }

  // ---- what this device sent (kept in this browser only)
  const mine = () => json('atlas-fb-mine', []);
  const setMine = (l) => store.set('atlas-fb-mine', JSON.stringify(l.slice(0, 50)));
  const saveDraft = () => { if (F) store.set('atlas-fb-draft', F.kind || F.text ? JSON.stringify({ kind: F.kind, text: F.text, id: F.id }) : ''); };

  // ---- the button: lower right corner of the map; on a phone it stays just above the list
  let btn = null;
  function place() {
    if (!btn) return;
    const wrap = btn.parentElement, panel = $('#panel');
    if (!panel || matchMedia('(min-width: 900px)').matches) { btn.style.bottom = ''; btn.classList.remove('away'); return; }
    const w = wrap.getBoundingClientRect(), p = panel.getBoundingClientRect(), z = $('.zoom', wrap);
    const bottom = Math.max(0, w.bottom - p.top) + 10;
    btn.style.bottom = bottom + 'px';
    // when the list is pulled up there is no room under the map buttons: the button steps aside until the list is lower
    btn.classList.toggle('away', w.bottom - bottom - btn.offsetHeight < (z ? z.getBoundingClientRect().bottom : 0) + 8);
  }
  async function mount() {
    const wrap = $('.mapwrap');
    if (!wrap || btn || !(await allowed())) return;
    btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'btn btn-secondary fb-btn'; btn.id = 'fb-open';
    btn.innerHTML = svg('megaphone') + '<span>Feedback</span>';
    btn.addEventListener('click', () => open(btn));
    wrap.insertBefore(btn, $('.credit', wrap));
    place();
    const panel = $('#panel');
    if (panel && window.ResizeObserver) new ResizeObserver(place).observe(panel);
    addEventListener('resize', place);
  }

  // ---- the form
  let F = null, root = null, opener = null, held = [];
  const fresh = () => ({ view: 'form', kind: '', text: '', photo: null, photoUrl: null, photoMsg: '', photoErr: '', errors: [], banner: null, busy: false, id: newId(), ref: null });
  function open(op) {
    if (root || $('.ax.rp')) return;
    opener = op || document.activeElement;
    F = fresh();
    const d = json('atlas-fb-draft', null);
    if (d) { F.kind = d.kind || ''; F.text = String(d.text || '').slice(0, LIMIT); if (d.id) F.id = d.id; }
    root = document.createElement('div');
    root.className = 'ax rp fbk';
    root.setAttribute('role', 'dialog'); root.setAttribute('aria-modal', 'true'); root.setAttribute('aria-labelledby', 'fb-title');
    document.body.appendChild(root);
    held = [];
    [...document.body.children].filter((c) => c !== root && !c.classList.contains('only-phone') && !c.classList.contains('portal') && c.id !== 'live' && c.tagName !== 'SCRIPT').forEach((c) => { if (!c.inert) { c.inert = true; held.push(c); } });
    document.addEventListener('keydown', onKey, true);
    root.addEventListener('click', onClick);
    root.addEventListener('input', onInput);
    root.addEventListener('change', onChange);
    root.addEventListener('submit', (e) => { e.preventDefault(); send(); });
    render(null, true);
  }
  function close() {
    if (!root) return;
    document.removeEventListener('keydown', onKey, true);
    if (F.photoUrl) URL.revokeObjectURL(F.photoUrl);
    root.remove(); root = null;
    held.forEach((c) => { c.inert = false; }); held = [];
    if (opener && document.contains(opener)) opener.focus();
    F = null;
  }
  function onKey(e) {
    if (document.querySelector('.sheet.modal')) return;   // a sheet on top handles its own keys
    if (e.key === 'Escape') { e.preventDefault(); close(); return; }
    if (e.key !== 'Tab' || !root) return;
    const f = [...root.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),textarea:not([disabled])')].filter((n) => n.offsetParent !== null && !n.closest('.rp-hp'));
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (!root.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
    else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
  const errFor = (k) => { const e = F.errors.find((x) => x[0] === k); return e ? '<p class="err" id="fb-' + k + '-err">' + icon('alert') + '<span>' + esc(e[1]) + '</span></p>' : ''; };
  function bannerHtml() {
    const parts = [];
    if (F.errors.length) parts.push('<div class="banner errsum" id="fb-errsum" tabindex="-1" aria-labelledby="fb-errsum-h">' + icon('alert') + '<div><b id="fb-errsum-h">Fix ' + F.errors.length + ' thing' + (F.errors.length > 1 ? 's' : '') + ' to send</b><ul>' + F.errors.map((e) => '<li><a href="#" data-fix="' + e[0] + '">' + esc(e[2] || e[1]) + '</a></li>').join('') + '</ul></div></div>');
    if (F.banner) { const b = F.banner; parts.push('<div class="banner ' + (b.kind === 'info' ? 'info' : b.kind === 'error' ? 'errsum' : '') + '" role="status">' + icon(b.icon || 'alert') + '<span>' + esc(b.text) + '</span>' + (b.tryAgain ? '<button type="button" class="btn btn-secondary" data-act="send">Try again</button>' : '') + '</div>'); }
    return parts.join('');
  }
  function formHtml() {
    const bad = F.errors.some((e) => e[0] === 'text');
    return bannerHtml()
      + '<p class="muted fb-lead">Tell us what is not working in the app, or what would make it better.</p>'
      + '<fieldset class="group" id="fb-kind"><legend class="h2s">Is it a problem or an idea? <span class="tag">Optional</span></legend><div class="chip-grid">'
      + KINDS.map(([k, l]) => '<button type="button" class="chip" data-kind="' + k + '" aria-pressed="' + (F.kind === k) + '">' + icon('check', 'tick') + kindIcon(k) + '<span>' + l + '</span></button>').join('') + '</div></fieldset>'
      + '<div class="field"><label class="lbl" for="fb-text">Your feedback <span class="tag req">required</span></label>'
      + '<textarea class="textarea" id="fb-text" rows="4" maxlength="' + LIMIT + '" aria-describedby="fb-text-hint fb-text-err"' + (bad ? ' aria-invalid="true"' : '') + '>' + esc(F.text) + '</textarea>'
      + '<div class="hint rp-hint-row"><span id="fb-text-hint">A sentence is enough. No names or phone numbers.</span><span id="fb-count" aria-live="off">' + F.text.length + ' of ' + LIMIT + '</span></div>' + errFor('text') + '</div>'
      + '<div class="field"><span class="lbl" id="fb-photo-l">Photo or screenshot <span class="tag">Optional</span></span>'
      + '<div class="rowbtns" role="group" aria-labelledby="fb-photo-l">' + (matchMedia('(pointer:coarse)').matches ? '<button type="button" class="btn btn-secondary" data-cam>' + icon('camera') + '<span>Take photo</span></button>' : '') + '<button type="button" class="btn btn-secondary" data-pick aria-describedby="fb-photo-hint">' + icon('image') + '<span>Choose photo</span></button></div>'
      + '<input type="file" id="fb-cam" accept="image/*" capture="environment" hidden><input type="file" id="fb-file" accept="image/*" hidden>'
      + '<p class="hint" id="fb-photo-hint">Shrinks to about 200 KB. No location data. Only our team sees it.</p>'
      + (F.photoErr ? '<p class="err" id="fb-photo-err">' + icon('alert') + '<span>' + esc(F.photoErr) + '</span></p>' : '')
      + (F.photo ? '<div class="photo-prev"><div class="thumb"><img alt="Preview of the photo you added" src="' + F.photoUrl + '" style="width:56px;height:56px;object-fit:cover;border-radius:10px"></div><div style="flex:1"><b>Photo ready</b><div class="muted small">' + Math.round(F.photo.size / 1024) + ' KB</div></div><button type="button" class="btn btn-secondary" data-rm>' + icon('trash') + '<span>Remove</span></button></div>' : '')
      + '<p class="small muted" id="fb-pmsg" role="status" aria-live="polite">' + esc(F.photoMsg) + '</p></div>'
      + '<div class="rp-hp vh" aria-hidden="true"><label>Website<input type="text" id="fb-web" tabindex="-1" autocomplete="off"></label></div>'
      + '<p><button type="button" class="btn btn-ghost" data-act="mine">' + icon('list') + '<span>My feedback on this device</span></button></p>';
  }
  function doneHtml() {
    return '<div class="done"><span class="bigcheck">' + icon('check') + '</span><h2 id="fb-done-h" tabindex="-1" class="h1">Thank you</h2><p class="muted">Your feedback was sent. Your code is <b>' + esc(F.ref) + '</b></p>'
      + '<ol class="timeline"><li>' + icon('check') + '<div><b>Feedback sent</b><div class="muted small">' + kindLabel(F.kind) + (F.photo ? ' · 1 photo' : '') + '</div></div></li>'
      + '<li>' + icon('clock') + '<div><b>Our team reads it</b><div class="muted small">It is not shown on the map</div></div></li></ol>'
      + '<button type="button" class="btn btn-primary block" data-act="close">Done</button>'
      + '<button type="button" class="btn btn-secondary block" data-act="mine">' + icon('list') + '<span>See my feedback</span></button></div>';
  }
  function mineHtml() {
    const l = mine();
    return '<div class="banner info" role="note">' + icon('alert') + '<span>This list is only on this device. Clearing browser data removes it.</span></div>'
      + (l.length ? '<ul class="plain">' + l.map((m) => {
        const s = statusOf(m);
        return '<li class="mine"><span class="tile-ic">' + kindIcon(m.kind) + '</span><div><b>' + kindLabel(m.kind) + '</b> <span class="fb-st ' + s[2] + '">' + icon(s[1]) + s[0] + '</span>'
          + '<div class="muted small">' + esc(m.text) + '</div>' + (m.reply ? '<div class="small fb-reply">' + esc(m.reply) + '</div>' : '')
          + '<div class="muted small">Sent ' + fmtDate(m.ts) + ' · Code ' + esc(m.ref) + (m.photo ? ' · Photo' : '') + '</div></div>'
          + '<button type="button" class="btn btn-danger" data-del="' + esc(m.id) + '">' + icon('trash') + '<span>Delete<span class="vh"> feedback ' + esc(m.ref) + '</span></span></button></li>';
      }).join('') + '</ul>'
        : '<div class="state"><span class="big">' + icon('list') + '</span><p class="lead">Nothing here yet</p><p class="muted">Feedback you send from this device shows up here.</p></div>')
      + '<p class="muted small">Feedback is kept up to 24 months. Delete removes the text and photo.</p>';
  }
  function render(focus, first) {
    if (!root) return;
    const scrollTop = ($('.rp-scroll', root) || {}).scrollTop || 0, view = F.view;
    root.innerHTML = '<header class="appbar">'
      + (view === 'mine' ? '<button type="button" class="btn btn-icon btn-ghost" data-act="form" aria-label="Back to the form">' + icon('back') + '</button>' : '<span class="fb-ic">' + svg('megaphone') + '</span>')
      + '<h1 class="title" id="fb-title" tabindex="-1">' + (view === 'mine' ? 'My feedback' : 'Feedback') + '</h1>'
      + '<button type="button" class="btn btn-icon btn-ghost" data-act="close" aria-label="Close">' + icon('close') + '</button></header>'
      + '<form class="rp-form" novalidate><div class="rp-scroll">' + (view === 'form' ? formHtml() : view === 'mine' ? mineHtml() : doneHtml()) + '</div>'
      + (view === 'form' ? '<div class="rp-foot">' + (F.busy ? '<p class="small muted" role="status" aria-live="polite">' + icon('spinner', 'spin') + ' Sending your feedback</p>' : '')
        + '<p class="rp-priv">' + icon('yes') + '<span>No name needed. We keep your feedback, device type and page address. <button type="button" class="link" data-act="keep">What we keep</button></span></p>'
        + '<button type="submit" class="btn btn-primary block" id="fb-send"' + (F.busy ? ' aria-busy="true" disabled' : '') + '>' + icon(F.busy ? 'spinner' : 'send', F.busy ? 'spin' : '') + '<span>' + (F.busy ? 'Sending' : 'Send feedback') + '</span></button></div>'
        : view === 'mine' ? '<div class="rp-foot"><button type="button" class="btn btn-primary block" data-act="form">' + svg('megaphone') + '<span>Send feedback</span></button></div>' : '')
      + '</form>';
    const sc = $('.rp-scroll', root); sc.scrollTop = first ? 0 : scrollTop;
    if (focus) { const el = $(focus, root); if (el) { el.focus({ preventScroll: true }); if (focus === '#fb-errsum') sc.scrollTop = 0; } }
    else if (first || view !== 'form') { const h = $('#fb-done-h', root) || $('#fb-title', root); if (h) h.focus({ preventScroll: true }); }
  }
  function say(t) { const l = $('#live') || $('#ch-live'); if (!l) return; l.textContent = ''; setTimeout(() => { l.textContent = t; }, 30); }

  // ---- changing things
  async function takePhoto(file) {
    if (!file) return;
    F.photoErr = ''; F.photoMsg = 'Preparing your photo…';
    const t = $('#fb-pmsg', root); if (t) t.textContent = F.photoMsg;
    try { const blob = await ST.shrinkPhoto(file); if (!F) return; if (F.photoUrl) URL.revokeObjectURL(F.photoUrl); F.photo = blob; F.photoUrl = URL.createObjectURL(blob); F.photoMsg = 'Photo added.'; }
    catch (e) { if (!F) return; F.photoMsg = ''; F.photoErr = e.message || 'The photo could not be used.'; }
    render('[data-pick]');
  }
  async function loadStatus() {
    const l = mine().filter((m) => !m.demo);
    if (DEMO || !CFG || !l.length) return;
    try {
      const r = await rpc('app_feedback_status', { p_device_id: DEVICE, p_ids: l.map((m) => m.id) });
      if (!r.ok) return;
      const by = {};
      (await r.json()).forEach((x) => { by[x.id] = x; });
      setMine(mine().map((m) => (by[m.id] ? Object.assign({}, m, { st: by[m.id].status, reply: by[m.id].team_reply || '' }) : m)));
      if (F && F.view === 'mine') render();
    } catch (e) { /* the list still shows what this device knows */ }
  }
  function keepSheet() {
    const row = (ic, t) => '<li>' + icon(ic) + '<span>' + t + '</span></li>';
    ui.sheet.open({ title: 'What we keep', html: '<h3 class="sec">Your feedback</h3><ul class="keep">' + row('alert', 'What you wrote, and whether it is a problem or an idea') + row('image', 'Your photo or screenshot, if you add one, without location data') + row('settings', 'Your device type, the page address and the city on the map') + row('list', 'A random code for this device, and the partner link, if you came through one') + '</ul><h3 class="sec">We do not keep</h3><ul class="keep">' + row('no', 'No name or account') + row('no', 'No position and no IP address in our tables') + '</ul><p class="muted small">Only our team reads feedback. It is not shown on the map. It is deleted after 24 months, and you can delete yours sooner under My feedback on this device.</p><button type="button" class="btn btn-primary block" data-sheet-close>Got it</button>' });
  }
  function deleteSheet(id) {
    const m = mine().find((x) => x.id === id);
    if (!m) return;
    const s = ui.sheet.open({ title: 'Delete this feedback?', html: '<p class="muted">We remove the text and photo. This cannot be undone.</p><p class="small muted" id="fb-del-msg" role="status" aria-live="polite"></p><button type="button" class="btn btn-secondary block" data-sheet-close data-autofocus>Keep feedback</button><button type="button" class="btn btn-danger block" data-really>' + icon('trash') + '<span>Delete feedback</span></button>' });
    $('[data-really]', s.el).addEventListener('click', async (e) => {
      const b = e.currentTarget; b.disabled = true;
      try {
        if (!m.demo && !DEMO) { const r = await rpc('delete_app_feedback', { p_id: id, p_device_id: DEVICE }); if (!r.ok) throw new Error('delete failed'); await r.json(); }
        setMine(mine().filter((x) => x.id !== id));
        s.close();
        if (F) { render(); say('Feedback deleted.'); }
      } catch (err) { b.disabled = false; $('#fb-del-msg', s.el).textContent = 'It could not be deleted just now. Please try again.'; }
    });
  }

  // ---- sending
  const validate = () => (F.text.trim().length < MIN ? [['text', 'Write a few words so we know what to look at.', 'Write your feedback']] : []);
  async function send() {
    if (!F || F.busy) return;
    F.errors = validate(); F.banner = null;
    if (F.errors.length) { render('#fb-errsum'); return; }
    if (navigator.onLine === false && !DEMO) { saveDraft(); F.banner = { kind: 'info', icon: 'offline', text: 'You are offline. Your words are saved on this device.', tryAgain: true }; render('#fb-send'); return; }
    F.busy = true; render('#fb-send');
    try {
      let ref;
      if (DEMO) { await new Promise((res) => setTimeout(res, 400)); ref = F.id.slice(0, 8).toUpperCase(); }
      else {
        const body = { p_id: F.id, p_device_id: DEVICE, p_partner: partner(), p_kind: F.kind || null, p_body: F.text.trim(), p_photo_b64: F.photo ? await ST.b64(F.photo) : null,
          p_region: (window.atlasRegion && window.atlasRegion()) || null, p_view: ((window.AtlasMap || {}).S || {}).view || null,
          p_page_url: location.href.split('#')[0].split('?')[0].slice(0, 300), p_user_agent: navigator.userAgent.slice(0, 300), p_website: ($('#fb-web', root) || {}).value || '' };
        const r = await rpc('submit_app_feedback', body);
        if (!r.ok) throw new Error(await readError(r));
        const code = await r.json();
        ref = typeof code === 'string' && code ? code : F.id.slice(0, 8).toUpperCase();
      }
      if (!F) return;
      const text = F.text.trim(), l = mine().filter((m) => m.id !== F.id);
      l.unshift({ id: F.id, ref, kind: F.kind, text: text.length > 140 ? text.slice(0, 139) + '…' : text, photo: !!F.photo, st: 'new', demo: DEMO || undefined, ts: Date.now() });
      setMine(l); store.set('atlas-fb-draft', '');
      F.busy = false; F.ref = ref; F.view = 'done'; render(); say('Sent. Thank you.');
    } catch (e) {
      if (!F) return;
      F.busy = false; saveDraft();
      const msg = String(e.message || e), off = navigator.onLine === false || e instanceof TypeError;
      if (off) F.banner = { kind: 'info', icon: 'offline', text: 'You are offline. Your words are saved on this device.', tryAgain: true };
      else if (/Too many/i.test(msg)) F.banner = { kind: 'warn', icon: 'clock', text: 'You sent 10 today. Please try again tomorrow. Your words are saved.' };
      else if (/very busy/i.test(msg)) F.banner = { kind: 'warn', icon: 'clock', text: 'The form is very busy right now. Please try again in an hour. Your words are saved.' };
      else if (/switched off/i.test(msg)) F.banner = { kind: 'warn', icon: 'alert', text: 'This feedback link is switched off, so it was not sent. Thank you for your help so far.' };
      else if (/photo/i.test(msg)) { F.photoErr = 'The photo was too large for the server. Remove it or try a smaller one.'; F.banner = { kind: 'error', icon: 'alert', text: 'Not sent. The photo was too large.' }; }
      else F.banner = { kind: 'error', icon: 'alert', text: 'Not sent. Your words are saved. Try again.' };
      render('#fb-send'); say(F.banner.text);
    }
  }

  // ---- events
  function onClick(e) {
    const t = e.target, act = t.closest('[data-act]'), kind = t.closest('[data-kind]'), fix = t.closest('[data-fix]'), del = t.closest('[data-del]');
    if (act) {
      const a = act.getAttribute('data-act');
      if (a === 'close') close();
      else if (a === 'keep') keepSheet();
      else if (a === 'send') send();
      else if (a === 'mine') { saveDraft(); F.view = 'mine'; F.errors = []; F.banner = null; render(); loadStatus(); }
      else if (a === 'form') { if (F.ref) { const d = fresh(); if (F.photoUrl) URL.revokeObjectURL(F.photoUrl); F = d; } F.view = 'form'; render(); }
      return;
    }
    if (kind) { const k = kind.getAttribute('data-kind'); F.kind = F.kind === k ? '' : k; saveDraft(); render('[data-kind="' + k + '"]'); return; }
    if (fix) { e.preventDefault(); const el = $('#fb-' + fix.getAttribute('data-fix'), root); if (el) el.focus(); return; }
    if (del) { deleteSheet(del.getAttribute('data-del')); return; }
    if (t.closest('[data-cam]')) { $('#fb-cam', root).click(); return; }
    if (t.closest('[data-pick]')) { $('#fb-file', root).click(); return; }
    if (t.closest('[data-rm]')) { if (F.photoUrl) URL.revokeObjectURL(F.photoUrl); F.photo = null; F.photoUrl = null; F.photoErr = ''; F.photoMsg = 'Photo removed.'; render('[data-pick]'); }
  }
  function onInput(e) {
    if (e.target.id !== 'fb-text') return;
    F.text = e.target.value; saveDraft();
    const c = $('#fb-count', root); if (c) c.textContent = F.text.length + ' of ' + LIMIT;
    if (F.errors.length && F.text.trim().length >= MIN) {   // fixed: the messages go without redrawing, so typing is not interrupted
      F.errors = []; e.target.removeAttribute('aria-invalid');
      ['#fb-errsum', '#fb-text-err'].forEach((s) => { const n = $(s, root); if (n) n.remove(); });
    }
  }
  function onChange(e) {
    if (e.target.id !== 'fb-cam' && e.target.id !== 'fb-file') return;
    const f = e.target.files && e.target.files[0]; e.target.value = '';
    takePhoto(f);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount); else mount();
  window.AtlasFeedback = { open, close, mount, place, DEMO, partner, state: () => F, mine, STATUS };
})();
