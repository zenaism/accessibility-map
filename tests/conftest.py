"""Run the browser tests on the vector map engine instead of Leaflet (D-151):

    ATLAS_MAP_ENGINE=maplibre-inline pytest tests/test_map_app.py

Without that setting this file does nothing. With it, every page the tests render uses MapLibre (atlas.map_app reads the
setting), Chromium starts with a software renderer, and the basemap host is answered locally (tests/gl.py)."""

import os

if os.environ.get("ATLAS_MAP_ENGINE", "").startswith("maplibre"):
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
