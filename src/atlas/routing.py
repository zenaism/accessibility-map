"""Wheelchair routes on the walking network (osm_walk_network), described in words.

Cost of an edge = its length times a penalty:
  stairs                        not used at all
  steeper than a ramp (8.33%)   x 6     (DEM estimate; ADA ramp limit)
  5% - 8.33%                    x 1.6   (ADA walkway limit is 5%)
  road with sidewalk=no         x 3
  road, sidewalk not mapped     x 1.4   (we do not know a sidewalk exists)
    with the city's sidewalk polygons (Cincinnati): sidewalk beside it x 1, none beside it x 2.5
  unpaved / rough surface       x 2
  raised kerb at either end     x 4
  wheelchair=no / limited       x 20 / x 2.5   (OSM tag; yes or designated also clears the sidewalk guess)
  smoothness bad .. impassable  x 2 .. x 20    (OSM tag)
  width under 0.9 m / 0.9-1.2   x 3 / x 1.3    (OSM tag; 0.9 m is the ADA clear width)
  crossing, kerb lowered/flush  x 0.9          (OSM tag at either end of the crossing)
Footways, sidewalks, paths and crossings carry no extra penalty.

route() returns the easiest route and the shortest route, so the answer can say what the detour
buys ("120 feet longer, avoids 2 stairways"). It is a computed suggestion from map data, never
checked on site; the text says so.
"""

from __future__ import annotations

import math
import re
from functools import cache

import networkx as nx
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from . import routing_evidence
from .core import PROCESSED

COMPASS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]
ROUGH = {
    "gravel",
    "dirt",
    "grass",
    "ground",
    "unpaved",
    "sand",
    "mud",
    "pebblestone",
    "rock",
    "woodchips",
    "fine_gravel",
    "compacted",
    "sett",
    "cobblestone",
    "unhewn_cobblestone",
}
ROADS = {
    "residential",
    "service",
    "unclassified",
    "tertiary",
    "secondary",
    "primary",
    "trunk",
    "living_street",
    "road",
    "track",
}
FT = 3.28084
SMOOTHNESS = {"bad": 2, "very_bad": 4, "horrible": 8, "very_horrible": 8, "impassable": 20}
# What the data says about an edge, for the words and the "how sure are we" line. Written into the graph file
# (export_routing) so the browser can say the same thing. Bits, not flags: the flag field is full.
WHY = {
    "rampOnFile": 1,  # a crossing whose every kerb end has a ramp (city record, or OSM lowered / flush)
    "rampNone": 2,  # a crossing with a kerb end that has no ramp on file
    "rampRaised": 4,  # a crossing with a kerb end mapped as raised and no city ramp
    "rampFailed": 8,  # a crossing with a ramp the city inspected and failed (ADA)
    "rampMissing": 2048,  # a crossing where the city inspected a kerb end and found no ramp at all
    "sidewalkCity": 16,  # a road edge with a city sidewalk beside it
    "sidewalkNoneCity": 32,  # a road edge with none beside it, in an area the city data covers
    "signalCity": 64,  # signalised because a city signal point is near, not because OSM says so
    "stepsCity": 128,  # stairs because a city stairway line lies along it, not because OSM says so
    "slopeTwo": 256,  # both elevation models gave a grade
    "slopeOne": 512,  # one elevation model gave a grade
    "slopeDisagree": 1024,  # the two models differ by more than the tolerance
}
RAMP_WORDS = {
    1: "curb ramp on file",
    2: "no curb ramp on file",
    3: "curb mapped as raised",
    4: "curb ramp failed the ADA check",
    5: "City inventory: no curb ramp here",
}
DEM_TOLERANCE = 3.0  # percentage points: two elevation models further apart than this disagree
STEEP_INCLINE = 9.0  # percent assumed for incline=steep with no number (above the 8.33% ramp limit)
NARROW_M, TIGHT_M = 0.9, 1.2


def _clean(v):
    """None for missing values (NaN from parquet), else the value."""
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else v


