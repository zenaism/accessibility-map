# ruff: noqa: E501
"""The map app (session B1): the search-first map, place card, details, route steps and Saved places, built on the
B0 foundation (src/atlas/ui_foundation.py). One self-contained HTML page: foundation CSS and JS, map.css and map.js,
and the data inside. Leaflet and its cluster plugin are vendored (atlas.leaflet, no request to another host); the basemap is USGS.
engine="maplibre" builds the same app on the vector map instead (atlas.maplibre, D-151): MapLibre behind an adapter that answers
the Leaflet calls of map.js, an OpenFreeMap basemap, and the all-places layer drawn by the map (places-gl.js).

    from atlas.map_app import render
    html = render(data, title="Accessibility Map", nav="")

The chat assistant opens inside this page (a panel in the same window, no redirect): Ask fires atlas:open-ask and map.js opens
the embedded chat (atlas.assistant.page.embed). ask.html is only the fallback when scripts do not run. Reporting is the B2 form.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import leaflet, maplibre, regions, report_form, routing_ui
from . import ui_foundation as ui
from .assistant import page as chat_page

WEB = Path(__file__).with_name("web") / "map"
VENDOR_TILES = Path(__file__).with_name("web") / "vendor" / "pmtiles"
REPORT_FALLBACK = "#report"  # the Report tab fires atlas:open-report; no GitHub link any more
ASK_FALLBACK = "ask.html"


def _json(obj) -> str:
    return (
        json.dumps(obj, ensure_ascii=False)
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _hrefs() -> dict[str, str]:
    return {"saved": "#saved", "ask": ASK_FALLBACK, "report": REPORT_FALLBACK}


def _search() -> str:
    return (
        '<div class="topstack">'
        '<div class="search" role="search" aria-label="Search places">'
        + ui.icon("search")
        + '<input type="search" id="q" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="sug" '
        'placeholder="Search places" aria-label="Search places" autocomplete="off" enterkeyhint="search">'
        + ui.button("Clear search", "ghost", "close", icon_only=True, id="qclear", hidden=True)
        + ui.button("Filter by type", "ghost", "filter", icon_only=True, id="filter")
        + "</div>"
        '<div class="listbox" role="listbox" id="sug" aria-label="Suggestions" hidden></div>'
        # nothing under the search, on a phone (owner, 2026-12-08) and on a computer (owner, 2026-12-09). Near me is the
        # first suggestion of the search ("Places near me"); Saved, Ask and Report a problem are in the bottom bar on a
        # phone and in the top bar on a computer
        "</div>"
    )


def _core() -> str:
    """The walking-route search (routing.js + directions.js) and the visitors' street reports on it (routereports.js),
    loaded into a Web Worker by the page."""
    return (
        (routing_ui.WEB / "routing.js").read_text(encoding="utf-8")
        + "\n"
        + (routing_ui.WEB / "directions.js").read_text(encoding="utf-8")
        + "\n"
        + (routing_ui.WEB / "routereports.js").read_text(encoding="utf-8")
    )


def _engine(engine: str | None) -> str:
    """maplibre (the live pages since D-154: the vector map, library beside the page), maplibre-inline (library inside the
    page, for tests) or leaflet (the map before the switch, kept as the way back). ATLAS_MAP_ENGINE sets it for callers
    that do not pass one, so the whole test suite can run on either."""
    return engine or os.environ.get("ATLAS_MAP_ENGINE") or "maplibre"


def _map_js(engine: str = "leaflet") -> str:
    body = (
        (WEB / "map.js")
        .read_text()
        .replace("/*__VOICE__*/", (WEB / "voice.js").read_text())
        .replace("/*__STREETS__*/", (WEB / "streets.js").read_text())
        .replace("/*__NAV__*/", (WEB / "nav.js").read_text())
        .replace("/*__REGION__*/", (WEB / "regionui.js").read_text())
    )
    return (
        (WEB / ("places-gl.js" if engine.startswith("maplibre") else "places.js")).read_text()
        + "\n"
        + (WEB / "region.js").read_text()
        + "\n"
        + (WEB / "reports.js").read_text()
        + "\n"
        + (WEB / "sources.js").read_text()
        + "\n"
        + body
    )


def _tiles(engine: str = "leaflet") -> dict[str, str]:
    """Regions that have an all-places tile file (scripts/make_place_tiles.py), as paths relative to the page.
    The vector map reads the files with a tier in them (<region>_places_v2.pmtiles), the Leaflet map the first kind."""
    d = Path(__file__).resolve().parents[2] / "data" / "map" / "tiles"
    end = "_places_v2.pmtiles" if engine.startswith("maplibre") else "_places.pmtiles"
    return {f.name.removesuffix(end): "tiles/" + f.name for f in sorted(d.glob("*" + end))}


def _regions() -> list[dict]:
    """The visible cities for the switcher (atlas.regions.catalog), without the long layer lists."""
    return [{k: v for k, v in r.items() if k != "layers"} for r in regions.catalog()]


def _ratecfg() -> dict | None:
    from .map_viewer import ratings_config

    return ratings_config()


def _region_js() -> str:
    """window.atlasRegion(): the region the map is showing (the selected place, else the region nearest the map centre)."""
    return (
        "window.atlasRegion=function(){var A=window.AtlasMap,c=window.__MAPCFG;if(!A)return Object.keys(window.__MAPDATA)[0];"
        "if(A.S.region)return A.S.region;if(A.S.it&&A.S.it.p.region)return A.S.it.p.region;var m=A.map.getCenter(),best=null,bd=1e9;"
        "Object.keys(window.__MAPDATA).forEach(function(r){var v=c.view[r];if(!v)return;var d=Math.hypot((v[0][0]-m.lat)*111,(v[0][1]-m.lng)*85);if(d<bd){bd=d;best=r;}});"
        "return best||Object.keys(window.__MAPDATA)[0];};"
    )


# the team's way from the map to its dashboard: in the page for everybody, shown only by _team_js() (a team key in this
# browser). The dashboard itself checks the key; this link gives nothing away and opens nothing by itself.
TEAM_HREF = "dashboard.html"


def _team_link(*, icon_only: bool = False) -> str:
    if icon_only:
        return f'<a class="btn btn-ghost btn-icon team-link" href="{TEAM_HREF}" aria-label="Team dashboard" hidden>{ui.icon("list")}</a>'
    return f'<a class="btn btn-ghost team-link" href="{TEAM_HREF}" hidden>{ui.icon("list")}<span>Dashboard</span></a>'


def _team_js() -> str:
    return (
        "try{if(localStorage.getItem('atlas-team'))document.querySelectorAll('.team-link')"
        ".forEach(function(a){a.hidden=false;});}catch(e){}"
    )


CITY_BTN = (
    '<button type="button" class="btn btn-ghost {cls}" id="{id}" aria-haspopup="dialog" aria-expanded="false" aria-label="Choose a city">'
    '{pin}<span class="cn">Choose city</span>' + ui.icon("down") + "</button>"
)


def page_html(data: dict, title: str = "Accessibility Map", nav: str = "", engine: str | None = None) -> str:
    engine = _engine(engine)
    gl = engine.startswith("maplibre")
    cfg = {
        "view": {r["id"]: [r["center"], r["zoom"]] for r in regions.catalog()},
        "routing": routing_ui.config(),
        "title": title,
        "tiles": _tiles(engine),
    }
    chat = chat_page.embed()
    top = ui.topbar("map", _hrefs(), settings=False)
    # the city switcher sits next to the product name on desktop
    top = top.replace(
        "</span><nav",
        "</span>" + CITY_BTN.format(id="city-btn-d", cls="city-btn", pin=ui.icon("pin")) + "<nav",
        1,
    )
    saved = "<span>Saved</span></a>"
    assert top.count(saved) == 1
    top = top.replace(saved, saved + _team_link(), 1)
    body = (
        '<a class="skip" href="#panel-body">Skip to the places</a>'
        '<header class="appbar phone-bar">'
        + ui.button("Back", "ghost", "back", icon_only=True, id="back", hidden=True)
        + '<h1 class="title" id="appbar-title">Accessibility Map</h1>'
        + CITY_BTN.format(id="city-btn", cls="city-btn", pin="")
        + _team_link(icon_only=True)
        + ui.theme_toggle(id="theme-toggle")
        + "</header>"
        f'<div class="only-desktop">{top}<div class="city-pop" id="city-pop" role="region" aria-label="Cities" hidden></div></div>'
        '<main class="main"><h1 class="vh only-desktop">Accessibility Map</h1>'
        '<div class="leftcol">'
        + _search()
        + '<section class="panel" id="panel" aria-label="Places"><div class="grab"></div><div class="panel-body" id="panel-body" tabindex="-1"></div></section>'
        + "</div>"
        '<div class="mapwrap" role="region" aria-label="Map. A visual companion: every place on the map is also in the list.">'
        '<div id="map"></div>'
        '<button type="button" class="btn btn-secondary only-desktop lc-toggle" id="lc-toggle" aria-expanded="true" aria-controls="panel" aria-label="Hide places" data-label="Hide places">'
        + ui.icon("back")
        + "</button>"
        '<button type="button" class="btn btn-secondary legend-btn" id="legend-open">'
        + ui.icon("info")
        + "<span>Legend</span></button>"
        '<div class="regionpill" id="region-pill" role="status" aria-live="polite" hidden></div>'
        '<div class="zoom"><button type="button" class="btn btn-icon btn-secondary" id="zin" aria-label="Zoom in">+</button>'
        '<button type="button" class="btn btn-icon btn-secondary" id="zout" aria-label="Zoom out">\u2212</button>'
        + ui.button("Show my location", "secondary", "near", icon_only=True, id="locate")
        + (ui.button("Show all places", "secondary", "pin", icon_only=True, id="places-toggle", hidden=True) if cfg["tiles"] else "")
        + "</div>"
        '<span class="credit">'
        + (maplibre.CREDIT if gl else "USGS The National Map")
        + (" \u00b7 Places: Overture Maps" if cfg["tiles"] else "")
        + "</span></div>" + chat["html"] + "</main>"
        f'<div class="only-phone">{ui.tabbar("map", _hrefs())}</div>'
        '<p class="vh" id="live" role="status" aria-live="polite"></p><span id="asof" hidden></span>'
    )
    full_title = "Accessibility Map"   # one tab name on every page; the city shows in the page itself (D-106)
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        "<title>" + full_title + "</title>"
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
        '<meta name="description" content="Wheelchair accessibility of places, restrooms, trails and events, with sources.">\n'
        + ui.head_snippet()
        + "\n"
        + (maplibre.head(inline=engine == "maplibre-inline") if gl else leaflet.head())
        + ("<script>\n" + (VENDOR_TILES / "atlas-tiles.js").read_text() + "\n</script>\n" if cfg["tiles"] else "")
        + f"<style>\n{ui.css()}\n{(WEB / 'map.css').read_text()}\n{(WEB / 'sources.css').read_text()}\n{chat['css']}\n{report_form.css()}\n</style></head>"
        f'<body class="ax mapapp">{ui.body_snippet()}\n{body}\n'
        f"<script>{ui.js()}</script>\n"
        f"<script>window.__MAPCFG={_json(cfg)};window.__MAPDATA={_json(data)};window.__REGIONS={_json(_regions())};</script>\n"
        f"<script>window.__ROUTECORE={_json(_core())};</script>\n"
        f"<script>{chat['js']}</script>\n"
        f"<script>{_map_js(engine)}\n"
        "</script>\n"
        # B2 hook: the Rate or report form (settings, the region the map shows, the form itself)
        f"<script>{report_form.config_js(_ratecfg())}\n{_region_js()}\n{report_form.js()}\n</script>\n<script>"
        + _team_js()
        + "</script>"
        "</body></html>"
    )


def render(data: dict, title: str = "Accessibility Map", nav: str = "", switch: str = "", engine: str | None = None) -> str:
    """Same arguments as the old map_viewer.render (nav and switch are not used: the city switcher is B4).
    engine="maplibre" gives the vector map; its page needs the files of atlas.maplibre.install() beside it."""
    return page_html(data, title, nav, engine)
