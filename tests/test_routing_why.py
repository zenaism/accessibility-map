"""What the data says about a route (routing_data_plan.md, phase 9): why bits, crossing words, confidence."""

import pytest

from atlas import routing


def crossing(*states, **kw):
    return {"highway": "footway", "footway": "crossing", "kerb_ends": list(states), **kw}


@pytest.mark.parametrize(
    "states,level",
    [
        ([], 0),
        (["confirmed", "confirmed"], 1),
        (
            ["confirmed", "raised_conflict"],
            1,
        ),  # the city has a ramp: on file, whatever OSM says about the kerb
        (["confirmed", "unknown"], 2),
        (["unknown", "raised"], 3),
        (["raised", "noncompliant"], 4),
        (["noncompliant", "missing", "confirmed"], 5),
    ],
)
def test_ramp_level_is_the_worst_kerb_end(states, level):
    assert routing.ramp_level({"kerb_ends": states}) == level


def test_edge_why_bits():
    w = routing.WHY
    assert routing.edge_why(crossing("confirmed")) & w["rampOnFile"]
    assert routing.edge_why(crossing("unknown")) & w["rampNone"]
    assert routing.edge_why(crossing("raised")) & w["rampRaised"]
    assert routing.edge_why(crossing("noncompliant")) & w["rampFailed"]
    assert routing.edge_why(crossing("missing")) & w["rampMissing"]
    road = {
        "highway": "residential",
        "footway": None,
        "sidewalk_city": "one",
        "slope_models": 2,
        "dem_disagree": True,
    }
    assert routing.edge_why(road) == w["sidewalkCity"] | w["slopeTwo"] | w["slopeDisagree"]
    assert routing.edge_why({**road, "sidewalk_city": "none", "slope_models": 1, "dem_disagree": False}) == (
        w["sidewalkNoneCity"] | w["slopeOne"]
    )
    assert routing.edge_why(
        {"highway": "footway", "footway": None, "signals_source": "city", "steps_source": "city"}
    ) == (w["signalCity"] | w["stepsCity"])
    assert routing.edge_why({"highway": "footway", "footway": None}) == 0


def test_bits_are_distinct_powers_of_two():
    assert sorted(routing.WHY.values()) == [2**i for i in range(len(routing.WHY))]


@pytest.mark.parametrize(
    "ramp,words",
    [
        (0, "no signal"),
        (1, "no signal; curb ramp on file"),
        (2, "no signal; no curb ramp on file"),
        (3, "no signal; curb mapped as raised"),
        (4, "no signal; curb ramp failed the ADA check"),
        (5, "no signal; City inventory: no curb ramp here"),
    ],
)
def test_crossing_words_say_what_is_known_about_the_ramp(ramp, words):
    head, detail = routing._crossing_words({"kind": "marked", "ramp": ramp})
    assert head == "Cross at the marked crosswalk" and detail == words


def test_the_ramp_words_come_before_tactile_paving():
    _, detail = routing._crossing_words({"signals": True, "audible": True, "tactile": True, "ramp": 1})
    assert detail == "audible signal; curb ramp on file; tactile paving at the curb"


def edge(length, models=2, ramp_states=None, cross=False):
    e = {
        "length_m": length,
        "slope_models": models,
        "highway": "footway",
        "footway": "crossing" if cross else None,
    }
    if ramp_states is not None:
        e["kerb_ends"] = ramp_states
    return e


def test_confidence_counts_each_crossing_once_by_its_worst_end():
    path = [
        edge(50),
        edge(10, cross=True, ramp_states=["confirmed"]),  # one crossing in two pieces: the worst end counts
        edge(10, cross=True, ramp_states=["unknown"]),
        edge(50),
        edge(12, cross=True, ramp_states=["confirmed", "confirmed"]),
        edge(30, models=1),
        edge(8, models=0),
    ]
    c = routing._confidence(path)
    assert c["ramps"] == {"assessed": 2, "on_file": 1, "none": 1, "raised": 0, "failed": 0, "missing": 0}
    assert c["slope_two_pct"] == 78 and c["slope_known_pct"] == 95  # 132 and 162 of 170 m


def test_confidence_with_no_inventory_does_not_pretend():
    c = routing._confidence([edge(40, models=1, cross=True), edge(40, models=1)])
    assert c["ramps"]["assessed"] == 0 and c["slope_two_pct"] == 0 and c["slope_known_pct"] == 100
    assert (
        routing.confidence_sentence(c, 1, 0)
        == "Curb ramps are not in the data for this area. Slope from one elevation model."
    )
    assert (
        routing.confidence_sentence(c, 0, 0) == "Slope from one elevation model."
    )  # no crossings: nothing to say about ramps


def test_confidence_sentence_full():
    conf = {
        "ramps": {"assessed": 9, "on_file": 7, "none": 2, "raised": 0, "failed": 0, "missing": 0},
        "slope_two_pct": 98,
        "slope_known_pct": 100,
    }
    assert routing.confidence_sentence(conf, 9, 1) == (
        "Curb ramp on file at 7 of 9 street crossings. "
        "Slope checked with two elevation models for 98% of the route. "
        "Open City report on 1 stretch of the route."
    )
    one = {**conf, "ramps": {**conf["ramps"], "assessed": 1, "on_file": 1}}
    assert routing.confidence_sentence(one, 1, 2).startswith("Curb ramp on file at 1 of 1 street crossing. ")
    assert routing.confidence_sentence(one, 1, 2).endswith("Open City report on 2 stretches of the route.")


def test_no_grade_at_all_says_so():
    c = routing._confidence([edge(40, models=0)])
    assert routing.confidence_sentence(c, 0, 0) == "Slope not known for this route."
    assert routing._confidence([]) == {
        "ramps": {"assessed": 0, "on_file": 0, "none": 0, "raised": 0, "failed": 0, "missing": 0},
        "slope_two_pct": 0,
        "slope_known_pct": 0,
    }


def test_the_sentence_does_not_read_a_failed_or_missing_ramp_as_no_ramp():
    conf = {
        "ramps": {"assessed": 34, "on_file": 11, "none": 5, "raised": 0, "failed": 15, "missing": 3},
        "slope_two_pct": 0,
        "slope_known_pct": 100,
    }
    assert routing.confidence_sentence(conf, 34, 0) == (
        "Curb ramp on file at 11 of 34 street crossings; "
        "the City's inventory marks 15 as failing the ADA check and 3 as having no ramp. "
        "Slope from one elevation model."
    )
    one = {**conf, "ramps": {"assessed": 4, "on_file": 1, "none": 0, "raised": 2, "failed": 1, "missing": 0}}
    assert routing.confidence_sentence(one, 4, 0).startswith(
        "Curb ramp on file at 1 of 4 street crossings; "
        "the City's inventory marks 1 as failing the ADA check; 2 mapped as raised curbs."
    )
