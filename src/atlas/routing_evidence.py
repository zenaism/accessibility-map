"""City data the walking router uses besides OpenStreetMap (docs/routing_data_plan.md, phases 2 to 5, 7).

build(region) matches each KERB END of a crossing (a crossing node that also touches a footway or path) to the
region's curb-ramp inventory and writes, in data/processed/<region>/:
  walk_evidence.parquet   one row per kerb end that has a ramp within radius_m:
                          node_id, ramp_dist_m, ramp_cond (compliant / non_compliant / missing / None),
                          ramp_tactile
  walk_evidence.json      what was used: source, trust tier, radius, counts

build_sidewalks(region) does the same for ROAD edges and the city sidewalk polygons, writing
  walk_sidewalks.parquet  edge_row (position in walk_edges.parquet), sw_city (both / one / none / unknown),
                          cover_l, cover_r, city_width_m (only footways whose OSM width tag looks too narrow)
  walk_sidewalks.json     what was used and the numbers

build_steps(region) finds walkable edges that lie along a city stairway line (walk_steps.parquet);
build_barriers(region) puts a price on edges that have a barrier point beside them (walk_barriers.parquet).

build_signals(region) marks crossings that have a city signal point near them:
  walk_signals.parquet    edge_row, signal, audible
  walk_signals.json

routing.network() reads these files; with no config for the region (Oxford) nothing changes.
Only the sources whose trust tier is A or B are used (config/trust.yaml; B counts at half strength).

Run: python -m atlas.routing_evidence --region cincinnati   (or --all). export_routing.write() calls it too.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.strtree import STRtree

from .core import PROCESSED, ROOT, config, log, now

M_PER_DEG = 111_320
LAYERS = ("curb_ramps", "sidewalks", "signals", "steps", "barriers")


def layer_config(region: str, layer: str = "curb_ramps") -> dict | None:
    """Settings of one evidence layer for a region (the layer's shared keys + the region's own), or None."""
    cfg = config("routing_evidence")[layer]
    r = cfg["regions"].get(region)
    return {**{k: v for k, v in cfg.items() if k != "regions"}, **r} if r else None


def trust_tier(region: str, source: str) -> str | None:
    p = ROOT / "data" / "cards" / region / f"{source}.json"
    return json.loads(p.read_text()).get("trust", {}).get("tier") if p.exists() else None


def strength(tier: str | None) -> float:
    """How much of a penalty applies: A full, B half, anything else (or unknown source) none."""
    return {"A": 1.0, "B": 0.5}.get(tier or "", 0.0)


def weaken(factor: float, strength_: float) -> float:
    """Move a factor toward 1 by (1 - strength)."""
    return 1 + (factor - 1) * strength_


def kerb_end_nodes(edges: pd.DataFrame, roads: set[str]) -> set[int]:
    """Nodes where a crossing meets a footway, sidewalk or path: the kerb, where a ramp should be."""
    crossing = (edges.footway == "crossing") | (edges.highway == "crossing")
    walk = edges[~crossing & ~edges.highway.isin(roads) & ~edges.steps.astype(bool)]
    return set(edges.u[crossing]).union(edges.v[crossing]) & (set(walk.u) | set(walk.v))


def _tactile(row, fields: list[str]):
    vals = [str(row[f]).upper() for f in fields if f in row and row[f] is not None and not pd.isna(row[f])]
    return True if "Y" in vals else False if "N" in vals else None


def ramp_evidence(region: str, cfg: dict, ends: pd.DataFrame) -> pd.DataFrame:
    """Nearest city ramp within radius_m of each kerb end. `ends` has node_id, lon, lat."""
    ent = pd.read_parquet(PROCESSED / region / f"{cfg['source']}.entities.parquet")
    geoms = shapely.from_wkb(ent.geometry.values)
    lat0 = math.radians(ends.lat.mean())

    def xy(g):
        return shapely.transform(
            g, lambda a: np.c_[a[:, 0] * math.cos(lat0) * M_PER_DEG, a[:, 1] * M_PER_DEG]
        )

    tree = STRtree(xy(geoms))
    pts = shapely.points(ends.lon.values * math.cos(lat0) * M_PER_DEG, ends.lat.values * M_PER_DEG)
    (qi, ti), dist = tree.query_nearest(
        pts, max_distance=cfg["radius_m"], return_distance=True, all_matches=False
    )
    rows = []
    cond_field, tactile_fields = cfg.get("condition_field"), cfg.get("tactile_fields", [])
    for i, t, d in zip(qi, ti, dist, strict=True):
        rec = ent.iloc[t]
        cond = None
        if cond_field and not pd.isna(rec.get(cond_field)):
            cond = cfg.get("condition_values", {}).get(str(rec[cond_field]).strip().lower())
        rows.append(
            {
                "node_id": int(ends.node_id.iloc[i]),
                "ramp_dist_m": round(float(d), 2),
                "ramp_cond": cond,
                "ramp_tactile": _tactile(rec, tactile_fields),
            }
        )
    cols = ["node_id", "ramp_dist_m", "ramp_cond", "ramp_tactile"]
    return pd.DataFrame(rows, columns=cols)


def build(region: str, out_dir: Path | None = None) -> dict | None:
    """Write walk_evidence.* for the region. Returns the summary, or None when there is nothing to use."""
    from .routing import ROADS  # late: routing imports this module

    out = out_dir or PROCESSED / region
    meta_path, data_path = out / "walk_evidence.json", out / "walk_evidence.parquet"
    cfg = layer_config(region)
    tier = trust_tier(region, cfg["source"]) if cfg else None
    if not cfg or not strength(tier) or not (out / f"{cfg['source']}.entities.parquet").exists():
        for p in (meta_path, data_path):
            p.unlink(missing_ok=True)  # stale evidence must not outlive its source
        if cfg:
            log.warning("[%s] curb ramps not used: source %s tier %s", region, cfg["source"], tier)
        return None
    edges = pd.read_parquet(out / "walk_edges.parquet")
    nodes = pd.read_parquet(out / "walk_nodes.parquet")
    ends = nodes[nodes.node_id.isin(kerb_end_nodes(edges, ROADS))].reset_index(drop=True)
    ev = ramp_evidence(region, cfg, ends)
    ev.to_parquet(data_path, index=False)
    info = {
        "built": now(),
        "source": cfg["source"],
        "tier": tier,
        "radius_m": cfg["radius_m"],
        "kerb_ends": len(ends),
        "with_city_ramp": len(ev),
        "share_with_city_ramp": round(len(ev) / max(1, len(ends)), 3),
        "osm_lowered_ends": int(ends.kerb.isin(["lowered", "flush"]).sum()),
        "osm_lowered_with_city_ramp": int(
            ends.kerb.isin(["lowered", "flush"]).where(ends.node_id.isin(ev.node_id), False).sum()
        ),
        "osm_raised_ends": int((ends.kerb == "raised").sum()),
        "non_compliant": int((ev.ramp_cond == "non_compliant").sum()),
        "missing": int((ev.ramp_cond == "missing").sum()),
        "tactile_yes": int((ev.ramp_tactile == True).sum()),  # noqa: E712
    }
    meta_path.write_text(json.dumps(info, indent=1))
    log.info("[%s] curb ramps: %s", region, info)
    return info


def load(region: str) -> dict | None:
    """What routing.network() needs: {"cfg", "tier", "ramps": DataFrame indexed by node_id}, or None."""
    p = PROCESSED / region / "walk_evidence.json"
    cfg = layer_config(region)
    if not cfg or not p.exists() or not (PROCESSED / region / "walk_evidence.parquet").exists():
        return None
    info = json.loads(p.read_text())
    return {
        "cfg": cfg,
        "tier": info["tier"],
        "info": info,
        "ramps": pd.read_parquet(PROCESSED / region / "walk_evidence.parquet").set_index("node_id"),
    }


# ---------------------------------------------------------------------------------------------- sidewalks


def sidewalk_state(cover_l: float, cover_r: float, min_cover: float, hole: bool) -> str:
    """both / one / none from the share of samples with a city sidewalk beside the road; unknown in a hole."""
    if hole:
        return "unknown"
    n = int(cover_l >= min_cover) + int(cover_r >= min_cover)
    return "both" if n == 2 else "one" if n == 1 else "none"


def _xy(geoms, lat0):
    return shapely.transform(
        geoms, lambda a: np.c_[a[:, 0] * math.cos(lat0) * M_PER_DEG, a[:, 1] * M_PER_DEG]
    )


def sidewalk_coverage(tree, x1, y1, x2, y2, off: float, rad: float, step: float):
    """Per segment: share of samples whose left / right offset point is within rad metres of a polygon."""
    length = np.hypot(x2 - x1, y2 - y1)
    n = np.maximum(1, np.ceil(length / step)).astype(int)
    idx = np.repeat(np.arange(len(x1)), n)
    k = np.concatenate([(np.arange(c) + 0.5) / c for c in n]) if len(n) else np.array([])
    dx, dy = (x2 - x1)[idx], (y2 - y1)[idx]
    norm = np.maximum(1e-6, np.hypot(dx, dy))
    px, py = x1[idx] + dx * k, y1[idx] + dy * k
    out = []
    for sign in (1, -1):
        pts = shapely.points(px + sign * off * -dy / norm, py + sign * off * dx / norm)
        hit = np.zeros(len(pts), bool)
        hit[np.unique(tree.query(pts, predicate="dwithin", distance=rad)[0])] = True
        out.append(np.bincount(idx, weights=hit, minlength=len(x1)) / n)
    return out[0], out[1]


def sidewalk_evidence(region: str, cfg: dict, edges: pd.DataFrame, nodes: pd.DataFrame) -> pd.DataFrame:
    """Row per road edge with a sidewalk verdict, plus city sidewalk width by narrow-tagged footways."""
    from .routing import ROADS, parse_width  # late: routing imports this module

    ent = pd.read_parquet(PROCESSED / region / f"{cfg['source']}.entities.parquet")
    lat0 = math.radians(nodes.lat.mean())
    polys = _xy(shapely.from_wkb(ent.geometry.values), lat0)
    tree = STRtree(polys)
    x = (nodes.set_index("node_id").lon * math.cos(lat0) * M_PER_DEG).to_dict()
    y = (nodes.set_index("node_id").lat * M_PER_DEG).to_dict()

    road = edges[edges.highway.isin(ROADS) & edges.footway.isna()]
    x1, y1 = road.u.map(x).values, road.u.map(y).values
    x2, y2 = road.v.map(x).values, road.v.map(y).values
    cl, cr = sidewalk_coverage(tree, x1, y1, x2, y2, cfg["side_offset_m"], cfg["radius_m"], cfg["step_m"])
    mid = shapely.points((x1 + x2) / 2, (y1 + y2) / 2)
    near = tree.query_nearest(mid, max_distance=cfg["hole_m"], return_distance=False, all_matches=False)
    has_near = np.zeros(len(mid), bool)
    has_near[near[0]] = True
    state = [sidewalk_state(a, b, cfg["min_cover"], not h) for a, b, h in zip(cl, cr, has_near, strict=True)]
    out = pd.DataFrame(
        {
            "edge_row": road.index.values,
            "sw_city": state,
            "cover_l": cl.round(2),
            "cover_r": cr.round(2),
            "city_width_m": np.nan,
        }
    )

    # footways whose OSM width tag says too narrow: how wide are the city polygons beside them?
    w = edges.width.map(parse_width)
    foot = edges[(w < cfg["narrow_width_m"]) & ~edges.highway.isin(ROADS) & (edges.length_m >= 5)]
    rows = []
    for i, e in foot.iterrows():
        line = shapely.linestrings([[x[e.u], y[e.u]], [x[e.v], y[e.v]]])
        band = shapely.buffer(line, 3.0)
        cand = tree.query(band)
        area = float(shapely.area(shapely.intersection(polys[cand], band)).sum()) if len(cand) else 0.0
        rows.append(
            {
                "edge_row": i,
                "sw_city": None,
                "cover_l": np.nan,
                "cover_r": np.nan,
                "city_width_m": round(area / e.length_m, 2),
            }
        )
    return pd.concat([out, pd.DataFrame(rows)], ignore_index=True)


def _sidewalk_agreement(edges: pd.DataFrame, road: pd.DataFrame) -> dict:
    """OSM's own sidewalk tags against the city polygons, for the trust score (see agreement_sidewalks)."""
    tag = edges.sidewalk.reindex(road.edge_row).fillna("").str.lower().values
    backed = road.sw_city.isin(["both", "one"]).values
    yes, no = (tag == "both") | (tag == "yes"), (tag == "no") | (tag == "none")
    return {
        "osm_sidewalk_yes_edges": int(yes.sum()),
        "osm_sidewalk_yes_backed_by_city": int((yes & backed).sum()),
        "osm_sidewalk_no_edges": int(no.sum()),
        "osm_sidewalk_no_but_city_has_one": int((no & backed).sum()),
    }


