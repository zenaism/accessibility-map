# ruff: noqa: E501, F811
"""Street problems on the map and in routes (D-137, D-138), in a real browser against a mocked Supabase API.

Each open report is a sign on the map (a different shape for each of the three levels), "Street problems" on Start lists
the same reports, a sign or a row opens the problem card with the visitor's photos and note. A "can't get past" report
closes its spot for routes: the route takes another way and says so, says "No way around" when there is none, and names
every report it still passes. Of several reports about one spot the latest counts, and an open route is found again when
a new report comes in. The page asks the database once for the whole city and nothing shows before the script is run."""

import base64
import datetime as dt
import io
import json
import re
import subprocess

import pytest

from atlas import ui_checks
from atlas.core import ROOT

from .test_report_form import Api
from .test_street_report import GRAPH, PNG, browser, site  # noqa: F401  (fixtures: a page with the walking network)

SQL = (ROOT / "supabase" / "street_reports.sql").read_text()
NOTE = "Scaffolding covers the whole sidewalk. I had to go back to the corner."
# ref, kind, how bad, lat, lon, street, days ago, note, photos: three spots on Uptown Oxford sidewalks
THREE = [
    ("AAAA0001", "sidewalk_repair", "hard", 39.510722, -84.742414, "North Main Street", 6, "", 0),
    ("AAAA0002", "sidewalk_obstructions", "blocked", 39.510585, -84.74278, "West High Street at Main Street", 2, NOTE, 2),
    ("AAAA0003", "water_ponding", "annoying", 39.510152, -84.740939, "South Poplar Street", 9, None, 0),
]


def _rows(specs=THREE):
    now = dt.datetime.now(dt.UTC)
    keys = ("ref", "category", "severity", "lat", "lon", "street_label")
    return json.dumps(
        [
            dict(zip(keys, s[:6], strict=True), observed_at=(now - dt.timedelta(days=s[6], hours=1)).isoformat(), note=s[7], photo_count=s[8])
            for s in specs
        ]
    )


def _jpeg_b64():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (320, 240), "#8fa3ad").save(buf, "JPEG")
    return json.dumps(base64.b64encode(buf.getvalue()).decode())


def open_map(browser, site, rows=None, width=375, height=812, theme="light", fail=None, wait=True, geo=None):
    ctx = browser.new_context(viewport={"width": width, "height": height}, **({"geolocation": {"latitude": geo[0], "longitude": geo[1], "accuracy": 8}, "permissions": ["geolocation"]} if geo else {}))
    ctx.add_init_script(f"try{{localStorage.setItem('atlas.theme','{theme}');localStorage.setItem('atlas-region','oxford')}}catch(e){{}}")
    pg = ctx.new_page()
    pg.api = Api()
    pg.api.answers.update(street_reports_open=rows if rows is not None else _rows(), street_report_photo=_jpeg_b64())
    if fail:
        pg.api.fail.update(fail)
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    pg.route("**/basemap.nationalmap.gov/**", lambda r: r.fulfill(status=200, content_type="image/png", body=PNG))
    pg.route("**/rest/v1/rpc/*", pg.api.handle)
    pg.goto(site + "/oxford.html")
    pg.wait_for_selector("html[data-map-ready]")
    if wait:
        pg.wait_for_selector(f"html[data-street-reports='{len(json.loads(pg.api.answers['street_reports_open']))}']")
    return pg


def zoom_to(pg, lat=39.5105, lon=-84.7418, z=17):
    pg.evaluate("([a, b, z]) => AtlasMap.map.setView([a, b], z, {animate: false})", [lat, lon, z])
    pg.wait_for_timeout(350)


# ---- the database script: what everyone may read
def _fn(name):
    return re.search(rf"create or replace function public\.{name}\(.*?\n\$\$;", SQL, re.S).group(0)


