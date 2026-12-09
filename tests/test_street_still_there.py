# ruff: noqa: E501, F811
"""'Is this still a problem?' on street reports (D-144), in a real browser against a mocked Supabase API.

The problem card asks it, and a small card over the map asks it when the visitor is at the spot. Yes keeps the report and
shows when it was last seen. No takes it off the map and out of the routes at once, with Undo. The answer carries the
report's code and the browser's random id, never a position. Nothing is asked before the database script is run again."""

import json
import re

import pytest

from atlas import ui_checks
from atlas.core import ROOT

from .test_street_map import NOTE, THREE, _detour_case, _open_route, _rows, open_map, zoom_to
from .test_street_report import GRAPH, browser, site  # noqa: F401  (fixtures: a page with the walking network)

SQL = (ROOT / "supabase" / "street_reports.sql").read_text()
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
BLOCKED = THREE[1]  # AAAA0002, sidewalk blocked, West High Street at Main Street


def rows(specs=THREE, confirmed=None):
    """The list as the database gives it once the script is run again: every row has confirmed_at (null until a Yes)."""
    out = json.loads(_rows(specs))
    for r in out:
        r["confirmed_at"] = (confirmed or {}).get(r["ref"])
    return json.dumps(out)


def open_card(pg, ref="AAAA0002"):
    pg.press(".strlink", "Enter")
    pg.click(f"[data-street={ref}]")
    pg.wait_for_selector("#h-street")


def stand_at(pg, spec=BLOCKED, accuracy=8):
    pg.context.grant_permissions(["geolocation"])
    pg.context.set_geolocation({"latitude": spec[3], "longitude": spec[4], "accuracy": accuracy})


# ---- the database script
def _fn(name):
    return re.search(rf"create or replace function public\.{name}\(.*?\nend \$\$;", SQL, re.S).group(0)


def test_an_answer_is_a_code_and_a_browser_id_never_a_position():
    f = _fn("answer_street_report")
    assert re.search(r"answer_street_report\((.*?)\)\nreturns text", f, re.S).group(1) == "p_ref text, p_region text, p_device_id uuid, p_answer text"
    assert "security definer set search_path = public" in f
    assert "grant execute on function public.answer_street_report to anon, authenticated" in SQL
    # the table of answers is closed to browsers, like the reports
    assert "alter table public.street_report_answers enable row level security" in SQL
    assert "revoke all on public.street_report_answers from anon, authenticated" in SQL
    cols = re.search(r"create table if not exists public\.street_report_answers \((.*?)\n\);", SQL, re.S).group(1)
    assert "primary key (report_id, device_id)" in cols  # one answer per browser per report
    for private in ("lat", "lon", "user_agent", "page_url"):
        assert private not in cols


def test_gone_closes_the_report_and_keeps_the_row():
    f = _fn("answer_street_report")
    assert "v_need constant int := 1;" in f  # one "No" is enough (owner, 2026-12-08)
    assert "status = 'fixed', closed_at = now(), closed_with = r.id" in f
    assert "delete from street_reports" not in f  # the report and its photos stay for the team; only the answer row is deleted on Undo
    assert "interval '30 minutes'" in f and "expires_at = greatest(expires_at, now() + interval '60 days')" in f
    # limits, like the report form
    assert "interval '1 day') >= 40" in f and "pg_advisory_xact_lock(7003)" in f


