"""311 hazards as a routing overlay (routing_data_plan.md, phase 6): prices, matching, expiry, wording."""

import json
import math
from datetime import date

import networkx as nx
import pandas as pd
import pytest

from atlas import routing, routing_evidence
from atlas import routing_hazards as hz

CFG = hz.config("routing_hazards")
RULES = CFG["rules"]
HAZ = hz.rule_for("SIDEWALK, REPAIR HAZ", RULES)
OBSTRUCTION = hz.rule_for("SIDEWALK, OBSTRUCTIONS", RULES)


def test_rule_for_known_and_unknown_types():
    assert HAZ["label"] == "hazardous sidewalk"
    assert hz.rule_for("SIDEWALK REPAIR HAZ, INVSTG", RULES) is HAZ
    assert hz.rule_for("SIGN, HANDICAP PARKING SIGNS", RULES) is None  # not a routing matter
    assert hz.rule_for("SIDEWALK REPAIR, INVSTG", RULES) is None  # only an investigation


@pytest.mark.parametrize(
    "age,mult",
    [(0, 3.0), (90, 2.25), (180, 1.5), (500, 1.5)],
)
def test_a_hazard_fades_to_its_floor_and_stays_there(age, mult):
    assert hz.multiplier(HAZ, age) == pytest.approx(mult)


def test_an_obstruction_fades_away_and_is_dropped():
    assert hz.multiplier(OBSTRUCTION, 0) == 3.0
    assert hz.multiplier(OBSTRUCTION, 60) == 1.0
    assert hz.multiplier(OBSTRUCTION, 120) == 1.0
    assert hz.multiplier(OBSTRUCTION, 121) is None


def test_ice_is_a_caution_only_and_expires_after_a_week():
    ice = hz.rule_for("ICY, SNOWY STREETS", RULES)
    assert hz.multiplier(ice, 3) == 1.0 and hz.multiplier(ice, 8) is None


def test_note_names_the_two_heaviest_reports_and_the_data_date():
    one = hz._note([(3.0, "hazardous sidewalk", "2026-10-01")], "2026-11-07")
    assert one == "open City report as of 2026-11-07: hazardous sidewalk, filed 2026-10-01"
    many = hz._note(
        [
            (1.5, "broken curb", "2026-01-01"),
            (3.0, "hazardous sidewalk", "2026-10-01"),
            (2.0, "sidewalk obstruction", "2026-11-05"),
        ],
        "2026-11-07",
    )
    assert many == (
        "open City reports as of 2026-11-07: hazardous sidewalk, filed 2026-10-01; "
        "sidewalk obstruction, filed 2026-11-05"
    )


def test_weight_function_prices_reported_edges_in_both_directions_and_still_skips_stairs():
    g = nx.Graph()
    g.add_edge(1, 2, cost=10.0, cost_blind=20.0)
    g.add_edge(2, 3, cost=math.inf, cost_blind=math.inf)
    h = {"mult": {(1, 2): 3.0, (2, 1): 3.0}, "note": {}}
    w = routing.step_free_weight("wheelchair", h)
    assert w(1, 2, g[1][2]) == 30.0 and w(2, 1, g[2][1]) == 30.0
    assert routing.step_free_weight("blind", h)(1, 2, g[1][2]) == 60.0
    assert w(2, 3, g[2][3]) is None
    assert routing.step_free_weight("wheelchair")(1, 2, g[1][2]) == 10.0  # no overlay: unchanged


def test_legs_carry_notes_and_the_words_append_them():
    g = nx.Graph()
    for a, b in ((1, 2), (2, 3)):
        g.add_edge(
            a,
            b,
            name="Oak Street",
            length_m=40.0,
            highway="footway",
            footway="sidewalk",
            grade=None,
            steps=False,
            sidewalk=None,
            signals=None,
            sound=None,
            vibration=None,
            tactile=None,
            crossing=None,
        )
    xy = {1: (0.0, 0.0), 2: (0.0, 0.0004), 3: (0.0, 0.0008)}
    legs = routing._legs(
        g, xy, [1, 2, 3], {(2, 3): "open City report as of 2026-11-07: hazardous sidewalk, filed 2026-10-01"}
    )
    assert len(legs) == 1 and legs[0]["notes"] == [
        "open City report as of 2026-11-07: hazardous sidewalk, filed 2026-10-01"
    ]
    assert routing._describe(legs)[0].endswith(
        "; open City report as of 2026-11-07: hazardous sidewalk, filed 2026-10-01."
    )
    assert "notes" not in routing._legs(g, xy, [1, 2, 3])[0]  # without an overlay the text is unchanged