def test_the_public_list_gives_the_spot_and_keeps_the_sender_out():
    f = _fn("street_reports_open")
    cols = re.search(r"returns table \((.*?)\)\nlanguage", f, re.S).group(1)
    assert [c.split()[0] for c in cols.replace("\n", " ").split(",")] == ["ref", "category", "severity", "lat", "lon", "street_label", "observed_at", "note", "photo_count", "confirmed_at"]
    for private in ("device_id", "page_url", "user_agent", "team_notes", "accuracy_m", "location_source"):
        assert private not in f
    assert "r.region = p_region" in f and "r.expires_at > now()" in f
    assert "r.status not in ('fixed', 'wont_fix', 'duplicate')" in f
    # requests for a personal service are not street conditions and are never listed
    assert "r.category not in ('reasonable_accommodation', 'trash_cart_exemption', 'trash_cart_pickup')" in f
    assert "security definer" in f and "limit 1000" in f


def test_a_report_is_public_in_full_as_soon_as_it_is_saved():
    # no checking step and no second call (owner, 2026-12-07): the flag is on from the start, for old rows too
    assert "add column if not exists is_public boolean not null default true" in SQL
    assert "publish_street_report" not in SQL and "trust" not in _fn("street_reports_open")
    # the flag is the team's switch for the note and photos of one report; the status hides the whole report
    f = _fn("street_reports_open")
    assert re.search(r"case when r\.is_public\s+and r\.note !~\*", f) and "case when r.is_public then r.photo_count else 0::smallint end" in f
    p = _fn("street_report_photo")
    assert "r.is_public" in p and "r.expires_at > now()" in p and "r.status not in ('fixed', 'wont_fix', 'duplicate')" in p


@pytest.mark.parametrize(
    "note,shown",
    [
        ("The ramp is blocked by a parked scooter.", True),
        ("Call me at 513-555-0142 about this", False),
        ("write to someone@example.org", False),
        ("see https://example.org/photo", False),
        ("see www.example.org", False),
        ("Three steps, about 20 cm each, since 2024.", True),
    ],
)
def test_a_note_with_contact_details_is_kept_back(note, shown):
    rule = re.search(r"r\.note !~\* '(.*?)'\n", _fn("street_reports_open")).group(1)
    assert (re.search(rule, note, re.I) is None) is shown


# ---- the signs and the list
def test_every_report_is_a_sign_and_one_request_serves_the_city(browser, site):
    pg = open_map(browser, site)
    assert pg.api.of("street_reports_open") == [{"p_region": "oxford"}]  # the city only: no position, no place
    zoom_to(pg)
    signs = pg.locator(".strsign")
    assert signs.count() == 3
    # three levels, three shapes (not colour alone): a disc with a bar, a triangle, a diamond
    shape = "(sel) => [...document.querySelector(sel).querySelector('svg').children].map((c) => c.tagName).join(',')"
    assert pg.evaluate(shape, ".strsign.blocked") == "circle,rect"
    assert pg.evaluate(shape, ".strsign.hard") == "path,path,circle"
    assert pg.evaluate(shape, ".strsign.annoying") == "rect,circle"
    assert all(min(s.bounding_box()["width"], s.bounding_box()["height"]) >= 44 for s in signs.all())  # the tap target
    # zoomed out they merge into one counted group that shows the worst level
    zoom_to(pg, z=13)
    assert pg.locator(".strsign").count() == 0 and pg.inner_text(".strgroup") == "3"
    assert pg.locator(".strgroup svg.blocked").count() == 1
    # markers are for eyes and fingers: the list has the same content for keyboards and screen readers
    assert pg.evaluate("[...document.querySelectorAll('#map .leaflet-marker-icon')].every((e) => e.getAttribute('aria-hidden') === 'true')")
    assert not pg.errors


