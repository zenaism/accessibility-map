"""Re-render the map pages (the index and every city) with the current page template, keeping the data already inside them.

    python scripts/rerender_maps.py

Use this when only the page itself changed (design, report form): `make map` also rebuilds all the data and can change
hundreds of files. The data, title and navigation are read back out of the existing pages, so nothing else changes.
"""

import json
import re
from pathlib import Path

from atlas import dashboard_page, maplibre
from atlas.map_viewer import render

ROOT = Path(__file__).resolve().parents[1]
for name in ("index", "cincinnati", "oxford", "baltimore", "dayton", "indianapolis"):
    f = ROOT / "data" / "map" / f"{name}.html"
    old = f.read_text()
    title = re.search(r"<title>(.*?)(?: · Accessibility Map)?</title>", old).group(1)
    m = re.search(r'<span id="asof"></span>(.*?)</p></div>', old, re.S)
    nav = m.group(1) if m else ""
    if "window.__MAPDATA=" in old:  # a page of the new map app
        data = json.JSONDecoder().raw_decode(old.split("window.__MAPDATA=", 1)[1].replace("\\u003c", "<"))[0]
    else:
        raw = old.split("const DATA = ", 1)[1].split(", RATINGS = ", 1)[0]
        data = json.loads(raw.replace("\\u003c", "<"))
    new = render(data, title, nav)
    f.write_text(new)
    print(f"{name}.html: {len(old):,} -> {len(new):,} characters")

# the map engine and the basemap styles the pages load from the folder beside them (D-151, D-154)
print("vendor: " + ", ".join(p.name for p in maplibre.install(ROOT / "data" / "map")))

# the team dashboard: one page for every city, with no data in it
print(f"dashboard.html: {len(dashboard_page.write().read_text()):,} characters")