def build_sidewalks(region: str, out_dir: Path | None = None) -> dict | None:
    out = out_dir or PROCESSED / region
    meta_path, data_path = out / "walk_sidewalks.json", out / "walk_sidewalks.parquet"
    cfg = layer_config(region, "sidewalks")
    tier = trust_tier(region, cfg["source"]) if cfg else None
    if not cfg or not strength(tier) or not (out / f"{cfg['source']}.entities.parquet").exists():
        for p in (meta_path, data_path):
            p.unlink(missing_ok=True)
        if cfg:
            log.warning("[%s] sidewalks not used: source %s tier %s", region, cfg["source"], tier)
        return None
    edges = pd.read_parquet(out / "walk_edges.parquet")
    nodes = pd.read_parquet(out / "walk_nodes.parquet")
    ev = sidewalk_evidence(region, cfg, edges, nodes)
    ev.to_parquet(data_path, index=False)
    road = ev[ev.sw_city.notna()]
    narrow = ev[ev.sw_city.isna()]
    info = {
        "built": now(),
        "source": cfg["source"],
        "tier": tier,
        "edges_in_file": len(edges),
        "road_edges": len(road),
        "states": road.sw_city.value_counts().to_dict(),
        **_sidewalk_agreement(edges, road),
        "narrow_tagged_footways": len(narrow),
        "narrow_but_city_wide": int((narrow.city_width_m >= cfg["wide_city_width_m"]).sum()),
        "settings": {k: cfg[k] for k in ("side_offset_m", "radius_m", "step_m", "min_cover", "hole_m")},
    }
    meta_path.write_text(json.dumps(info, indent=1))
    log.info("[%s] sidewalks: %s", region, info)
    return info


