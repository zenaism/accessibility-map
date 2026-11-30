"""A second elevation model (docs/routing_data_plan.md, phase 7): merging grades, interpolation, agreement."""

import numpy as np
import pandas as pd
import pytest

from atlas import dem_cagis, routing
from atlas import routing_evidence as ev


@pytest.mark.parametrize(
    "first,second,grade,disagree",
    [
        (None, None, None, False),
        (4.0, None, 4.0, False),  # only the first model
        (None, 6.5, 6.5, False),  # only the second
        (float("nan"), 6.5, 6.5, False),
        (4.0, 6.5, 4.0, False),  # within 3 points: the primary stands
        (4.0, 7.0, 4.0, False),  # exactly 3 points apart is still agreement
        (4.0, 7.1, 7.1, True),  # the second is steeper by more than 3: the cautious value
        (9.0, 4.0, 9.0, True),  # the first is steeper: it stays, still flagged
    ],
)
def test_merge_grades(first, second, grade, disagree):
    got, flag = routing.merge_grades(first, second)
    assert (got, flag) == (grade, disagree)


def test_a_steeper_second_model_makes_the_edge_cost_more():
    e = {
        "steps": False,
        "highway": "footway",
        "footway": "sidewalk",
        "sidewalk": None,
        "surface": None,
        "raised_kerb": False,
    }
    flat, _ = routing.merge_grades(3.0, 3.5)
    steep, _ = routing.merge_grades(3.0, 9.5)
    assert routing.penalty({**e, "grade": flat}) == 1.0
    assert routing.penalty({**e, "grade": steep}) == 6  # over the 8.33% ramp limit


def test_bilinear_interpolates_between_cell_centres_and_propagates_nodata():
    a = np.array([[0.0, 10.0], [20.0, 30.0]])
    assert dem_cagis.bilinear(a, np.array([0.0]), np.array([0.0]))[0] == 0.0
    assert dem_cagis.bilinear(a, np.array([0.5]), np.array([0.5]))[0] == 15.0
    assert dem_cagis.bilinear(a, np.array([0.0]), np.array([0.25]))[0] == 2.5
    assert dem_cagis.bilinear(a, np.array([-3.0]), np.array([9.0]))[0] == 10.0  # clipped to the edge cell
    a[1, 1] = np.nan
    assert np.isnan(dem_cagis.bilinear(a, np.array([0.5]), np.array([0.5]))[0])
    assert (
        dem_cagis.bilinear(a, np.array([0.0]), np.array([0.0]))[0] == 0.0
    )  # no nodata among its neighbours' weight


def test_tile_grid_covers_the_boundary_in_whole_tiles(monkeypatch):
    import shapely

    monkeypatch.setattr(dem_cagis, "boundary", lambda region: shapely.box(-84.60, 39.10, -84.50, 39.15))
    grid = dem_cagis.tile_grid("x")
    side = dem_cagis.CELL_FT * dem_cagis.TILE_PX
    assert grid and all(t["xmax"] - t["xmin"] == side and t["ymax"] - t["ymin"] == side for t in grid)
    assert all(t["xmin"] % side == 0 and t["ymin"] % side == 0 for t in grid)
    assert len({(t["i"], t["j"]) for t in grid}) == len(grid)


def test_sampling_without_tiles_says_what_to_run(tmp_path, monkeypatch):
    monkeypatch.setattr(dem_cagis, "DEM_DIR", tmp_path)
    with pytest.raises(FileNotFoundError, match="dem_cagis"):
        dem_cagis.sample("nowhere", np.array([-84.5]), np.array([39.1]))


def test_agreement_statistics():
    edges = pd.DataFrame(
        {
            "grade": [1.0, 4.0, 6.0, 9.0, None, 2.0],
            "grade2": [1.5, 4.5, 3.0, 9.5, 5.0, None],
        }
    )
    got = ev.dem_agreement(edges)
    assert got["with_both"] == 4  # the two rows with a missing grade are left out
    assert got["within_tolerance"] == 1.0  # the largest gap is exactly 3 points
    assert got["different_ada_band"] == 0.25  # 6.0 vs 3.0 crosses the 5% limit
    assert (
        got["first_steeper_by_more_than_tolerance"] == 0 and got["second_steeper_by_more_than_tolerance"] == 0
    )
    assert got["mean_diff_points"] == pytest.approx((0.5 + 0.5 - 3.0 + 0.5) / 4, abs=1e-3)


def test_no_second_model_means_no_agreement_file(tmp_path):
    edges = pd.DataFrame({"grade": [1.0, 2.0], "grade2": [np.nan, np.nan]})
    assert ev.dem_agreement(edges) is None
    assert ev.dem_agreement(pd.DataFrame({"grade": [1.0]})) is None
