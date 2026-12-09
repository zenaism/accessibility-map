# ruff: noqa: E501, F401, F811
"""Who said what in the place details (sources.js, D-151): short answer rows, then one box per source with its own words
and a link to its page. Checked in a real browser on the Oxford page, and with made-up places for the cases the data
does not hold (sources that differ, no source, text that must be escaped)."""

import json

import pytest

pytest.importorskip("playwright")

from .test_map_app import browser, cdn, open_map, site  # noqa: E402

HOSTS = "(it) => [...new Set((it.p.facts || []).filter(AtlasSources.shown).map(f => { try { return new URL(f.source).hostname.replace(/^www\\./, '') } catch (e) { return '' } }))]"
FIND = f"(() => {{ const h = {HOSTS}; return AtlasMap.ITEMS.filter(it => h(it).length >= %d && it.p.layer !== 'trail').sort((a, b) => h(b).length - h(a).length)[0]; }})()"


def details(pg, least=2):
    name = pg.evaluate(f"(() => {{ const it = {FIND % least}; AtlasMap.openPlace(it, {{details: true}}); return it.p.name; }})()")
    pg.wait_for_selector(".answers")
    return name


def test_details_show_answer_rows_then_one_box_per_source(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    details(pg)
    hosts = pg.evaluate(f"({HOSTS})({FIND % 2})")
    assert len(hosts) >= 2
    rows = pg.locator(".answers .dfact.ans")
    assert [rows.nth(i).locator(".k").inner_text() for i in range(3)] == ["Entrance", "Restroom", "Parking"]
    assert pg.get_by_role("heading", name=f"From {len(hosts)} sources").is_visible()
    boxes = pg.locator(".srcbox")
    assert boxes.count() == len(hosts)
    for i in range(boxes.count()):
        b = boxes.nth(i)
        assert b.locator("h4").inner_text().strip()
        assert b.locator("dl dd").first.inner_text().strip()
        link = b.locator("a").first
        assert link.get_attribute("target") == "_blank" and link.get_attribute("href").startswith("http")
        assert "opens in a new tab" in link.inner_text()
    # the answers come before the boxes, and nothing is asked of a server when a place opens
    assert pg.evaluate("document.querySelector('.answers').compareDocumentPosition(document.querySelector('.srcbox')) & 4")
    assert not pg.errors, pg.errors


def test_the_card_says_how_many_sources(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    n = pg.evaluate(f"(() => {{ const it = {FIND % 2}; AtlasMap.openPlace(it); return ({HOSTS})(it).length; }})()")
    pg.wait_for_selector(".place .conf")
    assert pg.locator(".place .conf").inner_text().strip().startswith(f"{n} sources, ")


def test_contact_facts_stay_out_of_the_boxes_and_under_more_details(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    name = pg.evaluate("(() => { const it = AtlasMap.ITEMS.find(it => (it.p.facts || []).some(f => f.attribute === 'phone') && (it.p.facts || []).some(f => f.attribute === 'wheelchair')); AtlasMap.openPlace(it, {details: true}); return it.p.name; })()")
    pg.wait_for_selector(".answers")
    assert name
    labels = [x.lower() for x in pg.locator(".srcbox dt").all_inner_texts()]
    assert "wheelchair access" in labels and "phone" not in labels and "website" not in labels
    pg.get_by_role("button", name="More details").click()
    assert "phone" in pg.locator("#more-det").inner_text().lower()


CASES = {
    "differ": {"keys": [["Entrance", "partly"]], "facts": [
        {"attribute": "wheelchair", "value": "yes", "source": "https://a.example/one"},
        {"attribute": "Step-free entrance", "value": "no", "quote": "There are <b>two</b> steps at the door.", "source": "https://b.example/two", "date": "2026-03-02"}]},
    "agree": {"keys": [["Entrance", "yes"]], "facts": [
        {"attribute": "wheelchair", "value": "designated", "source": "https://www.openstreetmap.org/way/1"},
        {"attribute": "Accessible entrance", "value": "yes", "detail": "ramp on the north side", "source": "https://b.example/two"}]},
    "none": {"keys": [], "facts": []},
}


def test_rows_say_when_sources_agree_or_differ_and_text_is_escaped(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    out = pg.evaluate(f"(() => {{ const c = {json.dumps(CASES)}, o = {{}}; for (const k in c) o[k] = AtlasSources.details({{p: c[k]}}); return o; }})()")
    assert "Sources differ" in out["differ"] and "&lt;b&gt;two&lt;/b&gt;" in out["differ"] and "<b>two" not in out["differ"]
    assert "Mar 2026" in out["differ"] and "From 2 sources" in out["differ"]
    assert "2 sources agree" in out["agree"] and "Step-free" in out["agree"] and "Ramp on the north side" in out["agree"]
    assert "OpenStreetMap entry" in out["agree"] and "Yes, designated" in out["agree"]
    assert "No source yet" in out["none"] and out["none"].count("Not known") == 3 and "srcbox" not in out["none"]
    line = pg.evaluate(f"(() => {{ const c = {json.dumps(CASES)}; return [AtlasSources.line({{p: c.none}}), AtlasSources.line({{p: c.agree}})]; }})()")
    assert line == ["No source yet", "2 sources, no date given"]
