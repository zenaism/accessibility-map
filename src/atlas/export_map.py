"""Build the atlas map: one GeoJSON per region + a self-contained HTML viewer + a review list.

  data/map/<region>_atlas.geojson   FeatureCollection (WGS84), one feature per place/trail/event venue
  data/map/atlas_viewer.html        open by double-click: icons per layer, colour per access rating, legend
  data/map/review.csv               everything that could not be placed, and why
  data/map/google_places_enriched.geojson Atlas features and saved Google Places details
  data/map/google_place_matches.csv Atlas features joined to cached Google Place IDs

Nothing is placed by fuzzy guessing: fact places are pinned in config/place_matches.yaml; event venues
are matched by exact name, by a park name in the event text, or by street address (U.S. Census
geocoder). Whatever fails goes to review.csv.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import string
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import yaml
from shapely.geometry import mapping
from shapely.ops import unary_union

from . import maplibre
from .core import METRIC, PROCESSED, ROOT, WGS84, area, config, fetch, log
from .regions import curated_regions, map_regions

MAP = ROOT / "data/map"
TODAY = date.today().isoformat()
LAYERS = ["culture", "park", "trail", "restroom", "adaptive_recreation", "lodging", "event"]
ENTRANCE, RESTROOM = "entrance_step_free", "restroom_accessible"
LABELS = {  # plain-language attribute names for popups
    "entrance_step_free": "Step-free entrance",
    "automatic_door": "Automatic door",
    "elevator": "Elevator / lift",
    "accessible_route_inside": "Getting around inside",
    "ramp_steep": "Steep ramp",
    "restroom_accessible": "Accessible restroom",
    "restroom_family": "Family / universal restroom",
    "adult_changing_table": "Adult changing table",
    "wheelchair_loan": "Wheelchair loan",
    "scooter_or_ecv": "Scooter / ECV",
    "accessible_parking": "Accessible parking",
    "drop_off": "Drop-off",
    "accessible_seating": "Wheelchair seating",
    "companion_admission": "Companion admission",
    "seating_rest": "Places to rest",
    "sensory_friendly": "Sensory-friendly",
    "quiet_room": "Quiet room",
    "asl_interpretation": "ASL",
    "captioning": "Captioning",
    "assistive_listening": "Assistive listening",
    "service_animals": "Service animals",
    "notice": "Notice",
    "mobility_service": "Mobility service",
    "listed_accessible": "Listed wheelchair accessible",
    "braille": "Braille",
    "large_print": "Large print",
    "audio_description": "Audio description",
    "tactile": "Touch / tactile",
    "accessibility_map": "Accessibility map / guide",
    "accessibility_contact": "Accessibility contact",
    "transit_access": "Transit",
    "trail_surface": "Path surface",
    "all_terrain_chair": "All-terrain wheelchair",
    "adaptive_recreation": "Adaptive recreation",
    "accessible_lodging": "Accessible rooms",
    "mobility_device_policy": "Mobility devices",
}


# ---------------------------------------------------------------- gazetteer ----
def gazetteer(region: str) -> gpd.GeoDataFrame:
    """Named places for exact-name lookups; OSM first (better geometry), Overture second."""
    parts = []
    for f, src, cat, rank in [
        ("osm_destinations", "osm", "category", 0),
        ("osm", "osm", "category", 1),
        ("overture_places", "overture", "basic_category", 2),
    ]:
        x = gpd.read_parquet(PROCESSED / region / f"{f}.entities.parquet")
        if f == "osm":
            x = x[x.entity_type == "poi"]
        parts.append(
            gpd.GeoDataFrame(
                {
                    "entity_id": x.entity_id.values,
                    "name": x.name.values,
                    "category": x[cat].fillna("").values,
                    "rank": rank,
                    "src": src,
                },
                geometry=x.geometry.values,
                crs=WGS84,
            )
        )
    g = pd.concat(parts, ignore_index=True)
    g = g[g.name.fillna("") != ""].copy()
    g["key"] = g.name.str.lower().str.replace("’", "'").str.strip()
    g["area_m2"] = g.geometry.to_crs(METRIC).area
    return g


def lookup(g: gpd.GeoDataFrame, name: str, category: str | None = None):
    m = g[g.key == name.lower().replace("’", "'").strip()]
    if category:
        m = m[m.category.str.contains(category, case=False)]
    if m.empty:
        return None
    best = m.sort_values(["rank", "area_m2"], ascending=[True, False]).iloc[0]
    return best


def point(geom):
    return geom if geom.geom_type == "Point" else geom.representative_point()


def census_geocode(address: str):
    """U.S. Census one-line geocoder (free, public). Only venue street addresses are sent."""
    url = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
    try:
        res = json.loads(
            fetch(
                url,
                params={"address": address, "benchmark": "Public_AR_Current", "format": "json"},
                timeout=60,
            )
        )
        m = res["result"]["addressMatches"]
        return (m[0]["coordinates"]["x"], m[0]["coordinates"]["y"]) if m else None
    except Exception as e:  # network or format problem: send to review, never guess
        log.warning("geocode failed for %r: %s", address, e)
        return None


# ---------------------------------------------------------------- ratings ------
def rate(facts: pd.DataFrame) -> str:
    """accessible = step-free entry AND accessible restroom stated; partial = some positive access facts;
    not_accessible = entry explicitly 'no'; unknown = nothing stated."""
    facts = facts[facts.attribute != "notice"]  # a warning is not evidence of access
    if facts.empty:
        return "unknown"
    v = {a: set(facts[facts.attribute == a].value) for a in facts.attribute.unique()}
    if "no" in v.get(ENTRANCE, set()):
        return "not_accessible"
    if "yes" in v.get(ENTRANCE, set()) and "yes" in v.get(RESTROOM, set()):
        return "accessible"
    return "partial" if (facts.value.isin(["yes", "limited"])).any() else "unknown"


def osm_rating(tags: dict) -> str:
    w = tags.get("wheelchair") or tags.get("toilets:wheelchair")
    return {
        "yes": "accessible",
        "designated": "accessible",
        "limited": "partial",
        "no": "not_accessible",
    }.get(w or "", "unknown")


def fact_list(facts: pd.DataFrame) -> list[dict]:
    return [
        {
            "attribute": LABELS.get(r.attribute, r.attribute),
            "value": r.value,
            "detail": r.detail,
            "quote": r.evidence_quote,
            "source": r.url,
            "date": r.observed_at
            if isinstance(r.observed_at, str) and r.observed_at
            else str(r.extracted_at)[:10],
        }
        for r in facts.sort_values("attribute").itertuples()
    ]


# ---------------------------------------------------------------- builders -----
def place_features(g, facts, matches, review):
    feats = []
    for place, spec in matches.items():
        if place.startswith("_"):
            continue
        f = facts[facts.place == place]
        if f.empty:
            continue
        region = f.region.iloc[0]
        if "skip" in spec:
            review.append({"region": region, "item": place, "kind": "fact place", "reason": spec["skip"]})
            continue
        hit = lookup(g, spec["name"], spec.get("category"))
        if hit is None:
            review.append(
                {
                    "region": region,
                    "item": place,
                    "kind": "fact place",
                    "reason": f"no exact gazetteer match for {spec['name']!r}",
                }
            )
            continue
        feats.append(
            {
                "geometry": point(hit.geometry),
                "properties": {
                    "name": spec.get("label", place),
                    "layer": spec["layer"],
                    "access_rating": rate(f),
                    "facts": fact_list(f),
                    "matched_to": f"{hit.entity_id} ({hit.name})",
                    "region": region,
                },
            }
        )
    for spec in matches.get("_extra", []):
        region = spec.get("region", "")
        hit = lookup(g, spec["name"], spec.get("category"))
        if hit is None:
            review.append(
                {
                    "region": region,
                    "item": spec["name"],
                    "kind": "poster point",
                    "reason": "no exact gazetteer match",
                }
            )
            continue
        feats.append(
            {
                "geometry": point(hit.geometry),
                "properties": {
                    "name": spec["label"],
                    "layer": spec["layer"],
                    "access_rating": "accessible",
                    "facts": [
                        {
                            "attribute": "Wheelchair symbol",
                            "value": "yes",
                            "detail": spec["fact"],
                            "quote": "",
                            "source": spec["source"],
                            "date": "2019-11",
                        }
                    ],
                    "matched_to": f"{hit.entity_id} ({hit.name})",
                    "region": region,
                },
            }
        )
    by_name = {f["properties"]["name"]: f for f in feats}
    for spec in matches.get("_poster_facts", []):  # facts read from a map/poster, added to an existing place
        f = by_name.get(spec["place"])
        if f is None:
            review.append(
                {"region": "", "item": spec["place"], "kind": "poster fact", "reason": "place not on map"}
            )
            continue
        poster = json.loads((ROOT / spec["source"]).read_text())
        f["properties"]["facts"].append(
            {
                "attribute": LABELS.get(spec["attribute"], spec["attribute"]),
                "value": spec["value"],
                "detail": spec["detail"],
                "quote": "",
                "source": poster.get("image_url") or poster.get("pdf_url") or spec["source"],
                "date": TODAY[:7],
            }
        )
    return feats


def restroom_features(region):
    e = gpd.read_parquet(PROCESSED / region / "osm_destinations.entities.parquet")
    e = e[e.entity_type == "restroom"]
    feats = []
    for r in e.itertuples():
        t = json.loads(r.tags)
        if t.get("amenity") != "toilets":
            continue
        rating = osm_rating(t)
        facts = [
            {
                "attribute": k,
                "value": t[k],
                "detail": "",
                "quote": "",
                "source": f"https://www.openstreetmap.org/{r.entity_id[4:]}",
                "date": "",
            }
            for k in (
                "wheelchair",
                "toilets:wheelchair",
                "changing_table",
                "unisex",
                "fee",
                "opening_hours",
                "access",
            )
            if k in t
        ]
        feats.append(
            {
                "geometry": point(r.geometry),
                "properties": {
                    "name": r.name or "Public restroom",
                    "layer": "restroom",
                    "access_rating": rating,
                    "facts": facts,
                    "matched_to": r.entity_id,
                    "region": region,
                },
            }
        )
    return feats


def norm_trail(s: str) -> str:
    """'Wolf Creek Trail (OH)' and 'Wolf Creek Trail' -> 'wolf creek'."""
    s = re.sub(r"\(.*?\)", "", s.lower().replace("’", "'"))
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(w for w in s.split() if w not in {"trail", "the"})


def trail_features(matches, review):
    parts = []
    for region in curated_regions():
        o = gpd.read_parquet(PROCESSED / region / "osm_destinations.entities.parquet")
        parts.append(o[(o.entity_type == "trail") & (o.name.fillna("") != "")])
    osm = pd.concat(parts, ignore_index=True).drop_duplicates("entity_id")
    osm["key"] = osm.name.map(norm_trail)
    poly = unary_union([area(r) for r in curated_regions()])
    aliases = {norm_trail(k): v for k, v in matches.get("_trail_aliases", {}).items()}

    def geometry_of(names):
        keys = {norm_trail(n) for n in names}
        m = osm[osm.key.isin(keys)]
        if m.empty:
            return None, m
        geom = unary_union(list(m.geometry)).intersection(poly)
        if geom.is_empty:
            return None, m
        return gpd.GeoSeries([geom], crs=WGS84).to_crs(METRIC).simplify(3).to_crs(WGS84).iloc[0], m

    feats = []
    tl = pd.read_json(
        ROOT / "data/extracted/traillink_trails.jsonl", lines=True, convert_dates=False, dtype=False
    )
    for r in tl.itertuples():
        alias = aliases.get(norm_trail(r.trail))
        geom, m = geometry_of([r.trail] + ([alias] if alias else []))
        if geom is None:
            review.append(
                {
                    "region": "both",
                    "item": r.trail,
                    "kind": "TrailLink trail",
                    "reason": "no OSM path with this name inside either area (most are outside it)",
                }
            )
            continue
        day = str(r.retrieved_at)[:10]
        feats.append(
            {
                "geometry": geom,
                "properties": {
                    "name": r.trail,
                    "layer": "trail",
                    "access_rating": "accessible" if r.paved else "partial",
                    "facts": [
                        {
                            "attribute": "Path surface",
                            "value": "yes" if r.paved else "limited",
                            "detail": f"{', '.join(r.surface)}; {r.length_mi} mi total (all states)",
                            "quote": r.evidence.replace("\n", " · "),
                            "source": r.source_urls[0],
                            "date": day,
                        },
                        {
                            "attribute": "Listed as",
                            "value": "yes",
                            "detail": "wheelchair accessible on TrailLink. " + r.caveat,
                            "quote": "",
                            "source": r.source_urls[0],
                            "date": day,
                        },
                    ],
                    "matched_to": f"{len(m)} OSM ways/relations named {sorted(set(m.name))}",
                    "region": None,
                },
            }
        )
    for spec in matches.get("_extra_trails", []):
        geom, m = geometry_of([spec["osm_name"]])
        if geom is None:
            review.append(
                {
                    "region": "both",
                    "item": spec["osm_name"],
                    "kind": "extra trail",
                    "reason": "no OSM path with this name",
                }
            )
            continue
        feats.append(
            {
                "geometry": geom,
                "properties": {
                    "name": spec["label"],
                    "layer": "trail",
                    "access_rating": spec["rating"],
                    "facts": spec["facts"],
                    "matched_to": f"{len(m)} OSM ways named {spec['osm_name']!r}",
                    "region": None,
                },
            }
        )
    return feats


def event_features(region, g, matches, facts_feats, review):
    aliases = matches.get("_venue_aliases", {})
    rated = {
        f["properties"]["matched_to"].split(" ")[0]: f["properties"]["access_rating"] for f in facts_feats
    }
    ev = []
    d = PROCESSED / region
    for f in d.glob("events_*.events.parquet"):
        x = pd.read_parquet(f)
        ev.append(x.assign(feed=f.name.split(".")[0]))
    pe = ROOT / "data/extracted/page_events.jsonl"
    if pe.exists():
        p = pd.read_json(pe, lines=True, convert_dates=False, dtype=False)
        ev.append(p[p.region == region].assign(feed="page_events", description=""))
    ap = ROOT / "data/extracted/access_performances.jsonl"  # audio-described / ASL / sensory-friendly shows
    if ap.exists():
        a = pd.read_json(ap, lines=True, convert_dates=False, dtype=False)
        ev.append(a[a.region == region].assign(feed="access_performances", description=""))
    if not ev:
        return []
    ev = pd.concat(ev, ignore_index=True)
    ev = ev[ev.start.astype(str).str[:10] >= TODAY]
    if region == "oxford":  # keep only Miami events sorted as open to the public
        cls = pd.read_json(
            ROOT / "data/extracted/miami_events_classified.jsonl",
            lines=True,
            convert_dates=False,
            dtype=False,
        )
        public = set(cls[cls["class"] == "public_leisure"].event_id)
        ev = ev[(ev.feed != "events_ical_oxford") | ev.event_id.isin(public)]
    text_aliases = matches.get("_event_text_aliases", {})
    park_names = sorted(  # multi-word names only: one-word names ("Cincinnati") are towns, not venues
        {
            n
            for n in g[g.category.str.contains("park|museum|garden|nature_reserve")].name
            if len(n) >= 8 and " " in n.strip()
        },
        key=len,
        reverse=True,
    )
    venues: dict[str, dict] = {}
    for r in ev.itertuples():
        hit, how = None, ""
        if r.feed == "access_performances" and isinstance(matches.get(r.venue), dict):
            pin = matches[r.venue]  # the venue's own pinned place, same as its facts
            hit = lookup(g, pin["name"], pin.get("category"))
            how = f"pinned venue {r.venue!r}" if hit is not None else ""
        segs = [s.strip() for s in re.split(r"[|,]", str(r.venue or "")) if s.strip()]
        first = segs[0] if segs else ""
        # the first part is the venue name; street addresses go to the geocoder below
        if hit is None and first and not re.match(r"\d", first):
            name = aliases.get(first.lower(), first)
            hit = lookup(g, name)
            how = f"venue name {first!r}" if hit is not None else ""
        if hit is None and r.feed == "events_cincy_parks":
            text = f"{r.title} {r.description}"
            pn = next((n for n in park_names if n in text), None)
            pn = pn or next((v for k, v in text_aliases.items() if k in text), None)
            if pn:
                hit, how = lookup(g, pn), f"park named in event text: {pn!r}"
        if hit is None and r.venue and re.search(r"\d", str(r.venue)):
            xy = census_geocode(str(r.venue))
            if xy:
                from shapely.geometry import Point

                hit = pd.Series(
                    {
                        "entity_id": f"census:{r.venue}",
                        "name": f"Event venue, {str(r.venue).split(',')[0].strip()}",
                        "geometry": Point(*xy),
                    }
                )
                how = "street address (Census geocoder)"
        if hit is None:
            review.append(
                {
                    "region": region,
                    "item": f"{r.title} ({str(r.start)[:10]})",
                    "kind": "event",
                    "reason": f"venue not placed: {r.venue!r}",
                }
            )
            continue
        if not area(region).contains(point(hit.geometry)):
            review.append(
                {"region": region, "item": r.title, "kind": "event", "reason": "venue outside area"}
            )
            continue
        v = venues.setdefault(hit.entity_id, {"hit": hit, "how": how, "events": []})
        v["events"].append(
            {
                "title": str(r.title).strip(),
                "start": str(r.start)[:16],
                "url": r.url,
                "accessible_tag": getattr(r, "site_tagged_accessible", None) is True
                or "wheelchair-accessible" in str(getattr(r, "feed_url", "")),
                "disability_focused": getattr(r, "is_disability_focused", None) is True,
                "access": [str(x) for x in getattr(r, "access", None)]
                if isinstance(getattr(r, "access", None), (list, tuple, np.ndarray))
                else [],
            }
        )
    place_by_eid = {f["properties"]["matched_to"].split(" ")[0]: f for f in facts_feats}
    feats = []
    for eid, v in venues.items():
        merged: dict[tuple, dict] = {}  # the same event can come from two feeds of one calendar
        for e in v["events"]:
            k = (e["title"].lower(), e["start"])
            if k in merged:
                m = merged[k]
                m["accessible_tag"] |= e["accessible_tag"]
                m["disability_focused"] |= e["disability_focused"]
                m["access"] = sorted(set(m["access"]) | set(e["access"]))
            else:
                merged[k] = dict(e)
        evs = sorted(merged.values(), key=lambda e: e["start"])
        if eid in place_by_eid:  # the venue is already a place on the map: list its events there
            pp = place_by_eid[eid]["properties"]
            pp["events"], pp["event_count"] = evs[:40], len(evs)
            pp["disability_focused"] = any(e["disability_focused"] for e in evs)
            continue
        tag = any(e["accessible_tag"] for e in evs)
        rating = rated.get(eid, "partial" if tag else "unknown")
        feats.append(
            {
                "geometry": point(v["hit"].geometry),
                "properties": {
                    "name": v["hit"]["name"],
                    "layer": "event",
                    "access_rating": rating,
                    "events": evs[:40],
                    "event_count": len(evs),
                    "disability_focused": any(e["disability_focused"] for e in evs),
                    "facts": [],
                    "matched_to": f"{eid} via {v['how']}",
                    "region": region,
                },
            }
        )
    return feats


# ---------------------------------------------------------------- output -------
def region_of(geom) -> str | None:
    hits = [r for r in map_regions() if area(r).intersects(geom)]
    if len(hits) <= 1:
        return hits[0] if hits else None
    return max(hits, key=lambda r: area(r).intersection(geom).length or area(r).contains(geom))


def collection(region: str, feats: list) -> dict:
    return {
        "type": "FeatureCollection",
        "name": f"{region}_atlas",
        "generated": TODAY,
        "rating_rule": rate.__doc__.strip(),
        "features": [
            {
                "type": "Feature",
                "id": f"{region}:{i}",
                "geometry": mapping(f["geometry"]),
                "properties": {**f["properties"], "region": region},
            }
            for i, f in enumerate(feats)
        ],
    }


def _short(region: str) -> str:
    return config("regions")[region].get("short") or region.title()


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def write() -> list[Path]:
    MAP.mkdir(parents=True, exist_ok=True)
    review, written, data = [], [], {}
    gaz = {r: gazetteer(r) for r in map_regions()}
    g = pd.concat(list(gaz.values()), ignore_index=True).drop_duplicates("entity_id")
    gc = pd.concat([gaz[r] for r in curated_regions()], ignore_index=True).drop_duplicates("entity_id")
    facts = pd.read_json(
        ROOT / "data/extracted/venue_facts.jsonl", lines=True, convert_dates=False, dtype=False
    )
    matches = yaml.safe_load((ROOT / "config/place_matches.yaml").read_text())
    places = place_features(gc, facts, matches, review)  # exact-name matching: curated cities only
    shared = places + trail_features(matches, review)
    for region in map_regions():
        feats = [f for f in shared if region_of(f["geometry"]) == region]
        taken = {f["properties"]["matched_to"].split(" ")[0] for f in feats}
        by_eid = {f["properties"]["matched_to"].split(" ")[0]: f for f in feats}
        extra = []
        for b in building_features(region):
            eid = b["properties"]["matched_to"].split(" ")[0]
            if eid in by_eid:  # a venue pinned to the same building: keep its entrance counts as a fact
                by_eid[eid]["properties"]["facts"] += b["properties"]["facts"]
            else:
                extra.append(b)
        taken |= {f["properties"]["matched_to"].split(" ")[0] for f in extra}
        extra += tagged_poi_features(region, taken)
        extra += poster_entrance_features(region, g, feats + extra, review)
        extra += listing_features(region, feats + extra, review)
        feats += extra + restroom_features(region)
        hosts = [f for f in feats if f["properties"]["layer"] != "restroom"]  # events attach to these
        feats += event_features(region, g, matches, hosts, review)
        enrich(feats, g)
        add_getting_there(feats, region)
        add_arrival(feats, region)
        add_details(feats, region)
        seen: dict[str, int] = {}
        for f in feats:  # same name at the same spot (OSM node + way): keep links unique
            k = f["properties"]["link_id"]
            seen[k] = seen.get(k, 0) + 1
            if seen[k] > 1:
                f["properties"]["link_id"] = f"{k}-{seen[k]}"
        fc = collection(region, feats)
        stops = boardable_stops(region)
        if stops:
            fc["boardable_stops"] = stops
        p = MAP / f"{region}_atlas.geojson"
        p.write_text(json.dumps(fc, ensure_ascii=False))
        written.append(p)
        data[region] = fc
        counts = pd.Series([f["properties"]["layer"] for f in fc["features"]]).value_counts().to_dict()
        log.info("[%s] map: %d features %s", region, len(fc["features"]), counts)
    pd.DataFrame(review).drop_duplicates().to_csv(MAP / "review.csv", index=False)
    from .google_places import (
        GOOGLE_PLACES_FILE,
        PLACE_MATCH_CSV_FIELDS,
        enrich_google_places,
        place_match_rows,
        public_place_ids,
        saved_google_place_details,
    )
    from .map_viewer import render

    all_google_place_ids = public_place_ids()
    enrich_google_places(data, all_google_place_ids, saved_google_place_details(all_google_place_ids))
    matches_path = MAP / "google_place_matches.csv"
    with matches_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=PLACE_MATCH_CSV_FIELDS)
        writer.writeheader()
        writer.writerows(place_match_rows(data, all_google_place_ids))
    written.append(matches_path)
    combined = {
        "type": "FeatureCollection",
        "name": "ohio_access_atlas_with_google_places",
        "generated": TODAY,
        "rating_rule": rate.__doc__.strip(),
        "features": [feature for collection in data.values() for feature in collection["features"]],
    }
    GOOGLE_PLACES_FILE.write_text(json.dumps(combined, ensure_ascii=False, separators=(",", ":")))
    written.append(GOOGLE_PLACES_FILE)
    combined = json.loads(GOOGLE_PLACES_FILE.read_text())
    # Google Places details must not be published (D-41): the local combined file and CSV are git-ignored,
    # and the public pages keep only the Place IDs.
    for feature in combined["features"]:
        feature["properties"].pop("google_place", None)
    map_data = {
        region: {
            **collection,
            "features": [
                feature for feature in combined["features"] if feature["properties"]["region"] == region
            ],
        }
        for region, collection in data.items()
    }

    # one map page per city (for GitHub Pages links) + an index page with all of them
    for region in map_data:
        page = MAP / f"{region}.html"
        page.write_text(render({region: map_data[region]}, f"{_short(region)} Accessibility Map"))
        written.append(page)
    (MAP / "index.html").write_text(
        render(
            map_data,
            _and([_short(r) for r in map_data]),
        )
    )
    maplibre.install(MAP)  # the map engine and the basemap styles the pages load from the folder beside them (D-154)
    old = MAP / "atlas_viewer.html"
    if old.exists():
        old.unlink()  # replaced by index.html
    written += write_github(map_data)
    return [*written, MAP / "review.csv", MAP / "index.html"]


# ------------------------------------------------- GitHub preview copies -------
# GitHub draws .geojson files as maps and understands the "simplestyle" properties below, so these
# copies show a colour per rating and an icon per layer right in the repository, no hosting needed.
GH_COLOUR = {"accessible": "#0072B2", "partial": "#E69F00", "not_accessible": "#D55E00", "unknown": "#8C8C8C"}
GH_SYMBOL = {
    "building": "building",
    "food_drink": "restaurant",
    "service": "shop",
    "culture": "museum",
    "park": "park",
    "restroom": "toilet",
    "adaptive_recreation": "wheelchair",
    "lodging": "lodging",
    "event": "star",
}
GH_RATING = {
    "accessible": "Accessible",
    "partial": "Partly accessible",
    "not_accessible": "Not accessible",
    "unknown": "No information yet",
}
GH_LAYER = {
    "building": "Building (campus or public)",
    "food_drink": "Food & drink",
    "service": "Shop or service",
    "culture": "Museum / venue / attraction",
    "park": "Park or garden",
    "restroom": "Public restroom",
    "adaptive_recreation": "Adaptive recreation",
    "lodging": "Accessible lodging",
    "event": "Event venue",
    "trail": "Trail",
}


def github_copy(fc: dict) -> dict:
    feats = []
    for f in fc["features"]:
        p = f["properties"]
        q = {"Name": p["name"], "Type": GH_LAYER[p["layer"]], "Accessibility": GH_RATING[p["access_rating"]]}
        for i, fact in enumerate(p.get("facts", [])[:6], 1):
            detail = f" ({fact['detail']})" if fact.get("detail") else ""
            q[f"Fact {i}"] = f"{fact['attribute']}: {fact['value']}{detail}"[:200]
        if p.get("events"):
            q["Upcoming events"] = f"{p['event_count']}: " + "; ".join(
                f"{e['start'][:10]} {e['title']}" for e in p["events"][:3]
            )
        srcs = [x["source"] for x in p.get("facts", []) if str(x.get("source", "")).startswith("http")]
        if srcs:
            q["Source"] = srcs[0]
        if p["layer"] == "trail":
            q.update({"stroke": GH_COLOUR[p["access_rating"]], "stroke-width": 4, "stroke-opacity": 0.9})
        else:
            q.update(
                {
                    "marker-color": GH_COLOUR[p["access_rating"]],
                    "marker-symbol": GH_SYMBOL[p["layer"]],
                    "marker-size": "small" if p["layer"] == "restroom" else "medium",
                }
            )
        feats.append({"type": "Feature", "geometry": f["geometry"], "properties": q})
    return {"type": "FeatureCollection", "features": feats}


def write_github(data: dict) -> list[Path]:
    out = MAP / "github"
    out.mkdir(exist_ok=True)
    paths = []
    for region, fc in data.items():
        p = out / f"{region}.geojson"
        p.write_text(json.dumps(github_copy(fc), ensure_ascii=False, indent=0))
        paths.append(p)
    return paths


# ------------------------------------------------------ plain-language layer ---
# Every feature gets a one-sentence summary, contacts and (for restrooms) a name a screen-reader
# user can tell apart. Built only from the facts already on the feature: nothing new is claimed.
SUMMARY_ORDER = [
    "entrance_step_free",
    "restroom_accessible",
    "adult_changing_table",
    "elevator",
    "wheelchair_loan",
    "all_terrain_chair",
    "accessible_parking",
    "accessible_seating",
    "accessible_lodging",
    "trail_surface",
    "accessible_route_inside",
    "ramp_steep",
]
LABEL_TO_ATTR = {v: k for k, v in LABELS.items()}
# The short "what is known" line on each card: (key, card label). Entrance and restroom are always
# shown (as "not known" when missing) because they are what a wheelchair user asks first.
KEY_FACTS = [
    ("entrance", "Entrance"),
    ("automatic_door", "Automatic door"),
    ("restroom", "Restroom"),
    ("inside", "Inside"),
    ("path", "Accessible path"),
    ("elevator", "Elevator"),
    ("adult_changing_table", "Adult changing table"),
    ("accessible_rooms", "Accessible rooms"),
    ("accessible_parking", "Parking"),
    ("accessible_seating", "Wheelchair seating"),
    ("wheelchair_loan", "Wheelchair loan"),
    ("listed", "Listed wheelchair accessible"),
    ("mobility_service", "Mobility service"),
    ("braille", "Braille"),
    ("audio_description", "Audio description"),
    ("large_print", "Large print"),
    ("tactile", "Touch"),
    ("service_animals", "Service animals"),
]
KEY_SOURCES = {  # fact attribute (label or OSM tag) -> key
    "Step-free entrance": "entrance",
    "Accessible entrance": "entrance",
    "wheelchair": "entrance",
    "entrance:wheelchair": "entrance",
    "Accessible restroom": "restroom",
    "toilets:wheelchair": "restroom",
    "Elevator / lift": "elevator",
    "Automatic door": "automatic_door",
    "Getting around inside": "inside",
    "Path surface": "path",
    "Adult changing table": "adult_changing_table",
    "Accessible rooms": "accessible_rooms",
    "Accessible parking": "accessible_parking",
    "Wheelchair seating": "accessible_seating",
    "Wheelchair loan": "wheelchair_loan",
    "Braille": "braille",
    "Audio description": "audio_description",
    "Large print": "large_print",
    "Touch / tactile": "tactile",
    "Service animals": "service_animals",
    "Listed wheelchair accessible": "listed",
    "Mobility service": "mobility_service",
}
WORD = {"yes": "yes", "designated": "yes", "limited": "partly", "no": "no"}


def key_facts(p: dict) -> list[list[str]]:
    """[[label, yes|partly|no|not known], ...] for places; empty for restrooms, trails and events."""
    if p["layer"] in ("restroom", "trail", "event"):
        return []
    got: dict[str, str] = {}
    for f in p.get("facts", []):
        k = KEY_SOURCES.get(f["attribute"])
        v = WORD.get(str(f.get("value", "")).split(";")[-1])
        if k and v and (k not in got or got[k] == "no" and v != "no"):
            got[k] = v
    if p["layer"] == "food_drink" or p["layer"] == "service":
        got.setdefault("restroom", "not known")
    out = [
        [lab, got.get(k, "not known")] for k, lab in KEY_FACTS if k in got or k in ("entrance", "restroom")
    ]
    return out if any(v != "not known" for _, v in out) else []


EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b")


def _phrase(attr: str, value: str, detail: str) -> str | None:
    label = LABELS.get(attr, attr).lower()
    d = f" ({detail})" if detail and len(detail) <= 100 else ""
    if attr == "trail_surface" and value == "yes":
        return f"accessible path{d}"
    if attr == "ramp_steep":
        return f"caution: a ramp steeper than ADA guidance{d}" if value == "yes" else None
    if value == "yes":
        return f"{label}{d}"
    if value == "limited":
        return f"{label} limited{d}"
    if value == "no":
        return f"no {label}{d}"
    return None


def summarise(p: dict) -> str:
    notes = [f["detail"] for f in p.get("facts", []) if f["attribute"] == "Notice" and f.get("detail")]
    if notes:  # a closure or warning comes before everything else
        return "Notice: " + "; ".join(notes) + ". " + _summarise(p)
    return _summarise(p)


def _summarise(p: dict) -> str:
    if p.get("summary_text"):
        return p["summary_text"]
    facts = p.get("facts", [])
    if p["layer"] == "event":
        nxt = p["events"][0] if p.get("events") else None
        s = f"{p['event_count']} upcoming event{'s' if p['event_count'] != 1 else ''}"
        return s + (f"; next: {nxt['title']} on {nxt['start'][:10]}." if nxt else ".")
    if p["layer"] == "restroom":
        tags = {f["attribute"]: f["value"] for f in facts}
        w = tags.get("toilets:wheelchair") or tags.get("wheelchair")
        parts = [
            {
                "yes": "wheelchair accessible",
                "designated": "wheelchair accessible",
                "limited": "partly wheelchair accessible",
                "no": "not wheelchair accessible",
            }.get(w or "", "no accessibility information yet")
        ]
        if tags.get("changing_table") == "yes":
            parts.append("has a changing table")
        if tags.get("fee") == "yes":
            parts.append("fee required")
        if tags.get("opening_hours"):
            parts.append(f"hours {tags['opening_hours']}")
        return "Public restroom: " + ", ".join(parts) + " (OpenStreetMap)."
    if p["layer"] == "trail":
        surf = next((f for f in facts if f["attribute"] == "Path surface"), None)
        if surf:
            m = re.match(r"(?P<s>[^;]+); (?P<mi>[\d.]+) mi", surf.get("detail", ""))
            kind = "Paved trail" if surf["value"] == "yes" else "Partly paved trail"
            if m:
                return (
                    f"{kind} ({m['s'].lower()}), {m['mi']} miles long in total; listed as wheelchair "
                    "accessible by TrailLink, which warns not every section may be."
                )
            return f"{kind}: {surf.get('detail', '')}."
    by_attr: dict[str, dict] = {}
    for f in facts:
        a = LABEL_TO_ATTR.get(f["attribute"], f["attribute"])
        by_attr.setdefault(a, f)
    parts = [
        x
        for a in SUMMARY_ORDER
        if a in by_attr
        for x in [_phrase(a, by_attr[a]["value"], by_attr[a].get("detail", ""))]
        if x
    ]
    other = [f for f in facts if f["attribute"] != "Notice"]  # the notice is already said first
    if not parts and other:  # facts outside the main list (e.g. a map symbol): say them as they are
        parts = [f"{f['attribute'].lower()}: {f.get('detail') or f['value']}" for f in other[:3]]
    if not parts:
        return (
            "No other accessibility information yet."
            if len(other) < len(facts)
            else ("No accessibility information yet.")
        )
    dates = sorted(str(f.get("date")) for f in facts if re.match(r"\d{4}", str(f.get("date") or "")))
    sentence = "; ".join(parts[:5])
    return (
        sentence[0].upper() + sentence[1:] + "." + (f" Sources dated up to {dates[-1][:7]}." if dates else "")
    )


def contacts(p: dict) -> dict:
    text = " ".join(
        f"{f.get('detail', '')} {f.get('quote', '')}"
        for f in p.get("facts", [])
        if f.get("attribute") in ("Accessibility contact", "accessibility_contact")
    )
    return {"emails": sorted(set(EMAIL.findall(text))), "phones": sorted(set(PHONE.findall(text)))}


def enrich(feats: list, g: gpd.GeoDataFrame) -> None:
    landmark = (
        r"^(leisure|tourism|historic|natural|boundary)=|^amenity=(library|community_centre|theatre|"
        r"arts_centre|townhall|place_of_worship|school|university|college|marketplace|fountain|shelter)"
    )
    named = g[
        (g.src == "osm")
        & g.category.str.contains(landmark)
        & (g.name.str.len() > 3)
        & ~g.category.str.contains("parking")
        & ~g.name.str.contains(r"\bparking\b|\blot\b", case=False)
    ]
    pts = gpd.GeoDataFrame(named[["name"]], geometry=named.geometry.map(point), crs=WGS84).to_crs(METRIC)

    street_parts = []
    for region in map_regions():  # named streets and paths (city network) + named trails (wider area)
        for f, kind in (("osm", "path_segment"), ("osm_destinations", "trail")):
            x = gpd.read_parquet(
                PROCESSED / region / f"{f}.entities.parquet", columns=["name", "entity_type", "geometry"]
            )
            street_parts.append(
                x[(x.entity_type == kind) & (x.name.fillna("").str.len() > 3)][["name", "geometry"]]
            )
    streets = gpd.GeoDataFrame(pd.concat(street_parts, ignore_index=True), crs=WGS84).to_crs(METRIC)

    def nearest_name(here, layer, radius):
        idx = list(layer.sindex.query(here.buffer(radius)))
        if not idx:
            return None
        cand = layer.iloc[idx]
        return cand.iloc[cand.distance(here).argmin()]["name"]

    for f in feats:
        p = f["properties"]
        p["name"] = p["name"].split("; ")[
            -1
        ]  # "Miami University; Souers Recital Hall" -> "Souers Recital Hall"
        if p["layer"] == "restroom" and p["name"].lower() in ("public restroom", "toilets", "restroom", ""):
            here = gpd.GeoSeries([point(f["geometry"])], crs=WGS84).to_crs(METRIC).iloc[0]
            best = nearest_name(here, pts, 500) or nearest_name(here, streets, 150)
            if best:
                p["name"] = f"Restroom near {best}"
        p["summary"] = summarise(p)
        p["keys"] = key_facts(p)
        p["notice"] = "; ".join(f["detail"] for f in p.get("facts", []) if f["attribute"] == "Notice") or None
        dates = sorted(
            str(x.get("date")) for x in p.get("facts", []) if re.match(r"\d{4}", str(x.get("date") or ""))
        )
        p["newest_source"] = dates[-1][:7] if dates else None
        c = point(f["geometry"])
        slug = re.sub(r"[^a-z0-9]+", "-", p["name"].lower()).strip("-")[:48]
        p["link_id"] = f"{slug}-{hashlib.md5(f'{c.y:.4f},{c.x:.4f}'.encode()).hexdigest()[:5]}"
        p["contacts"] = contacts(p)


# ------------------------------------------- OSM buildings and tagged places ----
FOOD = {"restaurant", "cafe", "fast_food", "bar", "pub", "ice_cream", "food_court", "biergarten"}


def building_features(region: str) -> list:
    """Named buildings whose entrances say whether a wheelchair can use them (OSM)."""
    f = PROCESSED / region / "osm_entrances.entities.parquet"
    if not f.exists():
        return []
    b = gpd.read_parquet(f)
    out = []
    for r in b.itertuples():
        total = r.entrances_yes + r.entrances_limited + r.entrances_no
        if not total:
            continue
        if r.entrances_yes:
            rating, text = (
                "partial",
                (
                    f"{r.entrances_yes} of {total} mapped entrance{'s' if total > 1 else ''} "
                    "wheelchair accessible (OpenStreetMap); restrooms and inside not recorded."
                ),
            )
        elif r.entrances_limited:
            rating, text = (
                "partial",
                f"{r.entrances_limited} of {total} mapped entrances partly wheelchair accessible "
                "(OpenStreetMap).",
            )
        else:
            rating, text = (
                "not_accessible",
                (
                    f"None of the {total} mapped entrances is wheelchair accessible "
                    "(OpenStreetMap); other entrances may not be mapped."
                ),
            )
        out.append(
            {
                "geometry": r.geometry.representative_point(),
                "properties": {
                    "name": r.name,
                    "layer": "building",
                    "access_rating": rating,
                    "summary_text": text,
                    "facts": [
                        {
                            "attribute": "Accessible entrance",
                            "value": "yes" if r.entrances_yes else "no",
                            "detail": f"{r.entrances_yes} yes, {r.entrances_limited} limited, "
                            f"{r.entrances_no} no of {total} mapped entrances",
                            "quote": "",
                            "source": f"https://www.openstreetmap.org/{r.entity_id[4:]}",
                            "date": TODAY[:7],
                        }
                    ],
                    "matched_to": f"{r.entity_id} ({r.name})",
                    "region": region,
                },
            }
        )
    return out


def tagged_poi_features(region: str, taken: set) -> list:
    """Restaurants, cafes, shops, libraries, hotels... that carry an OSM wheelchair tag."""
    e = gpd.read_parquet(PROCESSED / region / "osm.entities.parquet")
    e = e[e.entity_type == "poi"]
    out = []
    for r in e.itertuples():
        t = json.loads(r.tags)
        w = t.get("wheelchair")
        if not w or not r.name or r.entity_id in taken or t.get("amenity") == "toilets":
            continue
        a, tour = t.get("amenity"), t.get("tourism")
        layer = (
            "food_drink"
            if a in FOOD
            else "lodging"
            if tour in ("hotel", "motel", "guest_house")
            else "culture"
            if tour in ("museum", "attraction", "gallery") or a in ("theatre", "arts_centre")
            else "building"
            if a in ("library", "townhall", "community_centre", "place_of_worship")
            or t.get("building") in ("university", "college", "civic")
            else "service"
        )
        rating = osm_rating(t)
        words = {
            "accessible": "wheelchair accessible",
            "partial": "partly wheelchair accessible",
            "not_accessible": "not wheelchair accessible",
        }.get(rating, "accessibility unknown")
        extra = "; accessible toilet" if t.get("toilets:wheelchair") == "yes" else ""
        out.append(
            {
                "geometry": point(r.geometry),
                "properties": {
                    "name": r.name,
                    "layer": layer,
                    "access_rating": rating,
                    "summary_text": f"Tagged {words} on OpenStreetMap{extra}."
                    + (f" Hours {t['opening_hours']}." if t.get("opening_hours") else ""),
                    "facts": [
                        {
                            "attribute": k,
                            "value": t[k],
                            "detail": "",
                            "quote": "",
                            "source": f"https://www.openstreetmap.org/{r.entity_id[4:]}",
                            "date": "",
                        }
                        for k in (
                            "wheelchair",
                            "wheelchair:description",
                            "toilets:wheelchair",
                            "entrance:wheelchair",
                            "opening_hours",
                            "phone",
                            "website",
                        )
                        if k in t
                    ],
                    "matched_to": f"{r.entity_id} ({r.name})",
                    "region": region,
                },
            }
        )
    return out


# ------------------------------------------------------------ getting there ----
# Nearby conditions around each place, from data already collected. These are counts within a
# radius, not a route: they tell a wheelchair user what to expect near the door.
NEAR_M = 150  # about 500 feet
STEEP = 8.33  # ADA maximum ramp running slope, percent


def _metric(gdf):
    return gdf.to_crs(METRIC) if gdf.crs else gdf.set_crs(WGS84).to_crs(METRIC)


def boardable_stops(region: str) -> dict | None:
    """The bus stops the transit agency marks for wheelchair boarding (GTFS wheelchair_boarding = 1), for the route
    panel's "Bus stop" start. None for a city without a feed or without a single marked stop. Stops coded 0 (no
    information) or 2 are left out: the route panel only offers a stop the agency itself says can be boarded."""
    feeds = sorted((PROCESSED / region).glob("gtfs_*.obs.parquet"))
    if not feeds:
        return None
    o = pd.read_parquet(feeds[0])
    o = o[(o["attribute"] == "wheelchair_boarding") & (o["value"].astype(str) == "1")].dropna(subset=["lat", "lon"])
    if o.empty:
        return None
    seen, stops = set(), []
    for r in o.sort_values(["name", "lat", "lon"]).itertuples():
        k = (r.name, round(float(r.lat), 5), round(float(r.lon), 5))
        if k not in seen:
            seen.add(k)
            stops.append({"name": _stop(str(r.name)), "lat": k[1], "lon": k[2]})
    day = str(o["observed_at"].iloc[0])
    return {
        "source": str(o["source"].iloc[0]),
        "feed_date": f"{day[:4]}-{day[4:6]}-{day[6:8]}" if len(day) == 8 and day.isdigit() else day[:10],
        "stops": stops,
    }


def _transit_stops(d: Path):
    """(stops in metres, feed name) from the city's GTFS feed, or (None, "") for a city without one."""
    feeds = sorted(d.glob("gtfs_*.entities.parquet"))
    if not feeds:
        return None, ""
    s = gpd.read_parquet(feeds[0])
    if "geometry" not in s or s.geometry.isna().all():
        s = gpd.GeoDataFrame(
            s, geometry=gpd.points_from_xy(s.stop_lon.astype(float), s.stop_lat.astype(float)), crs=WGS84
        )
    return _metric(s), feeds[0].name.split(".")[0]


