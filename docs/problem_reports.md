# Problem reports: how it works, how to turn it on, how the accessibility team uses it

Visitors can press **Report a problem** on any place (in the map popup and in the place details) or on the map as a whole
(bottom of the list). They pick what kind of problem it is, write what happened, and can add a photo from the device or
take one with the camera. Reports are stored in our Supabase database and the accessibility team reads them there.

> **Update (branch `ui/report`, 2026-11-24):** on the new map page the "Report a problem" dialog described below is replaced by
> the one-screen **Rate or report** form (stars 1 to 5, problem chips Blocked, Broken lift, Wrong info, Other, optional comment
> and photo, one Send button). It uses the same database functions; nothing in the SQL changed. A problem needs no typed text:
> the chip name is sent when the comment is empty. Photos go only with a problem. The privacy line is "No name needed. We keep
> your report, device type and page address." and the What we keep sheet lists what is stored. See `docs/ui_components.md`,
> D-77 to D-81 in `docs/decisions.md` and `tests/test_report_form.py`. The text below describes the legacy dialog.

> **Update (2026-12-07, D-136, published):** the place card now shows a place's reports to everyone under **Reported by
> visitors**, like reviews in a map app: a strip of photos, and each report's type, age and the visitor's note. The contact
> and the device details stay private. See "Reports on the place card" below; the SQL script must be run again to turn it on.

> **Update (2026-12-07, D-139, published):** every report now has a severity: **Low, Moderate or High**. A place report
> asks "How severe is it?" under the problem chips once a problem is chosen (optional, nothing chosen for the visitor); a
> street report shows the same three choices on the form itself, with Moderate chosen until the visitor changes it. The
> "I use" choices of a rating gained **None**, for visitors who use no aid. Both `supabase/problem_reports.sql` and
> `supabase/ratings.sql` were run on the live project on 2026-12-07; the published pages get the new form at the next publish.

```mermaid
flowchart LR
    F["Report form<br/>How severe is it?<br/>Low, Moderate, High"]:::built
    F -->|a place problem<br/>optional| P["problem_reports.severity<br/>low, moderate, high or empty"]:::built
    F -->|a street spot<br/>Moderate unless changed| S["street_reports.severity<br/>annoying, hard, blocked"]:::built
    P --> T["Team: review view, dashboard, Excel<br/>shown as Low, Moderate, High"]:::built
    S --> T
    S --> M["Map signs and routes<br/>High means can't get past"]:::built
    classDef built fill:#d4edda,stroke:#2e7d32,color:#111
```

## For visitors (what they see)
1. Tap **Report a problem**. A form opens (a bottom sheet on a phone).
2. Choose one of five kinds: *Something is blocked or broken · The information here is wrong · It is harder to use than
   shown · Something is missing · Something else*.
3. Write a sentence or two. A photo is optional (**Take a photo** on phones, **Choose a photo** everywhere). Contact details
   are optional and only for follow-up questions.
4. **Send report.** They get a reference code (for example `1A2B3C4D`). If sending fails, their text and photo stay in the
   form; closing the form by accident keeps the text for next time.

Accessibility of the form itself: it is a native dialog (keyboard focus stays inside, Escape closes it, screen readers
announce it), every field has a real label and hint, errors are listed in words at the top and next to the field, all
buttons are at least 44 px tall, text is 16 px, and nothing relies on colour alone. It was tested in a real browser with
keyboard, a phone-sized screen and error cases (`tests/test_report_ui.py`).

