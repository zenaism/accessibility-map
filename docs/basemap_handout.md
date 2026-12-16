# Basemap handout: a map that shows more as you zoom in

**Update 2026-12-09:** the nine unchecked points below are settled in [map_redesign_proposal.md](map_redesign_proposal.md), and the map is built as a trial page (D-151 in [decisions.md](decisions.md)). This handout is kept as the record of the first research.

A handout for picking this work up later. It holds the research, the chosen direction, the plan and what is still unchecked. Nothing here is built: the map still uses Leaflet with the USGS basemap.

Written 2026-12-07 on the branch `routing/phase0-cincinnati-baseline` (commit `c58a138`). The decision is D-135 in [decisions.md](decisions.md); the diagram is also section 24 of [architecture.md](architecture.md).

## 1. The goal

The owner wants the map to behave like Google Maps: as you zoom in, the map itself shows more detail (buildings, house numbers, small streets) and more places appear.

## 2. Why the current map cannot do it

| Limit | Where | How it was checked (2026-12-07) |
|---|---|---|
| The USGS basemap is picture tiles and stops at zoom 16. Deeper zooms stretch the zoom 16 picture. | `src/atlas/web/map/map.js:147`, `src/atlas/web/report/report.js:238`, `src/atlas/map_viewer.py:331` (`maxNativeZoom: 16`) | A downtown Cincinnati tile answers 200 at zoom 16 and 404 at zoom 17 and 18 |
| Labels are part of the picture, so they cannot be restyled, enlarged or made dark. The map stays light in Dark mode. | [ui_handout.md](ui_handout.md) section 1 | Read from the doc |
| USGS has no vector version of this basemap. | `basemap.nationalmap.gov` service list | The list has four services, all picture caches: USGSTopo, USGSImageryOnly, USGSShadedReliefOnly, USGSHydroCached |
| The all-places layer is drawn by hand on a canvas: dots from zoom 11, names only from zoom 17, names cut at tile edges. | `src/atlas/web/map/places.js` (`FEAT_ZOOM`), D-128 | Read from the code and D-128 |

## 3. The options

| Option | Google-like result | Cost and limits | Work |
|---|---|---|---|
| 1. Keep Leaflet and USGS, tune the places layer | Partial: more places by zoom, the map itself stays coarse | $0 | Small |
| **2. MapLibre with OpenFreeMap tiles (chosen)** | Yes | $0, no key, no stated limits; run on donations with "as-is" terms | Medium to large |
| 3. MapLibre with a self-hosted map file per city (Protomaps, PMTiles on GitHub Pages) | Yes | $0 and no outside host; one example city file was 84 MB (Berlin, full zoom); GitHub refuses files over 100 MB, so this does not scale to the whole US on Pages | Large |
| 4. Google Maps JavaScript API | Exactly | Billing account and key; about 10,000 free loads a month, then paid; rejected on terms and cost in D-07 and D-08 | Large |
| 5. Mapbox, MapTiler or Stadia free tiers | Yes | A key in a public repo and monthly caps; Stadia and MapTiler free plans are non-commercial | Medium to large |

Ruled out: `protomaps-leaflet` (in maintenance mode, its own docs point to MapLibre) and OpenStreetMap's own tile servers (excluded by D-07).

## 4. The chosen direction

The owner accepted the recommendation on 2026-12-07 ("I trust your recommendation"). The recommendation was:

1. Draw the basemap with **MapLibre GL JS** from **OpenFreeMap** vector tiles (OpenStreetMap data).
2. Start with the **bridge plugin** `maplibre-gl-leaflet`, which puts the vector map under the existing Leaflet code, so pins, clusters, routes and the report form keep working.
3. Keep **USGS as the fallback** when the browser has no WebGL or the vector map fails to load.
4. **Turn off OpenFreeMap's own place labels** and draw the project's places instead, so every name on the map can be tapped and opens the project's card.

Points 2 to 4 were part of the recommendation but the owner did not answer them one by one. Confirm them before building.

```mermaid
flowchart LR
  PG[Map page]:::done --> BR[maplibre-gl-leaflet bridge]:::plan
  BR --> ML[MapLibre draws streets, buildings, house numbers]:::plan
  ML --> OF[OpenFreeMap vector tiles]:::ext
  ML --> ST[Style file in the repo<br/>Harbor colours, light and dark]:::plan
  PG --> LF[Leaflet: rated pins, clusters, routes, report form]:::done
  PM[cincinnati_places.pmtiles]:::done --> PL[Places as a MapLibre label layer<br/>names never overlap]:::plan
  PL --> ML
  PG -. no WebGL or load error .-> US[USGS picture tiles]:::ext
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef plan fill:#d6e6f8,stroke:#1565c0
  classDef ext fill:#e6e6e6,stroke:#666
```

### What OpenFreeMap gives and does not give

Checked in its tile description (`https://tiles.openfreemap.org/planet`) and its Liberty style (`https://tiles.openfreemap.org/styles/liberty`):

- Tiles go to zoom 14 and are drawn sharply at any deeper zoom, because they are shapes, not pictures.
- Buildings from zoom 13 (shape and height), house numbers at zoom 14 (the number only).
- Places: **name** (many languages), **kind** (class and subclass, which picks the icon) and **rank** (importance). The Liberty style shows them at zoom 15, 16 and 17 by rank.
- **Not included:** address, opening hours, phone, website, photos, reviews, wheelchair information.

