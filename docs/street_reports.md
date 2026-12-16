# Street problem reports: design (proposed, not built)

Status: **phase 1 built 2026-12-01, database script run the same day; published 2026-12-07.** Decision: D-134 in `docs/decisions.md`.
**Phase 2 built and published 2026-12-07 (D-137, D-138): reports show on the map as signs and routes use them.** The database script with the new functions was run on the live project the same day (20 open Cincinnati reports answered from outside).

**Phase 3 built and published 2026-12-08 (D-144): the map asks "Is this still a problem?". The database script was run on the live project the same day; the question shows on the live map (checked on the Cincinnati page: 20 open reports, all still listed, the card asks).**

## What is built (phase 3: "Is this still a problem?")
- **On the problem card:** the question with two buttons, Yes and No, under the note.
- **At the spot:** when the device's position is within 30 m of a report (while following a route, after Show my location or
  Near me), a slim bar at the top of the map names the problem and asks the same question, with Yes, No and a close
  button on one row (on a phone it lies over the search field and steps aside while the search is in use; under the next
  step while a route is followed; what it would overlap moves down while it shows). It does not take the keyboard focus or cover the next step, its close button means "Not now", and closes by itself 80 m past the spot. The same report is asked about at
  most once a day per browser, and at most one card a minute. A report this browser sent in the last day is not asked about.
- **Yes:** the report stays, the card says "Reported 6 days ago · still there today", and it is kept 60 more days.
- **No:** the report leaves the map and the routes at once (one answer is enough), with "Removed from the map. Thank you." and
  **Undo** (30 minutes). Older reports of the same kind within 10 m close with it (the map showed only the latest of them).
  An open route is found again: before Start it simply changes; while following it says "Route updated: a reported problem
  is gone."
- **In the database:** No sets the report's `status` to `fixed` with `closed_at`; the row and its photos stay for the team
  and are deleted by the 24-month purge. Answers are in `street_report_answers` (report, browser id, answer, time): no
  position. `street_reports_open` gained `confirmed_at`; the page shows the question only when the list has that column,
  so nothing changes on the live map until the script is run.
- Files: `src/atlas/web/map/streets.js`, `src/atlas/web/map/nav.js`, `supabase/street_reports.sql`; tests in
  `tests/test_street_still_there.py`. Diagram: `docs/architecture.md` section 28.
- Try it with sample reports and no database: add `?reportsdemo=1` to the map address and open a street problem.
- **Turned on 2026-12-08:** the owner ran `supabase/street_reports.sql` in the Supabase SQL editor (safe to re-run).
- Checked before publishing: the script was run in a local Postgres (PGlite), also on top of the version that was live,
  and the whole flow was walked through against it in a browser (card, pop-up, Undo, route before and after Start).

## What is built (phase 2, local only: signs on the map and reports in routes)
- **Signs:** one per open report, a shape for each level: red disc with a bar (high severity: can't get past), amber triangle (moderate: hard to get
  past), small yellow diamond (annoying). Zoomed out they merge into a counted group that shows the worst level.