def parse_incline(v) -> float | None:
    """OSM incline tag as an absolute percent: '6%', '-8', '12°', 'steep'. up/down/yes carry no size."""
    v = _clean(v)
    if not isinstance(v, str):
        return None
    t = v.strip().lower().replace(",", ".")
    if t == "steep":
        return STEEP_INCLINE
    try:
        if t.endswith("°") or t.endswith("deg"):
            return abs(math.tan(math.radians(float(t.rstrip("°deg ")))) * 100)
        return abs(float(t.rstrip("% ")))
    except ValueError:
        return None


def parse_width(v) -> float | None:
    """OSM width tag in metres: '1.2', '1.2 m', "4'", '4 ft' or '10 feet' (feet are converted)."""
    v = _clean(v)
    if not isinstance(v, str):
        return None
    m = re.fullmatch(
        r"\s*(\d+(?:\.\d+)?|\.\d+)\s*(m|meters?|metres?|'|ft|feet|foot)?\s*",
        v.strip().lower().replace(",", "."),
    )
    if not m:
        return None
    x = float(m.group(1))
    return x / FT if m.group(2) in ("'", "ft", "feet", "foot") else x


def penalty(e: dict) -> float:
    if e["steps"]:
        return math.inf
    p = 1.0
    g = e.get("grade")
    if g is not None and not (isinstance(g, float) and math.isnan(g)):
        p *= 6 if g > 8.33 else 1.6 if g > 5 else 1
    wc = (_clean(e.get("wheelchair")) or "").lower()
    if wc == "no":
        p *= 20
    elif wc == "limited":
        p *= 2.5
    if e["highway"] in ROADS and e["footway"] is None and wc not in ("yes", "designated"):
        if e.get("sidewalk_factor") is not None:  # judged with the city's sidewalk polygons (network())
            p *= e["sidewalk_factor"]
        else:
            sw = (e.get("sidewalk") or "").lower()
            p *= 3 if sw in ("no", "none") else 1.4 if sw in ("", "separate") else 1
    if (e.get("surface") or "") in ROUGH:
        p *= 2
    p *= SMOOTHNESS.get((_clean(e.get("smoothness")) or "").lower(), 1)
    w = parse_width(e.get("width"))
    if w is not None:
        p *= 3 if w < NARROW_M else 1.3 if w < TIGHT_M else 1
    p *= e.get("barrier_factor") or 1.0
    if e.get("kerb_factor") is not None:  # crossing ends judged with city ramp data (network())
        p *= e["kerb_factor"]
    elif e.get("raised_kerb"):
        p *= 4
    elif e.get("lowered_kerb") and is_crossing(e):
        p *= 0.9
    return p


def is_crossing(e: dict) -> bool:
    return e.get("footway") == "crossing" or e.get("highway") == "crossing"


def _yes(v) -> bool:
    return v is True or v == "yes"


def blind_penalty(e: dict) -> float:
    """Extra weight for crossings a blind traveller would avoid: unmarked or unsignalised ones.
    Signals with sound or vibration are preferred; tactile paving helps find the kerb edge."""
    if not is_crossing(e):
        return 1.0
    kind = (e.get("crossing") or "").lower()
    if _yes(e.get("sound")) or _yes(e.get("vibration")):
        p = 1.0
    elif e.get("signals") is True or kind == "traffic_signals":
        p = 1.3
    elif kind in ("marked", "zebra", "uncontrolled"):
        p = 2.0
    else:  # unmarked or not mapped
        p = 3.5
    p *= 0.9 if e.get("tactile") is True else 1.0
    return p * (0.9 if (_clean(e.get("island")) or "") == "yes" else 1.0)  # an island is a safe halfway stop


def _crossing_signals(e: dict, city_audible: bool | None, sg: dict | None) -> None:
    """Settle whether a crossing is signalised. OSM spellings first (pedestrian_signals and controlled mean
    signals); then a city signal point within reach upgrades an OSM crossing that is untagged or only
    `marked`. city_audible: None when no city point is near, else whether it is a vibrating or audible one."""
    kind = (e.get("crossing") or "").lower()
    if kind in ("pedestrian_signals", "controlled") and e.get("signals") is not True:
        e["signals"] = True
    if city_audible is None or e.get("signals") is True or (kind or "none") not in sg["cfg"]["upgrade_kinds"]:
        return
    e["signals"] = True
    e["signals_source"] = "city"
    if city_audible and not (_yes(e.get("sound")) or _yes(e.get("vibration"))):
        e["vibration"] = "yes"


