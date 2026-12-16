"""The vector map engine (D-151): MapLibre GL JS 5.24.1, served from this repository, and our two basemap styles.

    from atlas import maplibre
    html = ... + maplibre.head() + ...      # tags for <head>: the library, its stylesheet, the styles, the adapter
    maplibre.install(site_dir)              # copies the three files the tags name into <site_dir>/vendor/

The library is 1 MB, so it is a file next to the pages (one download, shared by every page) and not inline like Leaflet.
No code comes from another host. The map tiles, fonts and icons do: tiles.openfreemap.org (see docs/decisions.md D-151).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

WEB = Path(__file__).with_name("web")
VENDOR = WEB / "vendor" / "maplibre"
STYLES = WEB / "map" / "style"
VERSION = "5.24.1"
SHA256 = (
    "a9c9e2aa36d4d5b63b131f27c1272f1a28883eeecc0eddd1e0dbfae4033bc7c9"  # maplibre-gl.js as published on npm
)
# The credit the basemap asks for, as text: links this small would be tap targets under 44 px (tests/test_map_app.py).
CREDIT = "OpenFreeMap \u00a9 OpenMapTiles \u00b7 Data from OpenStreetMap"


def basemap_js() -> str:
    """The light and dark basemap styles (scripts/make_map_style.py) as one script: window.__BASEMAP = {light, dark}.
    A script and not two JSON files, so the map also opens from a file on disk, where fetch() is refused."""
    styles = {
        n: json.loads((STYLES / f"basemap-{n}.json").read_text(encoding="utf-8")) for n in ("light", "dark")
    }
    return (
        "window.__BASEMAP="
        + json.dumps(styles, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
        + ";\n"
    )


def head(prefix: str = "vendor/", inline: bool = False) -> str:
    """Tags for <head>. The adapter (engine-gl.js) is inline; it gives the app the map calls it already uses.
    inline=True puts the library and the styles in the page too (one file, for tests): no install() needed."""
    v = VERSION
    if inline:
        lib = (
            f"<style>\n{(VENDOR / 'maplibre-gl.css').read_text(encoding='utf-8')}\n</style>\n"
            f"<script>\n{(VENDOR / 'maplibre-gl.js').read_text(encoding='utf-8')}\n</script>\n"
            f"<script>\n{basemap_js()}</script>\n"
        )
    else:
        lib = (
            f'<link rel="stylesheet" href="{prefix}maplibre-gl.css?v={v}">\n'
            f'<script src="{prefix}maplibre-gl.js?v={v}"></script>\n'
            f'<script src="{prefix}basemap.js?v={v}"></script>\n'
        )
    return (
        lib + f"<style>\n{(WEB / 'map' / 'engine-gl.css').read_text(encoding='utf-8')}\n</style>\n"
        f"<script>\n{(WEB / 'map' / 'engine-gl.js').read_text(encoding='utf-8')}\n</script>\n"
    )


def install(site: Path) -> list[Path]:
    """Put the files head() names into <site>/vendor/ (the library unchanged, with its licence beside it)."""
    out = Path(site) / "vendor"
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for name in ("maplibre-gl.js", "maplibre-gl.css", "LICENSE-maplibre.txt"):
        made.append(Path(shutil.copyfile(VENDOR / name, out / name)))
    (out / "basemap.js").write_text(basemap_js(), encoding="utf-8")
    return [*made, out / "basemap.js"]
