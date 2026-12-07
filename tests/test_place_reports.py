# ruff: noqa: E501, F811
"""Reported problems on the place card, shown like reviews (D-136), in a real browser against a mocked Supabase API.

The card shows a strip of the visitors' photos and the newest report with its note, "See more" opens the rest in the card,
Place details lists all of them,
a photo opens large with its note, nothing shows when there are none or the database script has not been run, and a note or
photo becomes public only through the form that says so."""

import base64
import datetime as dt
import io
import json

import pytest

from atlas import ui_checks

from .test_report_form import browser, cdn, open_map, photo_bytes, site  # noqa: F401  (fixtures and helpers)

DOOR = "The automatic door at the north entrance does not open."
# days ago, category, has a public photo, the note as the database gives it (None: the report is not public)
FOUR = [
    (3, "blocked_or_broken", True, DOOR),
    (15, "blocked_or_broken", True, "Broken lift"),
    (40, "wrong_info", False, "The accessible restroom is on the second floor."),
    (50, "other", False, None),
]


def _rows(*specs, place=None):
    """What place_reports answers: the mock gives every listed report to the place the test opens (see open_card)."""
    now = dt.datetime.now(dt.UTC)
    return json.dumps(
        [
            {
                "link_id": place or "__OPEN__",
                "ref": f"AB12CD0{i}",
                "category": cat,
                "created_at": (now - dt.timedelta(days=days)).isoformat(),
                "note": note,
                "has_photo": photo,
            }
            for i, (days, cat, photo, note) in enumerate(specs)
        ]
    )


def _jpeg_b64():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (320, 240), "#8fa3ad").save(buf, "JPEG")
    b = base64.b64encode(buf.getvalue()).decode()
    return json.dumps(
        "\n".join(b[i : i + 76] for i in range(0, len(b), 76))
    )  # Postgres breaks base64 into lines


def open_card(pg, text="library", nth=0):
    pg.fill("#q", text)
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#rows")
    row = pg.locator("[data-open]").nth(nth)
    place = pg.evaluate("(i) => AtlasMap.ITEMS[i].p.link_id", int(row.get_attribute("data-open")))
    for k, v in list(pg.api.answers.items()):  # the reports in the mock belong to the place being opened
        pg.api.answers[k] = v.replace("__OPEN__", place)
    row.click()
    pg.wait_for_selector(".stat3")
    return place


