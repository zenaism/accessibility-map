# ruff: noqa: E501
"""The team dashboard in a real browser, against a mocked Supabase API: who gets in (a team key in the link, kept by the
browser), the Map reports list and map, taking a report off the map and putting it back, the App feedback board, the
filters (city, dates with their checks, words), sorting, details, and the CSV and Excel files. And the database script."""

import base64
import csv
import functools
import http.server
import io
import json
import re
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from atlas import dashboard_page, ui_checks

pytest.importorskip("playwright")

from .test_report_form import PNG, Api, browser, photo_bytes  # noqa: E402, F401

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / "supabase" / "team_dashboard.sql").read_text()
JS = (ROOT / "src" / "atlas" / "web" / "dashboard" / "dashboard.js").read_text()
KEY = "ab12" * 16
OPEN = {"team_ping", "team_feedback_list", "team_reports_list", "team_photo", "team_feedback_update", "team_report_update"}


def ago(days, hours=0):
    return (datetime.now(UTC) - timedelta(days=days, hours=hours)).isoformat()


def uid(n):
    return f"00000000-0000-4000-8000-{n:012d}"


def report(n, kind, category, severity, body, location, region, days, **extra):
    row = {"id": uid(n), "kind": kind, "ref": f"R{n:07d}", "created_at": ago(days, 1), "region": region, "category": category, "severity": severity, "body": body, "location": location,
           "lat": None, "lon": None, "link_id": f"place-{n}" if kind == "place" else None, "on_map": True, "taken_off": False, "photo_count": 0, "team_notes": None,
           "expires_at": ago(-50), "updated_at": ago(days, 1)}
    row.update(extra)
    return row


def feedback(n, kind, status, body, region, days, **extra):
    row = {"id": uid(100 + n), "ref": f"F{n:07d}", "created_at": ago(days, 1), "kind": kind, "body": body, "region": region, "view": "results", "page_url": f"https://site.test/data/map/{region}.html",
           "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1", "status": status, "team_reply": None, "team_notes": None, "photo_count": 0, "updated_at": ago(days, 1)}
    row.update(extra)
    return row


def reports():
    return [
        report(1, "street", "sidewalk_obstructions", "high", "Fence across the whole sidewalk.", "6th St at Vine St", "cincinnati", 0, lat=39.1019, lon=-84.5129, photo_count=2),
        report(2, "place", "wrong_info", "moderate", "Two steps at the front door.", "Sample Cafe", "oxford", 1),
        report(3, "street", "curb_ramps", "high", "No curb ramp on the north corner.", "High St at Poplar St", "oxford", 3, lat=39.5103, lon=-84.7427),
        report(4, "street", "water_ponding", "low", "=PUDDLE() at the crossing", "Elm St at 12th St", "cincinnati", 10, lat=39.1083, lon=-84.5183),
        report(5, "place", "blocked_or_broken", "high", "The elevator is out of order.", "Sample Garage", "cincinnati", 20, photo_count=1),
        report(6, "street", "sidewalk_repair", "moderate", "Broken slab.", "Race St at 14th St", "cincinnati", 40, lat=39.1105, lon=-84.5166, on_map=False, taken_off=True, updated_at=ago(2)),
    ]


def feedbacks():
    return [
        feedback(1, "problem", "new", "The map goes blank on my tablet.", "cincinnati", 0, photo_count=1),
        feedback(2, "idea", "new", "Let me save a route.", "oxford", 1),
        feedback(3, "problem", "doing", "Send is hidden behind the keyboard.", "cincinnati", 2, team_reply="We are on it."),
        feedback(4, "problem", "done", "The legend covers the zoom buttons.", "dayton", 9),
    ]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("dash")
    html = re.sub(r"window\.__RATECFG=.*?;", 'window.__RATECFG={"url":"https://example.supabase.co","key":"sb_publishable_test"};', dashboard_page.render(), count=1)
    (root / "dashboard.html").write_text(html)
    (root / "index.html").write_text("<title>map</title>")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def open_dash(browser, site, key=KEY, width=1280, height=900, rp=None, fb=None, theme="light", wait=True, prep=None):  # noqa: F811
    ctx = browser.new_context(viewport={"width": width, "height": height}, accept_downloads=True)
    ctx.add_init_script(f"try{{localStorage.setItem('atlas.theme','{theme}')}}catch(e){{}}")
    pg = ctx.new_page()
    pg.api, pg.errors = Api(), []
    pg.api.answers.update({"team_reports_list": json.dumps(reports() if rp is None else rp), "team_feedback_list": json.dumps(feedbacks() if fb is None else fb),
                           "team_photo": json.dumps(base64.b64encode(photo_bytes()).decode()), "team_report_update": "true", "team_feedback_update": "true"})
    if prep:
        prep(pg)
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: pg.errors.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    pg.route("**/basemap.nationalmap.gov/**", lambda r: r.fulfill(status=200, content_type="image/png", body=PNG))
    pg.route("**/rest/v1/rpc/*", pg.api.handle)
    pg.goto(f"{site}/dashboard.html" + (f"#team={key}" if key else ""))
    if wait:
        pg.wait_for_selector("#bd-main .bd-tiles, #bd-main .bd-cols, #bd-main .bd-split")
    return pg


# the pop-up window has finished fading in (a check made halfway sees pale words)
SHOWN = "(() => { const p = document.querySelector('.bd-pop'), s = document.querySelector('.bd-side'); return p && s && getComputedStyle(p).opacity === '1' && getComputedStyle(s).opacity === '1'; })()"


def table_rows(pg):
    return [r.replace("\n", " ") for r in pg.locator(".bd-table tbody tr").all_inner_texts()]


# ---------------------------------------------------------------- the database script


def test_the_script_parses_and_only_the_key_checked_functions_are_open():
    import pglast

    assert len(pglast.parse_sql(SQL)) >= 20
    assert "alter table public.team_devices enable row level security" in SQL
    assert "revoke all on public.team_devices from anon, authenticated" in SQL
    assert set(re.findall(r"grant execute on function public\.(\w+) to anon, authenticated", SQL)) == OPEN
    for fn in ("team_add_device", "_team_ok"):
        assert f"revoke all on function public.{fn} from public, anon, authenticated" in SQL
    for fn in OPEN - {"team_ping"}:   # every open function refuses before it reads or writes anything
        body = SQL.split(f"function public.{fn}(", 1)[1].split("end $$;", 1)[0]
        assert body.split("begin", 1)[1].lstrip().startswith("if not _team_ok(p_key) then raise exception 'This team link is switched off.'"), fn
    assert "sha256(convert_to(v_key, 'UTF8'))" in SQL and "sb_secret" not in SQL and "service_role" not in SQL
    assert "grant select" not in SQL.lower()


