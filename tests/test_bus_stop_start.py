"""A route can start at a bus stop: the nearest stop the bus operator marks for wheelchair boarding (D-141).

The city's map data carries those stops (GTFS wheelchair_boarding = 1 only). The route panel then offers "Start from:
where I am / Bus stop", the same step-free route search runs from the stop, and the stop is marked on the map. A place
with no such stop within half a mile gets no choice, and a city without stop data is unchanged."""

import pandas as pd
import pytest

from atlas import export_map

from .test_street_map import _detour_case, _open_route, open_map
from .test_street_report import GRAPH, browser, site  # noqa: F401  (fixtures: a page with the walking network)


def test_only_stops_marked_for_wheelchair_boarding_go_into_the_map_data(tmp_path, monkeypatch):
    d = tmp_path / "testcity"
    d.mkdir()
    row = {"attribute": "wheelchair_boarding", "source": "gtfs_test", "observed_at": "20261004"}
    pd.DataFrame(
        [
            {**row, "name": "VINE ST & CENTRAL PKWY", "value": "1", "lat": 39.10688, "lon": -84.51429},
            {**row, "name": "VINE ST & CENTRAL PKWY", "value": "1", "lat": 39.10688, "lon": -84.51429},  # listed twice
            {**row, "name": "Museum Center", "value": "2", "lat": 39.1096, "lon": -84.5368},
            {**row, "name": "Somewhere", "value": "0", "lat": 39.1, "lon": -84.5},
        ]
    ).to_parquet(d / "gtfs_test.obs.parquet")
    monkeypatch.setattr(export_map, "PROCESSED", tmp_path)
    got = export_map.boardable_stops("testcity")
    assert got == {
        "source": "gtfs_test",
        "feed_date": "2026-10-04",
        "stops": [{"name": "Vine St & Central Pkwy", "lat": 39.10688, "lon": -84.51429}],
    }
    (tmp_path / "nofeed").mkdir()
    assert export_map.boardable_stops("nofeed") is None


def _with_stop(pg, case, name="Test & Main", off=0.0):
    """Put one boardable stop into the city's data, at the route's start (or `off` degrees of latitude away from it)."""
    pg.evaluate(
        "([name, lat, lon]) => { window.__MAPDATA.oxford.boardable_stops = { source: 'gtfs_test', feed_date: '2026-10-04', "
        "stops: [{ name, lat, lon }] }; }",
        [name, case["spot"][0] + off, case["spot"][1]],
    )


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_the_route_can_start_at_the_bus_stop_and_go_back(browser, site):  # noqa: F811
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg)
    _with_stop(pg, case)
    _open_route(pg, case)
    group = pg.locator(".fromrow [role=radiogroup]")
    assert group.count() == 1 and [b.inner_text().strip() for b in group.locator("[role=radio]").all()] == ["Where I am", "Bus stop"]
    assert pg.get_attribute("[data-nav=from-here]", "aria-checked") == "true"
    assert "Test & Main" in pg.inner_text(".fromrow p") and "wheelchair boarding" in pg.inner_text(".fromrow p")
    here = [s.inner_text() for s in pg.locator(".routelist li").all()]
    assert pg.locator(".busstop").count() == 0
    pg.click("[data-nav=from-stop]")
    pg.wait_for_function("document.querySelector('#panel-body').innerText.includes('From the Test & Main bus stop.')", timeout=30000)
    assert pg.get_attribute("[data-nav=from-stop]", "aria-checked") == "true"
    assert [s.inner_text() for s in pg.locator(".routelist li").all()] != here
    assert pg.locator(".busstop").count() == 1  # the stop is marked on the map
    assert pg.evaluate("document.activeElement.dataset.nav") == "from-stop"  # focus stays on the choice
    for b in pg.locator(".fromrow [role=radio]").all():
        assert b.bounding_box()["height"] >= 44
    pg.click("[data-nav=from-here]")
    pg.wait_for_function("document.querySelector('#panel-body').innerText.includes('From where you were last placed.')", timeout=30000)
    assert pg.get_attribute("[data-nav=from-here]", "aria-checked") == "true"
    assert [s.inner_text() for s in pg.locator(".routelist li").all()] == here and pg.locator(".busstop").count() == 0
    assert not pg.errors


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_no_choice_without_a_marked_stop_within_half_a_mile(browser, site):  # noqa: F811
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg)
    _open_route(pg, case)  # a city without stop data: the panel is as before
    assert pg.locator(".fromrow").count() == 0
    pg.keyboard.press("Escape")
    _with_stop(pg, case, off=0.02)  # about 2 km away
    _open_route(pg, case)
    assert pg.locator(".fromrow").count() == 0 and not pg.errors


@pytest.mark.skipif(not GRAPH.exists(), reason="walking network not built")
def test_place_details_name_the_stop(browser, site):  # noqa: F811
    pg = open_map(browser, site, rows="[]")
    case = _detour_case(pg)
    _with_stop(pg, case)
    pg.evaluate("(i) => { const A = AtlasMap; A.S.it = A.ITEMS[i]; A.S.more = false; A.go('details'); }", case["i"])
    pg.click("[data-more-details]")
    assert "Nearest stop with wheelchair boarding: Test & Main, about" in pg.inner_text("#more-det")
