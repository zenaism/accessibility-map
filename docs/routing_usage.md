# Directions on the map: build, serve, use, limits

The Oxford and Cincinnati maps have a **Directions** panel: pick a start and a destination and get a step-free
walking route with directions in words, computed **in the visitor's browser**. Python decides the rules (which
paths cost more); JavaScript only searches and words the result. Nothing is sent to any server.

## Build

```bash
# 1. the walking graph for every region that has the panel (also done by `make map` / `python -m atlas.cli map`)
python -m atlas.export_routing --all            # or: --region oxford
#    -> data/map/routing/<region>.graph.json   (generated, git-ignored; prints raw and gzipped size)

# 1b. step 1 also builds the city curb-ramp evidence (data/processed/<region>/walk_evidence.*, from config/routing_evidence.yaml);
#     on its own: python -m atlas.routing_evidence --all   (needed only after a ramp source is refetched)

# 2. the map pages (new template with the panel). If only the page template changed:
python scripts/rerender_maps.py                 # keeps the data already in the pages
#    or the full build: make map

# 3. golden test routes (only when the routing rules or wording in src/atlas/routing.py change)
python scripts/make_golden_routes.py --region oxford
```

Which regions get the panel is `ROUTING_REGIONS` in `src/atlas/routing_ui.py` (Oxford and Cincinnati since
2026-11-29; Cincinnati's graph is 12.8 MB raw, 4.3 MB gzipped, loaded only when Directions opens). A region without a graph keeps
the old Google Maps "Directions" link and shows no Directions button.

### What the data backs (every route)

Each route shows one line under its summary: how many street crossings have a curb ramp on file, what share of the route has a slope
from two elevation models, and how many stretches have an open City report. A crossing step also says "curb ramp on file" or "no curb
ramp on file" where the city has a ramp inventory. The graph file (version 2) carries a `why` column for this. To refresh how well OSM and the
city data agree (the trust score's agreement part): `python -m atlas.cli agree --region cincinnati`, then `python -m atlas.cli cards`.

### Adding a city

Follow the recipe at the end of the phase 11 section of [`routing_data_plan.md`](routing_data_plan.md). The elevation step is
`python -m atlas.dem --region X` followed by `python -m atlas.dem --region X --fill-gaps` (it adds a second lidar product for
any 10 km tile where the newest one covers only part of the city). Washington DC is built this way and is not yet shown on a map page.

### Second elevation model (Cincinnati, once)

Grades come from USGS 3DEP and, in Hamilton County, also from the CAGIS LiDAR DEM; where they differ by more than 3 points the steeper
one is used. Fetch the CAGIS tiles once with `python -m atlas.dem_cagis --region cincinnati` (24 tiles, 277 MB, about 10 minutes), then
rebuild the walking network (`atlas fetch osm_walk_network --region cincinnati`) and the graph. How well they agree is in
`data/processed/cincinnati/dem_agreement.json`.

### Open 311 reports (weekly)

`export_routing` also writes `data/map/routing/<region>.hazards.json`, a small overlay of open sidewalk and curb reports from the city's
311 data (rules in `config/routing_hazards.yaml`). It is bound to the graph by an id and expires 30 days after the 311 data was
fetched. To refresh only the overlay: `atlas fetch cincy_311` then `python -m atlas.routing_hazards --region cincinnati`.
`scripts/refresh.sh` does both every week and publishes the overlay with its graph. Publish the two files together.

## Serve and open

Browsers cannot fetch the graph from `file://`, so serve the folder over HTTP:

```bash
scripts/serve_routing.sh            # http://localhost:8001/oxford.html   (localhost only; Ctrl-C stops it)
scripts/serve_routing.sh 8002       # another port
```

On GitHub Pages the graph files in `data/map/routing/` must be published next to the pages
(they are not committed; publish them with the release, as with other generated data).

## Use

* **Directions** (top bar) opens the panel. **Route here** on any place card or map pop-up opens it with the
  destination filled in and the start set to *My location* (the browser is asked only after a short explanation).
* Start and destination are places from the map (type to search), *My location*, or *Pick on map*.
* *Wheelchair* avoids stairs, steep sections, rough or bad surfaces, raised curbs, very narrow paths and ways
  tagged `wheelchair=no` or `limited`. *Blind or low vision* also prefers
  signalled (ideally audible) crossings and says what each crossing has.
* The result shows time (at a stated 2.5 mph, an estimate), distance, "No stairs", crossings in words, cautions,
  numbered steps (tap one to zoom the map to it), Previous / Next, Copy directions, Copy link, Open in Google
  Maps and Report a problem. Every route says "Suggested from map data, not checked on site."
* Share links look like `oxford.html#route=<from>,<to>&profile=wheelchair`; each end is a place's `link_id`,
  `@lat;lon`, or `here` (the opener's own location, never stored in the link).
* For other code (the chat assistant): `window.AtlasRouting.open({toPlaceId, fromLatLng, profile})`,
  `AtlasRouting.isReady()`, or `window.dispatchEvent(new CustomEvent("atlas:route-to", {detail: {placeId, profile}}))`.

## Files

| File | What |
|---|---|
| `src/atlas/export_routing.py` | writes the graph (costs from `routing.penalty()` / `blind_penalty()`); builds the evidence first |
| `src/atlas/routing_evidence.py`, `config/routing_evidence.yaml` | matches city curb-ramp records to the kerb ends of crossings and city sidewalk polygons to roads; only sources with trust tier A or B count |
| `src/atlas/web/routing.js` | graph loading, snapping (150 m limit), A* search |
| `src/atlas/web/directions.js` | directions in words, ported line by line from `routing.py` |
| `src/atlas/web/panel.js`, `panel.css` | the interface |
| `src/atlas/routing_ui.py` | inlines the above into the map page (`__ROUTING_JS__`, `__ROUTING_CSS__`) |
| `tests/golden_routes_oxford.json` | 20 Python routes the JavaScript must reproduce exactly |
| `tests/js/*.test.js`, `tests/test_directions_ui.py`, `tests/test_export_routing.py` | the tests |

## Regression check (before and after any rule or data change)

```bash
PYTHONPATH=src python scripts/routing_regression.py --region cincinnati --save      # write the baseline once
PYTHONPATH=src python scripts/routing_regression.py --region cincinnati --compare   # exit 1 on a regression
```
It routes 500 fixed place pairs for both profiles and fails if reachable pairs drop by more than 0.5 points or the
median route grows by more than 10%. Baselines are in `report/results/routing_baseline_<region>.json`.
Plan that uses it: [`routing_data_plan.md`](routing_data_plan.md).

## Tests

```bash
python -m pytest -q tests/test_export_routing.py tests/test_routing.py
node --test tests/js/*.test.js
npm install axe-core@4.10.2 --no-save --prefix ./.axe        # once, for the accessibility checks (skipped if missing)
python -m pytest -q tests/test_directions_ui.py              # Chromium via Playwright; Leaflet is inside the page, no download
```

## Limits

* Open 311 reports (hazardous sidewalk, obstruction, broken curb) make a stretch cost more and are named in the
  step. They come from a weekly snapshot, not a live feed, and the file expires after 30 days.
* Cross slope (tilt across the path) is not in any data we have, so the router and the words say nothing about it.
* Routes follow OpenStreetMap paths and USGS elevation, and in Cincinnati the city's curb-ramp inventory (a
  crossing end with no ramp on file costs more) and its sidewalk polygons (a road with no sidewalk beside it costs more) signal points (confirm a signalled crossing) and stairway lines (mark stairs OSM missed). Recent changes are not known. Nothing is checked on site; the panel says so on every route.
* Points more than 150 m (500 feet) from a mapped path are refused with a message.
* Time is an estimate at 2.5 mph, a guess until a source is found.
* No address search (it would send what people type to an outside service), no bus routes, no indoor routes,
  no stops in between. Live navigation (position, off-route alert, re-route, voice) is in `src/atlas/web/map/nav.js`.
* A place's route ends at its accessible entrance only when the saved bus-stop route knows one; otherwise it
  ends at the place's map point and the steps say so. When it does end at a door, the panel names it (which
  entrance, which side, the door type) from the place's "getting there" text.
* Phones and screen readers have not been tried by a person yet (see `docs/work_logs/RUN-routing.md`).