def getting_there_layers(region: str) -> dict:
    d, L = PROCESSED / region, {}
    stops, feed = _transit_stops(d)  # a city without a transit feed simply has no stop line
    if stops is not None:
        L["stops"] = stops[["stop_name", "wheelchair_boarding", "geometry"]]
        L["feed"] = feed
    if (d / "slope_3dep_local.entities.parquet").exists():  # no elevation data: say nothing about slope
        sl = gpd.read_parquet(d / "slope_3dep_local.entities.parquet")
        L["steep"] = _metric(sl[sl.max_grade > STEEP][["max_grade", "geometry"]])
    net = gpd.read_parquet(d / "osm.entities.parquet")
    net = net[net.entity_type == "path_segment"]
    steps = [net[net.tags.str.contains('"highway": "steps"')][["geometry"]]]
    if (d / "cagis_public_steps.entities.parquet").exists():
        steps.append(gpd.read_parquet(d / "cagis_public_steps.entities.parquet")[["geometry"]])
    net_all = gpd.read_parquet(d / "osm.entities.parquet")
    xs = net_all[net_all.entity_type.isin(["crossing", "kerb", "path_segment"])]
    snd = xs.tags.str.contains('"traffic_signals:sound": "yes"') | xs.tags.str.contains(
        '"traffic_signals:vibration": "yes"'
    )
    L["aps"] = _metric(xs[snd][["geometry"]])
    L["tactile"] = _metric(xs[xs.tags.str.contains('"tactile_paving": "yes"')][["geometry"]])
    L["stairs"] = _metric(gpd.GeoDataFrame(pd.concat(steps, ignore_index=True), crs=WGS84))
    if (d / "cagis_curb_ramps.entities.parquet").exists():
        r = gpd.read_parquet(d / "cagis_curb_ramps.entities.parquet")
        L["ramps"] = _metric(gpd.GeoDataFrame(geometry=r.geometry.representative_point(), crs=r.crs))
    if (d / "cincy_311.entities.parquet").exists():
        i = gpd.read_parquet(d / "cincy_311.entities.parquet")
        since = (pd.Timestamp(TODAY) - pd.Timedelta(days=365)).strftime("%Y-%m-%d")
        i = i[i.date_created.astype(str) >= since]
        L["reports"] = _metric(i[["sr_type_desc", "sr_status_flag", "geometry"]])
    return L