## Privacy
- No name, account or IP address is stored. A random device id (kept in the visitor's browser) is used only to limit abuse
  (10 reports per device per day).
- The photo is shrunk and re-encoded **in the browser before it is sent**, which removes camera data and GPS position.
  The form tells people to avoid faces and number plates. Photos are stored as small JPEGs (at most 400 KB).
- The optional contact field is shown only to the team. A rating's comment is never shown publicly.
- **Public since D-136:** the problem type and date of a report about a place, and its note and photo when the form said
  "Shown with your problem on this place's page" (reports sent before that wording keep their note and photo private; the
  `is_public` column records it). A note with a web address, email address or phone number is never shown.
- Suggested retention: review reports monthly and delete closed ones with photos after 12 months (decide with the team).

## Turning it on (one time, about 3 minutes, needs the project owner)
1. Open the Supabase project -> **SQL Editor** -> **New query**.
2. Paste the whole of `supabase/problem_reports.sql` and press **Run**. It is safe to run again.
3. Done. The map pages check the database when they load and show the button only when the script has been run, so
   nothing else needs to change and nobody sees a form that cannot save. (Pages are cached by browsers for a short time.)

## For the accessibility team (reading and handling reports)
- **In the team dashboard (the easy way):** open `data/map/dashboard.html` with a team link; see [`team_feedback.md`](team_feedback.md).
- **In the Supabase dashboard:** Supabase -> **Table Editor** -> the view `problem_reports_review` (newest first; `ref`, status,
  kind, place, description, contact, whether there is a photo). To work a report, open the table `problem_reports`, find the
  row (match the `ref`: the first 8 characters of its `id`), and edit **status** (`new`, `in_review`, `needs_info`, `fixed`,
  `wont_fix`, `duplicate`) and **team_notes**.
- **With photos:** run the export (the project owner has the secret key; keep it out of files and out of git):
  ```
  export SUPABASE_SERVICE_KEY='...secret key from Project settings -> API...'
  python scripts/export_reports.py            # add --status new to export only new reports
  open data/private/reports/index.html
  ```
  The same command also writes **`dashboard.html`** (street and place reports together: counts, filters, search, sortable
  columns, map links, photos, a CSV of the rows shown and a **Download Excel** button) and **`reports.xlsx`** (sheets
  Summary, Street reports, Place reports). Use `--no-dashboard` to skip them. Street photos go in `street_photos/`.
  It writes `reports.csv`, a `photos/` folder named by reference code, and a plain `index.html` gallery. The folder is under
  `data/private/`, which git ignores, because it holds personal data.
- **What the categories mean:** *blocked or broken* = something that stops use right now (act first); *wrong information* =
  the map disagrees with reality (fix the data); *harder to use than shown* = the rating is too generous; *missing* = a
  place or detail is not listed; *something else*.

## Reports on the place card (D-136, 2026-12-07)
- **What shows:** on the card, a strip of the visitors' photos to swipe through, then the newest open report of the place
  (type, "3 days ago", the visitor's note, cut to three lines); **See 3 more** opens the rest inside the card and **Show
  fewer** folds them away. Place details lists every report in full (the line "Sent by visitors and not checked by us" was removed with D-137). Tapping a photo opens it large with its note and
  **Previous** / **Next**. A place with no reports shows nothing.
- **How long:** 180 days from the day it was sent, or until the team sets **status** to `fixed`, `wont_fix` or
  `duplicate` in the dashboard. That is also how to **hide a wrong or unsuitable note or photo**: change its status.
- **Notes and photos:** shown without anyone checking them first. The form tells the visitor before they send ("Shown with
  your problem on this place's page. No names or phone numbers."). The database holds back any note that contains a web
  address, an email address or a phone number (its type and date still show). Reports sent before this change show type and
  date only; to show the note and photo of an earlier one (for example the team's own test reports), run in the SQL editor:
  `update problem_reports set is_public = true where id = '...';`
- **Turning it on:** paste the whole of `supabase/problem_reports.sql` into the SQL editor again and press **Run** (safe to
  re-run). It adds the `is_public` column and three functions: `place_reports` (the list for a city), `place_report_photo`
  (one public photo) and `publish_report` (the form marks its own report public). Until then the pages show nothing new.
- **Privacy of the lookup:** the page asks once for the reports of the whole city, so the database is not told which place
  a visitor opens. Only a photo is asked for by place.
- **Trying it without the database:** add `?reportsdemo=1` to the page address: every place shows four sample reports.
- Code: `src/atlas/web/map/reports.js`; tests: `tests/test_place_reports.py`, `tests/test_report_sql.py`.

## What can go wrong and what we did about it
| Risk | Protection |
|---|---|
| Spam or bots | a hidden field robots fill in (the database silently drops those), 10 reports per device per day, length limits, JPEG-only photos up to 400 KB |
| A failed send loses the report | the text and photo stay in the form; each report has its own id, so a retry cannot store it twice |
| Strangers reading reports or photos | the table and view are locked (row-level security, no grants); only the two functions are open to the public key |
| The form shown before the database is ready | the button appears only after `report_ping()` answers |
| Photo shows where someone lives | re-encoding in the browser strips location data; the text tells people to avoid faces and number plates |
| A wrong, rude or personal note or photo on a place card | set the report's status to `wont_fix` or `duplicate` and it disappears; notes with a web address, email or phone number are never shown; 10 reports per device per day |
| An old note or photo shown although its sender was told it would not be | notes and photos are public only when `is_public` is true, and only the new form sets it |

## Limits to know
- The database script was checked by a Postgres parser and by tests that its rules match the form, but **it has not been run
  against the real Supabase project**: please run it and send one test report from a phone, then look at it in the dashboard.
- Photos are stored inside the database rows (simple and reliable with the public key). At about 100 to 300 KB each, a free
  500 MB database holds a few thousand photos; if reports grow beyond that, move photos to Supabase Storage.
- Reports are not moderated. Since D-136 their type, date, note and photo show on the place card; the team decides what else to do with them.

## Weekly backup (added 2026-11-28)
The free Supabase plan has no automatic backups, so `scripts/backup_supabase.py` copies ratings and reports to
`data/private/backups/supabase/` (git ignores it). Each run asks only for rows new or changed since the last run
(`state.json` remembers where it stopped), keeps rows deleted on the server, and logs counts in `backup_log.jsonl`.
`scripts/weekly_backup.sh` runs it with the secret key from the macOS Keychain and then `rclone copy`s the folder to
the `accessibility_map_data` folder of the team Google Drive (override with `ATLAS_BACKUP_REMOTE`, or `none` for local only). Add the key once:
`security add-generic-password -s atlas-supabase-service -a "$USER" -w` (it prompts; the key never goes in a file).
The read also counts as database activity, which helps against the 7-day pause (not guaranteed by Supabase's docs).
The backup holds contact details and photos: store it only in access-controlled storage (never "anyone with the link").
A report a visitor deletes stays in the backup until you remove it by hand. See `docs/database_guide.md`.