def test_the_card_shows_a_photo_strip_and_the_newest_report_with_its_note(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    pg.api.answers.update(place_reports=_rows(*FOUR), place_report_photo=_jpeg_b64())
    place = open_card(pg)
    pg.wait_for_selector(".repbox")
    box = pg.locator(".repbox")
    assert pg.api.of("place_reports") == [
        {"p_region": "oxford"}
    ]  # the city only: not the place, not a position
    # the newest report: type, age and the visitor's own words; the rest waits behind "See more"
    rows = box.locator(".replist li")
    assert rows.count() == 4 and [r.is_visible() for r in rows.all()] == [True, False, False, False]
    first = rows.nth(0)
    assert (
        first.locator(".w").inner_text() == "Blocked or broken"
        and first.locator(".t").inner_text() == "3 days ago"
    )
    assert first.locator(".n").inner_text() == DOOR
    assert "Reported by visitors" in box.inner_text() and "second floor" not in box.inner_text()
    # the strip: one tile per public photo, each a named button of at least 44 px, fetched by place and code
    pg.wait_for_function("document.querySelectorAll('.repstrip li.ready').length === 2")
    tiles = box.locator(".repphoto")
    assert (
        tiles.count() == 2 and box.locator(".repstrip").get_attribute("aria-label") == "Photos from visitors"
    )
    assert tiles.nth(0).get_attribute("aria-label") == "Photo 1 of 2: blocked or broken, 3 days ago. Open"
    assert all(min(t.bounding_box()["width"], t.bounding_box()["height"]) >= 44 for t in tiles.all())
    assert sorted(c["p_ref"] for c in pg.api.of("place_report_photo")) == ["AB12CD00", "AB12CD01"]
    assert all(c["p_link_id"] == place for c in pg.api.of("place_report_photo"))
    assert pg.evaluate("document.querySelector('.repphoto img').naturalWidth") == 320
    assert not pg.errors


def test_a_photo_opens_large_with_its_note_and_steps_to_the_next(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    pg.api.answers.update(place_reports=_rows(*FOUR), place_report_photo=_jpeg_b64())
    open_card(pg)
    pg.wait_for_selector(".repstrip li.ready")
    pg.locator(".repphoto").first.click()
    pg.wait_for_selector("[role=dialog] .repview .pic img[src]")
    v = pg.locator(".sheet.modal")
    assert (
        "Photo from a visitor" in v.inner_text()
        and DOOR in v.inner_text()
        and "Photo 1 of 2" in v.inner_text()
    )
    assert v.locator(".pic img").get_attribute("alt") == "Photo 1 of 2: blocked or broken, 3 days ago"
    # no small print under the photo (removed on the owner's request, D-137)
    assert v.get_by_role("button", name="Previous").is_disabled() and "not checked" not in v.inner_text()
    v.get_by_role("button", name="Next").click()
    assert "Photo 2 of 2" in v.inner_text() and "Broken lift" in v.inner_text() and DOOR not in v.inner_text()
    assert v.get_by_role("button", name="Next").is_disabled()
    assert (
        pg.evaluate("document.activeElement.textContent") == "Previous"
    )  # focus stays on a step button that works
    pg.keyboard.press("ArrowLeft")
    assert "Photo 1 of 2" in v.inner_text()
    pg.keyboard.press(
        "Escape"
    )  # closes the photo only: the card is still there and focus is back on the tile
    assert pg.locator(".sheet.modal").count() == 0 and pg.locator(".repbox").is_visible()
    assert pg.evaluate("document.activeElement.className") == "repphoto"
    assert len(pg.api.of("place_report_photo")) == 2  # a photo already fetched is not asked for again
    assert not pg.errors


def test_see_more_opens_the_rest_in_the_card_and_show_fewer_folds_it(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    pg.api.answers.update(place_reports=_rows(*FOUR), place_report_photo=_jpeg_b64())
    open_card(pg)
    pg.wait_for_selector(".repbox")
    box = pg.locator(".repbox")
    more = box.get_by_role("button", name="See 3 more")
    assert more.get_attribute("aria-expanded") == "false" and more.bounding_box()["height"] >= 44
    assert more.get_attribute("aria-controls") == box.locator(".replist").get_attribute("id")
    more.click()
    rows = box.locator(".replist li")
    assert all(r.is_visible() for r in rows.all()) and rows.count() == 4
    # the chip name alone is a title, not a note; a report that is not public shows its type and date only
    assert rows.nth(1).locator(".w").inner_text() == "Broken lift" and rows.nth(1).locator(".n").count() == 0
    assert "The accessible restroom is on the second floor." in rows.nth(2).inner_text()
    assert (
        rows.nth(3).locator(".w").inner_text() == "Other problem"
        and "7 weeks ago" in rows.nth(3).inner_text()
    )
    b = box.locator("[data-rep-more]")
    assert b.inner_text().strip() == "Show fewer" and b.get_attribute("aria-expanded") == "true"
    assert pg.evaluate("document.activeElement.hasAttribute('data-rep-more')")  # focus stays on the button
    b.click()
    assert [r.is_visible() for r in rows.all()] == [
        True,
        False,
        False,
        False,
    ] and b.inner_text().strip() == "See 3 more"
    assert (
        pg.locator(".stat3").is_visible() and len(pg.api.of("place_reports")) == 1
    )  # still the card, nothing asked again
    assert not pg.errors


def test_place_details_lists_every_report(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    pg.api.answers.update(place_reports=_rows(*FOUR), place_report_photo=_jpeg_b64())
    open_card(pg)
    pg.wait_for_selector(".repbox")
    pg.get_by_role("button", name="More details").click()
    pg.wait_for_selector(".replist.lines")
    d = pg.locator("[data-reps]")
    t = d.inner_text()
    assert d.locator(".replist li").count() == 4 and d.locator(".repphoto").count() == 2
    assert (
        all(r.is_visible() for r in d.locator(".replist li").all())
        and d.locator("[data-rep-more]").count() == 0
    )
    assert (
        "Wrong information" in t
        and "The accessible restroom is on the second floor." in t
        and "5 weeks ago" in t
    )
    assert "Other problem" in t and "7 weeks ago" in t and "not checked" not in t and "180 days" not in t
    assert d.get_by_role("heading", name="Reported by visitors").count() == 1
    assert len(pg.api.of("place_reports")) == 1  # the answer is kept: details does not ask again
    assert not pg.errors


def test_notes_are_text_never_markup_and_rows_we_do_not_understand_are_dropped(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    rows = json.loads(
        _rows(
            (0, "less_accessible", False, "<img src=x onerror=window.hacked=1> ramp is steep"),
            (1, "missing_info", False, "Other: ice"),
        )
    )
    rows += [
        {
            "link_id": "__OPEN__",
            "ref": "X",
            "category": "<img src=x onerror=alert(1)>",
            "created_at": "2026-12-01",
        },
        None,
        {"link_id": "__OPEN__", "ref": "Y", "category": "other", "created_at": "soon"},
        {"link_id": "some-other-place", "ref": "Z", "category": "other", "created_at": "2026-12-01"},
    ]
    pg.api.answers["place_reports"] = json.dumps(rows)
    open_card(pg)
    pg.wait_for_selector(".repbox")
    box = pg.locator(".repbox")
    assert box.locator("li").count() == 2 and box.locator(".repstrip").count() == 0
    box.get_by_role("button", name="See 1 more").click()
    assert box.locator(".n").nth(0).inner_text() == "<img src=x onerror=window.hacked=1> ramp is steep"
    assert box.locator("img").count() == 0 and pg.evaluate("window.hacked") is None
    assert (
        box.locator(".w").nth(0).inner_text() == "Harder to use than shown"
        and box.locator(".t").nth(0).inner_text() == "Today"
    )
    assert (
        box.locator(".w").nth(1).inner_text() == "Something missing"
        and box.locator(".n").nth(1).inner_text() == "ice"
    )
    assert not pg.errors


def test_one_request_for_the_city_serves_every_place(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    pg.api.answers["place_reports"] = _rows((2, "other", False, None))
    open_card(pg)
    pg.wait_for_selector(".repbox")
    open_card(pg, nth=1)  # a second place: it has no reports, and nothing new is asked
    pg.wait_for_timeout(200)
    assert pg.locator("[data-reps]").is_hidden() and pg.api.of("place_reports") == [{"p_region": "oxford"}]
    open_card(pg)  # back at the first place the answer is still there
    assert pg.locator(".repbox li").count() == 1 and len(pg.api.of("place_reports")) == 1


def test_a_place_without_reports_shows_nothing(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    pg.api.answers["place_reports"] = "[]"
    open_card(pg)
    pg.wait_for_function("document.querySelector('[data-reps]').dataset.forPlace")
    pg.wait_for_timeout(200)
    assert (
        pg.locator("[data-reps]").is_hidden()
        and "Reported by visitors" not in pg.locator("#panel-body").inner_text()
    )
    assert not pg.errors


def test_before_the_database_script_is_run_nothing_shows_and_the_page_stops_asking(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    pg.api.fail["place_reports"] = [(404, "Could not find the function public.place_reports")]
    open_card(pg)
    pg.wait_for_timeout(300)
    assert pg.locator("[data-reps]").is_hidden()
    open_card(pg, nth=1)
    pg.wait_for_timeout(300)
    assert len(pg.api.of("place_reports")) == 1 and pg.locator("[data-reps]").is_hidden()
    assert not pg.errors


def test_a_photo_that_is_gone_leaves_no_empty_tile(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    pg.api.answers.update(
        place_reports=_rows((1, "other", True, "Loose paving by the door")), place_report_photo="null"
    )
    open_card(pg)
    pg.wait_for_selector(".repbox")
    pg.wait_for_function("!document.querySelector('.repstrip')")
    assert pg.locator(".repbox .n").inner_text() == "Loose paving by the door" and not pg.errors


def test_a_report_sent_from_the_card_is_made_public_and_the_card_refreshes(browser, cdn, site, tmp_path):
    pg = open_map(browser, cdn, site)
    place = open_card(pg)
    pg.wait_for_timeout(200)
    assert pg.locator("[data-reps]").is_hidden()
    pg.locator(".wrong-line [data-report]").click()
    pg.wait_for_selector(".rp #rp-send")
    f = tmp_path / "p.jpg"
    f.write_bytes(photo_bytes())
    pg.locator("#rp-extra summary").click()
    assert pg.locator("#rp-comment-hint").inner_text() == "Saved with your rating. Not published."
    pg.get_by_role("button", name="Blocked", exact=True).click()
    # the form says what will be shown before anything is sent
    assert (
        pg.locator("#rp-comment-hint").inner_text()
        == "Shown with your problem on this place’s page. No names or phone numbers."
    )
    assert "Shown on this place’s page." in pg.locator("#rp-photo-hint").inner_text()
    pg.fill("#rp-comment", "Snow blocks the ramp")
    pg.set_input_files("#rp-file", str(f))
    pg.wait_for_selector("text=Photo ready")
    pg.api.answers.update(
        place_reports=_rows((0, "blocked_or_broken", True, "Snow blocks the ramp"), place=place),
        place_report_photo=_jpeg_b64(),
    )
    pg.get_by_role("button", name="Send report").click()
    pg.wait_for_selector(".done")
    sent = pg.api.of("submit_problem_report")[0]
    assert pg.api.of("publish_report") == [
        {"p_report_id": sent["p_report_id"], "p_device_id": sent["p_device_id"]}
    ]
    names = [n for n, _ in pg.api.calls]
    assert (
        names.index("submit_problem_report")
        < names.index("publish_report")
        < len(names) - 1 - names[::-1].index("place_reports")
    )
    pg.wait_for_selector(".repbox .repstrip li.ready", state="attached")
    assert (
        pg.locator(".repbox .n").inner_text() == "Snow blocks the ramp"
        and len(pg.api.of("place_reports")) == 2
    )
    assert not pg.errors


def test_the_what_we_keep_sheet_says_what_is_public(browser, cdn, site):
    pg = open_map(browser, cdn, site)
    open_card(pg)
    pg.locator(".wrong-line [data-report]").click()
    pg.wait_for_selector(".rp #rp-send")
    pg.get_by_role("button", name="What we keep").click()
    pg.wait_for_selector("[role=dialog]")
    t = pg.locator(".sheet.modal").inner_text()
    assert "The problem, your comment and your photo show on the place\u2019s page" in t
    assert "Your contact and a rating\u2019s comment are never shown to the public" in t
    assert "photos are never shown" not in t and "Comments are never shown" not in t


@pytest.mark.skipif(ui_checks.find_axe() is None, reason="axe-core not installed")
@pytest.mark.parametrize("width,height,theme", [(375, 812, "light"), (1280, 720, "dark")])
def test_axe_finds_nothing_in_the_reports(browser, cdn, site, width, height, theme):
    pg = open_map(browser, cdn, site, width, height, theme)
    pg.api.answers.update(place_reports=_rows(*FOUR), place_report_photo=_jpeg_b64())
    pg.add_script_tag(path=str(ui_checks.find_axe()))
    run = "async (sel) => (await axe.run(document.querySelector(sel), {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}})).violations.map(v => v.id + ': ' + v.nodes.map(n => n.target.join(' ')).slice(0, 3).join(' | '))"
    found = {}
    open_card(pg)
    pg.wait_for_selector(".repstrip li.ready")
    found["card"] = pg.evaluate(run, "#panel-body")
    pg.locator(".repphoto").first.click()
    pg.wait_for_selector(".repview .pic img[src]")
    found["photo"] = pg.evaluate(run, ".sheet.modal")
    pg.keyboard.press("Escape")
    pg.get_by_role("button", name="See 3 more").click()
    found["more"] = pg.evaluate(run, "#panel-body")
    pg.get_by_role("button", name="More details").click()
    pg.wait_for_selector(".replist.lines")
    found["details"] = pg.evaluate(run, "#panel-body")
    assert {k: v for k, v in found.items() if v} == {}


def test_no_sideways_scroll_on_a_narrow_phone(browser, cdn, site):
    pg = open_map(browser, cdn, site, width=320, height=640)
    long = "A very long note without much punctuation " * 6 + "https-like-word-" * 8
    pg.api.answers.update(
        place_reports=_rows(
            (3, "less_accessible", True, long),
            (15, "blocked_or_broken", True, None),
            (20, "other", True, None),
        ),
        place_report_photo=_jpeg_b64(),
    )
    open_card(pg)
    pg.wait_for_selector(".repstrip li.ready")
    assert pg.evaluate(
        "(() => { const b = document.querySelector('#panel-body'); return b.scrollWidth <= b.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth + 1; })()"
    )
    # the strip itself scrolls sideways, and a long note is cut to three lines on the card
    assert pg.evaluate(
        "(() => { const s = document.querySelector('.repstrip'); return s.scrollWidth > s.clientWidth; })()"
    )
    assert pg.evaluate(
        "(() => { const n = document.querySelector('.repbox .n'); return n.scrollHeight > n.clientHeight + 4; })()"
    )