def add_getting_there(feats: list, region: str) -> None:
    L = getting_there_layers(region)
    for f in feats:
        p = f["properties"]
        if p["layer"] == "trail":
            continue
        here = gpd.GeoSeries([point(f["geometry"])], crs=WGS84).to_crs(METRIC).iloc[0]
        zone = here.buffer(NEAR_M)
        g = {}
        st = L.get("stops")
        idx = list(st.sindex.query(here.buffer(800))) if st is not None else []
        if idx:
            c = st.iloc[idx]
            dist = c.distance(here)
            best = c.iloc[dist.argmin()]
            g["bus_stop"] = {
                "name": _stop(best.stop_name),
                "metres": round(float(dist.min())),
                "boarding": str(best.wheelchair_boarding),
            }
        if "steep" in L:
            steep = L["steep"].iloc[list(L["steep"].sindex.query(zone, predicate="intersects"))]
            g["steep_sections"] = len(steep)
            g["steepest_pct"] = round(float(steep.max_grade.max()), 1) if len(steep) else None
        g["stairs"] = len(list(L["stairs"].sindex.query(zone, predicate="intersects")))
        if "ramps" in L:
            g["curb_ramps"] = len(list(L["ramps"].sindex.query(zone, predicate="intersects")))
        g["accessible_signals"] = len(list(L["aps"].sindex.query(zone, predicate="intersects")))
        g["tactile_paving"] = len(list(L["tactile"].sindex.query(zone, predicate="intersects")))
        if "reports" in L:
            rep = L["reports"].iloc[list(L["reports"].sindex.query(zone, predicate="intersects"))]
            g["reports_12m"] = len(rep)
            g["reports_open"] = int((rep.sr_status_flag == "OPEN").sum())
        parts = []
        if "bus_stop" in g:
            b = g["bus_stop"]
            ft = round(b["metres"] * 3.28084 / 50) * 50
            note = (
                " (feed marks wheelchair boarding)"
                if b["boarding"] == "1"
                else " (2019 schedule data, no accessibility field)"
                if L["feed"] == "gtfs_bcrta"
                else ""
            )
            parts.append(f"nearest bus stop {b['name']}, about {ft} ft{note}")
        elif "stops" in L:
            parts.append("no bus stop within half a mile")
        if "steep_sections" not in g:
            pass
        elif g["steep_sections"]:
            parts.append(
                f"{g['steep_sections']} path section{'s' if g['steep_sections'] > 1 else ''} steeper than "
                f"8.33% within 500 ft (steepest {g['steepest_pct']}%, estimated from elevation data)"
            )
        else:
            parts.append("no path section steeper than 8.33% within 500 ft (estimated from elevation data)")
        if g["stairs"]:
            parts.append(f"{g['stairs']} mapped stairway{'s' if g['stairs'] > 1 else ''} within 500 ft")
        if "curb_ramps" in g:
            parts.append(
                f"{g['curb_ramps']} city-mapped curb ramp{'s' if g['curb_ramps'] != 1 else ''} within 500 ft"
            )
        if g.get("reports_12m"):
            parts.append(
                f"{g['reports_12m']} sidewalk or curb problem report{'s' if g['reports_12m'] > 1 else ''} "
                f"to 311 nearby in the past year ({g['reports_open']} still open)"
            )
        if parts:
            g["text"] = "Getting there: " + "; ".join(parts) + "."
        if "stops" not in L:
            g["transit_data"] = False  # tells the pages not to claim "no bus stop nearby"
        p["getting_there"] = g


