# Map redesign proposal: zoom-based detail and multi-source place cards

Written 2026-12-08. A proposal for review: **nothing here is built**. This file is a copy of the Claude Doc [Map redesign proposal](https://claude.ai/artifact/JWLYrFi19PVMTFTdYD29vx), made so it can be previewed in the repo. Earlier research is in [basemap_handout.md](basemap_handout.md); the decision it revises is D-135 in [decisions.md](decisions.md).

## Summary

The best way to get a Google-Maps-like map at $0 is to redraw the whole map with MapLibre on free OpenFreeMap tiles, score the places so more appear with each zoom step, and feed the place card from one sources file per city.

- **The basemap direction was already chosen** on 2026-12-07 (decision D-135). This research confirms it and changes three details: no Leaflet bridge, no USGS spare map, and house numbers need one added layer.
- **The card by source is new.** It keeps the answer rows on top and adds one box per source underneath. A sketch is in the place card section.
- **The crawler's facts are not on the map today.** Of 31 facts extracted from venue websites, only 1 is about physical access. The extraction needs a filter before its facts go on the map.
- **Cards will look thin at first.** Outside Oxford almost every place has a single source, OpenStreetMap.
- **Nothing is built.** Six yes-or-no decisions at the end of this document come before any code.

## The request

Three things, in the owner's words from 2026-12-07 and 2026-12-08:

1. **A nice map, like Google Maps.** Streets, buildings and labels that look sharp at any zoom.
2. **More information as you zoom in.** Few places when the whole city is in view; more places, names and detail with each step closer.
3. **A place card that shows what each source says.** Tapping a place shows the information gathered about it, grouped by where it came from, including the pages the web crawler read.

## What exists today

The direction for the basemap was already chosen on 2026-12-07; the place card by source and the crawler link are new and have no plan yet.

### Documents reviewed

| Document | What it settles | What it leaves open |
| --- | --- | --- |
| `docs/basemap_handout.md` and decision D-135 | Move from USGS picture tiles to a vector map drawn by MapLibre, with OpenFreeMap tiles. Accepted, not built. | Nine unchecked points: the Leaflet bridge, OpenFreeMap terms, style licence, size on phones, screen-reader behaviour. Three parts of the recommendation were never confirmed one by one. |
| D-128, D-132, D-133 | Every Overture place in Cincinnati is on the map from one tile file. Any of them can be opened, rated and reported. They are linked to atlas and OpenStreetMap places by name and location. | Only Cincinnati has the file. Places have no importance order, so nothing decides which appear first. |
| D-136 and `docs/design/map/` | The place card layout (variant A, list) and the visitor reports box with photos. | The card lists facts by topic. It does not group by source. |
| `docs/architecture.md` sections 23 and 24 | Diagrams of the all-places layer and the planned basemap. | Section 24 shows the bridge path only. |

### The map today

- **Engine:** Leaflet 1.9.4 with marker clusters, all files inside the page.
- **Basemap:** USGS picture tiles. They stop at zoom 16; closer zooms stretch the same picture. No buildings, no house numbers, no dark version.
- **Places layer:** 81,325 Cincinnati places drawn by hand on a canvas from an 11.9 MB tile file. Dots from zoom 11, pin shapes from zoom 15, names from zoom 17. Names are cut at tile edges.
- **Place card:** entrance, restroom and parking rows, then "Other facts". Each fact already carries a source link, a date and sometimes a word-for-word quote.

### What the data holds per place

Counted on 2026-12-08 from the published map files.

| City | Rated places | No facts | One source | Two or more sources |
| --- | --- | --- | --- | --- |
| Cincinnati | 473 | 206 | 257 | 10 |
| Oxford | 176 | 14 | 96 | 66 |
| Baltimore | 515 | 84 | 431 | 0 |
| Dayton | 190 | 103 | 87 | 0 |
| Indianapolis | 752 | 89 | 663 | 0 |

Outside Oxford the one source is almost always OpenStreetMap. A card grouped by source will look thin until more sources reach the map.

### The crawler gap

The facts the web crawler extracts from place websites do not reach the map. The crawler wrote 141 pages from 21 Oxford restaurant sites and 140 pages from 24 Oxford venue sites, giving 29 extracted facts, already matched to places. Baltimore has 65 pages and 2 facts. The map build reads only the older hand-built files in `data/extracted/`, so none of these 31 facts are shown. Read one by one on 2026-12-08, only 1 of the 29 Oxford facts is about physical access: accessible parking at Oxford Country Club. The others are website accessibility statements, privacy policy lines and school drop-off notes. Closing this gap means a quality filter first, then the link to the map.

## Options researched

Four choices make up the design: the map engine, where the basemap tiles come from, which MapLibre version, and how place details reach the card. Every option below costs $0 unless it says otherwise. Facts were checked on 2026-12-08 on the pages linked.

### 1. The map engine

| Option | Shows more as you zoom | What it costs | Verdict |
| --- | --- | --- | --- |
| Keep Leaflet and USGS, tune the places layer | No. The basemap is a picture that stops at zoom 16 | Small change | Rejected: does not meet the request |
| Leaflet with the [maplibre-gl-leaflet](https://github.com/maplibre/maplibre-gl-leaflet) bridge (first step in D-135) | The basemap yes. During a zoom the picture is only stretched and redrawn at the end. Its README lists "slower performances" and no rotation. Taps on places need a fix that is not released yet | Two engines loaded at once. No path to Leaflet 2 | Not recommended |
| **[MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) only** | Yes. One engine draws the basemap, the places, the pins and the routes | About 90 Leaflet calls in 5 files to rewrite. Script grows from 148 KB to about 1.06 MB (276 KB compressed) | **Recommended** |
| [OpenLayers with ol-mapbox-style](https://github.com/openlayers/ol-mapbox-style) | Partly. It cannot use the standard label fonts | A second style system to keep up with | Rejected |
| [protomaps-leaflet](https://github.com/protomaps/protomaps-leaflet) | Yes | Its README says it is in maintenance mode and points to MapLibre | Rejected |
| Google Maps JavaScript API | Yes | Key and billing account. [10,000 free loads a month, then $7 per 1,000](https://developers.google.com/maps/billing-and-pricing/pricing). Its [terms](https://cloud.google.com/maps-platform/terms) forbid saving business names and addresses | Rejected (D-08) |

### 2. Where the basemap tiles come from

| Source | Key | Limits and terms | Detail | Risk |
| --- | --- | --- | --- | --- |
| **[OpenFreeMap](https://openfreemap.org/)** | No | No request limit. [Terms](https://openfreemap.org/tos/): as-is, may end without notice. Credit line required | Whole US now. Buildings from zoom 13, house numbers in the data | One maintainer, funded by sponsors |
| **[Protomaps](https://docs.protomaps.com/basemaps/downloads) file per metro on GitHub Pages** | No | 100 MB per file, 1 GB per site | Buildings, places, addresses. Cincinnati metro with Oxford: 36 MB to zoom 14, 80 MB to zoom 15 | Lowest: no outside host. The whole US is 19 GB, too big for Pages |
| [OpenStreetMap Foundation vector tiles](https://operations.osmfoundation.org/policies/vector/) | No | Best effort, access may be withdrawn | Buildings, addresses, places | Policy can change |
| [VersaTiles](https://versatiles.org/) public server | No | Rate limited, "can be slow or down" | House numbers from zoom 17 | Says it is underfunded |
| [OpenStreetMap US tiles](https://tiles.openstreetmap.us/usage-policy/) | No | Rate limited, experimental | Bring your own style | May end without notice |
| MapTiler, Stadia, Mapbox, Esri, TomTom | Yes | Monthly caps; several are non-commercial only | High | A key in a public repo |
| USGS The National Map (today) | No | None | Picture tiles to zoom 16, [no vector version](https://basemap.nationalmap.gov/arcgis/rest/services) | Stable but coarse |

OpenFreeMap stays the first choice from D-135, and a Protomaps file per metro is the fallback. One finding changes the earlier handout: none of OpenFreeMap's ready-made styles draws house numbers, so the project's copy of the style needs one added layer.

### 3. Which MapLibre version

| | Version 5.24.1 (2026-11-11) | Version 6.21.0 (2026-12-04) |
| --- | --- | --- |
| Files | One script, loaded like Leaflet today | Two module files; cannot be placed inside the page |
| Size compressed | 276 KB | 303 KB plus a 151 KB worker |
| Devices | Works with older graphics support | [Needs WebGL2](https://caniuse.com/webgl2), about 97% of browsers |
| Opening a page from disk | Works | Module files do not load from disk |
| Still updated | Yes, on its own release line | Yes, the main line |

Version 5 fits how the pages are built today. Version 6 is where new features land. Sizes and dates are from [the npm registry](https://registry.npmjs.org/maplibre-gl) and [the migration guide](https://github.com/maplibre/maplibre-gl-js/blob/main/docs/guides/v5-to-v6-migration-guide.md).

### 4. How place details reach the card

| Option | How it works | Verdict |
| --- | --- | --- |
| Everything inside the map tiles | Every fact and quote travels with every tile | Rejected: tiles grow, and most places have no facts |
| **Light tiles plus one sources file per city** | Tiles carry id, name, kind, score and rating. The card reads the place's record from a file loaded once per city | **Recommended** |
| Ask the database for each place | One request per tap | Rejected: tells a server which place was opened |

## Recommendation

Move the whole map to MapLibre in one engine, keep OpenFreeMap for the basemap, score the places so they appear by zoom, and feed the card from one sources file per city.

![Proposed architecture: four data paths and one new map engine](figures/map_redesign_architecture.png)

Each row is one path from data to screen. Only the first row touches an outside host; the other three are files in the project's own repo.

### The five choices

| Choice | Recommendation | Why |
| --- | --- | --- |
| Engine | MapLibre only, no Leaflet bridge | The bridge keeps two engines, stretches the map during zoom and needs an unreleased fix for taps. The Leaflet code to move is small: about 90 calls in 5 files |
| MapLibre version | 5.24.1 now, 6 later | One script file fits the page builder and tests as they are. Moving to 6 later is a version change, not a redesign |
| Basemap | OpenFreeMap, with an edited copy of its Liberty style in the repo | No key, no limit, whole US, so it fits the national plan. Fonts and icons are copied into the repo, so only the tiles depend on the outside host |
| Places | Rebuild the places tiles with a score and a first zoom per place, for all five cities | Today only Cincinnati has the file, and nothing decides who shows first |
| Card | Answer rows first, then one box per source, from a sources file built with the map | Shows who said what without a request per place. Brings the crawler's facts onto the map |

### What this changes in D-135

D-135 chose MapLibre with OpenFreeMap, and that stands. Three of its details change, and none of the three was confirmed when it was written:

1. **No bridge.** The move goes straight to MapLibre.
2. **No USGS fallback inside the map.** MapLibre cannot draw without graphics support, even picture tiles. A device without it gets the list, search, cards and written directions, with one line saying the map cannot be drawn. Keeping Leaflet as a second map for those devices would mean building every pin and route twice.
3. **House numbers need a layer added** to the style; they do not come ready-made.

OpenFreeMap's own place labels stay off, as D-135 proposed, so every name on the map is one of the project's places and opens the project's card.

### What does not change

The data pipeline, the atlas files, ratings and reports in Supabase, routing, the assistant, the Harbor look, and the list-first path for screen-reader and keyboard users. Map features stay hidden from screen readers as they are today; the list carries them.

## What appears at each zoom

Each step closer adds one layer of detail, in two tracks at once: the basemap draws more of the street, and the project's own places and access data fill in.

| Zoom | You see about | The map itself adds | Places added | Access detail added |
| --- | --- | --- | --- | --- |
| 10 to 12 | The whole city | Highways, main roads, neighbourhood names, parks, water | Rated places as numbered groups | Street problems as groups |
| 13 to 14 | A district | Through streets, first building outlines | Rated places as single pins with their rating symbol. Landmarks by name: hospitals, museums, stations, universities | |
| 15 to 16 | A few streets | Every street name, every building | Places people visit: food, shops, clinics, parks, worship, culture. Icon and name where there is room | Each street problem by itself |
| 17 to 18 | One block | House numbers | Every place, including offices and services | Building entrances, step-free or not |
| 19 and closer | One building | The same, drawn sharp | Every name that fits | Stairs, curb ramps, crossing signals |

The city opens at zoom 12, as it does today. The last column is the part a general map does not have, and it is the later phase: the data exists for Cincinnati in the routing files but is not drawn yet.

### How a place earns an early spot

No person picks which places show first. A score is computed when the tile file is built, from three things already in the data:

1. **It has access facts.** A rated place always shows from zoom 13 and wins space over an unrated one.
2. **Its kind.** Overture gives every place a category tree. Landmarks come first, then places people visit (about 43,000 in Cincinnati), then services and offices (about 38,000).
3. **Overture's confidence value** breaks ties.

The map engine then places names so they never overlap, keeping the higher score when two collide. This replaces today's hand-drawn canvas layer, where names are first come, first placed and cut at tile edges.

### What stays list-first

The results list, search and the place card do not depend on zoom. A screen-reader or keyboard user reaches every place without the map, as today.

## The place card

The card keeps answering "can I get in?" first, then lists one box per source underneath, so a reader sees both the answer and who said it.

![Sketch of the proposed place card: answer rows, then one box per source](figures/map_redesign_card_sketch.png)

The top rows are today's card. The boxes under "From 3 sources" are new: each source gets its own box with its date and its own words. The place and its facts in the sketch are made-up sample data.

### What can fill a source box

| Source | What it says about a place | On the map today |
| --- | --- | --- |
| OpenStreetMap | Wheelchair, entrance, restroom and parking tags | Yes, all five cities |
| Venue websites read by the crawler | Word-for-word quotes about ramps, restrooms, parking | No. 31 facts are extracted; 1 is usable as it stands |
| City and government data | Curb ramps, 311 reports, park and facility lists | Cincinnati and Oxford |
| Tourism, trail and university sites | Venue and trail access notes | Cincinnati and Oxford |
| Visitors | Stars, problem reports, photos | Yes (D-136) |
| Overture | Name, kind, address, website, phone. No access facts | Name, kind and address only |

### Rules the card keeps

- **Status words come from the trust rating that already exists:** confirmed, reported, unknown. When two sources disagree, both boxes show and the row says so.
- **No small print.** The box heading names the source; there are no disclaimer lines under it.
- **Regular-weight text**, soft boxes, the Harbor style.
- **One download per city, not per place.** Opening a place tells no server which place it was, the same rule as the visitor reports.
- **A place with one source shows one box.** Nothing is padded.

### Layout choices to draw before building

Three layouts are possible: by topic only with a source count on each row, by source only, or the mix drawn above (recommended). Phase 0 of the plan draws all three as real-page mock-ups with the same sample place, for the owner to pick.

## Implementation plan

**Status 2026-12-09 (D-151):** phases 2, 3 and 4 are built together as the trial page `data/map/next.html`, with one change: the app's files were not rewritten for MapLibre. An adapter (`src/atlas/web/map/engine-gl.js`) answers their Leaflet calls, so Leaflet stays in the repository until the live pages switch. Phase 0 and phase 1 followed the same day: three layouts were drawn, the owner chose C, and the details by source are built (D-152); the crawler's facts are joined after an automatic filter (D-153: 1 of 29 passes today). Phase 5, the switch of the live pages, was done on 2026-12-09 at the owner's request (D-154), before the checks on real devices. The checks on a real phone, in Firefox, with a keyboard only and with a screen reader are not done.

Six phases, each one visible and checkable before the next starts. The live pages do not change until phase 5; everything before it is built on its own branch and shown on a trial page.

| Phase | What gets built | What you can look at | Check before moving on |
| --- | --- | --- | --- |
| 0. Pick | Real-page mock-ups: three card layouts, and the map look in light and dark | One HTML page with the options side by side | Owner picks; the choices are logged in `docs/decisions.md` |
| 1. Card by source | The sources file per city, with the crawler's facts joined in after a filter that keeps only physical-access facts. The card in the chosen layout, on the current map | The card on a trial copy of the Oxford page, where 66 places have two or more sources | Every box links to its page; unknown still reads as unknown |
| 2. Trial map | MapLibre with OpenFreeMap and the edited style, Cincinnati, basemap only | A trial page not linked from the site | Real phone, real Firefox, keyboard only, and a device with graphics support turned off |
| 3. Places by zoom | Places tiles rebuilt with a score for all five cities. Names placed by the engine. A tap opens the card | The trial page at each zoom step from the table above | Rated places always win space; a tap on any name opens the right place |
| 4. Everything else moves | Pins, groups, routes, live location, street problems and the report form's location picker drawn by MapLibre. Dark map tied to the sun and moon button. Leaflet removed | The full trial page, used like the live one | All current map tests pass on the new engine |
| 5. Switch | The live pages use the new map. Docs, tests, the privacy text and the map credit line updated | The live site | One week of normal use without a new problem |

Phase 1 comes first on purpose: it does not depend on the new engine, it puts the crawler's work on screen, and it carries no risk to the map.

### Later, not in this plan

- Access detail at the closest zoom: entrances, stairs, curb ramps, crossing signals.
- Crawling many more venue websites. Overture lists a website for 68,594 of Cincinnati's 84,216 open places, so the reach is large, but it is a data job with its own plan.
- A rehearsal of the Protomaps fallback: cut one metro file and load it, so a switch away from OpenFreeMap is a known step.
- MapLibre 6.

## Risks and open decisions

### Risks

| Risk | How likely it matters | What limits it |
| --- | --- | --- |
| OpenFreeMap slows down or closes. Its terms allow ending without notice | Low now: active this month, sponsored bandwidth. One maintainer | The fallback is a Protomaps file per metro on GitHub Pages (36 to 80 MB for Cincinnati with Oxford). The style file must be swapped too |
| Tile files may not load in Firefox from GitHub Pages. The upstream [issue](https://github.com/protomaps/PMTiles/issues/584) was closed as fixed in March 2026, but a header test on 2026-12-08 still showed the fault | Unknown until tried in a real Firefox. It would also affect today's places layer | Tested in phase 2. A known workaround renames the file |
| Cards look thin. Outside Oxford almost every place has one source | Certain at first | More sources is data work. Oxford's venue crawl gave 29 facts from 45 websites and 1 was about physical access, so expect slow growth |
| A crawler fact is attached to the wrong place by the automatic match | Some will be wrong | Only close matches are shown; the box links to the page so a reader can check |
| The new script is heavier: about 1.06 MB, 276 KB compressed, against 148 KB for Leaflet | Matters on old phones | Measured on a real low-end phone in phase 2 |
| A device cannot draw the map at all | A few percent of browsers at most | List, search, cards and written directions still work |
| Moving pins, routes and live location breaks something published this month | Real: about 90 call sites move | Trial page first; current tests rerun on the new engine before the switch |
| The browser contacts one new host, which sees the visitor's address and the area viewed | Certain | Stated on the privacy page. Fonts and icons are served from the repo, so only tiles go out |

Two things could not be confirmed by reading: whether the map canvas can trap keyboard focus, and how MapLibre behaves in the headless test browser. Both are checked in phase 2.

### Decisions for the owner

Each has a recommendation; a yes or no per line is enough.

1. **Go straight to MapLibre, without the Leaflet bridge?** Recommended: yes.
2. **On a device that cannot draw the map, show the list and cards only, instead of keeping the old USGS map as a spare?** Recommended: yes.
3. **Start on MapLibre 5 and move to 6 later?** Recommended: yes.
4. **Hide OpenFreeMap's own place names so every name on the map is one of ours?** Recommended: yes. Carried over from D-135, never confirmed.
5. **Build the card by source first, on the current map, before the new engine?** Recommended: yes.
6. **Which card layout?** Decided after the phase 0 mock-ups.

## Sources

Pages opened on 2026-12-08.

- MapLibre: [npm registry](https://registry.npmjs.org/maplibre-gl), [releases](https://github.com/maplibre/maplibre-gl-js/releases), [version 5 to 6 guide](https://github.com/maplibre/maplibre-gl-js/blob/main/docs/guides/v5-to-v6-migration-guide.md), [style layers](https://maplibre.org/maplibre-style-spec/layers/), [large data guide](https://maplibre.org/maplibre-gl-js/docs/guides/large-data/), [graphics support check](https://maplibre.org/maplibre-gl-js/docs/examples/check-if-webgl-is-supported/), [keyboard handler](https://maplibre.org/maplibre-gl-js/docs/API/classes/KeyboardHandler/)
- Leaflet bridge: [repository](https://github.com/maplibre/maplibre-gl-leaflet), [npm registry](https://registry.npmjs.org/@maplibre/maplibre-gl-leaflet), [Leaflet 2 request](https://github.com/maplibre/maplibre-gl-leaflet/issues/85)
- Leaflet: [npm registry](https://registry.npmjs.org/leaflet), [releases](https://github.com/Leaflet/Leaflet/releases)
- OpenFreeMap: [site](https://openfreemap.org/), [terms](https://openfreemap.org/tos/), [repository](https://github.com/hyperknot/openfreemap), [style licences](https://raw.githubusercontent.com/hyperknot/openfreemap-styles/main/LICENSE.md), [tile description](https://tiles.openfreemap.org/planet)
- Protomaps and PMTiles: [downloads](https://docs.protomaps.com/basemaps/downloads), [extract tool](https://docs.protomaps.com/pmtiles/cli), [MapLibre set-up](https://docs.protomaps.com/pmtiles/maplibre), [Firefox issue](https://github.com/protomaps/PMTiles/issues/584)
- Tile building: [tippecanoe README](https://github.com/felt/tippecanoe/blob/main/README.md)
- Hosting limits: [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits), [large files on GitHub](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github), [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/)
- Other tile services: [OpenStreetMap Foundation policy](https://operations.osmfoundation.org/policies/vector/), [VersaTiles terms](https://versatiles.org/terms/), [OpenStreetMap US policy](https://tiles.openstreetmap.us/usage-policy/), [Google pricing](https://developers.google.com/maps/billing-and-pricing/pricing), [Google terms](https://cloud.google.com/maps-platform/terms), [MapTiler pricing](https://www.maptiler.com/cloud/pricing/), [Stadia pricing](https://stadiamaps.com/pricing/), [Mapbox pricing](https://www.mapbox.com/pricing)
- Data: [Overture places schema](https://docs.overturemaps.org/schema/reference/places/place/), [USGS service list](https://basemap.nationalmap.gov/arcgis/rest/services), [WebGL2 support](https://caniuse.com/webgl2)
- In the repo: `docs/basemap_handout.md`, `docs/decisions.md` (D-07, D-08, D-99, D-128, D-132, D-133, D-135, D-136), `docs/architecture.md` sections 23 and 24, `docs/ui_handout.md`, `docs/design/map/`, `docs/crawler_guide.md`