def load_sidewalks(region: str, n_edges: int) -> dict | None:
    """{"cfg", "tier", "state": {edge_row: sw_city}, "width": {edge_row: city_width_m}} or None (None too when
    the file was built for a different walk_edges.parquet)."""
    p = PROCESSED / region / "walk_sidewalks.json"
    cfg = layer_config(region, "sidewalks")
    if not cfg or not p.exists() or not (PROCESSED / region / "walk_sidewalks.parquet").exists():
        return None
    info = json.loads(p.read_text())
    if info["edges_in_file"] != n_edges:
        log.warning(
            "[%s] walk_sidewalks is stale (built for %d edges, now %d); ignored",
            region,
            info["edges_in_file"],
            n_edges,
        )
        return None
    df = pd.read_parquet(PROCESSED / region / "walk_sidewalks.parquet")
    road, narrow = df[df.sw_city.notna()], df[df.sw_city.isna()]
    return {
        "cfg": cfg,
        "tier": info["tier"],
        "info": info,
        "state": dict(zip(road.edge_row, road.sw_city, strict=True)),
        "width": dict(zip(narrow.edge_row, narrow.city_width_m, strict=True)),
    }


# ------------------------------------------------------------------------------------------------- signals


def signal_evidence(region: str, cfg: dict, edges: pd.DataFrame, nodes: pd.DataFrame) -> pd.DataFrame:
    """Row per crossing edge that has a city signal point within radius_m of its midpoint."""
    ent = pd.read_parquet(PROCESSED / region / f"{cfg['source']}.entities.parquet")
    lat0 = math.radians(nodes.lat.mean())
    pts = _xy(shapely.from_wkb(ent.geometry.values), lat0)
    tree = STRtree(pts)
    x = (nodes.set_index("node_id").lon * math.cos(lat0) * M_PER_DEG).to_dict()
    y = (nodes.set_index("node_id").lat * M_PER_DEG).to_dict()
    cr = edges[(edges.footway == "crossing") | (edges.highway == "crossing")]
    mid = shapely.points(((cr.u.map(x) + cr.v.map(x)) / 2).values, ((cr.u.map(y) + cr.v.map(y)) / 2).values)
    qi, ti = tree.query(mid, predicate="dwithin", distance=cfg["radius_m"])
    field, words = cfg.get("audible_field"), [w.lower() for w in cfg.get("audible_contains", [])]
    audible = np.zeros(len(cr), bool)
    if field and field in ent:
        vals = ent[field].astype(str).str.lower().values
        for i, t in zip(qi, ti, strict=True):
            audible[i] |= any(w in vals[t] for w in words)
    hit = np.zeros(len(cr), bool)
    hit[np.unique(qi)] = True
    return pd.DataFrame(
        {"edge_row": cr.index.values[hit], "signal": True, "audible": audible[hit]}
    ).reset_index(drop=True)


