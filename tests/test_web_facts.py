# ruff: noqa: E501
"""The crawler's website facts on their way to the map (atlas.web_facts, D-153): only facts about physical access pass,
with nobody checking by hand, and they are joined to the right place in the links file."""

import pandas as pd

from atlas import web_facts


def row(attribute, quote, url="https://club.example/visit/", **kw):
    r = {
        "doc_id": "d1", "attribute": attribute, "value": "yes", "detail": "", "evidence_quote": quote, "url": url,
        "quote_verified": True, "match_method": "seed", "match_score": 100, "extracted_at": "2026-11-16T05:34:26+00:00",
        "entity_id": "overture:c5a59414-1193-4f6e-8a55-000000000000",
    }
    r.update(kw)
    return r


PARKING = "Handicap parking is provided in marked spaces adjacent to the pool and the first tee box."
ROWS = [
    row("accessible_parking", PARKING),  # the one real case in Oxford: kept
    row("entrance_step_free", "The main entrance has a ramp and an automatic door for wheelchair users."),  # kept
    row("accessibility_map", "We follow the Web Content Accessibility Guidelines (WCAG) 2.1 Level AA."),  # about a website
    row("notice", "We may provide additional privacy disclosures.", url="https://club.example/privacy-policy"),
    row("drop_off", "The earliest morning drop-off for K-8 students is 7:10."),  # a school run, not access
    row("captioning", "Media: include captions and other alternatives for multimedia."),
    row("accessible_parking", "Our website is accessible to screen reader users, see the parking page."),  # names a website
    row("accessible_parking", PARKING, url="https://club.example/legal/terms"),  # a legal page
    row("accessible_parking", PARKING, quote_verified=False),  # the quote was not found in the page again
    row("accessible_parking", PARKING, match_method="name", match_score=71),  # the page may belong to another place
    row("accessible_parking", "Parking is available behind the building for all guests."),  # does not name access
    row("restroom_accessible", "ADA"),  # not a sentence
]


def test_only_facts_about_physical_access_pass():
    kept = web_facts.physical(pd.DataFrame(ROWS))
    assert kept.attribute.tolist() == ["accessible_parking", "entrance_step_free"]
    assert web_facts.physical(pd.DataFrame()).empty


def test_a_strong_name_match_counts_as_the_place_s_own_page():
    kept = web_facts.physical(pd.DataFrame([row("elevator", "An elevator serves all three floors.", match_method="name", match_score=93)]))
    assert len(kept) == 1


FACT = {"attribute": "Accessible parking", "value": "yes", "detail": "", "quote": PARKING, "source": "https://club.example/visit/", "date": "2026-11-16"}


def test_facts_join_their_place_and_a_second_run_changes_nothing():
    links = {
        "aaaaaaaaaaaa": {"a": "town-library-12345", "k": "yes", "m": "h"},  # already an atlas place
        "bbbbbbbbbbbb": {"w": "limited", "k": "partial", "u": "https://www.openstreetmap.org/way/1", "n": "Cafe", "m": "h"},
    }
    before = {k: dict(v) for k, v in links.items()}
    facts = {"aaaaaaaaaaaa": [FACT], "bbbbbbbbbbbb": [FACT], "cccccccccccc": [FACT]}
    assert web_facts.merge(links, "nowhere", facts) == 3
    assert links["@town-library-12345"] == {"f": [FACT]} and "f" not in links["aaaaaaaaaaaa"]  # goes to the atlas place
    assert links["bbbbbbbbbbbb"]["f"] == [FACT] and links["bbbbbbbbbbbb"]["k"] == "partial"  # the OSM tag keeps its rating
    assert links["cccccccccccc"] == {"k": "partial", "f": [FACT]}  # a place nobody else knew: a positive fact is "partial"
    once = {k: dict(v) for k, v in links.items()}
    web_facts.merge(links, "nowhere", facts)
    assert links == once
    web_facts.merge(links, "nowhere", {})  # the facts went away: the links are as they were
    assert links == before


def test_an_entrance_that_says_no_rates_the_place_not_accessible():
    no = dict(FACT, attribute="Step-free entrance", value="no")
    links = {}
    web_facts.merge(links, "nowhere", {"dddddddddddd": [no]})
    assert links["dddddddddddd"]["k"] == "no"