# ---- the card
def test_the_card_asks_and_yes_keeps_the_report(browser, site):
    pg = open_map(browser, site, rows=rows())
    pg.api.answers["answer_street_report"] = '"open"'
    open_card(pg)
    ask = pg.get_by_role("group", name="Is this still a problem?")
    yes, no = ask.get_by_role("button", name="Yes", exact=True), ask.get_by_role("button", name="No", exact=True)
    assert min(yes.bounding_box()["height"], no.bounding_box()["height"]) >= 44
    yes.click()
    pg.wait_for_selector(".strcard .strask.done")
    sent = pg.api.of("answer_street_report")
    assert len(sent) == 1 and set(sent[0]) == {"p_ref", "p_region", "p_device_id", "p_answer"}  # no position, no page address
    assert (sent[0]["p_ref"], sent[0]["p_region"], sent[0]["p_answer"]) == ("AAAA0002", "oxford", "still_there") and UUID.match(sent[0]["p_device_id"])
    assert pg.inner_text(".strcard .strask.done") == "Thank you. You said it is still there."
    assert pg.evaluate("document.activeElement.classList.contains('done')")  # focus stays where the buttons were
    assert pg.inner_text(".strcard [data-str-when]") == "Reported 2 days ago · still there today"
    assert pg.locator("html[data-street-reports='3']").count() == 1
    # the same report is not asked about again today, on the card or after a reload of the list
    pg.keyboard.press("Escape")
    pg.click("[data-street=AAAA0002]")
    pg.wait_for_selector("#h-street")
    assert pg.locator(".strcard [data-str-ans]").count() == 0 and pg.locator(".strcard .strask.done").count() == 1
    assert not pg.errors


def test_a_yes_from_someone_else_shows_on_the_card(browser, site):
    import datetime as dt

    seen = (dt.datetime.now(dt.UTC) - dt.timedelta(days=1, hours=2)).isoformat()
    pg = open_map(browser, site, rows=rows(confirmed={"AAAA0002": seen}))
    open_card(pg)
    assert pg.inner_text(".strcard [data-str-when]") == "Reported 2 days ago · still there yesterday"
    assert pg.locator(".strcard [data-str-ans]").count() == 2  # this visitor is still asked
    assert not pg.errors


def test_no_takes_the_report_off_the_map_and_undo_puts_it_back(browser, site):
    pg = open_map(browser, site, rows=rows())
    pg.api.answers["answer_street_report"] = '"closed"'
    open_card(pg)
    pg.api.answers["street_reports_open"] = rows(THREE[:1] + THREE[2:])  # what the database lists from now on
    pg.locator(".strcard").get_by_role("button", name="No", exact=True).click()
    pg.wait_for_selector("html[data-street-reports='2']")
    pg.wait_for_selector("#strrows")  # the card closed: back on the list, without the report
    assert [r.get_attribute("data-street") for r in pg.locator("#strrows [data-street]").all()] == ["AAAA0001", "AAAA0003"]
    assert pg.api.of("answer_street_report")[0]["p_answer"] == "gone"
    assert len(pg.api.of("street_reports_open")) == 1  # taken off at once, without asking the database for the list again
    toast = pg.locator(".toast")
    assert "Removed from the map. Thank you." in toast.inner_text()
    zoom_to(pg)
    assert pg.locator(".strsign").count() == 2 and pg.locator(".strsign.blocked").count() == 0
    # Undo: the answer is taken back and the report returns
    pg.api.answers.update(answer_street_report='"open"', street_reports_open=rows())
    toast.get_by_role("button", name="Undo").click()
    pg.wait_for_selector("html[data-street-reports='3']")
    assert [c["p_answer"] for c in pg.api.of("answer_street_report")] == ["gone", "undo"]
    pg.wait_for_function("document.querySelector('.toast') && document.querySelector('.toast').innerText.includes('Back on the map.')")
    # and it can be asked about again
    pg.click("[data-street=AAAA0002]")
    pg.wait_for_selector("#h-street")
    assert pg.locator(".strcard [data-str-ans]").count() == 2
    assert not pg.errors


