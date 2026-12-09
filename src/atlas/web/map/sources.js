// Who said what (D-152): the place details show short answer rows, then one box per source with that source's own words.
// Everything comes from the facts already in the page (p.facts, p.keys): nothing is requested when a place opens.
//   AtlasSources.details(it)  the answer rows and the source boxes, as HTML
//   AtlasSources.line(it)     one line for the card: "3 sources, newest Nov 2026"
//   AtlasSources.shown(f)     is this fact in a source box (contact facts such as phone and hours are not)
window.AtlasSources = (function () {
  'use strict';
  const ui = atlas.ui, icon = ui.icon, esc = ui.esc;
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const month = (s) => { const m = /^(\d{4})-(\d{2})/.exec(s || ''); return m ? MON[+m[2] - 1] + ' ' + m[1] : ''; };
  const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch (e) { return ''; } };
  const cap = (s) => { s = String(s == null ? '' : s); return s.charAt(0).toUpperCase() + s.slice(1); };
  // The name a reader knows the source by. A website not listed here is shown by its address.
  const NAMES = {
    'openstreetmap.org': 'OpenStreetMap', 'miamioh.edu': 'Miami University', 'miamistudent.net': 'The Miami Student', 'enjoyoxford.org': 'Enjoy Oxford',
    'oxfordareatrails.org': 'Oxford Area Trails', 'travelbutlercounty.com': 'Travel Butler County', 'yourmetroparks.net': 'MetroParks of Butler County',
    'huestonwoodslodge.com': 'Hueston Woods Lodge', 'cincymuseum.org': 'Cincinnati Museum Center', 'cincinnatiartmuseum.org': 'Cincinnati Art Museum',
    'taftmuseum.org': 'Taft Museum of Art', 'cincinnatiarts.org': 'Cincinnati Arts Association', 'ensemblecincinnati.org': 'Ensemble Theatre Cincinnati',
    'cincinnati-oh.gov': 'City of Cincinnati', 'cincinnatizoo.org': 'Cincinnati Zoo', 'freedomcenter.org': 'National Underground Railroad Freedom Center',
    'contemporaryartscenter.org': 'Contemporary Arts Center', 'cincyplay.com': 'Cincinnati Playhouse in the Park', 'greatparks.org': 'Great Parks',
    'cincinnatisymphony.org': 'Cincinnati Symphony Orchestra', 'cincyshakes.com': 'Cincinnati Shakespeare Company', 'tafttheatre.org': 'Taft Theatre',
    'thechildrenstheatre.com': 'The Children’s Theatre of Cincinnati', 'chpl.org': 'Cincinnati and Hamilton County Public Library',
    'cincynature.org': 'Cincinnati Nature Center', 'visitcincy.com': 'Visit Cincy', 'traillink.com': 'TrailLink', 'nps.gov': 'National Park Service',
  };
  const nameOf = (h) => NAMES[h] || h || 'Source';
  const CONTACT = /^(phone|website|opening_hours|hours|address|email|contact:.*)$/i;
  const shown = (f) => !CONTACT.test(f.attribute || '');
  const facts = (it) => (it.p.facts || []).filter(shown);
  const TOPIC = { entrance: /entrance|door|^wheelchair$/i, restroom: /restroom|toilet/i, parking: /parking/i };
  const ICON = { entrance: 'door', restroom: 'toilet', parking: 'parking' };
  const BASE = ['Entrance', 'Restroom', 'Parking'];
  const about = (label, f) => { const re = TOPIC[label.toLowerCase()]; return re ? re.test(f.attribute) : String(f.attribute).toLowerCase() === label.toLowerCase(); };
  const KEYWORD = { yes: 'Yes', partly: 'Partly', no: 'No', 'not known': 'Not known' };
  const SAYS = { yes: 'yes', designated: 'yes', true: 'yes', limited: 'partly', partly: 'partly', partial: 'partly', no: 'no', false: 'no' };
  const VALUE = { yes: 'Yes', no: 'No', limited: 'Partly', designated: 'Yes, designated', customers: 'For customers', permissive: 'Open to the public', private: 'Private' };

  function rows(it) {
    const keys = it.p.keys || [], labels = BASE.concat(keys.map((k) => k[0]).filter((k) => !BASE.includes(k)));
    return labels.map((label) => {
      const k = keys.find((x) => x[0].toLowerCase() === label.toLowerCase()), fs = facts(it).filter((f) => about(label, f));
      let v = (k && KEYWORD[k[1]]) || 'Not known';
      if (label === 'Entrance' && v === 'Yes') v = 'Step-free';
      const n = new Set(fs.map((f) => host(f.source)).filter(Boolean)).size, said = new Set(fs.map((f) => SAYS[String(f.value).toLowerCase()]).filter(Boolean));
      const st = !n ? '' : n === 1 ? '1 source' : said.size > 1 ? 'Sources differ' : n + ' sources agree';
      return '<div class="dfact ans">' + icon(ICON[label.toLowerCase()] || 'info') + '<span class="k">' + esc(label) + '</span><span class="v">' + esc(v) + '</span><span class="st">' + st + '</span></div>';
    }).join('');
  }
  function sources(it) {
    const m = new Map();
    facts(it).forEach((f) => { const h = host(f.source); if (!m.has(h)) m.set(h, []); m.get(h).push(f); });
    const ord = (f) => { const i = BASE.findIndex((b) => about(b, f)); return i < 0 ? BASE.length : i; };
    return [...m].map(([h, fs]) => ({ name: nameOf(h), fs: fs.slice().sort((a, b) => ord(a) - ord(b)), newest: fs.map((f) => f.date || '').sort().pop(), urls: [...new Set(fs.map((f) => f.source).filter(Boolean))] }))
      .sort((a, b) => (b.newest || '').localeCompare(a.newest || ''));
  }
  // what the box calls a fact, and the source's own words for it
  function label(f) {
    const a = String(f.attribute || '');
    if (/^wheelchair$/i.test(a)) return 'Wheelchair access';
    const b = BASE.find((x) => about(x, f));
    if (b) return b;
    return /^[a-z0-9_:]+$/.test(a) ? cap(a.replace(/[_:]+/g, ' ')) : a;
  }
  function words(f) {
    if (f.quote) { const q = f.quote.replace(/\s+/g, ' ').trim(); return '“' + cap(q.length > 220 ? q.slice(0, 220).replace(/\s+\S*$/, '') + '…' : q) + '”'; }
    return f.detail ? cap(f.detail) : (VALUE[String(f.value).toLowerCase()] || cap(f.value));
  }
  function page(u, alone) {
    if (host(u) === 'openstreetmap.org') return 'OpenStreetMap entry';
    if (alone) return 'Source page';
    try {
      const seg = new URL(u).pathname.split('/').filter((s) => s && !/^index\./.test(s)).pop() || '';
      const t = decodeURIComponent(seg).replace(/\.[a-z0-9]+$/i, '').replace(/[-_]+/g, ' ').trim();
      const cut = t.length > 32 ? t.slice(0, 32).replace(/\s+\S*$/, '') + '…' : t;
      return t ? cap(cut) + (/\.pdf$/i.test(seg) ? ' (PDF)' : '') : 'Source page';
    } catch (e) { return 'Source page'; }
  }
  function box(s) {
    return '<div class="srcbox"><div class="hd"><h4>' + esc(s.name) + '</h4>' + (month(s.newest) ? '<span>' + month(s.newest) + '</span>' : '') + '</div>'
      + '<dl>' + s.fs.map((f) => '<div><dt>' + esc(label(f)) + '</dt><dd>' + esc(words(f)) + '</dd></div>').join('') + '</dl>'
      + (s.urls.length ? '<p class="pages">' + s.urls.map((u) => '<a href="' + esc(u) + '" target="_blank" rel="noopener">' + esc(page(u, s.urls.length === 1)) + '<span class="vh"> (opens in a new tab)</span></a>').join('') + '</p>' : '') + '</div>';
  }
  function details(it) {
    const ss = sources(it);
    return '<h3 class="sec">Access facts</h3><div class="answers">' + rows(it) + '</div>'
      + (ss.length ? '<h3 class="sec">From ' + ss.length + (ss.length > 1 ? ' sources' : ' source') + '</h3>' + ss.map(box).join('')
        : '<p class="muted">No source yet. Call to ask, or report what you saw.</p>');
  }
  function line(it) {
    const ss = sources(it), when = month(it.p.newest_source);
    if (!ss.length) return when ? 'Sources, ' + when : 'No source yet';
    return ss.length > 1 ? ss.length + ' sources, ' + (when ? 'newest ' + when : 'no date given') : ss[0].name + ', ' + (when || 'no date given');
  }
  return { details, line, shown, sources };
})();
