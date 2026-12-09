# Decision log

Every significant choice, with the reasoning, the alternatives we considered and what it costs us. Newest first. Add an entry whenever we decide something non-obvious (a tool, a format, a source, a policy).

**How to read the "Basis" line.** *Recorded* means the reason is written somewhere in the repo (linked). *Inferred* means the decision is real but its reasoning was never written down; I reconstructed the likely reasons from the code and design, and they need a quick confirm or correction from you.

**Template**

```
### D-NN: Title (date, status)
Decision: what we chose.
Why: the reasons.
Alternatives: what else we considered and why not.
Costs / revisit if: what this makes harder, and what would make us reconsider.
Basis: recorded (where) | inferred (confirm)
```

Status is one of: accepted, proposed (not yet approved), superseded.

---

### D-150: The map shows a Dashboard link only in a browser that holds a team key (2026-12-09, accepted; published the same day)
**Decision:** every map page carries a hidden link to `dashboard.html`. A two-line script shows it when the browser's storage holds a team key (`atlas-team`): "Dashboard" in the top bar on a computer, a list icon in the phone bar. Nothing is asked from the database for it.
**Why:** the team should get from the map to its dashboard without remembering an address, and visitors should not see a button that leads to a locked page. The key is already in the browser of every team device, so looking for it costs nothing and needs no request.
**Alternatives:** a link for everybody (visitors land on "This page is for the team"); asking the database whether the key is still switched on before showing the link (one more request on every map load, for a link that gives nothing away); no link (the owner asked for one).
**Costs / revisit if:** a device whose key was switched off still shows the link until its storage is cleared; the dashboard then says the link is switched off. The page source shows that a dashboard exists; the page was never secret, the key is what protects it.
**Basis:** recorded (owner, 2026-12-09: "on a map site can we show button dahsbaord? for these who have access tho"). Where the link sits and checking the browser's storage instead of the database are inferred.

---

### D-149: The team reads reports and feedback in one web page, opened with a key per device (2026-12-08, accepted; published the same day)
**Decision:** one page, `data/map/dashboard.html`, for every city. **Map reports** shows the problems visitors reported on places and streets as a table or on a map; **App feedback** is a board with To do, Working on it and Fixed. Details open in a window over the page, with the main action on top, a title and a list of fields. "Mark as resolved" hides a report from the public map and the routes, "Reopen" puts it back, and nothing is deleted. CSV and Excel (with photos) are made in the browser. A device gets in with a link that carries a long random key (`#team=`); the page keeps the key in the browser and removes it from the address, the database stores only its SHA-256, and every function checks it first. Cities are written with their state ("Cincinnati, OH").
**Why:** the site is static and the budget is $0, so there is no server to log in to. The earlier way to read reports (`scripts/export_reports.py`) needs the service key and a command line, which keeps teammates out. A key per device needs no accounts and no email set-up, and one device can be switched off without touching the others. The look follows what the owner asked for while trying it: no bold data, slim filters in one row, a small tick instead of a wide button, the details "like Asana", as a pop-up window.
**Alternatives:** Supabase Auth with a login per person (real identities and an audit trail, but accounts, email delivery and a login screen to build and keep working); only the local export (no shared view, the service key on every laptop); a hosted board such as Trello or Asana (the reports and photos leave the project, paid tiers, no link back to the map).
**Costs / revisit if:** whoever holds a link can read every report and photo and can resolve or reopen; a link can be forwarded. The database knows the device and when it was last seen, not the person. Move to logins when people outside the team need access or when it matters who changed what. "Resolved" also covers a mistaken report, which is a loose use of the word.
**Basis:** recorded (owner, 2026-12-08: "keep it smooth and simple", "resolved issue? delete issue?", "can we show details exaclty like asana shows?", "let's keep C", "next to city, pls write state too, like Cincinati, OH"). That "open like a pop up window now like on the right side" meant a window in the middle and not a pane on the right is inferred. The choice of a key per device over logins is recorded in `supabase/team_dashboard.sql`; the alternatives are inferred.

---