def build_signals(region: str, out_dir: Path | None = None) -> dict | None:
    out = out_dir or PROCESSED / region
    meta_path, data_path = out / "walk_signals.json", out / "walk_signals.parquet"
    cfg = layer_config(region, "signals")
    tier = trust_tier(region, cfg["source"]) if cfg else None
    if not cfg or not strength(tier) or not (out / f"{cfg['source']}.entities.parquet").exists():
        for p in (meta_path, data_path):
            p.unlink(missing_ok=True)
        if cfg:
            log.warning("[%s] signals not used: source %s tier %s", region, cfg["source"], tier)
        return None
    edges = pd.read_parquet(out / "walk_edges.parquet")
    nodes = pd.read_parquet(out / "walk_nodes.parquet")
    ev = signal_evidence(region, cfg, edges, nodes)
    ev.to_parquet(data_path, index=False)
    kinds = edges.crossing.reindex(ev.edge_row).fillna("none").value_counts().to_dict()
    is_crossing_edge = (edges.footway == "crossing") | (edges.highway == "crossing")
    osm_signalled = (
        edges.signals.eq(True) | edges.crossing.isin(["traffic_signals", "pedestrian_signals", "controlled"])
    ) & is_crossing_edge
    osm_signalled = osm_signalled[osm_signalled]
    info = {
        "built": now(),
        "source": cfg["source"],
        "tier": tier,
        "edges_in_file": len(edges),
        "crossing_edges": int(((edges.footway == "crossing") | (edges.highway == "crossing")).sum()),
        "with_city_signal": len(ev),
        "audible": int(ev.audible.sum()),
        "osm_signalled_crossings": int(osm_signalled.sum()),
        "osm_signalled_with_city_signal": int(osm_signalled[osm_signalled.index.isin(ev.edge_row)].sum()),
        "osm_kind_of_those": kinds,
        "radius_m": cfg["radius_m"],
    }
    meta_path.write_text(json.dumps(info, indent=1))
    log.info("[%s] signals: %s", region, info)
    return info


