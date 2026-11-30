"""Build the "all places" vector tiles for one region: data/map/tiles/<region>_places.pmtiles.

    python scripts/make_place_tiles.py cincinnati

Reads the cached Overture places file (data/raw/overture/<release>_<region>.parquet, made by `atlas fetch overture_places`),
keeps open, confident places inside the region, and packs them with tippecanoe (brew install tippecanoe) into one PMTiles
file, plus a small name index (<region>_places.json) the map searches. The map reads it with HTTP range requests, so nothing is loaded until you zoom in. Overture places carry no
accessibility facts: the layer is background context, and the atlas places drawn on top keep their ratings (D-128).
"""

from __future__ import annotations

import json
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


def release() -> str:
    return yaml.safe_load((ROOT / "config" / "sources.yaml").read_text())["overture_places"]["release"]


yield_index: list = []


def features(region: str):
    poly = area(region)
    src = RAW / "overture" / f"{release()}_{region}.parquet"
    if not src.exists():
        sys.exit(f"{src} is missing: run `atlas fetch overture_places --region {region}` first")
    rows = duckdb.connect().sql(
        f"""SELECT id, name, category, address, wkb FROM '{src}'
            WHERE name IS NOT NULL AND confidence >= {MIN_CONFIDENCE}
              AND coalesce(operating_status, 'open') NOT IN {CLOSED}"""
    ).fetchall()
    for pid, name, cat, addr, w in rows:
        pt = wkb.loads(bytes(w))
        if not poly.contains(pt):
            continue
        yield_index.append([name, cat or "", addr or "", round(pt.y, 5), round(pt.x, 5), pid.replace("-", "")[:12]])
        props = {"i": pid, "n": name, "c": cat or ""}
        if addr:
            props["a"] = addr
        yield {"type": "Feature", "geometry": mapping(pt), "properties": props}


def main(region: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{region}_places.pmtiles"
    with tempfile.TemporaryDirectory() as tmp:
        nd = Path(tmp) / "places.ndjson"
        n = 0
        with nd.open("w") as f:
            for ft in features(region):
                f.write(json.dumps(ft, separators=(",", ":")) + "\n")
                n += 1
        # points only: keep every point at zoom 14 and deeper, thin the dense centre at lower zooms, never merge names
        subprocess.run(
            ["tippecanoe", "-o", str(out), "-f", "-l", "places", "-Z10", "-z16", "--read-parallel",
             "--drop-densest-as-needed", "--extend-zooms-if-still-dropping", "--maximum-tile-bytes=300000", str(nd)],
            check=True,
        )
    cats = sorted({r[1] for r in yield_index})
    ci = {c: i for i, c in enumerate(cats)}
    idx = OUT / f"{region}_places.json"
    idx.write_text(json.dumps({"c": cats, "r": [[r[0], ci[r[1]], r[2], r[3], r[4], r[5]] for r in yield_index]}, separators=(",", ":"), ensure_ascii=False))
    print(f"{region}: search index {idx.relative_to(ROOT)} ({idx.stat().st_size / 1e6:.1f} MB)")
    print(f"{region}: {n:,} places -> {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cincinnati")
