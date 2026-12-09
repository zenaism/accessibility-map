"""Render the trial page of the vector map (D-150): data/map/next.html, with the data of the live index page.

    python scripts/render_next_map.py

The same app as index.html on the MapLibre engine (atlas.map_app.render(engine="maplibre")). Nothing links to the page.
The engine and the basemap styles are copied to data/map/vendor/ (atlas.maplibre.install). The live pages are not touched.
"""

import json
from pathlib import Path

from atlas import map_app, maplibre

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "data" / "map"


def main(source: str = "index", out: str = "next") -> Path:
    old = (SITE / f"{source}.html").read_text()
    data = json.JSONDecoder().raw_decode(old.split("window.__MAPDATA=", 1)[1].replace("\\u003c", "<"))[0]
    html = map_app.render(data, engine="maplibre")
    # a trial page: search engines should not list it
    html = html.replace(
        '<meta name="viewport"', '<meta name="robots" content="noindex"><meta name="viewport"', 1
    )
    f = SITE / f"{out}.html"
    f.write_text(html)
    files = maplibre.install(SITE)
    print(
        f"{f.relative_to(ROOT)}: {len(html):,} characters, {sum(len(v['features']) for v in data.values()):,} places in {len(data)} cities"
    )
    print("vendor: " + ", ".join(f"{p.name} ({p.stat().st_size / 1024:.0f} KB)" for p in files))
    return f


if __name__ == "__main__":
    main()
