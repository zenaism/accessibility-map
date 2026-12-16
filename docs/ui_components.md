# UI components (foundation B0)

The shared look and behaviour of the Accessibility Map, style A Harbor. One Python module, `src/atlas/ui_foundation.py`, returns the CSS, the icon sprite and the JavaScript; the files it reads are in `src/atlas/web/foundation/`. Build sessions B1 to B4 use these and do not edit each other's files. Why and what was decided: D-68 to D-71 in [`decisions.md`](decisions.md). Diagram: [`architecture.md`](architecture.md) section 15.

## Use it in a page generator

```python
from atlas import ui_foundation as ui
html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
{ui.head_snippet()}              <!-- sets data-theme before first paint, defines window.atlasTheme -->
<style>{ui.css()}</style></head>
<body class="ax">{ui.body_snippet()}   <!-- the icon sprite -->
  ...page...
<script>{ui.js()}</script></body></html>"""
```

Rules: every rule in the foundation CSS needs a parent with class `ax`, so a page that does not add `ax` is not restyled (existing screens stay as they are until their own build). Tokens (`--bg`, `--surface`, `--text`, `--primary`, `--focus`, `--control` ...) exist only inside `.ax`; write new CSS with the tokens, never a hex colour. `ui.css()` inlines Figtree (about 45 KB); `ui.css("fonts/")` links the `.woff2` files instead (copy them from `src/atlas/web/foundation/fonts/`). No request leaves the page.

## Theme

Light is the default and the app does not follow the device setting. The choice is stored on the device (`localStorage` key `atlas.theme`, in try/catch) and applied as `<html data-theme="light|dark">` by a script in `<head>`, so there is no flash.

```js
atlasTheme.get();        // "light" | "dark"
atlasTheme.set("dark");  // stores, applies, fires atlas:theme-changed; returns the theme now in use
```

Anything other than `"dark"` means Light. If storage is blocked the choice lasts until the page closes. `ui.appearance_group()` is the Settings row (Light / Dark, native radios `name="atlas-theme"`); foundation.js keeps it in step with `atlasTheme`. The map pages' vector basemap has its own dark style (D-151); the USGS basemap of the other maps stays light in dark mode: `--map-*`, `--pin-*`, `--user-dot` and `--route` are the same in both themes, pins have a dark outline and a white halo.

## Events

All on `document`, payload in `event.detail`. `atlas.on(name, fn(detail, event))` returns an `off()` function. `atlas.emit(name, detail)` returns how many real listeners took it (0 before the owning build lands) and never throws. A no-op listener is built in for every name.

| Event | Payload | Fired by | Listener owner |
|---|---|---|---|
| `atlas:open-report` | `{placeId, region}` (both optional) | Report tab, desktop Report button, place-card Report button | B2 (report) |
| `atlas:open-saved` | `{}` | Saved tab and Saved link | B1 (map and Saved) |
| `atlas:open-ask` | `{placeId?}` | Ask tab and button, "Ask about this place" | B3 (chat) |
| `atlas:region-changed` | `{region}` | the city switcher | B4 (city) emits and listens; others may listen |
| `atlas:theme-changed` | `{theme}` | `atlasTheme.set()` | anyone |

Markup shortcut: an element with `data-atlas-emit="atlas:open-report" data-place-id="..." data-region="..."` fires the event on click (`ui.button(..., emit=..., place_id=..., region=...)`). If the element is a link and a listener took the event, the default navigation is cancelled; if nobody listens the plain `href` is followed, so a page works before the other builds exist. Give such links a real `href`.

## Components

Python builders return HTML strings; classes can be used by hand.