# ---------------------------------------------------------------- arrival ----
# A short description in words of how to reach the door, for people who cannot see the map.
# Computed from mapped entrances, bus stops and the venue's own entrance text; never a route.
COMPASS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]
DOORS = {
    "automatic": "automatic door",
    "sliding": "sliding door",
    "revolving": "revolving door",
    "hinged": "hinged door",
    "swinging": "hinged door",
    "no": "open doorway",
}


def _towards(a, b) -> str:
    """8-point compass direction from point a to point b (metric CRS)."""
    ang = (math.degrees(math.atan2(b.x - a.x, b.y - a.y)) + 360) % 360
    return COMPASS[round(ang / 45) % 8]


def _stop(name: str) -> str:
    """CENTRAL PKWY & EZZARD CHARLES DR -> Central Pkwy & Ezzard Charles Dr."""
    return string.capwords(name) if name.isupper() else name


def _feet(m: float) -> str:
    return f"about {max(50, round(m * 3.28084 / 50) * 50)} feet"


def add_arrival(feats: list, region: str) -> None:
    d = PROCESSED / region
    e = gpd.read_parquet(d / "osm.entities.parquet")
    ent = e[e.entity_type == "entrance"].copy()
    ent["t"] = ent.tags.map(json.loads)
    ent["wc"] = ent.t.map(lambda t: (t.get("wheelchair") or "").split(";")[-1])
    ent = _metric(ent[ent.wc.isin(["yes", "designated", "limited", "no"])])
    bld = d / "osm_entrances.entities.parquet"
    bld = _metric(gpd.read_parquet(bld)) if bld.exists() else None
    stops, _ = _transit_stops(d)
    for f in feats:
        p = f["properties"]
        if p["layer"] in ("trail", "restroom", "event"):
            continue
        here = gpd.GeoSeries([point(f["geometry"])], crs=WGS84).to_crs(METRIC).iloc[0]
        centre, mine = here, None
        if bld is not None:
            oid = p.get("matched_to", "").split(" ")[0]
            hit = bld[bld.entity_id == oid]
            if hit.empty:
                hit = bld[bld.contains(here)]
            if not hit.empty:
                centre, mine = hit.geometry.iloc[0].centroid, set(json.loads(hit.entrance_ids.iloc[0]))
        near = ent[ent.entity_id.isin(mine)] if mine else ent.iloc[list(ent.sindex.query(here.buffer(80)))]
        parts, door_pt = [], None
        ok = near[near.wc.isin(["yes", "designated"])]
        if len(ok):
            best = ok.iloc[ok.distance(here).argmin()]
            door_pt = best.geometry
            t = best.t
            bits = []
            if centre.distance(door_pt) > 8:
                bits.append(f"on the {_towards(centre, door_pt)} side")
            if t.get("addr:street"):
                bits.append(f"on {t['addr:street']}")
            what = t.get("name") or ("main entrance" if t.get("entrance") == "main" else "entrance")
            door = DOORS.get(t.get("door", ""))
            parts.append(
                f"A wheelchair-accessible {what} is mapped "
                + " ".join(bits)
                + (f", {door}" if door else "")
                + "."
            )
            if len(ok) > 1:
                parts.append(f"{len(ok)} accessible entrances are mapped in all.")
            mains = near[(near.t.map(lambda x: x.get("entrance")) == "main") & (near.wc == "no")]
            if len(mains):
                parts.append("The main entrance is mapped as not accessible; use the accessible one.")
        elif len(near[near.wc == "no"]):
            parts.append(
                f"{len(near)} nearby entrance{'s are' if len(near) > 1 else ' is'} mapped as not "
                "wheelchair accessible; no accessible entrance is mapped. Call ahead."
            )
        said = [x for x in p.get("facts", []) if x["attribute"] == "Step-free entrance" and x.get("detail")]
        if said:
            parts.append(f"The venue says: {said[0]['detail']}.")
        target = door_pt or here
        idx = list(stops.sindex.query(target.buffer(800))) if stops is not None else []
        if idx:
            c = stops.iloc[idx]
            dist = c.distance(target)
            st = c.iloc[dist.argmin()]
            parts.append(
                f"From the {_stop(st.stop_name)} bus stop, "
                f"the {'accessible entrance' if door_pt is not None else 'place'} is {_feet(dist.min())} "
                f"to the {_towards(st.geometry, target)}, in a straight line."
            )
            rt = _route(region, st.geometry, target)
            if rt:
                rt["from"] = f"the {_stop(st.stop_name)} bus stop"
                rt["to"] = "the accessible entrance" if door_pt is not None else p["name"]
                if door_pt is None:  # the route ends at the building's map point, not at a known door
                    rt["directions"].append(
                        "The route ends at the building's mapped location; no accessible door is mapped"
                        + (", so use the entrance the venue describes above." if said else ".")
                    )
                p.setdefault("getting_there", {})["route"] = rt
                n = rt["steep_sections"]
                steep = f" with {n} short steep section{'s' if n > 1 else ''}" if n else ""
                parts.append(
                    f"A step-free route from that stop is about {rt['length_feet']:,} feet{steep} "
                    "(directions in Details)."
                )
            elif _route_available(region):
                parts.append("No step-free route from that stop was found in the map data; call ahead.")
        if not parts:
            continue
        p.setdefault("getting_there", {})["arrival"] = " ".join(parts)