def test_the_page_and_the_script_agree_on_names():
    called = set(re.findall(r"rpc\('(\w+)'", JS))
    assert called == OPEN - {"team_ping"}
    for fn in called:
        sig = SQL.split(f"function public.{fn}(", 1)[1].split(")", 1)[0]
        sent = set(re.findall(r"\b(p_\w+):", " ".join(re.findall(r"rpc\('" + fn + r"', \{(.*?)\}\)", JS))))
        assert sent | {"p_key"} <= set(re.findall(r"\b(p_\w+) ", sig)), (fn, sent)
    cols = set(re.findall(r"(\w+) (?:uuid|text|timestamptz|boolean|int|double precision)[,)]", SQL.split("function public.team_reports_list(", 1)[1].split("language", 1)[0]))
    assert {"on_map", "taken_off", "photo_count", "severity", "location", "lat", "lon", "link_id", "expires_at"} <= cols


def test_the_page_is_not_for_search_engines_and_holds_no_data():
    html = dashboard_page.render()
    assert '<meta name="robots" content="noindex">' in html and "sb_secret" not in html and "service_role" not in html
    assert "<title>Team dashboard · Accessibility Map</title>" in html


# ---------------------------------------------------------------- who gets in


def test_without_a_team_link_the_page_shows_nothing_and_asks_nothing(browser, site):  # noqa: F811
    pg = open_dash(browser, site, key="", wait=False)
    pg.wait_for_selector(".state")
    assert "This page is for the team" in pg.locator(".state").inner_text() and pg.api.calls == []
    assert pg.locator("#bd-csv").count() == 0 and pg.errors == []