def test_phone_home_sheet_is_short_and_the_map_keeps_most_of_the_screen(browser, site):
    pg = open_map(browser, site)
    pg.wait_for_selector(".strlink", state="attached")
    assert pg.locator(".savedrow").count() == 0 and pg.locator("#panel-body").get_by_text("Saved places").count() == 0
    assert pg.get_by_role("link", name="Saved").count() >= 1  # saved places are one tap away, in the bar at the bottom
    assert [b.inner_text() for b in pg.locator(".topstack .rowbtns .btn:visible").all()] == ["Near me"]  # one button under the search
    assert pg.locator(".tabbar").get_by_text("Ask").is_visible() and pg.locator(".tabbar").get_by_text("Report").is_visible()  # the rest is in the bar at the bottom
    tiles = pg.locator(".tile-grid.three .tile").all()
    assert len(tiles) == 6 and all(44 <= t.bounding_box()["height"] <= 48 for t in tiles)  # one line each, easy to tap
    assert all(t.evaluate("e => e.scrollWidth <= e.clientWidth") for t in tiles)  # no word is cut
    assert pg.locator("#panel").bounding_box()["height"] <= 0.26 * pg.viewport_size["height"]
    assert not pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
    assert not pg.errors


def test_start_lists_street_problems_worst_first(browser, site):
    pg = open_map(browser, site)
    link = pg.locator(".strlink")
    assert "Street problems" in link.inner_text() and "3 reported" in link.inner_text()
    assert link.bounding_box()["height"] <= 1  # not on the screen: the sheet stays short
    link.focus()  # the keyboard (or a screen reader) reaches it, and then it shows
    assert link.bounding_box()["height"] >= 44 and pg.evaluate("document.activeElement.className") == "strlink"
    link.press("Enter")
    pg.wait_for_selector("#strrows")
    assert pg.evaluate("document.activeElement.id") == "h-streets"
    rows = pg.locator("#strrows [data-street]")
    assert [r.get_attribute("data-street") for r in rows.all()] == ["AAAA0002", "AAAA0001", "AAAA0003"]
    first = rows.nth(0)
    assert first.locator(".nm").inner_text() == "Sidewalk blocked" and first.locator(".badge").inner_text() == "High severity"
    assert first.locator(".sub").inner_text() == "West High Street at Main Street · 2 days ago"
    assert rows.nth(2).locator(".nm").inner_text() == "Water ponding" and rows.nth(2).locator(".badge").inner_text() == "Low severity"
    assert pg.evaluate("AtlasMap.map.getZoom()") >= 14  # from the whole city the map moves to where the reports are
    assert not pg.errors


def test_a_row_opens_the_problem_card_with_photos_and_the_note(browser, site):
    pg = open_map(browser, site)
    pg.press(".strlink", "Enter")
    pg.click("[data-street=AAAA0002]")
    pg.wait_for_selector("#h-street")
    card = pg.locator(".strcard")
    assert pg.inner_text("#h-street") == "Sidewalk blocked" and card.locator(".badge").inner_text() == "High severity"
    assert [p.inner_text() for p in card.locator(".conf").all()] == ["West High Street at Main Street", "Reported 2 days ago"]
    assert card.locator(".strnote").inner_text() == NOTE
    text = card.inner_text().lower()
    assert "not checked" not in text and "60 days" not in text and "sent by" not in text  # no small print on the card
    pg.wait_for_function("document.querySelectorAll('.strcard .repstrip li.ready').length === 2")
    assert sorted((c["p_ref"], c["p_position"]) for c in pg.api.of("street_report_photo")) == [("AAAA0002", 1), ("AAAA0002", 2)]
    tiles = card.locator(".repphoto")
    assert tiles.nth(0).get_attribute("aria-label") == "Photo 1 of 2: sidewalk blocked. Open"
    pg.wait_for_selector(".strsign.sel.blocked")  # its sign is marked on the map, once the map has moved there
    assert pg.locator(".strsign.sel").count() == 1
    # Back returns to the list and the sign is no longer marked
    pg.keyboard.press("Escape")
    pg.wait_for_selector("#strrows")
    assert pg.locator(".strsign.sel").count() == 0
    assert not pg.errors


