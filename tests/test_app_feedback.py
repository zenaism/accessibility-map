# ruff: noqa: E501, F811
"""App feedback in a real browser, against a mocked Supabase API: who sees the Feedback button (a partner link whose
code is switched on), the one-screen form, what is sent, the list of what this device sent with its status words, the
demo address that sends nothing, the database script, and the two map changes that came with it (the start hint goes
away by itself; the chip is called Report and is not shown on a computer)."""

import json
import re
from pathlib import Path

import pytest

from atlas import ui_checks

pytest.importorskip("playwright")

from .test_report_form import browser, cdn, open_map, photo_bytes, site  # noqa: E402, F401

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / "supabase" / "app_feedback.sql").read_text()
JS = (ROOT / "src" / "atlas" / "web" / "report" / "feedback.js").read_text()
TEXT = "The map goes blank when I turn my tablet sideways."


def forget_ping(pg):
    """The first load already asked about the open code and keeps the answer for 10 minutes: start clean."""
    pg.evaluate("localStorage.removeItem('atlas-fb-ok')")
    pg.api.calls[:] = [c for c in pg.api.calls if c[0] != "feedback_ping"]


def with_partner(browser, cdn, site, on="true", code="cin-test", **kw):
    """The map after a partner link was opened; `on` is what feedback_ping answers."""
    pg = open_map(browser, cdn, site, **kw)
    pg.api.answers["feedback_ping"] = on
    forget_ping(pg)

    def submit(route):   # like the database: the answer is the short code of the id that was sent
        if pg.api.fail.get("submit_app_feedback"):
            return pg.api.handle(route)
        body = json.loads(route.request.post_data or "{}")
        pg.api.calls.append(("submit_app_feedback", body))
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body["p_id"][:8].upper()))

    pg.route("**/rest/v1/rpc/submit_app_feedback", submit)
    pg.goto(f"{site}/oxford.html?partner={code}")
    pg.wait_for_selector("html[data-map-ready]")
    return pg


def open_fb(pg):
    pg.wait_for_selector("#fb-open")
    pg.locator("#fb-open").click()
    pg.wait_for_selector(".rp.fbk #fb-send")
    return pg


# ---------------------------------------------------------------- the database script


def test_the_script_parses_as_postgres():
    import pglast

    assert len(pglast.parse_sql(SQL)) >= 25


def test_the_script_locks_the_tables_and_opens_only_the_functions():
    for t in ("partner_links", "app_feedback"):
        assert f"alter table public.{t} enable row level security" in SQL
        assert f"revoke all on public.{t} from anon, authenticated" in SQL
    granted = set(re.findall(r"grant execute on function public\.(\w+) to anon, authenticated", SQL))
    assert granted == {"feedback_ping", "submit_app_feedback", "app_feedback_status", "delete_app_feedback"}
    assert "revoke all on function public.purge_old_app_feedback from public, anon, authenticated" in SQL
    assert "revoke all on public.app_feedback_review from anon, authenticated" in SQL
    assert "grant select" not in SQL.lower() and "sb_secret" not in SQL and "service_role" not in SQL


def test_the_page_and_the_script_agree_on_names_and_values():
    for fn in re.findall(r"rpc\('(\w+)'", JS):
        assert f"function public.{fn}(" in SQL, fn
    sig = SQL.split("function public.submit_app_feedback(", 1)[1].split(") returns", 1)[0]
    sent = set(re.findall(r"\b(p_\w+):", JS.split("const body = {", 1)[1].split("};", 1)[0]))
    assert sent and sent <= set(re.findall(r"\b(p_\w+) ", sig)), sent
    assert set(re.findall(r"^\s*(\w+): \['", JS.split("const STATUS = {", 1)[1].split("};", 1)[0].replace(", ", "\n"), re.M)) == set(
        re.findall(r"'(\w+)'", SQL.split("check (status in (", 1)[1].split("))", 1)[0])
    )
    assert "const LIMIT = 500, MIN = 5" in JS and "char_length(body) between 5 and 500" in SQL
    # the open code the page sends for a visitor without a partner link is a row the script makes (D-157)
    assert "const OPEN = 'everyone'" in JS and "values ('everyone', 'Everyone'," in SQL