def load_signals(region: str, n_edges: int) -> dict | None:
    """{"cfg", "tier", "audible": {edge_row: bool}} or None (None too when built for other walk_edges)."""
    p = PROCESSED / region / "walk_signals.json"
    cfg = layer_config(region, "signals")
    if not cfg or not p.exists() or not (PROCESSED / region / "walk_signals.parquet").exists():
        return None
    info = json.loads(p.read_text())
    if info["edges_in_file"] != n_edges:
        log.warning("[%s] walk_signals is stale; ignored", region)
        return None
    df = pd.read_parquet(PROCESSED / region / "walk_signals.parquet")
    audible = dict(zip(df.edge_row, df.audible, strict=True))
    return {"cfg": cfg, "tier": info["tier"], "info": info, "audible": audible}


# -------------------------------------------------------------------------------------------------- stairs


def steps_evidence(region: str, cfg: dict, edges: pd.DataFrame, nodes: pd.DataFrame) -> pd.DataFrame:
    """Walkable edges (not roads, crossings or stairs already) that lie wholly along a city stairway line."""
    from .routing import ROADS  # late: routing imports this module

    ent = pd.read_parquet(PROCESSED / region / f"{cfg['source']}.entities.parquet")
    lat0 = math.radians(nodes.lat.mean())
    lines = _xy(shapely.from_wkb(ent.geometry.values), lat0)
    x = (nodes.set_index("node_id").lon * math.cos(lat0) * M_PER_DEG).to_dict()
    y = (nodes.set_index("node_id").lat * M_PER_DEG).to_dict()
    walk = (
        ~edges.highway.isin(ROADS)
        & (edges.footway != "crossing")
        & (edges.highway != "crossing")
        & ~edges.steps.astype(bool)
    )
    ux, uy = edges.u.map(x).values, edges.u.map(y).values
    vx, vy = edges.v.map(x).values, edges.v.map(y).values
    segs = shapely.linestrings(np.stack([np.c_[ux, uy], np.c_[vx, vy]], axis=1))
    ei, li = STRtree(lines).query(segs, predicate="dwithin", distance=cfg["radius_m"])
    keep = walk.values[ei]
    ei, li = ei[keep], li[keep]

    def near(px, py):
        return shapely.distance(shapely.points(px[ei], py[ei]), lines[li]) <= cfg["radius_m"]

    ok = near(ux, uy) & near(vx, vy) & near((ux + vx) / 2, (uy + vy) / 2)

    def bearing(g):
        c = np.array(shapely.get_geometry(g, 0).coords)
        return math.atan2(c[-1][1] - c[0][1], c[-1][0] - c[0][0])

    line_b = np.array([bearing(g) for g in lines])
    edge_b = np.arctan2(vy - uy, vx - ux)
    ang = np.degrees(np.abs((line_b[li] - edge_b[ei] + math.pi / 2) % math.pi - math.pi / 2))
    ok &= ang <= cfg["max_angle_deg"]
    return pd.DataFrame({"edge_row": np.unique(ei[ok]).astype(int)})