def test_the_key_goes_from_the_link_into_the_browser_and_out_of_the_address(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    assert "team=" not in pg.url and pg.evaluate("localStorage.getItem('atlas-team')") == KEY
    assert pg.api.of("team_reports_list") == [{"p_key": KEY}] and pg.api.of("team_feedback_list") == [{"p_key": KEY}]
    assert pg.get_by_role("tab", name="Map reports").get_attribute("aria-selected") == "true"
    pg.goto(f"{site}/dashboard.html")   # the next visit needs no link
    pg.wait_for_selector(".bd-table")
    assert pg.errors == []


def test_a_switched_off_key_and_a_failed_load_say_so(browser, site):  # noqa: F811
    pg = open_dash(browser, site, wait=False, prep=lambda p: p.api.fail.update({"team_reports_list": [(400, "This team link is switched off.")]}))
    pg.wait_for_selector(".state")
    assert "This team link is switched off" in pg.locator(".state").inner_text()
    pg = open_dash(browser, site, wait=False, prep=lambda p: p.api.fail.update({"team_feedback_list": [(500, "boom")]}))
    pg.get_by_role("button", name="Try again").click()
    pg.wait_for_selector(".bd-table")


# ---------------------------------------------------------------- Map reports: the list


def test_the_list_shows_every_city_with_calm_rows(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    assert [h.strip() for h in pg.locator(".bd-table th").all_inner_texts()] == ["Problem", "Severity", "Location", "Reported", "Resolve"]
    rows = table_rows(pg)
    assert len(rows) == 6 and "Sidewalk blocked" in rows[0] and "High" in rows[0] and "6th St at Vine St" in rows[0] and "Cincinnati, OH" in rows[0] and "2 photos" in rows[0]
    assert "Mark as resolved" in rows[0] and "Details" in rows[0] and "Resolved" in rows[5] and "Mark as resolved" not in rows[5]
    assert pg.locator(".bd-tile b").all_inner_texts() == ["5", "3", "3", "1"]   # on the map, high, new this week, taken off
    weights = pg.evaluate("[...document.querySelectorAll('.bd-table tbody .bd-name, .bd-table tbody .bd-loc, .bd-table tbody .bd-tt')].map(e => +getComputedStyle(e).fontWeight)")
    assert weights and max(weights) <= 400 and pg.locator(".bd-table tbody b, .bd-table tbody strong").count() == 0
    assert pg.evaluate("Math.max(...[...document.querySelectorAll('.bd-tile b, .bd-sev, .bd-city')].map(e => +getComputedStyle(e).fontWeight))") <= 500
    # two calm lines a row: plain grey city and photos, a dot with a word for severity, the words on one line, a round tick in a centred column
    first = pg.locator(".bd-table tbody tr").first
    assert first.locator(".bd-city, .bd-sev, .bd-offb, .btn").count() == 0 and first.locator(".bd-sevd .bd-dot.high").count() == 1
    assert first.locator(".bd-tt").evaluate("e => getComputedStyle(e).whiteSpace") == "nowrap" and first.bounding_box()["height"] <= 76
    off, cell, head = first.locator(".bd-offi").bounding_box(), first.locator("td.bd-rs").bounding_box(), pg.locator(".bd-table th.bd-rs").bounding_box()
    assert off["width"] >= 32 and abs((off["x"] + off["width"] / 2) - (cell["x"] + cell["width"] / 2)) <= 1 and pg.locator(".bd-table th.bd-rs").evaluate("e => getComputedStyle(e).textAlign") == "center"
    assert abs(head["x"] - cell["x"]) <= 1 and first.locator(".bd-offi").get_attribute("title") == "Mark as resolved"
    first.locator("td").nth(2).click()   # a click anywhere on the row opens the pop-up window
    pg.wait_for_selector(".bd-side")
    assert pg.locator(".bd-side").get_attribute("aria-modal") == "true" and first.get_attribute("data-cur") == ""
    pg.keyboard.press("Escape")
    assert pg.errors == []


def test_a_report_with_no_severity_shows_n_a_and_can_be_filtered(browser, site):  # noqa: F811
    pg = open_dash(browser, site, rp=reports() + [report(9, "place", "other", None, "No severity was picked.", "Sample Hall", "oxford", 5)])
    assert "N/A" in table_rows(pg)[3] and pg.locator(".bd-table abbr").get_attribute("title") == "Not available"
    assert pg.locator("#f-sev option").all_inner_texts() == ["Any severity", "High", "Moderate", "Low", "N/A"]
    pg.select_option("#f-sev", "none")
    assert len(table_rows(pg)) == 1 and "Sample Hall" in table_rows(pg)[0] and "Not said" not in pg.locator("#dash").inner_text()


def test_filters_narrow_the_list_show_the_count_and_clear_in_one_go(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    count, clear = pg.locator("#bd-count"), pg.locator("#f-clear")
    assert [t.strip() for t in pg.get_by_role("tab").all_inner_texts()] == ["Map reports", "App feedback"]   # no numbers on the tabs
    assert pg.locator("#f-city option").all_inner_texts() == ["All cities", "Cincinnati, OH", "Oxford, OH"]
    assert count.inner_text() == "6 reports" and clear.is_hidden() and "on" not in pg.locator("#f-city").get_attribute("class").split()
    pg.select_option("#f-city", "oxford")   # a filter that is on is tinted, the count follows, and Clear filters appears
    assert len(table_rows(pg)) == 2 and pg.evaluate("document.activeElement.id") == "f-city" and "on" in pg.locator("#f-city").get_attribute("class").split()
    assert count.inner_text() == "2 of 6 reports" and clear.is_visible() and pg.locator(".bd-tile b").all_inner_texts() == ["2", "1", "2", "0"]
    pg.select_option("#f-city", "")
    assert clear.is_hidden()
    pg.select_option("#f-sort", "sev")
    assert [("High" in r, "Moderate" in r, "Low" in r) for r in table_rows(pg)] == [(True, False, False)] * 3 + [(False, True, False)] * 2 + [(False, False, True)]
    pg.select_option("#f-sort", "city")
    assert ["Oxford" in r for r in table_rows(pg)] == [False] * 4 + [True] * 2 and clear.is_hidden()   # an order is not a filter
    assert pg.locator("#f-sev option").all_inner_texts() == ["Any severity", "High", "Moderate", "Low"]
    pg.select_option("#f-sev", "high")
    assert len(table_rows(pg)) == 3 and all("High" in r for r in table_rows(pg)) and pg.evaluate("document.activeElement.id") == "f-sev"
    assert "on" in pg.locator("#f-sev").get_attribute("class").split() and count.inner_text() == "3 of 6 reports"
    pg.select_option("#f-sev", "low")
    assert len(table_rows(pg)) == 1 and "Elm St" in table_rows(pg)[0]
    pg.fill("#f-q", "nothing like this")   # the count and the button follow the typing, and the search keeps the cursor
    assert "No reports match" in pg.locator("#bd-main").inner_text() and count.inner_text() == "0 of 6 reports" and pg.evaluate("document.activeElement.id") == "f-q"
    pg.locator("#bd-main").get_by_role("button", name="Clear filters").click()   # the way out is offered right there
    assert len(table_rows(pg)) == 6 and count.inner_text() == "6 reports" and clear.is_hidden() and pg.locator("#f-q").input_value() == ""
    assert pg.locator("#f-sev").input_value() == "" and pg.evaluate("document.activeElement.id") == "f-q"
    pg.select_option("#f-sort", "old")
    assert "Broken slab" in table_rows(pg)[0]
    pg.fill("#f-q", "curb oxford")
    assert len(table_rows(pg)) == 1 and count.inner_text() == "1 of 6 reports"
    pg.select_option("#f-dates", "7")
    clear.click()
    assert len(table_rows(pg)) == 6 and pg.locator("#f-dates").input_value() == "all" and "Broken slab" in table_rows(pg)[0] and pg.errors == []


def test_a_menu_opens_below_its_button_and_its_arrow_has_room(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    assert pg.evaluate("[...document.querySelectorAll('select.bd-pick')].every(s => parseFloat(getComputedStyle(s).paddingRight) >= 40)")
    if not pg.evaluate("CSS.supports('appearance', 'base-select')"):
        pytest.skip("this browser draws the menus itself")
    pg.locator("#f-dates").click()
    option = pg.locator("#f-dates option", has_text="Last 7 days")
    option.wait_for()
    button = pg.locator("#f-dates").bounding_box()
    assert option.bounding_box()["y"] >= button["y"] + button["height"]   # the list is under the button, not on top of it
    option.click()
    assert pg.locator("#f-dates").input_value() == "7" and len(table_rows(pg)) == 3 and pg.locator("#bd-count").inner_text() == "3 of 6 reports"
    pg.locator("#f-sort").focus()   # and the keyboard still works as on any menu
    pg.keyboard.press("ArrowDown")
    assert pg.locator("#f-sort").input_value() in ("new", "old") and pg.errors == []


def test_dates_filter_and_a_date_that_cannot_be_right_is_refused(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    pg.select_option("#f-dates", "7")
    assert len(table_rows(pg)) == 3
    pg.select_option("#f-dates", "30")
    assert len(table_rows(pg)) == 5
    pg.select_option("#f-dates", "custom")
    assert pg.evaluate("document.activeElement.id") == "f-from" and len(table_rows(pg)) == 6

    def day(n):   # the calendar day of a sample that is n days old (samples are n days and 1 hour old: right after midnight that is the day before)
        return (datetime.now() - timedelta(days=n, hours=1)).strftime("%Y-%m-%d")

    def put(field, value):
        pg.fill(field, value)
        pg.locator(field).dispatch_event("change")

    put("#f-from", day(12))
    put("#f-to", day(2))
    assert len(table_rows(pg)) == 2 and pg.locator("#f-derr").count() == 0
    put("#f-from", day(1))   # after To
    assert "The From date is after the To date" in pg.locator("#f-derr").inner_text()
    assert pg.locator("#f-from").get_attribute("aria-invalid") == "true" and pg.locator("#f-from").get_attribute("aria-describedby") == "f-derr"
    assert len(table_rows(pg)) == 2   # the list keeps the last range that made sense
    put("#f-from", day(12))
    assert pg.locator("#f-derr").count() == 0
    put("#f-to", day(-3))   # in the future
    assert "The To date is in the future" in pg.locator("#f-derr").inner_text() and pg.locator("#f-to").get_attribute("aria-invalid") == "true"
    assert pg.locator("#f-to").get_attribute("max") == datetime.now().strftime("%Y-%m-%d")   # today
    put("#f-to", "")
    assert pg.locator("#f-derr").count() == 0 and len(table_rows(pg)) == 4   # From alone: everything since
    pg.select_option("#f-dates", "all")
    assert pg.locator("#f-from").count() == 0 and len(table_rows(pg)) == 6 and pg.errors == []


def test_take_off_the_map_and_undo(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    pg.locator(".bd-table tbody tr").first.get_by_role("button", name=re.compile("Mark as resolved")).click()
    pg.wait_for_selector(".toast")
    assert pg.api.of("team_report_update") == [{"p_key": KEY, "p_kind": "street", "p_id": uid(1), "p_on_map": False, "p_notes": ""}]
    assert "Resolved today" in table_rows(pg)[0] and pg.locator(".bd-tile b").all_inner_texts() == ["4", "2", "3", "2"]
    pg.locator(".toast").get_by_role("button", name="Undo").click()
    pg.wait_for_function("document.querySelector('.bd-table tbody tr:first-child .bd-offi')")
    assert pg.api.of("team_report_update")[-1]["p_on_map"] is True and "Mark as resolved" in table_rows(pg)[0]
    pg.api.fail["team_report_update"] = [(500, "boom")]   # a failed save changes nothing on the page
    pg.locator(".bd-table tbody tr").first.get_by_role("button", name=re.compile("Mark as resolved")).click()
    pg.wait_for_selector(".toast >> text=Not saved")
    assert "Mark as resolved" in table_rows(pg)[0]


def test_details_show_the_photos_the_spot_and_keep_a_team_note(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    opener = pg.locator(".bd-table tbody tr").first.get_by_role("button", name=re.compile("Details"))
    opener.click()
    side = pg.locator(".bd-side")
    side.wait_for()
    assert pg.evaluate("document.activeElement.id") == "bd-side-h" and "R0000001" in side.inner_text()
    # a task pane: the main action on top, a large title, then quiet fields with the names on the left
    assert side.locator(".bd-sh").get_by_role("button", name="Mark as resolved").count() == 1 and side.locator("h2").inner_text() in table_rows(pg)[0]
    assert side.locator("dt").all_inner_texts() == ["Severity", "Location", "City", "Reported", "Code"] and "Description" in side.inner_text()
    lefts = pg.evaluate("[...document.querySelectorAll('.bd-side dd')].map(d => Math.round(d.getBoundingClientRect().left))")
    assert len(set(lefts)) == 1 and side.locator("h2").evaluate("e => parseFloat(getComputedStyle(e).fontSize)") >= 22
    save = pg.locator("#bd-save").bounding_box()
    assert save["width"] <= 140 and save["x"] + save["width"] >= side.bounding_box()["x"] + side.bounding_box()["width"] - 24   # a small Save at the right
    # it is a pop-up window in the middle of the page, over a dimmed page that does not move
    win, view = side.bounding_box(), pg.viewport_size
    assert side.get_attribute("aria-modal") == "true" and abs((win["x"] + win["width"] / 2) - view["width"] / 2) <= 2 and win["x"] > 100 and win["y"] > 0
    assert pg.locator(".bd-tw").bounding_box()["width"] == pg.locator("#bd-bar .bd-filters").bounding_box()["width"]   # nothing behind is pushed aside
    for _ in range(12):   # Tab stays inside the window
        pg.keyboard.press("Tab")
        assert pg.evaluate("!!document.activeElement.closest('.bd-side')")
    pg.evaluate("document.getElementById('bd-side-h').focus()")
    pg.wait_for_selector(".bd-photos img")
    assert side.locator(".bd-photos img").count() == 2 and side.locator("#bd-mini .leaflet-tile-pane").count() == 1
    # a click on a photo shows it big over the page; arrows go to the other one; Escape closes the photo, not the details
    small = side.locator(".bd-photos img").first.bounding_box()
    side.get_by_role("button", name=re.compile("Photo 1 of 2")).click()
    big = pg.get_by_role("dialog", name="Photo 1 of 2")
    assert big.locator("img").bounding_box()["height"] >= 3 * small["height"] and pg.evaluate("document.activeElement.getAttribute('aria-label')") == "Close photo"
    big.get_by_role("button", name="Next photo").click()
    assert pg.get_by_role("dialog", name="Photo 2 of 2").count() == 1
    pg.keyboard.press("ArrowRight")
    assert pg.get_by_role("dialog", name="Photo 1 of 2").count() == 1
    pg.keyboard.press("Tab")
    assert pg.evaluate("!!document.activeElement.closest('#bd-zoom')")   # Tab stays inside the photo
    pg.keyboard.press("Escape")
    assert pg.locator("#bd-zoom").count() == 0 and pg.locator(".bd-side").count() == 1 and pg.evaluate("document.activeElement.dataset.zoom") == "0"
    side.get_by_role("button", name=re.compile("Photo 2 of 2")).click()
    pg.locator("#bd-zoom").click(position={"x": 5, "y": 300})   # a click beside the photo closes it too
    assert pg.locator("#bd-zoom").count() == 0 and pg.errors == []
    assert [c["p_position"] for c in pg.api.of("team_photo")] == [1, 2] and pg.api.of("team_photo")[0]["p_kind"] == "street"
    text = side.inner_text()
    assert "Location" in text and "6th St at Vine St" in text and "Reported" in text and "Kind" not in text and "On the map" not in text
    pg.fill("#bd-note", "Sent to the city.")
    pg.get_by_role("button", name="Save").click()
    pg.wait_for_selector(".toast >> text=Saved")
    assert pg.api.of("team_report_update")[-1] == {"p_key": KEY, "p_kind": "street", "p_id": uid(1), "p_on_map": True, "p_notes": "Sent to the city."}
    assert pg.locator("#bd-note").input_value() == "Sent to the city."
    pg.keyboard.press("Escape")
    assert pg.locator(".bd-side").count() == 0 and pg.evaluate("document.activeElement.dataset.open") == uid(1)
    pg.locator(".bd-table tbody tr").nth(1).get_by_role("button", name=re.compile("Details")).click()   # a place problem links to its place
    assert pg.locator(".bd-side a").get_attribute("href") == "index.html?region=oxford#place=place-2"
    pg.locator(".bd-pop").click(position={"x": 8, "y": 8})   # a click beside the window closes it
    assert pg.locator(".bd-side").count() == 0
    pg.locator(".bd-table tbody tr").nth(5).get_by_role("button", name=re.compile("Details")).click()   # one that was taken off can go back
    assert "Resolved" in pg.locator(".bd-side .bd-donetag").inner_text()
    pg.locator(".bd-side").get_by_role("button", name="Reopen").click()
    pg.wait_for_selector(".toast >> text=Reopened")
    assert pg.api.of("team_report_update")[-1]["p_on_map"] is True and pg.errors == []


# ---------------------------------------------------------------- Map reports: the map


def test_the_map_view_shows_one_city_with_a_numbered_pin_for_each_street_problem(browser, site):  # noqa: F811
    far = report(7, "street", "street_sign", "low", "Pinned far from the city.", "Somewhere else", "cincinnati", 50, lat=39.6, lon=-84.9, on_map=False, taken_off=True)
    pg = open_dash(browser, site, rp=reports() + [far])
    pg.get_by_role("button", name="Map", exact=True).click()
    pg.wait_for_selector(".bd-pin")
    assert pg.locator("#f-city option").all_inner_texts() == ["Cincinnati, OH", "Oxford, OH"] and pg.locator("#f-city").input_value() == "cincinnati"
    assert [p.strip() for p in pg.locator(".bd-pin").all_inner_texts()] == ["1", "2", "3", "4"] and pg.locator(".bd-pin.off").count() == 2
    assert pg.locator(".bd-list .bd-card").count() == 5 and pg.locator(".bd-list .bd-num:not(.none)").count() == 4
    assert "no pin" not in pg.locator("#bd-main").inner_text()
    assert pg.evaluate("AtlasDashboard.S.map.getZoom()") >= 14   # opens on the city, not on a far-away pin
    pg.locator(".bd-pin").nth(1).click()
    assert pg.locator(".bd-list [data-cur]").get_attribute("data-row") == uid(4)
    pg.select_option("#f-city", "oxford")
    pg.wait_for_function("document.querySelectorAll('.bd-pin').length === 1")
    pg.get_by_role("button", name="List", exact=True).click()
    assert pg.locator("#f-city").input_value() == "oxford" and len(table_rows(pg)) == 2
    pg.reload()   # the view and the tab are remembered
    pg.wait_for_selector(".bd-table")
    assert pg.errors == []


# ---------------------------------------------------------------- App feedback: the board


def test_the_board_moves_feedback_between_three_columns(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    pg.get_by_role("tab", name="App feedback").click()
    cols = pg.locator(".bd-col")
    assert [c.strip().replace("\n", " ") for c in pg.locator(".bd-ch").all_inner_texts()] == ["To do 2", "Working on it 1", "Fixed 1"]
    card = cols.nth(0).locator(".bd-card").first
    assert "A problem" in card.inner_text() and "Cincinnati" in card.inner_text() and "Photo" in card.inner_text()
    card.locator("select").select_option("doing")
    pg.wait_for_function("document.querySelectorAll('.bd-col')[1].querySelectorAll('.bd-card').length === 2")
    assert pg.api.of("team_feedback_update") == [{"p_key": KEY, "p_id": uid(101), "p_status": "doing", "p_reply": "", "p_notes": ""}]
    assert pg.evaluate("document.activeElement.dataset.status") == uid(101)
    # dragging does the same
    pg.evaluate("""(id) => { const dt = new DataTransfer(), card = document.querySelector('[data-row="' + id + '"]'), col = document.querySelectorAll('.bd-col')[2];
        card.dispatchEvent(new DragEvent('dragstart', {bubbles: true, dataTransfer: dt})); col.dispatchEvent(new DragEvent('dragover', {bubbles: true, cancelable: true, dataTransfer: dt}));
        col.dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: dt})); }""", uid(102))
    pg.wait_for_function("document.querySelectorAll('.bd-col')[2].querySelectorAll('.bd-card').length === 2")
    assert pg.api.of("team_feedback_update")[-1]["p_status"] == "done" and pg.api.of("team_feedback_update")[-1]["p_id"] == uid(102)
    pg.select_option("#f-kind", "idea")
    assert pg.locator(".bd-col .bd-card").count() == 1
    assert pg.locator("#bd-count").inner_text() == "1 of 4 feedback messages"
    pg.select_option("#f-kind", "")
    pg.select_option("#f-city", "dayton")
    assert pg.locator(".bd-col .bd-card").count() == 1 and pg.errors == []


def test_feedback_details_save_status_reply_and_note(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    pg.get_by_role("tab", name="App feedback").click()
    pg.locator(f'[data-row="{uid(103)}"]').get_by_role("button", name=re.compile("Details")).click()
    side = pg.locator(".bd-side")
    assert "Feedback F0000003" in side.inner_text() and "iPhone, Safari" in side.inner_text() and "/data/map/cincinnati.html" in side.inner_text()
    assert pg.locator("#bd-reply").input_value() == "We are on it." and pg.locator("#bd-reply").get_attribute("maxlength") == "200"
    assert pg.locator("#bd-fstatus option").all_inner_texts() == ["To do", "Working on it", "Fixed"] and pg.locator("#bd-fstatus").input_value() == "doing"
    assert side.get_by_label("Status", exact=True).count() == 1 and side.locator("[data-pick-status]").count() == 0   # one menu, no row of buttons
    lab, sel = side.locator("label[for=bd-fstatus]").bounding_box(), pg.locator("#bd-fstatus").bounding_box()
    assert sel["height"] <= 32 and sel["width"] <= 170 and sel["x"] > lab["x"] + lab["width"] and abs((sel["y"] + sel["height"] / 2) - (lab["y"] + lab["height"] / 2)) <= 3   # a small pill beside its label
    pg.select_option("#bd-fstatus", "done")
    pg.fill("#bd-reply", "Fixed in the new form.")
    pg.fill("#bd-note", "See commit.")
    side.get_by_role("button", name="Save").click()
    pg.wait_for_selector(".toast >> text=Saved")
    assert pg.api.of("team_feedback_update")[-1] == {"p_key": KEY, "p_id": uid(103), "p_status": "done", "p_reply": "Fixed in the new form.", "p_notes": "See commit."}
    assert pg.locator(".bd-col").nth(2).locator(".bd-card").count() == 2 and "Fixed in the new form." in pg.locator(".bd-col").nth(2).inner_text()
    pg.keyboard.press("Escape")
    pg.locator(f'[data-row="{uid(101)}"]').get_by_role("button", name=re.compile("Details")).click()
    pg.wait_for_selector(".bd-photos img")
    assert pg.api.of("team_photo")[-1] == {"p_key": KEY, "p_kind": "feedback", "p_id": uid(101), "p_position": 1} and pg.errors == []


# ---------------------------------------------------------------- export


def test_csv_holds_the_rows_on_screen_and_keeps_formulas_as_words(browser, site, tmp_path):  # noqa: F811
    pg = open_dash(browser, site)
    pg.select_option("#f-city", "cincinnati")
    with pg.expect_download() as d:
        pg.get_by_role("button", name="Export CSV").click()
    assert re.fullmatch(r"map-reports-\d{4}-\d\d-\d\d\.csv", d.value.suggested_filename)
    d.value.save_as(tmp_path / "r.csv")
    raw = (tmp_path / "r.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    assert len(rows) == 4 and {r["City"] for r in rows} == {"Cincinnati, OH"}
    assert list(rows[0]) == ["Code", "Reported", "City", "Location", "Kind", "Problem", "Severity", "What they wrote", "On the map", "Resolved", "Latitude", "Longitude", "Team note", "Photos"]
    first = rows[0]
    assert first["Location"] == "6th St at Vine St" and first["Severity"] == "High" and first["Photos"] == "2" and first["On the map"] == "Yes" and first["Latitude"] == "39.1019"
    assert [r["What they wrote"] for r in rows if "PUDDLE" in r["What they wrote"]] == ["'=PUDDLE() at the crossing"]
    assert rows[3]["On the map"] == "No" and rows[3]["Resolved"]


def test_excel_holds_the_rows_and_the_photos(browser, site, tmp_path):  # noqa: F811
    openpyxl = pytest.importorskip("openpyxl")
    pg = open_dash(browser, site)
    with pg.expect_download() as d:
        pg.get_by_role("button", name="Export Excel").click()
    assert re.fullmatch(r"map-reports-\d{4}-\d\d-\d\d\.xlsx", d.value.suggested_filename)
    d.value.save_as(tmp_path / "r.xlsx")
    ws = openpyxl.load_workbook(tmp_path / "r.xlsx").active
    head = [c.value for c in ws[1]]
    assert ws.title == "Map reports" and head[-2:] == ["Photo 1", "Photo 2"] and head[3] == "Location" and head[6] == "Severity" and ws.max_row == 7
    assert ws["D2"].value == "6th St at Vine St" and ws["G2"].value == "High" and ws["K2"].value == 39.1019 and ws["H5"].value == "=PUDDLE() at the crossing" and ws["H5"].data_type == "s"
    where = sorted((im.anchor._from.row, im.anchor._from.col) for im in ws._images)
    assert where == [(1, 13), (1, 14), (5, 13)]   # two photos on the first report, one on the fifth, in the photo columns
    from PIL import Image

    data = [im._data() for im in ws._images]
    assert all(d[:3] == b"\xff\xd8\xff" for d in data) and ws.row_dimensions[2].height == 84
    assert {Image.open(io.BytesIO(d)).size for d in data} == {(480, 320)}   # a large photo goes in smaller: the file stays light
    assert len(pg.api.of("team_photo")) == 3 and pg.evaluate("window.__dashLastExport") == {"rows": 6, "photos": 3}
    pg.get_by_role("tab", name="App feedback").click()   # the other tab exports its own rows
    with pg.expect_download() as d:
        pg.get_by_role("button", name="Export Excel").click()
    d.value.save_as(tmp_path / "f.xlsx")
    ws = openpyxl.load_workbook(tmp_path / "f.xlsx").active
    assert ws.title == "App feedback" and [c.value for c in ws[1]][-1] == "Photo" and ws.max_row == 5 and len(ws._images) == 1 and ws["F4"].value == "Working on it"
    assert pg.errors == []


def test_the_top_has_the_map_logo_then_the_name_then_quiet_export_buttons(browser, site):  # noqa: F811
    pg = open_dash(browser, site)
    brand = pg.locator("header.appbar a.brand")   # the same bar and logo as the map, in the same corner; it leads to the map
    assert brand.inner_text().strip() == "Accessibility Map" and brand.get_attribute("href") == "index.html" and brand.locator("svg").count() == 1
    assert brand.bounding_box()["x"] < 40 and pg.locator("header.appbar").bounding_box()["y"] == 0
    bar, name = pg.locator("header.appbar").bounding_box(), pg.get_by_role("heading", level=1)
    assert name.inner_text() == "Team dashboard" and name.bounding_box()["y"] >= bar["y"] + bar["height"] + 10   # the name sits lower, under the bar
    for label in ("Export CSV", "Export Excel"):   # under the name, grey, no border
        b = pg.get_by_role("button", name=label)
        assert b.bounding_box()["y"] > name.bounding_box()["y"] + name.bounding_box()["height"] and b.bounding_box()["height"] >= 32
        assert pg.evaluate("(e) => [getComputedStyle(e).borderTopWidth, getComputedStyle(e).color === getComputedStyle(document.querySelector('#bd-count')).color]", b.element_handle()) == ["0px", True]
    brand.click()
    pg.wait_for_url("**/index.html")


def test_on_a_card_the_corner_button_takes_the_report_off_the_map(browser, site):  # noqa: F811
    pg = open_dash(browser, site, width=390, height=844)
    first = pg.locator(".bd-list .bd-card").first
    first.get_by_role("button", name=re.compile("Mark as resolved")).click()
    pg.wait_for_selector(".toast")
    assert pg.api.of("team_report_update")[-1]["p_on_map"] is False and pg.api.of("team_report_update")[-1]["p_id"] == uid(1)
    assert "Resolved today" in first.inner_text() and first.locator(".bd-offi").count() == 0
    pg.locator(".toast").get_by_role("button", name="Undo").click()
    pg.wait_for_function("document.querySelector('.bd-list .bd-card:first-child .bd-offi')")
    assert pg.api.of("team_report_update")[-1]["p_on_map"] is True and pg.errors == []


def test_a_feedback_card_keeps_its_status_small_and_details_read_in_calm_grey(browser, site):  # noqa: F811
    pg = open_dash(browser, site, width=1440, height=900)
    pg.get_by_role("tab", name="App feedback").click()
    card = pg.locator(".bd-col .bd-card").first
    st, box = card.locator("select[data-status]").bounding_box(), card.bounding_box()
    assert st["height"] <= 32 and st["width"] <= 150 and st["y"] <= box["y"] + 16 and st["x"] + st["width"] >= box["x"] + box["width"] - 20   # a small pill in the corner
    assert card.locator(".bd-cf").count() == 0 and card.locator(".bd-m").get_by_role("button", name=re.compile("Details")).count() == 1 and box["height"] <= 140
    card.get_by_role("button", name=re.compile("Details")).click()
    pg.wait_for_selector(".bd-side")
    grey = pg.evaluate("getComputedStyle(document.querySelector('.bd-facts dt')).color")
    look = pg.evaluate("['.bd-lab', '.bd-facts label', '.bd-sb .field label'].map(s => { const c = getComputedStyle(document.querySelector(s)); return [c.color, c.fontWeight]; })")
    assert all(c == grey and w == "400" for c, w in look) and pg.errors == []


def test_a_click_anywhere_on_a_card_opens_its_details(browser, site):  # noqa: F811
    pg = open_dash(browser, site, width=1440, height=900)
    pg.get_by_role("tab", name="App feedback").click()
    card = pg.locator(".bd-col .bd-card").first
    row = card.get_attribute("data-row")
    card.locator(".bd-t").click()   # the words, not the Details button
    pg.wait_for_selector(".bd-side")
    assert card.get_attribute("data-cur") == "" and pg.evaluate("AtlasDashboard.S.open") == row
    pg.keyboard.press("Escape")
    assert pg.locator(".bd-side").count() == 0
    card.locator("select[data-status]").click()   # its status menu is not a click on the card
    pg.keyboard.press("Escape")
    assert pg.locator(".bd-side").count() == 0
    pg.get_by_role("tab", name="Map reports").click()   # the report cards beside the map work the same way
    pg.get_by_role("button", name="Map", exact=True).click()
    pg.wait_for_selector(".bd-pin")
    pg.locator(".bd-list .bd-card").first.locator(".bd-name").click()
    pg.wait_for_selector(".bd-side")
    assert pg.locator(".bd-side dt").first.inner_text() == "Severity" and pg.errors == []


def test_a_city_is_written_with_its_state():
    from atlas import dashboard_page

    assert dashboard_page.city_label("Cincinnati, Ohio") == "Cincinnati, OH" and dashboard_page.city_label("Washington, District of Columbia") == "Washington, DC"
    assert dashboard_page.city_label("Somewhere, Nowhere") == "Somewhere" and dashboard_page.city_label("Oxford") == "Oxford"
    assert {v["name"] for v in dashboard_page._regions().values()} >= {"Cincinnati, OH", "Oxford, OH", "Dayton, OH", "Baltimore, MD"}


def test_the_filters_are_one_slim_row(browser, site):  # noqa: F811
    pg = open_dash(browser, site, width=1440, height=900)
    bar = pg.locator("#bd-bar .bd-filters").bounding_box()
    assert bar["height"] <= 48   # search, the menus, the count and List / Map on one line
    tops = pg.evaluate("[...document.querySelectorAll('#f-q, #f-city, #f-dates, #f-sev, #f-sort, #bd-count, .bd-view')].map(e => Math.round(e.getBoundingClientRect().top + e.getBoundingClientRect().height / 2))")
    assert max(tops) - min(tops) <= 2
    pg.get_by_role("tab", name="App feedback").click()
    assert pg.locator("#f-kind option").all_inner_texts() == ["Any kind", "Problems", "Ideas"] and pg.locator("#bd-bar .bd-filters").bounding_box()["height"] <= 48


def test_the_top_is_compact_so_the_reports_start_high_on_the_page(browser, site):  # noqa: F811
    pg = open_dash(browser, site, width=1440, height=900)
    assert pg.locator("#bd-bar .bd-filters").bounding_box()["y"] <= 150 and pg.locator(".bd-tiles").bounding_box()["y"] <= 205
    pg.get_by_role("button", name="Map", exact=True).click()
    pg.wait_for_selector(".bd-pin")
    assert pg.locator("#bd-map").bounding_box()["y"] <= 205 and pg.locator("#bd-map").bounding_box()["height"] >= 650


def test_on_a_wide_screen_the_dashboard_is_one_centred_column(browser, site):  # noqa: F811
    pg = open_dash(browser, site, width=1800, height=900)
    box = pg.locator(".bd-tw").bounding_box()
    assert box["width"] == 1200 and abs(box["x"] - 300) <= 1
    cols = pg.evaluate("[...document.querySelectorAll('.bd-table th')].map(t => t.getBoundingClientRect().width)")
    assert cols[2] <= 0.23 * 1200 and cols[0] >= 0.38 * 1200   # the location column is modest, the problem and its words get the room
    assert pg.evaluate("[...document.querySelectorAll('.bd-table td:nth-child(4)')].every(t => getComputedStyle(t).whiteSpace === 'nowrap')")
    for sel in ("#bd-h", ".bd-tab >> nth=0", "#f-city", ".bd-tile >> nth=0"):   # the heading, tabs and filters start on the same line
        assert pg.locator(sel).bounding_box()["x"] >= 300
    assert abs(pg.locator("#bd-xlsx").bounding_box()["x"] + pg.locator("#bd-xlsx").bounding_box()["width"] - 1500) <= 1
    pg.locator("[data-open]").first.click()   # details are a window over the page: the column behind stays where it is
    box = pg.locator(".bd-tw").bounding_box()
    assert abs(box["x"] - 300) <= 1 and box["width"] == 1200 and pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pg.keyboard.press("Escape")
    pg.set_viewport_size({"width": 1100, "height": 800})   # a smaller window uses its whole width
    assert pg.locator(".bd-tw").bounding_box()["width"] == 1100 - 48 and pg.errors == []


# ---------------------------------------------------------------- pages


def many_reports(n=27):
    """Street reports 1 (newest) to n, three of them in Oxford, every third one High; the first has a photo."""
    return [report(i, "street", "sidewalk_repair", ("high", "moderate", "low")[i % 3], f"Report number {i}.", f"Street {i}", "oxford" if i % 9 == 0 else "cincinnati", i,
                   lat=39.10 + i * 0.001, lon=-84.51, photo_count=1 if i == 1 else 0) for i in range(1, n + 1)]


def many_feedback():
    return [feedback(i, "problem", "new", f"Feedback number {i}.", "cincinnati", i) for i in range(1, 8)] + [feedback(8, "idea", "doing", "An idea to work on.", "cincinnati", 1)]


def test_the_report_list_comes_in_pages(browser, site, tmp_path):  # noqa: F811
    pg = open_dash(browser, site, rp=many_reports())
    pager = pg.locator(".bd-pager")
    assert len(table_rows(pg)) == 10 and "Street 1 " in table_rows(pg)[0] and "Street 10 " in table_rows(pg)[9]
    assert pg.locator("#pg-info").inner_text() == "1–10 of 27" and "Page 1 of 3" in pager.inner_text() and pg.locator("#pg-prev").is_disabled()
    assert pg.locator(".bd-tile b").all_inner_texts()[0] == "27"   # the numbers on top count every report, not the page
    pg.locator("#pg-next").click()
    assert "Street 11 " in table_rows(pg)[0] and pg.locator("#pg-info").inner_text() == "11–20 of 27" and pg.evaluate("document.activeElement.id") == "pg-next"
    pg.locator("#pg-next").click()
    assert len(table_rows(pg)) == 7 and pg.locator("#pg-next").is_disabled() and pg.evaluate("document.activeElement.id") == "pg-prev"
    with pg.expect_download() as d:   # an export holds every page
        pg.get_by_role("button", name="Export CSV").click()
    d.value.save_as(tmp_path / "all.csv")
    assert len(list(csv.DictReader(io.StringIO((tmp_path / "all.csv").read_text(encoding="utf-8-sig"))))) == 27
    pg.select_option("#f-sev", "high")   # a filter starts at the first page; nine rows need no pages
    assert len(table_rows(pg)) == 9 and pager.count() == 0
    pg.select_option("#f-sev", "")
    assert pg.locator("#pg-info").inner_text() == "1–10 of 27"
    pg.locator("#pg-next").click()
    pg.locator(".bd-table tbody tr").first.get_by_role("button", name=re.compile("Mark as resolved")).click()   # a change keeps the page
    pg.wait_for_selector(".toast")
    assert "Street 11 " in table_rows(pg)[0] and "Resolved today" in table_rows(pg)[0] and "Page 2 of 3" in pager.inner_text()
    pg.select_option("#f-per", "25")
    assert len(table_rows(pg)) == 25 and "Page 1 of 2" in pager.inner_text() and pg.evaluate("document.activeElement.id") == "f-per"
    pg.locator("#pg-next").click()
    assert len(table_rows(pg)) == 2
    pg.select_option("#f-per", "50")
    assert len(table_rows(pg)) == 27 and pg.locator("#pg-next").is_disabled() and pg.locator("#pg-prev").is_disabled() and pg.errors == []


def test_in_the_map_view_the_list_has_pages_and_the_map_keeps_every_pin(browser, site):  # noqa: F811
    pg = open_dash(browser, site, rp=many_reports())
    pg.get_by_role("button", name="Map", exact=True).click()
    pg.wait_for_selector(".bd-pin")
    assert pg.locator(".bd-pin").count() == 24 and pg.locator(".bd-list .bd-card").count() == 10 and pg.locator("#pg-info").inner_text() == "1–10 of 24"
    # the page does not scroll: the map stays where it is, the list scrolls on its own and its pages stay in view
    assert pg.evaluate("document.documentElement.scrollHeight <= innerHeight") and pg.locator(".bd-pager").is_visible()
    assert pg.evaluate("(() => { const r = document.querySelector('.bd-pager').getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; })()")
    # the full cards beside the map, and a one-line pager under them
    first = pg.locator(".bd-list .bd-card").first
    assert "Report number 1." in first.inner_text() and first.get_by_role("button", name=re.compile("Mark as resolved")).count() == 1
    # the action is a small round button in the card's corner, so no row of its own; Details ends the last line
    corner, box = first.locator(".bd-offi"), first.bounding_box()
    assert corner.get_attribute("title") == "Mark as resolved" and first.locator(".bd-cf").count() == 0 and "Mark as resolved" not in first.inner_text()
    at = corner.bounding_box()
    assert at["width"] >= 34 and at["x"] + at["width"] >= box["x"] + box["width"] - 16 and at["y"] <= box["y"] + 16 and box["height"] <= 150
    assert first.locator(".bd-m").get_by_role("button", name=re.compile("Details")).count() == 1
    assert pg.locator(".bd-pager").bounding_box()["height"] <= 60 and pg.get_by_role("button", name="Next page").is_enabled() and pg.get_by_role("button", name="Previous page").is_disabled()
    pg.evaluate("AtlasDashboard.S.map.setZoom(15, {animate: false})")
    place = pg.locator("#bd-map").bounding_box()
    pg.mouse.move(place["x"] + 200, place["y"] + 200)
    pg.mouse.wheel(0, 500)   # a plain scroll over the map moves nothing
    pg.wait_for_timeout(400)
    assert pg.evaluate("AtlasDashboard.S.map.getZoom()") == 15 and pg.locator("#bd-map").bounding_box() == place and pg.evaluate("scrollY") == 0
    pg.mouse.move(place["x"] - 200, place["y"] + 200)
    pg.mouse.wheel(0, 500)   # over the list it scrolls the list
    pg.wait_for_function("document.querySelector('#bd-splitl .bd-list').scrollTop > 0")
    assert pg.locator("#bd-map").bounding_box() == place and pg.evaluate("scrollY") == 0
    pg.locator("#pg-next").click()
    assert [n.strip() for n in pg.locator(".bd-list .bd-num").all_inner_texts()] == [str(i) for i in range(11, 21)]
    assert pg.locator(".bd-pin").count() == 24 and pg.evaluate("AtlasDashboard.S.map.getZoom()") == 15   # the map was not redrawn
    pg.evaluate("(id) => AtlasDashboard.S.marks.get(id).fire('click')", uid(26))   # a pin whose card is on the last page
    assert pg.locator(".bd-list [data-cur]").get_attribute("data-row") == uid(26) and pg.locator("#pg-info").inner_text() == "21–24 of 24"
    assert pg.evaluate("AtlasDashboard.S.map.getZoom()") == 15 and pg.errors == []


def test_each_column_of_the_board_has_its_own_pages(browser, site):  # noqa: F811
    pg = open_dash(browser, site, fb=many_feedback())
    pg.get_by_role("tab", name="App feedback").click()
    todo, doing = pg.locator(".bd-col").nth(0), pg.locator(".bd-col").nth(1)
    assert todo.locator(".bd-card").count() == 5 and "To do 7" in todo.locator(".bd-ch").inner_text().replace("\n", " ") and "1–5 of 7" in todo.locator(".bd-pager").inner_text()
    assert doing.locator(".bd-pager").count() == 0 and pg.locator("#cp-new-prev").is_disabled()
    pg.locator("#cp-new-next").click()
    assert todo.locator(".bd-card").count() == 2 and "6–7 of 7" in todo.locator(".bd-pager").inner_text() and pg.evaluate("document.activeElement.id") == "cp-new-prev"
    todo.locator(".bd-card select").first.select_option("doing")
    pg.wait_for_function("document.querySelectorAll('.bd-col')[1].querySelectorAll('.bd-card').length === 2")
    assert todo.locator(".bd-card").count() == 1 and "6–6 of 6" in todo.locator(".bd-pager").inner_text()
    todo.locator(".bd-card select").first.select_option("done")   # the last card of the page leaves: back to the page before, no pages needed
    pg.wait_for_function("document.querySelectorAll('.bd-col')[2].querySelectorAll('.bd-card').length === 1")
    assert todo.locator(".bd-card").count() == 5 and todo.locator(".bd-pager").count() == 0 and pg.errors == []


# ---------------------------------------------------------------- phone, and the automated accessibility check


def test_on_a_phone_the_rows_are_cards_and_nothing_runs_off_the_side(browser, site):  # noqa: F811
    pg = open_dash(browser, site, width=375, height=812)
    assert pg.locator(".bd-table").count() == 0 and pg.locator(".bd-list .bd-card").count() == 6
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pg.locator(".bd-card").first.get_by_role("button", name=re.compile("Details")).click()
    pg.wait_for_function(SHOWN)
    assert pg.locator(".bd-side").bounding_box()["width"] == 375 and abs(pg.locator(".bd-side").bounding_box()["height"] - pg.viewport_size["height"]) < 1
    pg.keyboard.press("Escape")
    pg.get_by_role("tab", name=re.compile("App feedback")).click()
    assert pg.locator(".bd-col:visible").count() == 1 and pg.locator(".bd-col:visible .bd-card").count() == 2
    pg.get_by_role("button", name=re.compile("Working on it")).click()
    assert pg.locator(".bd-col:visible .bd-card").count() == 1 and pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pg.get_by_role("tab", name=re.compile("Map reports")).click()
    pg.get_by_role("button", name="Map", exact=True).click()
    pg.wait_for_selector(".bd-pin")
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth") and pg.errors == []


@pytest.mark.skipif(ui_checks.find_axe() is None, reason="axe-core not installed")
@pytest.mark.parametrize("width,height,theme", [(375, 812, "light"), (1280, 900, "dark")])
def test_axe_finds_nothing_in_the_dashboard_states(browser, site, width, height, theme):  # noqa: F811
    # enough rows for pages; only the first three keep a pin, so the pins of this made-up set do not sit on top of each other
    rp = [r if i < 3 else dict(r, kind="place", lat=None, lon=None, link_id=f"place-{i}") for i, r in enumerate(many_reports())]
    pg = open_dash(browser, site, width=width, height=height, theme=theme, rp=rp, fb=many_feedback())
    pg.add_script_tag(path=str(ui_checks.find_axe()))
    run = "async () => (await axe.run(document.querySelector('#dash'), {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}})).violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', '))"
    found = {"list": pg.evaluate(run)}
    pg.select_option("#f-dates", "custom")
    pg.fill("#f-from", "2031-01-01")
    pg.locator("#f-from").dispatch_event("change")
    found["date error"] = pg.evaluate(run)
    pg.select_option("#f-dates", "all")
    pg.locator("[data-open]").first.click()
    pg.wait_for_selector(".bd-photos img")
    pg.wait_for_function(SHOWN)
    found["details"] = pg.evaluate(run)
    pg.keyboard.press("Escape")
    pg.get_by_role("button", name="Map", exact=True).click()
    pg.wait_for_selector(".bd-pin")
    found["map"] = pg.evaluate(run)
    pg.get_by_role("tab", name=re.compile("App feedback")).click()
    found["board"] = pg.evaluate(run)
    pg.locator("[data-open]").first.click()
    pg.wait_for_function(SHOWN)
    found["feedback details"] = pg.evaluate(run)
    assert {k: v for k, v in found.items() if v} == {}
