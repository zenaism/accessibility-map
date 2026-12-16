# ruff: noqa: E501
"""The map app on the vector engine (MapLibre behind the adapter, D-151) in a real browser: the same app starts, pins and
groups are drawn, the places of the city appear tier by tier with the zoom, a tap opens the card, the basemap follows the
theme, and a device that cannot draw the map keeps the list, search and cards.

The page is rendered with the engine inside it and served from a temporary site with the Oxford place tiles. The basemap
host is answered locally with empty tiles (tests/gl.py), so nothing leaves the machine."""

import json
import shutil

import pytest

from atlas import map_app
from atlas.core import ROOT

from .gl import GL_ARGS, HOST, offline_basemap, serve
from .mapdata import page_data

pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

TILES = ROOT / "data" / "map" / "tiles"
NEED = ["oxford_places_v2.pmtiles", "oxford_places_links.json", "oxford_places.json"]
pytestmark = pytest.mark.skipif(
    not all((TILES / n).exists() for n in NEED), reason="Oxford place tiles not built"
)
IDLE = "AtlasMap.map._gl.loaded() && !AtlasMap.map._gl.isMoving()"
PLACE_LAYERS = (
    "((AtlasMap.map._gl.getStyle() || {}).layers || []).filter(l => l.id.startsWith('axpl-')).map(l => l.id)"
)
NO_WEBGL = "const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (t, o) { return /webgl/.test(t) ? null : g.call(this, t, o); };"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("glsite")
    data = page_data((ROOT / "data" / "map" / "oxford.html").read_text())
    (root / "oxford.html").write_text(map_app.render(data, "Oxford", engine="maplibre-inline"))
    (root / "tiles").mkdir()
    for n in NEED:
        shutil.copy(TILES / n, root / "tiles" / n)
    url, stop = serve(root)
    yield url
    stop()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(args=GL_ARGS)
        except Exception as e:
            pytest.skip(f"Chromium not available ({e})")
        yield b
        b.close()


def open_map(browser, site, width=1280, height=800, theme="light", init=None):
    ctx = browser.new_context(viewport={"width": width, "height": height})
    ctx.add_init_script(
        f"try{{localStorage.setItem('atlas.theme','{theme}');localStorage.setItem('atlas-region','oxford')}}catch(e){{}}"
    )
    if init:
        ctx.add_init_script(init)
    offline_basemap(ctx)
    pg = ctx.new_page()
    pg.errors, pg.requests = [], []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on(
        "console",
        lambda m: (
            pg.errors.append(m.text)
            if m.type == "error" and "Failed to load resource" not in m.text
            else None
        ),
    )
    pg.on("request", lambda r: pg.requests.append(r.url))
    pg.route("**/rest/v1/rpc/*", lambda r: r.fulfill(status=200, content_type="application/json", body="[]"))
    pg.goto(f"{site}/oxford.html")
    pg.wait_for_selector("html[data-map-ready]", state="attached")
    # the engine reports its own errors (a tile or a style that failed) as an event: collect them with their message
    pg.evaluate(
        "window.__glErrors = []; if (AtlasMap.map._gl) AtlasMap.map._gl.on('error', e => __glErrors.push(String((e.error && (e.error.stack || e.error.message)) || e)))"
    )
    return pg


def clean(pg):
    """No script error, no console error, and no error reported by the engine."""
    assert not pg.errors, pg.errors
    assert pg.evaluate("window.__glErrors") == []


def settle(pg):
    pg.wait_for_timeout(150)
    pg.wait_for_function(IDLE)
    pg.wait_for_timeout(300)


def view(pg, zoom, lat=39.5095, lng=-84.7425):
    pg.evaluate(f"AtlasMap.map.setView([{lat}, {lng}], {zoom}, {{animate: false}})")
    settle(pg)


def tiers(pg):
    """The tiers of the places the map draws right now."""
    return pg.evaluate(
        f"[...new Set(AtlasMap.map._gl.queryRenderedFeatures({{layers: {PLACE_LAYERS}}}).map(f => f.properties.t))].sort()"
    )