def build_steps(region: str, out_dir: Path | None = None) -> dict | None:
    out = out_dir or PROCESSED / region
    meta_path, data_path = out / "walk_steps.json", out / "walk_steps.parquet"
    cfg = layer_config(region, "steps")
    tier = trust_tier(region, cfg["source"]) if cfg else None
    if not cfg or not strength(tier) or not (out / f"{cfg['source']}.entities.parquet").exists():
        for p in (meta_path, data_path):
            p.unlink(missing_ok=True)
        if cfg:
            log.warning("[%s] city stairs not used: source %s tier %s", region, cfg["source"], tier)
        return None
    edges = pd.read_parquet(out / "walk_edges.parquet")
    nodes = pd.read_parquet(out / "walk_nodes.parquet")
    ev = steps_evidence(region, cfg, edges, nodes)
    ev.to_parquet(data_path, index=False)
    info = {
        "built": now(),
        "source": cfg["source"],
        "tier": tier,
        "edges_in_file": len(edges),
        "osm_steps_edges": int(edges.steps.astype(bool).sum()),
        "new_steps_edges": len(ev),
        "new_steps_metres": round(float(edges.length_m.iloc[ev.edge_row].sum())),
        "radius_m": cfg["radius_m"],
    }
    meta_path.write_text(json.dumps(info, indent=1))
    log.info("[%s] city stairs: %s", region, info)
    return info


def load_steps(region: str, n_edges: int) -> set[int]:
    """Rows of walk_edges.parquet that the city says are stairs (empty when there is no usable file)."""
    p = PROCESSED / region / "walk_steps.json"
    if (
        not layer_config(region, "steps")
        or not p.exists()
        or not (PROCESSED / region / "walk_steps.parquet").exists()
    ):
        return set()
    if json.loads(p.read_text())["edges_in_file"] != n_edges:
        log.warning("[%s] walk_steps is stale; ignored", region)
        return set()
    return set(pd.read_parquet(PROCESSED / region / "walk_steps.parquet").edge_row)


# ------------------------------------------------------------------------------------------------ barriers


def barrier_class(text, classes: list[dict]) -> str | None:
    """First class whose pattern matches the free-text barrier type (case-insensitive), else None."""
    import re

    t = "" if text is None or (isinstance(text, float) and math.isnan(text)) else str(text).lower()
    return next((c["name"] for c in classes if re.search(c["match"], t)), None)


