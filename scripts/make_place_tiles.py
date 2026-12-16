"""Build the "all places" vector tiles for one region: data/map/tiles/<region>_places.pmtiles.

    python scripts/make_place_tiles.py cincinnati

Reads the cached Overture places file (data/raw/overture/<release>_<region>.parquet, made by `atlas fetch overture_places`),
keeps open, confident places inside the region, and packs them with tippecanoe (brew install tippecanoe) into one PMTiles
file, plus a small name index (<region>_places.json) the map searches. The map reads it with HTTP range requests, so nothing is loaded until you zoom in. Overture places carry no
accessibility facts: the layer is background context, and the atlas places drawn on top keep their ratings (D-128).

    python scripts/make_place_tiles.py cincinnati --v2

writes data/map/tiles/<region>_places_v2.pmtiles for the vector map (D-151) and leaves the first file alone. Every place
gets a tier that decides the zoom at which it first appears, so the map fills in step by step and nothing is thinned at random:
tier 1 landmarks (hospital, library, museum, campus, station, park ...) from zoom 13, tier 2 places people visit (food, shops,
arts, lodging, sport, health, education, civic, transport) from zoom 15, tier 3 everything else (offices, services) from
zoom 16 in the file and zoom 17 on the map. Inside a tier the more confident place wins the space for its name.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb
import yaml
from shapely import wkb
from shapely.geometry import mapping

from atlas.core import RAW, ROOT, area

MIN_CONFIDENCE = 0.5
CLOSED = ("permanently_closed", "temporarily_closed")
OUT = ROOT / "data" / "map" / "tiles"
# --v2: which places show first. The kind comes from Overture's own category and the top of its hierarchy.
LANDMARK = re.compile(
    r"hospital|museum|college|university|library|stadium|arena|train_station|bus_station|airport|city_hall|town_hall"
    r"|courthouse|post_office|park$|theatre|theater|performing_arts"
)
VISIT = {
    "food_and_drink", "shopping", "arts_and_entertainment", "lodging", "sports_and_recreation", "cultural_and_historic",
    "community_and_government", "education", "health_care", "travel_and_transportation",
}  # fmt: skip
TILE_ZOOM = {1: 13, 2: 15, 3: 16}  # the first zoom whose tiles carry the tier (the map shows tier 3 from zoom 17)


def tier(category: str | None, hierarchy: str | None) -> int:
    if LANDMARK.search(category or ""):
        return 1
    return 2 if (hierarchy or "").split(">")[0] in VISIT else 3


def release() -> str:
    return yaml.safe_load((ROOT / "config" / "sources.yaml").read_text())["overture_places"]["release"]


yield_index: list = []


def features(region: str, v2: bool = False):
    poly = area(region)
    src = RAW / "overture" / f"{release()}_{region}.parquet"
    if not src.exists():
        sys.exit(f"{src} is missing: run `atlas fetch overture_places --region {region}` first")
    rows = duckdb.connect().sql(
        f"""SELECT id, name, category, address, wkb, hierarchy, confidence FROM '{src}'
            WHERE name IS NOT NULL AND confidence >= {MIN_CONFIDENCE}
              AND coalesce(operating_status, 'open') NOT IN {CLOSED}"""
    ).fetchall()
    for pid, name, cat, addr, w, hier, conf in rows:
        pt = wkb.loads(bytes(w))
        if not poly.contains(pt):
            continue
        yield_index.append([name, cat or "", addr or "", round(pt.y, 5), round(pt.x, 5), pid.replace("-", "")[:12]])
        props = {"i": pid, "n": name, "c": cat or ""}
        if addr:
            props["a"] = addr
        if v2:  # the short id the links and the search already use, the tier, and the order inside it (lower is placed first)
            t = tier(cat, hier)
            props.update(i=pid.replace("-", "")[:12], t=t, k=round(t * 10 - (conf or 0) * 5, 2))
            yield {"type": "Feature", "tippecanoe": {"minzoom": TILE_ZOOM[t]}, "geometry": mapping(pt), "properties": props}
            continue
        yield {"type": "Feature", "geometry": mapping(pt), "properties": props}


def main(region: str, v2: bool = False) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / (f"{region}_places_v2.pmtiles" if v2 else f"{region}_places.pmtiles")
    with tempfile.TemporaryDirectory() as tmp:
        nd = Path(tmp) / "places.ndjson"
        n = 0
        tiers = {1: 0, 2: 0, 3: 0}
        with nd.open("w") as f:
            for ft in features(region, v2):
                f.write(json.dumps(ft, separators=(",", ":")) + "\n")
                n += 1
                if v2:
                    tiers[ft["properties"]["t"]] += 1
        if v2:
            # the tier does the thinning: every place of a tier is in every tile from its zoom on, none dropped (-r1)
            cmd = ["-Z13", "-z16", "-r1", "--no-feature-limit", "--no-tile-size-limit", "-q"]
        else:
            # points only: keep every point at zoom 14 and deeper, thin the dense centre at lower zooms, never merge names
            cmd = ["-Z10", "-z16", "--drop-densest-as-needed", "--extend-zooms-if-still-dropping", "--maximum-tile-bytes=300000"]
        subprocess.run(["tippecanoe", "-o", str(out), "-f", "-l", "places", "--read-parallel", *cmd, str(nd)], check=True)
    print(f"{region}: {n:,} places{f', tiers {tiers}' if v2 else ''} -> {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB)")
    idx = OUT / f"{region}_places.json"
    if v2 and idx.exists():  # the search index is the same list for both maps
        return
    cats = sorted({r[1] for r in yield_index})
    ci = {c: i for i, c in enumerate(cats)}
    idx.write_text(json.dumps({"c": cats, "r": [[r[0], ci[r[1]], r[2], r[3], r[4], r[5]] for r in yield_index]}, separators=(",", ":"), ensure_ascii=False))
    print(f"{region}: search index {idx.relative_to(ROOT)} ({idx.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "cincinnati", v2="--v2" in sys.argv)