def test_an_answer_that_is_not_saved_says_so_and_changes_nothing(browser, site):
    pg = open_map(browser, site, rows=rows(), fail={"answer_street_report": [(500, "boom"), (400, "Too many answers from this device today; please try again tomorrow.")]})
    open_card(pg)
    no = pg.locator(".strcard").get_by_role("button", name="No", exact=True)
    no.click()
    pg.wait_for_function("document.querySelector('.strcard .strask [role=status]').textContent.startsWith('Your answer was not saved.')")
    assert no.get_attribute("aria-disabled") is None and pg.locator("html[data-street-reports='3']").count() == 1
    no.click()
    pg.wait_for_function("document.querySelector('.strcard .strask [role=status]').textContent.startsWith('Too many answers from this device today.')")
    assert pg.locator("#h-street").count() == 1 and pg.locator(".toast").count() == 0
    assert not pg.errors


def test_nothing_is_asked_before_the_database_script_is_run_again(browser, site):
    # the list without confirmed_at is the published script: the card is as it was
    pg = open_map(browser, site)
    open_card(pg)
    assert pg.locator(".strask").count() == 0
    stand_at(pg)
    pg.click("#locate")
    pg.wait_for_timeout(500)
    assert pg.locator(".strpop").count() == 0 and not pg.api.of("answer_street_report")
    # the list has the column but the function is missing: the question goes away and is not shown again
    pg2 = open_map(browser, site, rows=rows(), fail={"answer_street_report": [(404, "Could not find the function")]})
    open_card(pg2)
    pg2.locator(".strcard").get_by_role("button", name="Yes", exact=True).click()
    pg2.wait_for_selector(".strcard .strask", state="detached")
    assert pg2.evaluate("document.activeElement.id") == "h-street"  # the buttons went away: the keyboard stays on the card
    pg2.keyboard.press("Escape")
    pg2.click("[data-street=AAAA0001]")
    pg2.wait_for_selector("#h-street")
    assert pg2.locator(".strask").count() == 0 and pg2.locator("html[data-street-reports='3']").count() == 1
    assert not pg.errors and not pg2.errors


# ---- the question over the map, at the spot
def test_at_the_spot_a_slim_bar_over_the_search_field_asks_without_taking_the_focus(browser, site):
    pg = open_map(browser, site, rows=rows())
    pg.api.answers["answer_street_report"] = '"open"'
    stand_at(pg)
    pg.click("#locate")
    pg.wait_for_selector(".strpop")
    pop = pg.get_by_role("region", name="Sidewalk blocked")
    assert pop.get_by_role("group", name="Is this still a problem?").get_by_role("button").count() == 2
    assert pg.evaluate("document.activeElement.id") == "locate"  # it does not take the focus
    assert "Is this still a problem?" in pg.inner_text("#live")  # and it is announced
    box, sheet, search = (pg.locator(q).bounding_box() for q in (".strpop", "#panel", ".topstack .search"))
    assert box["height"] <= 96  # slim: one row, two when the name is long
    assert abs(box["y"] - search["y"]) <= 1 and abs(box["x"] - search["x"]) <= 1  # phone: it lies over the search field
    assert box["height"] >= search["height"] - 1 and abs(box["width"] - search["width"]) <= 1  # and hides all of it
    assert box["y"] + box["height"] <= sheet["y"] + 1  # never under the sheet
    for q in (".topstack .rowbtns", ".zoom", ".legend-btn"):  # nothing else is covered: what is under it moves down
        assert pg.locator(q).first.bounding_box()["y"] >= box["y"] + box["height"] - 1, q
    pg.focus("#q")  # someone uses the search: the bar steps aside, under the search and the buttons
    top = pg.locator(".topstack").bounding_box()
    assert pg.locator(".strpop").bounding_box()["y"] >= top["y"] + top["height"]
    assert pg.locator(".zoom").bounding_box()["y"] >= pg.locator(".strpop").bounding_box()["y"] + pg.locator(".strpop").bounding_box()["height"]
    pg.focus("#locate")
    assert abs(pg.locator(".strpop").bounding_box()["y"] - search["y"]) <= 1  # and comes back
    assert all(b.bounding_box()["height"] >= 44 for b in pop.get_by_role("button").all())
    pop.get_by_role("button", name="Yes", exact=True).click()
    pg.wait_for_selector(".strpop .strask.done")
    assert pg.api.of("answer_street_report")[0]["p_answer"] == "still_there"
    pg.wait_for_selector(".strpop", state="detached", timeout=5000)  # it leaves by itself after the thank-you
    assert not pg.evaluate("document.body.classList.contains('strasking') || document.body.classList.contains('strcover')")  # the buttons are back
    assert not pg.errors


