"""Facts the crawler read on a place's own website, filtered and joined to the map's places (D-153).

    from atlas import web_facts
    web_facts.merge(links, "oxford")        # adds them to the links of scripts/link_places.py; returns how many

The crawler (`atlas crawl`, `atlas extract`) writes data/processed/<region>/places_*.facts.parquet and, matched to a
place, places_*.fact_places.parquet. Most of what its rules catch on a business website is not about getting into the
building: website accessibility statements, privacy pages, school drop-off times. Nobody checks facts by hand, so a
fact reaches the map only when every rule below holds:

  1. it is about a physical feature (entrance, door, elevator, restroom, parking, seating, wheelchairs to borrow)
  2. the quote was found again in the stored page, and is a sentence of a sensible length
  3. the quote itself names access (wheelchair, accessible, handicap, ADA, ramp, elevator, step-free ...)
  4. the quote is not about a website (WCAG, screen reader, browser ...)
  5. the page is not a privacy, terms, legal or cookie page
  6. the page belongs to the place: the crawl started from the website listed for that place, or the name match is 90+

In the links file a fact sits with its place: `links[<id>].f` for a place of the city-wide list, and
`links["@" + <atlas link id>].f` when that place is already an atlas place. The map adds them to the place when it opens.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

import pandas as pd

from atlas.core import PROCESSED

PHYSICAL = {
    "entrance_step_free": "Step-free entrance",
    "automatic_door": "Automatic door",
    "elevator": "Elevator / lift",
    "accessible_route_inside": "Getting around inside",
    "ramp_steep": "Steep ramp",
    "restroom_accessible": "Accessible restroom",
    "restroom_family": "Family / universal restroom",
    "adult_changing_table": "Adult changing table",
    "accessible_parking": "Accessible parking",
    "drop_off": "Drop-off",
    "accessible_seating": "Wheelchair seating",
    "wheelchair_loan": "Wheelchair loan",
    "scooter_or_ecv": "Scooter / ECV",
}
ACCESS = re.compile(
    r"wheel\s?chair|handicap|accessib|\bADA\b|disab|step[- ]free|no steps|without steps|\bramps?\b|elevator|\blifts?\b"
    r"|mobility|automatic door|grab bars?|scooter",
    re.I,
)
WEBSITE = re.compile(r"WCAG|web\s?site|web content|web page|screen reader|browser|\bapps?\b|digital", re.I)
LEGAL = re.compile(r"privacy|terms|legal|cookie|polic(y|ies)|disclaimer", re.I)
MIN_QUOTE, MAX_QUOTE, MIN_MATCH = 20, 400, 90


def physical(facts: pd.DataFrame) -> pd.DataFrame:
    """The rows that pass every rule. `facts` has the columns of *.facts.parquet plus match_score and match_method."""
    if facts.empty:
        return facts
    q = facts.evidence_quote.fillna("").astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    path = facts.url.fillna("").map(lambda u: urlparse(u).path)
    keep = (
        facts.attribute.isin(list(PHYSICAL))
        & facts.quote_verified.fillna(False).astype(bool)
        & q.str.len().between(MIN_QUOTE, MAX_QUOTE)
        & q.map(lambda s: bool(ACCESS.search(s)))
        & ~q.map(lambda s: bool(WEBSITE.search(s)))
        & ~path.map(lambda s: bool(LEGAL.search(s)))
        & ((facts.match_method == "seed") | (facts.match_score.fillna(0) >= MIN_MATCH))
    )
    return facts[keep].assign(evidence_quote=q[keep])


def load(region: str) -> pd.DataFrame:
    """Every crawler fact of the region with the place it was matched to (entity_id), before the filter."""
    out = []
    for f in sorted((PROCESSED / region).glob("places_*.facts.parquet")):
        m = f.with_name(f.name.replace(".facts.parquet", ".fact_places.parquet"))
        if not m.exists():
            continue
        facts, places = pd.read_parquet(f), pd.read_parquet(m)
        key = ["doc_id", "attribute", "value", "evidence_quote"]
        places = places.drop_duplicates(key)[[*key, "entity_id", "match_score", "match_method"]]
        out.append(facts.merge(places, on=key, how="inner"))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def for_region(region: str) -> dict[str, list[dict]]:
    """Overture place id (the first 12 characters, as in the tiles) -> its facts, in the shape the map's cards use."""
    d = load(region)
    if d.empty:
        return {}
    d = physical(d)
    d = d[d.entity_id.fillna("").str.startswith("overture:")].drop_duplicates(["entity_id", "attribute", "evidence_quote"])
    out: dict[str, list[dict]] = {}
    for r in d.sort_values(["entity_id", "attribute"]).itertuples():
        pid = r.entity_id.split(":", 1)[1].replace("-", "")[:12]
        out.setdefault(pid, []).append(
            {
                "attribute": PHYSICAL[r.attribute],
                "value": r.value,
                "detail": r.detail or "",
                "quote": r.evidence_quote,
                "source": r.url,
                "date": str(r.extracted_at)[:10],
            }
        )
    return out


def _key(facts: list[dict]) -> str:
    """The rating a place gets from these facts alone, by the atlas rule: some positive fact is "partial"."""
    if any(f["attribute"] == PHYSICAL["entrance_step_free"] and f["value"] == "no" for f in facts):
        return "no"
    return "partial" if any(f["value"] in ("yes", "limited") for f in facts) else "unknown"


def merge(links: dict, region: str, facts: dict[str, list[dict]] | None = None) -> int:
    """Put the region's facts into `links` (in place). Safe to run again: what an earlier run added is taken out first."""
    for pid in list(links):
        e = links[pid]
        e.pop("f", None)
        if pid.startswith("@") or ("a" not in e and "w" not in e):
            del links[pid]
    facts = for_region(region) if facts is None else facts
    for pid, fs in facts.items():
        e = links.get(pid)
        if e and e.get("a"):  # already an atlas place: the facts go to that place
            links.setdefault("@" + e["a"], {"f": []})["f"].extend(fs)
            continue
        e = links.setdefault(pid, {"k": "unknown"})
        e["f"] = fs
        if e.get("k", "unknown") == "unknown":
            e["k"] = _key(fs)
    return sum(len(v) for v in facts.values())