def barrier_evidence(region: str, cfg: dict, edges: pd.DataFrame, nodes: pd.DataFrame) -> pd.DataFrame:
    """Each barrier point goes to the nearest walkable edge within radius_m: edge_row and its factor."""
    from .routing import ROADS  # late: routing imports this module

    cls = cfg["classes"]
    factor = {c["name"]: c["factor"] for c in cls}
    ent = pd.read_parquet(PROCESSED / region / f"{cfg['source']}.entities.parquet")
    lat0 = math.radians(nodes.lat.mean())
    pts = _xy(shapely.from_wkb(ent.geometry.values), lat0)
    x = (nodes.set_index("node_id").lon * math.cos(lat0) * M_PER_DEG).to_dict()
    y = (nodes.set_index("node_id").lat * M_PER_DEG).to_dict()
    walk = edges[~edges.highway.isin(ROADS) & ~edges.steps.astype(bool)]
    segs = shapely.linestrings(
        np.stack(
            [np.c_[walk.u.map(x), walk.u.map(y)], np.c_[walk.v.map(x), walk.v.map(y)]],
            axis=1,
        )
    )
    qi, ti = STRtree(segs).query_nearest(
        pts, max_distance=cfg["radius_m"], return_distance=False, all_matches=False
    )
    rows = {}
    for p, t in zip(qi, ti, strict=True):
        name = barrier_class(ent[cfg["type_field"]].iloc[p], cls)
        f = factor.get(name, cfg["default_factor"])
        row = int(walk.index[t])
        rows[row] = min(cfg["max_factor"], rows.get(row, 1.0) * f)
    return pd.DataFrame({"edge_row": list(rows), "factor": list(rows.values())})


def build_barriers(region: str, out_dir: Path | None = None) -> dict | None:
    out = out_dir or PROCESSED / region
    meta_path, data_path = out / "walk_barriers.json", out / "walk_barriers.parquet"
    cfg = layer_config(region, "barriers")
    tier = trust_tier(region, cfg["source"]) if cfg else None
    if not cfg or not strength(tier) or not (out / f"{cfg['source']}.entities.parquet").exists():
        for p in (meta_path, data_path):
            p.unlink(missing_ok=True)
        if cfg:
            log.warning("[%s] barriers not used: source %s tier %s", region, cfg["source"], tier)
        return None
    edges = pd.read_parquet(out / "walk_edges.parquet")
    nodes = pd.read_parquet(out / "walk_nodes.parquet")
    ev = barrier_evidence(region, cfg, edges, nodes)
    ev.to_parquet(data_path, index=False)
    info = {
        "built": now(),
        "source": cfg["source"],
        "tier": tier,
        "edges_in_file": len(edges),
        "edges_with_barrier": len(ev),
        "radius_m": cfg["radius_m"],
    }
    meta_path.write_text(json.dumps(info, indent=1))
    log.info("[%s] barriers: %s", region, info)
    return info


def load_barriers(region: str, n_edges: int) -> dict | None:
    """{"tier", "factor": {edge_row: factor}} or None."""
    p = PROCESSED / region / "walk_barriers.json"
    if not layer_config(region, "barriers") or not p.exists():
        return None
    info = json.loads(p.read_text())
    if info["edges_in_file"] != n_edges or not (PROCESSED / region / "walk_barriers.parquet").exists():
        return None
    df = pd.read_parquet(PROCESSED / region / "walk_barriers.parquet")
    return {"tier": info["tier"], "factor": dict(zip(df.edge_row, df.factor, strict=True))}


# ------------------------------------------------------------------------------- two elevation models


def dem_agreement(edges: pd.DataFrame, tolerance: float | None = None) -> dict | None:
    """How well the two elevation models agree on the grade of the same edges (phase 7). Compares only edges
    where both have a grade. The share of edges whose grade falls in a different band of the ADA limits
    (up to 5%, 5 to 8.33%, over 8.33%) is what matters for routing; the rest is for the trust score."""
    from .routing import DEM_TOLERANCE

    tol = DEM_TOLERANCE if tolerance is None else tolerance
    if "grade2" not in edges or edges.grade2.notna().sum() == 0:
        return None
    both = edges[edges.grade.notna() & edges.grade2.notna()]
    if both.empty:
        return None
    diff = (both.grade2 - both.grade).astype(float)
    band = lambda g: np.digitize(g.astype(float), [5.0, 8.33])  # noqa: E731
    flips = band(both.grade) != band(both.grade2)
    steeper = (both.grade2 - both.grade) > tol
    return {
        "edges": len(edges),
        "with_both": len(both),
        "median_abs_diff_points": round(float(diff.abs().median()), 2),
        "p90_abs_diff_points": round(float(diff.abs().quantile(0.9)), 2),
        "mean_diff_points": round(float(diff.mean()), 3),  # second minus first
        "within_tolerance": round(float((diff.abs() <= tol).mean()), 4),
        "tolerance_points": tol,
        "different_ada_band": round(float(flips.mean()), 4),
        "second_steeper_by_more_than_tolerance": int(steeper.sum()),
        "first_steeper_by_more_than_tolerance": int(((both.grade - both.grade2) > tol).sum()),
        "correlation": round(float(np.corrcoef(both.grade, both.grade2)[0, 1]), 4),
    }