| Component | Builder | Classes and notes |
|---|---|---|
| Button | `button(label, kind, icon, icon_only=, block=, href=, emit=)` | `.btn` + `.btn-primary` / `-secondary` / `-ghost` / `-danger`; `.btn-icon` (44 px square, `.round`); `.block`; disabled and `aria-busy` styles. Icon-only buttons get `aria-label`. One primary button per screen. |
| Chip | `chip(label, pressed)`, `chip_row` | `.chip[aria-pressed]` with a check mark when on; `.chip-row` scrolls sideways. |
| Search field | `search_field(placeholder, value, id=, label=)` | `.search` with `role=search` (give each one a different label). |
| Text field | `text_field(label, id=, hint=, error=, multiline=)` | `.field`, `.input`, `.textarea`, `.hint`, `.err`; error is linked by `aria-describedby`, `aria-invalid`. |
| Switch | `toggle(label, checked, id=)` | `.toggle[role=switch][aria-checked]`; fires `atlas:switch` on the element. |
| Radio group | `radio_group(label, [(value, text)], value, id=)` | `.choice[role=radio]` in `role=radiogroup`; arrow keys; fires `atlas:choice {value}`. |
| Appearance | `appearance_group(current)` | `.seg` native radios `name=atlas-theme`. |
| Stars 1 to 5 | `star_rating(name, value)` | `.stars` `.star`, native radios, for the report form (B2). |
| Rating badge | `rating_badge(rating, large=, reported=)` | `.badge.yes/.partial/.no/.unknown`; always symbol + word: Accessible, Partly accessible, Not accessible, Not known. **The ring on Partly accessible is the badge's own text colour (`border-color: currentColor`, 2 px): one ring colour, no second hex.** |
| Place card | `place_card(name, rating, facts, source, place_id=, region=)` | variant B (rating first): `.place.card`, `.ratetile`, `.stat3`, `.conf`; Route here, Save, More details, Report a problem (fires `atlas:open-report`). |
| Bottom sheet, docked | `sheet(title, body, id=)` | `.sheet` + `.grab`. |
| Bottom sheet, modal | JS `atlas.ui.sheet.open({title, html \| node, onClose})` | `role=dialog aria-modal`, focus trap, Escape and scrim close, everything else `inert`, focus returns to the opener. Put `data-autofocus` on the control to focus first; `data-sheet-close` closes. |
| Banner | `banner(text, "warn"\|"info", action=)` | `.banner` `role=status`. |
| Toast | JS `atlas.ui.toast(text, {action: {label, onClick}})`; static `toast()` | live region `polite`, 6 s (10 s with an action). |
| Empty / error state | `state(title, text, icon, error=)` | `.state`, `.state.error` (`role=alert`). |
| Tab bar (phone) | `tabbar(active, hrefs)` | `.tabbar.four` Map, Saved, Ask, Report (flag icon, name "Report a problem"), 60 px tall, `aria-current="page"` on the active one; `atlas.ui.setTab(name)` moves it. |
| Top bar (desktop) | `topbar(active, hrefs)` | `.appbar.top` brand, Map, Saved, Settings, Report a problem (secondary), Ask (the one filled button). Use `.only-phone` / `.only-desktop` (breakpoint 900 px) to show one of the two. |
| Map parts | classes `.pin.yes/.partial/.no/.unknown`, `.you` (`.ring`, `.dot`), `.routecase` + `.routeline` | fixed colours in both themes. |
| Icons | `icon(name)`; JS `atlas.ui.icon(name)` | `<svg class="ic"><use href="#lucide-NAME"/></svg>`, `currentColor`; names: `ui.icon_names()`. `more` is the circled "i" drawn in the frames; `dots` is the three-dot overflow icon; `share` is the link icon used for "Copy link"; `copy`, `sun`, `moon` are Lucide additions (not in the frames). |

Targets are 44 px or more; focus is a 3 px ring in `--focus`; motion honours `prefers-reduced-motion`.

## Check it

```bash
python scripts/build_ui_components.py                     # build/ui_components/components.html (not shipped, git-ignored)
python scripts/check_ui_foundation.py --shots build/shots # measured: contrast, targets, names, focus, requests, scroll, axe
pytest tests/test_ui_foundation.py
```