def _route_available(region: str) -> bool:
    return (PROCESSED / region / "walk_edges.parquet").exists()


def _route(region: str, start, end) -> dict | None:
    """Step-free route between two metric points (None when routing data is missing or no route)."""
    if not _route_available(region):
        return None
    from .routing import route

    a, b = gpd.GeoSeries([start, end], crs=METRIC).to_crs(WGS84)
    r = route(region, a.y, a.x, b.y, b.x)
    if not r:
        return None
    bl = route(region, a.y, a.x, b.y, b.x, profile="blind")
    keep = (
        "length_feet",
        "crossings_text",
        "steps",
        "steep_sections",
        "raised_kerbs",
        "road_without_sidewalk_feet",
        "directions",
        "compared_with_shortest",
        "line",
    )
    out = {k: r[k] for k in keep}
    if bl and bl["line"] != r["line"]:  # a route with safer crossings, for blind and low-vision travellers
        out["blind"] = {k: bl[k] for k in keep}
    return out


# ------------------------------------------- posters that mark accessible entrances ----
def poster_entrance_features(region: str, g, feats: list, review: list) -> list:
    """Buildings a poster/map marks with an accessible-entrance symbol (e.g. Miami's 2023 parking map).
    Adds the poster as a second source on buildings already shown; adds the others as new points."""
    by_name = {}
    for f in feats:
        if f["properties"]["layer"] not in ("restroom", "event"):
            by_name.setdefault(f["properties"]["name"], f)
    new = []
    for path in sorted((ROOT / "data/manual/posters").glob("*/extraction.json")):
        poster = json.loads(path.read_text())
        if poster.get("region") != region or not poster.get("accessible_entrance_buildings"):
            continue
        label = poster.get("short_name") or poster["poster"]
        when = re.search(r"(20\d\d)-(\d\d)", poster.get("revision", ""))
        fact = {
            "attribute": "Accessible entrance",
            "value": "yes",
            "detail": f"marked as an ADA accessible entrance on the {label}",
            "quote": "",
            "source": poster["pdf_url"],
            "date": f"{when.group(1)}-{when.group(2)}" if when else "",
        }
        for b in poster["accessible_entrance_buildings"]:
            if b["name"] in by_name:
                by_name[b["name"]]["properties"]["facts"].append(dict(fact))
                continue
            hit = lookup(g, b["name"])
            if hit is None or not area(region).contains(point(hit.geometry)):
                review.append(
                    {"region": region, "item": b["name"], "kind": "poster entrance", "reason": "not found"}
                )
                continue
            new.append(
                {
                    "geometry": point(hit.geometry),
                    "properties": {
                        "name": b["name"],
                        "layer": "building",
                        "access_rating": "partial",
                        "summary_text": f"An accessible entrance is marked on the {label}; "
                        "restrooms and inside not recorded.",
                        "facts": [dict(fact)],
                        "matched_to": f"{hit.entity_id} ({hit.name})",
                        "region": region,
                    },
                }
            )
            by_name[b["name"]] = new[-1]
    return new


