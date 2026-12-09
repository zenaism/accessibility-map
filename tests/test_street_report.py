# ruff: noqa: E501
"""Street problem reports (D-134): the database script parses, is locked down and agrees with the page; the one-page form
works in a real browser (one tap sends after an Undo window, photos wait for a Send button, details come after)."""

import functools
import http.server
import json
import re
import threading
from pathlib import Path

import pglast
import pytest

from atlas import map_app
from atlas.core import ROOT

from .mapdata import page_data

WEB = Path(__file__).resolve().parents[1] / "src" / "atlas" / "web" / "report"
SQL = (Path(__file__).resolve().parents[1] / "supabase" / "street_reports.sql").read_text()
JS = (WEB / "street.js").read_text()


# ---- the database script and the page agree
def test_script_parses_as_postgres():
    assert len(pglast.parse_sql(SQL)) >= 14


def test_browsers_cannot_touch_the_tables_or_the_view():
    for t in ("street_reports", "street_report_photos", "street_report_answers"):
        assert f"alter table public.{t} enable row level security" in SQL
        assert f"revoke all on public.{t} from anon, authenticated" in SQL
    assert "revoke all on public.street_reports_review from anon, authenticated" in SQL
    assert not re.search(r"grant\s+(select|insert|update|delete|all)\s+on\s+public\.street_report", SQL)


def test_the_only_public_doors_are_these_functions():
    grants = re.findall(r"grant execute on function public\.(\w+) to anon", SQL)
    assert sorted(grants) == [
        "add_street_details",
        "answer_street_report",  # D-144: "Is this still a problem?"
        "delete_street_report",
        "street_ping",
        "street_report_photo",  # D-137: this and the next let the map show a report
        "street_reports_open",
        "submit_street_report",
    ]
    assert "revoke all on function public._street_add_photos from public, anon, authenticated" in SQL
    assert "revoke all on function public.purge_old_street_reports from public, anon, authenticated" in SQL


def test_categories_match_the_page():
    sql_cats = set(re.findall(r"'(\w+)'", re.search(r"category\s+text not null check \(category in \((.*?)\)\)", SQL, re.S).group(1)))
    quick = re.search(r"const QUICK = \[(.*?)\n  \];", JS, re.S).group(1)
    more = re.search(r"const MORE = \[(.*?)\n  \];", JS, re.S).group(1)
    js_cats = set(re.findall(r"\['(\w+)',", quick)) | set(re.findall(r"\['(\w+)',", more))
    assert js_cats == sql_cats and len(sql_cats) == 16


def test_submit_parameters_match_what_the_page_sends():
    sig = re.search(r"function public\.submit_street_report\((.*?)\) returns text", SQL, re.S).group(1)
    sql_params = set(re.findall(r"\b(p_\w+)\b", sig))
    body = re.search(r"const body = \{(.*?)\n    \};", JS, re.S).group(1)
    assert set(re.findall(r"\b(p_\w+):", body)) == sql_params


def test_severities_and_regions_match():
    sev = set(re.findall(r"'(\w+)'", re.search(r"severity\s+text not null default 'hard' check \(severity in \((.*?)\)\)", SQL, re.S).group(1)))
    assert sev == {s for s in ("blocked", "hard", "annoying")} == set(re.findall(r"\['(blocked|hard|annoying)'", JS))
    # the form's words for them, lowest first (D-139): the codes stay what the routes and the stored reports use
    assert re.findall(r"\['(\w+)', '(Low|Moderate|High)'\]", JS) == [("annoying", "Low"), ("hard", "Moderate"), ("blocked", "High")]
    assert "STREET_REGIONS = ['cincinnati', 'oxford']" in JS and "p_region not in ('cincinnati', 'oxford')" in SQL


def test_photo_rules_match_the_place_report():
    assert "octet_length(photo) <= 250000" in SQL and "'\\xffd8ff'" in SQL
    assert "MAXPH = 3" in (WEB / "report.js").read_text() or "slice(0, 3 - R.sPhotos.length)" in (WEB / "report.js").read_text()
    assert "between 1 and 3" in SQL and "photo_count between 0 and 3" in SQL


# ---- in a real browser
pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0f01f0005000201a5f6458b0000000049454e44ae426082")
GRAPH = ROOT / "data" / "map" / "routing" / "oxford.graph.json"
UPTOWN = {"latitude": 39.5070, "longitude": -84.7452}


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("street")
    cfg = {"url": "https://example.supabase.co", "key": "sb_publishable_test"}
    html = map_app.render(page_data((ROOT / "data" / "map" / "oxford.html").read_text()), "Oxford")
    html = re.sub(r"window\.__RATECFG=.*?;", "window.__RATECFG=" + json.dumps(cfg) + ";", html, count=1)
    (root / "oxford.html").write_text(html)
    if GRAPH.exists():
        (root / "routing").mkdir()
        (root / "routing" / "oxford.graph.json").symlink_to(GRAPH)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip(f"Chromium not available ({e})")
        yield b
        b.close()