def test_tapping_a_sign_opens_the_same_card(browser, site):
    pg = open_map(browser, site, width=1280, height=800)
    zoom_to(pg)
    pg.locator(".strsign.hard").click()
    pg.wait_for_selector("#h-street")
    assert pg.inner_text("#h-street") == "Sidewalk cracked or uneven" and pg.inner_text(".strcard .badge") == "Moderate severity"
    assert pg.locator(".strcard .repstrip").count() == 0 and pg.locator(".strcard .strnote").count() == 0  # nothing empty
    assert not pg.api.of("street_report_photo")
    pg.locator(".strsign.annoying").click()  # another sign: the card changes in place
    pg.wait_for_function("document.querySelector('#h-street').textContent === 'Water ponding'")
    assert pg.locator(".strsign.sel").count() == 1
    assert not pg.errors


def test_a_photo_opens_large_and_escape_returns_to_the_card(browser, site):
    pg = open_map(browser, site)
    pg.press(".strlink", "Enter")
    pg.click("[data-street=AAAA0002]")
    pg.wait_for_selector(".strcard .repstrip li.ready")
    pg.locator(".strcard .repphoto").nth(1).click()
    pg.wait_for_selector(".repview .pic img[src]")
    view = pg.locator(".repview")
    assert view.locator(".pic img").get_attribute("alt").startswith("Photo 2 of 2: sidewalk blocked")
    assert view.locator(".n").inner_text() == NOTE and "not checked" not in view.inner_text().lower()
    assert view.locator("[data-rep-step='1']").is_disabled()
    pg.keyboard.press("ArrowLeft")
    pg.wait_for_function("document.querySelector('.repview .pic img').alt.startsWith('Photo 1 of 2')")
    pg.keyboard.press("Escape")
    pg.wait_for_selector(".sheet.modal", state="detached")
    assert pg.locator("#h-street").count() == 1  # the card is still there
    assert not pg.errors


def test_notes_are_text_and_rows_we_do_not_understand_are_dropped(browser, site):
    evil = '<img src=x onerror="window.__x=1"><b>bold</b>'
    rows = json.loads(_rows([("BBBB0001", "curb_ramps", "hard", 39.510722, -84.742414, "<i>Main</i>", 1, evil, 0)]))
    rows += [
        {"ref": "BBBB0002", "category": "made_up", "severity": "hard", "lat": 39.51, "lon": -84.74, "observed_at": rows[0]["observed_at"]},
        {"ref": "BBBB0003", "category": "curb_ramps", "severity": "terrible", "lat": 39.51, "lon": -84.74, "observed_at": rows[0]["observed_at"]},
        {"ref": "BBBB0004", "category": "curb_ramps", "severity": "hard", "lat": None, "lon": -84.74, "observed_at": rows[0]["observed_at"]},
        {"ref": "BBBB0005", "category": "curb_ramps", "severity": "hard", "lat": 39.51, "lon": -84.74, "observed_at": "soon"},
        None,
    ]
    pg = open_map(browser, site, rows=json.dumps(rows), wait=False)
    pg.wait_for_selector("html[data-street-reports='1']")
    pg.press(".strlink", "Enter")
    pg.click("[data-street=BBBB0001]")
    pg.wait_for_selector("#h-street")
    assert pg.inner_text(".strcard .strnote") == evil and pg.inner_text(".strcard .conf >> nth=0") == "<i>Main</i>"
    assert pg.locator(".strcard .strnote img, .strcard b, .strcard i").count() == 0 and pg.evaluate("window.__x") is None
    assert not pg.errors


def test_no_reports_shows_nothing(browser, site):
    pg = open_map(browser, site, rows="[]")
    assert pg.locator(".strlink").count() == 0 and pg.locator(".strsign, .strgroup").count() == 0
    assert not pg.errors