def ramp_level(e: dict) -> int:
    """What we know about the curb ramps at a crossing's kerb ends: 0 not assessed, 1 on file, 2 none on file,
    3 a raised curb, 4 a ramp that failed the ADA check, 5 no ramp at all (the worst end counts)."""
    states = e.get("kerb_ends") or []
    if "missing" in states:
        return 5
    if "noncompliant" in states:
        return 4
    if "raised" in states:
        return 3
    if "unknown" in states:
        return 2
    return 1 if states else 0


def edge_why(e: dict) -> int:
    """The WHY bits of one edge (see WHY)."""
    w = 0
    level = ramp_level(e) if is_crossing(e) else 0
    w |= {
        1: WHY["rampOnFile"],
        2: WHY["rampNone"],
        3: WHY["rampRaised"],
        4: WHY["rampFailed"],
        5: WHY["rampMissing"],
    }.get(level, 0)
    city = e.get("sidewalk_city")
    if city in ("both", "one"):
        w |= WHY["sidewalkCity"]
    elif city == "none":
        w |= WHY["sidewalkNoneCity"]
    if e.get("signals_source") == "city":
        w |= WHY["signalCity"]
    if e.get("steps_source") == "city":
        w |= WHY["stepsCity"]
    models = e.get("slope_models") or 0
    w |= WHY["slopeTwo"] if models == 2 else WHY["slopeOne"] if models == 1 else 0
    if e.get("dem_disagree"):
        w |= WHY["slopeDisagree"]
    return w


def no_sidewalk_mapped(e: dict) -> bool:
    """A road with no sidewalk mapped beside it: OSM has none (or only marks it as separate) and the city's
    sidewalk polygons, where we have them, do not run beside it either."""
    return (
        e["highway"] in ROADS
        and e["footway"] is None
        and (e.get("sidewalk") or "") in ("", "no", "none", "separate")
        and e.get("sidewalk_city") not in ("both", "one")
    )


def sidewalk_factor(
    osm, city: str | None, highway: str, expect: list[str], none_factor: float, strength: float
):
    """Price of a road edge from its OSM sidewalk tag and the city's verdict (both / one / none / unknown).
    The city moves the old price (x3 no, x1.4 unmapped or separate) by `strength` (tier A 1, tier B 0.5)."""
    osm = (osm or "").lower()
    legacy = 3.0 if osm in ("no", "none") else 1.4 if osm in ("", "separate") else 1.0
    present = city in ("both", "one")
    if osm in ("no", "none"):
        new = 1.4 if present else 3.0  # OSM may be stale where the city shows a sidewalk
    elif osm == "":
        new = 1.0 if present else none_factor if city == "none" and highway in expect else 1.4
    elif osm == "separate":
        new = 1.0 if present else 1.4
    else:
        new = 1.0  # OSM says there is one: a person drew it, keep it
    return legacy + (new - legacy) * strength


def merge_grades(primary, second, tolerance: float = DEM_TOLERANCE):
    """(grade, disagree) from two elevation models. One missing: use the other. Both present and further
    apart than `tolerance` points: take the steeper (the cautious one) and flag the edge. Else the primary."""
    primary, second = _clean(primary), _clean(second)
    if primary is None or second is None:
        return (second if primary is None else primary), False
    if abs(primary - second) > tolerance:
        return max(primary, second), True
    return primary, False


def kerb_state(kerb, ramp: dict | None) -> str:
    """What we know about the ramp at one kerb end of a crossing: OSM kerb tag plus the city's ramp record."""
    if ramp is not None and ramp.get("ramp_cond") == "missing":
        return "missing"  # the city looked at this corner and there is no ramp
    if ramp is not None and ramp.get("ramp_cond") == "non_compliant":
        return "noncompliant"
    if ramp is not None:
        return "raised_conflict" if kerb == "raised" else "confirmed"
    if kerb == "raised":
        return "raised"
    return "confirmed" if kerb in ("lowered", "flush") else "unknown"


