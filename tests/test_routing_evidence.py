"""City curb-ramp evidence for routing (docs/routing_data_plan.md, phase 2): matching, trust gate, prices."""

import math

import pandas as pd
import pytest
import shapely
from shapely.strtree import STRtree

from atlas import routing
from atlas import routing_evidence as ev

ROADS = routing.ROADS
FACT = {"confirmed": 1.0, "unknown": 1.5, "raised_conflict": 1.5, "raised": 4.0, "noncompliant": 2.5}
K = 111_320


def edges(rows):
    cols = {"u": 0, "v": 0, "highway": "footway", "footway": None, "steps": False}
    return pd.DataFrame([{**cols, **r} for r in rows])


def test_kerb_ends_are_crossing_nodes_that_meet_a_path():
    e = edges(
        [
            {"u": 1, "v": 2, "footway": "crossing"},  # the crossing: 1 and 2 are its ends
            {"u": 2, "v": 3, "footway": "crossing"},  # 3 is mid-street (an island), not a kerb
            {"u": 0, "v": 1, "footway": "sidewalk"},  # sidewalk touches node 1
            {"u": 2, "v": 9, "highway": "residential"},  # a road does not make node 2 a kerb
            {"u": 3, "v": 8, "highway": "steps", "steps": True},  # stairs do not either
            {"u": 4, "v": 5, "footway": "sidewalk"},  # unrelated sidewalk
        ]
    )
    assert ev.kerb_end_nodes(e, ROADS) == {1}


def test_highway_crossing_edges_count_too():
    e = edges([{"u": 1, "v": 2, "highway": "crossing"}, {"u": 2, "v": 3, "highway": "path"}])
    assert ev.kerb_end_nodes(e, ROADS) == {2}


def test_trust_strength_and_weaken():
    assert [ev.strength(t) for t in ("A", "B", "C", "D", None)] == [1.0, 0.5, 0, 0, 0]
    assert ev.weaken(2.5, 1.0) == 2.5 and ev.weaken(2.5, 0.5) == 1.75 and ev.weaken(2.5, 0) == 1.0


@pytest.mark.parametrize(
    "kerb,ramp,state",
    [
        (None, {"ramp_cond": None}, "confirmed"),
        ("lowered", {"ramp_cond": None}, "confirmed"),
        ("raised", {"ramp_cond": None}, "raised_conflict"),
        (None, {"ramp_cond": "non_compliant"}, "noncompliant"),
        ("raised", {"ramp_cond": "missing"}, "missing"),
        (None, {"ramp_cond": "missing"}, "missing"),
        ("raised", None, "raised"),
        ("lowered", None, "confirmed"),
        ("flush", None, "confirmed"),
        (None, None, "unknown"),
        ("no", None, "unknown"),
    ],
)
def test_kerb_state(kerb, ramp, state):
    assert routing.kerb_state(kerb, ramp) == state


def test_kerb_factor_multiplies_ends_and_tier_b_halves_city_penalties():
    assert routing.kerb_factor(["confirmed", "confirmed"], FACT, 1.0) == 1.0
    assert routing.kerb_factor(["unknown", "unknown"], FACT, 1.0) == 2.25
    assert routing.kerb_factor(["unknown"], FACT, 0.5) == 1.25
    assert routing.kerb_factor(["raised"], FACT, 0.5) == 4.0  # an OSM tag, not weakened


def test_penalty_uses_the_kerb_factor_instead_of_the_old_kerb_rules():
    e = {
        "steps": False,
        "grade": None,
        "highway": "footway",
        "footway": "crossing",
        "sidewalk": None,
        "surface": None,
        "raised_kerb": True,
        "lowered_kerb": True,
    }
    assert routing.penalty(e) == 4  # no city data: old rule
    assert routing.penalty({**e, "kerb_factor": 1.5, "raised_kerb": False}) == 1.5
    assert routing.penalty({**e, "kerb_factor": 1.0}) == 1.0


def region_files(tmp_path, monkeypatch, ramps, extra=None):
    d = tmp_path / "r"
    d.mkdir()
    monkeypatch.setattr(ev, "PROCESSED", tmp_path)
    pd.DataFrame({**{"geometry": shapely.to_wkb(ramps)}, **(extra or {})}).to_parquet(
        d / "src.entities.parquet"
    )
    return {"source": "src", "radius_m": 5, **({} if extra is None else {})}


