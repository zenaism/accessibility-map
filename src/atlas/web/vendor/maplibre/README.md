# Vendored MapLibre GL JS

The vector map engine of the new map (D-151), copied here so no page loads code from another host.

| File | Version | Licence | Source |
|---|---|---|---|
| `maplibre-gl.js`, `maplibre-gl.css` | MapLibre GL JS 5.24.1 | BSD 3-Clause (`LICENSE-maplibre.txt`) | https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.1/dist/ |

The files are unchanged (`tests/test_vendor_maplibre.py` checks the hash of the script). `atlas.maplibre.install()` copies
them to `data/map/vendor/`, and `atlas.maplibre.head()` writes the tags that load them from there: the script is 1 MB, so
it is one shared file beside the pages and not inline like Leaflet.

Version 5 is one script that also runs on devices with the older WebGL 1. Version 6 is split into modules with a separate
worker file and needs WebGL 2, so it is left for later. To update: replace the two files, change the version and the hash
in `src/atlas/maplibre.py` and here, run the test.

The basemap style is ours (`src/atlas/web/map/style/`, built by `scripts/make_map_style.py` from the copy of OpenFreeMap's
Liberty style in `../openfreemap/`). Tiles, fonts and icons are requested from `tiles.openfreemap.org`.