def kerb_factor(states: list[str], factors: dict, strength: float) -> float:
    """Price of a crossing's kerb ends. City-derived penalties are weakened for a trust tier B source."""
    f = 1.0
    for st in states:
        v = factors[st]
        f *= (
            routing_evidence.weaken(v, strength)
            if st in ("unknown", "raised_conflict", "noncompliant", "missing")
            else v
        )
    return f


@cache
def network(region: str):
    """(graph, node table, KD-tree) for a region, built once per process."""
    nodes = pd.read_parquet(PROCESSED / region / "walk_nodes.parquet")
    edges = pd.read_parquet(PROCESSED / region / "walk_edges.parquet")
    raised = set(nodes.node_id[nodes.kerb == "raised"])
    lowered = set(nodes.node_id[nodes.kerb.isin(["lowered", "flush"])])
    ev = routing_evidence.load(region)  # city curb-ramp records, when the region has them (else None)
    ends = routing_evidence.kerb_end_nodes(edges, ROADS) if ev else set()
    kerb_of = dict(zip(nodes.node_id, nodes.kerb.where(nodes.kerb.notna(), None), strict=True))
    ramps = ev["ramps"].to_dict("index") if ev else {}
    # city sidewalk polygons and signal points, when the region has them
    sw = routing_evidence.load_sidewalks(region, len(edges))
    sg = routing_evidence.load_signals(region, len(edges))
    city_steps = routing_evidence.load_steps(region, len(edges))  # edges the city says are stairs
    barriers = routing_evidence.load_barriers(region, len(edges))  # points in the way of a sidewalk
    g = nx.Graph()
    for row, e in enumerate(edges.to_dict("records")):
        e["raised_kerb"] = e["u"] in raised or e["v"] in raised
        e["lowered_kerb"] = e["u"] in lowered or e["v"] in lowered
        # slope from the elevation model; where it is missing (bridges, no tiles) use the OSM incline tag
        dem = None if pd.isna(e["grade"]) else float(e["grade"])
        grade, e["dem_disagree"] = merge_grades(dem, e.get("grade2"))
        e["slope_models"] = (dem is not None) + (_clean(e.get("grade2")) is not None)
        e["grade"] = parse_incline(e.get("incline")) if grade is None else grade
        for k in ("wheelchair", "smoothness", "width", "island", "incline"):
            e[k] = _clean(e.get(k))
        for k in ("crossing", "sound", "vibration"):
            e[k] = None if pd.isna(e.get(k)) else e.get(k)
        for k in ("signals", "tactile"):
            e[k] = None if pd.isna(e.get(k)) else bool(e.get(k))
        if ev and is_crossing(e) and (kerb_ends := [n for n in (e["u"], e["v"]) if n in ends]):
            r = [ramps.get(n) for n in kerb_ends]
            e["kerb_ends"] = [kerb_state(kerb_of.get(n), x) for n, x in zip(kerb_ends, r, strict=True)]
            e["kerb_factor"] = kerb_factor(
                e["kerb_ends"], ev["cfg"]["factors"], routing_evidence.strength(ev["tier"])
            )
            e["raised_kerb"] = "raised" in e["kerb_ends"]  # a raised kerb the city does not contradict
            # a detectable warning on the ramp (the value may be a numpy bool, hence `in`)
            if e["tactile"] is not True and any(x and x.get("ramp_tactile") in (True,) for x in r):
                e["tactile"] = True
        if row in city_steps and not e["steps"]:
            e["steps"], e["steps_source"] = True, "city"
        if barriers and row in barriers["factor"]:
            e["barrier_factor"] = routing_evidence.weaken(
                barriers["factor"][row], routing_evidence.strength(barriers["tier"])
            )
        if is_crossing(e):
            _crossing_signals(e, sg["audible"].get(row) if sg else None, sg)
        if sw and row in sw["state"]:  # a road edge with a city verdict
            e["sidewalk_city"] = sw["state"][row]
            e["sidewalk_factor"] = sidewalk_factor(
                e.get("sidewalk"),
                e["sidewalk_city"],
                e["highway"],
                sw["cfg"]["expect_sidewalk"],
                sw["cfg"]["factors"]["road_none"],
                routing_evidence.strength(sw["tier"]),
            )
        if sw and sw["width"].get(row, 0) >= sw["cfg"]["wide_city_width_m"]:
            e["width_osm"], e["width"] = (
                e["width"],
                None,
            )  # the OSM width tag looks wrong beside city sidewalks this wide
        cost = e["length_m"] * penalty(e)
        if g.has_edge(e["u"], e["v"]) and g[e["u"]][e["v"]]["cost"] <= cost:
            continue
        g.add_edge(e["u"], e["v"], cost=cost, cost_blind=cost * blind_penalty(e), **e)
    nodes = nodes[nodes.node_id.isin(g.nodes)].reset_index(drop=True)
    lat0 = math.radians(nodes.lat.mean())
    xy = np.c_[nodes.lon.values * math.cos(lat0), nodes.lat.values] * 111_320
    _name_sidewalks(g, nodes, lat0)
    return g, nodes, cKDTree(xy), lat0