def test_not_now_closes_the_card_and_it_is_not_asked_again_today(browser, site):
    pg = open_map(browser, site, rows=rows())
    stand_at(pg)
    pg.click("#locate")
    pg.wait_for_selector(".strpop")
    pg.get_by_role("button", name="Not now").click()
    pg.wait_for_selector(".strpop", state="detached")
    pg.evaluate("AtlasStreetAsk.rested()")  # as if a minute had passed
    pg.click("#locate")
    pg.wait_for_timeout(500)
    assert pg.locator(".strpop").count() == 0 and not pg.api.of("answer_street_report")
    # the card of the report still asks: the question is never only in the pop-up
    open_card(pg)
    assert pg.locator(".strcard [data-str-ans]").count() == 2
    assert not pg.errors


@pytest.mark.parametrize("where,accuracy", [((39.5200, -84.7300), 8), ((BLOCKED[3], BLOCKED[4]), 120)])
def test_far_away_or_with_a_rough_position_nothing_is_asked(browser, site, where, accuracy):
    pg = open_map(browser, site, rows=rows())
    pg.context.grant_permissions(["geolocation"])
    pg.context.set_geolocation({"latitude": where[0], "longitude": where[1], "accuracy": accuracy})
    pg.click("#locate")
    pg.wait_for_function("document.querySelector('#live').textContent.includes('Your location is on the map')")
    pg.wait_for_timeout(300)
    assert pg.locator(".strpop").count() == 0
    assert not pg.errors


# ---- routes
@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_no_at_the_spot_gives_the_route_the_shorter_way_back(browser, site):
    pg = open_map(browser, site, rows="[]", width=1280, height=800)
    case = _detour_case(pg)
    spot = ("CCCC0001", "sidewalk_obstructions", "blocked", case["spot"][0], case["spot"][1], "Test Street at Corner Street", 3, NOTE, 0)
    pg.api.answers.update(street_reports_open=rows([spot]), answer_street_report='"closed"')
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")
    pg.wait_for_selector("html[data-street-reports='1']")
    _open_route(pg, case)
    assert "Goes around sidewalk blocked on Test Street" in pg.inner_text(".strroute")
    around = [s.inner_text() for s in pg.locator(".routelist li").all()]
    stand_at(pg, spot)
    pg.click("#locate")
    pg.wait_for_selector(".strpop")
    pg.locator(".strpop").get_by_role("button", name="No", exact=True).click()
    pg.wait_for_selector(".strroute", state="detached", timeout=15000)  # nothing to go around any more
    assert [s.inner_text() for s in pg.locator(".routelist li").all()] != around
    assert pg.evaluate("AtlasMap.S.view") == "route" and pg.locator(".strpop").count() == 0
    assert "Removed from the map. Thank you." in pg.inner_text(".toast")
    assert not pg.errors


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_while_following_a_report_that_is_gone_updates_the_route(browser, site):
    pg = open_map(browser, site, rows="[]", geo=(39.5075, -84.734))
    case = _detour_case(pg)
    spot = ("CCCC0001", "sidewalk_obstructions", "blocked", case["spot"][0], case["spot"][1], "Test Street", 3, NOTE, 0)
    far = ("CCCC0009", "sidewalk_obstructions", "blocked", 39.4900, -84.7600, "Far Street", 0, "", 0)
    pg.api.answers["street_reports_open"] = rows([spot, far])
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")
    pg.wait_for_selector("html[data-street-reports='2']")
    _open_route(pg, case)
    pg.click("[data-nav=start]")
    pg.wait_for_selector(".stepcard", timeout=15000)
    # a report nowhere near the route goes: nothing changes
    pg.api.answers["street_reports_open"] = rows([spot])
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")
    pg.wait_for_selector("html[data-street-reports='1']")
    pg.wait_for_timeout(400)
    assert "Route updated" not in pg.inner_text("#navtop")
    # the one the route goes around is answered "gone" by someone else: the next list no longer has it
    pg.api.answers["street_reports_open"] = "[]"
    pg.evaluate("atlas.emit('atlas:street-report-sent', {region: 'oxford'})")
    pg.wait_for_function("document.querySelector('#navtop').innerText.includes('Route updated: a reported problem is gone.')", timeout=15000)
    assert pg.locator(".stepcard").count() == 1 and pg.evaluate("AtlasMap.S.view") == "route"
    assert not pg.errors