def ends_table(*offsets_m):
    """Kerb-end nodes placed at given north offsets (metres) from lon -84, lat 39."""
    return pd.DataFrame(
        {"node_id": range(len(offsets_m)), "lon": -84.0, "lat": [39 + o / K for o in offsets_m]}
    )


def metre_box(north_m, half=1.0):
    c = 39 + north_m / K
    dx = half / (K * math.cos(math.radians(39)))
    return shapely.box(-84 - dx, c - half / K, -84 + dx, c + half / K)


def test_ramp_within_radius_matches_and_beyond_does_not(tmp_path, monkeypatch):
    cfg = region_files(tmp_path, monkeypatch, [metre_box(0), metre_box(100)])
    out = ev.ramp_evidence(
        "r", cfg, ends_table(0, 3, 20, 98)
    )  # 0 m, 3 m (box edge ~2 m), 20 m, 98 m from boxes
    assert sorted(out.node_id) == [0, 1, 3]
    assert out.ramp_dist_m.max() <= 5


def test_condition_and_tactile_come_from_the_nearest_ramp(tmp_path, monkeypatch):
    pts = [shapely.Point(-84, 39), shapely.Point(-84, 39 + 4 / K)]
    cfg = region_files(
        tmp_path,
        monkeypatch,
        pts,
        {"COND": ["Compliant", "Non-Compliant"], "T1": ["Y", None], "T2": [None, "N"]},
    )
    cfg.update(
        condition_field="COND",
        condition_values={"compliant": "compliant", "non-compliant": "non_compliant", "missing": "missing"},
        tactile_fields=["T1", "T2"],
    )
    out = ev.ramp_evidence("r", cfg, ends_table(0, 4)).set_index("node_id")
    assert out.loc[0, "ramp_cond"] == "compliant" and out.loc[0, "ramp_tactile"] == True  # noqa: E712
    assert out.loc[1, "ramp_cond"] == "non_compliant" and out.loc[1, "ramp_tactile"] == False  # noqa: E712


def test_untrusted_source_removes_stale_evidence(tmp_path, monkeypatch):
    (tmp_path / "x").mkdir()
    for n in ("walk_evidence.parquet", "walk_evidence.json"):
        (tmp_path / "x" / n).write_text("old")
    monkeypatch.setattr(ev, "layer_config", lambda r: {"source": "src", "radius_m": 5, "factors": FACT})
    monkeypatch.setattr(ev, "trust_tier", lambda r, s: "C")
    assert ev.build("x", tmp_path / "x") is None
    assert not (tmp_path / "x" / "walk_evidence.json").exists()


def test_regions_without_an_inventory_are_unchanged():
    assert ev.layer_config("oxford") is None and ev.load("oxford") is None


# ------------------------------------------------------------------------ sidewalks (phase 3)

EXPECT = ["residential", "tertiary"]


@pytest.mark.parametrize(
    "cl,cr,hole,state",
    [
        (0.9, 0.9, False, "both"),
        (0.9, 0.2, False, "one"),
        (0.2, 0.9, False, "one"),
        (0.4, 0.4, False, "none"),
        (0.5, 0.0, False, "one"),
        (1, 1, True, "unknown"),
    ],
)
def test_sidewalk_state(cl, cr, hole, state):
    assert ev.sidewalk_state(cl, cr, 0.5, hole) == state


def test_sidewalk_state_counts_two_sides_with_numpy_values():
    import numpy as np

    assert ev.sidewalk_state(np.float64(0.9), np.float64(0.9), 0.5, np.False_) == "both"


@pytest.mark.parametrize(
    "osm,city,hw,price",
    [
        (None, "both", "residential", 1.0),  # city shows a sidewalk: no guess any more
        (None, "one", "residential", 1.0),
        (None, "none", "residential", 2.5),  # city has sidewalks nearby, none here
        (None, "none", "service", 1.4),  # alleys and service roads are not expected to have one
        (None, "unknown", "residential", 1.4),  # a hole in the city layer: the old guess
        ("separate", "both", "residential", 1.0),
        ("separate", "none", "residential", 1.4),
        ("no", "none", "residential", 3.0),
        ("no", "unknown", "residential", 3.0),
        ("no", "both", "residential", 1.4),  # OSM may be stale
        ("both", "none", "residential", 1.0),  # a person drew it: keep OSM
        ("yes", "unknown", "tertiary", 1.0),
    ],
)
def test_sidewalk_factor_tier_a(osm, city, hw, price):
    assert routing.sidewalk_factor(osm, city, hw, EXPECT, 2.5, 1.0) == pytest.approx(price)