def _name_sidewalks(g, nodes: pd.DataFrame, lat0: float) -> None:
    """OSM draws sidewalks as separate, unnamed lines. Name each after the nearest named street
    within 25 m, so directions can say 'the High Street sidewalk'."""
    pos = dict(zip(nodes.node_id, zip(nodes.lon, nodes.lat, strict=True), strict=True))

    def mid(a, b):
        (x1, y1), (x2, y2) = pos[a], pos[b]
        return ((x1 + x2) / 2 * math.cos(lat0) * 111_320, (y1 + y2) / 2 * 111_320)

    named = [(a, b, d["name"]) for a, b, d in g.edges(data=True) if d["name"] and d["highway"] in ROADS]
    if not named:
        return
    tree = cKDTree([mid(a, b) for a, b, _ in named])
    for a, b, d in g.edges(data=True):
        if d["name"] is None and d["footway"] == "sidewalk":
            dist, i = tree.query(mid(a, b))
            if dist <= 25:
                d["name"] = f"the {named[i][2]} sidewalk"


def _snap(region: str, lat: float, lon: float) -> tuple[int, float]:
    g, nodes, tree, lat0 = network(region)
    d, i = tree.query([lon * math.cos(lat0) * 111_320, lat * 111_320])
    return int(nodes.node_id[i]), float(d)


def _bearing(a, b) -> float:
    (x1, y1), (x2, y2) = a, b
    return (math.degrees(math.atan2((x2 - x1) * math.cos(math.radians(y1)), y2 - y1)) + 360) % 360


def _turn(prev: float, new: float) -> str:
    d = (new - prev + 540) % 360 - 180
    if abs(d) < 30:
        return "continue"
    if abs(d) > 150:
        return "turn around"
    side = "right" if d > 0 else "left"
    return f"turn {side}" if abs(d) > 60 else f"bear {side}"


