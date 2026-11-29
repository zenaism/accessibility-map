"""City data the walking router uses besides OpenStreetMap (docs/routing_data_plan.md, phase 2: curb ramps).

build(region) matches each KERB END of a crossing (a crossing node that also touches a footway or path) to the
region's curb-ramp inventory and writes, in data/processed/<region>/:
  walk_evidence.parquet   one row per kerb end that has a ramp within radius_m:
                          node_id, ramp_dist_m, ramp_cond (compliant / non_compliant / None), ramp_tactile
  walk_evidence.json      what was used: source, trust tier, radius, counts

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


def layer_config(region: str) -> dict | None:
    """Curb-ramp settings for a region (factors + the region's source), or None when it has no inventory."""
    cfg = config("routing_evidence")["curb_ramps"]
    r = cfg["regions"].get(region)
    return {"factors": cfg["factors"], **r} if r else None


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
            cond = "non_compliant" if "non" in str(rec[cond_field]).lower() else "compliant"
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--region")
    ap.add_argument("--all", action="store_true", help="every region with a curb-ramp config")
    a = ap.parse_args()
    regions = (
        list(config("routing_evidence")["curb_ramps"]["regions"]) if a.all else [a.region or "cincinnati"]
    )
    for r in regions:
        if (PROCESSED / r / "walk_edges.parquet").exists():
            print(r, json.dumps(build(r), indent=1))
        else:
            print(r, "has no walking network yet")


if __name__ == "__main__":
    main()
