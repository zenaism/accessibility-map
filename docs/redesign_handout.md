# Redesign handout: should the app take the look of the map simulation?

A brief for a fresh session. It asks for research and a write-up, not for a build. The answer goes to the owner as one page (an artifact) so the owner can decide.

Written 2026-12-09 on the branch `map-maplibre` (worktree `.claude/worktrees/map-maplibre`). Nothing in it is decided.

## 1. The question

On 2026-12-08 the owner was shown a simulation of the new map. On 2026-12-09, after trying the real app on the new map engine, the owner wrote: "I kind of like the design you showed me of the map at the beginning, should we do the redesign of our system?"

So the question is open: **should the app's screens be redesigned towards the look of the simulation, and if so how far?** "No", "only the place card" and "everything" are all possible answers. Find out, do not assume.

## 2. What the owner saw and what exists

| Thing | Where | What it is |
|---|---|---|
| The simulation the owner liked | `docs/design/map_redesign_sim.html` in the main checkout, 300 KB, not in git | Oxford only. The map fills the whole screen. Rounded chips float over it at the top. A place opens in a floating card with rounded corners on the right (a bottom sheet under 720 px): name, an access pill, answer rows, then one box per source, then two buttons. Light and Dark. Open it in a browser: it needs the network for the map |
| The app today (live) | `src/atlas/web/map/` (`map.js`, `map.css`, `nav.js`, `streets.js`, `regionui.js`, `voice.js`), built by `src/atlas/map_app.py` into `data/map/*.html` | Search, list, pins, cards, routes, street problems, report form. Leaflet with the USGS basemap |
| The same app on the new map | `data/map/next.html` in this worktree, built by `scripts/render_next_map.py` | The trial page of D-151. A local preview may be running at `http://127.0.0.1:8791/next.html`; if not, serve `data/map` with a server that answers range requests (`serve(root)` in `tests/gl.py`; `python -m http.server` is not enough) |
| The design that was chosen | `docs/design/CHOSEN_DESIGN.md`, the board in `docs/design/board/`, frames in `docs/design/{map,report,chat}/frames`, style "A Harbor" in `docs/design/style/tokens/` | 84 screens decided by the owner on 2026-11-24. The simulation uses the same colours |
| How the UI is put together | [ui_handout.md](ui_handout.md), [ui_components.md](ui_components.md) | Read these first |
| The map redesign so far | [map_redesign_proposal.md](map_redesign_proposal.md), D-151 in [decisions.md](decisions.md), section 24 of [architecture.md](architecture.md) | Engine and places by zoom are built; the card by source is step 6 and not built |
| Other screens | report form (`src/atlas/web/report/`, `src/atlas/report_ui.py`), the assistant chat, the team dashboard (`data/map/dashboard.html`, D-149) | Part of "our system"; say whether they are in scope |

## 3. What to find out

1. **What is really different.** Put the simulation, the live app and the trial page side by side, on a phone (390 px) and a desktop (1280 px), Light and Dark. Name each difference: layout, search, list, card, chips, pins, spacing, type. Say which differences are the map engine (already built) and which are the screen design (not built).
2. **What the owner probably liked.** The simulation has almost no controls: no search, no list, no route, no report form. Part of its calm look comes from that. Say honestly how much of the look survives once the real features are back in.
3. **What other map apps do.** Google Maps, Apple Maps, Organic Maps, OsmAnd, Wheelmap, AccessNow, Wheelmate or similar: where search sits, how the place sheet opens, how lists and maps share a small screen. Use current public sources and link them.
4. **What accessibility asks for.** WCAG 2.2 (target size, focus, reflow, contrast), bottom sheets with screen readers, maps for blind users, one-handed use from a wheelchair. Link the sources. The app is list-first on purpose: a full-screen map must not push the list out of reach.
5. **What must not be lost.** Everything in section 5 below, the 84 decided screens, the contrast-checked palette, and the browser tests (count how many depend on the layout).
6. **The options, as drawings.** At least three, from small to large, for example: (A) keep the screens, only the place card takes the simulation's card; (B) the map page gets a new shell: full-screen map, floating search and chips, floating card; (C) every screen is redrawn in the same language. For each one: a real rendered drawing for phone and desktop with the real features in it, what changes for the user, files touched, rough work, risks, what it does to the tests and to the other sessions that edit `map.js` every day.
7. **A recommendation**, with the reasons and what would change it.

## 4. What to hand back

One artifact (use the `claude-artifacts` tools; call its `guide` first, then read the `pages` and `design` topics). It stays private to the owner. Suggested order: the answer in three lines, the side-by-side pictures, the options with drawings, research with links, what must not be lost, work and risks, open questions for the owner. Short sentences, plain words, no jargon the owner would have to look up.

Then report: the artifact link, a summary of at most ten lines, and what could not be checked.

## 5. Rules

- **Read only.** Do not edit, commit, push or publish anything in the repository or the worktree. Scratch files go in your scratchpad directory. Other sessions are working in the main checkout; do not stop or change their servers (one runs on port 8765).
- **Budget is $0.** Free tools, no paid APIs, no API keys. Never enter credentials. No SQL on the Supabase project. Do not install or upgrade software on the machine.
- **Privacy.** No name, email or other personal detail of the owner in any request to an outside service or in the artifact. The repository is public; the artifact may be shared later.
- **The owner's style.** Minimal, modern, list-first, friendly to screen readers and to wheelchair users on a phone. Tap targets of 44 px. No small print or disclaimers on cards. Data in regular weight, not bold. UI options are shown as real rendered drawings, not described in words. Answers are short.
- **Sources and licences.** Google Places and Yelp are never stored. Screenshots of other companies' apps are not copied into the artifact: describe them or draw a plain diagram, and link the source.
- **Honesty.** Mark what was measured, what was read and what is a guess. Do not present guessed reasons as the owner's.

## 6. Running things

- Python: `.venv/bin/python` of the main checkout, with `PYTHONPATH=<worktree>/src`.
- A browser for screenshots: Playwright's Chromium from that environment, started with `--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist` so the new map can draw without a graphics card. `tests/gl.py` in the worktree shows how.
- The live pages: `https://zenaism.github.io/accessibility-map/data/map/cincinnati.html` and `oxford.html`.