def _legs(g, nodes_xy: dict, path: list[int], notes: dict | None = None) -> list[dict]:
    """Group consecutive edges with the same street or path name into legs."""
    legs = []
    for a, b in zip(path, path[1:], strict=False):
        e = g[a][b]
        name = e["name"] or {
            "footway": "the sidewalk"
            if e["footway"] == "sidewalk"
            else "the crosswalk"
            if e["footway"] == "crossing"
            else "a footpath",
            "crossing": "the crosswalk",
            "path": "a path",
            "pedestrian": "a pedestrian walkway",
            "service": "a service drive",
            "cycleway": "a bike path",
        }.get(e["highway"], "an unnamed way")
        if e["footway"] == "crossing" or e["highway"] == "crossing":
            name = "the crosswalk"
        brg = _bearing(nodes_xy[a], nodes_xy[b])
        if legs and legs[-1]["name"] == name:
            leg = legs[-1]
        else:
            leg = {
                "name": name,
                "length_m": 0.0,
                "start_bearing": brg,
                "end_bearing": brg,
                "steep": 0,
                "max_grade": 0.0,
            }
            legs.append(leg)
        leg["length_m"] += e["length_m"]
        leg["end_bearing"] = brg
        note = (notes or {}).get((a, b))
        if note and note not in leg.setdefault("notes", []):
            leg["notes"].append(note)
        if no_sidewalk_mapped(e):
            leg["road_m"] = leg.get("road_m", 0.0) + e["length_m"]
        if name == "the crosswalk":
            c = leg.setdefault(
                "cross", {"signals": False, "audible": False, "tactile": False, "kind": None, "ramp": 0}
            )
            c["ramp"] = max(c["ramp"], ramp_level(e))
            c["signals"] |= e.get("signals") is True or (e.get("crossing") or "") == "traffic_signals"
            c["audible"] |= _yes(e.get("sound")) or _yes(e.get("vibration"))
            c["tactile"] |= e.get("tactile") is True
            c["kind"] = c["kind"] or e.get("crossing")
        if e["grade"] is not None:
            leg["max_grade"] = max(leg["max_grade"], e["grade"])
            leg["steep"] += e["grade"] > 8.33
    # fold tiny legs (under 8 m) into their neighbours so directions stay readable
    out = []
    for leg in legs:
        if out and leg["length_m"] < 8 and leg["name"] != "the crosswalk":
            out[-1]["length_m"] += leg["length_m"]
            out[-1]["end_bearing"] = leg["end_bearing"]
            continue
        if out and out[-1]["name"] == leg["name"]:  # e.g. two crosswalk pieces in a row
            if "cross" in leg:
                c = out[-1].setdefault("cross", dict(leg["cross"]))
                for k in ("signals", "audible", "tactile"):
                    c[k] |= leg["cross"][k]
                c["kind"] = c["kind"] or leg["cross"]["kind"]
                c["ramp"] = max(c["ramp"], leg["cross"]["ramp"])
            out[-1]["length_m"] += leg["length_m"]
            out[-1]["end_bearing"] = leg["end_bearing"]
            out[-1].setdefault("notes", []).extend(
                n for n in leg.get("notes", []) if n not in out[-1]["notes"]
            )
            out[-1]["steep"] += leg["steep"]
            out[-1]["max_grade"] = max(out[-1]["max_grade"], leg["max_grade"])
            continue
        out.append(leg)
    return out


def _feet(m: float) -> str:
    ft = m * FT
    return f"{max(10, round(ft / 10) * 10)} feet" if ft < 1000 else f"{ft / 5280:.1f} miles"


def _crossing_words(c: dict) -> tuple[str, str]:
    """(what to do, details) for a crossing, e.g. ("Cross at the traffic signal", "audible signal")."""
    extra = "; tactile paving at the curb" if c.get("tactile") else ""
    if c.get("ramp"):
        extra = f"; {RAMP_WORDS[c['ramp']]}" + extra
    if c.get("signals"):
        sig = "audible signal" if c.get("audible") else "no audible signal mapped"
        return "Cross at the traffic signal", sig + extra
    kind = c.get("kind")
    if kind in ("marked", "zebra", "uncontrolled"):
        return "Cross at the marked crosswalk", "no signal" + extra
    if kind == "unmarked":
        return "Cross at an unmarked crossing", "no signal" + extra
    return "Cross the street", "crossing type not mapped" + extra


def _describe(legs: list[dict]) -> list[str]:
    steps = []
    for i, leg in enumerate(legs):
        heading = COMPASS[round(leg["start_bearing"] / 45) % 8]
        if leg["name"] == "the crosswalk":
            head, detail = _crossing_words(leg.get("cross") or {})
            s = f"{head}, {_feet(leg['length_m'])} ({detail})"
        elif i == 0:
            s = f"Head {heading} on {leg['name']} for {_feet(leg['length_m'])}"
        else:
            t = _turn(legs[i - 1]["end_bearing"], leg["start_bearing"])
            verb = "Continue" if t == "continue" else t.capitalize()
            s = f"{verb} onto {leg['name']} for {_feet(leg['length_m'])}"
        if leg.get("road_m", 0) > 0.5 * leg["length_m"]:
            s += "; no sidewalk mapped here"
        if leg["steep"]:
            n = leg["steep"]
            s += f"; caution: {n} short section{'s' if n > 1 else ''} steeper than a ramp"
        for note in leg.get("notes", []):
            s += f"; {note}"
        steps.append(s + ".")
    return steps