So the basemap is layout. Place information keeps coming from the project's own data: the atlas places (with evidence) and the city-wide Overture file (name, kind, address, D-128). Opening hours, photos and reviews are not in any free source here; Google Places has them but is paid and may not be stored (D-08).

### What changes for the page

| Gain | Cost |
|---|---|
| Sharp map at every zoom | MapLibre 6.21.0 is about 1.1 MB of script plus a 0.5 MB worker (uncompressed), against 148 KB for Leaflet |
| Names placed without overlap, not cut at tile edges | Needs WebGL |
| A dark map for the sun and moon button | The browser contacts one new host, `tiles.openfreemap.org` (today it contacts only the page's host, USGS and Supabase, D-99) |
| Label size and contrast can follow the Harbor tokens | OpenStreetMap credit line is required; D-07 (USGS only) is replaced |

## 5. Plan (proposed, none of it started)

1. **Trial page, not published.** One HTML file with MapLibre, the Liberty style and Cincinnati. Answer the unchecked points in section 6 before anything else.
2. **Vendor MapLibre** next to Leaflet in `src/atlas/web/vendor/` with its licence (BSD-3-Clause), following D-99. MapLibre 6 ships as modules with a separate worker file, so it probably cannot be put inline in the page the way Leaflet is; expect files under `data/map/vendor/`.
3. **Copy the style into the repo** and edit it: Harbor colours, larger labels, a dark variant, OpenFreeMap place layers removed (`poi_r1`, `poi_r7`, `poi_r20`; decide about `poi_transit`).
4. **Swap the basemap through the bridge** in the three places listed in section 2. Add the USGS fallback and the OpenStreetMap and OpenFreeMap credit.
5. **Move the all-places layer into MapLibre** as a label layer reading `data/map/tiles/<region>_places.pmtiles`, replacing the canvas drawing in `places.js`. A tap must open the same card as today (D-132), and the linked ratings must still colour the badge (D-133).
6. **Tie the dark style** to the theme switch (D-101).
7. **Update the rest:** tests (`tests/test_vendor_leaflet` has the pattern, `ui_checks.py`), the privacy text on `about-data-collection.html` (new host), [ui_handout.md](ui_handout.md), [ui_components.md](ui_components.md), architecture section 24 (blue to green), D-07 marked superseded.
8. **Later, only if needed:** drop Leaflet fully (pins, clusters and routes drawn by MapLibre), or self-host the tiles (option 3) if OpenFreeMap becomes unreliable.

Pages are rebuilt with `python scripts/rerender_maps.py` (template only) or `make map` (all data). See [ui_handout.md](ui_handout.md).

## 6. Not checked yet

- Whether `maplibre-gl-leaflet` works with MapLibre 6.21. If not, pin an older MapLibre or skip the bridge.
- Compressed (gzip) size of MapLibre, and how it feels on a low-end phone.
- OpenFreeMap's terms page itself. "No key, no limits, no cookies, as-is" comes from its GitHub page and search summaries.
- The licence of the Liberty style, and so whether an edited copy may live in this repo.
- Whether fonts and icons should stay on OpenFreeMap's host or be copied into the repo.
- Whether the places file carries a field that can rank places (which names win when space is short). Overture has a confidence value; check what `scripts/make_place_tiles.py` keeps.
- The size of a Cincinnati extract for option 3. It needs the `pmtiles` command (not installed; `tippecanoe` is) and `pmtiles extract --dry-run`.
- Screen-reader and keyboard behaviour of the MapLibre canvas. The list-first path does not depend on the map, but check that the map is not a keyboard trap.
- The Google, Mapbox, MapTiler and Stadia numbers. They come from search summaries, some third-party; read the pricing pages before relying on them.

## 7. If OpenFreeMap has to be replaced later

Option 3 (self-hosted Protomaps) is the fallback. It is not a change of address only: Protomaps and OpenFreeMap lay out their data differently, so the style file must be swapped too. Keeping the project's own layers (places, pins, routes) separate from the basemap style keeps that swap small.

## 8. Sources

- OpenFreeMap: <https://openfreemap.org>, <https://www.github.com/hyperknot/openfreemap>
- Protomaps downloads and an extract example: <https://docs.protomaps.com/basemaps/downloads>, <https://pyviz-tutorial.readthedocs.io/en/latest/protomaps/extract.html>
- PMTiles with MapLibre on GitHub Pages: <https://til.simonwillison.net/gis/pmtiles>
- PMTiles for Leaflet (maintenance note): <https://docs.protomaps.com/pmtiles/leaflet>
- MapLibre: <https://maplibre.org/maplibre-gl-js/docs/guides/leaflet-migration-guide/>, <https://npmjs.com/package/@maplibre/maplibre-gl-leaflet>
- Google Maps Platform pricing categories: <https://developers.google.com/maps/billing-and-pricing/pricing-categories>
- Stadia limits and Mapbox pricing: <https://docs.stadiamaps.com/limits>, <https://docs.mapbox.com/accounts/overview/pricing/>
- OpenStreetMap tile policies: <https://operations.osmfoundation.org/policies/vector/>, <https://wiki.openstreetmap.org/wiki/OpenStreetMap_U.S._Tileservice>