### D-148: Feedback about the app comes from partner testers through a button only they see (2026-12-08, accepted; published the same day)
**Decision:** the map pages show a Feedback button to a browser that once opened a partner link (`?partner=<code>`) whose code is switched on in the database. The form takes a problem or an idea, 5 to 500 characters and one optional photo. It is stored in `app_feedback` through one checked function; the tester sees the team's status and a one-line reply on the same device and can delete what they sent. No name, account, position or IP address is stored, and feedback never appears on the map.
**Why:** testers at partner organizations need a way to say what is not working in the app itself. That is different from a problem at a place or on a street, which has its own forms and is shown to everybody. A link code keeps the button away from the public, so the board holds feedback from people who were asked for it.
**Alternatives:** a button for everybody (spam, and visitors would confuse it with reporting a place); GitHub issues (needs an account, public by default); an email address or an outside form (the tester leaves the app and gets no status back).
**Costs / revisit if:** a code is shared by one organization, so it does not say which person wrote; anyone who gets the link can send. Sending is limited per device. Codes are added by hand in SQL and must stay out of this public repository.
**Basis:** recorded (built at the owner's request on 2026-12-08; the design is in the header of `supabase/app_feedback.sql`). The alternatives are inferred.

---

### D-147: Coordinates can be typed in the report form: a third choice in "Where is it?" (2026-12-08, accepted; published the same day)
**Decision:** the "Where is it?" dropdown of the Rate or report form has a third entry, **Enter coordinates**, next to "Use my location" and "Choose on map". It opens one short box above the map in the form: a small grey label ("Coordinates · latitude, longitude"), one field with this city's centre as the example, and **Find**. The pin goes to the pair, the street name is looked up as for a tapped pin, and the pin can still be moved. One field reads a decimal pair with or without a comma, N/S/E/W letters, degrees with minutes and seconds, and a map link that holds a pair; a pasted pair is used at once. A missing minus or longitude written first is corrected only when that reading, and not the text as written, lies in the city. A pair outside the city's walking network (its extent plus about 500 m; 60 km from the centre if the network cannot be read) gets a message and no pin. The database stores the spot with `location_source = 'typed'`.
**Why:** the owner asked for a way to "insert coordinates when adding a report" and, shown three drawings, kept the recommended one, asking for grey text, and a smooth, compact and intuitive box. In the dropdown it sits where people already choose how to say where; one field takes what map apps copy; a soft one-row card keeps the form short.
**Alternatives:** (B) the "Type a street or corner" box also reading coordinates: no new control, but two taps deep and easy to miss. (C) the pin's coordinates always shown under the map with an Edit link and two fields: a line of numbers on every street report, and two fields cannot take a pasted pair. A new `coords` value for `location_source`: needs the SQL script run again on the live project for a difference only the dashboard would show.
**Costs / revisit if:** the dashboard cannot tell typed coordinates from a typed corner; add a value to the check in `supabase/street_reports.sql` if that matters. The correction of a missing minus assumes a city where only one reading fits, true for every US city. The typed numbers themselves stay in the normal text colour, not grey: grey input text reads as a disabled field and is hard for low vision.
**Basis:** recorded (owner, 2026-12-08: "Add option to insert coordinates when adding a report", then "keep you reocmendation... make sure texts are written in grey color and it is smooth and compact aalso user intuitve"; drawing of the three options shown the same day). Keeping `typed` in the database and the typed numbers in the normal colour are my choices, stated to the owner, who answered "looks good, push it".

---

### D-146: Places with nothing known about access are small soft grey rings on the map (2026-12-08, accepted; published the same day)
**Decision:** on the layer of all places in a city (D-128), from zoom 15 a place with no accessibility facts is a white disc of 5.5 px with a thin grey edge (`#7B8891`, 1.5 px) and a grey centre, without a badge. A place with something known keeps the look of a rated pin: 8 px, dark edge and its coloured badge. Below zoom 15 the dots use the same grey. Name labels are a little lighter (`#33424C`, weight 500).
**Why:** the owner asked for places that are "more grey, smoother and more user friendly". Every place had the dark ring of a rated pin plus a grey badge, so a downtown block was a wall of black rings and the few places with facts did not stand out.
**Alternatives:** hiding unknown places until a higher zoom (they are the way to open any place and rate it); transparency (dots stacked on one building turn dark again and the result depends on the basemap under them).
**Costs / revisit if:** the grey is 3.6:1 on the white disc, above the 3:1 needed to see a shape, but lighter than before for low vision; the list and the search do not depend on it. Not checked on the dark theme beyond the tests.
**Basis:** recorded (owner, 2026-12-08: "when we show places,,,, we can make them more grey, smoothwer and more user firneldy?"). That this meant the dots on the map and not the list of places is inferred.

---

### D-145: Compact phone screen: a short Start sheet with only the place types, and nothing under the search (2026-12-08, accepted; published the same day)
**Decision:** on a phone the Start sheet holds one line ("Search, or pick a type." with Browse A to Z) and the six place types, each on one line with the icon beside the word (44 px high instead of 64). It is about a fifth of the screen instead of two fifths. The **Saved places** row is gone from the sheet (the Saved tab in the bottom bar opens the same list; on a wide screen the button beside Near me does). The **Street problems** row is not shown on any screen size; the button is still in the page, appears when it gets the keyboard focus and is read by screen readers, and opens the same list. The "Map is empty. Search or pick a type." message over the map is removed. Under the search nothing is left on a phone: the **Street problem** shortcut and the phone's **Ask** button are removed, because the bar at the bottom has Ask and Report (on a wide screen the top bar has Ask and Report a problem). Report opens the same form; "Use my location" is the first choice in its dropdown. The **Near me** button is removed on every screen size: **Places near me** is now the first suggestion of the search, shown when the empty field gets the focus and when the words typed fit it ("near", "nearby"); choosing it does what the button did. The Legend and zoom buttons moved up into the freed space.
**Why:** the owner asked for a more compact phone screen where the bottom sheet does not take most of the screen, smaller type buttons, and these rows and the message gone. The message was also wrong on Cincinnati, where the map shows every place as a dot.
**Alternatives:** the two rows as one row of two buttons, then as two small chips (both built and shown; the owner asked to remove them); deleting the Street problems button from the page (then the list of street problems could only be reached from the signs on the map, which breaks the rule "list first, nothing on the map only": a blind visitor would have no list); a link to the list inside the Legend (one more tap, and nobody looks for a list there).
**Costs / revisit if:** Near me is not visible until the search is tapped: if people stop finding it, put a visible entry back (beside Browse A to Z was the drawn alternative). Reporting a street problem at the spot you stand on is now two taps more (Report, the dropdown, Use my location) than the shortcut was, which opened the form and looked for the position at once. A sighted visitor on a touch screen has no visible way to the list of street problems: they tap the signs on the map. If people ask for the list, put a visible entry back (Legend or Browse A to Z are the candidates). A button that only shows on focus moves the sheet by one row when it appears.
**Basis:** recorded (owner, 2026-12-08: "for mobile view i want the whole screen to be more compact and this widget on lower place should not take most of the screen,,, we can aboslutly make these filtering buttons smaller like restrooms and stuff"; "also rmeove that alert maps is empty"; "remove street problem button totally"; "keep the report problem button tho"; "remove saved places button abve choose or picka a type, also remove street problems button next to it"; "on the top, below search ---- please remove stret problem and ask buttons we dont need them there.....we are already showing them below in the menu"; after three drawn options for Near me: "lets remove near me button,,,, shen sesrching places maybe we can allow to choose near me there?"). Keeping the hidden button for keyboards and screen readers is inferred, not asked: confirm or correct.

---

### D-144: The map asks "Is this still a problem?" about a street report; one No takes it off the map and out of the routes (2026-12-08, accepted; published the same day; database script run on the live project the same day by the owner)
**Decision:** every street report can be answered Yes or No by any visitor. The question is on the problem card, and a slim bar at the top of the map (the sign, the name of the problem, the question, Yes, No and a close button on one row; on a phone it lies over the search field, and steps aside under it while the search is in use; under the next step while a route is followed) asks it when the device's position is within 30 m of a report (while following a route, or after Show my location or Near me; position accuracy 50 m or better). **Yes** keeps the report, shows "still there today" beside "Reported 6 days ago" and keeps it 60 more days. **No** closes it at once: the sign leaves the map, routes stop going around it, and an open route is found again ("Route updated: a reported problem is gone"). The visitor gets "Removed from the map. Thank you." with **Undo** (30 minutes). Older reports of the same kind within 10 m close with it, because the map shows only the latest one of them (D-138) and the older one would otherwise take its place. The answer is sent to `answer_street_report` with the report's code and the browser's random id, and nothing else: no position. One answer per browser per report; 40 answers a day per browser.
**Why:** the owner asked for it, as Google Maps does: ask people whether the barrier is still there, and when it is not, remove it and give routes the new state. Until now a report stayed for 60 days whether or not the scaffolding was taken down the next morning, and routes kept going around it. One No is enough because the owner wants reports to act at once with no checking step (D-137) and the project has few visitors: waiting for a second or third person would in practice mean a cleared spot stays closed for the full 60 days. The question is also on the card, not only in the pop-up, so nothing depends on sharing a position (rule: list first, nothing on the map only).
**Alternatives:** closing only after two or three different browsers say No (what large maps do; safer against a wrong or malicious tap, but too slow with few visitors; it is one number, `v_need`, in the function); deleting the row (what "remove it from the db" says literally: it would make Undo impossible, a wrong tap would destroy the visitor's photos, and the record of how long a barrier lasted is research data; the row is hidden from everyone but the team and deleted by the 24-month purge like every report); a window that takes over the screen (it would cover the next step for someone moving in a wheelchair and take the keyboard focus; the bar over the map does neither and closes by itself 80 m past the spot); a larger card just above the bottom sheet, with the street and the date of the report (built first; the owner found it took too much space and asked for a smaller one higher on the screen, as Google Maps does: the street and date are still on the problem card); sending the position with the answer to prove the visitor is there (the database would learn where people are, and a browser can send any position anyway); asking only the person who sent the report (they may never pass again).
**Costs / revisit if:** one wrong or malicious No sends a wheelchair user into a blocked sidewalk until someone reports it again. What limits this: Undo, 40 answers a day per browser, the hidden row (the team can set `status` back), and a new report shows at once. If reports are cleared wrongly, raise `v_need` to 2. A browser id is not a person: clearing storage gives a new one. Yes extends the 60 days, so a report that keeps being confirmed never expires. The pop-up is asked once a day per report per browser and at most one a minute; "Not now" and walking past both count as asked. The reports dashboard does not show the answers yet (the team's view `street_reports_review` has the dates and counts). Not tried on a real phone outdoors: 30 m may be too wide downtown, where reports sit 7 to 10 m apart (the nearest one is asked about).
**Basis:** recorded for the feature (owner, 2026-12-08: "Widget that will ask people if there is still this barred, pop un window — yes or no option .... you know like google maps have it... so if there is not this barrier anymore we remove it from the map and db ofc and we give udpated routign info to users"). One No being enough, hiding instead of deleting the row, the question on the card as well, 30 m, once a day, Undo, the wording and extending the 60 days on Yes were not asked one by one: inferred, confirm or correct. The slim bar at the top is recorded (owner, 2026-12-08: "the pop up takes up so much space,let's make it smaller and show it on more upper side of the screen, like google map does"; then "it can cover the search bar you know, like google mpas does it"). Stepping aside while the search has the focus is inferred.

### D-143: On a phone, an open route fills the screen with the map: next step on top, one slim card below (2026-12-07, accepted; published the same day)
**Decision:** in the map app (`map_app.py`, `web/map/nav.js`), while a route is open on a screen narrower than 900 px, the app bar, the search box, the Near me / Street problem / Ask buttons, the Legend button and the tab bar are hidden, so the map has the whole screen. Before Start the sheet is one slim card: time, distance, number of steps, the destination, the nearest bus stop with whether it can be boarded by wheelchair, any street problem on the route, and Start and Steps. While following, the next step is a banner over the top of the map (step number, distance, what to do, then the step after it) and the sheet is one bar: Stop, time and distance left, Steps. Steps, or the handle, opens the rest: Previous and Next, voice, all steps, the privacy note, and before Start the "Start from: Where I am / Bus stop" choice of D-141. Two round buttons join the zoom buttons: voice on or off, and Follow me (shown only when the map has stopped following). Back (a round button on the map) or leaving the route brings everything back. Wider screens are unchanged, and so is every other view.
**Bus stop:** the card shows the stop the page already knows for the place (`getting_there.bus_stop`) with one of three badges from the bus operator's own field (GTFS `wheelchair_boarding`): "Wheelchair boarding" (1), "No wheelchair boarding" (2), "Boarding not known" (0 or empty). No data was changed for this.
**Why:** the owner asked for it: the map is the highlight and the most important part of a route, and on a phone it had about a third of the screen (measured on the Cincinnati page at 390 x 844: the search box, three buttons, Legend, zoom, the tab bar and a sheet with ten buttons all stayed). The owner asked for the Google Maps arrangement, saw a drawing of today next to two options, and approved it. "Not known" is kept apart from "No" because 0 means the operator said nothing (rule 5: confirmed, reported, unknown).
**Alternatives:** everything in one bottom card with nothing on top (option B in the drawing: more map at the top, but a taller card and the step is read at the bottom); hiding the zoom buttons as Google Maps does (pinch only; kept, because some visitors cannot pinch, and every control stays 44 px); a round red X for Stop (a labelled Stop button is clearer and keeps the tested contrast); bus stop pins on the map in the three states (drawn in the mock-up, not built: the page has positions only for the stops marked for wheelchair boarding, D-141, and the nearest stop of a place comes with its name and distance only); the same card on wide screens (not asked; the panel there does not cover the map).
**Costs / revisit if:** the phone and the wide layouts of the route panel are now two branches in `navRender`, so a change to the route panel has to be made in both. On a phone the step list, voice settings, the bus stop start (D-141) and the "Suggested from map data, not checked on site" line are one tap away, behind Steps, instead of on screen. "No compass" and "Map is not following you" are also behind Steps; the round Follow me button is the visible sign. The banner's height changes with the length of the step text, and the zoom buttons move down with it. Not tried on a real phone yet: check the notch and the home bar (safe-area insets are used) and the banner on an iPhone, where "Show my direction" sits under it until tapped.
**Basis:** recorded (owner, 2026-12-07: "when routign starts on mobile we want to vanish most of the stuff and show the map, becaus this is a highlight and th emost important one., we can showit like google maps does it, show me the visualizaiton first please before implementing"; "so we need to show if or not bus sotp is accessible"; after the drawing `docs/design/nav_fullmap_mockup.html`: "i like it, implement it, do not chnage other features tho. and then push"). The owner did not name an option: option A (the one the drawing recommended), keeping the zoom buttons, the three bus stop wordings, a labelled Stop, and leaving the bus stop pins out are inferred. Confirm or correct.
### D-142: The map and routes say Low, Moderate, High severity, and the card says "Reported N days ago" (2026-12-07, accepted; published the same day)
**Decision:** street problems use the report form's own three words everywhere a visitor reads or hears them: the card and list badge ("High severity"), the legend (a new "Street problems" part with the three signs), the route box ("Goes around sidewalk blocked on Elm Street, high severity"), the step text and voice ("reported: sidewalk blocked, high severity"). High is the stored `blocked` (it still closes the spot, D-138), Moderate is `hard`, Low is `annoying`; nothing in the database or the routing rules changes. The card's time line reads "Reported 6 days ago" instead of "Seen 6 days ago".
**Why:** the owner: "instead of annoying and stuff use the sevearity labels that we implmented and show that on map", and "instead of 'Seen 6 days ago' lets write reported 6 days ago". One vocabulary on the form and on the map; D-139 had left the map on the older words.
**Alternatives:** keeping "Can't get past / Hard to get past / Annoying" on the map (two vocabularies for one field); the bare word "High" on the badge (unclear without the question beside it, so "severity" is added); writing the level on every sign on the map (clutter: the shape and the legend carry it).
**Costs / revisit if:** "high severity" no longer says by itself that a wheelchair cannot pass, though that is still what makes the route go around it; if testers miss that, add "can't get past" as a second line on the card. The time shown is still when the problem was seen (`observed_at`), which for a report sent later differs from when it was sent.
**Basis:** recorded (owner on 2026-12-07, both quoted above). Adding the word "severity", the legend part and using the words in route text and voice too: inferred, confirm or correct.

### D-141: A route can start at the nearest bus stop that the bus operator marks for wheelchair boarding (2026-12-07, accepted; published the same day)
**Decision:** each city's map data carries the stops its GTFS feed marks `wheelchair_boarding = 1` (`boardable_stops` in `export_map.py`; Cincinnati Metro: 47 of 2,320 stops, feed of 2026-10-04). When a place has such a stop within half a mile (800 m, straight line), the route panel offers "Start from: Where I am / Bus stop", runs the same step-free search from the stop (visitors' reports included), marks the stop on the map and says "From the Vine St & Central Pkwy bus stop". Place details name the stop. When no route is found from where the visitor is, the panel offers the stop instead. It is the last leg only: the page does not say which bus to take or when.
**Why:** the owner wants to show a route that uses an accessible bus stop in Cincinnati at the demo. The stops were already collected (`gtfs_metro`), and until now the page only named the nearest stop of any kind. Offering only stops the operator itself marks keeps the claim to what a source says.
**Alternatives:** the nearest stop whatever its code (201 of 204 nearest stops are coded 2, which in GTFS means boarding is not possible); treating code 2 as "unknown" and offering those stops with a caution (Metro codes 96% of stops 2, which may be a default, but nobody has confirmed that: the question to SORTA in `research_questions.md` is still open); planning the bus trip too (needs routes and timetables, which the connector does not keep, and a trip planner); choosing the stop by walking distance instead of straight line (better, a route search per stop; not needed for the demo).
**Costs / revisit if:** only 100 of 473 Cincinnati places have a marked stop within half a mile, so most places get no choice; if SORTA says code 2 is a default, far more stops qualify and this rule should widen. A stop marked 1 says a wheelchair can board there, not that the sidewalk to it is good. The straight-line nearest stop can be across a barrier. Pages show the stops only after their data is rebuilt (`make map`); the local preview adds them at build time. Oxford's feed has no boarding column, so Oxford gets no choice.
**Basis:** recorded for the goal (owner on 2026-12-07: "for the demo I want to show them routing exmaple to get somwhere using accessibel bus stop in cicnicnati, show it ot me locally tho"). The marked-stops-only rule, half a mile, the two-button choice and the wording were not asked one by one: inferred, confirm or correct.

### D-140: The Cincinnati walking network is published, so routes work on the live Cincinnati page (2026-12-07, accepted; published the same day)
**Decision:** `data/map/routing/cincinnati.graph.json` (13.7 MB, about 4.3 MB as the browser downloads it) and its 311 overlay `cincinnati.hazards.json` are committed with `git add -f`, as Oxford's network already is. The folder stays git-ignored; these named files are the exception. The file is fetched only when someone asks for a route.
**Why:** Cincinnati has been in `ROUTING_REGIONS` since 2026-11-29, so the live page offered "Route here" and then answered "No step-free route found" because the file was never published (GitHub Pages serves only committed files). All 20 open street reports are in Cincinnati, so without the network no visitor was ever routed around a "can't get past" spot (D-138). Checked with the live reports: the Elm Street test route goes around three blocked spots, 520 ft longer.
**Alternatives:** leaving Cincinnati on the Google Maps link (routes then ignore every report); taking Cincinnati out of `ROUTING_REGIONS` so the page stops offering a route it cannot find (honest, but drops the feature the reports were built for); hosting the file elsewhere (another service to keep, and the page would tell a second host where visitors are).
**Costs / revisit if:** the repository grows by about 14 MB each time the network is rebuilt and committed; a phone downloads about 4 MB on the first route. The Cincinnati network has not been walked: routes are suggestions from map data (the page says so). The 311 overlay built on 2026-12-01 is valid until 2026-12-07; after that the page drops it until `scripts/refresh.sh` rebuilds it, and the visitors' reports keep working without it. Phone browsers other than Chrome were not tried with a file this size.
**Basis:** inferred from the owner's go-ahead on 2026-12-07 ("contiue working and push chnages") after being told routes do not work in Cincinnati without this file and asked for a yes; the words do not name the file. Confirm or correct.

### D-139: Every report asks "How severe is it?": Low, Moderate or High; "I use" gains None (2026-12-07, accepted; published 2026-12-07; database scripts run on the live project 2026-12-07)
**Decision:** the report form shows one severity question with three choices, Low, Moderate and High. For a street spot it sits on the form itself under "What is wrong?" (it was behind "Add details" as Annoying, Hard to get past, Can't get past); the choices are the three words alone, with no icon and no second line, Moderate is chosen until the visitor changes it, and the stored codes stay `annoying`, `hard` and `blocked` (Low, Moderate, High in that order). For a problem at a place the question appears under the problem chips once a problem is chosen; it is optional, nothing is chosen for the visitor, and the answer is stored in a new `problem_reports.severity` column as `low`, `moderate` or `high` (empty when not answered). The team's review view, the dashboard and the Excel files show both kinds as Low, Moderate, High. The "I use" choices of a rating gain **None** (stored as `none`) for visitors who use no aid.
**Why:** the owner asked for a severity option with exactly these three choices, and for a None choice because people who are not wheelchair users report too. Keeping the street codes means the 18 stored reports, the map signs and the routes need no change and no data has to be rewritten in the live database. The first build showed the old meaning under each word on a street spot (Annoying, Hard to get past, Can't get past); the owner saw it and asked for the label only, so both forms now show the same three plain buttons.
**Alternatives:** renaming the street codes to low, moderate, high (one vocabulary in the database, but the live table, the routes, the map and every page a visitor still has open would have to change at the same moment); a second line under each word on a street spot saying what it means there (built first, removed at the owner's request: "keep it very minimal, just label"); a default answer for a place problem (it would put an answer nobody gave into the research data); asking severity as a required field (one more thing between a visitor and Send); showing a place report's severity on the public place card (not asked; the card was designed with the owner in D-136).
**Costs / revisit if:** two sets of codes for one question (street: annoying, hard, blocked; place: low, moderate, high), joined only by the labels in `street.js` and `reports_dashboard.py`. The form no longer says what High means, but routes still treat a High street report as "can't get past" and go around it (D-138), so a passable problem marked High sends routes around a street that can be used; if that shows up in the reports, High needs a hint or routes need a different rule. The map and route texts still say "can't get past" and "hard to get past", not High and Moderate. `supabase/ratings.sql` and `supabase/problem_reports.sql` were run on the live project on 2026-12-07 (a dry run first, then for real; the pages live at that moment, which send no severity, were checked to still save). The form keeps its one retry for a database without the new answers; it does nothing now. Running `problem_reports.sql` also put the D-136 parts of that script (`is_public`, `publish_report`, `place_reports`, `place_report_photo`) on the live project.
**Basis:** recorded (owner, 2026-12-07: "when user is reporting issue i want to have severrity option, these shoudl be options user to choose from: low moderate and high"; "for optional I use - in reporting add option None (non wheelchair user might report too)"; after seeing the form: "keep it very minimal, just label tho"). Which street code each word maps to, Moderate as the street default, no default and optional for a place, the wording "How severe is it?", keeping the street codes, and not showing severity on the place card were not asked one by one: inferred, confirm or correct.

### D-138: A "can't get past" report closes its spot for routes, and the latest report about a spot is the one that counts (2026-12-07, accepted; published 2026-12-07; replaces the 3-times price in D-137)
**Decision:** a street report marked "can't get past" closes that piece of sidewalk for routes, whatever its kind: the route takes any other way, however much longer, and says what it went around. When no other way exists a route is still shown, with "No way around. This route passes ..." at the top and the report named on its step. "Hard to get past" still costs 1.5 times (curb ramp, sidewalk repair and sidewalk blocked reports); "annoying" is only named. Of several reports about one spot the latest counts, on the map and in routes: a report replaces an older one of the same kind within 10 m when it was seen at least an hour later; reports minutes apart are taken as one visit's separate findings, and a different kind of problem at the same spot stays. A route that is open when a new report arrives is found again: before Start always, while following only when the new report closes or prices a spot on the part still ahead ("New route: a problem was just reported on your way", also spoken). "Use the shorter way" stays as the visitor's own override.
**Why:** the owner: "if user says that it is a block spot then we can not walk there right? especially wheelchair user, so we might need to update a path based on this user info ... there might be several info provuded about several loocation and we should use the latest". A wheelchair user cannot push through a blocked sidewalk, so a 3-times price that still sends them through when the detour is long is the wrong answer. Closing is done as a cost above any walk across a city instead of removing the edge, so the search is unchanged, a way around is always taken when one exists (checked in the tests against a plain reachability search), and a destination on a blocked block still gets directions. Latest-wins is how a spot opens again without a review step: someone reports the same kind of problem there as "annoying" or "hard" after the scaffolding is gone.
**Alternatives:** keeping the 3-times price (D-137 as first built; sends a wheelchair through a block when the detour costs more); removing closed edges and answering "no route" when cut off (leaves the visitor with nothing, and one wrong report could cut a destination off); latest report per sidewalk segment whatever its kind (a new puddle report would reopen a blocked sidewalk 80 m away on the same segment); worst report wins (a spot would stay closed for 60 days after it was cleared); merging reports of one visit too (the 30 Nov audit has separate findings 7 to 10 m apart, minutes apart, and all should show); re-routing a followed route on every list change (the route would jump for reports that are not on it).
**Costs / revisit if:** one wrong or prank "can't get past" report sends every route around that spot for up to 60 days, with no verification (accepted by the owner, D-137); the override button and a later report at the spot are the only remedies, so an "It's fixed" tap is the natural next step. There is no way yet to say "fixed" outright: a visitor has to send a new report of the same kind with a lower level. The 10 m and one hour are judgment calls with phone positions off by 5 to 20 m. The City's 311 overlay (D-121) still only prices and never closes: a visitor standing at the spot is stronger evidence than a ticket that may be months old. Reports in routes need the walking network: saved routes without it do not change.
**Basis:** recorded (owner on 2026-12-07, quoted above) for closing blocked spots, updating the path and using the latest report. Closing for every profile and kind, keeping a route with a warning when there is no way around, the 10 m / one hour / same kind rule, keeping the override button and when a followed route changes were not asked one by one: inferred, confirm or correct.

### D-137: Street problems show on the map as signs and routes use them: go around "can't get past", name the rest (2026-12-07, accepted; published 2026-12-07, database script run the same day)
**Decision:** every open street report is a sign on the map, with a shape for each level (red disc with a bar: can't get past; amber triangle: hard to get past; small yellow diamond: annoying); signs merge into a counted group when zoomed out. A tap opens the problem card: type, level, street, "Seen N days ago", the visitor's photos and note, with no small print under it. "Street problems" on Start lists the same reports, worst first, so nothing is on the map only. Routes use the same list in the browser: a report is tied to the piece of sidewalk it is on (within 30 m; the same street's roadway line and sidewalk line within 12 m count as one spot), a "can't get past" spot cost 3 times as much when this was first built (now closed, see D-138) and a "hard to get past" spot 1.5 times (curb ramp, sidewalk repair and sidewalk blocked reports only), so the route goes another way when one exists and says "Goes around ... N ft longer" with a "Use the shorter way" button. A report the route still passes is named on its step ("; reported: sidewalk blocked, can't get past", also spoken) and listed above the steps. A report never closed a street in this first version (changed the same day by D-138). The database gives the public list through `street_reports_open` (one request per city) and photos through `street_report_photo`; a report is public in full (note and photos too) from the moment it is saved, with no checking step and no trust score in front of it (owner, 2026-12-07: "whatever user reports we need to show on our map right away, no need for varification"); `is_public` is on by default and is only the team's switch to hide the note and photos of one report; an open page asks again every five minutes, so other visitors see a new report within that time; requests for a personal service (accommodation, trash cart) are never listed. A report shows until its `expires_at` (60 days) unless the team sets its status to fixed, wont_fix or duplicate.
**Why:** the owner asked to show reported street problems on the map and to mention them in routes, chose signs from the drawings, asked to remove the "Sent by a visitor and not checked by us. Shown for 60 days." line, and asked that routes use the reports. The 18 reports of the 30 Nov walking audit in Over-the-Rhine are the first real data: on Elm Street they sit a few metres apart on a roadway line and a sidewalk line, which is why the same-street rule exists (without it a route "along Elm Street" passed three reports without a word). Pricing instead of banning follows D-121: one visitor's pin can be wrong or old, and a wheelchair user with no other way still needs a route. Doing it in the browser keeps the Python router and its golden tests unchanged and lets a report count the minute it is sent, with no rebuild.
**Alternatives:** colouring the stretch of street (drawn; a report is a point, and the length of the problem is unknown); a count per block (hides where it is); mentioning reports without changing the route (the owner asked that routes use them); banning "can't get past" edges (breaks D-121, and one wrong report could cut a destination off); waiting for a trust score before showing a report or changing routes (was the plan in `docs/street_reports.md`; the owner decided reports show right away without verification, and the "Use the shorter way" button is the visitor's own override); publishing notes and photos only from the new form through a separate `publish_street_report` call (built first, then removed: the street form was never published, so the only stored reports are the team's own audit and nobody was promised privacy); writing reports into the 311 hazard overlay file (needs a nightly build and the secret key; reports would lag a day); one request per map view (tells the database where a visitor looks).
**Costs / revisit if:** an unverified single report shows and changes routes until it expires or the team closes it (accepted by the owner); a wrong or prank report stays up to 60 days unless someone closes it, so "It's fixed" taps would be the cheapest remedy if that happens (not asked for yet). A route still passes a "can't get past" report when the way around costs more than 3 times that stretch, and then says so on the step. The same-street rule can count a report for the sidewalk on the other side of a narrow street. Notes and photos are public without review, under the same automatic rules as D-136. The city list is capped at 1,000 rows. Routes saved with a place (no walking network on that copy of the site) do not know about reports.
**Basis:** recorded (owner on 2026-12-07: "we need to show on map the problems that has been reported too ... when we give user routing info in there we mention thaat kind of probblem", then "1. signs", "remove this kind of info: Sent by a visitor and not checked by us. Shown for 60 days.", "let's use this reported information to give routign info to user"). Showing every report right away without verification is recorded (owner, same day, quoted above). Going around rather than only mentioning, the 3 and 1.5 prices, which kinds change the cost, the 30 m and 12 m rules, and keeping back a note that holds a web address, email or phone number were not asked one by one: inferred, confirm or correct.

### D-136: The place card shows visitors' reported problems like reviews: a photo strip and each visitor's note (2026-12-07, accepted; published 2026-12-07, database script run the same day)
**Decision:** the place card has a "Reported by visitors" box: a strip of the visitors' photos to swipe through, then the newest open report (problem type, how long ago, the visitor's note), with a "See more" button that opens the rest inside the card ("Show fewer" folds them away); Place details lists every one. A photo opens large with its note and Previous / Next. A report shows for 180 days unless the team sets its status to fixed, wont_fix or duplicate. The note and photo of a report are public only when the form that sent it said so: the form now reads "Shown with your problem on this place's page" and calls `publish_report` after the report is saved, which sets a new `is_public` flag. Reports sent before this change show their type and date only. A note holding a web address, an email address or a phone number is kept back by a rule in the database. The contact, the device details and a rating's comment never leave the database. The page asks for the reports of the whole city in one request (`place_reports(p_region)`), not per place.
**Why:** a report of a blocked entrance is useful to the next visitor only if they can see it; until now only the team could. The owner asked for it to look like the reviews in Google Maps: a photo carousel and the person's own words. The earlier form promised "Comments and photos are never shown to the public", so earlier notes and photos cannot be published without breaking that promise; a flag set only by the new form keeps it. Nobody reads notes first (the rule is no manual review), so the only checks are automatic: the contact-detail rule, the limits per device, and hiding by status. One request per city keeps the rule that opening a place tells nobody which place it was.
**Alternatives:** summary line, chips by type, warning banner, a plain short list with thumbnails (drawn and shown to the owner; the short list was built first, then replaced by this review-style layout); type and date only (nothing to moderate, but no human words); publishing every stored note and photo (breaks the promise made to earlier senders); a new parameter on `submit_problem_report` for the flag (a page newer than the database would then fail to send reports; a separate call fails silently and the report just stays private); one request per place (tells the database which place is opened); a word list to filter notes (brittle, and it blocks honest reports).
**Costs / revisit if:** notes and photos are shown without anyone looking at them first, so a wrong, rude or personal one is public until the team changes the report's status; the form asks for no names or phone numbers and to avoid faces and number plates, and the limits are 10 reports per device per day. Reports are not verified: the card says "Reported by visitors" (the line "not checked by us" under the details list was removed on the owner's request, see D-137). The contact-detail rule can also hold back an honest note that contains a long number. The city list is capped at 500 rows, enough while reports are few; move to per-area requests if a city passes that. A photo request does name the place (only for places that have a public photo). 180 days is a first guess: shorten it if stale "blocked" reports mislead.
**Basis:** recorded (owner on 2026-12-07: "i like short list, i want to show images too", then "more like the way google maps has reviews... photos carussle and somwehre written human notes", then "show top1 and then add button ... see more that will show rest of the reviews"). The 180 days, hiding by status, the contact-detail rule and keeping earlier notes and photos private were not asked one by one: inferred, confirm or correct.

### D-135: The basemap will move to vector tiles drawn by MapLibre, from OpenFreeMap (2026-12-07, accepted, not built)
**Decision:** replace the USGS picture basemap with a vector basemap drawn by MapLibre GL JS from OpenFreeMap tiles (OpenStreetMap data), so the map shows more detail and more places as you zoom in. Start with the `maplibre-gl-leaflet` bridge so the Leaflet pins, routes and report form keep working; keep USGS as the fallback when WebGL is missing; turn off OpenFreeMap's own place labels and draw the project's places (atlas and city-wide) instead. D-07 stays in force until this is built, then it is superseded. Research, plan and open points: [basemap_handout.md](basemap_handout.md).
**Why:** the USGS tiles stop at zoom 16 (zoom 17 answers 404) and are pictures, so there are no buildings or house numbers, labels cannot be restyled and the map cannot go dark. D-07 already said to revisit "if we need a style that shows more detail at street level". OpenFreeMap needs no key and costs nothing, and it needs no file per city, so it also fits the national plan.
**Alternatives:** keep Leaflet and USGS and only tune the places layer (the map itself stays coarse); self-hosted Protomaps file per city (no outside host, but tens of MB per city and GitHub refuses files over 100 MB); Google Maps (billing account, terms, D-08); Mapbox, MapTiler, Stadia free tiers (key in a public repo, caps, non-commercial clauses); `protomaps-leaflet` (maintenance mode).
**Costs / revisit if:** about 1.6 MB of script against 148 KB for Leaflet; needs WebGL; the browser contacts one new host (`tiles.openfreemap.org`), which changes the host list in D-99; OpenStreetMap credit required; OpenFreeMap runs on donations with as-is terms, so revisit (self-host, option 3 in the handout) if it becomes slow, limited or closes. The basemap carries only name, kind and rank for places; place information still comes from the project's data.
**Basis:** recorded (owner asked for a map "like google map" and said "I trust your recommendation" on 2026-12-07). The bridge-first path, the USGS fallback and turning off OpenFreeMap's place labels were in the recommendation but not answered one by one: confirm before building. Checked the same day: USGS zoom limits, the USGS service list, OpenFreeMap's tile fields and style zooms, MapLibre 6.21.0 file sizes. Not checked: the bridge with MapLibre 6, OpenFreeMap's terms page, the Liberty style licence.

### D-134: Street problems are reported at a pin, snapped to the walking network, with the City's 311 categories as the types (2026-12-01, accepted; phase 1 built 2026-12-01 with its database script run that day, published 2026-12-07)
**Decision:** a street report carries coordinates (from GPS, a map tap or a typed intersection), the id of the nearest graph edge or crossing, a street label for people to confirm, a severity, and one of the 16 categories of Cincinnati's 311 app (Curb Ramps New/Repair, Sidewalk Repair, Sidewalk Obstructions, Audible signal repair, and so on). The form is one page and one tap: the spot is pre-filled, four big buttons (curb ramp, sidewalk, blocked, crossing signal) and a dropdown for the other 12 types each send the report after a 5 second Undo, severity defaults to "hard to get past", and photos (up to 3), severity and a note are optional, before or after, through `add_report_details`. Trusted reports feed the hazard overlay of D-121 by rule, with no human review. Design and diagrams: `docs/street_reports.md`.
**Why:** a street name alone is ambiguous and too long for a single ramp, coordinates cannot be typed, so the pin is the key and the name is a label. The city's own category names let a report be compared with 311 data and sent to 311 later without translation. The owner found the broken ramps on a walk and had no way to say where.
**Alternatives:** a four-step form (too slow); a separate street page and a place/street switch (built and removed on 2026-12-01: several windows); street name only (imprecise); coordinates typed by hand (unusable); choose from known curb ramps only (misses ramps we do not have); our own category list (needs a mapping to 311 later).
**Built as:** a separate table `street_reports` (not new columns on `problem_reports`, so the place form and its tests do not change) with the pin snapped to a walking-network node, photos in `street_report_photos`, and `add_street_details` for the optional details. Reason for the separate table: a street spot and a place are different things, and a change to `submit_problem_report` would have risked the working form.
**Costs / revisit if:** the page loads the walking-network file (13.7 MB for Cincinnati, shared with the route panel's cache) to find the street name, which is heavy on a slow phone; a failure shows a generic label "Pinned spot"; GPS is a few meters off, so snapping decides the edge; reports from people who are not at the spot are less exact. Revisit the 16 categories if the city changes its app, and the two Trash cart ones if the team wants only street problems.
**Basis:** recorded (`docs/street_reports.md`; screenshots of the 311 app, 2026-12-01).

---

### D-131: On a phone, navigating hides the search header and shows one slim bottom card (2026-11-30, accepted, not yet checked on a device)
Decision: while a route is shown on a phone, the page header is hidden and the sheet shrinks to one card: time and distance, the first fact, the current step in large text, and Previous, Next and Steps buttons (44 px). The rest (all steps, comparison, confidence, read aloud, copy, Change, report) is one tap away under Steps.
Why: the owner found the phone view showed too many parts and steps and hid the map. The card keeps the next step and the controls at the bottom in the thumb zone, as the chosen design says (prototypes/CHOSEN.md 2A.1, nav-banner B, 44 px targets, Harbor tokens), instead of the top card first proposed in the mockup.
Alternatives: next step in a top card (mockup 1; moves controls out of the thumb zone and away from the chosen design); live turn-by-turn that follows location (later, opt-in; D-49 to D-56 keep location off until Start).
Costs / revisit if: the map resizes when the header hides (map.invalidateSize is called); the pages index and oxford were re-rendered and also picked up older template changes; check on a real phone. Not yet in the Harbor frames, so docs/design/map/frames should get a matching frame.
Basis: recorded (owner request 2026-11-30; CHOSEN.md; CHOSEN_DESIGN.md)

### D-133: Other sources are linked to the city-wide places automatically, by name and location (2026-11-30, accepted)
**Decision:** `scripts/link_places.py` writes `data/map/tiles/<region>_places_links.json`. For every Overture place it looks for the same place in (a) the atlas places and (b) OpenStreetMap places with a wheelchair tag that the atlas lacks. A match needs a shared name (most distinctive words agree, apostrophes and "the/inc/llc" ignored) and a distance of at most 60 m; "h" (high) is within 30 m with at least 80% of the name words agreeing, "m" is the rest; anything weaker is dropped. Cincinnati: 114 links (106 atlas places, 8 OpenStreetMap only; 90 high, 24 medium). On the map, an atlas-linked place opens the atlas place (no second copy) and is drawn with its rating; an OpenStreetMap-linked place gets the rating from the atlas rule (wheelchair=yes alone is "partial", because "accessible" needs entry and restroom both stated; "no" is "not accessible"), a source line pointing to the OpenStreetMap object, and a note that the match was automatic and can be wrong. Search hides an Overture place that has an atlas twin, and shows a rating badge on the others. Rating symbols (check, bar, cross) are drawn in the badge so colour is never the only signal.
**Why:** the 473 rated places and the 81,325 Overture places are different lists of the same world; without a link the same venue showed twice and a rating or fact could not reach the Overture copy. The match is automatic and scored, so no one checks data by hand, and a wrong or weak match is dropped instead of shown.
**Alternatives:** match by name only (many chains share a name across the city); match by distance only (neighbouring shops); a model that reads both records (free but slow for 81k places, and not needed for this first pass); show every candidate and let visitors confirm (needs people to check, and the owner wants no manual steps).
**Costs / revisit if:** only 106 of the 154 non-restroom atlas places link (the rest are named differently or Overture does not list them); only 8 OpenStreetMap-only places link, because most tagged places are unnamed or already in the atlas, so most dots stay "not known" until visitors rate them; a "Target" next to "Target Optical" is resolved by preferring the closest name, which can still pick wrong; sources other than OpenStreetMap and the atlas (venue web pages that are not in the atlas, city data) are not linked yet; the file must be rebuilt after each map build (add to `make map`).
**Basis:** owner request; checked on Cincinnati with a sample of matches and misses (misses were restrooms, trails and renamed places); browser test of search, the atlas twin and an OpenStreetMap-linked card.

### D-129: Indianapolis added with `atlas.city add`; the OSM destinations fetch asks per 2x2 tile (2026-11-30, accepted)
Decision: Indianapolis, Indiana (OSM relation 18438530, 966 km2) is registered and fetched with `python -m atlas.city add "Indianapolis, Indiana"`, and its map is switched on. `osm_destinations` now sends each layer's Overpass query once per quarter of the city's bounding box instead of once for the whole box.
Why: for a city this size the single query answered HTTP 502 or timed out on both the main Overpass server and a mirror (about 17 minutes each). With four tiles it finished in about 19 minutes. Elements seen in two tiles are dropped by their OSM id, so the result is the same set.
Alternatives: an empty placeholder file so the map builds (hides missing data); waiting for the server to recover (not under our control); more tiles (not needed yet).
Costs / revisit if: four times as many requests for every city, so Overpass is asked more often; a mirror is available through `ATLAS_OVERPASS_URL`. Revisit if requests are refused for volume. Indianapolis has no routing graph, no assistant data and no city-government sources yet (OSM, Overture and OSM entrances only).
Basis: recorded (this session's run log, `data/logs/indianapolis/`)

### D-132: Any place in the city-wide list can be opened, rated and reported like an atlas place (2026-11-30, accepted)
**Decision:** a place from the Overture list (tapped on the map or picked in search) becomes a real map place the first time it is opened: the same card, "How was it?" stars, report form and "Route here" as the atlas places, with a note that it has no accessibility information yet. From zoom 15 the layer draws the same look as a rated pin (white disc, dark edge, grey "not known" badge) instead of a plain dot. Its id is `ov-` plus the first 12 characters of the Overture id (without hyphens), which fits the existing `link_id` check in `supabase/ratings.sql` and `problem_reports.sql`, and Cincinnati is already an allowed region, so no database change was needed. Several places at one spot open a short list first. These places stay out of the result list, the type counts and Saved (the Save button is hidden for them).
**Why:** the owner wants people to be able to rate any place, not only the 473 with evidence; a rating on an unknown place is how it stops being unknown. Reusing the atlas card keeps one set of behaviours (and the screen-reader path) instead of a second, thinner card.
**Alternatives:** a thin card with only a name and a "no information" line (what shipped in D-128); creating the rating on the server for every Overture place in advance (81k rows, no use); the full Overture id as `link_id` (safer for joins, 1.5 MB more index; the 12-character prefix is unique in Cincinnati and can be matched by prefix later).
**Costs / revisit if:** ratings now exist for places the atlas has no row for, so a rating summary has to join on the Overture prefix, not on the atlas data; the name index grew to 7.0 MB (2.6 MB compressed); Save does not work for these places (a saved id would not exist after a reload; fix by saving the place data on the device); the pin has no category icon yet (the atlas pins do); stars from visitors are unverified like all ratings (trust scoring still applies).
**Basis:** owner request; browser test (tap, list, card, star opens the form with the place name; search path gives the same card); no rating was sent to the live database during the test.

### D-128: Every place in the city is shown on the map as a background layer, from one vector-tile file (2026-11-30, accepted)
**Decision:** the map can show all open, confident places in a city as small grey dots (names from zoom 16), the way a general map does. Cincinnati first: 81,325 Overture places (confidence 0.5 or more, closed ones removed, inside the city outline) are packed by `scripts/make_place_tiles.py` with tippecanoe into `data/map/tiles/cincinnati_places.pmtiles` (11.9 MB, zooms 10 to 16, dense centre thinned at low zoom). The page reads it with HTTP range requests, so only the tiles in view are downloaded. Tapping a dot opens a small card: name, kind, address and "No accessibility information yet. This does not mean it is inaccessible." A "Show all places" toggle (on by default, remembered on the device) turns the layer off.
**Why:** the atlas pins are only the 473 places with accessibility evidence, so the map looked nearly empty next to a general map. Overture is already in the repo and has no accessibility fields, so the dots add context without claiming anything. They stay out of the list, the filters and the ratings, so the list-first, screen-reader path is unchanged and no unrated place is ever counted as "accessible".
**Alternatives:** one big GeoJSON (96k points; too slow on a phone); a filtered GeoJSON of 30 to 40k points (simpler, slower, drops places); MapLibre with the PMTiles plugin (a full rewrite of the Leaflet map, and the basemap rule keeps USGS tiles); Google Places (paid, and its terms forbid storing it).
**Costs / revisit if:** the file adds 11.9 MB to the repository for each rebuild (rebuild only when the Overture release changes); the dots are not in the list, but the search box now finds them (added the same day, see below); a tapped dot is not yet linked to an atlas place with the same name and spot; Overture has stale or missing places and no photos or reviews; other cities need `python scripts/make_place_tiles.py <region>` and a page re-render. A bundled 29 kB reader (pmtiles, vector-tile, pbf; BSD-3) is vendored in `src/atlas/web/vendor/pmtiles/`.
**Search:** a 5.8 MB name index (`<region>_places.json`, about 1.8 MB compressed by Pages) loads the first time someone types two letters. Matching runs on the device (name starts with, or a word starts with, the text), nearest to the map centre first, atlas places with the same name left out. The dropdown shows them under "Other places in the city"; choosing one moves the map there, opens the card and shows a panel with the same wording, so a screen-reader user does not need the map. The dropdown was also hidden behind the results panel on desktop (the search stack had a lower z-index than the panel); fixed.
**Basis:** owner request ("show all the places in Cincinnati as Google Maps does", option 1 chosen); tile file decoded in Node with the bundled reader (zoom 13, 14 and 16 tiles read back with names and addresses). Checked in headless Chromium (tiles served with range requests): dots draw, a tap opens the card, the toggle hides them. The first try drew every name at zoom 16 and the downtown labels piled up, so names now start at zoom 17 and skip any that would overlap; one dot is drawn per spot and a tap lists up to 6 places there. Names are clipped at tile edges (labels do not cross tiles).

### D-125: After arriving, one tap on five faces rates the route; it goes to its own Supabase table (2026-11-30, accepted)
**Decision:** a small pop-up window (a native dialog over the map, dimmed behind) asks "How was the route?" right after "You are here", with five small buttons (a drawn face and a word each: Awful, Bad, Okay, Good, Great). One tap saves it; the pop-up closes by itself 1.4 s after the save, or at once with "Not now" or Esc. It is written by `submit_route_feedback()` into a new table `route_feedback` (`supabase/route_feedback.sql`): score 1 to 5, destination `link_id`, region, whether the route was a graph or saved route, its length in feet, an arrival id made in the browser, the random device id, times. No position, no route line, no text. The weekly backup copies the table too.
**Why:** the owner wants to learn which routes people were unhappy with. A separate table keeps a route answer from overwriting or diluting a place's accessibility rating (`ratings` has one row per place and device). The arrival id lets a device change its answer without a second row.
**Alternatives:** put it in `ratings` (mixes two different questions); free-text comment too (needs moderation and is more to type on a phone, left for later); a block inside the arrival panel (built first; the owner asked for a pop-up instead).
**Costs / revisit if:** the SQL was run on the live project on 2026-11-30; nothing reads the scores yet (add a per-route summary or a link to the route's `why` data when there are enough answers); 60 answers per device per day; any region name is accepted.
**Basis:** owner request; browser test with the database call stubbed, backup test; the live function was checked with an invalid score (rejected by the table check); no real answer has been sent yet.

### D-130: Elevation tiles are chosen by coverage, not only by date; tiles are named by their north edge (2026-11-30, accepted)
**Decision:** after the newest 3DEP product per 10 km tile is downloaded, a grid of points across the city is sampled and, for every tile where more than 5% of the points have no height, the largest other product for that tile is added to the tile list (`python -m atlas.dem --region X --fill-gaps`). Newer data still wins wherever it has values; the older product only fills gaps. A tile is named `x<east column>y<row of its north edge>`.
**Why:** for Washington DC the newest product of the central tile was a 17 MB sliver of a 2026 Maryland project, and only 10% of the walking nodes got a height. The 2014 National Capital Region product (484 MB) covers the city. Missing heights silently turn every slope on those edges into "unknown". My first gap filler named tiles one row too low and downloaded the wrong products, which the 10% to 67% to 100% coverage figures caught.
**Alternatives:** always pick the largest product (loses the newer, better lidar where it exists); a human choosing tiles per city (the owner wants no manual steps); remote point queries (hours, and the same service can be slow).
**Costs / revisit if:** about 6 GB of disk for DC's tiles (git-ignored, re-downloadable); 2014 lidar fills part of DC, so slopes there are 12 years older than the rest; Cincinnati and Oxford were not re-checked (both have a grade on 99% of their edges), but `--fill-gaps` would show it if that changes.
**Basis:** owner request (build DC), found by measuring height coverage before trusting the network.

### D-127: The info and opt-out page is renamed so the User-Agent no longer contains "crawler" (2026-11-30, accepted)
**Decision:** the page that every request's User-Agent points to is now `about-data-collection.html`. The old address `about-crawler.html` stays as a redirect page, so a site owner who saw the old address in their logs still finds who runs the project and how to be left out. Nothing else about the User-Agent changed: project name, site, purpose and Miami University are still in it.
**Why:** `overpass-api.de` answered `406 Not Acceptable` to every request with the old User-Agent, even a one-line test query. A User-Agent pointing at the site root was accepted, and with the renamed page the same request reaches the Overpass application (it answered "at capacity" once, then served the DC query). The block hit every OSM source (`osm`, destinations, entrances, the weekly refresh), not only DC. The owner chose to fix it by renaming our own page, which keeps the User-Agent honest and identifiable.
**Alternatives:** send a different User-Agent to Overpass only (works, but the project would then identify itself differently to different servers); another Overpass server or a local extract (more setup, and the next server may filter the same word); ask the Overpass operators (slow).
**Costs / revisit if:** the new address works only once the site is published (GitHub Pages), until then the page named in the User-Agent does not resolve; other servers may filter "crawler" too (the old name is gone from the User-Agent, not from the page text); the redirect page keeps an old name on the site.
**Basis:** owner decision (option 1 of four).

### D-126: A city "Missing" ramp is the strongest evidence of no ramp; every inventory label is mapped explicitly (2026-11-30, accepted)
**Decision:** a curb-ramp record whose condition says the ramp is missing makes that kerb end cost x4 and say "City inventory: no curb ramp here". Each condition value in an inventory is mapped to a meaning in `config/routing_evidence.yaml` (`condition_values`); a value that is not listed gives no condition, never a good one.
**Why:** DC's inventory has 3,858 corners recorded as "Missing" next to 10,936 "Good", 3,617 "Fair" and 15,986 "Non-Compliant". The first code treated anything but "Non-Compliant" as compliant, which would have sent a wheelchair user to corners where the city itself found no ramp. Reading the real values before the first run caught it.
**Alternatives:** keep the substring test (wrong for "Missing"); treat "Missing" like the OSM raised kerb with no city ramp (same price, but the words would say "raised" for a corner nobody called raised).
**Costs / revisit if:** the DC inspections date from 2016, so a corner may have been fixed since; the city's own "Missing" and "Non-Compliant" labels are taken at their word; the x4 and x2.5 prices are guesses until DC has a walking network to measure them on.
**Basis:** owner request (use every data source that affects routing); found by reading the real data.

### D-124: A route says what its data backs, in one plain line, and never says safe (2026-11-30, accepted)
**Decision:** every route shows one sentence on what the data supports (curb ramps on file at N of M crossings, share of the route with slope from two elevation models, open City reports), each crossing step says "curb ramp on file" or "no curb ramp on file" where a ramp inventory exists, and OSM's agreement with the city inventories is measured automatically and fed to the trust score. The graph file is version 2 and an older page refuses a newer file instead of guessing.
**Why:** a route that quietly leans on a gap in the data looks the same as one backed by an inventory. Ramps on file at 91.0% of crossings and at every crossing on only 46% of routes is the honest picture. The sentence states a fact about the data ("on file"), not a verdict about the street, so it cannot be read as "this crossing is safe". The agreement figures were already measured while building each layer; reusing them gives the trust engine its missing component with no manual checking.
**Alternatives:** a score or colour per route (hides which part is weak, invites reading it as safety); wording only on the map, not in the steps (the steps are what is read aloud); extra flag bits (the flag field is full, `why` is cheap); hand-labelled reference data for trust (the owner asked for none).
**Costs / revisit if:** a crossing with no kerb end (an island crossing's middle piece) shows no ramp words; the sentence grows with each layer we add, so keep it to three facts; the agreement shares measure OSM against the city and say nothing about the city being right. Revisit when a second city has a ramp inventory.
**Basis:** owner request (the router must say how it uses the data and where it does not know), measured on real routes.

### D-123: Name the entrance a route ends at; never treat an untagged entrance as accessible (2026-11-30, accepted)
**Decision:** when a route to a place ends at its mapped accessible entrance, the panel says so under the steps and in the spoken last line, using the entrance sentences the map build already wrote ("A wheelchair-accessible main entrance is mapped on the north side, automatic door."). An entrance with no `wheelchair` tag is never assumed accessible, whatever its door type.
**Why:** the route used to end at the door without saying so, so the person had to find it themselves on arrival. The data to say it was already in the place record. A door that opens automatically or has no step in front of it is not the same as a door with no steps up to it, and a wrong "accessible" is worse than "not known".
**Alternatives:** export entrance coordinates and build the sentence in the browser (a data format change to help 1 place per city); infer accessibility from `door` or `automatic_door` (no support in the tags); add the note only for a long route.
**Costs / revisit if:** the sentence is cut out of the arrival text by its starting words, so a change to that text in `export_map.add_arrival` can silently empty the note (the UI test catches it for Hall Auditorium). Revisit when more entrances carry `wheelchair` tags, or if a city inventory of entrances turns up.
**Basis:** owner request (use every data source that affects routing); measured on the real map data.

### D-122: Where two elevation models disagree by more than 3 points of grade, the router uses the steeper (2026-11-30, accepted)
**Decision:** Cincinnati's walking graph is graded from both USGS 3DEP (1 m) and the Hamilton County LiDAR DEM (3 m cells, fetched as 24 raster tiles). Within 3 percentage points, 3DEP stands; beyond that, the steeper grade is used and the edge is marked. Where only one model has a height, that one is used.
**Why:** an underestimated slope sends a wheelchair user up a hill they cannot climb, an overestimate only costs a short detour. The two models agree within 3 points on 98.5% of edges (correlation 0.94), so a larger gap points at a real problem in one of them (a new fill, a bridge, a lidar artefact). 22% of the test routes had crossed a steep section only the second model sees; the cautious merge changes 14% of routes by +13 m on average.
**Alternatives:** average the two (hides exactly the disagreements that matter); use the county model as the main one (3 m cells smooth short steep stretches); keep 3DEP alone (no check); collect the `slope_cagis` source (point queries, about 5 hours; raster tiles take 10 minutes and are sampled locally).
**Costs / revisit if:** 277 MB of tiles on disk (git-ignored, re-downloadable); only Hamilton County has a second model; the 3 m cells smooth small features, so the second model can miss a short steep ramp that 3DEP sees (3DEP still stands where it is the steeper one). Revisit the 3-point tolerance with field measurements if any exist.
**Basis:** owner request (use every data source that affects routing), measured on real data.

### D-121: 311 reports are a weekly overlay with an expiry, priced as a nudge and a warning, never a closure (2026-11-29, accepted)
**Decision:** open 311 sidewalk, obstruction, bush and curb reports are written to a separate `<region>.hazards.json`, bound to the graph by an id and expiring 30 days after the data was fetched. An affected edge costs x1.5 to x3 (fading with the report's age; an open hazard report keeps a x1.5 floor) and its step says "open City report as of <date>: <what>, filed <date>". Ice and pedestrian-incident reports are cautions only. Nothing is ever banned.
**Why:** the graph changes every few months, reports change daily, so a separate 32 KB file can be refreshed weekly without republishing 4 MB. Open reports are a complaint log, not a closure notice: the median open "hazardous sidewalk" report is 17 months old. A cost nudge plus an honest sentence tells the traveller without sending them on a long detour for a report the city may never have checked. The expiry and the id make the failure mode "no overlay", never "wrong overlay" or "stale overlay".
**Alternatives:** put 311 into the graph (stale within days, forces a graph rebuild); ban reported edges (closes streets on complaint-log evidence); show reports only on the map (the route would still go through them without warning).
**Costs / revisit if:** the snapshot is only as fresh as the last `refresh.sh`; the prices are guesses; curb reports rarely land on a mapped crossing (only 7 hazard edges are crossings, from 50 open curb reports). Revisit the x1.5 floor if the city starts closing reports reliably. The audible-signal repair rule waits until one is open.
**Basis:** owner request (use the city data, including anything else that affects routing).

### D-120: City stairway lines mark stairs only where an edge lies wholly along them; DC barrier prices are provisional (2026-11-29, accepted)
**Decision:** a walkable edge (not a road, crossing or existing stairs edge) becomes stairs, with infinite cost, when its ends and middle are within 5 m of a city stairway line and it points the same way within 25 degrees. DC's barrier points are sorted by keyword into six classes and price the nearest walkable edge within 5 m (x6 missing sidewalk down to x1.3 surface, capped at x8).
**Why:** OSM misses stairs: 4 of 352 Cincinnati test routes sent a wheelchair user up a city stairway, and stairs are the one hard ban. A looser match (6 m, any edge) flagged 64 roads that run beside stairs, so the rule demands the whole edge lies along the line. DC's barrier type is free text with hundreds of spellings, so patterns with typos are the only way to use it without hand coding.
**Alternatives:** match within 6 to 10 m (flags roads and parallel sidewalks, 267 to 391 edges); add the city lines as walkable edges (they are never used, so nothing changes); one flat price for every barrier (loses the difference between a missing sidewalk and a crack).
**Costs / revisit if:** 41 city stairway lines match no edge (outside the walking network); barrier prices have no calibration data and have not run on a real DC network. Check them with `scripts/routing_regression.py` when DC gets a walking graph.
**Basis:** owner request (use the city stairs and barrier data), measured on real data.

### D-119: City signal points confirm a signalised crossing only where OSM has no better information (2026-11-29, accepted)
**Decision:** a city signal point within 15 m of a crossing's midpoint marks the crossing as signalised when the crossing has no `crossing` tag or is tagged `marked`. A point near an `uncontrolled`, `unmarked` or `zebra` crossing is ignored. OSM `pedestrian_signals` and `controlled` count as signalised on their own. A DC pushbutton whose type says "vibro" or "audible" also sets `vibration=yes`. Cincinnati's audible information stays OSM-only.
**Why:** city heads are placed per approach at an intersection, so a head near a mid-block crossing mostly belongs to the next intersection (388 of 582 near-matches were `uncontrolled`). 89% of OSM-signalled crossings have a head within 15 m, so the layer is reliable where it applies. Guessing audible from a signal head would tell a blind traveller a signal talks when nothing says so.
**Alternatives:** upgrade every crossing near a head (wrong at mid-block crossings); a 25 m radius (little gain, more false matches); treat a signal as audible in Cincinnati (no source says so).
**Costs / revisit if:** the gain is small (123 of 11,731 crossings); the audible gap is the real limit, and only a data source or visitor reports can close it. Revisit when open 311 audible-signal reports exist (phase 6).
**Basis:** owner request (use the city signal data), measured on real data.

### D-114: The city's sidewalk polygons decide the "no sidewalk" price of a road, and overrule suspicious width tags (2026-11-29, accepted)
**Decision:** a road edge with no OSM sidewalk tag costs x1.0 when city sidewalk polygons run beside it (7 m either side, 4 m radius, at least half the samples), x2.5 when none do and the layer has data nearby (only on roads where sidewalks are expected), and the old x1.4 when the layer has a hole. OSM `sidewalk=no` with a city sidewalk beside it drops from x3 to x1.4. An OSM width tag under 1.2 m is ignored where the city polygons beside that path are 1.5 m wide or more.
**Why:** 89% of Cincinnati's road edges carry no sidewalk tag, so every one was priced as an unknown. The polygons find a sidewalk for 91% of the roads OSM tags with one, which gives an automatic accuracy check (no hand review). The same polygons show that 642 of 1,598 "narrow" width tags are probably a bulk edit.
**Alternatives:** make "no sidewalk beside it" a ban (the 26% disagreement with OSM `sidewalk=no` shows the polygons are not complete enough); add polygon centrelines as walkable edges (no pair is cut off today, so the work buys nothing yet); one fixed width cut-off for all of OSM.
**Costs / revisit if:** settings are starting guesses (`config/routing_evidence.yaml`); 26% of `sidewalk=no` roads also show a city sidewalk, so stale tags or neighbouring-street polygons exist; routes can detour (99th percentile +15%). Revisit the x2.5 if feedback says detours are too long.
**Basis:** owner request (use the city sidewalk data), calibrated on OSM's own tags.

### D-113: A crossing end with no city ramp on file costs x1.5; city data only counts from trust tier A or B (2026-11-29, accepted)
**Decision:** each kerb end of a crossing is priced from what we know about its ramp (`config/routing_evidence.yaml`): confirmed x1, unknown x1.5, OSM raised kerb with a city ramp x1.5, raised with none x4, ADA non-compliant x2.5. A city source counts at full strength at trust tier A, half strength at B, not at all below that. Regions with no inventory keep the plain OSM rules.
**Why:** Cincinnati's inventory covers 81% of crossing ends and agrees with 90% of OSM lowered kerbs, so a missing record means something, but not enough for a ban (19% of ends have none, and some are real mid-block or trail crossings). A mild price steers routes to documented ramps (37% fewer unknown ends per route) at almost no extra distance. The tier rule reuses the automatic trust score, so there is no manual checking.
**Alternatives:** ban crossings with no ramp (cuts routes off where the inventory has gaps); ignore absence and only reward ramps (no pressure to avoid the unknown); weight by distance to the nearest ramp (no data on how far is too far).
**Costs / revisit if:** the numbers are starting guesses; tune them with `scripts/routing_regression.py`. Tactile data is almost empty (36 Y). Revisit if a city's inventory covers under about 60% of its crossing ends (absence says little then).
**Basis:** owner request (use the city curb-ramp data), measured on real data.

### D-112: Routing will use city curb-ramp, sidewalk, signal, stairs and 311 data through one evidence step (2026-11-29, planned)
**Decision:** add a Python step (`routing_evidence.py`) that joins every city layer to the walking network with its source and trust tier; `penalty()` reads that evidence and the graph file gains `why` and `conf` columns. 311 hazards go in a separate small overlay file so they refresh without rebuilding the graph. Only stairs stay a ban; everything else is a multiplier. Missing data means "unknown" (mild penalty), never "blocked". Plan: [routing_data_plan.md](routing_data_plan.md).
**Why:** the router uses only OSM tags and one elevation model. Cincinnati has 14,970 city curb ramps, 220,792 sidewalk polygons, 5,324 signal points, 160 stairway lines and 24,639 311 requests that it ignores, while only 21 OSM nodes are tagged as raised kerb and 94% of edges have no sidewalk tag. The cross-source comparison also gives the trust engine its missing `agreement` score without any manual checking.
**Alternatives:** put the rules in JavaScript (breaks the one-place-for-rules design and the golden tests); put 311 into the main graph (stale within days); treat "no ramp on file" as a ban (would cut off routes wherever an inventory has gaps).
**Costs / revisit if:** graph file grows (budget +25%); CAGIS redistribution terms must be confirmed before publishing derived flags; sidewalk-polygon centrelines (phase 3b) are only built if the regression run shows pairs cut off.
**Basis:** owner request.

### D-108: Finished plans move to docs/archive/ (2026-11-27, accepted)
**Decision:** ten planning and one-off documents (implementation, assistant and routing plans, improvement plan, UX brief, both session-prompt files, answered questions, sync and deploy reports) plus the weekly status page moved to `docs/archive/` with a banner and an index; links elsewhere were rewritten. `assistant_build_spec.md` stays because the code cites it, with its status changed to built.
**Why:** the docs still said "plan only, nothing built" for features that are live, which sends a reader to the wrong place; the folder had 40 files with overlapping owners.
**Alternatives:** delete them (loses the reasoning trail D-xx cite); leave them in place.
**Costs / revisit if:** old commit messages still cite the old paths; `git log --follow` finds the history.
**Basis:** owner request to clean up the repo.

### D-107: The filter window opens as a panel under the search box on desktop and a capped sheet on phones (2026-11-27, accepted)
**Decision:** on screens 900 px and wider the filter window is a 376 px card at the top left, under the search box; on phones it is a bottom sheet that stops 96 px below the top. In both, the chips scroll inside it and Reset and Show N places stay pinned at the bottom. The title is "Filters", with no heavy focus box; group labels are small uppercase; the map is dimmed 22%, not 55%. Only the filter window changes; the report form and city chooser keep the old sheet.
**Why:** the old sheet sat low and to the right on desktop, away from the filter icon that opened it, with its button almost off the bottom edge. The owner compared three mock-ups (panel under the search box, centered dialog, phone sheet) and chose the panel for desktop and the capped sheet for phones.
**Alternatives:** a centered dialog (B); changing the shared sheet for every dialog.
**Costs / revisit if:** the filter window has its own CSS block (`filtersheet` in `map.css`); check it against a real phone and a screen reader, and with browser zoom at 200%.
**Basis:** owner choice among three designs.

### D-106: One tab name and one logo on every page; the filter sheet is quiet (2026-11-27, accepted)
Decision: every map and assistant page has the tab title "Accessibility Map" and the same teal map-pin icon (`ui_foundation.FAVICON`); names inside the pages stay (the assistant is still "Openway Assistant" on screen, D-29). The about-crawler and place pages keep their own titles but get the same icon. In the filter sheet the group labels are small and grey, chips and Reset are regular weight, and only "Show N places" is strong.
Why: the owner asked for the tab to match the website and for the filter to be concise and easy to scan. Basis: recorded (owner's words, 2026-11-27).
Alternatives: city or page name in the tab (rejected by the owner).
Costs / revisit if: with the city out of the tab, two open maps look the same in the tab strip; the selected filter chip is shown by tick, tint and border, not weight, so check it with a screen reader.

### D-105: The chat's Read aloud uses the same natural voice as the route directions (2026-11-27, accepted)
Decision: Read aloud in the chat speaks through the same `AtlasVoice` controller as the route steps (D-102): the Kokoro natural voice when it is on, the device voice otherwise and while Kokoro loads. The first Read aloud turns the natural voice on and says so in a hint ("about 92 MB, once, the device voice reads until it is ready, you can turn this off in Settings"); the chat Settings gain one switch, "Natural voice for reading aloud and routes", bound to the same saved preference, so one choice covers both. Read aloud does not need the route "Voice on" switch. The speed is the route speed. The Ask page (`ask.html`) loads the same voice code and the same `tts/` files.
Why: the owner asked for the same human-like voice they chose for routes. One controller means one download, one setting and one set of fallbacks.
Alternatives: the old browser voice only (robotic, the reason for the request); a separate voice just for the chat (a second 92 MB download and two settings); asking before the first download (an extra step; the hint and the Settings switch give the choice instead).
Costs / revisit if: the first Read aloud starts a 92 MB download, which is a lot on mobile data (revisit: ask first when the connection is metered, or keep it opt-in); on a slow phone the first sentence waits on synthesis, so the device voice covers it. Tested in Chromium: the model loads, the device voice reads meanwhile, then the natural audio plays.
Basis: recorded (owner's request, 2026-11-27).

### D-104: The chat opens inside the map window; the embedded chat has no Ask button (2026-11-27, accepted)
Decision: Ask (header button, tab) no longer goes to `ask.html`. It opens the same chat screen as a panel in the map page: on desktop and tablet (900 px and wider) it is a 400 px column on the right of the map while the places panel stays on the left (the owner's change, same day); on a phone it is a full-screen layer. The chat design is unchanged. The embedded copy has no top bar and no tab bar, so there is no Ask button inside it; it keeps its own header with Settings and Close. "Show on map" and "Route here" keep the chat open on desktop (the place card and route steps show in the left panel beside it) and close it on a phone, where it would cover them. Close or Escape returns focus to the control that opened it, and the conversation is kept until the page closes. `ask.html` stays as the fallback.
Why: the owner did not want people redirected to another page; keeping the chat and the map in one window lets "Show on map" and "Route here" act on the live map. The prototype (`docs/prototypes/chat/chat-in-map.html`) was shown and approved first; the owner asked that the chat window not contain the Ask button.
Alternatives: an iframe of `ask.html` (two copies of the page, events would need messaging, double scroll); a bottom sheet on desktop (hides the map); the chat replacing the places column (first version, changed because people want the place details and the chat side by side).
Costs / revisit if: each map page grows by about 160 KB (the chat scripts and styles; the chat data files still load only on the first Ask); a place that is not on the map (an event without a point) still follows the link, as before. Revisit if the page size matters on slow connections (then load the chat code on first Ask).
Basis: recorded (owner's request and approval, 2026-11-27).

### D-103: The code is MIT-licensed; the GPL part stays a separate, labelled file (2026-11-26, proposed, owner asked me to choose)
Decision: add `LICENSE` (MIT, Copyright (c) 2026 Mariam Zenaishvili) for the code, and say plainly that data keeps each source's licence and the third-party files keep theirs. `data/map/tts/kokoro-worker.js` contains eSpeak NG (GPL-3.0-or-later), so it is labelled GPL in `data/map/tts/NOTICE.md` with the GPL text, the source links and the build recipe (`scripts/tts_worker/`). The page loads it as a separate Web Worker file and only exchanges messages with it, so the page code is not combined into it.
Why: MIT is the simplest permissive licence, matches the dependencies (Apache-2.0, MIT) and lets other researchers reuse the code, which suits a research and civic project. Making the whole repo GPL would force every reuser into GPL for the sake of one optional voice file. Dropping Kokoro to avoid GPL would lose the voice the owner chose; Piper uses the same eSpeak NG, so it would not help.
Alternatives: Apache-2.0 for the code (adds a patent grant, longer text); GPL-3.0 for everything (strongest sharing, but blocks reuse); no licence (what we had: others legally cannot reuse the code).
Costs / revisit if: a lawyer may read "aggregation" differently; the copyright line assumes the owner holds the rights, so check the university's rules on research software before the repo is published beyond this project. Revisit if a voice without GPL parts reaches the same quality (then the GPL file can go).
Basis: inferred from the licences of the dependencies; owner delegated the choice (2026-11-26); not legal advice.

### D-102: Spoken route directions, with the Kokoro natural voice and the device voice as the fallback (2026-11-26, proposed; owner chose the voice 2026-11-26)
Decision: while following a route the page can read each step aloud. **Voice is off by default** (a switch with the words "Voice on/off", plus Repeat, Speed Slow/Normal/Fast, and a "Natural voice" switch). The step is said when it starts ("Route started. ..."), a heads-up comes about 100 ft before it ends ("In 100 feet, turn right onto ..."), and arrival is said. The wording is one short function (`AtlasVoice.words` in `src/atlas/web/map/voice.js`): distance first, brackets and semicolons turned into short sentences, same facts as the written step. Two engines: the device voice (`speechSynthesis`, nothing to download) and the **natural voice, Kokoro-82M int8 (about 92 MB) running in a Web Worker in the page**, loaded only when the person turns it on and then kept in the browser so it works offline. Every file comes from this site (`data/map/tts/`); no request goes anywhere else. If the natural voice is off, still loading, or fails, the device voice speaks, so a step is never silent. Every spoken line is also the written step on screen. With Voice on, the live region does not repeat the line (a screen reader would say it twice); with Voice off nothing changes.
Why: the owner asked for spoken directions with the most natural voice possible, free. Listening to the same six lines in nine voices (3 device, 3 Piper, 3 Kokoro) she chose Kokoro. Kokoro is the best-sounding open voice in reports, Apache-2.0, and runs with plain WebAssembly (no WebGPU), so GitHub Pages can serve it. The device voice as default means no download for people who do not want it.
Alternatives: Piper (63 MB, about 5 times faster, flatter); only the device voice (on iPhone Safari only preinstalled voices, quality varies); pre-recorded clips (cannot say street names); a cloud voice (paid, sends the route off the phone: rejected by the free and privacy rules).
Costs / revisit if: 92 MB model plus 11 MB runtime in git forever (commit once, never change; Pages serves it, each visitor who opts in downloads it once); reports of memory trouble for Kokoro on iPhone Safari are not tested on a real phone yet; on a mid-range phone the first sentence may take seconds (the device voice covers the wait); the eSpeak NG phonemizer inside Kokoro's worker file is GPL-3.0, so that one file is GPL and the rest of the repo is MIT (see D-103). Revisit if a real iPhone cannot run it: switch the natural voice to Piper (same interface).
Basis: recorded (owner choice 2026-11-26; research and samples in the session notes; tests in `tests/test_voice_ui.py`, `tests/js/voice.test.js`).

### D-101: A sun and moon button replaces Settings on the map; the chat keeps Settings and gains the button (2026-11-25, accepted)
Decision: the map's phone app bar and desktop top bar have one sliding switch with a sun on the left and a moon on the right (on = Dark; `role="switch"`, name "Dark theme", 44 px high, changed on 2026-11-25 from a plain moon/sun icon button at the owner's request). The map's Settings sheet is removed because it held only Appearance. The chat page keeps its Settings button (answer mode, text size, plain language, My needs) and also gets the button, in its header and in the desktop top bar. The button is part of the foundation (`ui.theme_toggle()`, wired in `foundation.js`), so every page that uses the top bar gets it, and it stays in step with the Appearance radios.
Why: the owner asked for it: one tap instead of Settings, then Appearance, then a choice. The map had nothing else in Settings.
Alternatives: remove Settings from the chat as well (would hide answer mode and text size); keep both on the map.
Costs / revisit if: the chat header has one more 44 px button on a 320 px screen (checked at 375); text size has no setting on the map.
Basis: recorded (owner request, 2026-11-25).

### D-100: The report form is on the chat page too; Copy link is one tap on the place card (2026-11-24, accepted)
Decision: the chat page includes the Rate or report form (same files as the map: `report.js`, `report.css`), so the Report tab, the Report button on an answer and "Report what you know" open it instead of the GitHub link. The assistant hands its places (from its own data files) to the form through `AtlasReport.setPlaces`; a problem with an answer is a whole-map report with the question in the comment; the tab bar stays usable while the form is open (`data-rp-inert` names what is frozen). The map's place card has an icon button "Copy link to <place>" (one tap, 44 px) that copies `?region=<city>#place=<id>`. Chat follow-up chips use the 16 px body size and a phone number is offered once per answer.
Why: the final review (task 8 took two taps; the Report tab behaved differently on two pages; chips were 14 px; the same phone number appeared twice).
Alternatives: keep the GitHub fallback on the chat page.
Costs / revisit if: the chat page grows by about 60 KB; the form needs the same Supabase setup as the map.
Basis: recorded (final review list).

### D-99: Leaflet is vendored, no script or style comes from another host (2026-11-24, accepted)
Decision: Leaflet 1.9.4 (BSD 2-Clause) and Leaflet.markercluster 1.5.3 (MIT) live in `src/atlas/web/vendor/leaflet/` with their licences and a README; `atlas.leaflet.head()` puts them inline in the map page and in the legacy page. The pages no longer request anything from `unpkg.com`; the browser contacts only the page's own host, the USGS basemap and, when someone sends or deletes a report, Supabase. Tests no longer download Leaflet. The two images Leaflet's stylesheet names (layer control, default markers) are not used and not copied.
Why: privacy rule and the ux_brief checklist (no scripts from another host); it also removes a point of failure and lets the tests run offline.
Alternatives: link the files from `data/map/vendor/` (cached across pages, but another set of committed files); keep unpkg with an integrity hash.
Costs / revisit if: each map page grows by about 200 KB (about 55 KB gzipped); update by replacing the four files and the versions in the README.
Basis: recorded (privacy rule; final review problem 1).

### D-92: Hard-coded city names removed where they could be tested; the rest is listed (2026-11-24, accepted)
Decision: the map page, the chat page and the report form no longer write city names or centres into their code: they read the catalog (`atlas.regions.catalog()`, built from `config/regions.yaml`). `ROUTING_REGIONS = ["oxford"]` stays the single source for routes and `RATING_REGIONS` (report form) the single source for ratings. Left alone because the pipeline cannot be run here (needs `data/processed`): `export_map.py` lines about trail features, the gazetteer, the per-city select and "Cincinnati and Oxford" title, the GTFS feed choice and Oxford-only event and restaurant rules; `fusion.py` `PAIRS` (DC-only functions, not a label); `report_ui.py` whole-map region (legacy form; the new form sends the region). `test_no_city_names_are_written_into_the_map_files` keeps the new files clean.
Why: the owner wants the region as a variable; changing untested pipeline code risks silent output changes.
Alternatives: refactor export_map.py blind.
Costs / revisit if: adding a city still needs a `gtfs_source` key and a look at `export_map.py`; do that with the data present.
Basis: recorded (B4 brief, region DECISIONS).

### D-91: The assistant always says which city it answers about, and looks elsewhere when the city has nothing (2026-11-24, accepted)
Decision: a plain line under the chat title, not a control: "Answering for Oxford" (the city chosen on the map: `?region=` first, then `atlas-region`; before any choice "Answering for Cincinnati and Oxford"), and "Showing Cincinnati for this question" when the answer's places are in another city. The saved city never changes. The guided engine answers for the chosen city first; if that gives "I don't know", no data or out of area, it tries the same question without the city, so a place named in another city is found. The greeting names the city.
Why: owner answer to the Ask city question; the same question has different answers in different cities.
Alternatives: only inside each answer; a tappable line (needs a taller header).
Costs / revisit if: the frame's sentence "Findlay Market is in Cincinnati, so I looked there." is not spoken, only the line shows it; the local-model engine is not given the retry.
Basis: recorded (CHOSEN_DESIGN.md follow-up 9, region frames).

### D-90: Saved places keep {id, region}; shared links carry ?region= and a way back (2026-11-24, accepted)
Decision: `atlas-favs-v2` holds `[{id, region}]`; `atlas-favs` keeps the plain ids for the old page; old lists are migrated by looking each id up as its city loads. Saved shows a city tag, "N saved places in K cities", a "Show only <city>" chip and "N saved in another city are hidden"; opening a place from another city switches to that city. Copy link builds `?region=<city>#place=<id>`; opening a link in a different city shows "This link is in Cincinnati." with Back to Oxford; a link does not change the saved choice. Old links without a region open the place if its data is in the page.
Why: D-V2D-8 and D-V2D-10; saved places are personal and must survive a city switch.
Alternatives: Saved for the current city only.
Costs / revisit if: restore links carry ids only (cities are looked up on the device).
Basis: recorded (region DECISIONS).

### D-89: Limited cities say "Less data here" and drop what they cannot do (2026-11-24, accepted)
Decision: DC and Dayton are "Limited data" cities (Baltimore is hidden because it has no cards). The start view shows "Less data here. Places only. Ratings not open yet." (dismiss is remembered per city), a place card says "No rating yet. No route yet." and has no Route here, and the report form has no Rate part (problems still send the city). The coverage line is built from flags: Cincinnati "Places, ratings", Oxford "Places, routes, ratings", DC "Places and curb ramps", Dayton "Places only"; Cincinnati becomes "Places, routes, ratings" by itself if `ROUTING_REGIONS` gains it. DC and Dayton have no mapped places yet (`has_detail` false), so their map is empty and says so.
Why: owner answers (follow-ups 9 and 10); `ratings.sql` accepts only cincinnati and oxford.
Alternatives: disabled stars; hiding Report.
Costs / revisit if: a limited city gets an `<id>_atlas.geojson` file: the page fetches it on demand.
Basis: recorded (CHOSEN_DESIGN.md, region frames, code read).

### D-88: The closest city is found on the device with the grown box; ties go to the smaller distance over buffer (2026-11-24, accepted)
Decision: a position is covered by a region when it is inside the region's bounding box grown by `buffer_km` (`config/regions.yaml` now has `center`, `bbox`, `zoom`, `short`, `tier`). If several cover it, the smallest (km to the centre / buffer_km) wins, not the plain nearest centre, because Hamilton, Ohio is closer to Oxford's centre but well inside Cincinnati's area. Python (`atlas.regions.closest`) and JavaScript (`web/map/region.js`) share ten golden cases (`tests/js/regions_golden.json`). The position is compared on the device and never sent.
Why: the owner's privacy rule and D-V2D-3; the plain rule gave a wrong city for a whole suburb.
Alternatives: ask a server (breaks the privacy rule).
Costs / revisit if: boxes are rectangles: a corner can be covered by two cities.
Basis: recorded (owner rule) plus a tested deviation from the first idea.

### D-87: One map page, the city is a variable; link, saved choice, closest city, Choose a city (2026-11-24, accepted)
Decision: the city switcher changes the region in place (map recentres, search and results scope change, the old map stays until the new data is ready: Loading, Showing, or Could not load with Try again; an open search keeps its words and has a link back). Order at first open: `?region=` (this visit only), then the choice saved in `atlas-region`, then the closest covered city (asked once: "You seem to be in Oxford. Use Oxford?" with Choose another), then the Choose a city list (outside the areas, location off or denied). Picking in the switcher saves the choice and updates the address. The control is the city name with a chevron in the Map app bar (phone: bottom sheet, desktop: dropdown); `atlas:region-changed {region}` is fired and `window.atlasRegion()` returns the city. Near me asks before switching ("You are far from Oxford. Switch to Cincinnati?", or "You are outside our cities.").
Why: owner's rule: the region is a variable and a shared link wins.
Alternatives: one page per city (the old select), silent use of the closest city.
Costs / revisit if: the first-open prompt asks for the position at page load; a city whose data is not in the page is fetched as `<id>_atlas.geojson`.
Basis: recorded (B4 brief, region DECISIONS D-V2D-1 to 13).

### D-86: Settings keeps its content, gains Appearance, and My needs uses the foundation sheet (2026-11-24, accepted)
Decision: Settings opens a panel under the header (at most 60 percent of the screen, scrolls inside itself, never squeezes the list below 56 px): How I answer, Text size, Appearance (Light or Dark through `atlasTheme`, Light default, native radios named `atlas-theme`), Plain language, Use my location, My needs, What can I ask?, Clear conversation. The cog is 44 px; the word Settings is visible on desktop and is the accessible name on phones. My needs (three optional questions, saved on the device) is the foundation's modal sheet with focus trap and inert page. Clear conversation shows the empty-history state.
Why: CHOSEN_DESIGN.md follow-up 2 and the settings frames; reuse of B0 for the dialog.
Alternatives: a native `<dialog>` as the old page used (a second dialog mechanism).
Costs / revisit if: the sheet is a bottom sheet, the frames also draw a bottom sheet, so no difference; the Ask city line is B4.
Basis: recorded (design/chat frames and DECISIONS.md, local-only).

### D-85: The compose area never moves under a finger; the screen fits the visible viewport (2026-11-24, accepted)
Decision: one field with Speak, Add photo and Send inside it (variant A, about 12 percent of an 812 px phone); no quick chips in the compose area (they live in the list). Hints and short messages float above the compose area instead of pushing it. The shell is `position: fixed` with `height: var(--app-h, 100dvh)`, where `--app-h` and `--app-top` follow `visualViewport` (resize and scroll), so the compose area stays above the on-screen keyboard; the tab bar hides while the keyboard is open; the bottom padding uses `env(safe-area-inset-bottom)`. Landscape on a phone is two columns (list left, compose right) with the tabs as a left rail. At 188 px (200 percent zoom) tab labels and the title become screen-reader only and nothing scrolls sideways.
Why: the first browser test lost a tap because a hint pushed the mic button away on focus. The frames' keyboard view was a drawing, so the real `visualViewport` behaviour needs an iPhone.
Alternatives: always-visible hint line (costs 7 percent of the height).
Costs / revisit if: not verified on a real iPhone or Android keyboard (`interactive-widget=resizes-content` is also set).
Basis: recorded (frames) plus measured here in Chromium.

### D-84: Voice: tap to start, tap Stop, 60 seconds, restart after 350 ms, never auto-send, never lose words (2026-11-24, accepted)
Decision: `web/chat/speech.js` wraps the browser's recognition. States: idle, recording, 10 seconds left, restarting, processing, transcript, limit reached, mic denied (and unavailable). When the browser ends recognition at a pause the controller keeps the words and starts again after 350 ms (gives up and shows the transcript after four instant restarts or a network error). The text box is read-only only while listening; Stop exists only in the voice bar; Add more continues from the edited text; Clear empties it. Nothing is sent until Send. The counter is `aria-hidden` and the live region speaks only state changes. The idle hint ("Your browser may send your voice to its maker") shows when the mic gets focus and before the first start.
Why: CHOSEN_DESIGN.md and the voice frames; speech engines end at pauses and would otherwise drop words.
Alternatives: continuous recognition (inconsistent across browsers).
Costs / revisit if: tested only with a fake engine and a fake clock; real iPhone Safari behaviour (restart, permission prompt) needs a phone.
Basis: recorded (frames, brief).

### D-83: Short answers: one sentence, a confidence line, the nearest confirmed place leads, three follow-ups (2026-11-24, accepted)
Decision: the composer (Python and its JavaScript port, same golden tests) now post-processes every answer: the headline is one sentence of 25 words or fewer (unknown, no-data and out-of-area answers may be two short sentences within 25 words); the rest moves to the front of the details behind More, nothing is dropped. Every card has a confidence line (Confirmed with source and month when a recent positive fact exists; Old record; Reported; Not known with the reason; Computed for routes; Guide for non-data answers) and the answer has one. The nearest Confirmed card leads (`card.lead`), closer old or unknown ones get a note ("Closer, but the restroom record is from 2016 and may be out of date."). Exactly three follow-up chips (28 characters or fewer, each planned by the real planner in a test, never repeating the need just answered). The local-model prompt states the same rules and its output goes through the same limits. Events: `card.confidence`, `card.lead`, `followups`, `meta.confidence`.
Why: the owner chose short answer B and compose A; 63 of 90 golden answers were over 25 words before.
Alternatives: only a prompt instruction (not enforceable, model-dependent).
Costs / revisit if: undated facts (most OpenStreetMap restroom facts) show "Reported", never "Confirmed", so many OSM-only answers keep the old "closest I found" wording; two-sentence list and event templates became one sentence joined by a semicolon; the model path is covered by a fake-composer unit test, not by Ollama.
Basis: recorded (CHOSEN_DESIGN.md, brief). Source: `tests/test_assistant_short_answers.py` (about 149 real questions).

### D-82: The chat screen is a new page on the B0 foundation; the old page stays behind legacy=True (2026-11-24, accepted)
Decision: `atlas.assistant.page.build()` and `build_standalone()` now build the new chat screen (`web/chat/chat.js`, `speech.js`, `chat.css` on the foundation, with the existing engine modules); `legacy=True` builds the old page, which the legacy map's panel still uses. The old page's tests run with `legacy=True`; the new screen has `tests/test_chat_app.py`. The Ask tab and the map's Ask button open `ask.html`. On the chat page the Report tab follows its link to the GitHub form and "Report a problem" fires `atlas:open-report` (no listener on this page yet). Pages under `data/map/` are not regenerated by this branch.
Why: B1 and B2 did the same for the map and the report form; the frames are a new layout, not a restyle.
Alternatives: edit `chat.js` in place (the legacy panel on the old map page would change under it).
Costs / revisit if: two chat UIs exist until the integration; the desktop frames put the chat beside the map, but this page has no map, so on desktop the chat is a centred 760 px column.
Basis: recorded (B3 brief).

### D-81: "My ratings and reports on this device" is built, from local ids only (2026-11-24, accepted)
Decision: at send time the form saves the report id, its code and what was sent in `atlas-my-reports` (and the rating in `atlas-rated-<place>`, the key the old page used). The list shows ratings with Change and problems with Delete (the existing `delete_problem_report`, both ids). A rating cannot be deleted (no SQL function for it). The list says it is only on this device and cannot show the team's status.
Why: the owner's decision was "include" (CHOSEN_DESIGN.md); the cost is a local list and the existing delete function.
Alternatives: a server-side list (needs accounts or a read function, which would expose reports).
Costs / revisit if: clearing browser data empties the list while reports stay up to 24 months; the 24-month purge function exists in `problem_reports.sql` but is not scheduled (owner to run or schedule it).
Basis: recorded ([design/CHOSEN_DESIGN.md](design/CHOSEN_DESIGN.md), local-only; D-V2B-7 and D-V2B-20).

### D-80: The privacy line says what is stored, and a test holds the code to it (2026-11-24, accepted)
Decision: "No name needed. We keep your report, device type and page address." with a What we keep sheet. `tests/test_report_form.py` checks that the problem call sends exactly the twelve parameters `submit_problem_report` takes (report id, device code, category, text, place id and name, region, contact, photo, page address without the part after #, user agent, the robot-trap field) and nothing else; the rating call sends exactly the eleven of `submit_rating`. "No IP address in our tables" is true of our tables; Supabase may log requests (not checked).
Why: "Anonymous" over-promised (improvement_plan 3.6, audit A14); a claim about what is kept must fail a test when the code changes.
Alternatives: wording only, no test.
Costs / revisit if: new fields need the sheet, the line and the test changed together; retention for ratings is not promised (no purge in `ratings.sql`).
Basis: recorded (code read, tests).

### D-79: Ratings only where the database accepts them (2026-11-24, accepted)
Decision: the stars and Rate more appear only for places in cincinnati and oxford (`ratings.sql` has `check region in (...)`; the owner decided on 2026-11-24 not to widen it). In other cities the form says "Ratings are not open for <city> yet. You can still report a problem." and sends the problem with that region. A whole-map report sends the region the map is showing (`window.atlasRegion()`, B4 makes it dynamic), never null.
Why: a rating for Dayton or DC would be refused by the database after the person did the work.
Alternatives: show stars and fail on send (bad); widen the check (owner said not yet).
Costs / revisit if: widening the SQL check and the `RATING_REGIONS` list in `report.js` (a test compares the two lists).
Basis: recorded (CHOSEN_DESIGN.md follow-up 6).

### D-78: Rating and problem are two separate calls; what saved is never sent again (2026-11-24, accepted)
Decision: Send both calls `submit_rating` then `submit_problem_report`. If one fails the screen keeps both answers and says which part saved ("Rating saved. Problem not sent. Try again."); the next try sends only the part that did not save. The problem keeps one report id from the first try until it is sent, so a retry can never be stored twice; an id already in "my reports" shows "Already sent. Your code is X." as information. Photos go only with a problem; the chip name becomes the text when nothing is typed, and a comment under 5 characters is prefixed with the chip so the database accepts it. Limit messages: 40 ratings a day, 10 problems a day, 200 an hour.
Why: D-V2B-12 to 17; no SQL change.
Alternatives: one combined function (SQL change).
Costs / revisit if: the same comment is stored in both tables when both are sent; the photo is not kept if the form is closed.
Basis: recorded (design/report/DECISIONS.md, local-only).

### D-77: Rate or report is one overlay in its own files, hooked into the map page in one place (2026-11-24, accepted)
Decision: `src/atlas/report_form.py` with `web/report/report.js` and `report.css`, built on the B0 foundation. It listens for `atlas:open-report {placeId, region}` (place card Report button, details, Report tab, desktop button) and closes on `atlas:open-saved` and `atlas:open-ask`. On phone it covers the map above the tab bar; on desktop it is a 560 px dialog. The old `report_ui.py` is untouched and still serves the legacy page. The one hook in the map page is a block in `map_app.py` that adds the CSS, the public settings, `window.atlasRegion()` and the script; `window.AtlasMap` also exports `map` for it.
Why: B1 and B2 run in parallel and must not edit each other's files; events are the contract (D-70).
Alternatives: edit `map.js` to open the form itself (couples the two builds).
Costs / revisit if: until I1 the old `report_ui.py` and the new form both exist.
Basis: recorded (B2 brief).

### D-76: Desktop gets an in-panel Back button; the phone keeps the app-bar one (2026-11-24, accepted)
Decision: the new map app shows Back in the panel on desktop (the phone app bar is hidden there) and in the app bar on phone. Search, results, card, details, route and Saved are one history, so Back always returns to the step before.
Why: the first browser test found no way back on desktop (the frames draw the app bar only on phone). Found by the keyboard-only test.
Alternatives: browser Back only (no history entries, loses the place); an X on every screen.
Costs / revisit if: the frames show no desktop Back, so this is an addition to confirm.
Basis: inferred (frames silent; confirm).

### D-75: Saved places keep a snapshot and flag changes; restore link in the URL fragment (2026-11-24, accepted)
Decision: saving stores the link id in `atlas-favs` (same key as the old page) plus a snapshot (name, rating, key facts) in `atlas-fav-snap`. A saved place whose rating or key facts changed, or that left the data, is listed under "Needs a look" with the reason. "Copy restore link" builds `#saved=id1,id2` (a fragment never reaches a server); restore offers Add to my list or Replace my list. Safari gets the 7-day warning; blocked storage gets a banner.
Why: the frames show "Needs a look" and the restore flow; the data has no opening-hours history, so only rating and key-fact changes can be detected honestly ("Hours changed" and "Closed" from the frames are not built).
Alternatives: a server-side list (needs accounts, breaks the device-only rule).
Costs / revisit if: snapshots grow with the list (a few hundred bytes per place); hours-change and closed notices need a fact history from the pipeline.
Basis: recorded ([design/CHOSEN_DESIGN.md](design/CHOSEN_DESIGN.md), local-only) for the screens; inferred for what counts as a change (confirm).

### D-74: "Open now" uses only hours it can read; unknown is never "open" (2026-11-24, accepted)
Decision: the Open now tile and the search rank places whose OSM-style hours (`Mo-Fr 09:00-17:00; Sa 10:00-14:00`, `24/7`) parse and match the current time on this device. Any hours text it cannot parse, and any day no rule covers, count as not known, not as open or closed.
Why: showing a closed place as open is worse than showing fewer places; no manual checking is possible. Never guess.
Alternatives: a full opening_hours library (large, third-party); drop the tile (the frames draw it).
Costs / revisit if: places with unusual hours never appear under Open now; time zone is the device's.
Basis: recorded (no manual checking rule); inferred for the wording (confirm).

### D-73: Live navigation: graph route in a worker, saved route as fallback, watch location only while following (2026-11-24, accepted)
Decision: Route here computes a step-free route with the existing walking graph in a Web Worker (`routing.js`, `directions.js`); where the graph file is missing it uses the place's saved route and places step boundaries by the feet written in each step. Start begins `watchPosition` and compass listening; position, heading and the route never leave the device. States: locating, rough (over 50 m: the arrow is hidden), denied (steps by hand), no signal (keeps watching; recovers by itself), no compass (arrow follows walking direction), iPhone compass permission from a tap, map not following after a pan, stopped, stopped after 5 min, arrived (within 25 m). Watching stops on Stop, on arrival, after 5 min without a touch, and while the page is hidden. Off the route by over 45 m twice, at most every 15 s, re-routes. Steps are text only (spoken turns are not in version 1).
Why: D-49 to D-56 and the chosen frames; battery and privacy; transient position errors are normal and must not end the session.
Alternatives: a hosted routing API (paid, sends location away); stop on the first position error (loses the session).
Costs / revisit if: the real-phone behaviour of the compass and of locking the screen is not tested here (needs an iPhone 16 Pro and an Android phone); Cincinnati has no graph (ROUTING_REGIONS is Oxford only), so its places show a Google Maps link instead of Route here.
Basis: recorded (CHOSEN_DESIGN.md and the nav frames, local-only).

### D-72: The new map app replaces the page template; the old one stays behind legacy=True (2026-11-24, accepted)
Decision: `atlas.map_app` builds the map page on the B0 foundation (`web/map/map.css`, `map.js`, `nav.js`). `map_viewer.render()` returns it by default; `render(..., legacy=True)` returns the old list-first template, kept unused until the integration so nothing is lost. The embedded report form and assistant panel are not in the new page: the Report and Ask tabs fire `atlas:open-report` and `atlas:open-ask`, and follow their `href` (the GitHub report form, `ask.html`) when nothing listens. `nav` and `switch` arguments are ignored (the city switcher is B4). Pages under `data/map/` are not regenerated by this branch.
Why: the owner chose a new app over a retrofit; two layouts (sidebar list and search-first sheet) in one 1,000-line template would fight each other.
Alternatives: retrofit in place; build only a smaller slice first.
Costs / revisit if: until I1 merges B2 and B3 the new page has no in-app report form or chat; `make map` now writes the new page.
Basis: recorded (owner's answers in the B1 session).

### D-71: Foundation checks run in a real browser on a generated components page (2026-11-24, accepted)
Decision: `src/atlas/ui_checks.py` builds `build/ui_components/components.html` (git-ignored, never shipped) and measures it in Chromium at 375 and 1280 px in Light and Dark: text 4.5:1, control borders, icons and focus rings 3:1, targets 44 px, accessible names, no external request, no horizontal scroll, plus axe when installed. It is part of the test run (`tests/test_ui_foundation.py`).
Why: the owner wants accessibility measured, not asserted (UX brief, D-63). Reading computed colours tests the real CSS, including the dark theme.
Alternatives: reusing the design worktree's contrast script (local only, tokens not code); checking tokens in Python alone (misses overrides such as the app-bar rule, found here).
Costs / revisit if: needs Playwright and Chromium (already used by the assistant tests); disabled controls are exempt from contrast as WCAG allows.
Basis: recorded (B0 brief). Source: [ui_components.md](ui_components.md).

### D-70: Event contracts connect the area builds without shared files (2026-11-24, accepted)
Decision: five events on `document` (`atlas:open-report`, `atlas:open-saved`, `atlas:open-ask`, `atlas:region-changed`, `atlas:theme-changed`) with fixed payloads, fired from `data-atlas-emit` markup or `atlas.emit`, with a built-in no-op listener and a link `href` fallback when nobody listens.
Why: B1 to B4 are built in parallel and must not edit each other's files; the Report tab needs to open B2's form before B2 exists.
Alternatives: a shared router module (one file everyone edits); direct function calls (load-order coupling).
Costs / revisit if: events are untyped, so payloads are documented in docs/ui_components.md and tested; add names only through B0.
Basis: recorded (B0 brief).

### D-69: Light default, user-chosen Dark, stored on the device, applied before first paint (2026-11-24, accepted)
Decision: `<html data-theme>` is `light` unless the device holds `atlas.theme=dark`; the app ignores `prefers-color-scheme`. `window.atlasTheme.get()/.set()`; a script in `<head>` applies it before paint. The map colours and the USGS basemap stay light in dark mode.
Why: the owner's answer on the board ("default light, option to make it dark"); supersedes D-31 (light only) and D-60's pending default. A pre-paint attribute avoids a flash; try/catch keeps it working when storage is blocked.
Alternatives: follow the system setting (owner declined); a cookie (needs the server).
Costs / revisit if: no system-follow option; add a third "Device setting" choice only if the owner asks.
Basis: recorded ([design/CHOSEN_DESIGN.md](design/CHOSEN_DESIGN.md) follow-up 2, local-only file).

### D-68: One foundation module, everything scoped under `.ax`, fonts and icons self-hosted (2026-11-24, accepted)
Decision: `src/atlas/ui_foundation.py` returns the Harbor tokens (light and dark), component CSS, the Lucide sprite and the JS; assets live in `src/atlas/web/foundation/` with the Figtree (SIL OFL) and Lucide (ISC) licences. All CSS needs a parent with class `ax`. The Partly accessible ring is the badge's text colour (`currentColor`), one ring colour everywhere.
Why: existing pages use bare variable names (`--line`, `--focus`) and classes, so unscoped tokens would restyle or break them; B1 to B3 need one source for look and icons; self-hosting means no third-party request at run time (privacy, offline).
Alternatives: copy the design board's `.sx` CSS into each page (drift); load Figtree from a CDN (third-party request).
Costs / revisit if: about 73 KB CSS with inlined fonts per page (use `css("fonts/")` to link the files instead); `sun`, `moon`, `copy`, `dots` icons are Lucide additions not drawn in the frames.
Basis: recorded (B0 brief). Source: [ui_components.md](ui_components.md).

### D-58: Style direction A Harbor chosen over B Signal and C Meadow (2026-11-24, accepted)
Decision: the owner chose A Harbor (teal, soft, Figtree, Lucide). All design frames (map, report, chat) read `docs/design/style/tokens/style-a-harbor.css` and `components.css` unchanged and add only layout rules built from tokens. Supersedes the recommendation of B in D-57.
Why: the owner's choice (no reason stated). Reusing the token files gives a later build the same look from the same files; no colour or icon is invented.
Alternatives: B Signal (recommended in D-57), C Meadow; copying and editing tokens per frame (drifts apart).
Costs / revisit if: B had the heaviest text for low vision; A passes all measured pairs but has no sunlight test. If the direction changes, rebuild with another token file (`lib.py` names the direction; chat re-copies `assets/tokens`).
Basis: recorded (owner's choice in the V2 briefs). Source: [design/map/DECISIONS.md](design/map/DECISIONS.md) V2A-1, [design/chat/DECISIONS.md](design/chat/DECISIONS.md) note 1.

### D-59: Report a problem is the fourth tab on phone and a top-bar button on desktop (2026-11-24, accepted)
Decision: the phone tab bar has four items: Map, Saved, Ask, Report (flag icon, accessible name "Report a problem"). On desktop it is a top-bar button next to Ask. The app bar has no Report button; Settings stays there. The place card and details view keep "Report a problem here", which prefills the place. This replaces the list-footer spot of D-52 and the idea of an app-bar button. Supersedes D-52 (and the "list footer stays as a second route" line in D-V2B-1; the list footer is dropped).
Why: the owner decided it. The tab bar is in the thumb zone, so one-handed outdoor use reaches it; reporting problems is the lab students' main task, so it deserves the same weight as Map and Saved; the bar is on every phone screen, so the spot is the same everywhere (checklist item 18, ux_brief 3.2.6); no floating button covers the map or legend.
Alternatives: app-bar button (top of screen, hard to reach); floating button (covers map and legend, audit A6); list footer only (not on every screen).
Costs / revisit if: four tabs are about 93 to 94 px wide at 375 px (all pass 44 px) but CHOSEN.md warned of a crowded bar; at 188 px (200 percent zoom) labels become hidden names. Test on a real phone. Map, report and chat frames must all use the same four-item bar.
Basis: recorded (owner's decision, V2A follow-up). Source: [design/map/DECISIONS.md](design/map/DECISIONS.md) V2A-2, [design/report/DECISIONS.md](design/report/DECISIONS.md) D-V2B-1, [design/chat/DECISIONS.md](design/chat/DECISIONS.md) note 3.

### D-60: Defaults assumed pending the owner's answer (2026-11-24, accepted by default; the dark mode part is superseded by D-69)
Decision: keep the word "Partly accessible"; dark mode is designed, light is the default; the USGS basemap stays light; Near me and Ask sit under the search; no seventh "Near me" tile because the button is already under the search. Dark mode designed supersedes the light-theme-only line of D-31 for design purposes; whether to ship it is still open (D-57).
Why: the owner did not answer style README questions 1 to 7; these are the defaults the style README and CHOSEN.md already drew.
Alternatives: other wording for partial (README lists them); dark basemap (not available).
Costs / revisit if: the owner answers differently; listed in the map `README.md` under "Assumed defaults".
Basis: inferred, to confirm. Source: [design/map/DECISIONS.md](design/map/DECISIONS.md) V2A-4; [design/style/README.md](design/style/README.md).

### D-61: The partial rating keeps its orange and gets a ring (2026-11-24, accepted)
Decision: `#E69F00` stays. On the map the pin keeps its 2.5 px dark edge and white halo (13:1 on the basemap, 7.95:1 against the fill); the badge and tile get a ring in the badge text colour (`--partial-fg`, 8.9:1 on white, 10.1:1 in dark mode). The chat frames use `--partial-ring` `#8A5300` (6.33:1) in light mode, none needed in dark (6.98:1), and `#B2C4CE` for the unknown grey tile in dark mode (2.59:1). Recommend moving `.badge.partial { border-color: var(--partial-fg) }` into the shared components in the foundation build. Settles the partial-colour open point in CHOSEN.md.
Why: the fill alone is 2.25:1 on white and 1.81:1 on the basemap, below 3:1. A ring needs no new colour, so the Okabe-Ito colour-blind-safe set stays. Text and symbol were never at risk.
Alternatives: a darker orange (breaks the colour family and the measured pin set); no ring (fails 3:1).
Costs / revisit if: the two ring colours (`--partial-fg` and `#8A5300`) should be unified in the foundation build.
Basis: recorded (measured in `contrast_map.csv`). Source: V2A-3, D-V2B-9, chat note 2.

### D-62: Three variants only for the place card, next-step banner, report steps and chat answer and compose (2026-11-24, accepted)
Decision: place card A List, B Rating first, C Sentence first; next-step banner A Card, B Filled, C Distance tile (state frames use A). Report main step A Steps, B One screen, C Sheet; success A Receipt, B Timeline, C Summary on the map. Chat short answer A plain card, B rating band, C big rating tile; compose A one field with icons (12 percent of height), B labelled actions (18 percent, clearest names, worst at 200 percent zoom), C big round mic plus pill (13 percent, for voice users). Everything else has one design. Where and Details are drawn in the A layout only.
Why: the owner asked for three variants of the most important components only; structure is fixed by CHOSEN.md, so variants differ in look or taps, not in the chosen structure. Report success B makes "Report another" primary (many lab reports in a row).
Alternatives: variants for every screen (too much to choose from).
Costs / revisit if: after the owner picks, the board session can drop the others.
Basis: recorded. Source: V2A-5, D-V2B-8, chat notes 5 and 6.

### D-63: Frames are generated by script and measured in a real browser (2026-11-24, accepted)
Decision: `build.py` generates every frame; `check.py` opens each in Chrome and measures target size, text contrast, names, overflow and external requests; `check_contrast.py` measures token pairs. Chat frames fill their window instead of fixed boxes (manifest gives the intended size); 200 percent zoom is shown as a 188 x 406 px viewport (compose area then takes 41 to 70 percent of the height).
Why: measured results instead of estimates; one generator keeps the frames consistent when a token or word changes; real dvh and zoom behaviour can be tested.
Alternatives: hand-made frames (drift).
Costs / revisit if: not covered: real screen readers, real phones, forced colours, sunlight.
Basis: inferred (owner asked for a measured self-check). Source: V2A-6, chat notes 9 and 10.

### D-64: Report form: text optional, two or three steps, no map pin (2026-11-24, accepted)
Decision: "What happened" is Optional; when empty the build sends the kind label (for example "Blocked, broken") as the text, because `supabase/problem_reports.sql` requires 5 to 1000 characters. From a place card the form has What, then Details (2 steps); from the Report tab it adds Where (search, Near me, "Not about one place") for 3 steps; cue "Step n of N" with a bar; one dialog on desktop. No free map pin.
Why: fewest taps, often outdoors with one hand; a prefilled place saves a screen; the table stores link_id, place_name and region only, with no latitude or longitude, so a pin would be thrown away.
Alternatives: relax the check to 0 (SQL change the owner must run); always 3 steps; add lat and lon columns (new privacy question, a pin can be a home address).
Costs / revisit if: the team sees only the kind for some reports; a problem not at a listed place (a broken kerb ramp mid-block) cannot be pinned.
Basis: recorded (SQL read) plus inferred. Source: D-V2B-2, D-V2B-3, D-V2B-4.

### D-65: Report wording says what the code does (2026-11-24, accepted)
Decision: privacy line "No name needed. We keep your report, device type and page address." plus a "What we keep" sheet (mentions the random device code, which makes Delete work). Offline says "Your text is saved on this device" with Try again, not "Reports send when you reconnect". Duplicate says "Already sent. Your code is X." as information, not an error. Errors: a summary at the top takes focus (tabindex -1) with links to each field; each field has its own message via aria-describedby (aria-invalid on text fields, a fieldset for choice groups); no role=alert on the summary, so it is read once.
Why: the code stores user agent, page address, a device code and optional contact, so "Anonymous" over-promises (improvement_plan 3.6, audit A14); it keeps a draft but never sends later by itself; a repeated report id is stored once; improvement_plan 3.7 found errors not tied to fields and a summary announced twice.
Alternatives: keep "Anonymous"; build send-when-online (needs a queue and online listener, out of scope).
Costs / revisit if: the "no IP address" claim holds for our table only (Supabase request logs not checked); retention of 24 months is still the owner's proposal to confirm (compliance.md section 4); an offline person must press Try again; the photo is lost if the form is closed.
Basis: recorded (code read). Source: D-V2B-5, D-V2B-6, D-V2B-10.

### D-66: "My reports on this device" list is optional and needs a small build (2026-11-24, accepted: owner chose include, built in B2, see D-81)
Decision: one frame draws the list (kind, place, date, code, Delete) with an "only on this device" note. It is not in the current system. Building it means saving the report id and device code in the browser at send time, then using the existing delete function.
Why: the code stores no ids and has no read function today; the cost is small, so drawing it lets the owner decide.
Alternatives: no list (people cannot find their code or delete later).
Costs / revisit if: no status column (the public key cannot read the team's status); clearing browser data empties the list while reports stay in the database for up to 24 months.
Basis: recorded (owner: optional, small build). Source: D-V2B-7.

### D-67: Chat frames: chips live in the list, one Stop, separate live regions (2026-11-24, accepted)
Decision: quick chips are removed from the compose area (the greeting offers questions and each answer ends with three follow-up chips); while recording the compose mic is dashed and named "Speak, listening now" and Stop lives only in the voice bar; the chat list is `role="log"` inside `<main>`, and state messages go to a separate polite region (the counter stays silent).
Why: the chip row cost 56 px and put the compose area at 19 percent, over the 18 percent cap (now 12 to 18 percent); two Stop buttons confused the focus order and CHOSEN.md keeps Stop in one place across Listening, Restarting and Processing; one live region for answers and one for short state text.
Alternatives: keep the chip row; one shared live region.
Costs / revisit if: testing shows people miss the greeting chips once the list scrolls.
Basis: inferred (needs confirming). Source: [design/chat/DECISIONS.md](design/chat/DECISIONS.md) notes 4, 7 and 8.

### D-57: Three style directions built; B Signal was recommended (2026-11-24, superseded by D-58: the owner chose A Harbor)
Decision: three directions were built as a style board ([design/style](design/style/index.html)): A Harbor (teal, soft, Figtree, Lucide), B Signal (ink, bold, Atkinson Hyperlegible, Tabler), C Meadow (green, pill shapes, Lexend, Phosphor). Each has light and dark tokens in its own CSS file. Recommendation: B, then C, then A. The structure is the one in `prototypes/CHOSEN.md`; only the look differs.
Why: the audience is outdoors on phones, many with low vision or tremor; B has the heaviest text and borders, solid badges and a font built for low vision (Braille Institute page read). All 240 colour pairs (text 4.5:1, controls 3:1) pass in all three, light and dark, computed by `palettes.py`. Fonts are SIL OFL and icons ISC or MIT, all self-hosted and inlined, so the page makes no outside requests (privacy rule).
Alternatives: keep the grey minimal look (the owner no longer wants it as the target); a dark basemap (not available: the USGS basemap stays light, so pins use fixed colours with a dark outline and white halo in both modes).
Costs / revisit if: dark mode was ruled out for v1 (Q13) but is designed here and passes, the owner decides whether to ship it; the pattern research (bottom sheets, floating search, status badges) is *assumed*, one source did not load; no screen reader, real phone or sunlight test yet; Lexend is wide, long place names need a check.
Basis: recorded (owner's V1 request); measurements are computed, pattern claims assumed.
Status: the recommendation of B was not taken; the owner chose A Harbor (D-58). The measurements and the three token sets stay valid.

### D-49: Live location uses the bottom card (2A.1 option A) (2026-11-24, accepted)
Decision: follow-me dot, accuracy ring and next step use the bottom card layout; Stop is kept visible above notices; stop after 5 minutes without moving; Previous and Next step always shown; 50 m rough limit.
Why: dot and next step are on screen together and every control is in the thumb zone; one reading order. Recommended by the prototype README ([prototypes/map/README.md](prototypes/map/README.md)); the open questions took their stated defaults.
Alternatives: B top banner (text far from the thumb, hides map), C text-first (least map).
Costs / revisit if: a long notice pushes lower controls to the screen edge; thresholds are untuned; needs an iPhone and an Android test before building.
Basis: recorded (README recommendation, owner acceptance in session V0); defaults taken, not stated by the owner. See [prototypes/CHOSEN.md](prototypes/CHOSEN.md).

### D-50: Search-first map uses tiles with a chip row above results (2A.2 option B) (2026-11-24, accepted)
Decision: six large tiles (Near me is one) in the list; chip row above results; C's "Search this area" and distance choice come later; half-mile default radius; empty sheet half height on phone.
Why: all choices visible at 375 px, big low targets, shorter header. README recommendation.
Alternatives: A chips (half hidden), C near me first (better for nearby, taken later as refinements).
Costs / revisit if: the half-height sheet makes the map small on first open; half a mile may be too far for a wheelchair user.
Basis: recorded (README, owner acceptance); radius is a default, not measured.

### D-51: Details panel uses inline More details (2A.3 option A) (2026-11-24, accepted)
Decision: first layer then an inline More details; step line rule parking, else step, else Not known; no extra confidence word beyond the rating; steps shown in full.
Why: one tap, nothing replaced, state announced. README recommendation.
Alternatives: B drill-in (hides the map), C sentence first (380 characters, extra tap).
Costs / revisit if: screen-reader users find C's sentence useful; long routes may need a collapsed list.
Basis: recorded (README, owner acceptance); defaults taken.

### D-52: Report a problem sits in the list footer, a default to confirm (2026-11-24, superseded by D-59)
Decision: keep Report a problem in the list footer on phone and in the header on desktop, as in the prototypes.
Why: the floating button covered the map and collided with the legend (audit A6). It is the prototype default.
Alternatives: floating button; one fixed place on every screen (checklist item 18), which the prototypes do not yet meet.
Costs / revisit if: it is harder to find on a phone; the V2 designs should try a fixed entry on every screen and show the owner.
Basis: inferred (README open question B, default taken); the owner then decided differently in D-59 (a fourth tab on phone, a top-bar button on desktop).
Status: superseded by D-59; the list footer is no longer the place for Report a problem.

### D-53: Favourites use the Saved tab and page with C's Edit list (2B option A) (2026-11-24, accepted)
Decision: bottom tab Saved (n) and a Saved page; name "Saved places"; device snapshot; all change notices; redirect table and one small shared index in the release; no file download; assistant may read the list on the device; link warning as a private note.
Why: only A puts the way back in the thumb zone on every screen, and the restore link needs a plain landing page. README recommendation; open questions took the recommended answers.
Alternatives: B sheet over the map (fallback if the 56 px tab bar is too crowded), C text-first (Saved feels buried).
Costs / revisit if: the tab bar crowds the map on a real phone; the redirect table and shared index change the export (data_dictionary.md); Safari 7-day storage limit.
Basis: recorded (README, owner acceptance). Confirms D-93 to D-95, D-43 and D-44 (favourites).

### D-54: Settings cogwheel and short chat answer shape A (2C.1, 2C.2) (2026-11-24, accepted)
Decision: own-drawn cogwheel, 44 px; chat answer is a sentence, one card, More, three chips; confidence line always shown; the nearest confirmed fresh place leads. C is the fallback.
Why: standard symbol with no licence to carry; 344 to 410 characters against 612 to 943; reuses the place card. Q7 default.
Alternatives: Lucide or Feather gear; B fact list (breaks one system); C sentence only.
Costs / revisit if: the visual design adopts an icon set that has a gear (use that one); confidence line departs from the Q12 quiet default for list cards.
Basis: recorded (README, owner acceptance); lead rule and confidence line are defaults.

### D-55: Chat layout C: compose area under about 18%, two columns in landscape (2C.3) (2026-11-24, accepted)
Decision: layout C; Near me and Ask at 44 px with Ask as the primary header button; blue and teal chat colours dropped for the chosen style.
Why: 18% of a 700 px phone (about 25% today), best landscape list, every control one tap. README recommendation.
Alternatives: A (no landscape gain), B (tray hides Photo and chips).
Costs / revisit if: iOS Safari keyboard and `dvh` behaviour is unverified; two layouts to maintain.
Basis: recorded (README, owner acceptance); measured in Chromium only.

### D-56: Voice input as designed (2C.4) (2026-11-24, accepted)
Decision: continuous recognition with restart after 350 ms, 60 s cap, counter, editable transcript, never auto-sent, text box read-only while listening.
Why: keeps what was said across browser pauses (D-48). README recommendation.
Alternatives: typing counts as Stop; hold-to-talk (rejected in D-39).
Costs / revisit if: real Chrome and Safari engines differ; test on the owner's iPhone over https (pushing the prototype pages is not yet decided).
Basis: recorded (README, owner acceptance); read-only box is a default.

---

### D-44: Favourites UX: recommend a Saved tab and page (option A) (2026-11-23, accepted 2026-11-24)
Decision: three prototypes were built ([prototypes/favourites](prototypes/favourites/index.html)): A bottom tab and Saved page, B Saved sheet over the map, C text-first compact page. Recommendation: A, with C's "Edit list" and compact rows for long lists. Nothing is built until the owner chooses.
Why: A puts the way back in the bottom thumb zone on every screen (task 5, one-handed); the restore link needs a plain landing page that can confirm and report success or failure; a page works without the map (checklist 15). B adds no bottom bar but hides the restore prompt behind a map and sheet; C is simplest but its link is at the top of the screen.
Alternatives: B and C (see the comparison table in the prototype index).
Costs / revisit if: A adds a 56 px tab bar to a map screen that already has a sheet, legend and Report button; test on a real iPhone (checklist 24). If it is too crowded, use B.
Basis: recorded (owner's session 2B request and Q5); effort and one-handed reach are *assumed*, not measured on a device.

### D-43: The assistant may read the saved list on the device (2026-11-23, accepted 2026-11-24)
Decision: a question such as "is my favourite cafe step-free?" is resolved against the saved list in the browser. One saved match gives a direct answer (one sentence plus one card); several matches ask "which one?" with buttons; none offers a search; a closed or removed place says so first. The list is never added to anything that leaves the device.
Why: top task 4 and 5; the assistant already runs on the device (guided mode, local model); keeps the privacy rule.
Alternatives: no personalisation (the question cannot be answered); sending the list to a model (violates privacy and the $0 rule if hosted).
Costs / revisit if: a hosted model is ever used; then saved places must stay out of its prompt.
Basis: recorded (owner request); the on-device behaviour is a design, not tested with the real composer.

### D-95: A small snapshot on the device handles changed and removed places (2026-11-23, accepted 2026-11-24) (renumbered from D-42, 2026-11-24)
Decision: next to each saved id the device keeps name, type, city, last seen entrance, restroom, parking and rating, with source and date. It is never put in the restore link. The Saved page uses it to show a place that left the data (by name), to work with a weak connection (labelled "as last seen"), and to say what changed. Places that merged follow an old-id to new-id table that the data release would carry, written automatically by the dedupe step. Changed, closed, moved and removed places sit first under "Needs a look"; "Caution" and a warning colour only when a fact got worse.
Why: a saved id alone cannot say what a place was called, or what changed; no one can check data by hand, so the release must say when an id moved.
Alternatives: ids only (missing places become codes; no change notices); keep every fact in the link (bigger link, more to leak).
Costs / revisit if: the redirect table is a data-export change to coordinate in `data_dictionary.md`; the snapshot is a little more data kept on the device; after a restore the "changed since" baseline starts again from today.
Basis: recorded (owner's request to handle places that disappear or change); the redirect table and snapshot are my design, *proposed*.

### D-94: Restore link in the URL fragment, merge by default, backup status shown (2026-11-23, accepted 2026-11-24) (renumbered from D-41, 2026-11-24)
Decision: link form `saved.html#restore=v1;<region>~<id>,...;k=<check>` (place codes in saved order and a 4 character check). Browsers never send the fragment to a server, so nothing about the list reaches a server. Opening or pasting a link asks first: "Add" (default) or "Replace" (separate red button naming how many places go). A cut-off, wrong-version or non-link input changes nothing and says why. The page strips the fragment from the address after reading it. The Saved page shows backup status ("not copied yet", "N changes since", "copied N days ago") and, only for Safari after 4 or more days away without a current copy, a warning. The empty page has a paste box.
Why: Q5 and D-36; Safari can delete script-written storage after 7 days (excerpt-level sources in ux_brief 4.4); a link that is cut by a messaging app is common, so a check code and a paste box are needed.
Alternatives: Supabase sync (stores more, uses quota, already rejected); download a file (not offered now; asked in the prototype questions); showing the link only on request.
Costs / revisit if: anyone who gets the link can see the places (a clinic, for example), and apps that send it can read it; the warning cannot reach someone who never returns after 7 days; Safari detection from the user-agent is fragile; whether Home Screen apps are exempt is unverified.
Basis: recorded (Q5, `compliance.md` privacy rules); the fragment rule is standard URL behaviour, *not re-verified in a source here*; the format is my design.

### D-93: Save control: one visible word, no aria-pressed, undo on the Saved page (2026-11-23, accepted 2026-11-24) (renumbered from D-40, 2026-11-24)
Decision: Save is a 44 px button with a heart and the word Save or Saved (filled heart and a thicker border when saved). The word changes; `aria-pressed` is not used. Its name starts with the visible word and ends with the place name. One polite status message for the page announces the result. Removing on the Saved page leaves an inline message with Undo and moves focus to it; elsewhere pressing Save again is the undo. No timed toast. No Save in the map popup.
Why: the current code sets both a changing word and `aria-pressed` (`map_viewer.py:512-516`), which can read as "Saved, Saved, toggle"; timed toasts can vanish before they are read (checklist 16); popup stays short (brief 7.5).
Alternatives: aria-pressed with a fixed word (weaker for low-vision users who read the word); toast with Undo (timing, focus).
Costs / revisit if: a screen reader test shows the status messages are missed.
Basis: recorded (brief checklist 5, 6, 16; read the current code); screen reader behaviour is by design and not listened to.

### D-98: Details panel first layer, built from Q6, with the layout still open (2026-11-23, accepted 2026-11-24) (renumbered from D-42, 2026-11-24)
Decision: first layer = name, rating word with symbol, Entrance, Restroom, one step or parking line, source and age, Route here, Save; everything else behind "More details". Unknown values read "Not known" plus one next-step sentence. Prototyped three ways (inline, drill-in view, sentence first); the owner picks. My recommendation is inline.
Why: Q6 default; the measured live panel showed 1,598 characters at once. In the prototype the Area History first layer is 272 characters and the full content 1,496 (with a route).
Alternatives: drill-in (second view, hides the map); sentence first (380 characters, repeats the rows, one more tap).
Costs / revisit if: screen-reader users find the sentence helps; the facts table needs a `confidence` export field (D-31, not changed here).
Basis: recorded (Q6, ux_brief 3c item 3); layout recommendation is mine, from taps and focus behaviour, not tested with people.

### D-97: Search-first map: what stays on the empty map, and where Report and Legend go (2026-11-23, accepted 2026-11-24) (renumbered from D-41, 2026-11-24)
Decision: the empty map shows only the basemap, zoom buttons and credit (plus a short hint). No markers, no cluster discs, no trails. "Report a problem" moves from a floating map button to the list footer; the legend appears only when results are on the map; "Show all places on the map" is an off-by-default button. Results sort best-known first (accessible, reported, partly, not, then no information), then nearest. On a phone the map sits above the list sheet instead of behind it. Three ways to find places without typing are prototyped (chips, tiles, near me first); my recommendation is tiles, with a chip row once results show.
Why: Q8 and D-37; audit finding 7 (26 icons, about 20 clusters, trails and a button over the map) and A6 (legend and Report collide). The sort rule keeps "no information" below every place that has information (principle 2 in the brief). Map above sheet stops markers and the map credit hiding under the sheet.
Alternatives: keep clustering only (still busy); chips only (half of them are off screen at 375 px); floating Report (covers the map).
Costs / revisit if: "Report" in a footer is harder to find on a phone than a floating button (checklist item 18 wants one fixed place on every screen, not yet true in the prototypes); Near me radius half a mile is a guess for wheelchair users; the layout needs a real phone.
Basis: recorded (Q8, D-37, audit); sort rule, footer placement and radius are inferred from the brief's principles, not stated by the owner.

### D-96: Live location screens: states and limits proposed for the first stage (2026-11-23, accepted 2026-11-24) (renumbered from D-40, 2026-11-24)
Decision: first stage of Q4/D-35 is a follow-me dot, accuracy ring, heading arrow and next step as text only. Separate states for locating, poor accuracy (over 50 m: says "Location is rough", no arrow, no off-route claim), permission denied (steps still work, moved by hand), no signal, no compass, iPhone compass behind a tap, paused when the page is hidden, stopped after 5 minutes without moving, arrived, stopped. Re-centre and Stop are different buttons ("Follow me" moves the map; "Stop navigation" turns location off). Position changes are never announced; only a new step, arrival, pause and stop are. Three layouts prototyped (bottom card, top banner, text first); my recommendation is the bottom card.
Why: Q4 and D-35 (battery, privacy, `requestPermission()` needs a tap); the brief's checklist item 21. Five minutes idle and 50 m are proposals to tune with real walks.
Alternatives: always-on watching (battery, privacy); one generic error for denied, no signal and rough (hides what the person can still do).
Costs / revisit if: real iPhone or Android behaviour differs (compass, screen lock, accuracy values); spoken steps, off-route alert and re-routing are later stages and need their own screens.
Basis: recorded (Q4, D-35, MDN references in ux_brief 4.2); thresholds assumed; simulated GPS only.

### D-48: Voice keeps what was said across browser pauses (2026-11-23, accepted 2026-11-24)
Decision: recognition runs with `continuous = true`; when the browser ends a session and the person has not tapped Stop, a new session starts after 350 ms and everything heard so far (final or not) is kept. States: idle, starting, recording, warning at 50 s, restarting, processing, stopped, limit reached at 60 s, error, microphone denied, paused by the browser (tap to continue), not supported. The box is read-only while listening; Stop makes it editable; Escape stops; nothing is sent automatically; we store no audio.
Why: the code ended recording at the first pause (`continuous = false`), so long questions were cut. A restart loop is the usual way to get longer input from the browser engine, and keeping interim text means a session that ends without a final result loses nothing. The "paused by the browser" state exists because iOS may refuse an automatic restart.
Alternatives: only raising a timer (does not fix pauses); allowing typing while listening and treating it as Stop (open question for the owner); hold-to-talk (hard with tremor, rejected in D-39).
Costs / revisit if: proven only in a simulation and in Chromium; real Chrome and Safari engines may end sessions differently, so test on the owner's iPhone before building. The 60 s cap is ours; the browser may stop earlier.
Basis: refines D-39. Recorded (owner answer Q9 in [archive/ux_brief.md](archive/ux_brief.md); `voice.js` read on `deploy/routing-pages`) plus inferred (the restart design is mine, not yet tested on a device). Prototype: [prototypes/chat/voice.html](prototypes/chat/voice.html).

### D-47: Chat layout follows the visible screen, compose area at most about 18% (2026-11-23, accepted 2026-11-24)
Decision: the chat shell is exactly the visible viewport (`100dvh` with a `100vh` fallback, plus a `visualViewport` script because iOS Safari does not shrink the layout viewport for the keyboard); only the message list scrolls and the new answer scrolls to its first line (never `scrollIntoView`, which also moved the page in testing); compose padding is `16px + env(safe-area-inset-bottom)` with `viewport-fit=cover`; Speak, Photo and Send are 44 px icon buttons inside the input row, the input is a 16 px auto-growing textarea; Near me and Ask go from 32 to 44 px. Recommended layout: option C (inline icons in portrait, two columns on short wide screens). Option B (one row and a tray) is the alternative.
Why: measured in Chromium, option C gives a compose area of 18% of a 700 px phone (about 25% today), 281 px of list in landscape against 214 px for the other layouts, 16 px above the bottom edge in every size and state tested, no target under 44 px and no sideways scroll at 320 px or 200%. It keeps every control one tap away; B reaches 10% but puts Photo and the quick questions behind a tray.
Alternatives: B (above); keeping today's two rows (about 25%).
Costs / revisit if: iOS Safari behaviour (safe area, toolbars, keyboard, `dvh`) is from search excerpts only and must be tested on a real iPhone; two layouts to maintain in C. 200% zoom was simulated by viewport size.
Basis: recorded (measurements in [prototypes/chat/tools/last_report.md](prototypes/chat/tools/last_report.md); brief section 3c item 6, checklist 8, 10, 24) plus inferred (iOS behaviour). Prototypes: [prototypes/chat/](prototypes/chat/index.html).

### D-46: The short chat answer is one sentence, one card, More, three chips; the nearest confirmed place leads (2026-11-23, accepted 2026-11-24)
Decision: recommended shape A: one sentence of 25 words or fewer, one compact place card (name, rating word and symbol, the key fact, a confidence line with source and month, two actions), a "More" button that opens other places, all facts, quotes and sources, unknowns, contact, Read aloud and Report, and three follow-up chips. The lead place is the nearest one whose record is confirmed and not old; a nearer place with an old or weaker record goes under More with its age. When nothing answers, the sentence starts "I don't know" and the first action is "Report what I know". Draft prompt and tests: [prototypes/chat/answer_prompt_draft.md](prototypes/chat/answer_prompt_draft.md).
Why: your Q7 default (refines D-38). Measured on three eval questions: 344 to 410 characters and 6 buttons against 612 to 943 characters and up to 14 buttons in the rebuilt current shape (the live restroom answer was 1,465 characters). It reuses the place card of the list and map. The lead rule follows the brief's rule that unknown or weak never outranks confirmed.
Alternatives: B, a fact list with no card (breaks one system, D-31 to D-39 principle 10); C, sentence only with the place in a sheet (shortest at 250 to 288 characters, one more tap, kept as the fallback).
Costs / revisit if: the 25-word limit and three chips are proposals, not measured optima; showing the confidence line on every chat answer departs from the Q12 default for list cards (question to the owner); no user testing yet. The live site did not load on 2026-11-23, so "today" was rebuilt from the verified live shape and understates the saving.
Basis: recorded (Q7; [archive/ux_brief.md](archive/ux_brief.md) 3c, 4.4, 4.6; `eval/questions.yaml`) plus inferred (lead rule, limits). Prototypes: [prototypes/chat/answers-a.html](prototypes/chat/answers-a.html).

### D-45: Settings button is a cogwheel drawn for the project (2026-11-23, accepted 2026-11-24)
Decision: replace the sun-like icon (a circle with eight rays) with an 8-tooth cogwheel drawn as inline SVG on a 24 px grid with a 2 px stroke; 44×44 px; "Settings" visible beside it on desktop and as the accessible name on phones; `aria-expanded` and `aria-controls` on the button; the settings panel keeps its current contents and scrolls inside itself (max 60% of the screen).
Why: owner request Q2 for the standard gear (refines D-34). Drawing it ourselves means no icon library and no licence file to carry (Lucide is ISC, Feather is MIT, both would also have been allowed).
Alternatives: an exact Lucide or Feather gear (needs the licence file checked and added); an emoji (never, per the style guide).
Costs / revisit if: the owner prefers a particular gear shape. No screenshot of the icon the owner sees was attached; the live screenshots in `figures/ux_audit/` were used.
Basis: recorded (Q2 in [archive/ux_brief.md](archive/ux_brief.md); `chat.js` icon on `deploy/routing-pages`). Prototype: [prototypes/chat/settings-icon.html](prototypes/chat/settings-icon.html).

### D-42: One UI base branch cut from origin/main; local main is not merged (2026-11-24, accepted)
Decision: build sessions branch from `integration/ui-base`, which is `origin/main` plus three commits (screenshot shrink, side-panel fixes, a lint wrap). Local `main` is left as it is and is not merged or pushed. Old local tips are kept as `backup/*` tags; the uncommitted integration edits live on `wip/panel-fixes`.
Why: `origin/main` already contains the assistant (PR #1), routing, saved places and voice; all three origin UI branches are its ancestors. 46 of local main's 49 commits are patch-identical copies of remote commits, so a merge gives 21 conflicts for no new content. Local history also holds the Google Places files removed by D-41, and merging or pushing it would republish them. Owner instruction 2026-11-24: do not publish Google API data.
Alternatives: merge `origin/main` into local main (rejected: 21 conflicts, republishes Google data); rebase (rejected: rewrites history); use local `deploy/routing-pages` as base (rejected: an older rewritten copy of an origin ancestor).
Costs / revisit if: local main now differs from the remote main until the owner retires it. The daily card regeneration stays uncommitted in the main working tree; commit it from its own branch. Parallel edits to `docs/progress_log.md` still conflict: consider `merge=union` in `.gitattributes`.
Basis: recorded (owner approval 2026-11-24).

### D-41: Saved Google Places details are no longer published (2026-11-23, accepted)
Decision: the three map pages no longer embed Google `google_place` details (accessibility fields, address, Maps link); `google_places_enriched.geojson` and `google_place_matches.csv` are removed from git and git-ignored; `export_map.py` strips the details before rendering pages. Place IDs stay.
Why: Google Places content must not be stored or redistributed (project rule, `SOURCES.md`); the files were public. The owner asked for removal on 2026-11-23.
Alternatives: also rewrite git history (not done: needs a force push on a public repo; owner decision); load details live on selection with a restricted browser key (the older design in the root README).
Costs / revisit if: the maps lose the Google accessibility box; history still holds the old details until rewritten, and clones or forks may keep them.
Basis: recorded (owner instruction 2026-11-23).

### D-40: README rewritten for an outside reviewer; work done on a review branch (2026-11-23, accepted)
Decision: the README is a short front page (animation, status table, three diagrams, five-minute commands, crawler rules, ideas for reviewers) and long material stays in `docs/`. The multi-region animation is built by `scripts/make_regions_gif.py` from real data (OpenStreetMap paths and wheelchair tags for four regions, record counts from `data/cards/index.csv`) plus one assistant screenshot. Work was done on branch `docs/readme-for-review` in a separate worktree, after merging `origin/main`, because `origin/main` already contains the assistant (PR #1) and the working copy of `main` held about 100 uncommitted data-card changes that should not be committed blindly.
Why: a reviewer must understand the project in five minutes; the first draft assumed the assistant was not merged, which was wrong. Status numbers come from `data/cards/index.csv`, not memory.
Alternatives: a Cincinnati-only animation (rejected: misleading); copying doc text into the README (rejected: duplicate docs).
Costs / revisit if: the GIF needs `make data` (local `data/processed`) to regenerate; counts in the README table go stale when sources are re-collected.
Basis: recorded (task brief 2026-11-23).

### D-39: Voice input is tap-to-toggle, continuous, capped, never auto-sent (2026-11-23, accepted)
Decision: tap to start and tap to stop; `continuous = true` with restart when the browser ends a session; 60 s cap with a counter; the transcript lands in the input box, editable; nothing is sent automatically.
Why: the code used `continuous = false`, so the browser ended recording at the first pause and a long sentence was cut off. Tap-to-toggle suits one-handed use and tremor. No auto-send lets people fix recognition errors.
Alternatives: hold-to-talk (hard with tremor); raising a timer only (does not fix the pause cut-off).
Costs / revisit if: iOS Safari is unreliable and the 60 s figure is ours, not the browser's; test on real devices.
Basis: recorded (owner report 2026-11-23; `voice.js:13`; MDN `continuous`; forum reports are excerpts) in [archive/ux_brief.md](archive/ux_brief.md) 3c and 4.4.

### D-38: Chat answers short first, detail on request (2026-11-23, accepted)
Decision: first answer is one sentence plus one compact place card; other places, all facts and sources sit under "More"; at most two visible actions. Every claim stays traceable; computed facts keep "not checked on site".
Why: a measured answer was 1,465 characters with three full cards and five extra buttons; NN/g (April 2026) says to give the essential answer first and let users pull detail.
Alternatives: keep all cards open (wall of text); drop sources from the first answer (breaks the cite-or-unknown rule).
Costs / revisit if: users ask for "More" almost every time.
Basis: recorded (owner request; NN/g page read).

### D-37: Search-first map, no markers on open (2026-11-23, accepted)
Decision: the map opens with the basemap, search, category chips and Near me; markers and trails appear only for a search or chip; "Show all places" is an off switch; the text list and A to Z pages stay complete.
Why: the opening phone view had 26 icons, about 20 cluster discs and trail lines before any question; the owner asked for it. Text-first access is kept for screen-reader users.
Alternatives: keep clustering only (still busy); empty list too (hurts screen-reader and no-map use).
Costs / revisit if: people cannot find places without a query.
Basis: recorded (owner request; measured on the live page). The search-first pattern itself is assumed, no source found.

### D-36: Saved places stay on the device, with a restore link (2026-11-23, accepted by default)
Decision: favourites stay in localStorage; a "Copy link to my saved places" holds place ids only; no account, no Supabase sync; a Saved page replaces the filter-only view.
Why: privacy rules (nothing about people stored), AccessMap keeps profiles on the phone, and Safari may clear script-written storage after 7 days of non-use (excerpt, 2020 to 2022 sources), so a way back is needed.
Alternatives: Supabase sync by random device id (stores more, uses the free quota).
Costs / revisit if: users want several devices to stay in sync.
Basis: recorded (owner chose the default); storage-loss risk is excerpt only.

### D-35: Navigation uses live location only while navigating; spoken steps, off-route alerts and re-routing are built in stages (2026-11-23, accepted)
Decision: `watchPosition` starts only on an explicit Start and stops on Stop, arrival or when the page is hidden; compass only after a button tap; nothing about location leaves the device; build order live dot and text, speech, off-route alert, re-routing; rough GPS says so instead of claiming off-route.
Why: compliance rule that location stays on the device; battery; `requestPermission()` needs a user tap (MDN); owner asked for speech, alerts and re-routing.
Alternatives: always-on tracking (battery, privacy); text only (owner wants more).
Costs / revisit if: spoken steps fail when the iPhone screen locks; the 25 m off-route threshold is a proposal to tune on real walks.
Basis: recorded (owner request, MDN); thresholds assumed.

### D-34: Settings uses the standard gear icon (2026-11-23, accepted)
Decision: replace the sun-like icon with the standard cogwheel (open-licence inline SVG), 44x44, visible name "Settings".
Why: the deployed icon reads as brightness; the owner asked for the gear phones and computers use.
Alternatives: emoji (inconsistent rendering, not recommended).
Costs / revisit if: none; check the icon set licence file when adding.
Basis: recorded (owner, 2026-11-23).

### D-33: Details panel has two layers (2026-11-23, accepted by default)
Decision: first layer = rating word, entrance, restroom, one step or parking line, source and age, Route here and Save; everything else under "More details".
Why: Details on one place showed 1,598 characters at once, with the answer in the first three lines and ten more blocks after it.
Alternatives: keep everything open; a separate page on phones.
Costs / revisit if: testers cannot find hidden facts.
Basis: recorded (owner request; measured).

### D-32: Targets: 44 px is a project rule, 24 px is the WCAG AA minimum (2026-11-23, accepted)
Decision: keep the 44 px primary-target rule and say in the docs that 44 px is the AAA criterion 2.5.5; AA (2.5.8) needs 24 px with spacing exceptions. Control borders `#6b7280`, body text 16 px, muted text `#4b5563`.
Why: one-handed use and tremor; measured failures (32 px header buttons, a 13 px info button, borders at 1.16:1). WCAG pages read 2026-11-23.
Alternatives: meet only AA 24 px.
Costs / revisit if: layouts get crowded on small phones.
Basis: recorded (W3C Understanding pages read; audit measurements).

### D-31: Confidence shown quietly, "Reported accessible" for weak single tags, light theme only (2026-11-23, accepted by default; "light theme only" is superseded by D-69)
Decision: three states (Confirmed, Reported, Not known); labels shown only when weaker or old, always in details; a place with one weak or crowd tag reads "Reported accessible" and sorts below confirmed ones (needs a `confidence` field in the export, flagged for the other team); no dark mode in v1; prototypes are static HTML under `docs/prototypes/`.
Why: the trust engine rates everything but the exported data and UI show none of it; "Area History" ranked first on one OSM tag.
Alternatives: always show confidence (overload); percentages (false precision).
Costs / revisit if: the export change is not agreed with the other team.
Basis: recorded ([archive/ux_brief.md](archive/ux_brief.md) audit A1, A2).

### D-30: The assistant is a tool-first pipeline that runs without a paid model (2026-11-20, proposed)
Decision: there is no funding for a hosted model, so (1) the assistant is built as a fixed pipeline of plan, run tools, compose, verify, with a rules version and a small-local-model version of the plan and compose steps; (2) the public version is a static "guided mode" with no model and no server (quick-ask tiles and a question matcher over exported data); (3) a local small model through Ollama is used for research, evaluation and demonstrations; (4) a hosted model is not used unless funding appears. Details: [`assistant_build_spec.md`](assistant_build_spec.md).
Why: no budget (D-15). Small local models are poor at free-form tool use but acceptable at narrow, schema-constrained steps; the tools and the verifier, not the model, keep answers sourced. A static public version costs nothing, keeps questions on the device, and cannot invent facts.
Alternatives: a hosted model through a proxy (best quality, needs money); a model in the visitor's browser (free but heavy on phones, kept as an experiment); free-tier APIs (limits and terms change, questions go to a third party); a free-form agent loop on a 3B model (unreliable).
Costs / revisit if: free-text understanding in the public version is limited to what rules and the matcher cover; the research claim is about the design, so we must measure rules-only against model-assisted versions honestly; revisit if credits or funding appear.
Basis: recorded (the user stated there is no funding on 2026-11-20; the architecture is proposed and not yet tested).

### D-29: The assistant is named "Openway Assistant" (2026-11-20, accepted)
Decision: the assistant's public name is Openway Assistant; the project and maps stay "Accessibility Map".
Why: includes blind and low-vision users as well as wheelchair users, says what it does, not tied to Ohio. "Ramp Up" was rejected because it leaves out blind users and is a common phrase.
Alternatives: Scout, Levelway, Waymark, Ramp Up.
Costs / revisit if: a quick web search found two small accessibility projects already called Openway (an accessible travel app and a hackathon project); no trademark search was done. Check the USPTO database and ask the professor before publishing, and revisit if there is a conflict.
Basis: recorded (user choice 2026-11-20; web search results).

### D-28: Agreement between sources is measured as corroboration, never as coverage (2026-11-16, accepted)
**Decision:** the trust engine's "agreement" part is the share of what a crowd source *claims* that an independent source backs up within a distance (corroboration), computed by `fusion.py`. What a crowd map *lacks* (coverage) is reported but never lowers its score; the official inventory is not scored by agreement at all. First use, Washington DC: OSM lowered or flush kerbs are corroborated by the official curb-ramp inventory 89% of the time (15 m), audible-signal tags only 29% (25 m).
**Why:** OpenStreetMap is incomplete by nature (it holds 28% of DC's inventoried ramps), so punishing it for what it does not contain would make every crowd source look bad; what matters for believing a claim is whether independent evidence supports it. Conflicts (624 inventory ramps rated "missing" where OSM maps a lowered kerb) are listed as leads, because either source can be out of date.
**Alternatives:** agreement as overlap in both directions (confuses incompleteness with error); no agreement measure (the trust part stays empty).
**Costs / revisit if:** matching by position can pair neighbouring features; the inventory is from 2016, so a low audible-signal figure may reflect newer installations rather than OSM errors; only DC has a configured pair so far; revisit with the same test on Cincinnati (CAGIS) and a field check of a sample of conflicts.
**Basis:** recorded (computed on the fetched DC data; `src/atlas/fusion.py`, 3 tests).

### D-27: Old evidence loses weight at the speed of its kind of fact (2026-11-16, proposed)
**Decision:** a fact's confidence halves after a half-life that depends on what it is about: **14 days** for temporary things (closures, notices, outages, events), **365 days** for operational things (programs, equipment loans, interpreters, captions, contacts, policies, hours), **3,650 days** for physical features (entrances, ramps, elevators, restrooms, surfaces), and 1,095 days for anything unclassified. Classes and numbers are in `config/trust.yaml`; `trust.aged()` applies them.
**Why:** the research to-do "decide how much weight old sources get" has no single answer: a four-year-old ramp survey is still useful, a four-week-old closure notice is not. Treating all ages alike would either bury good old inventories (DC's 2016 ramp survey) or keep stale notices alive. Three classes are simple to explain and to test.
**Alternatives:** one half-life for everything (too crude); no decay and show the date only (the assistant would still need a rule for what to say); learn half-lives from re-crawls (best, needs the change history that only now starts to accumulate).
**Costs / revisit if:** the numbers are educated guesses; physical features can change faster after renovations or construction; revisit once re-crawls and the history archive show how often each attribute really changes.
**Basis:** inferred (my proposal, not yet confirmed by the user or tested against data); implemented and unit-tested.

### D-26: Vision model: llava-phi3 through Ollama, for pictures OCR cannot read (2026-11-16, accepted)
**Decision:** maps, signs and posters whose OCR text is short (under 60 characters) are described by `llava-phi3` (4.2 GB loaded), within a per-crawl budget (`budget.vision_images`, off by default), cached by image hash; the description (kind, summary, accessibility items) is stored as a lead, never as a fact on its own. Only one local model is loaded at a time.
**Why:** the first choice, `qwen2.5vl:3b`, crashes inside the installed Ollama 0.14.1 (a segfault on load, checked in the server log) and `gemma3:4b` needs a newer Ollama; upgrading software on the user's machine was not asked for. `llava-phi3` loads, answers in about 15 seconds per image and described a test sign correctly ("Accessible Entrance, ramp on the left", wheelchair symbol listed).
**Alternatives:** Qwen2.5-VL or Gemma 3 after an Ollama upgrade (better, expected to read maps and documents more reliably); OCR only (cannot describe symbols); a paid vision API (no budget, D-15).
**Costs / revisit if:** a small model can invent items (it listed "ramps" for a sign that only showed a ramp symbol), so output is a lead with modest confidence; about 15 seconds per image on an 8 GB M1; two models cannot share the memory, so the text model and the vision model run one after the other. Revisit after upgrading Ollama (the `qwen2.5vl:3b` model is already downloaded) and on real posters and maps.
**Basis:** recorded (tested in this session; `src/atlas/extract/vision.py`, 3 tests; Ollama log of the crash).

### D-25: Fact extraction: rules propose, a small local model confirms, every fact keeps its verbatim quote (2026-11-16, accepted)
**Decision:** facts are found in crawled text in two stages. (1) `config/fact_rules.yaml` patterns propose a sentence for each of the 38 attributes, with a yes / limited / no guess from the words around it. (2) Optionally a small local model (`qwen2.5:3b` through Ollama, on the laptop) confirms or rejects each proposal and reads the other access-related sentences for facts the rules missed. The sentence is the quote, checked against the document; each fact records its method, extractor version, model and prompt version, and every model answer is cached by those plus the text.
**Why:** rules are free, instant and explainable; a model is needed for paraphrases and to reject headlines and program names, but a 3B model on an 8 GB laptop is slow and imperfect, so it only sees single sentences (cheap, short prompts, forced JSON). Quote-must-appear keeps invented text out. Versioned rows follow the history rule (D-17). The 261 facts read earlier by Claude serve as an automatic answer key, so quality can be measured without a person.
**Alternatives:** a larger model (does not fit the laptop alongside the crawler); a paid API (no budget, D-15); rules only (cannot read paraphrases: 74% recall of the answer key, with noise such as event titles).
**Costs / revisit if:** the answer key is itself model-read and unchecked by a person, so scores are a yardstick, not truth; a 3B model can mislabel values (kept as `confidence` 0.6 to 0.8, never 1); revisit when more memory, a lab GPU or a better small model is available, and after reading a sample of facts from government sites.
**Basis:** recorded (built and measured in this session: `src/atlas/extract/`, `scripts/eval_extraction.py`, `tests/test_extract.py`).

### D-24: "Report a problem" form with photo, stored in Supabase through one validating function (2026-11-16, accepted)
**Decision:** each place (map popup and details) and the map as a whole get a **Report a problem** button that opens a native dialog: five problem kinds, a short description, an optional photo (camera or device) and optional contact. The browser shrinks and re-encodes the photo (removing location data) and sends everything in one call to `submit_problem_report`, which validates, rate-limits per device, ignores a hidden honeypot field and stores the report and the photo in a locked table. The team reads a review view in the dashboard and exports photos with `scripts/export_reports.py` using the secret key. The button appears only when `report_ping()` answers, so the page never shows a form that cannot save.
**Why:** the user asked for a simple form with photo upload that the accessibility team will test, with the data really stored. One call with the existing public key reuses the proven rating pattern (locked table, function as the only door) and avoids Storage permission settings that could not be tested here; showing the button only when the backend is ready means publishing the page before running the SQL does no harm.
**Alternatives:** photos in Supabase Storage (better dashboard preview and no database growth, but needs bucket policies and an untested upload path with the new publishable key); a GitHub issue form (needs an account, no photo); email links (no storage).
**Costs / revisit if:** photos inside database rows grow the database (about 100 to 300 KB each; move to Storage beyond a few thousand); photos are viewed through an export script, not the dashboard; the SQL was parsed and cross-checked by tests but not run on the real project. Revisit after the team's test.
**Basis:** recorded (user request, 2026-11-16; `src/atlas/report_ui.py`, `supabase/problem_reports.sql`, 24 tests).

### D-23: Rules learned from the first government site (2026-11-15, accepted)
**Decision:** (1) Trap guards for depth and repeated folders apply to pages only, never to files (PDFs, Word, images): government sites keep files in deep folders. (2) Translated copies (pages under a language folder such as `/es/`) are skipped unless the crawl spec lists the language (`scope.languages`, default English). (3) The browser fallback is judged by signal strength: an app shell or collapsed sections always renders; a merely short page with scripts is rendered only until five tries on that host have added nothing. (4) A missing guessed path is "probe not found", never a failure. (5) Identical files under several addresses are one document. (6) A PDF the main reader crashes on is read by the fallback reader. (7) Icons and logos do not use the picture budget.
**Why:** the first crawl of odr.dc.gov skipped all 57 PDFs and 30 Word files, spent 23% of its budget on Spanish and Amharic copies, rendered 40 pages in the browser for nothing, and reported guessed paths as failures; each rule fixes one of these and was verified on the same site and with tests.
**Alternatives:** per-site hand-written rules (do not scale to the country); always rendering thin pages (slow and impolite); crawling translations (more pages, no new facts for our questions).
**Costs / revisit if:** skipping translations loses facts that only exist in a translated page (rare; set `languages` per site); the weak-signal guard may under-render a host whose first five thin pages happen to be empty (revisit with more sites).
**Basis:** recorded (crawl results and tests in this session).

### D-22: Reading tools: trafilatura, PyMuPDF and RapidOCR; heavier tools later (2026-11-15, accepted)
**Decision:** web pages are read with trafilatura (main text as markdown, so heading paths survive) with a simple fallback; tables, dates (htmldate) and structured data (extruct) are taken from the page; PDFs with PyMuPDF (text by page, tables), run in a separate process; scanned pages and images with RapidOCR. Docling and a local vision model are not used yet.
**Why:** all are free and install with pip on a laptop (the machine has no Tesseract and no GPU); trafilatura scored best in published extraction benchmarks and keeps headings, which later extraction needs to cite where a fact came from; RapidOCR read a test sign in under a second with 99% confidence; running PDFs in a separate process protects the crawler from malformed files.
**Alternatives:** Tesseract (needs a system install), PaddleOCR and Docling (large dependencies, better on tables and layouts), local vision models (slow on a laptop, kept for maps and posters where OCR alone is weak).
**Costs / revisit if:** OCR is weaker on photos of signs, maps and stylised posters; complex PDF tables need Docling; benchmark figures for the tools came from their own maintainers. Revisit after running on real government PDFs and posters (DC, Dayton).
**Basis:** recorded (built and tested in this session; tool claims from the crawler research, partly unchecked).

### D-21: Parameters set by the user's answers (2026-11-15, accepted)
**Decision:** (1) **Coverage is the whole city**, not selected places: a region such as Washington DC is collected completely, and Maryland starts from whole cities and counties. (2) **Outages and personal routes** are the predictions that matter most; missing-attribute filling and source reliability follow. (3) **Files are acceptable to the other team:** versioned Parquet plus a DuckDB file, monthly updates unless they ask otherwise. (4) **Everything runs on the user's computer for now** (no lab GPU assumed); Zenodo is the likely free home for raw archives; no WARC files for now. (5) Keep **all raw history** for the two target regions and thin old snapshots later. (6) **Scrapy first** with a custom fallback; crawler saves images and documents from **relevant pages only** at first. (7) Rating **tiers 80 / 50 / 30 accepted**; build the **calibration set** of about 100 facts from official data; **licensing:** facts and short quotes with links, full page copies private. (8) **Reddit is in scope** (changes my recommendation): needs research API access and strict handling. (9) **Mapillary street imagery is used if possible** (after a licence review: share-alike). (10) **User profile and feedback only after ethics review.**
**Why:** these are the user's own answers to the open questions; items 8 and 9 override my first recommendation (first release without them) because the user wants lived-experience data and imagery.
**Alternatives:** none: the user decided. Defaults used where the user left a question blank: skip and ask permission for sites whose terms forbid bots (C2); ask counsel before redistributing page-derived data (E3).
**Costs / revisit if:** laptop-only limits OCR and vision work (small batches, small models); Reddit needs approval and credentials and brings terms and privacy duties; Mapillary imagery is CC BY-SA, so derived data may carry share-alike duties; whole-city coverage raises crawl and storage needs. Revisit when a lab GPU or storage appears, and after the Reddit and Mapillary access steps.
**Basis:** recorded (`archive/questions_for_you.md`, answers dated 2026-11-15).

### D-20: Build the crawler on Scrapy plus our own modules; decide after a spike (2026-11-15, proposed)
**Decision:** the web crawler uses Scrapy as the crawl engine (queue, politeness, retries, resume, sitemaps) with Playwright for JavaScript pages, and our own modules for what is specific to us: place-driven seeds, relevance scoring and budgets, completeness gates, provenance and extraction hand-off. A 2 to 3 day spike (phase C0) confirms it; if Scrapy cannot keep our priority queue, resume after a kill, and apply the same politeness limits to browser pages, we build a small custom async crawler instead. We crawl wide (save everything in scope) and extract deep (read only what looks relevant).
**Why:** the hard, easy-to-get-wrong parts of a polite, resumable crawler are already solved in Scrapy; our time is better spent on the parts nobody else builds. Saving everything in scope lets future questions be answered without re-crawling, and relevance steering keeps a country-wide crawl affordable at $0.
**Alternatives:** extend the current `web.py` (we would rewrite every hard part ourselves); Crawlee for Python (younger Python port); Crawl4AI (opinionated, adaptive mode but less control); Browsertrix Crawler (good WARC archiver, AGPL, Docker, weak custom logic: kept as an optional later add-on); fully custom (most control, most effort: the fallback).
**Costs / revisit if:** Scrapy's event loop and learning curve; the browser add-on's maintenance is unchecked; revisit after the spike and again if the add-on lags the Playwright version we need.
**Basis:** recorded (research and plan in `crawler_plan.md`, 2026-11-15); tool claims are mostly vendor-sourced and unchecked, which is why the spike comes first.
**Update 2026-11-15 (spike result):** Scrapy 2.20 handled all three spike conditions in tests on a local trap website: our priority scoring drives the queue (best-first under a small budget), a killed crawl resumes from the on-disk queue with no repeats, and the per-host politeness limits and Retry-After pauses apply to every request. Decision: **accepted, build on Scrapy.** **Update (C2):** Playwright pages now run inside the same pacing: the browser waits the same pause after any plain request to that host, loads one page at a time, and refuses requests to private addresses (tested).

### D-19: Schema v2 is added by an upgrade step; trust scores come from measured parts only (2026-11-15, accepted)
**Decision:** observation schema v2 (history, confidence, method, evidence) is produced by `schema.upgrade()` from the v1 tables the connectors already write, instead of changing every connector. Source ratings are computed by `trust.py` from components we can actually measure today (authority, provenance, freshness, completeness, quality); agreement and track record stay empty until fusion and reference data exist, and the remaining weights are rescaled. An unknown or unclear licence caps a source at tier B (usable, not redistributable).
**Why:** nothing breaks (80+ tests keep passing, existing data stays valid); we can reprocess old data into v2 and ship it. Counting unmeasured components as zero would unfairly sink every source, and counting them as full would invent evidence. Licence is a legal limit, not a quality score, so it caps the tier.
**Alternatives:** change all connectors to write v2 (bigger change, risky now); fill unmeasured components with a default (false precision).
**Costs / revisit if:** scores barely separate sources until agreement and track record exist (36 of 46 collected sources are tier A today); the weights are guesses. Revisit after the fusion step and the first reference-data comparison.
**Basis:** recorded (built and tested in this session: `src/atlas/schema.py`, `trust.py`, `cards.py`, `candidates.py`, `tests/test_phase0.py`).

### D-18: Question categories and source tracking live in code and update themselves (2026-11-15, accepted)
**Decision:** (1) `config/categories.yaml` is the single list of what wheelchair users ask about (trails, parking, restrooms, events, and so on), with the OSM selectors, Overture hints, attributes, page keywords, source kinds and refresh rates to fetch each; `docs/categories.md` is generated from it and checked against `config/attributes.yaml`. (2) Every `atlas fetch` appends a line to `data/ledger/fetch_log.jsonl` (source, region, time, ok or error) and refreshes `docs/source_inventory.md` and `data/source_inventory.csv`, which now include each source's URL and licence.
**Why:** the user wants the category list reused for later data fetching and wants the list of sources tracked without manual upkeep. Generated docs cannot drift from the config; the ledger is also the history needed in D-17.
**Alternatives:** a hand-written category doc and source list (drift, forgotten updates); a database table for the ledger (more moving parts for a small log).
**Costs / revisit if:** the inventory rewrites its whole table on each fetch (fine at this size); the OSM and Overture hints are a starting point and Overture names are unchecked.
**Basis:** recorded (user request, this session; `src/atlas/cli.py`, `src/atlas/inventory.py`, `scripts/make_categories_doc.py`).

### D-17: Keep history from day one (2026-11-15, proposed)
**Decision:** never overwrite data. Every observation carries `observed_at`, `valid_from`, `valid_to` and its source snapshot; a change adds a row. Archive real-time and fast-changing sources (GTFS-Realtime, weather, 311, key web pages) on a schedule, and keep every extraction run (model, prompt version, output).
**Why:** predictions (missing attributes, repair risk, outages, source reliability) and trends need what changed and when, and that history cannot be rebuilt later. Storing it costs little now.
**Alternatives:** keep only the latest value (smaller, but forecasting and "last confirmed" are impossible); archive only on demand (misses what we did not know we needed).
**Costs / revisit if:** more disk and a more careful schema; hourly feeds across many regions can grow fast, so thin or compress old snapshots if space runs out.
**Basis:** recorded (user request to plan for future computing and prediction, this session; `data_needs.md` section 3).

### D-16: Rate sources and facts automatically; no manual review (2026-11-15, proposed)
**Decision:** a trust engine scores each source (0 to 100: authority, provenance, freshness, completeness, internal quality, cross-source agreement, track record) and each fact (source score x extraction reliability x freshness x corroboration - conflicts). Sources are accepted automatically (Tier A, B), quarantined (C) or rejected (D). The assistant shows facts as confirmed, reported or unknown.
**Why:** the user cannot hand-check data, and manual review would not scale to a country. Showing the rating keeps the assistant honest instead of treating all sources as equally true.
**Alternatives:** human approval of every source (does not scale, no one to do it); no rating at all (all sources look equally reliable, unsafe); crowd voting on facts (needs many users).
**Costs / revisit if:** the rating measures consistency, not truth, so a confidently wrong source can pass; starting weights are guesses until reference data accumulates. Revisit after the first regions: compare scores against official data and the lab's wheelchair recordings, and tighten the thresholds.
**Basis:** recorded (user request, this session; `system_overview.md` section 4). The weights and cut-offs are my proposal: confirm.

### D-15: Zero-budget design: free tools, rules first, models last (2026-11-15, accepted)
**Decision:** plan and build everything to run at $0: no paid search, LLM, vision or hosting APIs. Use rules and filters first, small local open models only on pages that pass, free OCR and PDF parsers, Playwright for JavaScript pages, caching by content hash, and free hosts (Zenodo, Hugging Face, GitHub releases) for data releases.
**Why:** the user has no budget for now. A design that needs paid APIs would stall, and cheap-first processing also makes a national crawl feasible on modest hardware.
**Alternatives:** wait for funding (blocks progress); use frontier-model APIs on free credits (not reliable at national scale and credits run out).
**Costs / revisit if:** lower extraction accuracy than frontier models, slower processing, a smaller route D (search), files instead of a live API. Revisit when funding or university compute becomes available: first upgrade the claim-extraction model, then add a search API.
**Basis:** recorded (user instruction, this session; `national_data_plan.md` section 0.1). The specific free tools and their limits are unchecked: verify before relying on them.

### D-14: A source is complete only after independent checks pass (2026-11-15, proposed)
**Decision:** every crawl ends with six completeness gates (status audit, sitemap coverage, count check, archive check, keyword audit, sample audit); failures go to a gap queue and show in the coverage report. Pages needing JavaScript are fetched with a headless browser.
**Why:** the user wants to be sure we fetch every page we might need. A crawler cannot know what it missed unless it compares itself with something independent, and silent gaps would become silent wrong answers ("unknown" would be reported as "no").
**Alternatives:** crawl to a fixed depth and trust it (cheapest, but gaps are invisible); manual spot checks only (does not scale to a country).
**Costs / revisit if:** more requests and compute (archive lookups, headless browser, audits); tune the sample size and gate thresholds after the first two regions.
**Basis:** recorded (user request, this session; `national_data_plan.md` section 3.4).

### D-13: Diagrams as Mermaid text in the docs (2026-11-15, accepted)
**Decision:** system diagrams are written in Mermaid inside `docs/architecture.md` (green = exists, blue = planned), and every new design proposal comes with one.
**Why:** the user learns the system fastest from pictures. Mermaid renders in Obsidian and on GitHub, lives in git as text so diffs show what changed, and needs no drawing tool.
**Alternatives:** exported PNGs or slides (go stale, cannot be diffed), draw.io (separate files and tool).
**Costs / revisit if:** very large diagrams get hard to lay out; split them or use a drawing tool for posters and papers.
**Basis:** recorded (user request, this session).

### D-12: Discover sources automatically, then review (2026-11-15, proposed)
**Decision:** find new sources by automated discovery (open-data catalogs, `.gov` site crawl, place-driven pages, templated search), have an LLM draft the mapping, and approve each candidate by hand before it enters a release.
**Why:** the goal is the whole country, so hand-picking sites does not scale; but fully automatic ingestion would let wrong or unlicensed data into a dataset another team builds on.
**Alternatives:** hand-picked lists (what we did for Cincinnati and Oxford; does not scale); search-engine scraping per neighbourhood (the NYC predecessor; brittle, depends on one search engine, no provenance); fully automatic with no review (fast, but errors and licence problems reach the other team).
**Costs / revisit if:** needs a review queue and someone's weekly hours; revisit auto-approval once many mappings have been accepted without edits.
**Basis:** recorded (`national_data_plan.md`, sections 1 and 3).

### D-11: Repo name `accessibility-map`, no place name (2026-11-15, accepted)
**Decision:** rename `ohio-access-atlas` to `accessibility-map`; titles and docs describe Cincinnati and Oxford as current coverage, not the scope.
**Why:** the goal is national coverage, and "Ohio" and "Atlas" misdescribe the project. "Map" says what exists today; the assistant can grow under the same name.
**Alternatives:** `access-atlas` (smaller rename but still vague), `accessibility-assistant` (premature: the map is what exists), `accessible-places`.
**Costs / revisit if:** old Pages URLs stopped working (GitHub redirects the repo URL, not Pages). The Python package is still `atlas` and files still say `_atlas`; rename later only if worth the churn.
**Basis:** recorded (this session).

### D-10: Commits authored with the university email (2026-11-11, accepted)
**Decision:** all commits are `Mariam Zenaishvili <zenaism@miamioh.edu>`, with no AI co-author lines. History was rewritten on 2026-11-11 to enforce this. On 2026-11-15 we checked that GitHub links all 54 commits to the `zenaism` account and kept the miamioh email (rather than the private noreply address).
**Why:** the work is a Miami University research project and should be attributed to the researcher; the email is already linked to the account.
**Alternatives:** GitHub noreply address (keeps the university email out of public history; declined).
**Costs / revisit if:** the email is public in history; revisit if privacy matters more, but that means rewriting history and force-pushing again.
**Basis:** recorded (project memory, 2026-11-11 and 2026-11-15).

### D-09: Visitor ratings in Supabase, with only public keys in the repo (2026-11-12, accepted)
**Decision:** the map's one-tap accessibility ratings are stored in a Supabase project; the repo contains only the public URL and publishable key. Secret and `service_role` keys are never committed. The repo's `.gitleaks.toml` allows only `sb_publishable_` keys.
**Why:** the maps are static pages on GitHub Pages, so they have no server. Supabase gives a hosted database with row-level security reachable straight from the browser, with no server for us to run. A publishable key is safe to expose when row-level security limits what it can do.
**Alternatives:** running our own API (more to maintain), a form that creates GitHub issues (slow, needs a GitHub account), a spreadsheet backend (weak access control).
**Costs / revisit if:** depends on an external service and its free tier; abuse and spam need rate limits and moderation; ratings are crowd data and must stay labelled as such.
**Basis:** recorded (`config/ratings.yaml`, `supabase/ratings.sql`, project memory); the alternatives are inferred (confirm).

### D-08: Google Places and Yelp are live lookups and an evaluation check, not stored data (2026-11-11, accepted)
**Decision:** Google details are fetched in the browser when a place is selected, and only matched Place IDs are published. Google and Yelp are not part of the stored corpus.
**Why:** their terms do not allow keeping a permanent copy, so storing them would block us from sharing the dataset with the other lab team. They are still valuable as a comparison to measure how good our own data is.
**Alternatives:** store the details (breaks terms); leave Google out entirely (loses a useful comparison).
**Costs / revisit if:** the maps need a browser API key; it must be restricted to the site's HTTP referrer and never be a server key. Revisit if a research licence is granted.
**Basis:** recorded (`progress_log.md`, README).

### D-07: USGS The National Map as the only basemap (2026-11-12, accepted)
**Decision:** maps use the USGS basemap with the credit line USGS asks for.
**Why:** it is public domain. OpenStreetMap's volunteer tile servers do not allow this kind of use, and CARTO's free tiles now need a key.
**Alternatives:** OSM tiles (policy), CARTO (needs a key), Google tiles (terms, cost).
**Costs / revisit if:** less polished than commercial tiles. Revisit if we need a style that shows more detail at street level.
**Basis:** recorded (project memory; commit `8ef14da`).

### D-06: The map is GeoJSON files plus static pages (2026-11-11, accepted)
**Decision:** maps are generated GeoJSON and static HTML (Leaflet), committed to git and served by GitHub Pages; every place also gets a plain text page.
**Why:** no server to run or pay for; the data and the page always match; and the text pages work with screen readers, which matters for blind and wheelchair users.
**Alternatives:** a map server or vector tiles (too heavy for this size), a web framework (more to maintain).
**Costs / revisit if:** all data ships to the browser, so it will not scale to the whole country. For national scale the map should load per region or from vector tiles (see D-12 and the national plan).
**Basis:** recorded (`progress_log.md`: "Map: GeoJSON only for now"); the scaling note is inferred.

### D-05: DuckDB as the assistant's knowledge base (2026-11-12, accepted)
**Decision:** the assistant reads one DuckDB file (`data/kb/atlas.duckdb`) built from the published map data, with tables `places`, `facts` and `events`.
**Why:**
- *Right kind of questions.* "Nearest accessible restroom" needs a location filter and a distance sort, which vector search alone cannot do (recorded in `assistant_design.md`). DuckDB handles filters, joins and distance, and its spatial extension covers geometry.
- *Zero setup.* It is a single file that runs inside Python, with no database server to install or keep running, so a student can rebuild the whole thing with `make kb`.
- *Fits our data.* It reads Parquet and GeoJSON directly, matching how we store data (D-04).
- *Same data as the map.* Built from the map files, so the assistant answers from exactly what the map shows, and every fact keeps its quote and source.
**Alternatives:** PostgreSQL/PostGIS (stronger for many users writing at once, but needs a server and admin); SQLite/SpatiaLite (also single-file, but weaker for analytics and Parquet); a vector database only (cannot do distance and exact filters); a graph database (no clear gain for this data).
**Costs / revisit if:** one writer at a time and not built for many concurrent users. If the other team's app needs live multi-user queries, or the whole country makes the file very large, move serving to PostGIS (or a read-only API over DuckDB) while keeping DuckDB for analysis.
**Basis:** the "right kind of questions" reason is recorded (`assistant_design.md`, `src/atlas/assistant/kb.py`); the other reasons and the alternatives are inferred (confirm).

### D-04: Parquet and GeoParquet for stored data (2026-11-11, accepted)
**Decision:** processed data is Parquet (GeoParquet for geometry) in `data/processed/<region>/`; documents also as JSON Lines for the text index. The small map outputs stay as GeoJSON in git.
**Why:** compact, typed, and readable from Python, R, DuckDB and QGIS without our code, which matters because another team will use the data.
**Alternatives:** CSV (loses types and geometry), GeoJSON for everything (large, slow), a database dump (needs the same database).
**Costs / revisit if:** not human-readable in a text editor; GeoJSON exports remain for small layers.
**Basis:** recorded (`data_design.md`); reasons partly inferred (confirm).

### D-03: Entities plus observations, with provenance on every fact (2026-11-07, accepted)
**Decision:** everything is stored as entities (places, path segments, ramps, stops) and observations `(entity, attribute, value, signal, source, date, licence)`; website facts also keep a verbatim quote that is machine-checked against the source text.
**Why:** sources disagree (for example Metro codes 2,273 of 2,320 stops as "not possible" while other evidence conflicts), so we must keep every claim with its source instead of one merged value. It also lets us say "unknown" and "last confirmed in 2023", which is central to the research (RQ3 and RQ4).
**Alternatives:** one merged row per place (loses disagreement and provenance); free-text notes only (cannot be computed on).
**Costs / revisit if:** more rows and a merge step is needed to answer questions; the national plan extends the schema (v2) with confidence and evidence fields.
**Basis:** recorded (`study_design.md`, `data_design.md`, `progress_log.md`).

### D-02: Tool-using assistant, not plain RAG (2026-11-11, accepted)
**Decision:** structured questions go to query tools over DuckDB; open questions go to document retrieval; the model writes answers only from what the tools return, with sources.
**Why:** plain retrieval over text cannot do location filters or distance sorting, and an assistant that answers from memory could say "accessible" when it is not, which can strand someone (RQ4).
**Alternatives:** RAG over all text only; a fine-tuned model answering from memory.
**Costs / revisit if:** more engineering (tools, agent loop); needs an API key for the deployed model.
**Basis:** recorded (`assistant_design.md`).

### D-01: Regions are pinned to OSM boundary relations (2026-11-07, accepted)
**Decision:** each region is an OSM relation ID in `config/regions.yaml`, never matched by name.
**Why:** name matching picked the wrong place in the predecessor project ("Manhattan" matched Manhattan, Kansas).
**Alternatives:** name or geocoder lookup each time.
**Costs / revisit if:** adding a region needs one resolved ID; the national plan automates this step.
**Basis:** recorded (`config/regions.yaml` comment).

### D-103: Legend is a small pop-up over the map, in the old compact style (2026-11-27, local, not pushed)
**Decision:** the Legend button opens a pop-up card on the map (four ratings, kinds of place, group marker, one source line) instead of a full side-panel view. Closes with x, Esc or a click outside.
**Why:** the panel view was long (route lines, your-location, credits) and replaced the place list; the owner asked for the old compact legend, easy to use and not crowded.
**Alternatives:** keep the panel view; a modal sheet.
**Costs / revisit if:** route-line and your-location samples are no longer in the legend; add them back if people ask.
**Basis:** owner request.

### D-115: One command per city: `./crawler <city>` (2026-11-29)
**Decision:** `./crawler oxford` (or `crawler oxford` after `pip install -e .`) fetches every no-credential source for that city, writes a log to `data/logs/<city>/<time>.log` (including the web crawler's own output), and prints a per-source summary. `crawler list` shows cities; `--only`, `--skip`, `--dry-run` narrow a run. Code: `src/atlas/city.py`.
**Why:** `atlas fetch all --region oxford` is hard to remember and leaves no log; anyone should be able to run a city.
**Alternatives:** document the old command only; a Makefile target per city.
**Costs / revisit if:** it runs sources one after another (same as `atlas fetch`); failed sources do not stop the run but make the exit code 1. Add parallelism if a city takes too long.
**Basis:** owner request.

### D-116: A city's map page is one line in regions.yaml (2026-11-29)
**Decision:** `map: true` in `config/regions.yaml` makes the map build produce a page, GeoJSON, text pages and switcher entry for that city. `export_map.py` loops over `regions.map_regions()` instead of the literal `("cincinnati", "oxford")`. Dayton is switched on as the test city. Curated exact-name matching (place matches, TrailLink trails) runs only for `tier: full` cities (`regions.curated_regions()`).
**Why:** adding a city meant editing six places in `export_map.py`. Without the curated-only rule, Dayton's OSM trails matched TrailLink names meant for Cincinnati and silently changed Cincinnati's map (caught by comparing output before and after).
**Alternatives:** a per-city HTML template (the pages already render from shared code); a per-city map writer (the combined build takes about 30 s).
**Costs / revisit if:** layers with no data for a city (transit stops, slope) are omitted, so a new city has fewer "getting there" lines; the combined build slows as cities are added. `RATING_REGIONS` and `ROUTING_REGIONS` stay code lists (owner decision on ratings, graphs are committed files).
**Basis:** owner request; Cincinnati and Oxford GeoJSON verified byte-identical before and after.

### D-117: Text-only place pages removed (2026-11-29)
**Decision:** the plain HTML page per place, the A–Z index and the accessible-shows list under `data/map/places/` are no longer generated or committed; `place_pages.py`, the "Text-only page" buttons and the "All places A–Z" links are gone. The assistant's place link now points to the map (`<city>.html#place=<id>`).
**Why:** owner request: not needed. They also doubled the files per city (659 committed pages) every time a city is added.
**Alternatives:** keep them for Cincinnati and Oxford only (offered, owner chose to remove everywhere).
**Costs / revisit if:** one fewer no-JavaScript fallback for screen-reader users (the map itself is built for them, but untested: see the README row on user testing); shared place links now open the map instead of a static page.
**Basis:** owner decision.

### D-118: `crawler add "<City, State>"` registers, fetches and maps a new city (2026-11-29)
**Decision:** one command finds the city's OSM boundary (the first result with admin level 6 to 8), writes the full `config/regions.yaml` entry (`tier: limited`, centre, bbox, zoom, `map: false`), adds the city to every source that already serves all the other limited cities (osm, overture_places, osm_destinations, osm_entrances), fetches them, and only then sets `map: true` and builds the map page. If the three place layers did not arrive, the map stays off and the run exits 1.
**Why:** adding Baltimore took hand-editing two config files; `map: true` before the data exists would make the shared map build fail for every city.
**Alternatives:** `map: true` from the start (breaks the combined build while the data is missing); ask the user to pick among search results (the first administrative result matched for Springfield and Columbus, Ohio, and the chosen relation is printed).
**Costs / revisit if:** a name like "Springfield" without a state can pick the wrong one: always give the state. New cities are `limited` (places only); promoting one to `full` still needs curated place matches.
**Basis:** owner request; unit tests for the config edits, search checked for two cities, the full command not run (it changes config and fetches a whole city).

### D-122: Every source runs in its own process with a time limit (2026-11-30)
**Decision:** `crawler <city>` starts each source as a child process (`python -m atlas.city _run <source> <city>`) and kills its whole process group after 20 minutes (`--time-limit MIN`, `0` = none; `time_limit_min:` on a source overrides it). A killed source shows as TIMEOUT in the summary, gets an error line in `data/ledger/fetch_log.jsonl`, and the run goes on. The child's output is relayed line by line into the run's log.
**Why:** an Overpass request that hung ran for 100 minutes (900 s timeout, retried) and held up the whole city. A timer inside the process did not work: connectors catch `Exception` per page, and Playwright's event loop swallows exceptions raised by a signal, so a rendered-page source ignored it.
**Alternatives:** `SIGALRM` in the same process (tried; failed on the Playwright source); lowering the HTTP timeouts (does not bound a source made of many requests).
**Costs / revisit if:** one extra Python start per source (about a second); the limit is wall-clock, so a source that is slow but healthy needs `time_limit_min:`. Not available for Windows process groups (falls back to killing the one process).
**Basis:** owner request; unit tests, and the real run of a `render: true` source stopped at 6 s with no browser left running.