def _summary(g, path: list[int]) -> dict:
    es = [g[a][b] for a, b in zip(path, path[1:], strict=False)]
    grades = [e["grade"] for e in es if e["grade"] is not None]
    return {
        "length_m": round(sum(e["length_m"] for e in es), 1),
        "steep_sections": sum(gr > 8.33 for gr in grades),
        "steps": sum(bool(e["steps"]) for e in es),
        "road_without_sidewalk_m": round(
            sum(e["length_m"] for e in es if no_sidewalk_mapped(e)),
            1,
        ),
        "raised_kerbs": sum(bool(e.get("raised_kerb")) for e in es),
        "crossings": _crossing_counts(es),
    }


def _crossing_counts(es: list[dict]) -> dict:
    """Count crossings once per street crossed (consecutive crossing edges are one crossing)."""
    out = {"total": 0, "signals": 0, "audible": 0, "marked": 0, "unmarked_or_unknown": 0, "tactile": 0}
    prev = False
    for e in es:
        cur = is_crossing(e)
        if cur and not prev:
            out["total"] += 1
            kind = (e.get("crossing") or "").lower()
            if e.get("signals") is True or kind == "traffic_signals":
                out["signals"] += 1
                out["audible"] += _yes(e.get("sound")) or _yes(e.get("vibration"))
            elif kind in ("marked", "zebra", "uncontrolled"):
                out["marked"] += 1
            else:
                out["unmarked_or_unknown"] += 1
            out["tactile"] += e.get("tactile") is True
        prev = cur
    return out


def _confidence(es: list[dict]) -> dict:
    """How well the data backs a route: curb ramps per street crossed, and how much of the route has a slope
    from one or two elevation models (shares of its length, whole percent)."""
    ramps = {"assessed": 0, "on_file": 0, "none": 0, "raised": 0, "failed": 0, "missing": 0}
    group, prev = 0, False
    for e in es + [None]:
        cur = e is not None and is_crossing(e)
        if prev and not cur:  # a crossing just ended: count it once, by its worst kerb end
            if group:
                ramps["assessed"] += 1
                ramps[{1: "on_file", 2: "none", 3: "raised", 4: "failed", 5: "missing"}[group]] += 1
            group = 0
        if cur:
            group = max(group, ramp_level(e))
        prev = cur
    total = sum(e["length_m"] for e in es)
    two = sum(e["length_m"] for e in es if e.get("slope_models") == 2)
    one = sum(e["length_m"] for e in es if e.get("slope_models") == 1)
    pct = (lambda m: round(100 * m / total)) if total else (lambda m: 0)
    return {"ramps": ramps, "slope_two_pct": pct(two), "slope_known_pct": pct(two + one)}


def confidence_sentence(conf: dict, crossings: int, reports: int) -> str:
    """One plain sentence for the panel: what the data does and does not back up. Never says 'safe'."""
    parts = []
    r = conf["ramps"]
    if r["assessed"]:
        n = r["assessed"]
        text = f"Curb ramp on file at {r['on_file']} of {n} street crossing{'s' if n > 1 else ''}"
        city = []  # what the inventory says about the rest, so "on file" is not read as "no ramp"
        if r["failed"]:
            city.append(f"{r['failed']} as failing the ADA check")
        if r["missing"]:
            city.append(f"{r['missing']} as having no ramp")
        if city:
            text += "; the City's inventory marks " + " and ".join(city)
        if r["raised"]:
            text += f"; {r['raised']} mapped as raised curb{'s' if r['raised'] > 1 else ''}"
        parts.append(text + ".")
    elif crossings:
        parts.append("Curb ramps are not in the data for this area.")
    if conf["slope_two_pct"]:
        parts.append(f"Slope checked with two elevation models for {conf['slope_two_pct']}% of the route.")
    elif conf["slope_known_pct"]:
        parts.append("Slope from one elevation model.")
    else:
        parts.append("Slope not known for this route.")
    if reports:
        parts.append(f"Open City report on {reports} stretch{'es' if reports > 1 else ''} of the route.")
    return " ".join(parts)