class Api:
    def __init__(self):
        self.calls = []

    def handle(self, route):
        name = route.request.url.rsplit("/", 1)[1]
        body = json.loads(route.request.post_data or "{}")
        self.calls.append((name, body))
        out = {"submit_street_report": json.dumps(body.get("p_report_id", "x")[:8].upper()), "street_reports_open": "[]"}.get(name, "null")
        route.fulfill(status=200, content_type="application/json", body=out)

    def of(self, name):
        return [b for n, b in self.calls if n == name]


def open_form(browser, site, api, geo=True, start="button", width=390, height=844):
    ctx = browser.new_context(viewport={"width": width, "height": height}, geolocation=UPTOWN if geo else None, permissions=["geolocation"] if geo else [])
    pg = ctx.new_page()
    pg.route("**/rest/v1/rpc/*", api.handle)
    pg.route("**/basemap.nationalmap.gov/**", lambda r: r.fulfill(status=200, content_type="image/png", body=PNG))
    pg.goto(site + "/oxford.html")
    open_report(pg, here=start == "button")
    return ctx, pg


def open_report(pg, here=True):
    """Open the Report form as a visitor does; `here`: then choose "Use my location", the first thing in its dropdown."""
    pg.wait_for_selector("html[data-map-ready]")
    assert pg.locator("#street-report").count() == 0  # the map has no Street problem shortcut: Report is the one way in
    pg.evaluate("atlas.emit('atlas:open-report', {})")
    pg.wait_for_selector(".ax.rp #rp-place")
    if here:
        pg.click(".rp-dd")
        pg.click("#rp-menu [data-w=locate]")


def labelled(pg):
    pg.wait_for_function("()=>{const n=document.querySelector('#rp-place .rp-dd .n');return n&&!/Finding|Choose|Tap/.test(n.textContent)}", timeout=30000)


def test_the_dropdown_lists_my_location_and_the_map_first(browser, site):
    ctx, pg = open_form(browser, site, Api(), start="event")
    assert pg.locator(".rp-dd").inner_text().startswith("Choose where")
    assert pg.is_visible("#rp-send") and pg.is_disabled("#rp-send") is False  # a place form keeps its own rules
    pg.click(".rp-dd")
    assert pg.locator("#rp-menu .rp-opt.top").all_inner_texts() == ["Use my location", "Choose on map"]
    ctx.close()


def test_submit_is_off_until_where_and_what_are_chosen_then_sends(browser, site):
    api = Api()
    ctx, pg = open_form(browser, site, api)
    labelled(pg)
    assert pg.is_visible("#rp-send") and pg.is_disabled("#rp-send")
    assert "what is wrong" in pg.inner_text("#rp-need").lower()  # a disabled button says what is missing
    pg.click(".rp-q[data-sq=curb_ramps]")
    hint = pg.inner_text("#rp-spublic")
    assert pg.get_attribute(".rp-q[data-sq=curb_ramps]", "aria-pressed") == "true"
    assert pg.is_enabled("#rp-send") and not api.of("submit_street_report")  # choosing a type does not send
    pg.click("#rp-send")
    pg.wait_for_selector(".rp-pop", timeout=9000)
    b = api.of("submit_street_report")[0]
    assert b["p_category"] == "curb_ramps" and b["p_severity"] == "hard" and b["p_region"] == "oxford"
    assert abs(b["p_lat"] - UPTOWN["latitude"]) < 1e-4 and b["p_location_source"] == "gps" and b["p_website"] == ""
    assert b["p_photos_b64"] is None and (b["p_street_label"] or "") and b["p_street_label"] != "Pinned spot"
    assert "Report sent" in pg.inner_text(".rp-pop")
    # the form says the report shows on the map, and it does at once (D-137): one call saves it, nothing has to approve it,
    # and the map asks for the city's reports again so the new sign is there
    assert "show on the map" in hint
    assert [n for n, _ in api.calls if n not in ("street_ping", "report_ping", "street_reports_open")] == ["submit_street_report"]
    assert len(api.of("street_reports_open")) == 2 and all(x == {"p_region": "oxford"} for x in api.of("street_reports_open"))
    assert pg.evaluate("document.querySelector('.rp-pop').getBoundingClientRect().height") < 400  # a small popup, not a page
    pg.click(".rp-pop [data-act=done]")
    assert pg.query_selector(".ax.rp") is None
    ctx.close()


