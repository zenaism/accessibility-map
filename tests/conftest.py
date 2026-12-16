"""The browser tests run on the vector map engine, as the live pages do (D-151, D-154). Every page the tests render
carries MapLibre inside it (atlas.map_app reads ATLAS_MAP_ENGINE, set here to maplibre-inline), Chromium starts with a
software renderer, and the basemap host is answered locally (tests/gl.py). To run them on the map before the switch:

    ATLAS_MAP_ENGINE=leaflet pytest tests/test_map_app.py
"""

import os

if os.environ.setdefault("ATLAS_MAP_ENGINE", "maplibre-inline").startswith("maplibre"):
    try:
        from playwright.sync_api import Browser, BrowserType
    except ImportError:  # no browser tests on this machine
        Browser = BrowserType = None
    if BrowserType:
        from .gl import GL_ARGS, offline_basemap

        _launch, _context, _page = BrowserType.launch, Browser.new_context, Browser.new_page

        def launch(self, *a, **k):
            k["args"] = [*(k.get("args") or []), *GL_ARGS]
            return _launch(self, *a, **k)

        def new_context(self, *a, **k):
            ctx = _context(self, *a, **k)
            offline_basemap(ctx)
            return ctx

        def new_page(self, *a, **k):
            pg = _page(self, *a, **k)
            offline_basemap(pg)
            return pg

        BrowserType.launch, Browser.new_context, Browser.new_page = launch, new_context, new_page