def test_the_app_starts_on_the_vector_engine_and_keeps_its_zoom_numbers(browser, site):
    pg = open_map(browser, site)
    pg.wait_for_function("AtlasMap.S.region === 'oxford'")
    settle(pg)
    assert (
        pg.evaluate("L.atlasEngine") == "maplibre" and pg.evaluate("typeof L.GridLayer") == "undefined"
    )  # Leaflet itself is not in the page
    assert pg.evaluate("AtlasMap.map.getZoom()") == pg.evaluate(
        "__MAPCFG.view.oxford[1]"
    )  # the app's zoom, one more than the engine's
    assert pg.evaluate("AtlasMap.map._gl.getZoom()") == pg.evaluate("__MAPCFG.view.oxford[1] - 1")
    c = pg.evaluate("AtlasMap.map.getCenter()")
    assert abs(c["lat"] - 39.51) < 0.05 and abs(c["lng"] + 84.74) < 0.05
    assert "OpenStreetMap" in pg.inner_text(".credit") and "USGS" not in pg.inner_text(".credit")
    assert pg.locator("#map canvas.maplibregl-canvas").count() == 1
    clean(pg)
    hosts = {u.split("/")[2] for u in pg.requests}
    hosts = {
        h for h in hosts if not h.endswith(".supabase.co")
    }  # the lookups of reported problems, answered above
    assert hosts <= {site.split("/")[2], HOST}, hosts  # this site and the basemap host, nothing else


def test_pins_groups_and_the_card_work_as_before(browser, site):
    pg = open_map(browser, site)
    pg.wait_for_function("AtlasMap.S.region === 'oxford'")
    assert pg.locator("#map .pinc").count() == 0  # search first: no pins until something is asked for
    pg.get_by_role("button", name="Browse A to Z").click()
    settle(pg)
    groups = pg.locator("#map .cluster")
    assert (
        groups.count() >= 3
        and sum(int(g.inner_text()) for g in groups.all()) + pg.locator("#map .pinc").count() >= 100
    )
    assert pg.evaluate(
        "[...document.querySelectorAll('#map .leaflet-marker-icon')].every(e => e.getAttribute('aria-hidden') === 'true')"
    )  # the list is the accessible route
    before = pg.evaluate("AtlasMap.map.getZoom()")
    groups.first.click()
    settle(pg)
    assert pg.evaluate("AtlasMap.map.getZoom()") > before  # a tap on a group zooms into it
    view(pg, 17)
    assert (
        pg.locator("#map .cluster").count() == 0 and pg.locator("#map .pinc").count() >= 10
    )  # close up every pin stands alone
    assert pg.evaluate("document.querySelector('#map').classList.contains('zlab')")  # and wears its name
    pg.locator("#map .axgl-marker:has(.pinc)").first.click()
    pg.wait_for_selector("#panel-body .place")
    assert (
        pg.locator("#map .pinc.sel").count() == 1 and pg.get_by_role("button", name="Route here").count() == 1
    )
    clean(pg)