def test_the_dropdown_picks_my_location_and_the_spot_fills_in(browser, site):
    api = Api()
    ctx, pg = open_form(browser, site, api, start="event")
    pg.click(".rp-dd")
    pg.click("#rp-menu [data-w=locate]")
    labelled(pg)
    assert "Street spot" in pg.inner_text(".rp-dd") and pg.locator(".rp-q").count() == 4
    pg.select_option("#rp-sq-more", "water_ponding")
    pg.click("#rp-send")
    pg.wait_for_selector(".rp-pop", timeout=9000)
    assert api.of("submit_street_report")[0]["p_category"] == "water_ponding"
    ctx.close()


def test_photos_details_and_severity_go_with_the_one_submit(browser, site):
    api = Api()
    ctx, pg = open_form(browser, site, api)
    labelled(pg)
    pg.set_input_files("#rp-sfile", [{"name": "a.png", "mimeType": "image/png", "buffer": PNG}, {"name": "b.png", "mimeType": "image/png", "buffer": PNG}])
    pg.wait_for_selector(".rp-slot >> nth=1")
    assert pg.is_disabled("#rp-send")  # a photo does not make it ready: the type is still required
    pg.click(".rp-q[data-sq=sidewalk_obstructions]")
    group = pg.get_by_role("radiogroup", name="How severe is it?")  # on the form itself, not behind "Add a note"
    assert group.locator("label").all_inner_texts() == ["Low", "Moderate", "High"]  # the three words and nothing else
    assert pg.locator("input[name=rp-sev]:checked").get_attribute("value") == "hard"  # Moderate until the visitor says otherwise
    group.get_by_role("radio", name="High").check()
    pg.click("#rp-sdet summary")
    pg.fill("#rp-snote", "Pole in the middle")
    pg.click("#rp-send")
    pg.wait_for_selector(".rp-pop", timeout=9000)
    b = api.of("submit_street_report")[0]
    assert len(b["p_photos_b64"]) == 2 and base64_is_jpeg(b["p_photos_b64"][0])
    assert b["p_severity"] == "blocked" and b["p_note"] == "Pole in the middle" and b["p_category"] == "sidewalk_obstructions"
    ctx.close()


def base64_is_jpeg(s):
    import base64

    return base64.b64decode(s)[:3] == b"\xff\xd8\xff"


def test_choose_on_map_opens_a_map_inside_the_form(browser, site):
    api = Api()
    ctx, pg = open_form(browser, site, api, geo=False, start="event")
    pg.click(".rp-dd")
    pg.click("#rp-menu [data-w=map]")
    pg.wait_for_selector("#rp-mapslot .rp-map")
    assert pg.query_selector(".sheet.modal") is None and pg.is_disabled("#rp-send") and pg.is_disabled(".rp-q[data-sq=curb_ramps]")
    pg.click("#rp-mapslot .rp-map", position={"x": 150, "y": 100})
    pg.wait_for_selector(".rp-q[data-sq=curb_ramps]:not([disabled])")
    assert "Street spot" in pg.inner_text(".rp-dd") and pg.locator("#rp-mapslot .rp-map").count() == 1
    pg.click(".rp-q[data-sq=curb_ramps]")
    pg.click("#rp-send")
    pg.wait_for_selector(".rp-pop", timeout=9000)
    assert api.of("submit_street_report")[0]["p_location_source"] == "tapped"
    ctx.close()


def test_tapping_a_place_on_the_map_chooses_the_place(browser, site):
    ctx, pg = open_form(browser, site, Api(), geo=False, start="event")
    place = pg.evaluate("(()=>{const f=Object.values(window.__MAPDATA)[0].features.find(f=>f.geometry.type==='Point'&&f.properties.layer!=='event');return {lat:f.geometry.coordinates[1],lon:f.geometry.coordinates[0],name:f.properties.name}})()")
    ctx.close()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, geolocation={"latitude": place["lat"], "longitude": place["lon"]}, permissions=["geolocation"])
    pg = ctx.new_page()
    pg.route("**/rest/v1/rpc/*", Api().handle)
    pg.route("**/basemap.nationalmap.gov/**", lambda r: r.fulfill(status=200, content_type="image/png", body=PNG))
    pg.goto(site + "/oxford.html")
    open_report(pg)
    labelled(pg)
    pg.click(".rp-dd")
    pg.click("#rp-menu [data-w=map]")
    pg.wait_for_selector("#rp-mapslot .rp-map")
    pg.wait_for_selector("#rp-mapslot .leaflet-interactive.leaflet-interactive")  # places are drawn once the map is zoomed in
    pg.locator("#rp-mapslot path.leaflet-interactive").first.dispatch_event("click")
    pg.wait_for_selector("label.star")  # a place was chosen: the stars of the place form are back
    assert pg.query_selector("#rp-mapslot") is None
    ctx.close()


