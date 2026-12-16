# Database guide: what we store, how much fits, limits before real users, backups, and how to get data out

Written 2026-11-27 from the repo (code, SQL, docs) and from Supabase's own pricing and pausing pages. Every number is
tagged **measured** (I ran a command on this laptop), **documented** (a source says it, link given), or **estimate**
(my arithmetic, assumptions shown). Check the links in section 9 before you rely on a limit: free plans change.

## 1. Short answers

| Your question | Answer |
|---|---|
| How many GB can it hold? | **Visitor database (Supabase, free): 500 MB.** Local knowledge base (DuckDB): no fixed limit; limited by this laptop (**24 GB free of 228 GB**, measured). |
| How long can it hold data? | Local files: indefinitely (raw files are never deleted). Supabase: **reports are kept 24 months only if someone runs the purge**; nothing runs it automatically. The free project is **paused after about 7 days without activity** and can be restored for **1 year**. |
| Main risks before real users | (1) one attacker or a viral photo day can fill 500 MB; (2) no automatic backup on the free plan; (3) a quiet week pauses the database and the map's rating and report buttons stop; (4) ratings only accept `cincinnati` and `oxford`; (5) the laptop disk is 88 % full. Details in section 5. |
| Do I need a backup? | **Yes, for Supabase** (nothing is backed up for you on Free). The local files are already re-creatable or in git. See section 6. |
| How do I fetch data? | Section 7: dashboard, the export script, the public ratings summary, or DuckDB/Parquet locally. |
| Where do I put it? | Visitor data goes in `data/private/` (git ignores it) and a second copy off the laptop. Never in git. Section 8. |

## 2. We have two kinds of database, not one

```mermaid
flowchart LR
  classDef built fill:#d9f2d9,stroke:#2e7d32,color:#000
  classDef ext fill:#e6e6e6,stroke:#666,color:#000
  classDef plan fill:#dbe8fb,stroke:#1f5fbf,color:#000

  subgraph LOCAL["Your laptop: the evidence store (rebuildable)"]
    RAW["data/raw 2.0 GB<br/>downloaded files, never edited"]:::built
    PROC["data/processed 161 MB<br/>Parquet, the source of truth"]:::built
    KB[("data/kb/atlas.duckdb 1.5 MB<br/>assistant knowledge base")]:::built
    RAW --> PROC --> KB
  end

  subgraph CLOUD["Supabase free plan: visitor data (NOT rebuildable)"]
    RT[("ratings")]:::ext
    PR[("problem_reports<br/>text plus optional photo")]:::ext
    RF[("route_feedback<br/>faces after a walk")]:::ext
  end

  MAP["Map pages on GitHub Pages<br/>static files, no server"]:::ext
  USER["Visitor on a phone"]:::ext
  TEAM["Accessibility team"]:::built

  PROC -->|"make map"| MAP
  USER --> MAP
  MAP -->|"public key: submit only"| RT
  MAP -->|"public key: submit only"| PR
  RT -->|"rating_summary view"| MAP
  PR -->|"secret key: export script"| TEAM
```

Green = exists, grey = external service. The important difference:

- **Evidence store (local):** if the laptop dies you can re-download the sources, apart from some slow work (see section 6). Users never write to it.
- **Visitor data (Supabase):** the only copy. If it is lost, those ratings and photos are gone. This is the part to protect.

Source: `docs/system_overview.md` section 4 ("DuckDB is our database", Supabase is "the only live, multi-user store"), `docs/decisions.md` D-05, D-09, D-24.

## 3. How much fits

### 3.1 Supabase (visitor data): 500 MB