def test_more_places_appear_with_each_zoom_step_and_a_tap_opens_the_card(browser, site):
    pg = open_map(browser, site)
    pg.wait_for_function("AtlasMap.S.region === 'oxford'")
    pg.wait_for_function(
        f"{PLACE_LAYERS}.length === 3"
    )  # one layer for each tier, for the city the map is in
    view(pg, 13)
    assert tiers(pg) == []  # the whole town: no place names yet
    view(pg, 14)
    assert tiers(pg) == [1]  # landmarks first
    view(pg, 16)
    assert tiers(pg) == [1, 2]  # then the places people visit
    view(pg, 18)
    assert tiers(pg) == [1, 2, 3]  # then everything
    links = json.loads((TILES / "oxford_places_links.json").read_text())["links"]
    twins = [k for k, v in links.items() if "a" in v]
    drawn = pg.evaluate(
        f"AtlasMap.map._gl.queryRenderedFeatures({{layers: {PLACE_LAYERS}}}).map(f => f.properties.i)"
    )
    assert (
        twins and len(drawn) > 20 and not set(drawn) & set(twins)
    )  # a place that is already an atlas pin is not drawn twice
    spot = pg.evaluate(
        f"""(() => {{ const gl = AtlasMap.map._gl, r = gl.getCanvas().getBoundingClientRect();
        const fs = gl.queryRenderedFeatures({{layers: {PLACE_LAYERS}}});
        const lone = fs.filter(f => {{ const p = gl.project(f.geometry.coordinates); return fs.every(o => o === f || o.properties.i === f.properties.i || Math.hypot(gl.project(o.geometry.coordinates).x - p.x, gl.project(o.geometry.coordinates).y - p.y) > 30); }});
        for (const f of lone) {{ const p = gl.project(f.geometry.coordinates); if (p.x > 80 && p.y > 80 && p.x < r.width - 120 && p.y < r.height - 120) return [r.left + p.x, r.top + p.y, f.properties.n]; }} return null; }})()"""
    )
    assert spot, "no free-standing place dot in view"
    pg.mouse.click(spot[0], spot[1])
    pg.wait_for_selector("#panel-body .place")
    text = pg.inner_text("#panel-body")
    assert spot[2] in text and "No accessibility information yet" in text
    pg.evaluate(
        "document.querySelector('#places-toggle').click()"
    )  # the switch hides the layer and shows it again
    assert pg.evaluate(
        f"{PLACE_LAYERS}.every(id => AtlasMap.map._gl.getLayoutProperty(id, 'visibility') === 'none')"
    )
    pg.evaluate("document.querySelector('#places-toggle').click()")
    assert pg.evaluate(
        f"{PLACE_LAYERS}.every(id => AtlasMap.map._gl.getLayoutProperty(id, 'visibility') === 'visible')"
    )
    clean(pg)


def test_only_the_city_in_view_is_downloaded(browser, site):
    pg = open_map(browser, site)
    pg.wait_for_function("AtlasMap.S.region === 'oxford'")
    pg.wait_for_function(f"{PLACE_LAYERS}.length === 3")
    asked = {u.rsplit("/", 1)[1].split("_")[0] for u in pg.requests if "/tiles/" in u}
    assert asked == {"oxford"}, asked  # not the files of the other cities
    assert not [
        u for u in pg.requests if u.endswith("_places.json")
    ]  # the search index waits until someone types


def test_the_basemap_follows_the_theme_and_our_layers_come_back(browser, site):
    pg = open_map(browser, site)
    pg.wait_for_function("AtlasMap.S.region === 'oxford'")
    pg.get_by_role("button", name="Browse A to Z").click()
    view(pg, 17)
    pins = pg.locator("#map .pinc").count()
    light = pg.evaluate("AtlasMap.map._gl.getStyle().name")
    pg.evaluate("atlasTheme.set('dark')")
    pg.wait_for_function(
        "(AtlasMap.map._gl.getStyle() || {name: %s}).name !== %s" % (json.dumps(light), json.dumps(light))
    )
    pg.wait_for_function(f"{PLACE_LAYERS}.length === 3")
    settle(pg)
    assert "dark" in pg.evaluate("AtlasMap.map._gl.getStyle().name")
    assert pg.locator("#map .pinc").count() == pins and tiers(
        pg
    )  # pins stay, the places are drawn again on the new basemap
    bg = pg.evaluate("getComputedStyle(document.querySelector('#map')).backgroundColor")
    assert sum(int(n) for n in bg[4:-1].split(",")) < 200, bg  # a dark ground behind the tiles
    clean(pg)


