"""USGS 1 m DEM tile naming and gap filling (docs/routing_data_plan.md, phase 11)."""

import pytest

from atlas import dem


@pytest.mark.parametrize(
    "easting,northing,key",
    [
        (322_000, 4_306_000, "x32y431"),  # central Washington DC: the tile whose newest product is a sliver
        (322_000, 4_314_000, "x32y432"),  # northern DC
        (319_994, 4_300_001, "x31y431"),  # just west of a column edge, just north of a row edge
        (
            320_000,
            4_300_000,
            "x32y431",
        ),  # exactly on the corner: the tile to the east, the one whose north edge is 4,310 km
    ],
)
def test_tile_key(easting, northing, key):
    assert dem.tile_key(easting, northing) == key


def test_tile_key_agrees_with_a_real_product():
    # the downloaded x32y431 product covers E 319,994 to 330,006 and N 4,299,994 to 4,310,006
    assert dem.tile_key(325_000, 4_305_000) == "x32y431"
    assert dem.tile_key(325_000, 4_295_000) == "x32y430"