def test_sidewalk_factor_tier_b_moves_half_way_and_no_trust_changes_nothing():
    assert routing.sidewalk_factor(None, "none", "residential", EXPECT, 2.5, 0.5) == pytest.approx(1.95)
    assert routing.sidewalk_factor(None, "both", "residential", EXPECT, 2.5, 0.5) == pytest.approx(1.2)
    assert routing.sidewalk_factor(None, "none", "residential", EXPECT, 2.5, 0.0) == pytest.approx(1.4)


def test_no_sidewalk_mapped_follows_the_city():
    road = {"highway": "residential", "footway": None, "sidewalk": None}
    assert routing.no_sidewalk_mapped(road)
    assert not routing.no_sidewalk_mapped({**road, "sidewalk_city": "one"})
    assert routing.no_sidewalk_mapped({**road, "sidewalk_city": "none"})
    assert not routing.no_sidewalk_mapped({**road, "sidewalk": "both"})
    assert not routing.no_sidewalk_mapped({**road, "highway": "footway"})


def test_penalty_uses_the_sidewalk_factor_unless_wheelchair_yes():
    road = {
        "steps": False,
        "grade": None,
        "highway": "residential",
        "footway": None,
        "sidewalk": None,
        "surface": None,
        "raised_kerb": False,
    }
    assert routing.penalty({**road, "sidewalk_factor": 2.5}) == 2.5
    assert routing.penalty(road) == 1.4
    assert routing.penalty({**road, "sidewalk_factor": 2.5, "wheelchair": "yes"}) == 1.0


def test_sidewalk_coverage_finds_polygons_on_each_side():
    # a 40 m east-west road at y=0; a sidewalk strip 6 to 8 m north of it, nothing to the south
    tree = STRtree([shapely.box(-5, 6, 45, 8)])
    import numpy as np

    left, right = ev.sidewalk_coverage(
        tree, np.array([0.0]), np.array([0.0]), np.array([40.0]), np.array([0.0]), 7, 4, 8
    )
    assert left[0] == 1.0 and right[0] == 0.0
    # the same road reversed swaps left and right
    left, right = ev.sidewalk_coverage(
        tree, np.array([40.0]), np.array([0.0]), np.array([0.0]), np.array([0.0]), 7, 4, 8
    )
    assert left[0] == 0.0 and right[0] == 1.0


# ------------------------------------------------------------------------------- signals (phase 4)

SG = {"cfg": {"upgrade_kinds": ["none", "marked"]}}


def crossing_edge(kind=None, **kw):
    return {"crossing": kind, "signals": None, "sound": None, "vibration": None, **kw}


@pytest.mark.parametrize("kind", ["pedestrian_signals", "controlled"])
def test_osm_signal_spellings_count_without_any_city_data(kind):
    e = crossing_edge(kind)
    routing._crossing_signals(e, None, None)
    assert e["signals"] is True


@pytest.mark.parametrize(
    "kind,upgraded",
    [(None, True), ("marked", True), ("uncontrolled", False), ("unmarked", False), ("zebra", False)],
)
def test_city_signal_point_upgrades_only_untagged_or_marked_crossings(kind, upgraded):
    e = crossing_edge(kind)
    routing._crossing_signals(e, False, SG)
    assert (e["signals"] is True) == upgraded
    assert e.get("signals_source") == ("city" if upgraded else None)


def test_no_city_point_leaves_the_crossing_alone():
    e = crossing_edge("marked")
    routing._crossing_signals(e, None, SG)
    assert e["signals"] is None


def test_audible_city_button_sets_vibration_but_not_over_an_osm_value():
    e = crossing_edge(None)
    routing._crossing_signals(e, True, SG)
    assert e["signals"] is True and e["vibration"] == "yes"
    e = crossing_edge("traffic_signals", signals=True, sound="yes")
    routing._crossing_signals(e, True, SG)
    assert e["vibration"] is None  # already signalled: left as OSM has it