def test_a_route_is_drawn_on_the_vector_map(browser, site):
    graph = ROOT / "data" / "map" / "routing" / "oxford.graph.json"
    if not graph.exists():
        pytest.skip("walking graph not exported")
    pg = open_map(browser, site)
    pg.wait_for_function("AtlasMap.S.region === 'oxford'")
    pg.evaluate(
        "AtlasMap.map._gl.addSource('probe', {type: 'geojson', data: {type: 'FeatureCollection', features: []}})"
    )  # ours are named ax1, ax2...
    before = pg.evaluate(
        "Object.keys(AtlasMap.map._gl.getStyle().sources).filter(s => /^ax\\d+$/.test(s)).length"
    )
    pg.evaluate(
        "L.polyline([[39.509, -84.745], [39.511, -84.74]], {color: '#0B6E75', weight: 6, dashArray: '0 15'}).addTo(AtlasMap.map)"
    )
    pg.evaluate(
        "L.circle([39.51, -84.742], {radius: 30, color: '#0B6E75', fillOpacity: 0.15}).addTo(AtlasMap.map)"
    )
    settle(pg)
    after = pg.evaluate(
        "Object.keys(AtlasMap.map._gl.getStyle().sources).filter(s => /^ax\\d+$/.test(s)).length"
    )
    assert after == before + 2
    line = pg.evaluate(
        "AtlasMap.map._gl.getStyle().layers.find(l => l.type === 'line' && /^ax\\d+$/.test(l.id) && l.paint['line-dasharray'])"
    )
    assert line["paint"]["line-width"] == 6 and line["paint"]["line-dasharray"] == [
        0,
        2.5,
    ]  # Leaflet's pixels become line widths
    clean(pg)


def test_without_webgl_the_list_search_and_cards_still_work(browser, site):
    pg = open_map(browser, site, init=NO_WEBGL)
    pg.wait_for_function("AtlasMap.S.region === 'oxford'")
    assert pg.evaluate("AtlasMap.map._gl") is None
    assert "cannot be drawn on this device" in pg.inner_text("#map .nomap")
    pg.get_by_role("button", name="Browse A to Z").click()
    pg.wait_for_selector("#rows")
    assert pg.locator("#rows [data-open]").count() >= 10
    pg.locator("#rows [data-open]").first.click()
    pg.wait_for_selector("#panel-body .place")
    assert pg.get_by_role("button", name="More details").count() == 1
    pg.evaluate(
        "document.querySelector('#zin').click(); document.querySelector('#zout').click(); atlasTheme.set('dark')"
    )  # nothing to move, nothing breaks
    clean(pg)


def test_a_fact_read_on_the_place_s_website_shows_in_its_own_box(browser, site):
    """Oxford Country Club is in the city-wide list only; the crawler read one access fact on its website (D-153)."""
    links = json.loads((TILES / "oxford_places_links.json").read_text())["links"]
    club = [k for k, v in links.items() if v.get("f") and not k.startswith("@")]
    if not club:
        pytest.skip("no website facts in the Oxford links file")
    fact = links[club[0]]["f"][0]
    pg = open_map(browser, site, width=390, height=844)
    settle(pg)
    name = pg.evaluate(f"AtlasMap.map && fetch('tiles/oxford_places.json').then(r => r.json()).then(j => j.r.find(x => x[5] === {club[0]!r})[0])")
    pg.fill("#q", name)
    pg.wait_for_selector(f'#sug .opt-row:has-text("{name}")')
    pg.locator(f'#sug .opt-row:has-text("{name}")').first.click()
    pg.wait_for_selector(".place")
    assert "No accessibility information yet" not in pg.locator("#panel-body").inner_text()
    assert "Partly accessible" in pg.locator(".place").inner_text()
    pg.get_by_role("button", name="More details").click()
    pg.wait_for_selector(".srcbox")
    box = pg.locator(".srcbox").inner_text()
    assert fact["quote"][:60] in box and fact["attribute"].split()[-1].lower() in box.lower()
    assert pg.locator(".srcbox a").first.get_attribute("href") == fact["source"]
    clean(pg)