# ---------------------------------------------------------------- who sees the button


def by_code(pg, on):
    """feedback_ping answers per code, like the database: true for the codes in `on`."""

    def ping(route):
        body = json.loads(route.request.post_data or "{}")
        pg.api.calls.append(("feedback_ping", body))
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body.get("p_partner") in on))

    pg.route("**/rest/v1/rpc/feedback_ping", ping)


def test_every_visitor_sees_the_button_while_the_open_code_is_on(browser, cdn, site):
    # D-157: no partner link is needed; the open code is a row of partner_links that the team can switch off
    pg = with_partner(browser, cdn, site, code="NOT A CODE!")
    pg.wait_for_selector("#fb-open")
    assert pg.evaluate("localStorage.getItem('atlas-partner')") is None
    assert pg.api.of("feedback_ping") == [{"p_partner": "everyone"}]
    open_fb(pg)
    pg.fill("#fb-text", TEXT)
    pg.locator("#fb-send").click()
    pg.wait_for_selector(".rp.fbk .done")
    assert pg.api.of("submit_app_feedback")[0]["p_partner"] == "everyone" and pg.errors == []


def test_no_button_while_open_feedback_is_switched_off(browser, cdn, site):
    pg = open_map(browser, cdn, site)   # the mock answers feedback_ping with nothing, as a switched-off code does
    pg.wait_for_timeout(300)
    assert pg.locator("#fb-open").count() == 0 and pg.api.of("feedback_ping") == [{"p_partner": "everyone"}]
    assert pg.errors == []