def test_before_the_database_script_is_run_nothing_shows_and_the_page_stops_asking(browser, site):
    pg = open_map(browser, site, fail={"street_reports_open": [(404, "Could not find the function")]}, wait=False)
    pg.wait_for_selector("html[data-street-reports='0']")
    assert pg.locator(".strlink").count() == 0
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")
    pg.wait_for_timeout(300)
    assert len(pg.api.of("street_reports_open")) == 1  # it does not ask again on this page
    assert not pg.errors


def test_a_report_sent_from_this_page_shows_at_once(browser, site):
    pg = open_map(browser, site, rows="[]")
    pg.api.answers["street_reports_open"] = _rows(THREE[:1])
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")
    pg.wait_for_selector("html[data-street-reports='1']")
    assert "1 reported" in pg.inner_text(".strlink")
    assert len(pg.api.of("street_reports_open")) == 2


# ---- routes
def _detour_case(pg, want="around"):
    """A place, a start and a spot in the middle of the direct route between them where a blocked report makes the route
    go another way (want="around") or where there is no other way (want="stuck"). Found with the same code the page runs
    (routing.js, directions.js, routereports.js) in Node."""
    places = pg.evaluate("AtlasMap.ITEMS.filter((it) => it.p.region === 'oxford' && it.p.layer !== 'trail').slice(0, 60).map((it) => [it.i, it.pts[0][0], it.pts[0][1]])")
    js = """
const core = require('./src/atlas/web/routing.js'), D = require('./src/atlas/web/directions.js'), RR = require('./src/atlas/web/routereports.js');
const G = core.loadGraph(JSON.parse(require('fs').readFileSync('data/map/routing/oxford.graph.json', 'utf8')));
const from = [39.5075, -84.734];
for (const [i, lat, lon] of JSON.parse(process.argv[1])) {
  const args = [from[0], from[1], lat, lon, 'wheelchair'];
  const plain = D.route(G, ...args);
  if (!plain || plain.error || plain.edges.length < 8) continue;
  const e = plain.edges[Math.floor(plain.edges.length / 2)];
  const spot = [(G.latDeg[G.u[e]] + G.latDeg[G.v[e]]) / 2, (G.lonDeg[G.u[e]] + G.lonDeg[G.v[e]]) / 2];
  RR.bind(G, [{ ref: 'CCCC0001', category: 'sidewalk_obstructions', severity: 'blocked', lat: spot[0], lon: spot[1] }]);
  const r = RR.route(G, D, args);
  const hit = process.argv[2] === 'stuck' ? !!r.stuck : r.avoided && r.avoided.extra_feet > 20 && !r.reports.length;
  if (hit) { console.log(JSON.stringify({ i, from, spot, feet: r.length_feet, plain: plain.length_feet })); process.exit(0); }
}
process.exit(1);
"""
    out = subprocess.run(["node", "-e", js, json.dumps(places), want], cwd=ROOT, capture_output=True, text=True)
    if out.returncode and want == "stuck" and not out.stderr:
        pytest.skip("no place whose only way passes the spot")
    assert out.returncode == 0, out.stderr or "no place with a way around"
    return json.loads(out.stdout)


