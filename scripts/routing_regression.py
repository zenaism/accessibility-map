"""Routing regression check: route a fixed random sample of place pairs and compare with a saved baseline.

Used by every phase of docs/routing_data_plan.md. A rule or data change must not cut routes off
and must not make the typical route much longer.

    PYTHONPATH=src python scripts/routing_regression.py --region cincinnati --save     # write the baseline
    PYTHONPATH=src python scripts/routing_regression.py --region cincinnati --compare  # check against it

Files: report/results/routing_baseline_<region>.json (the saved run) and routing_latest_<region>.json
(written by --compare). Pairs are chosen with a fixed seed from the points in data/map/<region>_atlas.geojson,
so the same places are used every time (until the place list itself changes; the file stores the pairs).

--hazards adds the open 311 reports (data/map/routing/<region>.hazards.json); the saved baseline has none, so
use it to see what the overlay changes, not to replace the baseline.

--compare exits 1 when, for either profile, reachable pairs drop by more than 0.5 percentage points or the
median easiest-route length rises by more than 10%.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
import time

from atlas import routing, routing_hazards
from atlas.core import ROOT

OUT = ROOT / "report" / "results"
PROFILES = ("wheelchair", "blind")
MIN_M, MAX_M = 30, 5000  # straight-line distance between the two places
MAX_DROP_PP = 0.5
MAX_LONGER = 0.10


def places(region: str) -> list[tuple[str, float, float]]:
    """The named places of the region's map, or random points of its walking network when it has no map yet
    (a city can be routed and measured before it has a page)."""
    f = ROOT / "data" / "map" / f"{region}_atlas.geojson"
    if not f.exists():
        _, nodes, _, _ = routing.network(region)
        pool = nodes.sample(min(len(nodes), 4000), random_state=1)
        return [(f"node {int(r.node_id)}", r.lat, r.lon) for r in pool.itertuples()]
    d = json.loads(f.read_text())
    return [
        (f["properties"]["name"], f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0])
        for f in d["features"]
        if f["geometry"]["type"] == "Point" and f["properties"].get("name")
    ]


def choose_pairs(region: str, n: int, seed: int) -> list[dict]:
    pts = places(region)
    lat0 = math.radians(sum(p[1] for p in pts) / len(pts))
    rnd = random.Random(seed)
    out = []
    while len(out) < n:
        a, b = rnd.sample(pts, 2)
        dm = math.hypot((a[2] - b[2]) * math.cos(lat0) * 111320, (a[1] - b[1]) * 111320)
        if MIN_M <= dm <= MAX_M:
            out.append(
                {
                    "from": [a[1], a[2]],
                    "to": [b[1], b[2]],
                    "from_name": a[0],
                    "to_name": b[0],
                    "straight_m": round(dm),
                }
            )
    return out


def run_pair(region: str, pair: dict, profile: str, hazards: dict | None = None) -> dict:
    a, b = pair["from"], pair["to"]
    r = routing.route(region, a[0], a[1], b[0], b[1], profile, hazards=hazards)
    if r is None:
        _, da = routing._snap(region, *a)
        _, db = routing._snap(region, *b)
        return {"ok": False, "why": "too_far" if max(da, db) > 150 else "no_step_free_route"}
    c = r["crossings"]
    return {
        "ok": True,
        "feet": r["length_feet"],
        "shortest_feet": r["shortest"]["length_feet"],
        "stairs_avoided": r["shortest"]["steps"],
        "steep": r["steep_sections"],
        "raised_kerbs": r["raised_kerbs"],
        "crossings": c["total"],
        "crossings_signalled": c["signals"],
        "crossings_unmarked": c["unmarked_or_unknown"],
        "road_no_sidewalk_feet": r["road_without_sidewalk_feet"],
    }


def summarise(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["ok"]]
    n = len(rows)

    def med(key):
        v = [r[key] for r in ok]
        return statistics.median(v) if v else None

    def mean(key):
        v = [r[key] for r in ok]
        return round(statistics.fmean(v), 3) if v else None

    why: dict[str, int] = {}
    for r in rows:
        if not r["ok"]:
            why[r["why"]] = why.get(r["why"], 0) + 1
    return {
        "pairs": n,
        "reachable": len(ok),
        "reachable_pct": round(100 * len(ok) / n, 2) if n else None,
        "not_reachable_reasons": why,
        "median_feet": med("feet"),
        "median_shortest_feet": med("shortest_feet"),
        "mean_detour_feet": round(statistics.fmean(r["feet"] - r["shortest_feet"] for r in ok), 1)
        if ok
        else None,
        "routes_avoiding_stairs": sum(r["stairs_avoided"] > 0 for r in ok),
        "mean_steep_sections": mean("steep"),
        "mean_raised_kerbs": mean("raised_kerbs"),
        "mean_crossings": mean("crossings"),
        "mean_crossings_signalled": mean("crossings_signalled"),
        "mean_crossings_unmarked": mean("crossings_unmarked"),
        "mean_road_no_sidewalk_feet": mean("road_no_sidewalk_feet"),
    }


def measure(region: str, pairs: list[dict], hazards: dict | None = None) -> dict:
    routing.network(region)  # build once, outside the timer
    t0 = time.time()
    per = {p: [run_pair(region, pair, p, hazards) for pair in pairs] for p in PROFILES}
    return {
        "region": region,
        "seconds": round(time.time() - t0, 1),
        "summary": {p: summarise(per[p]) for p in PROFILES},
        "pairs": [{**pair, **{p: per[p][i] for p in PROFILES}} for i, pair in enumerate(pairs)],
    }


def compare(base: dict, new: dict) -> list[str]:
    bad = []
    for p in PROFILES:
        b, n = base["summary"][p], new["summary"][p]
        drop = b["reachable_pct"] - n["reachable_pct"]
        if drop > MAX_DROP_PP:
            bad.append(
                f"{p}: reachable pairs fell {drop:.2f} points "
                f"({b['reachable_pct']}% -> {n['reachable_pct']}%)"
            )
        if b["median_feet"] and n["median_feet"] and n["median_feet"] > b["median_feet"] * (1 + MAX_LONGER):
            bad.append(
                f"{p}: median route {b['median_feet']} -> {n['median_feet']} ft (over +{MAX_LONGER:.0%})"
            )
    return bad


def show(label: str, s: dict) -> None:
    print(f"\n{label}")
    for k, v in s.items():
        print(f"  {k:30} {v}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--region", default="cincinnati")
    ap.add_argument("--pairs", type=int, default=500)
    ap.add_argument("--seed", type=int, default=20261129)
    ap.add_argument(
        "--hazards", action="store_true", help="route with the 311 overlay (the baseline has none)"
    )
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--save", action="store_true", help="write the baseline")
    g.add_argument("--compare", action="store_true", help="compare with the saved baseline")
    a = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    base_path = OUT / f"routing_baseline_{a.region}.json"
    if a.compare:
        if not base_path.exists():
            sys.exit(f"no baseline at {base_path}; run with --save first")
        base = json.loads(base_path.read_text())
        pairs = [
            {k: p[k] for k in ("from", "to", "from_name", "to_name", "straight_m")} for p in base["pairs"]
        ]
    else:
        pairs = choose_pairs(a.region, a.pairs, a.seed)

    hazards = routing_hazards.load(a.region) if a.hazards else None
    if a.hazards and not hazards:
        sys.exit(
            f"no usable {a.region}.hazards.json (missing or expired); run python -m atlas.routing_hazards"
        )
    res = measure(a.region, pairs, hazards)
    print(f"{a.region}: {len(pairs)} pairs, {res['seconds']} s")
    for p in PROFILES:
        show(p, res["summary"][p])

    if a.save:
        base_path.write_text(json.dumps(res, indent=1))
        print(f"\nbaseline saved: {base_path}")
        return
    (OUT / f"routing_latest_{a.region}.json").write_text(json.dumps(res, indent=1))
    problems = compare(base, res)
    if problems:
        print("\nREGRESSION")
        for m in problems:
            print("  -", m)
        sys.exit(1)
    print("\nno regression against the baseline")


if __name__ == "__main__":
    main()