# ---- the sample reports (?reportsdemo=1): the question works and nothing is sent
def test_the_demo_answers_on_this_device_only(browser, site):
    ctx = browser.new_context(viewport={"width": 375, "height": 812})
    ctx.add_init_script("try{localStorage.setItem('atlas-region','oxford')}catch(e){}")
    pg = ctx.new_page()
    calls = []
    pg.route("**/rest/v1/rpc/*", lambda r: (calls.append(r.request.url), r.fulfill(status=200, content_type="application/json", body="[]")))
    pg.goto(site + "/oxford.html?reportsdemo=1")
    pg.wait_for_selector("html[data-street-reports='5']")
    pg.press(".strlink", "Enter")
    pg.locator("#strrows [data-street]").first.click()
    pg.wait_for_selector("#h-street")
    pg.locator(".strcard").get_by_role("button", name="No", exact=True).click()
    pg.wait_for_selector("html[data-street-reports='4']")
    pg.locator(".toast").get_by_role("button", name="Undo").click()
    pg.wait_for_selector("html[data-street-reports='5']")
    assert not [u for u in calls if "street" in u]
    ctx.close()


# ---- accessibility
@pytest.mark.skipif(ui_checks.find_axe() is None, reason="axe-core not installed")
@pytest.mark.parametrize("width,height,theme", [(375, 812, "light"), (1280, 720, "dark")])
def test_axe_finds_nothing_in_the_question(browser, site, width, height, theme):
    pg = open_map(browser, site, rows=rows(), width=width, height=height, theme=theme)
    pg.api.answers["answer_street_report"] = '"open"'
    pg.add_script_tag(path=str(ui_checks.find_axe()))
    run = "async (sel) => (await axe.run(document.querySelector(sel), {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}})).violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).slice(0, 3).join(' | '))"
    found = {}
    stand_at(pg)
    pg.click("#locate")
    pg.wait_for_selector(".strpop")
    found["popup"] = pg.evaluate(run, ".strpop")
    pg.get_by_role("button", name="Not now").click()
    open_card(pg, "AAAA0001")
    found["card"] = pg.evaluate(run, "#panel-body")
    pg.locator(".strcard").get_by_role("button", name="Yes", exact=True).click()
    pg.wait_for_selector(".strcard .strask.done")
    found["answered"] = pg.evaluate(run, "#panel-body")
    assert {k: v for k, v in found.items() if v} == {}


def test_no_sideways_scroll_with_the_question_on_a_narrow_phone(browser, site):
    spec = ("DDDD0001", "accessible_parking_sign", "hard", 39.510722, -84.742414, "North Main Street at West High Street and a very long corner name", 1, "", 0)
    pg = open_map(browser, site, rows=rows([spec]), width=320, height=640)
    pg.evaluate("([a, b]) => AtlasStreetAsk.near([a, b], 8)", [spec[3], spec[4]])  # the position, as a route being followed gives it
    pg.wait_for_selector(".strpop")
    box = pg.locator(".strpop").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 320
    assert all(b.bounding_box()["height"] >= 44 for b in pg.locator(".strpop").get_by_role("button").all())
    assert not pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
    assert not pg.errors
