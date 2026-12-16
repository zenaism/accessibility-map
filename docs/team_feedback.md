# App feedback and the team dashboard

_Built and published 2026-12-08; the Feedback button opened to every visitor on 2026-12-09. Owner of this topic: how visitors and partner testers send feedback about the app, and how the team reads
feedback and visitor reports in one place. The diagram is in [`architecture.md` section 29](architecture.md); the reasons
are in [`decisions.md`](decisions.md) D-148, D-149 and D-157 (open to every visitor). Reports about places and streets themselves are described in
[`problem_reports.md`](problem_reports.md) and [`street_reports.md`](street_reports.md)._

## 1. In short

| | Who | Where | What |
| --- | --- | --- | --- |
| **Feedback button** | every visitor (D-157) | on every map page | says what is not working in the app, or sends an idea, with one optional photo or screenshot |
| **Team dashboard** | the team | [`dashboard.html`](https://zenaism.github.io/accessibility-map/data/map/dashboard.html), one page for every city | reads the feedback and the problems visitors reported, marks reports as resolved, exports |

## 2. The Feedback button (for everyone)

- **Who sees it.** Everybody (D-157; until then only partner testers, D-148). Feedback from a visitor is stored under
  the open code `everyone`, a row of `partner_links` like any other: while it is switched on, every map page shows the
  button. A browser that once opened a partner link (`...cincinnati.html?partner=<code>`) sends under that partner's
  code while it is switched on, so the dashboard still tells partners apart. `?feedbackdemo=1` shows the button and
  sends nothing.
- **Limits against misuse** (in `submit_app_feedback`, unchanged): 10 messages a day from one device, 200 an hour from
  everybody together, a hidden field that robots fill in, 500 characters, one photo of at most 400 KB.
- **The form.** One screen: Problem or Idea (optional), the words (5 to 500 characters), one photo or screenshot
  (optional). The photo is made smaller and its location data is removed in the browser before it is sent.
- **What comes back.** Under "Your feedback" the tester sees the status the team set (To do, Working on it, Fixed) and
  a one-line reply, on the device that sent it. They can delete their own feedback there.
- **What is stored.** The words, the kind, the photo, the page and view it was sent from, the browser type, the partner
  code and a random id of the device. No name, account, position or IP address. Feedback is never shown on the map.

To add a partner (Supabase, SQL editor; pick a code that is hard to guess, and keep codes out of this repository):

```sql
insert into public.partner_links (code, name) values ('<code>', '<organization>');
update public.partner_links set active = false where code = '<code>';   -- switch a link off
update public.partner_links set active = false where code = 'everyone'; -- close feedback for the public (partner links keep working)
```

## 3. The team dashboard

Open `data/map/dashboard.html`. The logo in the top bar goes back to the map.

**Map reports** (problems visitors reported on places and streets)

- **List:** a table with the problem and its words, the severity (Low, Moderate, High, or N/A), the location with the
  city and state, when it was reported, and a round tick to resolve it. A click on a row opens the details.
- **Map:** the reports of one city as numbered pins beside their cards. The map stays in place while the list scrolls
  and pages; a plain scroll does not zoom it (use + and -, pinch, or Ctrl and scroll).
- **Mark as resolved** hides a report from the public map and from the routes. Nothing is deleted: the report stays in
  the dashboard and in the exports, and **Reopen** puts it back. A message with Undo follows every change.
- **Filters:** search, city, dates (also a From and To range), severity, sort. A filter that is on is tinted, the
  count says "9 of 27 reports", and Clear removes them all. Pages of 10, 25 or 50.

**App feedback** (what testers sent)

- A board with three columns: **To do**, **Working on it**, **Fixed**. Drag a card to another column or use the small
  status menu in its corner. The tester sees the new status under their feedback.
- Five cards a column, with Previous and Next.

**Details** open as a window over the page (click a row or a card): the main action on top, the title, a list of
fields, the description, the photos (a click shows one big), a small map of the spot or a link to the place on the map,
a reply the tester sees (feedback only, up to 200 characters) and a note only the team sees. Escape, the X or a click
beside the window closes it.

**Export:** "Export CSV" and "Export Excel" save what the filters show. The Excel file is made in the browser and holds
the photos (made smaller, about 2 MB for 27 reports with 44 photos).

## 4. Who gets in

- A **team link per device**: `dashboard.html#team=<key>`. The page moves the key into the browser's own storage and
  removes it from the address at once. The database stores only the SHA-256 of the key, so a link cannot be rebuilt
  from the table, and each device can be switched off on its own.
- Every database function the page calls checks the key first and answers nothing without it. The tables stay closed
  to the browser. The contact a visitor may have left is never sent to the page.
- The page asks search engines not to list it (`noindex`). `?dashdemo=1` opens it with made-up data and saves nothing.

```sql
select public.team_add_device('<name of the device>');   -- the answer is the key, shown this once
select name, active, created_at, last_seen from public.team_devices order by created_at;
update public.team_devices set active = false where name = '<name of the device>';
```

**From the map to the dashboard.** In a browser that holds a team key, the map pages show a **Dashboard** link: in the
top bar on a computer, as a small list icon next to the theme switch on a phone. Visitors without a key see nothing.
The link only opens the page; the dashboard still checks the key (D-150).

A key works for the site it was opened on: the published site and a local copy each need their own link.

## 5. Turning it on

1. Run `supabase/app_feedback.sql`, then `supabase/team_dashboard.sql`, in the Supabase SQL editor (after
   `problem_reports.sql` and `street_reports.sql`). Both are safe to run again. **Both were run on the project on 2026-12-08.**
2. Add a partner link (section 2) and a team device (section 4).
3. `python scripts/rerender_maps.py` rebuilds the map pages and `dashboard.html`.

## 6. Files and tests

| What | Where |
| --- | --- |
| Feedback button and form | `src/atlas/web/report/feedback.js`, `feedback.css` (loaded by `src/atlas/report_form.py`) |
| Dashboard page | `src/atlas/dashboard_page.py`, `src/atlas/web/dashboard/dashboard.js`, `dashboard.css` |
| Dashboard link on the map | `src/atlas/map_app.py` (`_team_link`, `_team_js`), `src/atlas/web/map/map.css` |
| Database | `supabase/app_feedback.sql`, `supabase/team_dashboard.sql` |
| Tests | `tests/test_app_feedback.py`, `tests/test_team_dashboard.py` (browser tests, accessibility checks, SQL checks) |

Both SQL scripts were also run in a local Postgres (PGlite) before they went to the project.

## 7. Limits to know

- Anyone who holds a team link can read the reports and their photos and can resolve or reopen them. There are no
  personal accounts: the database knows the device's name and when it was last seen, not who clicked.
- The older local export (`python scripts/export_reports.py`, see [`problem_reports.md`](problem_reports.md)) still
  works and needs the service key; the dashboard needs no key file and no command line.
- The page-drawn drop-down menus open below their button in Chrome and Edge; other browsers show their own menus.
- On a phone the Map view is one scrolling page (the fixed map is for wide screens).
- The Excel file was read back by a test, not opened in Excel itself.