- **Problem card:** tap a sign for the type, the level, the street, "Reported N days ago", the visitor's photos (tap to open
  large) and note. No small print under it (owner's request).
- **Words (D-142):** the card, list, legend and route text use the report form's words: High severity (stored `blocked`,
  can't get past), Moderate severity (`hard`), Low severity (`annoying`).
- **Street problems** on Start lists every report of the city, worst first, for keyboards and screen readers. Since
  2026-12-08 (D-145) the button is not shown on the sheet: it appears when it gets the keyboard focus, and screen readers
  read it.
- **Routes (D-138):** a "can't get past" spot is closed: the route takes any other way, however much longer, and says what
  it went around; when there is no other way it still shows a route with **No way around** at the top. A "hard to get past"
  spot costs 1.5 times (curb ramp, sidewalk repair and sidewalk blocked reports). There is a **Use the shorter way** button. Every report the route still passes is named on its step, spoken, and listed above the steps;
  more than two reports on one step are counted instead ("10 reported problems on this stretch: 3 high severity, 5 moderate"), so a step stays one short sentence;
  tapping one opens the card over the route.
- **The latest report counts (D-138):** a report replaces an older one of the same kind within 10 m when it was seen at
  least an hour later, on the map and in routes. So a spot opens again when someone reports it there with a lower level.
  Findings minutes apart (one visit) and other kinds of problem at the spot all stay.
- **An open route follows new reports:** before Start it is found again whenever the list changes; while you follow it,
  only when a new report closes or prices a spot still ahead ("New route: a problem was just reported on your way").
- **Shown right away, no verification** (owner, 2026-12-07): a report is on the map in full the moment it is saved: kind,
  level, spot, street name, date, note and photos. (The form said so under the photos until D-155; "What we keep" still does.) The sender
  sees the sign at once; other open pages ask again every five minutes. The 18 audit reports of 30 Nov show in full too.
  Only automatic rules apply: a note is left out when it holds a web address, email or phone number, and requests for a
  personal service (accommodation, trash cart) are never listed. The team can close a report (status) or hide just its note
  and photos (`is_public` false).
- **Privacy of looking:** the page asks once per city (`street_reports_open`); only a photo is asked for by report.
- Files: `src/atlas/web/map/streets.js`, `src/atlas/web/routereports.js`, `supabase/street_reports.sql`; tests in
  `tests/test_street_map.py` and `tests/js/routereports.test.js`. Diagram: `docs/architecture.md` section 26.
- Try it with sample reports and no database: add `?reportsdemo=1` to the map address.
- **To turn it on:** run `supabase/street_reports.sql` again in the Supabase SQL editor (safe to re-run), then
  `python scripts/rerender_maps.py`, commit and push.

## What is built (phase 1)
One form, one window (revised 2026-12-01, `docs/design/where_picker_mockup.html`):
- The **Rate or report** form's place field is one dropdown, "Choose where" (required). Its first three entries are **Use my
  location**, **Choose on map** and **Enter coordinates** (D-147), then a search and the places (nearest first once the
  location is known). Picking a place is one tap; there is no sheet, no second page and no switch.
- **Use my location** fills the field with the street name ("6th St at Vine St · Street spot"). If a known place is within 30 m
  one line offers it ("Cafe Barista is 20 ft away. Rate it instead").
- **Choose on map** opens a small map inside the form: tap the street for a street spot (a draggable pin), or zoom in and tap
  a place to rate it. "Type a street or corner instead" matches the street names of the walking network.
- **Enter coordinates** (D-147) opens one short box above the same map: "Coordinates · latitude, longitude", with this
  city's own centre as the example. Type or paste a pair and tap **Find** (or press Enter; a pasted pair needs no tap): the
  pin goes there, the field shows the street name with "Street spot · from coordinates", and the pin can still be dragged.
  The box always shows where the pin is. It reads `39.5070, -84.7452`, a pair without the comma, `39.5070 N, 84.7452 W`,
  degrees with minutes and seconds, and a map link that holds a pair. A missing minus or longitude written first is put
  right when only that reading lies in the city. Coordinates outside the city's walking network (plus about 500 m) get
  "These coordinates are outside Oxford. Check the numbers." and no pin. The database keeps these spots as `typed`.
- **Report opens here (D-155, 2026-12-09):** with no place chosen the form shows the street
  form at once, titled "Report a problem". Choosing a place still gives the place form ("Rate or report").
- **Three numbered steps (D-156, 2026-12-09).** The step to answer next has a tinted number, a
  finished one a check and its answer on one line with "Change", the later ones wait (pale and off). Nothing is bold:
  questions are grey, answers dark, all regular weight.
  1. **Where is it?** two buttons, "My location" and "On the map", and one line "or pick a place · type coordinates". The
     map, the coordinates box and the place list open inside the step. Answered, it reads "Britt Alley · from your location".
  2. **What is wrong?** one dropdown with the 16 City 311 types under four headings (Ramps and sidewalks; Crossings and
     signals; Signs, parking and transit; People and services), in short plain words with a small picture each. Before
     D-155 this was four big buttons and a "Something else" box with the other 12.
  3. **How severe is it?** three small joined buttons (Low, Moderate, High; Moderate until the visitor changes it, D-139).
- **Photo or note** (optional) is one line under the steps: a small "Add photo" tile (up to 3) and the note box. There is no
  line of text under it (removed at the owner's request, D-155); "What we keep" says that a street report is public.
- **Submit** is always shown and stays off until where and what is wrong are chosen; the line under it says the next thing
  to do ("Start with where it is", "Now choose what is wrong"). Choosing a type does not send.

```mermaid
flowchart TD
    R[Report] --> S1{1 Where is it?}
    S1 -->|My location| SP[Street spot]
    S1 -->|On the map| SP
    S1 -->|type coordinates| SP
    S1 -->|pick a place| PF[Place form<br/>stars and place problems]
    SP --> S2[2 What is wrong?<br/>one of the 16 City 311 types]
    S2 --> S3[3 How severe is it?<br/>Low, Moderate or High]
    S3 --> X[Photo or note<br/>optional]
    X --> SUB[Submit]
    S2 -. Moderate is already chosen .-> SUB
    SUB --> M[Shown on the map<br/>and used by routes]
    classDef built fill:#d9f2e3,stroke:#2e7d4f,color:#10212B
    class R,S1,SP,PF,S2,S3,X,SUB,M built
```

- After Submit a small popup says "Report sent" with the code and a Done button.
- The map had a **Street problem** shortcut under the search that opened the form and looked for your location straight
  away. Removed 2026-12-08 at the owner's request (D-145): **Report** opens the same form, and "Use my location" is the
  first choice in its dropdown.
- A place keeps today's form (stars and place problems, its own Send button and rules).
- Files: `src/atlas/web/report/report.js` (the form), `street.js` (helpers: street name, typed corner, typed coordinates, photos, sending),
  `street.css`; `supabase/street_reports.sql` (**run on the live project 2026-12-01**); tests in `tests/test_street_report.py`.
- Try it without sending anything: add `?streetdemo=1` to the map address.
- **Database:** a separate table `street_reports` (not columns on `problem_reports`), the pin snapped to a walking-network
  *node* (`node_id` plus `graph_id`), photos in `street_report_photos` (up to 3, JPEG up to 250 KB). `add_street_details` and
  `delete_street_report` exist in the database but the form does not use them yet (details are sent with Submit).
- **Not built:** the trust score is dropped as a gate (every open report counts, D-137); ("Still broken / Fixed" confirmations: built 2026-12-08, see phase 3 above);
  "my street reports" with Delete, and the same dropdown on the chat page's form for cities without street reports.

## The problem
Today a report attaches to a place (`link_id`) or to the whole map. A broken curb ramp, a blocked sidewalk or a dead
pushbutton belongs to a **spot on a street**, not to a place. The report form also strips GPS from photos (correct for
privacy), so a photo cannot carry the location.

## Report types: the City of Cincinnati 311 categories
The types are the 16 categories the city's own 311 app offers (screenshots of the app at "812 Race St", 2026-12-01).
Using the city's names means a report can later be matched to, or sent as, a 311 request without translation.

| Group | 311 category (as written in the app) | Routing effect |
|---|---|---|
| Ramps and sidewalks | Curb Ramps, New/Repair | edge cost up, "ramp broken" step text |
| | Sidewalk Repair | edge cost up |
| | Sidewalk Obstructions | edge cost up (blocked) |
| | Handrails, repair | caution only |
| | Wall, Public | caution only |
| | Water ponding | caution only |
| Crossings and signals | Audible signal repair | crossing flagged "no audible signal" |
| | Signal Timing Request | caution only |
| | Traffic Signal, New or Change | caution only |
| Signs and parking | Sign, accessible parking | none (place and parking data) |
| | Street sign, New/Change | none |
| Transit | Streetcar, accessibility issue | none (transit data) |
| People and services | Accessibility Complaint | none, goes to the team |
| | Reasonable Accommodation Request | none, goes to the team |
| | Trash cart - Exemption | none, goes to the team |
| | Trash cart - Pickup Service | none, goes to the team |

"Routing effect" follows D-121: a report nudges a cost and adds a sentence; it never bans a street.

## Where the street label comes from
No outside service is used. The label is built in the browser from our own walking-network file, which already holds
street names on its edges:
1. **Pin on or near a crossing:** the names of the two streets that meet there: "6th St at Vine St".
2. **Pin mid-block:** the street it snapped to, with the nearest cross street: "Vine St, near 6th St".
3. **Nothing within 30 m (park path, parking lot):** the nearest named street or place, or "Unnamed path near ...".
4. **Typed intersection:** matched against the same street names; if it matches, the pin is placed there (location
   source `typed`, flagged approximate).
5. **Typed coordinates (D-147):** the pin is placed at the pair and the label is built as for a tapped pin (location
   source `typed`).
The person sees the label and can correct it by moving the pin; the label is then rebuilt. It is a label for people.
Only the coordinates and `edge_id` are used by routing.

## The report is one page and one tap (revised 2026-12-01)
Nobody has time for a four-step form, so there is one page. The spot is already filled in, one tap on a problem type
sends the report, and everything else is optional and can be added before or after.

```mermaid
flowchart TD
    A[Open Report a problem] --> B[Spot filled in from the phone<br/>street label shown, pin can be moved]
    B --> C{Location allowed?}
    C -->|no| D[Tap the map or type a street or corner]
    D --> E
    C -->|yes| E[One page: 4 big buttons + Something else dropdown<br/>+ optional photos]
    E --> F[Tap a problem type]
    F --> G[Sending with 5 second Undo]
    G -->|Undo| E
    G -->|time passes| H[Saved with code<br/>severity defaults to hard]
    H --> I{Want to add more?}
    I -->|Done| J[Back to the map]
    I -->|Add photos, severity or note| K[Add details screen<br/>attached to the same report]
    K --> J
```
Photos taken before the tap go with the report. Severity defaults to "hard to get past" so a one-tap report still counts
toward routes. The street name is a label for people to confirm; the key is the coordinate plus the snapped graph id.
The earlier four-step design is not used. Screens: `docs/design/street_reports_mockup.html`.

**Quick buttons (4):** Curb ramp (Curb Ramps, New/Repair), Sidewalk (Sidewalk Repair), Blocked (Sidewalk Obstructions),
Crossing signal (Audible signal repair). **Dropdown "Something else" (12):** the other 311 categories by their city names.

**Database consequence:** because details come after the tap, the database needs one more function,
`add_report_details(report_id, device_id, severity, note, photos)`, that only the device that made the report can call,
and only within 24 hours. The report itself is complete and counted without it.

## Fields saved in the database (table `problem_reports`)
**Already there** (unchanged):

| Field | Type | What it holds |
|---|---|---|
| `id` | uuid | made by the browser, so a retry cannot store twice |
| `created_at` | timestamptz | when it was sent |
| `link_id` | text, optional | the place id, when the report is about a place |
| `place_name` | text, optional | name of that place |
| `region` | text | city, for example `cincinnati` |
| `description` | text, 5 to 1000 characters | what the person wrote (the category name when empty) |
| `contact` | text, optional | only for follow-up, shown to the team only |
| `photo` | bytea, optional | the first photo of old reports; new reports use `problem_report_photos` |
| `device_id` | uuid | random id in the browser, for the daily limit |
| `page_url` | text | page address without the part after `#` |
| `user_agent` | text | device type |
| `status` | text | team side: new, in_review, needs_info, fixed, wont_fix, duplicate |
| `team_notes` | text | team side |
| `updated_at` | timestamptz | team side |

**Changed:** `category` now holds one of the 16 311 names (a short code each, for example `curb_ramps`,
`sidewalk_repair`, `sidewalk_obstructions`, `audible_signal`), replacing the five old kinds. Old rows keep their old codes.

**New:**

| Field | Type | What it holds |
|---|---|---|
| `lat`, `lon` | double precision | the pin, rounded to 6 decimals (about 10 cm) |
| `edge_id` | text, optional | the walking-network edge or crossing the pin snapped to |
| `street_label` | text, optional | "6th St at Vine St", as confirmed by the person |
| `location_source` | text | `gps`, `tapped`, `typed` or `photo` |
| `accuracy_m` | integer, optional | GPS accuracy in meters, when the phone gives it |
| `severity` | text | `blocked`, `hard` or `annoying`; the form shows them as High, Moderate and Low (D-139) |
| `observed_at` | timestamptz | when the person saw it (defaults to now) |
| `photo_count` | smallint | 0 to 3, how many photos came with it |
| `trust` | real | score from the rules, set by the database, never by the browser |
| `expires_at` | timestamptz | when the hazard stops counting unless confirmed |

**New table `report_confirmations`:** `report_id`, `device_id`, `answer` (`still_broken` or `fixed`), `created_at`,
one answer per device per report.

**New table `problem_report_photos`:** `report_id`, `position` (1 to 3), `photo` (JPEG, at most 400 KB each), one row per photo, at most 3 per report.

**Photos:** up to 3 per report (for example a close-up and a wider view). The browser shrinks each, re-encodes it as JPEG (which removes camera data and GPS) and sends them with the
report in one call. The pin, not the photo, carries the location. Photos are reachable only by the team, as today.

## What is stored (diagram)
```mermaid
erDiagram
    PROBLEM_REPORT {
        uuid id
        text category "one of the 16 311 names"
        text severity "blocked, hard, annoying"
        float lat
        float lon
        text edge_id "snapped graph edge or node, may be null"
        text street_label "6th St at Vine St"
        text location_source "gps, tapped, typed, photo"
        timestamptz observed_at
        text link_id "optional, when the report is about a place"
        text description
        int photo_count "0 to 3"
    }
    PROBLEM_REPORT_PHOTO {
        uuid report_id
        int position "1 to 3"
        bytea photo "JPEG, location removed before upload"
    }
    PROBLEM_REPORT ||--o{ PROBLEM_REPORT_PHOTO : "has up to 3"
    CONFIRMATION {
        uuid report_id
        uuid device_id
        text answer "still broken or fixed"
    }
    PROBLEM_REPORT ||--o{ CONFIRMATION : "others confirm"
```

## From report to route (no human review)
```mermaid
flowchart LR
    R[New report] --> T[Trust score]
    T -->|pin within a few meters of a ramp or crossing| T
    T -->|city 311 or OSM shows the same thing| T
    T -->|second report or Still broken tap| T
    T --> Q{Score high enough?}
    Q -->|no| W[Stored only, not on routes]
    Q -->|yes| H[Hazard overlay file<br/>expires in 30 to 90 days]
    H --> RT[Route cost x1.5 to x3<br/>and a step sentence]
    H --> M[Pin on the map]
    X[Fixed taps or expiry] --> H
```
Trust is computed by rules and numbers only, as decided in "No manual data checking".

What was built instead (D-137): the last two boxes with nothing in front of them. The owner decided on 2026-12-07 that
reports show right away with no verification, so the diagram above is the earlier plan, kept for the record. Every open
report is a sign on the map and is used by routes straight from the database list, in the browser, until it expires (60
days) or the team closes it; there is no score and no overlay file.

## Build order
1. Pin drop, Use my location and snap to intersection; new columns and the extended `submit_problem_report`.
2. The 311 category chips and severity, in the report form.
3. Confirmations (Still broken / Fixed) and the trust score.
4. Feed trusted reports into the hazard overlay (D-121).

## Open points
- Cincinnati only at first; `RATING_REGIONS` and the SQL region check are separate from this.
- Photos (up to 3) are uploaded with the report (see the field list). Its location is read in the browser only to pre-fill the pin, then removed before upload.
- We do not offer to send reports to City 311. The 311 names are used only as our category list.
- The two `Trash cart` categories are not street problems; keep them only if the team wants every 311 type.