The checks run the page at 375 and 1280 px in Light and Dark and fail on: text under 4.5:1 (3:1 for large text), control borders, icons or focus rings under 3:1, a target under 44 px, an interactive element without an accessible name, a visible-focus gap, any request that leaves the local server, horizontal scroll, and (when `.axe` is installed, see `tests/test_assistant_ui.py`) any axe violation. Disabled controls are exempt from contrast (WCAG 1.4.3).

## Who owns which file

| File | Owner | Others |
|---|---|---|
| `src/atlas/ui_foundation.py`, `src/atlas/web/foundation/*` (CSS, JS, icons, fonts), `src/atlas/ui_checks.py`, `src/atlas/ui_components_page.py`, `tests/test_ui_foundation.py`, this doc | B0 | read only; ask for a new component or icon by adding it here in a follow-up B0 change, not by editing in a screen build |
| New map app: `src/atlas/map_app.py`, `src/atlas/web/map/{map.css,map.js,nav.js}`, `tests/test_map_app.py`; `map_viewer.render()` dispatch (`legacy=True` keeps the old page) | B1 | call the builders; listens for `atlas:open-saved`, fires `atlas:open-report` and `atlas:open-ask` |
| Rate or report form: `src/atlas/report_form.py`, `src/atlas/web/report/{report.js,report.css}`, `tests/test_report_form.py`, the contract tests in `tests/test_report_sql.py`. The old `report_ui.py` and the SQL are unchanged. | B2 | listens for `atlas:open-report`; closes on `atlas:open-saved` and `atlas:open-ask`; one hook block in `map_app.py` (B1's file) |
| Chat screen: `src/atlas/assistant/page.py` (`app_html`, `build(legacy=)`), `src/atlas/web/chat/{chat.js,speech.js,chat.css}`, the answer composer (`assistant/composer.py`, `web/assistant/composer.js`, `engine.js`, `schema.py`, `llm.py`), `tests/test_chat_app.py`, `tests/test_assistant_short_answers.py`, the golden files | B3 | fires `atlas:open-report`, `atlas:show-places`, `atlas:route-to`; the Ask tab target is `ask.html` |
| City switcher: `src/atlas/web/map/region.js`, `regionui.js` (inserted into `map.js` at `/*__REGION__*/`), `config/regions.yaml`, `src/atlas/regions.py` (catalog, closest, notice), `tests/test_region_switcher.py`, `tests/test_regions_catalog.py`, `tests/js/regions*.{js,json}`; the Ask city line in `web/chat/chat.js` | B4 | emits `atlas:region-changed {region}`; `window.atlasRegion()` returns the current city; the chat reads `?region=` then `atlas-region` |

Screen-specific CSS goes in the screen's own file, scoped under `.ax`, built from tokens. Do not add colours, icons or events to the foundation from a screen build.

## Differences from the frames (found while building)

1. The frames set the app-bar buttons to a transparent border and background, which hid the secondary border on desktop "Report a problem" (measured 1.0:1) and would blank the filled Ask. The foundation restores them (`.ax .appbar .btn-secondary`, `.btn-primary`).
2. The inverse toast's Undo button had a 2.5:1 (light) and 1.8:1 (dark) focus ring. Its ring now uses the toast text colour.
3. The Partly accessible ring is 2 px (the frames' 1.5 px renders as 1 px at normal pixel density).
4. "copy-link": the frames use the link icon (`share`); a `copy` icon is also in the sprite.

## Gaps B1 found in the foundation (B0 to decide; B1 worked around them in `map.css`)

- Not in `harbor.css` although the chosen frames use them: `.tile-grid.three` and `.tile.sm` (type tiles), `.opt` (a bordered group), `h3.sec`, a `[hidden]` rule that beats `.btn { display: inline-flex }`, hiding the native clear button in `input[type=search]`, and a 44 px minimum for inline links inside the panel (`.dfact a`, `ul.plain a`). B1 defines these under `.ax` in `map.css`; if B2 and B3 need them too, move them into `harbor.css`.
- The desktop frames have no Back control; B1 adds one in the panel (D-76).
- `atlas.ui.toast` has no way to place itself above a docked panel; on phone it overlaps the bottom of the sheet for 6 to 10 seconds.

## Gaps B2 found in the foundation (worked around in `report.js`, B0 to decide)

- `atlas.ui.sheet.open` binds only the first `[data-sheet-close]` in the sheet, so a second close button (for example "Got it") did nothing. B2 closes the sheet from a delegated handler in `report.js`; the fix belongs in `foundation.js` (bind every match).
- The form needed `.chip-grid`, a two-column chip layout, `.timeline`, `.photo-prev` and the like: defined in `report.css` under `.ax`.

## Event contract notes from B2

- `atlas:open-report {placeId?, region?}`: with a `placeId` the form opens with that place; without, with no place. The form is only hooked when `window.__RATECFG` is set; otherwise the Report tab follows its link.
- `window.atlasRegion()` (defined in the map page) returns the region the map is showing; B4 should keep it right when the city changes.

## Gaps B3 found in the foundation (worked around in the chat files, B0 to decide)

- `ui.button(..., type="submit")` is ignored: the builder forces `type="button"`, so a submit button needs a string replace (done in `page.py`).
- The sprite has no speaker icon: `page.py` adds a `lucide-volume` symbol to the sprite for Read aloud.
- `ui.sheet.open` binds only the first `[data-sheet-close]`: My needs closes the sheet from its own handler (same gap B2 found).
- `ui.topbar` renders a `<header>`: on the chat page it is turned into a `<div>` (and the brand is `aria-hidden`) so the page has one banner landmark.
- `.ax .opt` style inputs need `inset: -2px` to reach 44 px inside a 1.5 px border (done in `chat.css`).

## Notes from B4

- Every page that has a notion of "the city" reads it in this order: `?region=` in the address, then `localStorage atlas-region`. The map page owns writing `atlas-region`.
- `window.__REGIONS` (the catalog without layer lists) is written into the map page and the chat page by their builders; `report.js` reads city names from it.
- The map files and the new pages contain no city names; `test_no_city_names_are_written_into_the_map_files` keeps it so.
- New foundation gap: the top bar (`ui.topbar`) has no slot for a city control; `map_app.py` inserts the button after the brand with a string replace.

## Notes from the final fixes

- The report form (`report.js`) now runs on the map page and the chat page. A page without the map's data calls `AtlasReport.setPlaces([{id, name, region, rating, layer, pt}])`; `data-rp-inert` on an element tells the form to freeze that element (and only those) while it is open.
- Leaflet is vendored: write `atlas.leaflet.head()` into a page head instead of linking a library from a CDN.
- Theme button: `ui.theme_toggle()` is a sliding switch (sun left, moon right, `role=switch`, named "Dark theme") that sets `atlasTheme`; `foundation.js` keeps `aria-checked` in step with any change of theme. The desktop `ui.topbar()` includes it; pass `settings=False` where the page has no settings (the map).
- Phone route view (D-143): `body.routing` hides the app bar, `.topstack`, the Legend button and the tab bar below 900 px; `#navtop` (banner over the map: `.navcard` = `.stepcard` + `.navthen`), `.navback`, `.navfab` (`#navvoice`, `#navfollow`), and in the sheet `.navsum`, `.busline`, `.navgo`, `.navbar`, `.navmore` (shown when `#panel.navopen`). Code: `nav.js` (`navTop`, `navFabs`, `navMore`, `navGrab`, `busLine`), rules at the end of `map.css`. No new icons or events.
- Spoken directions (D-102): `#voicebox` in the route card (Voice on/off switch, Repeat, a Speed radio group, a Natural voice switch). Icons added to the foundation: `volume`, `mute`, `repeat` (Lucide, ISC). Code: `web/map/voice.js` (`AtlasVoice`), UI in `nav.js` (`voiceBox`, `paintVoice`). Events: none; the choices are in `localStorage` key `atlas.voice`.
