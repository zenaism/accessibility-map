"""Open city service requests (311) as a small overlay on the walking graph (routing_data_plan.md, phase 6).

The graph file (data/map/routing/<region>.graph.json) is rebuilt every few months, but 311 requests change
daily. So they live in their own file, rebuilt weekly without touching the graph:

  data/map/routing/<region>.hazards.json
    asof         date the 311 data was retrieved
    valid_until  the page ignores the file after this date (a stale "open" report is worse than none)
    graph_id     must equal the "id" of the graph file it was built for
    edges, mult, note   per affected edge (index into the graph's edge columns): price factor and words
    u, v         the same edges as OpenStreetMap node ids, for the Python router

Rules per request type (where it lands, price when new and old, fade speed): config/routing_hazards.yaml.
Only OPEN requests count. A report never bans an edge; it makes it cost more and says why.

Run: python -m atlas.routing_hazards --region cincinnati   (or --all). export_routing.write() calls it too.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.strtree import STRtree

from . import routing, routing_evidence
from .core import PROCESSED, ROOT, config, log, now

M_PER_DEG = 111_320
OUT_DIR = ROOT / "data" / "map" / "routing"


def region_config(region: str) -> dict | None:
    r = config("routing_hazards")["regions"].get(region)
    return r and {**r, "rules": config("routing_hazards")["rules"]}


def rule_for(sr_type, rules: list[dict]) -> dict | None:
    return next((r for r in rules if sr_type in r["types"]), None)


def multiplier(rule: dict, age_days: int) -> float | None:
    """Price of a request of this age: start when new, end once fade_days have passed, None once dropped."""
    if rule["drop_days"] is not None and age_days > rule["drop_days"]:
        return None
    left = max(0.0, 1 - age_days / rule["fade_days"])
    return rule["end"] + (rule["start"] - rule["end"]) * left


def _note(entries: list[tuple[float, str, str]], asof: str) -> str:
    """'open City report as of <date>: hazardous sidewalk, filed <date>' (the two heaviest reports)."""
    top = sorted(entries, key=lambda t: (-t[0], t[2], t[1]))[:2]
    plural = "reports" if len(entries) > 1 else "report"
    return f"open City {plural} as of {asof}: " + "; ".join(
        f"{label}, filed {filed}" for _, label, filed in top
    )


def compute(region: str, today: date, cfg: dict | None = None) -> tuple[list[dict], str] | None:
    """(items, asof), each item {u, v, mult, note} for one graph edge; None when there is no usable source."""
    cfg = cfg or region_config(region)
    if not cfg:
        return None
    tier = routing_evidence.trust_tier(region, cfg["source"])
    strength = routing_evidence.strength(tier)
    path = PROCESSED / region / f"{cfg['source']}.entities.parquet"
    obs = PROCESSED / region / f"{cfg['source']}.obs.parquet"
    if not strength or not path.exists() or not obs.exists():
        return None
    asof = str(pd.read_parquet(obs, columns=["retrieved_at"]).retrieved_at.max())[:10]
    req = pd.read_parquet(path)
    req = req[req[cfg["status_field"]] == "OPEN"].copy()
    req["rule"] = req[cfg["type_field"]].map(lambda t: rule_for(t, cfg["rules"]))
    req = req[req.rule.notna()].copy()
    req["filed"] = pd.to_datetime(req[cfg["date_field"]]).dt.date
    req["age"] = req.filed.map(lambda d: (today - d).days)
    req["mult"] = [multiplier(r, a) for r, a in zip(req.rule, req.age, strict=True)]
    req = req[req.mult.notna() & (req.age >= 0)].copy()
    if req.empty:
        return [], asof

    g, nodes, _, lat0 = routing.network(region)
    x = (nodes.set_index("node_id").lon * math.cos(lat0) * M_PER_DEG).to_dict()
    y = (nodes.set_index("node_id").lat * M_PER_DEG).to_dict()
    pairs = [(a, b) for a, b in g.edges()]
    kind = []
    for a, b in pairs:
        e = g[a][b]
        kind.append(
            "crossing" if routing.is_crossing(e) else "road" if e["highway"] in routing.ROADS else "sidewalk"
        )
    kind = np.array(kind)
    segs = shapely.linestrings([[[x[a], y[a]], [x[b], y[b]]] for a, b in pairs])
    trees = {
        k: (STRtree(segs[kind == k]), np.flatnonzero(kind == k)) for k in ("sidewalk", "road", "crossing")
    }
    pts = shapely.points(
        req.longitude.astype(float).values * math.cos(lat0) * M_PER_DEG,
        req.latitude.astype(float).values * M_PER_DEG,
    )

    def nearest(kind_name: str, point):
        tree, ids = trees[kind_name]
        hit = tree.query_nearest(point, max_distance=cfg["radius_m"], all_matches=False)
        return int(ids[hit[0]]) if len(hit) else None

    per_edge: dict[int, list[tuple[float, str, str]]] = {}
    for point, rule, m, filed in zip(pts, req.rule, req.mult, req.filed, strict=True):
        edge = nearest("crossing", point) if rule["target"] == "crossing" else nearest("sidewalk", point)
        if (
            edge is None and rule["target"] == "sidewalk"
        ):  # no sidewalk line mapped: the road centreline stands in
            edge = nearest("road", point)
        if edge is not None:
            per_edge.setdefault(edge, []).append(
                (routing_evidence.weaken(m, strength), rule["label"], str(filed))
            )
    items = []
    for edge, entries in per_edge.items():
        a, b = pairs[edge]
        total = min(cfg["max_multiplier"], math.prod(m for m, _, _ in entries))
        items.append({"u": int(a), "v": int(b), "mult": round(total, 3), "note": _note(entries, asof)})
    return items, asof


def write(region: str, out_dir: Path = OUT_DIR, today: date | None = None) -> dict | None:
    """Write <region>.hazards.json (removing a stale one when the region has no usable source)."""
    from . import export_routing  # late: export_routing imports this module

    path = out_dir / f"{region}.hazards.json"
    cfg = region_config(region)
    got = compute(region, today or date.today(), cfg) if cfg else None
    if got is None:
        path.unlink(missing_ok=True)
        if cfg:
            log.warning("[%s] 311 hazards not used (no data or low trust)", region)
        return None
    items, asof = got
    g, nodes, _, _ = routing.network(region)
    order, index = export_routing.edge_order(g, nodes)
    where = {(a, b): i for i, (a, b) in enumerate(order)} | {(b, a): i for i, (a, b) in enumerate(order)}
    items.sort(key=lambda it: where[(it["u"], it["v"])])
    out = {
        "version": 1,
        "region": region,
        "asof": asof,
        "built": (today or date.today()).isoformat(),
        "valid_until": (date.fromisoformat(asof) + timedelta(days=cfg["valid_days"])).isoformat(),
        "graph_id": export_routing.graph_id([index[a] for a, _ in order], [index[b] for _, b in order]),
        "graph": {"nodes": len(nodes), "edges": len(order)},
        "edges": [where[(it["u"], it["v"])] for it in items],
        "mult": [it["mult"] for it in items],
        "note": [it["note"] for it in items],
        "u": [it["u"] for it in items],
        "v": [it["v"] for it in items],
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, separators=(",", ":")))
    info = {
        "built": now(),
        "path": str(path),
        "asof": asof,
        "edges": len(items),
        "bytes": path.stat().st_size,
        "heaviest": max((it["mult"] for it in items), default=1.0),
    }
    log.info("[%s] hazards: %s", region, info)
    return info


def load(region: str, today: date | None = None, out_dir: Path = OUT_DIR) -> dict | None:
    """The overlay for the Python router ({"mult": {(u, v): m}, "note": {(u, v): text}, "asof"}), or None when
    the file is missing or expired."""
    path = out_dir / f"{region}.hazards.json"
    if not path.exists():
        return None
    h = json.loads(path.read_text())
    if date.fromisoformat(h["valid_until"]) < (today or date.today()):
        return None
    mult, note = {}, {}
    for u, v, m, text in zip(h["u"], h["v"], h["mult"], h["note"], strict=True):
        mult[(u, v)] = mult[(v, u)] = m
        note[(u, v)] = note[(v, u)] = text
    return {"mult": mult, "note": note, "asof": h["asof"]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--region")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    regions = list(config("routing_hazards")["regions"]) if a.all else [a.region or "cincinnati"]
    for r in regions:
        print(r, json.dumps(write(r), indent=1))


if __name__ == "__main__":
    main()