# ------------------------------------------------------ directory listings ----
LISTED_TEXT = "Listed as wheelchair accessible by Enjoy Oxford (self-reported; no detail)."


def listing_features(region: str, feats: list, review: list) -> list:
    """Restaurants a visitor-bureau directory tags 'Wheelchair Accessible' (self-reported, no detail).
    Placed by street address; joined to a food place already on the map when one is within 60 m."""
    f = ROOT / "data/extracted/oxford_restaurants.jsonl"
    if region != "oxford" or not f.exists():
        return []
    food = [x for x in feats if x["properties"]["layer"] == "food_drink"]
    food_pts = gpd.GeoSeries([point(x["geometry"]) for x in food], crs=WGS84).to_crs(METRIC) if food else None
    out = []
    for line in f.read_text().splitlines():
        r = json.loads(line)
        if not r["wheelchair_tag"] or not r.get("address"):
            continue
        addr = re.sub(r"[\u200b\ufeff]", "", r["address"]).strip()
        xy = census_geocode(f"{addr}, Oxford, OH 45056")
        if not xy:
            review.append(
                {
                    "region": region,
                    "item": r["name"],
                    "kind": "listing",
                    "reason": f"address not found: {addr}",
                }
            )
            continue
        from shapely.geometry import Point

        here = gpd.GeoSeries([Point(*xy)], crs=WGS84).to_crs(METRIC).iloc[0]
        fact = {
            "attribute": "Listed wheelchair accessible",
            "value": "yes",
            "detail": "Enjoy Oxford directory tag (self-reported); no detail on entrance or restroom",
            "quote": r["quote"],
            "source": r["url"],
            "date": (r.get("listing_date") or "")[:7],
        }
        key = re.sub(r"[^a-z0-9]", "", r["name"].lower())[:6]
        near = None
        if food_pts is not None:
            d = food_pts.distance(here)
            for i in d[d < 60].sort_values().index:
                if key and key in re.sub(r"[^a-z0-9]", "", food[i]["properties"]["name"].lower()):
                    near = food[i]
                    break
        if near is not None:
            near["properties"]["facts"].append(fact)
            continue
        out.append(
            {
                "geometry": Point(*xy),
                "properties": {
                    "name": r["name"],
                    "layer": "food_drink",
                    "access_rating": "partial",
                    "summary_text": f"{LISTED_TEXT} {addr}.",
                    "facts": [fact],
                    "matched_to": f"listing:{r['url']} ({r['name']})",
                    "region": region,
                },
            }
        )
    return out