def _open_route(pg, case):
    pg.evaluate("([i, here]) => { AtlasMap.S.here = here; AtlasMap.openPlace(AtlasMap.ITEMS[i]); }", [case["i"], case["from"]])
    pg.wait_for_selector("[data-route]")
    pg.click("[data-route]")
    pg.wait_for_selector("[data-nav=start]", timeout=30000)
    if pg.locator("[data-nav=more]").is_visible():  # phone: Steps opens the rest of the sheet (the step list)
        pg.click("[data-nav=more]")
    pg.wait_for_selector(".routelist", timeout=30000)


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_a_route_goes_around_a_blocked_report_and_says_so(browser, site):
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg)
    spot = ("CCCC0001", "sidewalk_obstructions", "blocked", case["spot"][0], case["spot"][1], "Test Street at Corner Street", 3, NOTE, 0)
    pg.api.answers["street_reports_open"] = _rows([spot])
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")
    pg.wait_for_selector("html[data-street-reports='1']")
    _open_route(pg, case)
    box = pg.locator(".strroute")
    assert box.count() == 1 and "Goes around sidewalk blocked on Test Street, high severity." in box.inner_text()
    assert "longer." in box.inner_text() and box.locator("svg.sgn.blocked").count() == 1
    assert box.get_by_role("button", name="Use the shorter way").bounding_box()["height"] >= 44
    assert pg.evaluate("AtlasMap.S.view") == "route" and not pg.errors


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_the_shorter_way_names_the_report_on_its_step_and_opens_it_over_the_route(browser, site):
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg)
    spot = ("CCCC0001", "sidewalk_obstructions", "blocked", case["spot"][0], case["spot"][1], "Test Street at Corner Street", 3, NOTE, 0)
    pg.api.answers["street_reports_open"] = _rows([spot])
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")
    pg.wait_for_selector("html[data-street-reports='1']")
    _open_route(pg, case)
    around = pg.inner_text(".panel-body, #panel-body")
    assert "reported:" not in around and pg.locator(".strlist").count() == 0  # nothing reported on the way around
    assert "This is also the shortest way" not in around
    pg.get_by_role("button", name="Use the shorter way").click()
    pg.wait_for_selector("[data-nav=around]")
    assert pg.evaluate("document.activeElement.dataset.nav") == "around"  # focus stays on the switch
    box = pg.inner_text(".strroute")
    assert "The shorter way." in box and "It passes sidewalk blocked on Test Street, high severity." in box and "Another way goes around it" in box
    # the report is named in the list above the steps and on the step where it is
    row = pg.locator(".strlist [data-street=CCCC0001]")
    assert row.locator(".nm").inner_text() == "Sidewalk blocked" and row.locator(".badge").inner_text() == "High severity"
    steps = [s.inner_text() for s in pg.locator(".routelist li").all()]
    marked = [s for s in steps if "reported:" in s]
    assert len(marked) == 1 and "; reported: sidewalk blocked, high severity." in marked[0]
    assert pg.locator(".routelist li svg.sgn.blocked").count() == 1
    # opening it keeps the route: the card comes as a sheet, and Escape closes only the sheet
    row.click()
    pg.wait_for_selector("#h-street-sheet")
    assert pg.inner_text(".sheet.modal .strnote") == NOTE and pg.evaluate("AtlasMap.S.view") == "route"
    pg.keyboard.press("Escape")
    pg.wait_for_selector(".sheet.modal", state="detached")
    assert pg.locator(".routelist").count() == 1 and pg.evaluate("AtlasMap.S.view") == "route"
    # and back to the way around
    pg.get_by_role("button", name="Go around").click()
    pg.wait_for_selector("[data-nav=direct]")
    assert pg.locator(".strlist").count() == 0
    assert not pg.errors


