"""City curb-ramp evidence for routing (docs/routing_data_plan.md, phase 2): matching, trust gate, prices."""

import math

import pandas as pd
import pytest
import shapely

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
    cfg.update(condition_field="COND", tactile_fields=["T1", "T2"])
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