# ------------------------------------------------- address, phone, website, hours ----
NAME_STOP = {
    "the",
    "of",
    "and",
    "at",
    "a",
    "cincinnati",
    "oxford",
    "ohio",
    "oh",
    "inc",
    "llc",
    "co",
    "center",
    "hall",
    "park",
    "saint",
    "st",
    "cafe",
    "building",
    "company",
    "restroom",
    "near",
}


def _name_words(s: str) -> set[str]:
    return {
        w[:5]
        for w in re.findall(r"[a-z0-9]+", s.lower().replace("’", "'"))
        if w not in NAME_STOP and len(w) > 2
    }


def add_details(feats: list, region: str) -> None:
    """Address, phone, website and opening hours for each place, from its own OSM tags first and
    otherwise from the nearest Overture place (within 60 m) that shares a distinctive name word.
    Both sources are openly licensed (ODbL / CDLA), so these can be published."""
    d = PROCESSED / region
    tags: dict[str, dict] = {}
    for f in ("osm.entities.parquet", "osm_destinations.entities.parquet", "osm_entrances.entities.parquet"):
        if (d / f).exists():
            x = pd.read_parquet(d / f, columns=["entity_id", "tags"])
            tags.update(
                {e: json.loads(t) for e, t in zip(x.entity_id, x.tags, strict=True) if isinstance(t, str)}
            )
    ov = gpd.read_parquet(d / "overture_places.entities.parquet")
    ov = _metric(ov[["name", "address", "locality", "postcode", "phone", "website", "geometry"]])
    for f in feats:
        p = f["properties"]
        if p["layer"] in ("trail",) or f["geometry"].geom_type != "Point":
            continue
        t = tags.get(p.get("matched_to", "").split(" ")[0], {})
        info, src = {}, {}
        street = " ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street")) if x)
        if street:
            info["address"] = street + (f", {t['addr:city']}" if t.get("addr:city") else "")
            src["address"] = "OpenStreetMap"
        for k, keys in (
            ("phone", ("phone", "contact:phone")),
            ("website", ("website", "contact:website")),
            ("hours", ("opening_hours",)),
        ):
            v = next((t[x] for x in keys if t.get(x)), None)
            if v:
                info[k], src[k] = v, "OpenStreetMap"
        if p["layer"] != "restroom" and not all(k in info for k in ("address", "phone", "website")):
            here = gpd.GeoSeries([point(f["geometry"])], crs=WGS84).to_crs(METRIC).iloc[0]
            near = ov.iloc[list(ov.sindex.query(here.buffer(60)))]
            mine = _name_words(p["name"])
            near = near[[bool(mine & _name_words(str(n))) for n in near.name]] if len(near) else near
            if len(near):
                o = near.iloc[near.distance(here).argmin()]
                if "address" not in info and isinstance(o.address, str):
                    info["address"] = o.address + (f", {o.locality}" if isinstance(o.locality, str) else "")
                    src["address"] = "Overture Maps"
                for k in ("phone", "website"):
                    if k not in info and isinstance(o[k], str) and o[k]:
                        info[k], src[k] = o[k], "Overture Maps"
        if info:
            p["details"] = {**info, "sources": src}
