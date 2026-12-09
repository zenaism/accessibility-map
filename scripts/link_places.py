"""Link the city-wide Overture places to what the other sources already know: data/map/tiles/<region>_places_links.json.

    python scripts/link_places.py cincinnati

Two kinds of link, both found automatically (same name and nearby; no hand checking, D-133):
  a  an atlas place (a rated or evidence-backed place) -> the map opens that place, not a second copy, and draws its rating
  w  an OpenStreetMap place with a wheelchair tag that the atlas does not have -> the map shows it with an access rating
     that follows the atlas rule (wheelchair=yes alone is "partial": the rule asks for entry AND restroom stated for "accessible")
Each link carries a confidence: h (within 30 m and the names agree well) or m (within 60 m and most name words agree).
Weaker matches are dropped, so a place with no confident link stays "not known" instead of taking a wrong rating.
The map reads this file when it draws and opens places; the keys are the same short ids the tiles use (D-132).
A third thing rides along (D-152, atlas.web_facts): f, the facts the crawler read on the place's own website, kept only
when they are about physical access. For a place that is already an atlas place they sit under the key "@" + its link id.
To refresh only those after a crawl, without redoing the links: python scripts/link_web_facts.py
"""

from __future__ import annotations

import json
import re
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from atlas import web_facts
from atlas.core import PROCESSED, ROOT, area

OUT = ROOT / "data" / "map" / "tiles"
STOP = {"the", "of", "and", "inc", "llc", "ltd", "co", "corp", "company", "at", "in", "on", "a", "an", "store", "shop"}
RATING_KEY = {"accessible": "yes", "partial": "partial", "not_accessible": "no", "unknown": "unknown"}
WHEELCHAIR_KEY = {"yes": "partial", "designated": "partial", "limited": "partial", "no": "no"}  # the atlas rule, without a restroom fact
KEY_OUT = {"partial": "partial", "no": "no", "yes": "yes", "unknown": "unknown"}
NOT_PLACES = {"restroom", "trail"}  # restrooms are toilets, not businesses; trails are lines


def tokens(name) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", str(name).lower().replace("'", "")) if t not in STOP and len(t) > 1}


def best_match(xy_a: np.ndarray, names_a: list, xy_b: np.ndarray, names_b: list, tree: cKDTree):
    """For each A: (index in B, distance, confidence) of the best Overture place within 60 m that shares name words, else None."""
    out = []
    for i, (p, na) in enumerate(zip(xy_a, names_a, strict=True)):
        ta = tokens(na)
        best = None
        if ta:
            for j in tree.query_ball_point(p, 60):
                tb = tokens(names_b[j])
                if not tb:
                    continue
                score = len(ta & tb) / min(len(ta), len(tb))
                same = len(ta & tb) / len(ta | tb)  # prefers "Target" over "Target Optical" when both are near
                d = float(np.hypot(*(xy_b[j] - p)))
                conf = "h" if (d <= 30 and score >= 0.8) else "m" if score >= 0.6 else None
                if conf and (best is None or (same, -d) > (best[3], -best[1])):
                    best = (j, d, conf, same)
        out.append(best[:3] if best else None)
    return out