def _send(pg, specs):
    """New reports arrive: the database now answers with these, and the page asks again."""
    pg.api.answers["street_reports_open"] = _rows(specs)
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_when_there_is_no_other_way_the_route_says_so(browser, site):
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg, "stuck")
    _send(pg, [("CCCC0001", "sidewalk_obstructions", "blocked", case["spot"][0], case["spot"][1], "Test Street", 3, NOTE, 0)])
    pg.wait_for_selector("html[data-street-reports='1']")
    _open_route(pg, case)
    box = pg.locator(".strroute.stuck")
    assert box.count() == 1 and "No way around. This route passes sidewalk blocked on Test Street, high severity." in box.inner_text()
    assert pg.locator("[data-nav=direct], [data-nav=around]").count() == 0  # there is nothing to switch to
    marked = [s.inner_text() for s in pg.locator(".routelist li").all() if "reported:" in s.inner_text()]
    assert len(marked) == 1 and "sidewalk blocked, high severity" in marked[0]
    assert not pg.errors


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_the_latest_report_about_a_spot_is_the_one_shown_and_used(browser, site):
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg)
    lat, lon = case["spot"]
    old = ("CCCC0001", "sidewalk_obstructions", "blocked", lat, lon, "Test Street", 3, "Scaffolding across the sidewalk.", 0)
    new = ("CCCC0002", "sidewalk_obstructions", "annoying", lat + 0.00004, lon, "Test Street", 0, "The scaffolding is gone, only a cone is left.", 0)
    other = ("CCCC0003", "curb_ramps", "hard", lat, lon, "Test Street", 5, "", 0)  # another kind of problem at the same spot stays
    _send(pg, [old, new, other])
    pg.wait_for_selector("html[data-street-reports='2']")
    pg.press(".strlink", "Enter")
    assert [r.get_attribute("data-street") for r in pg.locator("#strrows [data-street]").all()] == ["CCCC0003", "CCCC0002"]
    pg.keyboard.press("Escape")
    # the spot is open again for routes: the direct way, with the two remaining reports named on it
    _open_route(pg, case)
    assert pg.locator(".strroute.stuck").count() == 0
    assert pg.locator(".strlist [data-street=CCCC0002]").count() == 1 and pg.locator("[data-street=CCCC0001]").count() == 0
    assert not pg.errors


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_an_open_route_is_found_again_when_a_block_is_reported_on_it(browser, site):
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg)
    _open_route(pg, case)
    before = [s.inner_text() for s in pg.locator(".routelist li").all()]
    assert pg.locator(".strroute").count() == 0
    _send(pg, [("CCCC0001", "sidewalk_obstructions", "blocked", case["spot"][0], case["spot"][1], "Test Street", 0, NOTE, 0)])
    pg.wait_for_selector(".strroute")
    assert "Goes around sidewalk blocked on Test Street, high severity." in pg.inner_text(".strroute")
    assert [s.inner_text() for s in pg.locator(".routelist li").all()] != before
    assert pg.evaluate("AtlasMap.S.view") == "route" and not pg.errors


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_while_following_a_block_reported_ahead_gives_a_new_route(browser, site):
    pg = open_map(browser, site, rows="[]", geo=(39.5075, -84.734))
    case = _detour_case(pg)
    _open_route(pg, case)
    pg.click("[data-nav=start]")
    pg.wait_for_selector(".stepcard", timeout=15000)
    first = pg.inner_text(".stepcard .what")
    # a report far from the route changes nothing
    _send(pg, [("CCCC0009", "sidewalk_obstructions", "blocked", 39.4900, -84.7600, "Far Street", 0, "", 0)])
    pg.wait_for_selector("html[data-street-reports='1']")
    pg.wait_for_timeout(400)
    assert "New route" not in pg.inner_text("#navtop") + pg.inner_text("#panel-body") and pg.inner_text(".stepcard .what") == first
    # a block on the part still ahead does
    _send(pg, [("CCCC0001", "sidewalk_obstructions", "blocked", case["spot"][0], case["spot"][1], "Test Street", 0, NOTE, 0)])
    pg.wait_for_function("document.querySelector('#navtop').innerText.includes('New route: a problem was just reported on your way.')", timeout=15000)  # phone: the banner over the map
    assert pg.locator(".stepcard").count() == 1 and pg.evaluate("AtlasMap.S.view") == "route"
    assert not pg.errors


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_many_reports_on_one_step_are_counted_not_listed(browser, site):
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg)
    at = (case["spot"][0], case["spot"][1], "Test Street", 3, "", 0)
    rows = [("CCCC0001", "sidewalk_obstructions", "blocked", *at), ("CCCC0002", "sidewalk_repair", "hard", *at), ("CCCC0003", "curb_ramps", "hard", *at), ("CCCC0004", "water_ponding", "annoying", *at)]
    pg.api.answers["street_reports_open"] = _rows(rows)
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")
    pg.wait_for_selector("html[data-street-reports='4']")
    _open_route(pg, case)
    pg.get_by_role("button", name="Use the shorter way").click()
    pg.wait_for_selector("[data-nav=around]")
    marked = [s.inner_text() for s in pg.locator(".routelist li").all() if "reported" in s.inner_text()]
    assert len(marked) == 1 and "; 4 reported problems on this stretch: 1 high severity, 2 moderate." in marked[0]
    assert "reported:" not in marked[0]
    # the list above the steps shows three and says how many more
    assert pg.locator(".strlist [data-street]").count() == 3 and "1 more, named in the steps below." in pg.inner_text("#panel-body")
    assert not pg.errors


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_the_spoken_step_says_the_report_as_its_own_sentence(browser, site):
    pg = open_map(browser, site, rows="[]")
    said = pg.evaluate("AtlasVoice.words.step({text: 'Head north on Main Street for 120 feet; reported: sidewalk blocked, high severity.'})")
    assert said == "Head north on Main Street for 120 feet. Reported: sidewalk blocked, high severity."


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_a_route_without_reports_is_unchanged_and_never_waits_for_the_database(browser, site):
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg)
    _open_route(pg, case)
    plain = [s.inner_text() for s in pg.locator(".routelist li").all()]
    assert pg.locator(".strroute, .strlist").count() == 0 and not any("reported:" in s for s in plain)
    assert len(plain) > 2
    assert not pg.errors