def test_a_typed_corner_places_the_spot(browser, site):
    api = Api()
    ctx, pg = open_form(browser, site, api, geo=False, start="event")
    pg.click(".rp-dd")
    pg.click("#rp-menu [data-w=map]")
    pg.click("[data-typed]")
    pg.fill("#rp-tq", "S Main St & E High St")
    pg.keyboard.press("Enter")
    pg.wait_for_selector("[data-tres]", timeout=30000)
    first = pg.inner_text("[data-tres] >> nth=0")
    assert "Main" in first and "High" in first
    pg.click("[data-tres] >> nth=0")
    pg.wait_for_selector(".rp-q[data-sq=curb_ramps]:not([disabled])")
    assert "typed" in pg.inner_text(".rp-dd")
    pg.click(".rp-q[data-sq=curb_ramps]")
    pg.click("#rp-send")
    pg.wait_for_selector(".rp-pop", timeout=9000)
    sent = api.of("submit_street_report")[0]
    assert sent["p_location_source"] == "typed" and sent["p_node_id"] is not None
    ctx.close()


def test_typing_something_unknown_says_so(browser, site):
    ctx, pg = open_form(browser, site, Api(), geo=False, start="event")
    pg.click(".rp-dd")
    pg.click("#rp-menu [data-w=map]")
    pg.click("[data-typed]")
    pg.fill("#rp-tq", "Zzyzx Boulevard")
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#rp-tres:has-text('Nothing found')", timeout=30000)
    pg.fill("#rp-tq", "")
    pg.keyboard.press("Enter")
    assert "Type a street" in pg.inner_text("#rp-tres")
    ctx.close()


def test_a_failed_send_keeps_the_form(browser, site):
    api = Api()
    ctx, pg = open_form(browser, site, api)
    labelled(pg)
    pg.route("**/rest/v1/rpc/submit_street_report", lambda r: r.fulfill(status=404, content_type="application/json", body=json.dumps({"message": "Could not find the function"})))
    pg.click(".rp-q[data-sq=curb_ramps]")
    pg.click("#rp-send")
    pg.wait_for_selector(".banner.errsum", timeout=9000)
    assert "not switched on" in pg.inner_text(".banner.errsum")
    assert pg.is_enabled("#rp-send") and pg.query_selector(".rp-pop") is None
    assert pg.get_attribute(".rp-q[data-sq=curb_ramps]", "aria-pressed") == "true"  # the choice is still there
    ctx.close()


def test_the_near_place_line_offers_the_place_instead(browser, site):
    ctx, pg = open_form(browser, site, Api(), geo=False, start="event")
    place = pg.evaluate("(()=>{const f=Object.values(window.__MAPDATA)[0].features.find(f=>f.geometry.type==='Point'&&f.properties.layer!=='event');return {lat:f.geometry.coordinates[1],lon:f.geometry.coordinates[0],name:f.properties.name}})()")
    ctx.close()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, geolocation={"latitude": place["lat"], "longitude": place["lon"]}, permissions=["geolocation"])
    pg = ctx.new_page()
    pg.route("**/rest/v1/rpc/*", Api().handle)
    pg.route("**/basemap.nationalmap.gov/**", lambda r: r.fulfill(status=200, content_type="image/png", body=PNG))
    pg.goto(site + "/oxford.html")
    open_report(pg)
    pg.wait_for_selector(".rp-near")
    assert "away" in pg.inner_text(".rp-near")
    pg.click(".rp-near [data-pid]")
    pg.wait_for_selector("label.star")
    assert place["name"] in pg.inner_text("#rp-place")
    ctx.close()


def test_basics_dialog_targets_and_escape(browser, site):
    ctx, pg = open_form(browser, site, Api())
    labelled(pg)
    assert pg.get_attribute(".ax.rp", "role") == "dialog" and pg.get_attribute(".ax.rp", "aria-modal") == "true"
    small = pg.evaluate("""() => [...document.querySelectorAll('.ax.rp .rp-dd, .ax.rp .rp-q, .ax.rp .rp-sel select, .ax.rp .rp-seg label, .ax.rp [data-spick], .ax.rp #rp-send')].filter(e => e.offsetParent).map(e => [e.id || e.className, e.getBoundingClientRect().width, e.getBoundingClientRect().height]).filter(x => x[1] < 44 || x[2] < 44)""")
    assert small == [], small
    pg.click(".rp-dd")
    pg.keyboard.press("Escape")  # Escape closes the menu first
    assert pg.query_selector("#rp-menu") is None and pg.query_selector(".ax.rp") is not None
    pg.keyboard.press("Escape")
    assert pg.query_selector(".ax.rp") is None
    ctx.close()