def write_overlay(tmp_path, **kw):
    h = {
        "version": 1,
        "region": "r",
        "asof": "2026-11-07",
        "valid_until": "2026-12-07",
        "graph_id": "x",
        "edges": [0],
        "mult": [3.0],
        "note": ["n"],
        "u": [10],
        "v": [20],
        **kw,
    }
    (tmp_path / "r.hazards.json").write_text(json.dumps(h))


def test_load_reads_an_overlay_and_ignores_an_expired_or_missing_one(tmp_path):
    assert hz.load("r", today=date(2026, 11, 29), out_dir=tmp_path) is None  # no file
    write_overlay(tmp_path)
    got = hz.load("r", today=date(2026, 12, 7), out_dir=tmp_path)  # its last valid day
    assert (
        got["mult"] == {(10, 20): 3.0, (20, 10): 3.0}
        and got["note"][(20, 10)] == "n"
        and got["asof"] == "2026-11-07"
    )
    assert hz.load("r", today=date(2026, 12, 8), out_dir=tmp_path) is None


def test_compute_matches_each_report_to_the_right_kind_of_edge(tmp_path, monkeypatch):
    # a sidewalk and a road side by side, and a crossing: a hazard report snaps to the sidewalk first
    n = 111_320
    nodes = pd.DataFrame(
        {
            "node_id": [1, 2, 3, 4, 5, 6],
            "lon": [-84.0] * 6,
            "lat": [39.0, 39 + 40 / n, 39.0, 39 + 40 / n, 39 + 60 / n, 39 + 80 / n],
        }
    )
    nodes["lon"] = [
        -84.0,
        -84.0,
        -84.0 + 3 / (n * math.cos(math.radians(39))),
        -84.0 + 3 / (n * math.cos(math.radians(39))),
        -84.0,
        -84.0,
    ]
    g = nx.Graph()
    base = {"steps": False, "grade": None, "sidewalk": None, "signals": None, "name": None, "length_m": 40.0}
    g.add_edge(1, 2, highway="footway", footway="sidewalk", **base)  # the sidewalk, 0 m from the report
    g.add_edge(3, 4, highway="residential", footway=None, **base)  # the road, 3 m away
    g.add_edge(4, 5, highway="footway", footway="crossing", **base)  # a crossing further north
    monkeypatch.setattr(routing, "network", lambda region: (g, nodes, None, math.radians(39)))
    monkeypatch.setattr(routing_evidence, "trust_tier", lambda region, source: "A")
    monkeypatch.setattr(routing_evidence, "PROCESSED", tmp_path)
    monkeypatch.setattr(hz, "PROCESSED", tmp_path)
    d = tmp_path / "r"
    d.mkdir()
    reqs = pd.DataFrame(
        {
            "sr_type_desc": [
                "SIDEWALK, REPAIR HAZ",
                "SIDEWALK, OBSTRUCTIONS",
                "CURBS, REPAIR",
                "SIDEWALK, REPAIR HAZ",
                "SIGN, ACCESSIBLE PARKING SIGN",
            ],
            "sr_status_flag": ["OPEN", "OPEN", "OPEN", "CLOSED", "OPEN"],
            "date_created": ["2026-11-05T00:00:00.000"] * 5,
            "latitude": ["39.00018", "39.00018", "39.00054", "39.00018", "39.00018"],
            "longitude": ["-84.0"] * 5,
        }
    )
    reqs.to_parquet(d / "cincy_311.entities.parquet")
    pd.DataFrame({"retrieved_at": ["2026-11-07T10:00:00+00:00"]}).to_parquet(d / "cincy_311.obs.parquet")
    cfg = {**hz.region_config("cincinnati"), "source": "cincy_311"}
    items, asof = hz.compute("r", date(2026, 11, 29), cfg)
    by = {(it["u"], it["v"]): it for it in items}
    assert asof == "2026-11-07"
    sidewalk = by[
        (1, 2)
    ]  # hazard (3 -> 24 days old) and obstruction both snap to the sidewalk line, 0 m away
    assert "hazardous sidewalk" in sidewalk["note"] and "sidewalk obstruction" in sidewalk["note"]
    assert 3.0 < sidewalk["mult"] <= cfg["max_multiplier"]
    assert (4, 5) in by and "broken curb" in by[(4, 5)]["note"]  # curb repair lands on the crossing
    assert (3, 4) not in by  # the road is only a fallback; closed and unrelated requests are ignored
    assert len(items) == 2