def build_dem_agreement(region: str, out_dir: Path | None = None) -> dict | None:
    """Write dem_agreement.json where the region has a second elevation model; else remove a stale one."""
    out = out_dir or PROCESSED / region
    path = out / "dem_agreement.json"
    edges = pd.read_parquet(out / "walk_edges.parquet")
    info = dem_agreement(edges)
    if info is None:
        path.unlink(missing_ok=True)
        return None
    info = {"built": now(), "region": region, **info}
    path.write_text(json.dumps(info, indent=1))
    log.info("[%s] elevation models: %s", region, info)
    return info


# --------------------------------------------------------------- agreement for the trust score (fusion.PAIRS)


def _meta(region: str, name: str) -> dict | None:
    p = PROCESSED / region / name
    return json.loads(p.read_text()) if p.exists() else None


def _share(hit: int, n: int) -> float | None:
    return round(hit / n, 3) if n else None


def agreement_ramps(region: str) -> dict:
    """OSM kerb=lowered or flush at a crossing end, against the city's curb-ramp inventory."""
    m = _meta(region, "walk_evidence.json")
    if not m:
        return {}
    return {
        "inventory": m["source"],
        "radius_m": m["radius_m"],
        "osm_lowered_kerb_ends": m["osm_lowered_ends"],
        "osm_corroborated_by_inventory": m["osm_lowered_with_city_ramp"],
        "osm_corroboration": _share(m["osm_lowered_with_city_ramp"], m["osm_lowered_ends"]),
    }


def agreement_signals(region: str) -> dict:
    """OSM crossings tagged as signalised, against the city's signal points."""
    m = _meta(region, "walk_signals.json")
    if not m or "osm_signalled_crossings" not in m:
        return {}
    return {
        "inventory": m["source"],
        "radius_m": m["radius_m"],
        "osm_signalled_crossings": m["osm_signalled_crossings"],
        "osm_corroborated_by_inventory": m["osm_signalled_with_city_signal"],
        "osm_corroboration": _share(m["osm_signalled_with_city_signal"], m["osm_signalled_crossings"]),
    }


def agreement_sidewalks(region: str) -> dict:
    """OSM roads tagged sidewalk=both or yes, against the city's sidewalk polygons. A road tagged sidewalk=no
    with a city sidewalk beside it is reported but not counted as OSM being wrong (the tag may be stale)."""
    m = _meta(region, "walk_sidewalks.json")
    if not m or "osm_sidewalk_yes_edges" not in m:
        return {}
    return {
        "inventory": m["source"],
        "osm_sidewalk_yes_edges": m["osm_sidewalk_yes_edges"],
        "osm_corroborated_by_inventory": m["osm_sidewalk_yes_backed_by_city"],
        "osm_corroboration": _share(m["osm_sidewalk_yes_backed_by_city"], m["osm_sidewalk_yes_edges"]),
        "osm_no_sidewalk_edges": m["osm_sidewalk_no_edges"],
        "osm_no_sidewalk_but_city_has_one": m["osm_sidewalk_no_but_city_has_one"],
    }


def agreement_elevation(region: str) -> dict:
    """USGS 3DEP against the county LiDAR (not an OSM claim, so it carries no osm_corroboration)."""
    return _meta(region, "dem_agreement.json") or {}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--region")
    ap.add_argument("--all", action="store_true", help="every region with a curb-ramp config")
    a = ap.parse_args()
    regions = (
        sorted({r for lay in LAYERS for r in config("routing_evidence")[lay]["regions"]})
        if a.all
        else [a.region or "cincinnati"]
    )
    for r in regions:
        if (PROCESSED / r / "walk_edges.parquet").exists():
            print(r, json.dumps(build(r), indent=1))
            print(r, json.dumps(build_sidewalks(r), indent=1))
            print(r, json.dumps(build_signals(r), indent=1))
            print(r, json.dumps(build_steps(r), indent=1))
            print(r, json.dumps(build_barriers(r), indent=1))
            print(r, json.dumps(build_dem_agreement(r), indent=1))
        else:
            print(r, "has no walking network yet")


if __name__ == "__main__":
    main()
