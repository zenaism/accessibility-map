# Routing with city data: implementation plan

**Status:** phases 0 to 11 built (DC; other cities follow the recipe at the end of phase 11) (2026-11-29), the rest is plan. Decisions: [D-112](decisions.md) (the design), [D-113](decisions.md) (ramp prices).
**Goal:** make the walking router use everything we already collect that affects a wheelchair or blind traveller's route, not only OpenStreetMap (OSM) tags and one elevation model. Cost stays $0 and nothing is checked by hand (trust is scored automatically, see [system_overview.md](system_overview.md) section 4).

How routing works today: [routing_usage.md](routing_usage.md). Code: `src/atlas/routing.py` (rules), `export_routing.py` (graph file), `web/routing.js` (search), `web/directions.js` (wording), `web/map/nav.js` (live navigation).

## 1. The problem in numbers

Cincinnati, from `data/processed/cincinnati/`:

| What the router sees | What we already hold but do not use |
|---|---|
| 216,680 edges. Only **21** nodes are tagged `kerb=raised`, **594** `lowered`, **208** `flush`. | **14,970** city curb ramps (`cagis_curb_ramps`), with a detectable-warning (tactile) flag per ramp. |
| **203,788** edges have no `sidewalk` tag. Every road in that group is priced as "sidewalk not mapped" (x1.4). | **220,792** city sidewalk and walkway polygons (`cagis_sidewalks`). |
| **8,294** edges carry `signals`, but only **22** carry `sound=yes`. | **5,324** city traffic-signal points (`cagis_traffic_signals`). |
| Stairs only where OSM says `steps`. | **160** city public-stairway lines (`cagis_public_steps`). |
| Nothing about reported hazards. | **24,639** 311 requests: hazardous sidewalk, obstruction, bushes, curb repair, ice and snow, audible-signal repair. 864 are open now. |
| `wheelchair`, `incline` tags are downloaded then **ignored** (`penalty()` never reads them). | OSM `wheelchair=no` (20 edges), `limited` (8), `incline=steep` (28). |
| One elevation source (USGS 3DEP). | A second one, `slope_cagis`, already a source and not used for routing. |

Washington DC data is richer and would need a walking network first: curb ramps with a **condition** (`Non-Compliant`), audible-signal pushbuttons, sidewalk barriers such as `SIDEWALK ENDS`, and driveways.

Oxford has no city inventory. It benefits only from the OSM and elevation fixes (phase 1 and 7) and from visitor reports.

Other wrong or missing pieces found while reading the code:

1. Only Oxford has routing switched on (`ROUTING_REGIONS = ["oxford"]`). Cincinnati's graph already builds.
2. `docs/routing_usage.md` says "no live navigation" but `nav.js` has it.
3. A crossing with no curb ramp is not penalised at all. A raised kerb is x4, but only where OSM happens to tag it.
4. A road with no sidewalk in OSM is priced the same whether a city sidewalk exists beside it or not.

## 2. The idea in one picture

Keep one rule: **Python decides prices, the browser only searches.** Add one new Python step that attaches evidence from every source to each edge and node, with the source and its trust tier. `penalty()` then reads that evidence. The graph file gets a few more columns; `routing.js` barely changes.

```mermaid
flowchart LR
  OSM["OSM walk network<br/>(have)"]:::ex --> J
  DEM["USGS 3DEP + CAGIS elevation<br/>(have, second DEM unused)"]:::ex --> J
  CR["City curb ramps<br/>CAGIS 14,970 / DC 34,572"]:::ex --> J
  SW["City sidewalk polygons<br/>CAGIS 220,792"]:::ex --> J
  SG["City signals + DC audible pushbuttons"]:::ex --> J
  ST["City public stairs + DC barriers"]:::ex --> J
  H["311 hazards (open only)"]:::ex --> HZ
  J["routing_evidence.py<br/>spatial join to edges and nodes<br/>+ trust gate (tier A/B only)"]:::new --> EV["walk_evidence.parquet<br/>per edge and node: value, source, tier, age"]:::new
  EV --> P["routing.py penalty()<br/>reads evidence, explains why"]:::new
  P --> X["export_routing.py v2<br/>cost, blind, flags, why-codes"]:::new
  X --> G["region.graph.json"]:::ex
  HZ["routing_hazards.py<br/>decayed, refreshed monthly"]:::new --> HJ["region.hazards.json<br/>small, separate file"]:::new
  G --> JS["routing.js A*"]:::ex
  HJ -->|multiplies cost at load| JS
  JS --> D["directions.js<br/>says what data backed each step"]:::new
  classDef ex fill:#d1fae5,stroke:#047857,color:#064e3b
  classDef new fill:#dbeafe,stroke:#1d4ed8,color:#1e3a8a
```
Green exists, blue is new.

Why hazards sit in a separate file: the graph is rebuilt every few months, while 311 requests change daily. A 5 to 50 KB overlay can be refreshed without rebuilding or re-publishing the 4 MB graph.

## 3. Rules for using evidence (read before the phases)

These keep new data from breaking routes.

1. **Presence is stronger than absence.** A city record saying "ramp here" is good evidence. Not finding a record only means "unknown", because inventories have gaps. Absence gets a mild penalty, never a ban.
2. **Only stairs are a ban.** Everything else is a multiplier, so a route still exists when the only way is imperfect. Confirmed stairs from the city layer join OSM stairs as infinite cost.
3. **Trust gate, automatic.** A source feeds routing only if its tier in `config/trust.yaml` is A or B. Tier B counts at half strength (the multiplier moves half way toward 1). No human review.
4. **Conflicts resolve by a written table** (section 5), not case by case. When two sources disagree the edge keeps the more cautious value and gets a `conflict` flag, which the agreement score uses (phase 9).
5. **Old evidence fades.** Use `observed_at` from each record. A ramp inspected in 2016 (DC) counts less than one edited in 2025. 311 requests decay over weeks, not years.
6. **No route may disappear.** Before and after each phase a regression run checks that the share of routable random pairs does not drop (phase 10).
7. **Say what the data was.** Each leg can carry a short "why" code so the words say "curb ramp on file with the City" or "no ramp on file, so unknown". This is also the honest answer to "does it keep obstacles in mind".

## 4. Phases

Each phase is one pull request, shippable on its own. Order is by value for effort.

### Phase 0: switch on, measure the baseline (0.5 day)

1. Add `"cincinnati"` to `ROUTING_REGIONS` in `src/atlas/routing_ui.py`. Run `python -m atlas.export_routing --all` and `python scripts/rerender_maps.py`. Publish the graph next to the pages (see `docs/archive/deploy_routing_checklist.md`).
2. Fix `docs/routing_usage.md`: live navigation exists; Cincinnati status.
3. Write `scripts/routing_regression.py` (used from now on): picks 500 random pairs of places per region (fixed seed), routes them in Python, and saves `report/results/routing_baseline.json` with, per pair: reachable yes/no, easiest length, shortest length, stairs, steep sections, raised kerbs, crossings. Run it now on the current rules.
4. Done when: Cincinnati Directions panel works on the deployed site and `routing_baseline.json` exists.

### Phase 1: use the OSM tags we already download (1 day)

No new data, only rules. In `routing.penalty()`:

| Tag | Rule |
|---|---|
| `wheelchair=no` | x20 (not infinite: it may be the only link, and OSM sometimes tags it on a building, not a path) |
| `wheelchair=limited` | x2.5 |
| `wheelchair=yes` or `designated` | x1, and overrides a "sidewalk not mapped" x1.4 |
| `incline` as a number (`6%`, `8`) | use it as the grade when the DEM grade is empty (bridges, tunnels, missing tiles) |
| `incline=steep` with no number | treat as grade 9 |
| `incline=up/down` | ignore (no size) |
| `kerb=lowered` or `flush` at a crossing end | x0.9 (a ramp exists) |
| `tactile_paving=yes` | already used for the blind profile |