# ---- accessibility of the new views
@pytest.mark.skipif(ui_checks.find_axe() is None, reason="axe-core not installed")
@pytest.mark.parametrize("width,height,theme", [(375, 812, "light"), (1280, 720, "dark")])
def test_axe_finds_nothing_in_the_street_views(browser, site, width, height, theme):
    pg = open_map(browser, site, width=width, height=height, theme=theme)
    pg.add_script_tag(path=str(ui_checks.find_axe()))
    run = "async (sel) => (await axe.run(document.querySelector(sel), {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}})).violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).slice(0, 3).join(' | '))"
    found = {"start": pg.evaluate(run, "#panel-body")}
    pg.press(".strlink", "Enter")
    pg.wait_for_selector("#strrows")
    found["list"] = pg.evaluate(run, "#panel-body")
    pg.click("[data-street=AAAA0002]")
    pg.wait_for_selector(".strcard .repstrip li.ready")
    found["card"] = pg.evaluate(run, "#panel-body")
    pg.locator(".strcard .repphoto").first.click()
    pg.wait_for_selector(".repview .pic img[src]")
    found["photo"] = pg.evaluate(run, ".sheet.modal")
    assert {k: v for k, v in found.items() if v} == {}


def test_no_sideways_scroll_on_a_narrow_phone(browser, site):
    long = "A very long note without much punctuation " * 6 + "word-" * 40
    spec = ("DDDD0001", "accessible_parking_sign", "hard", 39.510722, -84.742414, "North Main Street at West High Street and a very long corner name", 1, long, 3)
    pg = open_map(browser, site, rows=_rows([spec]), width=320, height=640)
    wide = "document.documentElement.scrollWidth > document.documentElement.clientWidth || document.querySelector('#panel-body').scrollWidth > document.querySelector('#panel-body').clientWidth + 1"
    pg.press(".strlink", "Enter")
    pg.wait_for_selector("#strrows")
    assert not pg.evaluate(wide)
    pg.click("[data-street=DDDD0001]")
    pg.wait_for_selector(".strcard .repstrip li.ready")
    assert not pg.evaluate(wide)
    assert not pg.errors