def main(region: str) -> None:
    poly = area(region)
    ov = gpd.read_parquet(PROCESSED / region / "overture_places.entities.parquet")
    ov = ov[ov.name.notna() & (ov.confidence >= 0.5) & ~ov.operating_status.isin(["permanently_closed", "temporarily_closed"])]
    ov = ov[ov.within(poly)].copy()
    ov["short"] = ov.entity_id.str.removeprefix("overture:").str.replace("-", "").str[:12]
    ovm = ov.to_crs(32616)
    xy_b = np.c_[ovm.geometry.x, ovm.geometry.y]
    names_b = ov.name.tolist()
    tree = cKDTree(xy_b)
    links: dict[str, dict] = {}

    def put(short: str, entry: dict) -> None:
        old = links.get(short)
        if old is None or (entry["m"] == "h" and old["m"] != "h") or ("a" in entry and "a" not in old):
            links[short] = entry

    # 1. atlas places
    atlas = json.load(open(ROOT / "data" / "map" / f"{region}_atlas.geojson"))["features"]
    ids_by_short = dict(zip(ov.short, ov.entity_id, strict=True))
    atlas_osm: set[str] = set()
    rows = []
    for f in atlas:
        p = f["properties"]
        mt = (p.get("matched_to") or "").split(" ")[0]
        if mt.startswith("osm:"):
            atlas_osm.add(mt.removeprefix("osm:"))
        if p["layer"] in NOT_PLACES or f["geometry"]["type"] != "Point":
            continue
        key = RATING_KEY.get(p["access_rating"], "unknown")
        if mt.startswith("overture:") and mt.removeprefix("overture:").replace("-", "")[:12] in ids_by_short:
            put(mt.removeprefix("overture:").replace("-", "")[:12], {"a": p["link_id"], "k": key, "m": "h"})
            continue
        rows.append((f, key))
    if rows:
        g = gpd.GeoDataFrame(
            {"name": [f["properties"]["name"] for f, _ in rows]},
            geometry=gpd.points_from_xy([f["geometry"]["coordinates"][0] for f, _ in rows], [f["geometry"]["coordinates"][1] for f, _ in rows]),
            crs=4326,
        ).to_crs(32616)
        res = best_match(np.c_[g.geometry.x, g.geometry.y], g.name.tolist(), xy_b, names_b, tree)
        for (f, key), r in zip(rows, res, strict=True):
            if r:
                put(ov.short.iloc[r[0]], {"a": f["properties"]["link_id"], "k": key, "m": r[2]})
    n_atlas = len(links)

    # 2. OpenStreetMap places with a wheelchair tag that the atlas does not have
    parts = []
    for fn in ("osm.entities.parquet", "osm_destinations.entities.parquet"):
        x = gpd.read_parquet(PROCESSED / region / fn)[["entity_id", "name", "tags", "geometry"]]
        parts.append(x)
    osm = pd.concat(parts).drop_duplicates("entity_id")
    osm = osm[osm.name.notna() & osm.geometry.notna() & ~osm.entity_id.str.removeprefix("osm:").isin(atlas_osm)]

    def wc(t):
        try:
            return json.loads(t).get("wheelchair")
        except Exception:
            return None

    osm["wc"] = osm.tags.map(wc)
    osm = osm[osm.wc.isin(WHEELCHAIR_KEY)].to_crs(32616)
    osm = osm[~osm.geometry.is_empty]
    c = osm.geometry.centroid
    res = best_match(np.c_[c.x, c.y], osm.name.tolist(), xy_b, names_b, tree)
    for (_, row), r in zip(osm.iterrows(), res, strict=True):
        short = ov.short.iloc[r[0]] if r else None
        if r and short not in links:
            put(short, {"w": row.wc, "k": WHEELCHAIR_KEY[row.wc], "u": "https://www.openstreetmap.org/" + row.entity_id.removeprefix("osm:"), "n": row["name"], "m": r[2]})
    out = OUT / f"{region}_places_links.json"
    kinds = pd.Series(["a" if "a" in v else "w" for v in links.values()]).value_counts().to_dict()
    conf = pd.Series([v["m"] for v in links.values()]).value_counts().to_dict()
    keys = pd.Series([v["k"] for v in links.values()]).value_counts().to_dict()
    print(f"{region}: {len(links)} links ({kinds}), confidence {conf}, rating {keys}; atlas places linked {n_atlas} of {sum(1 for f in atlas if f['properties']['layer'] not in NOT_PLACES and f['geometry']['type'] == 'Point')}")
    n_web = web_facts.merge(links, region)  # what the crawler read on the places' own websites (D-152), after the counts above
    out.write_text(json.dumps({"v": 1, "links": links}, separators=(",", ":"), ensure_ascii=False))
    print(f"  wrote {out.relative_to(ROOT)} ({out.stat().st_size / 1e3:.0f} kB), {n_web} website facts")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cincinnati")
