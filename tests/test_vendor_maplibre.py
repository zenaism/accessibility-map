# ruff: noqa: E501
"""The vector map engine is served from this repository, unchanged, with its licence; the basemap styles are ours (D-151)."""

import hashlib
import importlib.util
import json
import re

from atlas import map_app, maplibre
from atlas.core import ROOT

EMPTY = {"oxford": {"generated": "x", "features": []}}


def test_the_vendored_files_and_licences_are_present_and_unchanged():
    names = {p.name for p in maplibre.VENDOR.iterdir()}
    assert {"maplibre-gl.js", "maplibre-gl.css", "LICENSE-maplibre.txt", "README.md"} <= names
    assert "MapLibre contributors" in (maplibre.VENDOR / "LICENSE-maplibre.txt").read_text()
    js = maplibre.VENDOR / "maplibre-gl.js"
    assert f"v{maplibre.VERSION}" in js.read_text()[:400]
    assert (
        hashlib.sha256(js.read_bytes()).hexdigest() == maplibre.SHA256
    )  # the file published on npm, byte for byte
    liberty = maplibre.WEB / "vendor" / "openfreemap"
    assert "CC BY 4.0" in (liberty / "LICENSE-styles.md").read_text() and (liberty / "liberty.json").exists()


def test_the_basemap_styles_are_built_from_liberty_with_our_changes():
    spec = importlib.util.spec_from_file_location("make_map_style", ROOT / "scripts" / "make_map_style.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    light = mod.light_style()
    saved = {n: json.loads((maplibre.STYLES / f"basemap-{n}.json").read_text()) for n in ("light", "dark")}
    assert saved["light"] == light and saved["dark"] == mod.dark_style(
        light
    )  # rerun the script after editing it
    ids = [layer["id"] for layer in light["layers"]]
    assert not {"poi_r1", "poi_r7", "poi_r20", "building-3d"} & set(
        ids
    )  # every place name on the map is one of ours
    assert "poi_transit" in ids and ids.index("atlas_housenumber") == ids.index("building") + 1
    assert "CC BY 4.0" in light["metadata"]["atlas:licence"]
    dark = saved["dark"]
    assert all(s["type"] != "raster" for s in dark["sources"].values())
    ground = mod.parse(
        next(layer for layer in dark["layers"] if layer["id"] == "background")["paint"]["background-color"]
    )
    assert ground[2] < 0.2  # a dark ground


def test_the_place_tiers_follow_the_kind_of_place():
    spec = importlib.util.spec_from_file_location(
        "make_place_tiles", ROOT / "scripts" / "make_place_tiles.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.tier("hospital", "health_care>hospital") == 1 and mod.tier("library", "education>library") == 1
    assert (
        mod.tier("restaurant", "food_and_drink>restaurant") == 2
        and mod.tier("dentist", "health_care>dentist") == 2
    )
    assert mod.tier("lawn_service", "services_and_business>home_service") == 3 and mod.tier(None, None) == 3


def test_the_vector_page_names_no_other_host_for_code_and_the_map_before_the_switch_still_builds():
    html = map_app.render(EMPTY, engine="maplibre")
    assert 'src="vendor/maplibre-gl.js' in html and "atlasEngine" in html and "Leaflet 1.9.4" not in html
    assert "Data from OpenStreetMap" in html and "OpenFreeMap" in html
    for tag in re.findall(r"<(?:script|link)[^>]+>", html):
        assert not re.search(r"(src|href)=\"https?://", tag), tag
    inline = map_app.render(EMPTY, engine="maplibre-inline")
    assert (
        "vendor/maplibre-gl.js" not in inline and "MapLibre GL JS" in inline and "window.__BASEMAP=" in inline
    )
    old = map_app.render(EMPTY, engine="leaflet")
    assert "Leaflet 1.9.4" in old and "MapLibre GL JS" not in old and "USGS The National Map" in old
    assert "MapLibre GL JS" in map_app.render(EMPTY, engine="maplibre-inline") and map_app._engine(None).startswith("maplibre")


def test_install_copies_the_engine_beside_the_pages(tmp_path):
    files = maplibre.install(tmp_path)
    assert {f.name for f in files} == {
        "maplibre-gl.js",
        "maplibre-gl.css",
        "LICENSE-maplibre.txt",
        "basemap.js",
    }
    assert (tmp_path / "vendor" / "maplibre-gl.js").read_bytes() == (
        maplibre.VENDOR / "maplibre-gl.js"
    ).read_bytes()
    assert (tmp_path / "vendor" / "basemap.js").read_text().startswith("window.__BASEMAP={")