def test_signal_evidence_matches_points_and_reads_audible_type(tmp_path, monkeypatch):
    d = tmp_path / "r"
    d.mkdir()
    monkeypatch.setattr(ev, "PROCESSED", tmp_path)
    pts = [shapely.Point(-84, 39), shapely.Point(-84 + 0.0005, 39)]  # second is about 43 m east
    pd.DataFrame(
        {"geometry": shapely.to_wkb(pts), "TYPE": ["Type C: Vibro-tactile and arrow", "None"]}
    ).to_parquet(d / "src.entities.parquet")
    cfg = {"source": "src", "radius_m": 15, "audible_field": "TYPE", "audible_contains": ["vibro"]}
    nodes = pd.DataFrame(
        {"node_id": [1, 2, 3, 4], "lon": [-84.0, -84.00003, -84.0003, -84.0005], "lat": [39.0] * 4}
    )
    edges = pd.DataFrame(
        {
            "u": [1, 3],
            "v": [2, 4],
            "highway": ["footway", "footway"],
            "footway": ["crossing", "crossing"],
        }
    )
    out = ev.signal_evidence("r", cfg, edges, nodes)
    assert list(out.edge_row) == [0] and list(out.audible) == [True]  # edge 1 is over 30 m from any point


# ----------------------------------------------------------------------- stairs and barriers (phase 5)

import yaml  # noqa: E402

BARRIERS = yaml.safe_load((ev.ROOT / "config" / "routing_evidence.yaml").read_text())["barriers"]


@pytest.mark.parametrize(
    "text,name",
    [
        ("no sidewalk", "missing_sidewalk"),
        ("SIDEWALK ENDS", "missing_sidewalk"),
        ("Sidewalk Missing", "missing_sidewalk"),
        ("no sidwalk", "missing_sidewalk"),
        ("NO SIDE WIDTH", "missing_sidewalk"),
        ("PAR less then 4'", "narrow"),
        ("PAR not min 3'", "narrow"),
        ("small sidewalk", "narrow"),
        ("vertical displacement", "vertical"),
        ("Vertical Dispalcement", "vertical"),
        ("pole", "obstruction"),
        ("trash can", "obstruction"),
        ("Fire Hydrant", "obstruction"),
        ("horizontal displacement", "horizontal"),
        ("Sidewalk Cracked", "surface"),
        ("Grass", "surface"),
        ("Running Slope", "surface"),
        ("vegetation", None),
        (None, None),
        (float("nan"), None),
    ],
)
def test_barrier_class(text, name):
    assert ev.barrier_class(text, BARRIERS["classes"]) == name


def test_steps_evidence_flags_only_walkable_edges_along_the_line(tmp_path, monkeypatch):
    d = tmp_path / "r"
    d.mkdir()
    monkeypatch.setattr(ev, "PROCESSED", tmp_path)
    n = 111_320
    # a 20 m stairway line running north from (-84, 39)
    line = shapely.LineString([(-84, 39), (-84, 39 + 20 / n)])
    pd.DataFrame({"geometry": [shapely.to_wkb(line)]}).to_parquet(d / "src.entities.parquet")
    lat = [39, 39 + 20 / n, 39 + 10 / n, 39 + 20 / n]
    # nodes 3 and 4 form a parallel edge about 9 m east of the line
    lon = [-84, -84, -84 + 0.0001, -84 + 0.0001]
    nodes = pd.DataFrame({"node_id": [1, 2, 3, 4], "lon": lon, "lat": lat})
    edges = pd.DataFrame(
        {
            "u": [1, 1, 3],
            "v": [2, 2, 4],
            "highway": ["footway", "residential", "footway"],
            "footway": [None, None, None],
            "steps": [False, False, False],
        }
    )
    out = ev.steps_evidence("r", {"source": "src", "radius_m": 5, "max_angle_deg": 25}, edges, nodes)
    assert list(out.edge_row) == [0]  # edge 1 is a road; edge 2 runs 9 m away from the line


def test_barrier_evidence_multiplies_on_one_edge_and_caps(tmp_path, monkeypatch):
    d = tmp_path / "r"
    d.mkdir()
    monkeypatch.setattr(ev, "PROCESSED", tmp_path)
    n = 111_320
    pts = [shapely.Point(-84, 39 + 10 / n)] * 4 + [shapely.Point(-84.01, 39)]
    types = ["no sidewalk", "vertical displacement", "pole", "Grass", "pole"]
    pd.DataFrame({"geometry": [shapely.to_wkb(p) for p in pts], "T": types}).to_parquet(
        d / "src.entities.parquet"
    )
    nodes = pd.DataFrame({"node_id": [1, 2], "lon": [-84.0, -84.0], "lat": [39.0, 39 + 20 / n]})
    edges = pd.DataFrame({"u": [1], "v": [2], "highway": ["footway"], "footway": [None], "steps": [False]})
    cfg = {**BARRIERS, "source": "src", "radius_m": 5, "type_field": "T"}
    out = ev.barrier_evidence("r", cfg, edges, nodes)
    assert list(out.edge_row) == [0]
    assert out.factor[0] == BARRIERS["max_factor"]  # 6 x 3 x 2 x 1.3 is capped; the far point matched nothing