def crossing_sentence(c: dict) -> str:
    if not c or not c["total"]:
        return "No street crossings."
    parts = []
    if c["signals"]:
        parts.append(f"{c['signals']} with traffic signals ({c['audible']} audible)")
    if c["marked"]:
        parts.append(f"{c['marked']} marked without a signal")
    if c["unmarked_or_unknown"]:
        parts.append(f"{c['unmarked_or_unknown']} unmarked or not mapped")
    n = c["total"]
    return f"{n} street crossing{'s' if n > 1 else ''}: " + ", ".join(parts) + "."


def step_free_weight(profile: str, hazards: dict | None = None):
    """networkx weight function: the profile's cost, with stairs (infinite cost) left out as the browser
    search does. Plain infinite weights make networkx's bidirectional Dijkstra raise "Contradictory paths".
    `hazards` (routing_hazards.load) multiplies the cost of edges with an open city report."""
    key = "cost_blind" if profile == "blind" else "cost"
    mult = hazards["mult"] if hazards else {}

    def weight(u, v, d):
        c = d[key]
        return c * mult.get((u, v), 1.0) if math.isfinite(c) else None

    return weight


def route(
    region: str,
    from_lat: float,
    from_lon: float,
    to_lat: float,
    to_lon: float,
    profile: str = "wheelchair",
    hazards: dict | None = None,
) -> dict | None:
    """Easiest wheelchair route between two points, with directions in words, plus a comparison
    with the shortest route. profile="blind" also prefers signalised (ideally audible) crossings
    and avoids unmarked ones. None when either end is more than 150 m from the network or no
    step-free route exists."""
    g, nodes, _, _ = network(region)
    a, da = _snap(region, from_lat, from_lon)
    b, db = _snap(region, to_lat, to_lon)
    if da > 150 or db > 150:
        return None
    try:
        easy = nx.shortest_path(g, a, b, weight=step_free_weight(profile, hazards))
    except nx.NetworkXNoPath:
        return None  # no step-free route
    short = nx.shortest_path(g, a, b, weight="length_m")
    xy = dict(zip(nodes.node_id, zip(nodes.lon, nodes.lat, strict=True), strict=True))
    legs = _legs(g, xy, easy, hazards["note"] if hazards else None)
    conf = _confidence([g[a][b] for a, b in zip(easy, easy[1:], strict=False)])
    s_easy, s_short = _summary(g, easy), _summary(g, short)
    extra = s_easy["length_m"] - s_short["length_m"]
    why = []
    for key, word in (("steps", "stair section"), ("steep_sections", "steep section")):
        n = s_short[key] - s_easy[key]
        if n > 0:
            why.append(f"{n} {word}{'s' if n > 1 else ''}")
    compare = (
        f"About {_feet(extra)} longer than the shortest way, to avoid " + " and ".join(why) + "."
        if extra > 15 and why
        else "This is also the shortest way."
    )
    out = {
        "length_feet": round(s_easy["length_m"] * FT),
        "steep_sections": s_easy["steep_sections"],
        "steps": s_easy["steps"],
        "raised_kerbs": s_easy["raised_kerbs"],
        "crossings": s_easy["crossings"],
        "crossings_text": crossing_sentence(s_easy["crossings"]),
        "profile": profile,
        "road_without_sidewalk_feet": round(s_easy["road_without_sidewalk_m"] * FT),
        "directions": _describe(legs),
        "confidence": conf,
        "confidence_text": "",
        "compared_with_shortest": compare,
        "shortest": {
            "length_feet": round(s_short["length_m"] * FT),
            "steps": s_short["steps"],
            "steep_sections": s_short["steep_sections"],
        },
        "line": [[round(xy[n][0], 6), round(xy[n][1], 6)] for n in easy],
        "snap_feet": [round(da * FT), round(db * FT)],
        "note": "Computed from OpenStreetMap paths and USGS elevation; not checked on site. "
        "Slopes are estimates; sidewalks and curb ramps may be missing from the map.",
    }
    if hazards:  # open city reports along the route, in the order met (only present when there are any)
        seen = [
            hazards["note"][(a, b)] for a, b in zip(easy, easy[1:], strict=False) if (a, b) in hazards["note"]
        ]
        if seen:
            out["hazards"] = list(dict.fromkeys(seen))
    out["confidence_text"] = confidence_sentence(
        conf, s_easy["crossings"]["total"], len(out.get("hazards", []))
    )
    return out