Documented: the Free plan includes **500 MB database size per project**, 1 GB file storage, 5 GB egress (data sent out per month), unlimited API requests, 2 active projects, and **no automatic backups** ([pricing](https://supabase.com/pricing.md)).

```mermaid
flowchart TB
  classDef ok fill:#d9f2d9,stroke:#2e7d32,color:#000
  classDef warn fill:#fff3cd,stroke:#b8860b,color:#000
  classDef bad fill:#f8d7da,stroke:#b02a37,color:#000
  A["500 MB free database"]
  A --> B["Ratings only<br/>about 0.5 to 1 KB per row (estimate)<br/>roughly 500,000 to 1,000,000 ratings"]:::ok
  A --> C["Reports without photo<br/>about 1 to 2 KB (estimate)<br/>hundreds of thousands"]:::ok
  A --> D["Reports with photo<br/>photo up to 250 KB each<br/>about 2,000 to 5,000 photos"]:::warn
  D --> E["Attack or viral day<br/>global cap 200 reports per hour<br/>200 x 250 KB = 50 MB per hour<br/>500 MB in about 10 hours"]:::bad
```

How I got the numbers (estimate, not measured, because the SQL has not been run on the real project, see `docs/problem_reports.md` "Limits to know"):

- A rating row is small: a uuid, a few small integers, a date, a comment up to 500 characters, plus five indexes (`supabase/ratings.sql`). I assume 0.5 to 1 KB per row including indexes.
- A photo is stored **inside the row** as JPEG bytes, at most 250 KB after the browser shrinks it (`supabase/problem_reports.sql`). The repo's own estimate is "100 to 300 KB each, a few thousand photos" (`docs/problem_reports.md`).
- A fresh Supabase project already uses part of the 500 MB for its own system tables. Look at **Dashboard > Reports > Database** for the real starting number.

What happens at the limit: I did not verify this (some Supabase plans switch to read-only); check **Dashboard > Project Settings > Billing** before testing. In practice: new ratings and reports would fail and the form would show an error.

Cheap fix when you get close: move photos to Supabase Storage (1 GB free, 50 MB max file) or compress further. The repo already names this as the plan (D-24).

### 3.2 Local knowledge base and files (measured, 2026-11-27)

```mermaid
pie showData title Local data folder, GB (measured, total about 7.3 GB with code and .git)
  "dem: elevation tiles, re-downloadable" : 3.2
  "raw: downloaded source files" : 2.0
  "processed: Parquet" : 0.16
  "crawl state" : 0.12
  "map: pages and audio" : 0.12
  "everything else" : 0.4
```

| Folder | Size | Rebuildable? | In git? |
|---|---|---|---|
| `data/dem` | 3.2 GB | yes, tile list kept | no |
| `data/raw` | 2.0 GB (1.3 GB of it is `web`) | re-download, but pages change over time | no |
| `data/processed` | 161 MB (Cincinnati 103, DC 43, Dayton 9, Oxford 5) | yes, from raw | no (released separately) |
| `data/kb/atlas.duckdb` | 1.5 MB, 674 places, 972 facts, 221 events | yes, `make kb` | no |
| `data/map` | 116 MB (102 MB is spoken-audio files) | yes, `make map` | yes |
| `data/private` | 6 MB (Google lookups, report exports) | partly | **never** |
| `.git` | 209 MB | it is the history | n/a |

- **DuckDB itself** has no practical size limit for us; the 1.5 MB file is tiny. It is built from the published map data (`make kb`), not written live (`docs/system_overview.md`). It allows **one writer at a time**, so it is a good analysis and assistant database, not a database for many simultaneous users ([DuckDB concurrency](https://duckdb.org/docs/stable/connect/concurrency)); `docs/decisions.md` D-05 records this.
- **Growth estimate (rough):** four regions need 161 MB processed and about 2 GB raw. Cincinnati's metro area is about 2 million people against about 330 million in the US, so a linear guess for the whole country is **tens of GB processed and hundreds of GB raw**. That will not fit on this laptop (24 GB free). `docs/national_data_plan.md` section 0.1 already plans free hosts for raw archives. Treat this as an order of magnitude only.

## 4. How long data is kept

| Data | Kept for | Who deletes it |
|---|---|---|
| Raw downloads, Parquet, history | indefinitely ("Keep all raw history", D-23 area in `docs/decisions.md`; old snapshots may be thinned later) | you |
| Ratings | no retention rule in `supabase/ratings.sql`: kept until deleted | you |
| Problem reports | **24 months**, but only when someone runs `select purge_old_reports();` in the SQL editor. The function exists; there is **no schedule** (`supabase/problem_reports.sql`). The 24 months is still "the owner's proposal to confirm" (D-65 in `docs/decisions.md`, `docs/compliance.md` section 4). | you, manually |
| A visitor's own report | the visitor can delete it from their browser (`delete_problem_report`) | visitor |
| Supabase project itself | paused after about a week of low activity; **restorable for 1 year** after pausing, then it cannot be restored from the dashboard ([pausing doc](https://supabase.com/docs/guides/platform/free-project-pausing)) | Supabase |

```mermaid
flowchart LR
  classDef ok fill:#d9f2d9,stroke:#2e7d32,color:#000
  classDef bad fill:#f8d7da,stroke:#b02a37,color:#000
  A["Project active"]:::ok -->|"about 7 days with low activity<br/>warning email about 1 week before"| B["Paused<br/>map ratings and reports fail"]:::bad
  B -->|"Restore in dashboard<br/>within 1 year"| A
  B -->|"after 1 year"| C["Cannot restore from dashboard<br/>only a backup you made helps"]:::bad
```

## 5. Constraints to settle before real users test it

Ranked by how likely they are to hurt. Items marked **code** I confirmed by reading the repo.

1. **No backup on the free plan** (documented). If you delete a table by mistake or the project is lost, the ratings and photos are gone. Fix: section 6.
2. **The project pauses after about a week of quiet** (documented). A pilot with a weekend gap, or the weeks between test rounds, can pause it. While paused, the map's rating summary and Report button stop working. Fix: open the dashboard weekly during the pilot, or run a tiny scheduled request; restoring is a button click.
3. **Ratings accept only two regions (code).** `supabase/ratings.sql` has `check (region in ('cincinnati','oxford'))`. DC and Dayton exist in `data/processed`, so ratings from those maps would be rejected. Change the check before those pages go to testers.
4. **The abuse cap protects reports but not ratings (code).** Reports have a global cap of 200 per hour and 10 per device per day. Ratings have only 40 per device per day, and the device id is invented by the browser, so a script can create unlimited ids. That is cheap to abuse and small per row, but worth a global cap like the reports one.
5. **Photos can fill the database (estimate above).** 200 reports an hour with 250 KB photos is 50 MB an hour. Consider lowering the hourly cap during the pilot, or moving photos to Storage first.
6. **Retention is not automatic (code).** Add a monthly reminder or schedule `purge_old_reports` (the SQL file says pg_cron can do it). Confirm 24 months with the team (open item in `docs/compliance.md`).
7. **The SQL has never been run on the real project (documented in `docs/problem_reports.md`).** Run both SQL files, send one test rating and one test report with a photo from a phone, and see them in the dashboard before inviting anyone.
8. **Egress (5 GB a month, documented).** Every page load asks for `rating_summary`. Small today; a viral link could add up. Check **Dashboard > Reports** after the first test day.
9. **"No IP address stored" is true of our tables only (code; D-65 and D-80 in `docs/decisions.md`).** Supabase may keep request logs (free plan log retention is 1 day per pricing page). Say that in the consent text if you study people.
10. **The laptop is 88 % full (measured: 24 GB free).** A national crawl or a new region's raw files can stop the pipeline mid-run. Move `data/dem` (3.2 GB, re-downloadable) or raw archives to an external drive first.
11. **Concurrency of DuckDB.** One writer; the assistant only reads, so fine. If the other lab team wants live queries from many users, the repo's plan is a read-only API or PostGIS (D-05), not the DuckDB file.
12. **Keys.** The publishable key in `config/ratings.yaml` is meant to be public. The **secret key** used by the export script must stay out of files and git (the gitleaks hook enforces this).

## 6. Backups: yes, and which ones

```mermaid
flowchart TB
  classDef must fill:#f8d7da,stroke:#b02a37,color:#000
  classDef good fill:#d9f2d9,stroke:#2e7d32,color:#000
  classDef opt fill:#dbe8fb,stroke:#1f5fbf,color:#000
  S[("Supabase<br/>ratings and reports")]:::must
  S -->|"weekly during the pilot<br/>export script or database dump"| L["Local copy in data/private"]:::must
  L -->|"copy"| X["Second place off the laptop<br/>university drive or external disk, private"]:::must
  P["Parquet release, processed files"]:::good -->|"versioned release"| Z["Zenodo or Hugging Face Datasets<br/>public, free"]:::opt
  G["Code, docs, map pages"]:::good -->|"already"| GH["GitHub"]:::good
  R["data/raw"]:::opt -->|"optional, large"| X
```

| What | Is it already safe? | What to do |
|---|---|---|
| Code, docs, map pages, small data | Yes, in GitHub | nothing |
| Parquet in `data/processed` | Only on this laptop | publish a versioned release (the national plan names Zenodo and Hugging Face) or copy to a university drive |
| `data/raw` | Only on this laptop | not urgent for Phase 1 (re-downloadable), but web pages change; copy to external storage when you can |
| `data/kb/atlas.duckdb` | rebuildable in seconds (`make kb`) | nothing |
| **Supabase ratings and reports** | **No** | **do this before the pilot** |

Ways to back up Supabase (all free):

- **Quickest, already in the repo:** `scripts/export_reports.py` writes `reports.csv` plus every photo plus a gallery page under `data/private/reports/` (`docs/problem_reports.md`). It covers **reports only**, not ratings.
- **Everything, one file:** the Supabase CLI can dump the database to SQL, which Supabase itself recommends for Free projects ([backups doc](https://supabase.com/docs/guides/platform/backups)). Typical shape: `supabase db dump --db-url "<connection string>" -f backup.sql` (get the connection string from Dashboard > Connect; keep it secret). Check the doc for current flags. I have **not** run this against your project.
- **Ratings only, by hand:** Dashboard > Table Editor > `ratings` > Export to CSV.
- **Paid option:** Pro includes daily backups kept 7 days ([pricing](https://supabase.com/pricing.md)). Not needed under your $0 rule if you do the weekly export above.

A simple routine: on each pilot Friday run the export, copy the folder to a second location, note the date in `docs/progress_log.md`.

## 7. How to fetch data

```mermaid
flowchart LR
  classDef a fill:#d9f2d9,stroke:#2e7d32,color:#000
  classDef b fill:#dbe8fb,stroke:#1f5fbf,color:#000
  subgraph SB["Supabase"]
    T1["ratings table<br/>locked"]
    V1["rating_summary view<br/>public"]
    T2["problem_reports table<br/>locked"]
  end
  D["1. Dashboard<br/>Table Editor and SQL editor"]:::a
  E["2. scripts/export_reports.py<br/>needs secret key"]:::a
  Q["3. REST call with the public key<br/>summary only"]:::b
  CLI["4. Supabase CLI dump<br/>whole database"]:::b
  T1 --> D
  T2 --> D
  T2 --> E
  V1 --> Q
  T1 --> CLI
  T2 --> CLI
```

### 7.1 Visitor data (Supabase)

1. **Dashboard (no code):** Supabase > Table Editor. Use view `problem_reports_review` for reports (no photo bytes). Edit `status` and `team_notes` in table `problem_reports`. Rows can be exported to CSV from the same screen.
2. **Reports with photos:**
   ```
   export SUPABASE_SERVICE_KEY='<secret key from Project settings > API>'
   python scripts/export_reports.py            # add --status new for new ones only
   open data/private/reports/index.html
   ```
   The secret key lives only in your shell session, never in a file.
3. **Public ratings summary (no secret needed):** the view `rating_summary` is readable with the public key from `config/ratings.yaml`. Standard Supabase REST shape (check the [API docs](https://supabase.com/docs/guides/api)):
   ```
   curl "<url from config/ratings.yaml>/rest/v1/rating_summary?select=*" \
     -H "apikey: <publishable key>" -H "Authorization: Bearer <publishable key>"
   ```
   Raw `ratings` rows (with comments) cannot be read this way by design; use the dashboard, a CLI dump, or the secret key.

### 7.2 Evidence data (local)

```python
import duckdb
con = duckdb.connect("data/kb/atlas.duckdb", read_only=True)
print(con.sql("select * from places limit 5"))                        # tables: places, facts, events
print(con.sql("select * from 'data/processed/oxford/*.parquet' limit 5"))  # DuckDB reads Parquet directly
```

(Use the project's `.venv`; I ran the first query to count rows.) The other lab team gets the same Parquet files plus `docs/data_dictionary.md`, which describes every column. The planned release layout is `release/v{N}/{region}/{table}.parquet` (`docs/national_data_plan.md` section 4).

## 8. Where to put fetched data

| Data | Put it in | Why |
|---|---|---|
| Report exports, photos, ratings with comments | `data/private/…` on the laptop, plus a second private copy (university drive or encrypted external disk) | personal data; git ignores `data/private/` (`.gitignore`); the repo is **public** |
| Aggregated ratings (averages per place, no comments) | fine in `data/` or a release file | no personal data |
| Anything with a secret key or connection string | nowhere: use an environment variable | gitleaks blocks commits with secrets |
| Parquet releases | Zenodo or Hugging Face Datasets (public) | free, versioned, citable (`docs/national_data_plan.md` section 0.1) |

Do not put report photos or contact fields into the public repo, a public release, or a shared chat.

## 9. Sources to check

**Supabase (documented limits)**
- Pricing and Free plan limits, backups, Pro backups: <https://supabase.com/pricing.md> (human page: <https://supabase.com/pricing>)
- Free project pausing (7-day rule, 1-year restore): <https://supabase.com/docs/guides/platform/free-project-pausing>
- Database size changelog (500 MB per project): <https://supabase.com/changelog/33121-relaxing-database-size-limit-on-free-plan-0-5-gb-database-size-per-project>
- Backups: <https://supabase.com/docs/guides/platform/backups>
- REST API: <https://supabase.com/docs/guides/api>

**DuckDB**
- Concurrency (one writer): <https://duckdb.org/docs/stable/connect/concurrency>

**Repo (read these in order if you want the reasoning)**
- `supabase/ratings.sql` and `supabase/problem_reports.sql`: tables, caps (200 reports per hour, 10 per device per day, 40 ratings per device per day), 250 KB photo limit, purge function
- `docs/problem_reports.md`: privacy, the team workflow, "Limits to know"
- `docs/system_overview.md` section 4 and `docs/architecture.md` section 5: the two-layer storage design
- `docs/decisions.md`: D-04 (Parquet), D-05 (DuckDB), D-09 (Supabase ratings), D-24 (reports with photos)
- `docs/compliance.md` section 4: retention
- `docs/national_data_plan.md` sections 0.1 and 4: free storage hosts, release layout
- `scripts/export_reports.py` and `src/atlas/reports_export.py`: the export

**Not checked, from my general knowledge (verify before relying on them):** GitHub's repository and Pages size guidance ([large files](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github), [Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)) and Zenodo's per-record size limit (<https://help.zenodo.org/>). Your map data in git is about 120 MB, well below the usual guidance, but the audio files are the part to watch.

## 10. What I did not verify

- I did not run the SQL on your Supabase project, so row sizes and the starting database size are estimates.
- I did not run a database dump or the REST call; the commands are the documented shapes.
- I did not confirm what Supabase does at exactly 500 MB; read their current docs or test on a throwaway project.
- The national-scale GB figure is a linear guess from population, not from a crawl.