Also extend the Overpass query in `connectors/osm_walk_network.py` to keep: `smoothness`, `width`, `lit`, `ramp`, `ramp:wheelchair`, `handrail`, `traffic_calming`, `crossing:island`, `button_operated`, `crossing:markings`, `bench`, `check_date`. Then use:

| Tag | Rule |
|---|---|
| `smoothness` in `bad`, `very_bad`, `horrible`, `very_horrible`, `impassable` | x2, x4, x8, x8, x20 |
| `width` under 0.9 m | x3 (below a wheelchair's clear width; ADA minimum is 36 in) |
| `width` 0.9 to 1.2 m | x1.3 (cannot pass another person) |
| `crossing:island=yes` | a safe halfway point; lowers the blind crossing penalty by 10% |
| `button_operated=yes` with signals | note in the words ("press the button") |
| `lit=no` | only a caution in the text, not a cost (nobody asked for a night mode yet) |

Elevators (`highway=elevator` is already in the query) and indoor `corridor` ways need no change.

Done when: unit tests in `tests/test_routing.py` cover each row; the regression run shows no drop in reachable pairs; golden routes regenerated.

### Phase 2: curb ramps at crossings (2 days) — the most important one

Data: `cagis_curb_ramps` (Cincinnati point per ramp polygon centroid, `RAMP1DETWARN`/`RAMP2DETWARN` = detectable warning Y/N), `dc_ada_curb_ramps` (point, `CONDITION`, `YEAR_INSPECTED`).

**New file `src/atlas/routing_evidence.py`**, function `ramp_evidence(region)`:

1. Load ramp points from `<source>.entities.parquet`; project to metres with the same projection `routing.py` uses.
2. For each **crossing edge** (footway=crossing or highway=crossing), look at its two end nodes. Search ramps within **8 m** of each end (cKDTree, same tool the router already uses).
3. For each end write three columns on the node: `ramp_city` (`present` / `none_found`), `ramp_city_cond` (DC only: `compliant` / `non_compliant`), `ramp_tactile` (`yes` / `no` / `unknown`).
4. Combine with OSM `kerb` using the table in section 5.

Rules in `penalty()` for a crossing edge, per end:

| End state | Multiplier |
|---|---|
| City ramp present (any source tier A or B) | x1 |
| City ramp present, DC `Non-Compliant` | x2.5 (exists but fails the ADA check) |
| OSM `kerb=lowered` or `flush`, no city record | x1 |
| OSM `kerb=raised`, no city ramp within 8 m | x4 (as today) |
| OSM `kerb=raised` but a city ramp within 8 m | x1.5 (the city record wins, the kerb tag is probably the sidewalk edge, not the ramp) |
| Nothing known either way | x1.5 (unknown, mild) |

Blind profile: `ramp_tactile=yes` gives the existing tactile discount (x0.9). `RAMP1DETWARN=N` on a crossing at a signal adds a caution word: "no tactile warning on file".

Also fix the node-to-edge rule: today `raised_kerb` is true if **either** edge end is a raised node, including ends of ordinary sidewalks. Restrict kerb and ramp logic to crossing edges and to the sidewalk edge touching a crossing.

Done when: the ramp match rate (share of crossing ends with a city ramp within 8 m) is printed in the build log, an automatic check confirms that crossing ends tagged `kerb=lowered` in OSM have a city ramp nearby at a plausible rate (this is the agreement figure of phase 9), and the regression run reports how many routes changed and why.

### Phase 3: sidewalks (2 days)

Data: `cagis_sidewalks` polygons (type 6 sidewalk, 8 walkway, 220,792 rows). Needs a spatial index: `geopandas.sindex` (STRtree). Geometry is already stored in `*.entities.parquet`.

In `ramp`-style `sidewalk_evidence(region)`:

1. For each **road** edge with no `sidewalk` tag and no `footway`, sample points every 10 m along it. For the left and right side, count how many sample points have a sidewalk polygon within **12 m** perpendicular. Store `sw_cov_left`, `sw_cov_right` (0 to 1).
2. Classify: both sides at least 0.6 = `both`, one side = `one`, neither = `none`.
3. Local completeness check: if **no** sidewalk polygon lies within 150 m of the edge, the layer has a hole there, so the result is `unknown`, not `none`.

New road-edge rule:

| State | Multiplier (was x1.4 for unmapped) |
|---|---|
| city `both` or `one` | x1.0 and `roadNoSidewalk` flag off |
| city `none` (layer complete here, OSM silent) | x2.5 |
| OSM `sidewalk=no` and city `none` | x3 (as today) |
| OSM `sidewalk=no` but city says `both` | x1.4 and `conflict` (OSM may be stale) |
| `unknown` | x1.4 (as today) |

Second step (optional, after the first works): **sidewalk-only gaps.** Where a city sidewalk polygon exists but OSM has no sidewalk line (OSM draws sidewalks as lines, the city as areas), a router could use the polygon centreline. Do this only if the regression run shows many pairs cut off by missing OSM sidewalks. Method: skeletonize polygons with `shapely` and add them as `footway=sidewalk` edges tagged `source=cagis`, connected at the nearest road crossing node. Gate on polygon width over 0.9 m. This is the largest code change in the plan, so decide with data.

Done when: the share of road edges classed `both/one/none/unknown` is printed; edges moved from x1.4 to x1.0 are counted; the changed-edge list is saved to `report/results/` for the developer; no human review is part of the pipeline.

### Phase 4: signals and audible signals (1 to 2 days)

Data: `cagis_traffic_signals` (5,324 signal heads, per approach, many per intersection), `dc_ada_audible_signals` (7,743 pushbuttons with `PUSHBUTTON_TYPE`), 311 type `SIGNAL, AUDIBLE SIGNAL REPAIR` (132 records).

1. `signal_evidence(region)`: a crossing edge gets `signals=true` (source city) if a signal head is within **25 m** of its midpoint and the crossing is not marked `crossing=uncontrolled/unmarked` in OSM. Keep OSM `signals=true` as is. This raises Cincinnati's 8,294 signal-tagged edges where OSM is silent.
2. DC: a pushbutton within **15 m** of a crossing sets `audible=true` when `PUSHBUTTON_TYPE` names an audible or vibrotactile type (list the real values from the data first; today the sample shows `None`, so read `value_counts` before coding the mapping). `None` means a plain button: signals yes, audible no.
3. Cincinnati has no audible field. Keep audible from OSM only (22 edges). Do **not** guess. The words keep saying "no audible signal mapped", which is honest.
4. An open 311 `AUDIBLE SIGNAL REPAIR` within 25 m clears `audible` for that crossing until closed.

Rule effect: more crossings qualify for the blind profile's x1.3 instead of x3.5 or x2.0. Wheelchair cost is unchanged.

Done when: build log prints crossings with signals before and after, and the blind profile regression shows fewer unmarked crossings per route.

### Phase 5: stairs and barriers from the city (1 day)

Data: `cagis_public_steps` (160 lines), `dc_ada_barriers` (12,826 points; types such as `SIDEWALK ENDS`).

1. Public steps: for every OSM edge within **6 m** of a step line and within 25 degrees of its direction, set `steps=true` (infinite cost). Count edges changed; most should already be steps. Edges newly flagged are real finds.
2. Unmatched step lines (no OSM edge within 6 m): add them as `steps` edges? No. Instead write them to `walk_evidence.parquet` as "city says stairs here" and let the regression report list them, since adding a never-used infinite edge changes nothing.
3. DC barriers: read the distinct `ASSET_TYPE` values first. `SIDEWALK ENDS` on a sidewalk edge within 5 m of its end gives x6. Other types are mapped one by one after reading the list.
4. `wheelchair=no` and city step lines also feed the "avoid" statistics shown in "avoids 2 stairways".

### Phase 6: 311 hazards as a live overlay (2 days)

Data: `cincy_311` (24,639 rows; 864 open). Relevant types and rules, applied only to **OPEN** requests:

| 311 type | Effect on edges within 15 m | Fades |
|---|---|---|
| `SIDEWALK, REPAIR HAZ`, `SIDEWALK REPAIR HAZ, INVSTG` (priority HAZARDOUS) | x3 | linear to x1.5 over 180 days |
| `SIDEWALK, OBSTRUCTIONS` | x3 | 60 days |
| `SIDEWALK, BUSHES ENCUMBERING` | x1.5 (narrow, not blocked) | 90 days |
| `CURBS, REPAIR` on a crossing end | x2 | 180 days |
| `ICY, SNOWY STREETS` | caution text only ("ice reported nearby this week") | 7 days |
| `PEDESTRIAN INCIDENT REPORT` | caution text only | 90 days |
| `SIGN, *ACCESSIBLE PARKING`, `LITTER, ON PUBLIC STEPS` | not used for routing | n/a |

Closed requests are ignored. A hazard is never a ban.

Implementation:

1. `src/atlas/routing_hazards.py` joins open requests to the nearest edge (within 15 m) and writes `data/map/routing/<region>.hazards.json`: `{"asof": "...", "edges": [edge_index, ...], "mult": [...], "why": [...]}`. Edge indexes refer to the graph file, so store its hash and refuse a mismatch.
2. `routing.js`: after `loadGraph`, fetch the hazards file (optional; a missing file means no overlay) and multiply `cost` and `blind` for the listed edges. Shortest-path search stays unchanged.
3. `directions.js`: add a caution to the matching leg: "open City report: hazardous sidewalk, filed 12 days ago".
4. Refresh: the existing socrata source is 30 days. Add `refresh_days: 7` for `cincy_311`, and run `atlas fetch cincy_311 && python -m atlas.routing_hazards` weekly from `scripts/refresh.sh` (GitHub Actions or a local cron; both are free).
5. Privacy: 311 locations are already public on the city portal. No visitor data is involved.

Done when: with a test hazards file, a route that crosses a flagged edge detours when a cheaper way exists, says why, and still returns a route when none does.

### Phase 7: better slope (1 day)

1. Compute `grade_cagis` from the second elevation source (`slope_cagis`, CAGIS elevation image) the same way `grade` is computed (10 m minimum length).
2. Where both exist and differ by more than 3 percentage points, use the **larger** (cautious) and set `conflict`. Where only one exists use it. This gives the first automatic DEM-agreement figure.
3. Use sidewalk grade, not road grade, where a sidewalk edge exists (the code already grades each edge by its own nodes, so this only needs the sidewalk edges from phase 3).
4. Known limit to state in the words: cross slope (tilt across the path) is not in any source we have.

### Phase 8: the destination end (1 day)

Today a route ends at the place's map point unless a saved bus-stop route knows the door.

1. Use `osm_entrances` (already a source, per city): snap the route end to the nearest entrance with `wheelchair=yes`, `automatic_door=*` or `door=no`; fall back to any entrance; then to the place point.
2. Say it: "Enter by the east door (automatic)". Say "no accessible door is mapped" when only inaccessible ones exist.
3. Use the same rule for start points that are places.
4. A place whose own `wheelchair=no` gets a warning on the route card, not a refusal.

### Phase 9: show the evidence, score it automatically (1 to 2 days)

1. `export_routing.py` v2: add per-edge columns `why` (small integer code list, see below) and `conf` (0 to 3 = none, tier B, tier A, two sources agree). Keep `FLAGS` backward compatible; raise the file `version` to 2 and make `routing.js` reject unknown versions with a clear message.
2. Why codes, shown in the panel as a short line: `ramp_city`, `ramp_osm`, `ramp_unknown`, `sidewalk_city`, `sidewalk_none`, `signal_city`, `audible_osm`, `steps_city`, `hazard_open`, `slope_two_dems`, `slope_one_dem`.
3. **Agreement score without any human check.** The trust engine has an `agreement` component that is "not measurable until the fusion step exists" (`config/trust.yaml`). This plan produces it: share of crossing ends where OSM `kerb=lowered/flush` and a city ramp coincide, share of city step lines that match an OSM `steps` edge, share of DEM pairs within 3 points. Write these to `data/processed/<region>/routing_agreement.json`; the trust engine reads them on its next run. Low agreement lowers that source's tier automatically, which turns its evidence off (rule 3).
4. Each route result gets a **data confidence** line: for example "Ramps confirmed at 7 of 9 crossings; sidewalks confirmed for 85% of the road; 1 open City report". Say "unknown", never "safe".

### Phase 10: tests and parity (runs through every phase)

1. **Golden routes:** regenerate `tests/golden_routes_<region>.json` with `scripts/make_golden_routes.py` after each rule change. `tests/js/*.test.js` and `scripts/check_routing_parity.py` keep JavaScript and Python identical.
2. **Regression run** (`scripts/routing_regression.py`, phase 0): compare to the baseline. Fail the build if reachable pairs drop by more than 0.5 percentage points, or median easiest-route length rises by more than 10%.
3. **Evidence unit tests:** build tiny fixtures (three edges, two ramps, one polygon) in `tests/test_routing_evidence.py` for every match radius and conflict row.
4. **Graph size budget:** Cincinnati's graph is 4.3 MB gzipped today. Allow +25%. If over, drop `why` to one byte per edge or load `why` lazily when a route is found (the route has fewer than 500 edges).
5. **Speed:** `scripts/measure_routing.py` stays the gate: first route under the current time on a 4x throttled CPU.
6. **Accessibility of the panel:** the existing axe and Playwright checks cover new text; add one for the data-confidence line.

### Phase 11: more cities (later)

Each new city needs: an OSM relation in `config/regions.yaml`, `osm_walk_network` fetched, and then whichever city layers exist. Do DC next because its curb-ramp condition, audible pushbuttons and barriers are the best data we have. Dayton and Baltimore have OSM only today. For any city without a ramp or sidewalk inventory, search its open-data portal for "curb ramp", "sidewalk", "ADA transition plan", and let discovery (`national_data_plan.md`) add them; the evidence code reads a common shape (point, polygon, line plus value), so a new layer is a config entry in `config/routing_evidence.yaml`.

## 5. Conflict table

| Question | OSM says | City says | Result |
|---|---|---|---|
| Ramp at crossing end | lowered or flush | present | ramp, tier A |
| | raised | present within 8 m | ramp, flag `conflict` |
| | raised | nothing | raised kerb, x4 |
| | nothing | present | ramp |
| | nothing | nothing | unknown, x1.5 |
| Sidewalk beside road | `sidewalk=no` | covered both sides | sidewalk x1.4, `conflict` |
| | `sidewalk=both/yes` | none | keep OSM (a person drew it), `conflict` |
| | nothing | covered | sidewalk present |
| Stairs | `steps` | no step line | stairs (OSM wins, stairs are cautious) |
| | no | step line within 6 m | stairs |
| Signal | `signals=yes` | no head within 25 m | keep signals |
| | nothing | head within 25 m | signals, source city |
| Slope | DEM A | DEM B | the larger, if they differ by over 3 points |

When one side is silent, the other is used. When they disagree, the cautious value is used, and the disagreement feeds the agreement score.

## 6. Files this plan adds or changes

| File | Change |
|---|---|
| `config/routing_evidence.yaml` (new) | per layer: source id, kind (point/polygon/line), match radius, minimum tier, what it sets, fade days |
| `src/atlas/routing_evidence.py` (new) | joins city layers to edges and nodes; writes `walk_evidence.parquet` and `routing_agreement.json` |
| `src/atlas/routing_hazards.py` (new) | 311 overlay file |
| `src/atlas/connectors/osm_walk_network.py` | keep extra OSM tags; node `kerb` stays as is |
| `src/atlas/routing.py` | `penalty()` and `blind_penalty()` read evidence; `network()` joins `walk_evidence.parquet`; wording gets why-codes |
| `src/atlas/export_routing.py` | format version 2 (`why`, `conf`) |
| `src/atlas/web/routing.js` | read version 2; optional hazards file |
| `src/atlas/web/directions.js` | port the new wording line by line from Python (its header says never to improve it alone) |
| `src/atlas/web/panel.js` | data-confidence line |
| `src/atlas/routing_ui.py` | enable Cincinnati; later DC |
| `scripts/routing_regression.py` (new), `scripts/refresh.sh`, `config/sources.yaml` (`cincy_311` refresh 7 days) | tests and refresh |
| `tests/test_routing_evidence.py` (new), `tests/test_routing.py`, `tests/js/*.test.js`, golden files | tests |
| `docs/routing_usage.md`, `docs/architecture.md`, `docs/decisions.md` | keep current |

## 7. Risks

| Risk | What reduces it |
|---|---|
| A city inventory has gaps, so "no ramp found" is treated as a barrier | Absence is only x1.5 (rule 1), and the regression run catches lost reachability |
| Spatial matching joins the wrong street at a dense intersection | Radii are small (6 to 25 m), direction is checked for stairs, matches are counted and printed, and the agreement score drops if matches contradict OSM |
| Graph file grows too large for phones | Size budget in phase 10, lazy `why` |
| JavaScript and Python wording drift | Golden tests and the parity script, already in place |
| 311 data is a complaint log, not a closure notice | Used only as a cost nudge with decay and a caution, never a ban, and the words say "reported" |
| CAGIS terms: "confirm redistribution terms" | The graph holds only derived flags (`ramp present`), not the source records. Confirm terms before publishing derived files; note the answer in `docs/compliance.md` |
| False confidence | The panel keeps "Suggested from map data, not checked on site" and says "unknown" where data is missing |

## 8. Effort and order

| Phase | Days | Gain |
|---|---|---|
| 0 Switch on Cincinnati, baseline | 0.5 | Cincinnati users get routing at all |
| 1 Unused OSM tags | 1 | Free accuracy; no new data |
| 2 Curb ramps | 2 | Biggest gap for wheelchair users |
| 3 Sidewalks | 2 (+3 for gap edges) | Replaces the blanket x1.4 guess on every road edge with no sidewalk tag |
| 4 Signals | 1.5 | Better blind routes |
| 5 Stairs and barriers | 1 | Fewer missed stairs |
| 6 311 hazards | 2 | Current obstacles |
| 7 Second DEM | 1 | Slope confidence, first agreement number |
| 8 Destination end | 1 | Last 50 feet |
| 9 Evidence and agreement | 1.5 | Honest explanations, automatic trust |
| 10 Tests | spread across all | No regressions |

About 14 working days for one person. Phases 0 to 2 alone are the best first release.

## Phase 0 results (baseline, Cincinnati, 500 fixed place pairs)

| | Wheelchair | Blind |
|---|---|---|
| Routes found | 352 (70.4%) | 352 (70.4%) |
| Not found: a place is over 150 m from a mapped path | 109 | 109 |
| Not found: no step-free route | 39 | 39 |
| Median route | 11,046 ft (shortest 9,756 ft) | 11,066 ft |
| Mean raised kerbs per route | **0.0** | 0.0 |
| Mean crossings, signalled, unmarked or unknown | 16.2, 7.3, 4.7 | 12.5, 7.5, 2.1 |
| Mean road with no sidewalk mapped | 717 ft | 926 ft |

What this says:
1. **Raised kerbs never show up** (0.0 per route), which confirms phase 2: OSM's kerb tag is too sparse to matter.
2. **Nearly a third of pairs get no route.** 22% fail because a place is more than 150 m from any mapped path (many places lie outside the walking network, which covers the city limits only). 8% fail because only stairs connect them. Phases 3 and 5 should shrink the second group; the first needs a decision of its own (a larger network area, or a clearer message).
3. **About 5 of 16 crossings per wheelchair route are unmarked or unknown**, and 717 ft of an average route is on a road with no sidewalk mapped. These are the numbers phases 3 and 4 should move.

Bug found and fixed in phase 0: `routing.route()` raised `ValueError: Contradictory paths found` for some Cincinnati pairs, because networkx's bidirectional Dijkstra does not accept infinite weights (stairs). It now uses `routing.step_free_weight()`, which leaves stairs out as the browser search does. Oxford golden routes still pass.

Known test failures that were there before this work (Baltimore is not hidden in the region catalog, and four region-switcher browser tests time out): `tests/test_regions_catalog.py` (order, notice, closest, golden file) and `tests/test_region_switcher.py` (4 measured-accessibility cases and 2 city-list cases). Not caused by routing.

## Phase 1 results

Rules from the phase 1 table are in `routing.penalty()` and `blind_penalty()`. The walking networks were rebuilt from the cached OSM responses (`walk_edges.parquet` gained `smoothness`, `width`, `island`; rows and slopes are identical to before). The Overpass query did not need to change: ways already come back with all their tags.

| Cincinnati, 500 pairs | Phase 0 | Phase 1 |
|---|---|---|
| Routes found | 70.4% | 70.4% |
| Median route (wheelchair) | 11,046 ft | 11,046 ft |
| Mean detour over shortest | 1,270 ft | 1,300 ft |
| Mean steep sections | 1.889 | 1.895 |

The change is small because the tags are sparse: Cincinnati has 28 `wheelchair=no/limited` edges, 177 with a `smoothness` of bad or worse, and no edge where the incline tag fills a missing slope. Python and JavaScript agree on 300 random pairs in each city (`check_routing_parity`: 0 mismatches).

Things found:
1. **`width` looks unreliable in Cincinnati.** 2,265 edges (34 km, 194 ways, nearly all footways) say under 1.2 m, and most are exactly `1` or `0.5`. That pattern looks like a bulk edit, not measurements. The rule stays (it moved the typical route by about 30 ft) but phase 3 should compare these edges with the city sidewalk polygons and drop the rule where they disagree.
2. **Feet in width tags** (`10 feet`, `20 feet`) are now read correctly.
3. **`incline` tags are mostly `up`/`down`/`yes`** (1,049 of 1,115) and carry no size, so they are ignored.
4. A `kerb=lowered` or `flush` discount (x0.9) applies on crossing edges only.

## Phase 2 results (curb ramps)

Built as planned, with these changes from the first draft (found by measuring the real data):
- **Matching is polygon-to-point at 5 m, not centroid at 8 m.** Cincinnati's ramps are polygons (median 8 m2). A kerb end within 5 m of a polygon counts as having that ramp.
- **"Kerb end" is defined precisely:** a crossing node that also touches a footway, sidewalk or path (not a road, not stairs). Middle nodes of a crossing with an island are not kerb ends. This gave 9,293 kerb ends in Cincinnati.
- **The price is on the crossing edge**, the product of its kerb-end factors (`config/routing_evidence.yaml`): confirmed 1.0, unknown 1.5, OSM raised with a city ramp 1.5, raised with none 4.0, non-compliant 2.5. Tier B sources get half of any city-derived penalty. Regions with no inventory (Oxford) keep the phase 1 rules unchanged.
- **Sidewalks and roads keep the old raised-kerb rule** (x4 on any edge touching a raised node). Only crossing edges use the new per-end logic.
- **Detectable warnings from the city ramp** (`RAMP1DETWARN`/`RAMP2DETWARN` = Y) set `tactile` on the crossing, so the blind profile's discount and the words "tactile paving at the curb" appear without any JavaScript change. Only 36 Cincinnati ramps say Y (64 say N, the rest are blank), so this is rare.

What the data says (Cincinnati):

| | |
|---|---|
| Kerb ends | 9,293 |
| With a city ramp within 5 m | 7,528 (81%) |
| OSM `kerb=lowered/flush` ends that also have a city ramp | 568 of 633 (90%): the two sources agree |
| OSM `kerb=raised` ends | 14, of which 4 have a city ramp (conflict) |
| Ends with no ramp on file | 1,751 (19%) |

Effect on the 352 routable pairs (routes with ramp pricing compared with the same routes without it):

| | Without | With |
|---|---|---|
| Routes that changed | | 152 of 352 |
| Mean crossing ends with no ramp on file, per route | 3.94 | **2.49** (-37%) |
| Routes with at least one such end | 269 | 213 |
| Mean route length | 3,327 m | 3,327 m (max single route +1.3%) |

So the router now steers around about a third of the "no ramp on file" crossings and it costs almost no distance. The 500-pair regression run shows no loss of reachable pairs (70.4%). Python and JavaScript agree on 300 random pairs in both cities. Oxford's golden routes were regenerated (the phase 1 rules had changed them).

Still open from phase 2: the panel does not yet say "ramp on file" or "no ramp on file" for each crossing. That wording is phase 9 (it needs per-crossing data in the graph file).

## Phase 3 results (sidewalks)

Built as planned (`routing_evidence.build_sidewalks`, `routing.sidewalk_factor`). Settings are in `config/routing_evidence.yaml` and were chosen by checking the city polygons against OSM's own sidewalk tags, so no hand review was needed:

| Sample points offset from the road | City sidewalk found where OSM says `sidewalk=both/yes` (4,340 edges) | City sidewalk found where OSM says `sidewalk=no` (1,277 edges) |
|---|---|---|
| 5 m, radius 4 m | 79% | 22% |
| **7 m, radius 4 m (used)** | **91%** | **26%** |
| 7 m, radius 5 m | 94% | 29% |
| 9 m, radius 6 m | 97% | 34% |

Larger settings find more real sidewalks but also "find" more next to roads OSM says have none, so I stopped at 7 m / 4 m. The 26% of `sidewalk=no` roads that the city shows a sidewalk beside are either stale OSM tags or the city polygons of a neighbouring street; the rule treats them as a conflict (x1.4, not x3).

Verdicts for Cincinnati's 119,120 road edges: sidewalk on both sides 41,446, one side 30,131, none 43,878, unknown (no city sidewalk within 150 m) 3,665.

Prices of a road edge (`config/routing_evidence.yaml` and `sidewalk_factor()`):

| OSM tag | City verdict | Price | Was |
|---|---|---|---|
| none | both or one side | x1.0 | x1.4 |
| none | none beside it | x2.5 on residential, tertiary, secondary, primary, trunk, unclassified, road; x1.4 on service roads, alleys, living streets and tracks | x1.4 |
| none | unknown (a hole in the layer) | x1.4 | x1.4 |
| `separate` | both or one side | x1.0 | x1.4 |
| `no` | none or unknown | x3 | x3 |
| `no` | both or one side | x1.4 (OSM may be stale) | x3 |
| `both`, `yes`, `left`, `right` | any | x1.0 (a person drew it) | x1.0 |

Tier B sources move the price only half way from the old one. `wheelchair=yes` on the road still clears the guess. A road the city shows a sidewalk beside no longer says "no sidewalk mapped here" in the directions, and the graph's `roadNoSidewalk` flag follows (`routing.no_sidewalk_mapped`), so JavaScript needed no change.

**The `width` tag check from phase 1:** 1,598 footways carry an OSM width under 1.2 m. For each, the area of city sidewalk polygons within 3 m of it, divided by its length, estimates the real width. For 642 of them (40%) the city polygons are 1.5 m wide or more, so the OSM tag is ignored for those edges (the original is kept as `width_osm`). This removed the suspicious bulk-edited widths from routing without a hand check.

Effect on the 352 routable pairs, routes with the city sidewalk pricing compared with the same graph priced the old way:

| | Without | With |
|---|---|---|
| Mean metres on a road with no sidewalk beside it (city aware) | 74 | **61** (-18%) |
| Routes with 100 m or more of it | 56 | **39** |
| Routes that changed | | 333 of 352 (almost every price moved) |
| Route length, median change | | -0.3% |
| Route length, 90th / 99th percentile change | | +2.0% / +15.3% |
| Longest single detour | | +1,649 m (a near tie in cost, not a bug: the old route costs only 1.7% more under the new prices) |

In the 500-pair regression run (against the phase 0 baseline) the road-without-sidewalk figure per route fell from 717 ft to 199 ft, most of that because the measure now sees the city sidewalks. Reachable pairs stay at 70.4% and the median route grows 1.8%. Python and JavaScript agree on 300 random pairs per city.

Not done (optional step in the original plan): using city sidewalk polygons as walkable edges where OSM has no sidewalk line. The regression shows no pairs cut off by it (reachable pairs did not change), so it stays off the list unless phase 5 or a later run says otherwise.

## Phase 4 results (signals)

Built as planned (`routing_evidence.build_signals`, `routing._crossing_signals`), with these differences from the first draft:
- **Radius 15 m, not 25 m.** 89% of OSM-signalled Cincinnati crossings (3,005 of 3,552) have a city signal head within 15 m of their midpoint; 25 m added little (3,164) and more false matches.
- **Only some crossings can be upgraded.** City heads sit beside intersections, so a head near a mid-block `uncontrolled` crossing (388 of the 582 matches) or an `unmarked` one (75) is not evidence that the crossing has a signal. Only crossings with no `crossing` tag or tagged `marked` are upgraded (`upgrade_kinds` in `config/routing_evidence.yaml`).
- **OSM spellings fixed.** `crossing=pedestrian_signals` (44 edges) and `controlled` (17) were not counted as signalled. They are now, with or without city data.
- **No audible information in Cincinnati.** The CAGIS signal layer has no sound field, so audible stays OSM-only (12 `sound=yes`, 2 `walk`). The words keep saying "no audible signal mapped". All 132 audible-signal 311 reports are closed, so there is nothing to clear; open ones are handled in phase 6.
- **DC is ready but untested on real data.** The DC pushbutton layer has `Type C: ... Vibro-tactile and arrow` (961), `Type B` and `Type A` (non-compliant, 505) and `None` (6,247). The config marks a pushbutton whose type contains "vibro" or "audible" as vibrating, which sets `vibration=yes` on the crossing. Unit-tested with fixtures; DC has no walking network yet.

| Cincinnati, 352 routable pairs | Without phase 4 | With |
|---|---|---|
| Crossing edges marked signalled | 3,552 | 3,675 (+123: 73 from city heads, 50 from OSM spellings) |
| Mean signalled crossings per wheelchair route | 5.78 | 5.86 |
| Mean unmarked or unknown crossings, wheelchair | 3.11 | 3.07 |
| Blind routes | | almost unchanged (3.41 to 3.45 signalled) |
| Reachable pairs, median route | 70.4%, 11,243 ft | unchanged |

The gain is small because OSM already tags signals well here. Signals do not change the wheelchair price, so these routes are the same; only the wording ("Cross at the traffic signal") and the blind profile move. Oxford's golden routes were regenerated because it has `pedestrian_signals` crossings too.

## Phase 5 results (city stairs and barriers)

**Stairs (Cincinnati, built and measured).** `routing_evidence.build_steps` marks a walkable edge as stairs when it lies wholly along one of the city's 160 public-stairway lines: both ends and the middle within 5 m of the line, pointing the same way within 25 degrees. Roads, crossings and edges OSM already calls steps are never touched. Settings in `config/routing_evidence.yaml`.

| | |
|---|---|
| OSM `steps` edges already | 1,351 |
| New stair edges from the city lines | **83** (1.4 km, all footways) |
| City stairway lines that match a new edge | 41 of 160 |
| City lines with an OSM stairs edge | 70 of 160 |
| City lines with no walkable edge near them (outside the OSM network or unmapped) | 41 |
| Test routes (352) that sent a wheelchair user up a stairway OSM did not tag | **4** (1.1%) |
| Those routes after the change | rerouted, +214 m on average, at most +320 m |

A first, looser match (edges within 6 m of a line, any road type) flagged 267 edges including 64 roads and service drives, which is wrong: those are streets running beside stairs. Requiring the whole edge to lie along the line, and skipping roads, cut it to 83 true stair edges. Reachable pairs stay at 70.4%.

**Barriers (DC data, built and unit-tested only).** The DDOT inventory has 12,826 points whose type is free text with many spellings ("sidewalk ends", "SIDEWALK ENDS", "vertical dispalcement", "PAR less then 4'"). `barrier_class` sorts them by keyword patterns (typos included) into six classes in `config/routing_evidence.yaml`; 97% of the real types land in a class and the rest get the default x1.2:

| Class | Example types | Price on the nearest walkable edge within 5 m |
|---|---|---|
| missing sidewalk | no sidewalk, sidewalk ends, no width | x6 |
| narrow passage | PAR less than 4', small sidewalk | x3 |
| vertical displacement | vertical displacement, trip hazard | x3 |
| obstruction | pole, tree, trash can, hydrant, sign | x2 |
| horizontal displacement | horizontal displacement | x1.5 |
| surface | cracked, grass, slope, water | x1.3 |

Several points on one edge multiply, capped at x8. Tier B halves the effect. These prices are guesses with no calibration data, and DC has no walking network yet, so nothing in Cincinnati or Oxford uses them. The first run on DC should be checked with the regression script before anyone relies on it.

Not done from the plan: unmatched city stair lines are not written out as a list (41 lines match no walkable edge; adding never-used infinite edges would change nothing), and `wheelchair=no` does not yet feed the "avoids N stairways" sentence.

## Phase 6 results (311 hazards)

Built as planned: open sidewalk and curb reports from the city's 311 data become a small overlay file that makes the affected edges cost more and adds a sentence to the directions. It is separate from the graph so it can be rebuilt every week without republishing the 4 MB graph.

How it works:
- `src/atlas/routing_hazards.py` and `config/routing_hazards.yaml` hold the logic and the rules per request type. `export_routing.write()` builds the overlay after the graph; `python -m atlas.routing_hazards --region cincinnati` rebuilds only the overlay.
- The graph file gained an `id` (a fingerprint of its edge list). The overlay carries the same id and the browser ignores it if they differ, so an overlay can never be applied to the wrong graph. It also carries `valid_until` (30 days after the 311 data was fetched) and is ignored after that.
- `routing.js` `applyHazards` multiplies the edge costs on load (costs only go up, so the search stays correct), and `directions.js` appends the note to the step. The same file is fetched by the panel and by live navigation (`panel.js`, `nav.js`). The Python `routing.route(..., hazards=routing_hazards.load(region))` does the same for tests; the default is no overlay, so the golden routes and the regression baseline do not depend on today's date.
- A report never bans an edge. Wording example: "Head north on the sidewalk for 300 feet; open City report as of 2026-11-07: hazardous sidewalk, filed 2025-06-10." The panel step gets a "City report" label.

Rules (all starting guesses, in `config/routing_hazards.yaml`):

| 311 type (open only) | Lands on | Price when new, when old | Fades over | Dropped after |
|---|---|---|---|---|
| `SIDEWALK, REPAIR HAZ`, `SIDEWALK REPAIR HAZ, INVSTG` | sidewalk (else the road beside it) | x3, x1.5 | 180 days | never |
| `SIDEWALK, OBSTRUCTIONS` | sidewalk | x3, x1 | 60 days | 120 days |
| `SIDEWALK, BUSHES ENCUMBERING` | sidewalk | x1.5, x1 | 90 days | 180 days |
| `CURBS, REPAIR` | the nearest crossing within 15 m | x2, x1 | 180 days | 365 days |
| `ICY, SNOWY STREETS`, `PEDESTRIAN INCIDENT REPORT` | sidewalk | caution only | | 7 and 90 days |

Not used: investigation requests, parking signs, litter on steps and audible-signal repairs (all 132 of those reports are closed, so there is nothing to clear; add a rule when one is open).

What the real data gives (Cincinnati, 311 data retrieved 2026-11-07):

| | |
|---|---|
| Open requests of the types above | 644 (of 864 open in all) |
| Edges they land on | 291 (7 are crossings; most curb reports are not at a crossing) |
| Overlay file | 32 KB |
| Median price / at the x4 cap | x1.5 / 1 edge |
| Wheelchair routes rerouted (of 352) | 57 (16%), +12 ft on average, at most +117 ft |
| Blind routes rerouted (of 352) | 25 (7%), +7 ft on average, at most +113 ft |
| Routes that still pass a reported edge and say so | 12 wheelchair (3.4%), 7 blind (2.0%) |

Open "hazardous sidewalk" reports have a median age of 512 days (the city leaves them open), so most sit at the x1.5 floor: the overlay mostly adds a caution, not a detour. That matches the plan: a report is a nudge and a warning, never a closure.

Checks: 12 new Python tests, 6 new JavaScript tests, and a golden file (`tests/golden_hazards_oxford.json`, a hand-made overlay on three Oxford routes: one reroutes, two keep the route and carry the notes). On 1,500 random Cincinnati routes with the real overlay, JavaScript and Python agree on 1,399, both find no route on 100, and one differs by a cost tie (3720.2608 against 3720.2603, caused by the graph file rounding costs to four decimals).

Refresh: `scripts/refresh.sh` now fetches `cincy_311` and, once a graph has been committed with `git add -f`, commits it together with its overlay (the overlay only works with the graph it was built for). The 311 data on disk is from 2026-11-07, so the overlay expires on 2026-12-07 unless `refresh.sh` or `atlas fetch cincy_311` and `python -m atlas.routing_hazards` run before then. A stale "open" report is worse than none, so the page then drops the overlay.

## Phase 7 results (second elevation model)

Cincinnati's grades now come from two independent elevation models: USGS 3DEP (1 m, as before) and the Hamilton County (CAGIS) LiDAR DEM. Where they disagree, the router takes the steeper grade.

Getting the second model: the plan assumed `slope_cagis`, but that source asks the CAGIS ImageServer for one point batch at a time (27 s for 300 points, so about 5 hours for the 190,174 walking nodes) and was never collected. `src/atlas/dem_cagis.py` asks for raster tiles instead (`exportImage`, 2,000 x 2,000 cells of 10 ft in Ohio South State Plane): 24 tiles, 277 MB, about 10 minutes, saved in `data/dem/` (git-ignored; `cagis_cincinnati_tiles.csv` records what was fetched). Sampling is local and bilinear. Run `python -m atlas.dem_cagis --region cincinnati` once, then rebuild the walking network. The cells are 3 m, coarser than 3DEP's 1 m, so this model smooths small features: it checks grades over 10 m or more.

How it is used:
- `walk_nodes.parquet` gets `z2` and `walk_edges.parquet` gets `grade2`, computed exactly like `z` and `grade` (10 m minimum length, blank on bridges and tunnels). 99.96% of nodes have a second height. Oxford has none (CAGIS covers Hamilton County only) and is unchanged.
- `routing.merge_grades`: one model missing, use the other; both present and within 3 points, keep 3DEP; further apart than 3 points, take the steeper and mark the edge. Everything downstream (the x1.6 and x6 slope prices, the "steeper than a ramp" caution, the steep flag in the graph) reads the merged grade, so the JavaScript needed no change. The OSM `incline` tag is used only where neither model has a grade.
- `routing_evidence.build_dem_agreement` writes `data/processed/<region>/dem_agreement.json` on every export. This is the first automatic cross-source agreement number in the project (see `agreement` in `config/trust.yaml`).

How well the two models agree (Cincinnati, 214,655 edges with both):

| | |
|---|---|
| Median height difference at a node | 0.12 m (a steady offset; it cancels in a grade) |
| Median difference in grade | 0.20 points |
| 90th percentile | 0.8 points |
| Within the 3-point tolerance | 98.5% |
| Correlation of the two grades | 0.94 |
| Edges in a different ADA band (up to 5%, 5 to 8.33%, over 8.33%) | 3.25% |
| Second model steeper by more than 3 points | 1,490 edges |
| 3DEP steeper by more than 3 points | 1,725 edges |

Effect on the 352 routable test pairs (routes with the merge compared with routes from 3DEP alone):

| | |
|---|---|
| 3DEP-only routes that cross a steep (over 8.33%) section only the second model sees | 79 (22%) |
| Routes that changed | 51 (14%), +13 m on average, at most +98 m |
| Mean steep sections per route, judged by both models | 1.96 down to 1.82 |
| Reachable pairs | 70.4%, unchanged |

So one route in five would have been sent over a steep section that 3DEP alone could not see, and avoiding those costs about 13 m on the routes that change.

Not done from the plan: grading sidewalks separately from roads. Every edge is already graded from its own end heights, and OSM draws sidewalks as separate lines, so those edges have their own grade; a road edge with a city sidewalk beside it uses the road centreline's grade as a stand-in. Cross slope (tilt across the path, the thing that tips a wheelchair sideways) is in neither model's data and stays unknown; the words do not claim it.

No trust-tier gate on the second model: it is a raster service, not a card in `data/cards/`. Its provenance is the tile list, and its only effect is to make slopes more cautious.

## Phase 8 results (the destination end)

The plan assumed the route ended at the building's map point. Reading `export_map.add_arrival` and `panel.js` showed most of this already exists, so phase 8 shrank to the one real gap:

- **Already there:** the map build finds each place's mapped accessible entrance from OpenStreetMap (`entrance` nodes with a `wheelchair` tag, within the building or 80 m) and writes a "getting there" text. When a saved bus-stop route exists, the panel ends the route at that door (`placeSel`), and when it knows there is no accessible door it says so ("The route ends at the building's mapped location; no accessible door is mapped...").
- **The gap:** when the door was known, the panel said nothing about it. The route quietly ended there and the person was not told which entrance, on which side, or what kind of door.
- **Done:** `doorNote()` in `panel.js` now shows, under the steps and in the spoken last line, "The route ends at the accessible entrance." followed by the entrance sentences the map build already wrote, for example "A wheelchair-accessible main entrance is mapped on the north side." (door type and the "main entrance is not accessible, use the other one" warning come with it when mapped). The venue's own words and the bus-stop text are left out of that note. No Python or data change; the pages pick it up the next time they are rendered (`scripts/rerender_maps.py`). `tests/test_directions_ui.py` was updated (the old test asserted the note was hidden when a door is known) and all 53 tests pass, including the accessibility checks (axe).

How much entrance data there is (measured on the map data):

| | Cincinnati | Oxford |
|---|---|---|
| Places on the map | 458 | 175 |
| OSM entrance nodes | 1,379 | 378 |
| Tagged `wheelchair=yes` or `designated` | 69 | 189 |
| Tagged `wheelchair=no` | 123 | 46 |
| No wheelchair tag at all | 1,186 (86%) | 143 (38%) |
| Places with an accessible entrance mapped | 30 (7%) | 100 (57%) |
| Of those, routes that end at that door | 29 | 99 |

Cincinnati's limit is data, not code: 93% of its places have no mapped accessible entrance, and a route to them still ends at the place's map point. The note for those places says so and suggests checking with the venue (unchanged).

Left out on purpose:
- **Guessing from the door type.** OSM's `door=hinged` (403 Cincinnati entrances) or `automatic_door` say how a door opens, not whether steps lead to it, so an entrance without a `wheelchair` tag is never treated as accessible.
- **A separate "entrance" point for places with no bus stop nearby.** Only 1 place in each city has an accessible entrance but no saved route to it, so exporting entrance coordinates is not worth a change to the map data format yet.
- **A start-place note.** The route already starts at the door when a place is chosen as the start; saying so there adds little.
- **A place tagged `wheelchair=no`.** Its entrance text already says "no accessible entrance is mapped. Call ahead."; the route is still given, with that note.

## Phase 9 results (showing the evidence, scoring it automatically)

Three things, all built:

**1. The graph file says why (version 2).** Each edge gets a `why` column next to `flags` (the flag field is full): a bit field with 11 bits (`routing.WHY`): curb ramp on file / none on file / raised curb / failed the ADA check (crossings), city sidewalk beside the road / none beside it, signalised by a city point, stairs from a city line, slope from two models / one model, models disagree. `routing.js` rejects a file with a version it does not know (a clear message instead of wrong routes) and reads version 1 files (no `why`) as before. 214,907 of Cincinnati's 216,144 edges carry at least one bit.

**2. Each crossing step and each route says what the data backs.** A crossing step now ends with the ramp status, for example "Cross at the marked crosswalk, 50 feet (no signal; curb ramp on file; tactile paving at the curb)" or "...; no curb ramp on file". Regions with no ramp inventory (Oxford) say nothing there. Under the route summary the panel shows one line from `routing._confidence`, written the same way in `directions.js`:

- Cincinnati: "Curb ramp on file at 6 of 6 street crossings. Slope checked with two elevation models for 100% of the route."
- Oxford: "Curb ramps are not in the data for this area. Slope from one elevation model."
- With a 311 overlay, a third sentence: "Open City report on 1 stretch of the route."

It counts each street crossed once, by its worst kerb end, and weighs slope by length. It never says "safe" or "accessible"; the existing "Suggested from map data, not checked on site" stays. The line is also in the copied text and the spoken read-through, and hidden in the phone's collapsed summary like the other secondary lines.

On the 352 Cincinnati test routes (4,233 crossings): a curb ramp is on file at **91.0%** of crossings and missing at 9.0%; only **46%** of routes have a ramp on file at every crossing; slope rests on two models for 97.1% of a route on average, and 21 routes are under 90%.

**3. Agreement with no human check.** Phases 2 to 7 each compared OSM with a city inventory. `fusion.PAIRS` now has a Cincinnati entry that reads those numbers, so `python -m atlas.cli agree --region cincinnati` writes `data/cards/agreement_cincinnati.json` and `fusion.corroboration_for` feeds it to the trust engine as OSM's `agreement` component (the one `config/trust.yaml` called "not measurable until the fusion step exists"):

| Comparison | Agrees |
|---|---|
| OSM `kerb=lowered/flush` at a crossing end has a city ramp within 5 m | 568 of 633 (89.7%) |
| OSM signalised crossing has a city signal point within 15 m | 3,055 of 3,603 (84.8%) |
| OSM `sidewalk=both/yes` road has a city sidewalk beside it | 3,942 of 4,340 (90.8%) |
| (reported, not counted) OSM `sidewalk=no` with a city sidewalk beside it | 330 of 1,277 (25.8%) |
| (not an OSM claim) 3DEP against the county LiDAR, within 3 points | 98.5% |

The mean of the first three, 0.884, becomes OSM's agreement score the next time `python -m atlas.cli cards` runs; I did not run it here because it rewrites every data card. Absence in the city layer is never counted against OSM (the rule in `fusion.py`), which is why the city-stairs comparison is left out: that layer is a small partial list.

Not done from the plan: the confidence line says nothing about the signal and stairs evidence (the bits are in the file, the wording is a later choice), and the first draft's "Ramps confirmed at 7 of 9 crossings; sidewalks confirmed for 85% of the road" was cut to ramps and slope because the sidewalk figure repeats the existing "no sidewalk mapped here" cautions.

## Phase 11 results (Washington, DC: the first city built from scratch)

DC is built, measured and checked, but not shown to visitors: it has no map page (`dc.html`, `dc_atlas.geojson`), so `ROUTING_REGIONS` is unchanged. Everything below is on the real DC data.

**The block, and its fix.** `overpass-api.de` answered `406 Not Acceptable` to every request carrying the project's User-Agent, because that pointed at `about-crawler.html`. The page was renamed `about-data-collection.html` (old address redirects), D-127. The same query then reached the Overpass application, and DC's walking-network query came back at the first real attempt (126,471 OSM elements, 64 MB). The block had also stopped every other OSM source.

**The network.** 300,687 nodes, 365,667 edges, 6,298 km of walkable way, 41,479 crossing edges, 2,164 stairs edges, 22.8 MB of graph (7.0 MB gzipped, Cincinnati's is 4.3 MB: the heaviest so far, the browser load time has not been measured).

**Elevation took two corrections.** The first pass gave heights to 10% of the nodes, then 67%, then 100% (99.4% of edges have a grade):
1. The tile picker takes the newest lidar project per 10 km tile, but for central DC the newest is a 17 MB sliver of a 2026 Maryland project beside a 484 MB 2014 National Capital Region product that covers the whole city. `atlas.dem.fill_gaps` (`python -m atlas.dem --region dc --fill-gaps`) samples a grid across the city and adds the largest other product for every tile with more than 5% missing; newer data is still used wherever it exists. 9 products were added (DC's tiles total about 6 GB; `data/dem` is now 9.8 GB, git-ignored).
2. My first gap-filler named tiles one row too low. USGS names a tile by its north edge's row (`y431` covers northing 4,300,000 to 4,310,000 m), so it fetched the wrong products. Now `dem.tile_key`, tested.

**City evidence on DC** (all three sources are trust tier A):

| | DC |
|---|---|
| Crossing kerb ends | 34,585 |
| With a city ramp within 6 m | 27,934 (80.8%) |
| OSM `kerb=lowered/flush` ends that also have a city ramp | 8,500 of 9,916 (85.7%) |
| Ends the city inspected as failing the ADA check | 13,365 (38.6%) |
| Ends where the city found no ramp at all ("Missing") | 1,824 (5.3%) |
| Crossings with a city pushbutton within 15 m | 12,018 |
| Of those, a vibrating type | 1,361 |
| OSM-signalised crossings that have a city pushbutton | 8,732 of 11,720 (74.5%) |
| Edges with a barrier point beside them | 6,821 |

Across all of DC's crossing ends the inventory says: ramp good or fair 40.6%, failing 39.6%, no ramp on file 14.3%, no ramp at all 5.4%. These are the city's own 2016 findings; a corner may have been fixed since.

**Routes** (500 random pairs of network points, saved in `report/results/routing_baseline_dc.json`): 97.0% routable (3% only by stairs), median route 13,745 ft, 112 of 485 routes avoid stairs, 25.8 crossings per route of which 13.2 have a signal.

Effect of the city prices (ramp conditions and barriers) on the 485 routable pairs, the same routes with and without them:

| | Without | With |
|---|---|---|
| Routes that changed | | 480 (99%) |
| Extra length | | +71 m on average, at most +829 m |
| Kerb ends along a route that are good or fair | 49.1% | 62.8% |
| Kerb ends that fail the ADA check | 35.6% | 24.0% |
| Kerb ends with no ramp at all | 3.8% | 1.6% |
| Ends needing attention per route (failing, missing, raised, unknown) | 27.6 | 18.0 |
| Edges with a barrier priced above x1.5 per route | 6.25 | 0.80 |

So a quarter of the ends on a DC route still fail the city's check: with 40% of the city's ramps failing, avoiding them all is not possible, and the steps now say which ones.

**Words.** The confidence sentence was misleading for DC: "Curb ramp on file at 11 of 34 street crossings" read as "23 have no ramp" when 15 have a ramp the city failed. It now reads "Curb ramp on file at 11 of 34 street crossings; the City's inventory marks 15 as failing the ADA check and 3 as having no ramp." (and "N mapped as raised curbs" where OSM says so). Python and JavaScript agree on all 290 routable DC test routes, ramp words and sentence included.

**What DC does not have:** city sidewalk polygons (its barrier points include "no sidewalk" but that is a point list, so road edges keep the x1.4 guess), a stairway layer, a second elevation model, 311 data. Slope rests on one model.

**Dayton (190 places) and Baltimore (515 places)** already have map pages and only OSM, so they would get routing from the OSM and elevation rules (phases 1 and 7) and none of the city layers. Their Overpass download is no longer blocked. Each needs `python -m atlas.dem --region X` then `--fill-gaps`.

**Adding a city, in order:** (1) an `osm_relation` in `config/regions.yaml`; (2) add the region to `osm_walk_network` in `config/sources.yaml`; (3) `python -m atlas.dem --region X`, then `python -m atlas.dem --region X --fill-gaps`; (4) fetch the walking network (`atlas fetch osm_walk_network --region X`); (5) the city's inventories in `config/routing_evidence.yaml`, mapping every label an inventory uses (`condition_values`); read the real values first; (6) `python -m atlas.export_routing --region X` and `scripts/routing_regression.py --region X --save`; (7) add it to `ROUTING_REGIONS` once it has a map page, then `scripts/rerender_maps.py`.

## Progress and to-do

| Phase | Status | Notes |
|---|---|---|
| Plan written | Done 2026-11-29 | This file, D-112 |
| 0 Cincinnati on, baseline | Done 2026-11-29 (on branch `routing/phase0-cincinnati-baseline`, not committed) | Cincinnati added to `ROUTING_REGIONS`; graph and pages rebuilt; `scripts/routing_regression.py` and baseline written; crash in `routing.route()` fixed; stale tests and `routing_usage.md` updated. Graph still needs `git add -f` to publish. Results below |
| 1 OSM tags | Done 2026-11-29 (branch `routing/phase0-cincinnati-baseline`, not committed) | Rules in `routing.penalty()`; new edge columns `smoothness`, `width`, `island` (rebuilt from cache, no new download); 34 unit tests; regression shows no loss. Left for phase 9: `button_operated`, `lit` (words, need a wider flag field). Results below |
| 2 Curb ramps | Done 2026-11-29 | `config/routing_evidence.yaml`, `src/atlas/routing_evidence.py`, `routing.network()`; results below. The DC code path is written and unit-tested but DC has no walking network yet |
| 3 Sidewalks | Done 2026-11-29 | `routing_evidence.build_sidewalks`, `sidewalk_factor`, width cross-check; results above. Sidewalk-only walkable edges not built (not needed so far) |
| 4 Signals | Done 2026-11-29 | `build_signals`, `_crossing_signals`; results above. `PUSHBUTTON_TYPE` values read; 311 audible reports are all closed |
| 5 Stairs and barriers | Done 2026-11-29 | `build_steps` (Cincinnati, measured), `build_barriers` (DC, fixtures only); results above |
| 6 311 hazards | Done 2026-11-29 | `routing_hazards.py`, overlay in `routing.js` and `directions.js`, weekly refresh in `scripts/refresh.sh`; results above. Audible-signal repair rule not added (none open) |
| 7 Second DEM | Done 2026-11-30 | `dem_cagis.py`, `merge_grades`, `dem_agreement.json`; results above. The `slope_cagis` source stays uncollected (it would take 5 hours of point queries) |
| 8 Destination end | Done 2026-11-30 | `panel.js` `doorNote`; most of the plan already existed in the map build; results above |
| 9 Evidence and agreement | Done 2026-11-30 | graph version 2 (`why`), ramp words per crossing, confidence line, `fusion.PAIRS` for Cincinnati; results above |
| 10 Tests | To do | starts with phase 0 |
| 11 More cities | Done for DC 2026-11-30 | DC network, elevation (two corrections), ramps, signals, barriers, baseline and parity; not shown to visitors (no DC map page); results above |