def test_a_switched_off_partner_link_sends_as_everyone(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    by_code(pg, {"everyone"})
    forget_ping(pg)
    pg.goto(f"{site}/oxford.html?partner=cin-test")
    pg.wait_for_selector("#fb-open")
    assert pg.api.of("feedback_ping") == [{"p_partner": "cin-test"}, {"p_partner": "everyone"}]
    assert pg.evaluate("AtlasFeedback.partner()") == "everyone"


def test_a_partner_link_shows_the_button_and_the_code_leaves_the_address(browser, cdn, site):
    pg = with_partner(browser, cdn, site)
    pg.wait_for_selector("#fb-open")
    assert pg.locator("#fb-open").inner_text().strip() == "Feedback"
    assert "partner" not in pg.url and pg.evaluate("localStorage.getItem('atlas-partner')") == "cin-test"
    assert pg.api.of("feedback_ping") == [{"p_partner": "cin-test"}]
    # the next visit, without the link, still has the button and does not ask the database again for 10 minutes
    pg.goto(f"{site}/oxford.html")
    pg.wait_for_selector("#fb-open")
    assert len(pg.api.of("feedback_ping")) == 1 and pg.errors == []


@pytest.mark.parametrize("code", ["cin-test", "NOT A CODE!"])
def test_no_button_when_every_code_is_switched_off(browser, cdn, site, code):
    pg = with_partner(browser, cdn, site, on="false", code=code)
    pg.wait_for_timeout(400)
    assert pg.locator("#fb-open").count() == 0


def test_no_button_before_the_script_has_been_run(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    pg.api.fail["feedback_ping"] = [(404, "Could not find the function")]
    pg.goto(f"{site}/oxford.html?partner=cin-test")
    pg.wait_for_selector("html[data-map-ready]")
    pg.wait_for_timeout(400)
    assert pg.locator("#fb-open").count() == 0


def test_the_button_sits_in_the_lower_right_corner_just_above_the_list_on_a_phone(browser, cdn, site):
    pg = with_partner(browser, cdn, site)
    pg.wait_for_selector("#fb-open")
    b, panel, zoom = (pg.locator(s).bounding_box() for s in ("#fb-open", "#panel", ".zoom"))
    assert b["x"] + b["width"] > 375 - 16 and 0 < panel["y"] - (b["y"] + b["height"]) <= 12
    assert b["y"] > zoom["y"] + zoom["height"] and b["height"] >= 38
    # the list pulled all the way up leaves no room: the button steps aside instead of covering the map buttons
    pg.evaluate("document.getElementById('panel').style.minHeight = '82%'; document.getElementById('panel').classList.add('tall')")
    pg.wait_for_timeout(200)
    assert not pg.locator("#fb-open").is_visible()


def test_on_a_computer_the_button_is_in_the_corner_of_the_map_and_the_chip_is_gone(browser, cdn, site):
    pg = with_partner(browser, cdn, site, width=1280, height=720)
    pg.wait_for_selector("#fb-open")
    b, m = pg.locator("#fb-open").bounding_box(), pg.locator(".mapwrap").bounding_box()
    assert m["x"] + m["width"] - (b["x"] + b["width"]) <= 16 and m["y"] + m["height"] - (b["y"] + b["height"]) <= 40
    assert not pg.locator("#street-report").is_visible()
    assert pg.get_by_role("link", name="Report a problem").first.is_visible()


# ---------------------------------------------------------------- the form


def test_one_tap_opens_the_form_and_only_the_text_is_needed(browser, cdn, site):
    pg = open_fb(with_partner(browser, cdn, site))
    assert pg.get_by_role("heading", name="Feedback", exact=True).is_visible()
    assert pg.evaluate("document.activeElement.id") == "fb-title"
    assert pg.locator(".tabbar .tab[aria-current=page]").get_attribute("data-tab") == "map"
    pg.locator("#fb-send").click()
    assert "Fix 1 thing to send" in pg.locator("#fb-errsum").inner_text()
    assert pg.evaluate("document.activeElement.id") == "fb-errsum" and pg.locator("#fb-text").get_attribute("aria-invalid") == "true"
    assert not pg.api.of("submit_app_feedback")
    pg.locator("#fb-errsum a").click()
    assert pg.evaluate("document.activeElement.id") == "fb-text"
    pg.fill("#fb-text", TEXT)   # typing enough clears the messages without a redraw
    assert pg.locator("#fb-errsum").count() == 0 and pg.locator("#fb-text").get_attribute("aria-invalid") is None
    assert pg.locator("#fb-count").inner_text() == f"{len(TEXT)} of 500"
    pg.locator("#fb-send").click()
    pg.wait_for_selector(".rp.fbk .done")
    (body,) = pg.api.of("submit_app_feedback")
    assert body["p_body"] == TEXT and body["p_kind"] is None and body["p_photo_b64"] is None
    assert body["p_partner"] == "cin-test" and body["p_region"] == "oxford" and body["p_website"] == ""
    assert body["p_page_url"].endswith("/oxford.html") and "partner" not in body["p_page_url"]
    assert re.fullmatch(r"[0-9a-f-]{36}", body["p_id"]) and re.fullmatch(r"[0-9a-f-]{36}", body["p_device_id"])
    assert body["p_id"][:8].upper() in pg.locator(".done").inner_text()
    pg.get_by_role("button", name="Done").click()
    assert pg.locator(".rp").count() == 0 and pg.evaluate("document.activeElement.id") == "fb-open"
    assert pg.errors == []


def test_kind_and_photo_go_along_and_the_photo_loses_its_location_data(browser, cdn, site):
    pg = open_fb(with_partner(browser, cdn, site))
    pg.get_by_role("button", name="An idea").click()
    assert pg.get_by_role("button", name="An idea").get_attribute("aria-pressed") == "true"
    pg.fill("#fb-text", "Let me save a route for later.")
    with pg.expect_file_chooser() as fc:
        pg.get_by_role("button", name="Choose photo").click()
    fc.value.set_files({"name": "shot.jpg", "mimeType": "image/jpeg", "buffer": photo_bytes()})
    pg.wait_for_selector(".photo-prev")
    assert "Photo ready" in pg.locator(".photo-prev").inner_text()
    pg.locator("#fb-send").click()
    pg.wait_for_selector(".rp.fbk .done")
    (body,) = pg.api.of("submit_app_feedback")
    import base64

    raw = base64.b64decode(body["p_photo_b64"])
    assert body["p_kind"] == "idea" and raw[:3] == b"\xff\xd8\xff" and len(raw) <= 200_000
    assert b"SecretCameraMaker" not in raw and b"Exif" not in raw
    assert "An idea · 1 photo" in pg.locator(".done").inner_text()


def test_closing_keeps_the_words_and_a_failed_send_says_why(browser, cdn, site):
    pg = open_fb(with_partner(browser, cdn, site))
    pg.get_by_role("button", name="A problem").click()
    pg.fill("#fb-text", TEXT)
    pg.keyboard.press("Escape")
    assert pg.locator(".rp").count() == 0
    open_fb(pg)
    assert pg.locator("#fb-text").input_value() == TEXT
    assert pg.get_by_role("button", name="A problem").get_attribute("aria-pressed") == "true"
    for msg, words in [
        ("Too many from this device today; please try again tomorrow.", "You sent 10 today"),
        ("The feedback form is very busy right now; please try again in an hour.", "very busy"),
        ("This feedback link is switched off.", "switched off"),
        ("boom", "Not sent. Your words are saved"),
    ]:
        pg.api.fail["submit_app_feedback"] = [(400, msg)]
        pg.locator("#fb-send").click()
        pg.wait_for_selector(".rp.fbk .banner")
        assert words in pg.locator(".rp.fbk .banner").inner_text(), msg
        assert pg.locator("#fb-text").input_value() == TEXT
    pg.locator("#fb-send").click()   # the same id goes again, so the database stores it once
    pg.wait_for_selector(".rp.fbk .done")
    assert len({b["p_id"] for b in pg.api.of("submit_app_feedback")}) == 1
    assert pg.evaluate("localStorage.getItem('atlas-fb-draft')") == ""


def test_my_feedback_lists_what_was_sent_with_plain_status_words_and_deletes(browser, cdn, site):
    pg = open_fb(with_partner(browser, cdn, site))
    sent = []
    for kind, text in [("A problem", TEXT), ("An idea", "Read the route steps aloud slower."), ("A problem", "Send button hidden behind the keyboard."), ("An idea", "Show the weather on the map.")]:
        pg.get_by_role("button", name=kind).click()
        pg.fill("#fb-text", text)
        pg.locator("#fb-send").click()
        pg.wait_for_selector(".rp.fbk .done")
        sent.append(pg.api.of("submit_app_feedback")[-1]["p_id"])
        pg.get_by_role("button", name="See my feedback").click()
        pg.get_by_role("button", name="Send feedback").click()
    pg.api.answers["app_feedback_status"] = json.dumps(
        [
            {"id": sent[0], "status": "doing", "team_reply": None},
            {"id": sent[1], "status": "new", "team_reply": None},
            {"id": sent[2], "status": "done", "team_reply": "The form now scrolls above the keyboard."},
            {"id": sent[3], "status": "done", "team_reply": None},
        ]
    )
    pg.get_by_role("button", name="My feedback on this device").click()
    pg.wait_for_selector(".fb-st.done")
    rows = [r.replace("\n", " ") for r in pg.locator("li.mine").all_inner_texts()]   # newest first
    assert "An idea" in rows[0] and "Fixed" in rows[0]
    assert "A problem" in rows[1] and "Fixed" in rows[1] and "The form now scrolls above the keyboard." in rows[1]
    assert "Sent" in rows[2] and "Working on it" in rows[3] and TEXT in rows[3]
    assert not any(w in r for r in rows for w in ("On our list", "Not now", "Added"))
    assert all(re.search(r"Sent \d+ [A-Z][a-z]{2} · Code [0-9A-F]{8}", r) for r in rows)
    (asked,) = pg.api.of("app_feedback_status")[-1:]
    assert set(asked["p_ids"]) == set(sent) and re.fullmatch(r"[0-9a-f-]{36}", asked["p_device_id"])
    pg.api.answers["delete_app_feedback"] = "true"
    pg.locator("li.mine button[data-del]").first.click()
    pg.get_by_role("button", name="Delete feedback", exact=True).click()
    pg.wait_for_function("document.querySelectorAll('li.mine').length === 3")
    assert pg.api.of("delete_app_feedback")[-1]["p_id"] == sent[3]
    assert pg.errors == []


def test_an_empty_list_and_a_team_reply_read_plainly(browser, cdn, site):
    pg = open_fb(with_partner(browser, cdn, site))
    pg.get_by_role("button", name="My feedback on this device").click()
    assert "Nothing here yet" in pg.locator(".rp.fbk").inner_text()
    assert pg.get_by_role("heading", name="My feedback").is_visible()
    pg.evaluate(
        "localStorage.setItem('atlas-fb-mine', JSON.stringify([{id:'a3',ref:'51KQ8RZA',kind:'idea',text:'Show the weather.',st:'doing',reply:'We are trying it on the Cincinnati page.',demo:true,ts:Date.now()}]))"
    )
    pg.get_by_role("button", name="Back to the form").click()
    pg.get_by_role("button", name="My feedback on this device").click()
    row = pg.locator("li.mine").inner_text()
    assert "Working on it" in row and "We are trying it on the Cincinnati page." in row


def test_the_demo_address_shows_the_button_and_sends_nothing(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    forget_ping(pg)   # the ordinary first load asked about the open code; the demo page itself must ask nothing
    pg.goto(f"{site}/oxford.html?feedbackdemo=1")
    pg.wait_for_selector("html[data-map-ready]")
    open_fb(pg)
    pg.fill("#fb-text", TEXT)
    pg.locator("#fb-send").click()
    pg.wait_for_selector(".rp.fbk .done")
    pg.get_by_role("button", name="See my feedback").click()
    assert "Sent" in pg.locator("li.mine").inner_text()
    assert not [n for n, _ in pg.api.calls if n in ("feedback_ping", "submit_app_feedback", "app_feedback_status")]


def test_what_we_keep_opens_and_names_what_is_stored(browser, cdn, site):
    pg = open_fb(with_partner(browser, cdn, site))
    pg.get_by_role("button", name="What we keep").click()
    sheet = pg.locator(".sheet.modal")
    sheet.wait_for()
    text = sheet.inner_text()
    assert "the partner link, if you came through one" in text and "No name or account" in text and "24 months" in text


@pytest.mark.skipif(ui_checks.find_axe() is None, reason="axe-core not installed")
@pytest.mark.parametrize("width,height,theme", [(375, 812, "light"), (1280, 720, "dark")])
def test_axe_finds_nothing_in_the_feedback_states(browser, cdn, site, width, height, theme):
    pg = with_partner(browser, cdn, site, width=width, height=height, theme=theme)
    pg.wait_for_selector("#fb-open")
    pg.add_script_tag(path=str(ui_checks.find_axe()))
    run = "async (sel) => (await axe.run(document.querySelector(sel), {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}})).violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).join(', '))"
    found = {"button": pg.evaluate(run, "#fb-open")}
    open_fb(pg)
    found["form"] = pg.evaluate(run, ".rp")
    pg.locator("#fb-send").click()
    found["errors"] = pg.evaluate(run, ".rp")
    pg.get_by_role("button", name="A problem").click()
    pg.fill("#fb-text", TEXT)
    pg.locator("#fb-send").click()
    pg.wait_for_selector(".rp.fbk .done")
    found["done"] = pg.evaluate(run, ".rp")
    pg.get_by_role("button", name="See my feedback").click()
    found["mine"] = pg.evaluate(run, ".rp")
    assert {k: v for k, v in found.items() if v} == {}


# ---------------------------------------------------------------- the two map changes that came with it
