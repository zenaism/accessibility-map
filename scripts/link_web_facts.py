"""Put the crawler's website facts into the links files of the map, without redoing the links (D-153).

    python scripts/link_web_facts.py            # every city that has a links file
    python scripts/link_web_facts.py oxford

Reads data/processed/<region>/places_*.facts.parquet (written by `atlas extract`), keeps the facts about physical access
(the rules are in atlas.web_facts), and writes them into data/map/tiles/<region>_places_links.json. Running it again
replaces what the last run wrote. scripts/link_places.py does the same at its end.
"""

from __future__ import annotations

import json
import sys

from atlas import web_facts
from atlas.core import ROOT

OUT = ROOT / "data" / "map" / "tiles"


def main(regions: list[str]) -> None:
    for f in sorted(OUT.glob("*_places_links.json")):
        region = f.name.removesuffix("_places_links.json")
        if regions and region not in regions:
            continue
        doc = json.loads(f.read_text())
        seen = web_facts.load(region)
        kept = web_facts.for_region(region)
        web_facts.merge(doc["links"], region, kept)
        f.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False))
        n = sum(len(v) for v in kept.values())
        print(f"{region}: {len(seen)} crawler facts, {n} about physical access at {len(kept)} places -> {f.relative_to(ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1:])
