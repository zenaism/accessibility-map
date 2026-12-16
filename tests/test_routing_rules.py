"""Price rules of routing.penalty() that come from OSM tags (docs/routing_data_plan.md, phase 1).
Pure functions: no walking network needed."""

import math

import pytest

from atlas import routing as r


def edge(**kw):
    base = {
        "steps": False,
        "grade": None,
        "highway": "footway",
        "footway": "sidewalk",
        "sidewalk": None,
        "surface": None,
        "raised_kerb": False,
        "lowered_kerb": False,
    }
    return {**base, **kw}


def test_plain_sidewalk_costs_its_length():
    assert r.penalty(edge()) == 1.0


def test_stairs_are_never_used():
    assert r.penalty(edge(steps=True)) == math.inf


@pytest.mark.parametrize("tag,mult", [("no", 20), ("limited", 2.5), ("yes", 1), ("designated", 1), (None, 1)])
def test_wheelchair_tag(tag, mult):
    assert r.penalty(edge(wheelchair=tag)) == mult


def test_wheelchair_nan_from_parquet_is_ignored():
    assert r.penalty(edge(wheelchair=float("nan"))) == 1.0


def test_wheelchair_yes_clears_the_unmapped_sidewalk_guess():
    road = {"highway": "residential", "footway": None, "sidewalk": None}
    assert r.penalty(edge(**road)) == 1.4
    assert r.penalty(edge(**road, wheelchair="yes")) == 1.0
    assert r.penalty(edge(**road, wheelchair="no")) == 20 * 1.4


@pytest.mark.parametrize(
    "v,mult",
    [
        ("bad", 2),
        ("very_bad", 4),
        ("horrible", 8),
        ("very_horrible", 8),
        ("impassable", 20),
        ("good", 1),
        ("intermediate", 1),
        (None, 1),
    ],
)
def test_smoothness(v, mult):
    assert r.penalty(edge(smoothness=v)) == mult


@pytest.mark.parametrize(
    "w,mult",
    [
        ("0.5", 3),
        (".5", 3),
        ("0.89", 3),
        ("0.9", 1.3),
        ("1", 1.3),
        ("1.19", 1.3),
        ("1.2", 1),
        ("2 m", 1),
        ("3'", 1.3),
        ("10 feet", 1),
        ("wide", 1),
        (None, 1),
    ],
)
def test_width(w, mult):
    assert r.penalty(edge(width=w)) == pytest.approx(mult)


def test_parse_width_units():
    assert r.parse_width("1.2 m") == 1.2
    assert r.parse_width("4'") == pytest.approx(1.2192, abs=1e-3)
    assert r.parse_width("10 feet") == pytest.approx(3.048, abs=1e-3)
    assert r.parse_width("1,5") == 1.5
    assert r.parse_width("about 2") is None and r.parse_width(None) is None


def test_parse_incline():
    assert r.parse_incline("6%") == 6 and r.parse_incline("-8") == 8
    assert r.parse_incline("steep") == r.STEEP_INCLINE > 8.33
    assert r.parse_incline("12°") == pytest.approx(21.26, abs=0.01)
    assert r.parse_incline("up") is None and r.parse_incline("yes") is None and r.parse_incline(None) is None


def test_lowered_kerb_discount_only_on_crossings():
    crossing = {"footway": "crossing"}
    assert r.penalty(edge(**crossing, lowered_kerb=True)) == pytest.approx(0.9)
    assert r.penalty(edge(lowered_kerb=True)) == 1.0  # an ordinary sidewalk edge touching a ramp
    assert r.penalty(edge(**crossing, raised_kerb=True, lowered_kerb=True)) == 4  # raised wins


def test_rules_stack():
    assert (
        r.penalty(edge(grade=9.0, surface="gravel", smoothness="bad", wheelchair="limited"))
        == 6 * 2 * 2 * 2.5
    )


def test_island_helps_blind_crossings_only():
    c = edge(footway="crossing", crossing="marked", island="yes")
    assert r.blind_penalty(c) == pytest.approx(2.0 * 0.9)
    assert r.blind_penalty({**c, "island": "no"}) == 2.0
    assert r.blind_penalty(edge(island="yes")) == 1.0  # not a crossing