def test_city_steps_and_barriers_change_the_price():
    e = {
        "steps": True,
        "grade": None,
        "highway": "footway",
        "footway": None,
        "sidewalk": None,
        "surface": None,
        "raised_kerb": False,
    }
    assert routing.penalty(e) == float("inf")
    assert routing.penalty({**e, "steps": False, "barrier_factor": 3.0}) == 3.0
    assert ev.weaken(6.0, 0.5) == 3.5


# ----------------------------------------------------------------- agreement for the trust score (phase 9)

import json as _json  # noqa: E402

from atlas import fusion  # noqa: E402


def _meta(tmp_path, monkeypatch, **files):
    d = tmp_path / "r"
    d.mkdir(exist_ok=True)
    monkeypatch.setattr(ev, "PROCESSED", tmp_path)
    for name, content in files.items():
        (d / f"{name}.json").write_text(_json.dumps(content))


def test_agreement_shares_come_from_the_numbers_measured_at_build_time(tmp_path, monkeypatch):
    _meta(
        tmp_path,
        monkeypatch,
        walk_evidence={
            "source": "ramps",
            "radius_m": 5,
            "osm_lowered_ends": 200,
            "osm_lowered_with_city_ramp": 180,
        },
        walk_signals={
            "source": "sig",
            "radius_m": 15,
            "osm_signalled_crossings": 50,
            "osm_signalled_with_city_signal": 40,
        },
        walk_sidewalks={
            "source": "sw",
            "osm_sidewalk_yes_edges": 100,
            "osm_sidewalk_yes_backed_by_city": 91,
            "osm_sidewalk_no_edges": 40,
            "osm_sidewalk_no_but_city_has_one": 10,
        },
    )
    assert ev.agreement_ramps("r")["osm_corroboration"] == 0.9
    assert ev.agreement_signals("r")["osm_corroboration"] == 0.8
    s = ev.agreement_sidewalks("r")
    assert (
        s["osm_corroboration"] == 0.91 and s["osm_no_sidewalk_but_city_has_one"] == 10
    )  # reported, not penalised


def test_agreement_is_empty_when_a_layer_was_not_built(tmp_path, monkeypatch):
    _meta(tmp_path, monkeypatch)
    assert ev.agreement_ramps("r") == {} and ev.agreement_signals("r") == {}
    assert ev.agreement_sidewalks("r") == {} and ev.agreement_elevation("r") == {}


def test_a_layer_with_nothing_to_compare_gives_no_share(tmp_path, monkeypatch):
    _meta(
        tmp_path,
        monkeypatch,
        walk_evidence={
            "source": "ramps",
            "radius_m": 5,
            "osm_lowered_ends": 0,
            "osm_lowered_with_city_ramp": 0,
        },
    )
    assert ev.agreement_ramps("r")["osm_corroboration"] is None


def test_the_trust_engine_averages_the_routing_shares_for_osm(tmp_path, monkeypatch):
    out = {
        k: {"osm_corroboration": v} for k, v in {"curb_ramps": 0.9, "signals": 0.8, "sidewalks": 0.91}.items()
    }
    out["elevation"] = {"within_tolerance": 0.985}  # not an OSM claim: left out of the average
    (tmp_path / "agreement_x.json").write_text(_json.dumps(out))
    monkeypatch.setattr(fusion, "CARDS", tmp_path)
    assert fusion.corroboration_for("x", "osm") == pytest.approx(0.87, abs=0.001)
    assert (
        fusion.corroboration_for("x", "cagis_curb_ramps") is None
    )  # only the crowd source is judged this way


def test_cincinnati_is_registered_for_the_agree_command():
    assert set(fusion.PAIRS["cincinnati"]) == {"curb_ramps", "signals", "sidewalks", "elevation"}
