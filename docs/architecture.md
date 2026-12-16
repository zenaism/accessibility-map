# System architecture (diagrams)

Mermaid diagrams, so they render in Obsidian and on GitHub and stay diffable as text. Colour key used in every diagram: **green = exists today** (Cincinnati and Oxford pipeline), **blue = planned** in [`national_data_plan.md`](national_data_plan.md), **grey = external**. Reasons behind the choices are in [`decisions.md`](decisions.md).

The README carries three simplified copies of the system, crawler and assistant diagrams for outside readers (checked against `src/atlas/` on 2026-11-23). This file stays the full version; update both when the system changes.

## 1. The big picture: four layers

Data flows left to right through four layers. Each layer has one job, and the layer below only trusts what the layer above passes down.

```mermaid
flowchart LR
  L1["<b>📥 1 SOURCES</b><br/>where facts live<br/><br/>🗺️ Open maps<br/>OSM · Overture · elevation<br/><br/>🏛️ Government<br/>GIS · 311 · transit · ADA plans<br/><br/>🌐 Websites<br/>venues · tourism · hospitals<br/><br/>📄 Documents<br/>PDFs · posters · maps<br/><br/>💬 People<br/>ratings · forums"]
  L2["<b>⚙️ 2 COLLECT</b><br/>find · fetch · check<br/><br/>🔎 Discover sources<br/><br/>🤖 Auto-approve by score<br/><br/>⬇️ Fetch and save raw<br/><br/>🧪 Completeness checks"]
  L3["<b>🧠 3 UNDERSTAND</b><br/>files become facts<br/><br/>📖 Read<br/>text · OCR · vision<br/><br/>🧾 Facts with<br/>quote and source<br/><br/>📍 Match to real places<br/><br/>⚖️ Fuse<br/>conflicts · confidence"]
  L4["<b>📦 4 SERVE</b><br/>who uses it<br/><br/>🗃️ Release files<br/>for the other lab team<br/><br/>🤖 Assistant<br/>answers questions<br/><br/>🗺️ Public map<br/>and text pages<br/><br/>📊 Research papers"]
  L1 ==> L2 ==> L3 ==> L4

  classDef built fill:#d4edda,stroke:#2e7d32,stroke-width:2px,color:#111
  classDef mixed fill:#e0f2fe,stroke:#0369a1,stroke-width:2px,color:#111
  class L1,L2,L3,L4 mixed
```

Each box is one layer: the list inside is what it holds or does. Cincinnati and Oxford already run most of layers 1 to 3 plus the map and the assistant tools; discovery, review, completeness checks, matching and fusion, and the release files are planned. See the detailed diagrams below for each part.


## 1b. One fact's journey (a concrete example)

This is what happens to a single sentence on a zoo's website, from the web page to an answer.

```mermaid
flowchart LR
  W["🌐 Zoo website<br/>'Accessibility' page"] --> F["⬇️ Fetched and saved<br/>exactly as received<br/>+ date + hash"]
  F --> R["📖 Read<br/>'Main paths are paved<br/>and wheelchair accessible'"]
  R --> Q{"Quote really<br/>on the page?"}
  Q -- no --> X["🗑️ Dropped"]
  Q -- yes --> O["🧾 Fact<br/>place: Zoo<br/>attribute: paths<br/>value: accessible<br/>confidence: medium"]
  O --> M["📍 Matched to the<br/>Zoo on the map<br/>by name and location"]
  M --> U["⚖️ Compared with<br/>OSM and other sources"]
  U --> A["🤖 Assistant:<br/>'The zoo says main paths are<br/>accessible (zoo website, 2026).<br/>Jungle Trails: unknown.'"]

  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#111
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef bad fill:#fde2e2,stroke:#b91c1c,color:#111
  class W,F,R,Q,O,M built
  class U,A planned
  class X bad
```

## 2. Discovery: how new sources are found without hand-picking

Four routes feed one candidate table. Nothing reaches the release without passing review.

```mermaid
flowchart TB
  R["Region added: name, FIPS, OSM relation"]
  R --> A & B & C & D
  A["A Open-data catalogs: Data.gov, Socrata, ArcGIS Hub, Mobility Database"]
  B["B Government site crawl: .gov seeds, sitemap, link scoring"]
  C["C Place-driven: OSM and Overture POIs, website tag, accessibility pages"]
  D["D Templated search queries via a search API"]
  A & B & C & D --> CAND[("source_candidates table")]
  CAND --> T["Triage: LLM reads metadata and a short sample only"]
  T --> V{"Automated checks: inside region, geometry, sane values, licence, robots.txt"}
  V -- fail --> REJ["Rejected, remembered so not re-proposed"]
  V -- pass --> H{"Trust engine: score the source"}
  H -- "Tier D" --> REJ
  H -- "Tier A or B" --> REG["Added to source registry sources.yaml"]
  REG --> F["Fetch and ingest"]
  H -. accepted mappings become examples .-> T

  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#111
  class R,A,B,C,D,CAND,T,V,H,REG,F planned
  classDef bad fill:#fde2e2,stroke:#b91c1c,color:#111
  class REJ bad
```

## 3. Multimodal extraction: from raw file to checked claims

Every input type ends as the same thing: claims with a quote or image region, so anyone, or any later check, can verify the original.

```mermaid
flowchart LR
  RAW[("Raw store: file plus manifest, hash, licence")] --> TYPE{"What is it?"}
  TYPE -->|HTML page| H1["Main content to markdown, split by heading"]
  TYPE -->|Text PDF| H2["Text and tables with page and bbox"]
  TYPE -->|Scanned PDF, poster, flyer| H3["OCR plus vision model for layout and meaning"]
  TYPE -->|Map, floor plan, signage photo| H4["Vision model lists access features, with confidence"]
  TYPE -->|Table or barrier inventory| H5["Table parser, one row per barrier"]
  TYPE -->|Structured API or GIS layer| H6["Field mapping from sources.yaml"]
  H1 & H2 & H3 & H4 & H5 --> CL["LLM turns chunks into typed claims against attributes.yaml"]
  CL --> Q{"Quote really appears in source text, or image region exists?"}
  Q -- no --> DROP["Claim dropped"]
  Q -- yes --> CONF["Confidence score and extraction method recorded"]
  H6 --> OBS
  CONF --> OBS[("observations table")]

  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#111
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  class H1,H2,H3,H4,H5,CL,Q,CONF,TYPE planned
  class RAW,H6,OBS built
  classDef bad fill:#fde2e2,stroke:#b91c1c,color:#111
  class DROP bad
```

## 4. Data model: what the tables are and how they connect

Every fact is an observation tied to an entity and a source. We keep all observations, including ones that disagree.

```mermaid
erDiagram
  REGION ||--o{ ENTITY : contains
  ENTITY ||--o{ OBSERVATION : "has facts"
  SOURCE ||--o{ OBSERVATION : "provides"
  SOURCE ||--o{ DOCUMENT : "fetched as"
  DOCUMENT ||--o{ OBSERVATION : "evidence for"
  DATASET_CARD ||--|| SOURCE : "describes"
  ENTITY ||--o{ MATCH : "linked by"
  MATCH }o--|| OBSERVATION : "attaches"

  REGION { string region_id string osm_relation string fips }
  ENTITY { string entity_id string type string name geometry geom }
  OBSERVATION { string attribute string value string signal float confidence string method date observed_at string quote }
  SOURCE { string source_id string url string licence string connector }
  DOCUMENT { string doc_id string sha256 string media_type date fetched_at }
  DATASET_CARD { int rows string fields float coverage date freshness }
  MATCH { float score string basis string status }
```

## 5. Storage and release: what the other team receives

```mermaid
flowchart TB
  subgraph LOCAL["Working storage (not published)"]
    RAWF["raw/region/source/date: original files plus manifest.json"]
    WORK["processed/region: Parquet and GeoParquet"]
  end
  subgraph REL["Release v N (published)"]
    T1["entities.parquet"]
    T2["observations.parquet"]
    T3["documents.parquet"]
    T4["sources and dataset cards"]
    T5["data dictionary, changelog, LICENSES manifest"]
  end
  RAWF --> WORK --> REL
  REL --> K["DuckDB knowledge base plus text-chunk embeddings"]
  REL --> M["GeoJSON map files and text pages for GitHub Pages"]
  REL --> TEAM["Other lab team's app: reads files, no code from us needed"]
  REL -. later if needed .-> API["Read-only API over DuckDB"]
  K --> AST["Accessibility assistant"]
  M --> VIS["Public maps"]

  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#111
  class RAWF,WORK,K,M,AST,VIS built
  class T1,T2,T3,T4,T5,TEAM,API planned
```

## 6. Assistant at question time

The model never answers from memory. It calls tools; the tools return records with sources; the answer is written only from those records.

_Update 2026-11-20: with no funding for a hosted model, the assistant is built as a fixed pipeline (plan, run tools, compose, verify) with a rules version and a small-local-model version; see section 12 and [`assistant_build_spec.md`](assistant_build_spec.md). The diagram below shows the principle (tools first, sources on every claim), not the final design._

```mermaid
sequenceDiagram
  actor User as Wheelchair user
  participant LLM as Assistant model
  participant Tools as Query tools
  participant DB as DuckDB
  participant Docs as Document index
  User->>LLM: "Nearest accessible restroom open now, I use a power chair"
  LLM->>Tools: locate(my location)
  Tools-->>LLM: lat, lon, region
  LLM->>Tools: find_places(restroom, near, radius, accessible stall)
  Tools->>DB: filter plus distance sort
  DB-->>Tools: ranked places with facts, quotes, dates, sources
  Tools-->>LLM: records with evidence
  opt open question or detail missing
    LLM->>Docs: search(entity, "door width")
    Docs-->>LLM: passages with source and date
  end
  LLM-->>User: Answer with source, date, and "unknown" where data is missing
```

## 7. Adding a new region (what "region in a box" means)

One command per place; the same steps for Maryland, DC, Dayton and later every state.

```mermaid
sequenceDiagram
  actor You
  participant CLI as atlas region add
  participant Geo as Census TIGER and OSM
  participant Disc as Discovery
  participant Rev as Trust engine
  participant Pipe as Fetch, extract, fuse
  participant Rel as Release and coverage report
  You->>CLI: add "Washington DC"
  CLI->>Geo: resolve boundary, FIPS, OSM relation
  Geo-->>CLI: pinned region entry
  CLI->>Disc: run routes A to D
  Disc-->>Rev: candidate sources with draft mappings
  Rev->>Rev: score each source, auto-approve tiers A and B
  Rev->>Pipe: accepted sources only
  Pipe->>Rel: observations, dataset cards, coverage per attribute
  Rel-->>You: "What can the assistant answer here" report
```

### 7b. Adding a city's map page (2026-11-29)

A city gets a detailed map page by one line in `config/regions.yaml`: `map: true`. `crawler add "City, State"` does the whole registration, fetch and switch-on (D-118). The map build
(`export_map.write`) loops over those cities; nothing in the code names a city any more.

```mermaid
flowchart LR
  A["./crawler dayton<br/>fetch every source, log the run"] --> B["data/processed/dayton/*"]
  C["regions.yaml<br/>map: true"] --> D["export_map.write()<br/>loops over map: true cities"]
  B --> D
  D --> E["dayton.html, dayton_atlas.geojson,<br/>places/dayton/*, city switcher entry"]
  F["tier: full<br/>(curated place and trail matches)"] -.-> D
```

What a new city gets from open data alone: places (OSM + Overture), restrooms, entrances and tagged places,
and "getting there" lines for whatever it has. A layer that has no data for the city (transit stops, slope)
is left out and is **never** reported as "none nearby" (pages carry `transit_data: false`).
Curated matching (`place_matches.yaml`, TrailLink lists) runs only for `tier: full` cities, because exact
names would otherwise match another city's places. Directions (`ROUTING_REGIONS`) and ratings
(`RATING_REGIONS`, tied to `supabase/ratings.sql`) stay explicit code lists, by owner decision.

## 8. Review states for a source

```mermaid
stateDiagram-v2
  [*] --> new: discovered
  new --> triaged: LLM reads metadata
  triaged --> rejected: checks fail or low relevance
  triaged --> needs_review: checks pass
  needs_review --> approved: score is Tier A or B
  needs_review --> rejected: score is Tier D, or Tier C is quarantined
  approved --> ingested: fetched and extracted
  ingested --> stale: past refresh date
  stale --> ingested: re-fetched
  ingested --> retired: source gone or licence changed
  rejected --> [*]
  retired --> [*]
```

## 9. Fetching everything: the crawl and its completeness gates

The goal is that nothing we might need is silently missed. Every URL we learn about gets a final status, and a source is not "done" until the gates pass.

```mermaid
flowchart TB
  SEED["Seeds: approved source URLs"] --> FR[("Frontier: every URL seen, with a status")]
  MAP["sitemap.xml and robots.txt sitemaps"] --> FR
  FEED["RSS, Atom and calendar feeds"] --> FR
  ARCH["Wayback and Common Crawl URL lists for the same domain"] --> FR
  FR --> SCOPE{"In scope? same site, allowed by robots.txt, within depth and budget"}
  SCOPE -- no --> SK["Recorded as skipped with a reason"]
  SCOPE -- yes --> FET["Fetch with retries, rate limit, ETag"]
  FET --> KIND{"What came back?"}
  KIND -->|static HTML| EXT["Save raw and extract links"]
  KIND -->|needs JavaScript or hidden content| REN["Headless browser: render, expand tabs and accordions, click load more"]
  KIND -->|PDF, image, spreadsheet| DOC["Save file and register as document"]
  KIND -->|error, login wall, soft 404, empty| FAIL["Recorded as failed with a reason"]
  REN --> EXT
  EXT --> LINKS["New links, pagination, embedded files, iframes"]
  LINKS --> FR
  FR --> DONE{"Frontier empty or budget reached?"}
  DONE -- no --> SCOPE
  DONE -- yes --> GATES["Completeness gates, see next diagram"]

  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#111
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef bad fill:#fde2e2,stroke:#b91c1c,color:#111
  class SEED,MAP,FEED,ARCH,FR,SCOPE,REN,LINKS,DONE,GATES planned
  class FET,KIND,EXT,DOC built
  class SK,FAIL bad
```

## 10. Completeness gates: how we know we got everything

Each gate compares what we fetched with an independent measure of what exists. Anything that does not match goes to the gap queue instead of being ignored.

```mermaid
flowchart LR
  G0["Crawl finished"] --> C1 & C2 & C3 & C4 & C5 & C6
  C1["1 Status audit: every URL fetched, failed or skipped, none unknown"]
  C2["2 Sitemap coverage: share of sitemap URLs fetched"]
  C3["3 Count check: API or GIS reports total rows, compare with rows saved"]
  C4["4 Archive check: URLs in Wayback or Common Crawl that we never saw"]
  C5["5 Keyword audit: site search for wheelchair, accessible, ADA, ramp, elevator finds pages we did not fetch"]
  C6["6 Sample audit: random pages outside the crawl, LLM and person check if relevant"]
  C1 & C2 & C3 & C4 & C5 & C6 --> R{"All gates pass?"}
  R -- yes --> OK["Source marked complete, dated, coverage recorded"]
  R -- no --> GAP[("Gap queue")]
  GAP --> A1["Retry with backoff"]
  GAP --> A2["Re-fetch with headless browser"]
  GAP --> A3["Raise depth or budget"]
  GAP --> A4["Ask the owner for the data or hand-collect"]
  GAP --> A5["Mark as blocked, record why, show in report"]
  A1 & A2 & A3 --> G0
  A4 & A5 --> REP["Coverage report per source and region"]
  OK --> REP
  REP --> HUM["Gaps listed in the release notes, nothing hidden"]

  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#111
  classDef bad fill:#fde2e2,stroke:#b91c1c,color:#111
  class G0,C1,C2,C3,C4,C5,C6,R,OK,GAP,A1,A2,A3,A4,A5,REP,HUM planned
```

## 11. The zero-budget stack: which free tool does each step

Spend compute only where it pays: cheap rules first, small local models only on pages that pass, cache everything.

```mermaid
flowchart LR
  subgraph FIND["Find"]
    F1["OSM and Overture website fields"]
    F2["Open-data catalog APIs"]
    F3["sitemaps, Wayback and Common Crawl indexes"]
  end
  subgraph GET["Fetch"]
    G1["Python requests and a polite crawler"]
    G2["Playwright headless browser for JavaScript pages"]
  end
  subgraph READ["Read"]
    R1["Rules: keywords and section headings"]
    R2["PDF parsers: PyMuPDF, pdfplumber, Docling"]
    R3["OCR: Tesseract or PaddleOCR"]
    R4["Local open model on pages that passed the rules"]
    R5["Local vision model only on relevant images"]
  end
  subgraph KEEP["Store and share"]
    K1["Local disk raw files and Parquet"]
    K2["DuckDB file"]
    K3["Zenodo, Hugging Face or GitHub releases"]
  end
  FIND --> GET --> R1
  R1 -->|not relevant| SKIP["Skipped, recorded in coverage report"]
  R1 -->|relevant| R2 & R3
  R2 & R3 --> R4
  R3 -->|image content| R5
  R4 & R5 --> HC["Automatic checks: quote, double extraction, entailment"]
  HC --> K1 --> K2 --> K3
  CACHE[("Cache by content hash: nothing processed twice")] -.-> R4
  CACHE -.-> R5

  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#111
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  class F1,F2,F3,G2,R1,R4,R5,HC,K3,CACHE planned
  class G1,R2,R3,K1,K2 built
  classDef bad fill:#eeeeee,stroke:#777,color:#111
  class SKIP bad
```

## 12. Delivery: from build to what people use (Openway Assistant and routing)

How the pieces fit from collecting data to the screen. **Green = exists today, blue = planned** (see [`archive/routing_in_browser_plan.md`](archive/routing_in_browser_plan.md), [`archive/assistant_plan.md`](archive/assistant_plan.md) and [`assistant_build_spec.md`](assistant_build_spec.md)). First scope: **Cincinnati and Oxford**; nothing is Ohio-specific in the code, regions come from `config/regions.yaml`, so more regions can be added later.

```mermaid
flowchart TD
  subgraph BUILD["Build time (laptop, run weekly with make refresh)"]
    S["Sources<br/>OpenStreetMap, Overture, city data,<br/>venue websites, events, 311"]:::ext
    C["Collect and read<br/>connectors and crawler"]:::built
    F["Extract facts<br/>each with a quote and source"]:::built
    T["Trust engine<br/>rates every source and fact"]:::built
    KB[("Knowledge base<br/>DuckDB")]:::built
    S --> C --> F --> T --> KB
  end

  subgraph EXPORT["Exported files (static)"]
    E1["Map data and place pages<br/>GeoJSON, HTML"]:::built
    E2["Walking network<br/>with costs per profile"]:::planned
    E3["Assistant data<br/>places, facts, events"]:::planned
  end
  KB --> E1
  KB --> E2
  KB --> E3

  subgraph SITE["Static website (GitHub Pages, free)"]
    M["Map and list"]:::built
    D["Directions panel<br/>route search in the browser"]:::planned
    A["Openway Assistant<br/>guided mode, no model"]:::planned
  end
  E1 --> M
  E2 --> D
  E3 --> A
  A -. "show on map" .-> M
  A -. "route here" .-> D
  M --> D
  M --> RP["Report a problem<br/>Supabase"]:::built
  A -.-> RP

  subgraph LAB["Research stack (your laptop only)"]
    P["Pipeline: plan, run tools,<br/>compose, verify"]:::planned
    O["Small local model<br/>Ollama"]:::planned
    EV["Evaluation<br/>question bank, trap tests"]:::planned
    KB --> P
    P <--> O
    P --> EV
  end

  classDef built fill:#d4edda,stroke:#2e7d32,stroke-width:2px,color:#111
  classDef planned fill:#e0f2fe,stroke:#0369a1,stroke-width:2px,color:#111
  classDef ext fill:#eeeeee,stroke:#777,color:#111
```

Reading it:

- **One build, three outputs.** The knowledge base feeds the map files, the walking network and the assistant data in the same build, so they never disagree.
- **The public site needs no server and no paid model.** Routing and the assistant's guided mode run in the visitor's browser from the exported files, and questions never leave the device.
- **The research stack is separate.** The same four-step pipeline runs on the laptop with a small local model, so we can measure what a model adds over rules alone.
- **Answers lead to actions.** The assistant can show places on the map, open the Directions panel for a place, or open the report form.
- **Freshness.** The site shows the snapshot date. Events and other fast-changing data are only as fresh as the last `make refresh`; a scheduled refresh is a pending decision.

## 13. UX flows (owner's 8 changes, 2026-11-23)

Full reasoning in [`archive/ux_brief.md`](archive/ux_brief.md). **Green = exists today, blue = planned.**

```mermaid
flowchart TD
  M["Map, clean start<br/>search, chips, Near me"]:::built --> R1["Results on map and list"]:::built
  M --> SV["Saved places page<br/>restore link"]:::plan
  R1 --> D["Details: key answer first"]:::plan
  SV --> D
  D -->|"More details"| D2["All facts and sources"]:::plan
  D --> RT["Directions panel"]:::built
  RT -->|"Start"| NV["Navigate: live dot, direction,<br/>spoken steps, off-route alert, re-route<br/>location stays on the device"]:::plan
  M --> A["Assistant chat<br/>short answer, one card, More"]:::plan
  A -->|"Speak"| V["Voice: tap, tap, edit, send"]:::plan
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef plan fill:#e0f2fe,stroke:#0369a1,color:#111
```

## 14. Branch layout for build sessions (2026-11-24)

```mermaid
flowchart TD
  OM["origin/main: has the UI (PR 1, routing, saved places, voice)"]:::built
  OM --> BASE["integration/ui-base: build sessions branch from here"]:::built
  LM["local main: old copies plus uncommitted daily card files, not merged"]:::ext
  WIP["wip/panel-fixes: committed integration edits"]:::built
  TAGS["backup tags: old local branch tips"]:::ext
  WIP -->|"cherry-pick"| BASE
  LM -.->|"73a7b20 cherry-pick"| BASE
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef ext fill:#eee,stroke:#888,color:#111
```

## 15. UI foundation and event contracts (B0, 2026-11-24)

```mermaid
flowchart TD
  F["ui_foundation.py<br/>Harbor CSS, icon sprite, JS"]:::built
  ASSETS["web/foundation<br/>tokens light and dark, Figtree, Lucide"]:::built --> F
  F --> TH["atlasTheme.get and set<br/>Light default, stored on device"]:::built
  F --> EV["atlas events on document"]:::built
  F --> CH["ui_checks: contrast, targets, names,<br/>requests, scroll"]:::built
  TAB["Tab bar and place card"]:::built -->|"atlas:open-report"| B2["B2 Report form"]:::plan
  TAB -->|"atlas:open-saved"| B1["B1 Map and Saved"]:::plan
  TAB -->|"atlas:open-ask"| B3["B3 Chat"]:::plan
  B4["B4 City switcher"]:::plan -->|"atlas:region-changed"| B1
  TH -->|"atlas:theme-changed"| ANY["any screen"]:::plan
  F -.->|"no third party requests"| EXT["Fonts and icons<br/>from this repo only"]:::ext
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef plan fill:#e0f2fe,stroke:#0369a1,color:#111
  classDef ext fill:#eee,stroke:#888,color:#111
```

## 16. The map app (B1, 2026-11-24)

```mermaid
flowchart TD
  DATA["Map data in the page<br/>places, ratings, saved routes"]:::built --> APP["map_app.py<br/>map.css, map.js, nav.js"]:::plan
  FOUND["ui_foundation<br/>CSS, icons, theme, events"]:::built --> APP
  APP --> S["Search, results, place card,<br/>details, legend"]:::plan
  APP --> SV["Saved places<br/>snapshot, needs a look, restore link"]:::plan
  APP --> RT["Route here"]:::plan
  RT --> W["Walking graph in a Web Worker<br/>routing.js, directions.js"]:::built
  RT -.->|"graph file missing"| SR["Saved route of the place"]:::built
  RT --> NAV["Live navigation<br/>position, compass, step banner"]:::plan
  NAV -->|"arrived: five faces, one tap"| FB[("Supabase route_feedback<br/>score, place, route length")]:::ext
  GPS["Phone location and compass<br/>stay on the device"]:::ext --> NAV
  APP -->|"atlas:open-report"| B2["B2 Report"]:::plan
  APP -->|"atlas:open-ask"| B3["B3 Chat"]:::plan
  SV -->|"localStorage atlas-favs"| DEV["This device"]:::ext
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef plan fill:#e0f2fe,stroke:#0369a1,color:#111
  classDef ext fill:#eee,stroke:#888,color:#111
```

```mermaid
stateDiagram-v2
  [*] --> Preview: Route here
  Preview --> Locating: Start
  Locating --> Following: first position
  Locating --> Denied: permission refused
  Locating --> NoSignal: 15 s without a position
  NoSignal --> Following: a position arrives
  Following --> Rough: accuracy over 50 m
  Rough --> Following: accuracy better
  Following --> Stopped: Stop
  Following --> IdleStop: 5 min without a touch
  Following --> Arrived: within 25 m
  Stopped --> Locating: Resume
  IdleStop --> Locating: Resume
  Arrived --> [*]
  Denied --> [*]: steps by hand, Close
```

### 16.1 Phone: an open route fills the screen with the map (D-143, 2026-12-07)

On a screen narrower than 900 px the route view hides the app bar, the search, the buttons, the Legend and the tab bar. The states are the same as above; this shows what is on screen in each. Wider screens keep the panel.

```mermaid
flowchart LR
  CARD["Place card<br/>search, buttons, tab bar shown"]:::built -->|"Route here"| PREV["Preview<br/>whole route on the map<br/>slim card: time, bus stop, Start, Steps"]:::built
  PREV -->|"Steps or handle"| PMORE["Rest of the sheet<br/>voice, all steps, notes"]:::built
  PREV -->|"Start"| LIVE["Following<br/>banner on top: next step, then the one after<br/>bar below: Stop, time left, Steps"]:::built
  LIVE -->|"Steps or handle"| LMORE["Rest of the sheet<br/>Previous, Next, voice, all steps"]:::built
  LIVE -->|"map dragged"| FOLLOW["Round Follow me button"]:::built
  FOLLOW -->|"tap"| LIVE
  LIVE -->|"Stop"| STOP["Stopped<br/>Resume, All steps, Back"]:::built
  STOP -->|"Resume"| LIVE
  LIVE -->|"within 25 m"| ARR["You are here<br/>Details, Report, Back"]:::built
  PREV -->|"Back"| CARD
  STOP -->|"Back"| CARD
  BUS["Bus operator's field<br/>wheelchair boarding 1, 2 or 0"]:::ext -.->|"badge: boarding, no boarding, not known"| PREV
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef ext fill:#eee,stroke:#888,color:#111
```

## 17. Rate or report (B2, 2026-11-24)

```mermaid
sequenceDiagram
  participant P as Person
  participant T as Report tab or place card
  participant F as Rate or report form
  participant D as This device
  participant S as Supabase functions
  P->>T: Tap Report
  T->>F: atlas open report with place and region
  F->>D: read draft and earlier rating
  P->>F: stars, problem chip, optional comment or photo
  F->>D: keep draft while typing
  P->>F: Send both
  F->>S: submit rating
  S-->>F: saved
  F->>S: submit problem report with the same report id
  S-->>F: failed
  F-->>P: Rating saved. Problem not sent. Try again.
  P->>F: Try again
  F->>S: submit problem report only
  S-->>F: reference code
  F->>D: save ids and code in my reports
  F-->>P: Thank you, timeline
```

```mermaid
flowchart TD
  EV["atlas:open-report"]:::built --> FORM["Rate or report form<br/>report.js, report.css"]:::plan
  FORM --> R["submit_rating<br/>cincinnati, oxford only"]:::built
  FORM --> PR["submit_problem_report<br/>photo only with a problem"]:::built
  FORM --> DEL["delete_problem_report"]:::built
  FORM --> LOCAL["This device: draft, device code,<br/>my reports, rated places"]:::ext
  FORM -->|"closes on"| OTHER["atlas:open-saved, atlas:open-ask"]:::built
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef plan fill:#e0f2fe,stroke:#0369a1,color:#111
  classDef ext fill:#eee,stroke:#888,color:#111
```

## 18. The chat screen and short answers (B3, 2026-11-24)

```mermaid
flowchart TD
  Q["Question: typed or spoken"]:::built --> PL["Planner and tools<br/>saved data, no model needed"]:::built
  PL --> CO["Composer, templates or local model"]:::built
  CO --> SH["Short answer rules<br/>one sentence up to 25 words,<br/>confidence line, nearest confirmed leads,<br/>three follow-up chips"]:::plan
  SH --> VE["Verifier: every claim has a source"]:::built
  VE --> EV["Events: text, card, followups, meta"]:::built
  EV --> UI["Chat screen<br/>sentence, one place card, More, chips"]:::plan
  UI -->|"Route here, Show on map"| MAP["Map page"]:::built
  UI -->|"atlas:open-report"| RP["Rate or report form"]:::plan
  MIC["Speech in: 60 s, restart after a pause"]:::plan --> Q
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef plan fill:#e0f2fe,stroke:#0369a1,color:#111
```

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Recording: tap the microphone
  Idle --> Denied: permission refused
  Recording --> TenLeft: 50 seconds
  TenLeft --> Limit: 60 seconds
  Recording --> Restarting: browser ends at a pause
  Restarting --> Recording: after 350 ms, words kept
  Recording --> Processing: Stop
  TenLeft --> Processing: Stop
  Processing --> Transcript: last words added
  Transcript --> Recording: Add more
  Transcript --> Idle: Clear or Send
  Limit --> Recording: Add more
  Denied --> Idle: Type instead
```

## 19. The city as a variable (B4, 2026-11-24)

```mermaid
flowchart TD
  A["Page opens"]:::built --> B{"Address has ?region=<br/>a known city"}
  B -->|"yes"| Z["Open that city for this visit<br/>choice not saved"]:::plan
  B -->|"no"| C{"Choice saved on this device"}
  C -->|"yes"| Z2["Open the saved city"]:::plan
  C -->|"no"| D{"Closest city, on the device<br/>grown box, distance over buffer"}
  D -->|"inside a covered area"| E["Use Oxford? Use or Choose another"]:::plan
  D -->|"outside, denied, no signal"| G["Choose a city list"]:::plan
  E -->|"Use"| F["Save the choice"]:::plan
  E -->|"Choose another"| G
  G --> F
  F --> Z3["Switch in place<br/>load data, recentre, event atlas:region-changed"]:::plan
  S["Switcher in the Map app bar"]:::plan --> F
  CFG["config/regions.yaml<br/>center, bbox, buffer_km, tier"]:::built --> CAT["regions.catalog<br/>coverage from flags"]:::built --> D
  CAT --> G
  Z3 --> ASK["Chat: Answering for Oxford"]:::plan
  Z3 --> REP["Report: sends the current city"]:::plan
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef plan fill:#e0f2fe,stroke:#0369a1,color:#111
```

```mermaid
sequenceDiagram
  participant P as Person
  participant M as Map page
  participant D as Device storage
  participant F as City data file
  P->>M: pick Cincinnati in the switcher
  M-->>P: Loading Cincinnati over the old map
  M->>F: fetch cincinnati data if not in the page
  F-->>M: places
  M->>D: save atlas-region
  M-->>P: Showing Cincinnati, search words kept
  M->>M: fire atlas:region-changed
```

## 20. Spoken route directions (D-102, 2026-11-26)

```mermaid
flowchart LR
  F[Live position fix] --> S[Step changes or 100 ft from its end]
  S --> W["AtlasVoice.words: one short sentence"]
  W --> T[Written step on screen]
  W --> Q{Voice on?}
  Q -- no --> L[Live region, as before]
  Q -- yes --> N{Natural voice ready?}
  N -- yes --> K["Kokoro worker in the page (files from tts/)"]
  N -- no or failed --> D["Device voice: speechSynthesis"]
  K --> A[Audio out]
  D --> A
```
The worker and the model files are fetched only when the person turns the Natural voice on, from this site only, and cached in the browser. Choices (on, speed, natural) stay on the device in `atlas.voice`.


## 21. The chat inside the map window (D-104, 2026-11-27)

Green = exists, blue = planned. Ask no longer leaves the page.

```mermaid
flowchart LR
  A["Ask button or tab"]:::ex --> E["atlas open-ask event"]:::ex
  E --> M["Map page opens the chat panel"]:::ex
  M -->|desktop| D["Chat is a right hand column, places panel stays on the left"]:::ex
  M -->|phone| P["Chat is a full screen layer"]:::ex
  C["Chat answer"]:::ex -->|Show on map| S["Map selects the place"]:::ex
  C -->|Route here| R["Route steps in the left panel, chat stays open on desktop"]:::ex
  X["Close or Escape"]:::ex --> B["Chat closes, focus on Ask"]:::ex
  classDef ex fill:#d1fae5,stroke:#047857,color:#064e3b
```


## 22. Routing with city data (D-112, 2026-11-29, phases 0 to 11 built)

Green = exists, blue = planned. Details and phases: [routing_data_plan.md](routing_data_plan.md).

```mermaid
flowchart LR
  OSM["OSM walk network"]:::ex --> J["routing_evidence.py: ramps, sidewalks, signals and stairs built, rest planned"]:::plan
  CITY["City ramps, sidewalks, signals and stairs (used)"]:::ex --> J
  DEM["Two elevation models (used in Cincinnati)"]:::ex --> J
  J --> P["routing.py penalty()"]:::plan --> X["graph.json v2"]:::plan --> B["Browser A* search"]:::ex
  H["311 open reports"]:::ex --> O["hazards.json overlay: built weekly"]:::ex --> B
  classDef ex fill:#d1fae5,stroke:#047857,color:#064e3b
  classDef plan fill:#dbeafe,stroke:#1d4ed8,color:#1e3a8a
```


## 23. All places on the map (D-128, 2026-11-30)

The grey dots are background only. Atlas places (with ratings) stay the only things in the list.

```mermaid
flowchart LR
  OV[Overture places file for the city]:::ext --> MK[make_place_tiles.py<br/>filter open and confident]:::done
  MK --> TP[tippecanoe]:::ext --> PM[cincinnati_places.pmtiles<br/>11.9 MB on GitHub Pages]:::done
  PM -- range requests --> RD[bundled PMTiles reader]:::done --> LY[grey dots layer in the map]:::done
  AT[atlas places with ratings]:::done --> PIN[rated pins and the list]:::done
  LY -. tap .-> CARD[full place card: rate, report, route<br/>id ov- plus Overture id]:::done
  PM --> IX[cincinnati_places.json<br/>name index, loads on first typing]:::done --> SR[search: Other places in the city]:::done
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef plan fill:#d6e6f8,stroke:#1565c0
  classDef ext fill:#e6e6e6,stroke:#666
```

### 23.1 How the city-wide places are matched to other sources (D-133)

```mermaid
flowchart TD
  OV[Overture place<br/>name, spot, no access facts]:::ext
  AT[Atlas place<br/>rated, with facts and sources]:::done
  OSM[OpenStreetMap place<br/>wheelchair tag]:::ext
  OV --> M{same place?<br/>shared name words<br/>and within 60 m}:::done
  AT --> M
  OSM --> M
  M -- "close and names agree: high" --> H[link kept]:::done
  M -- "within 60 m, most words agree: medium" --> H
  M -- "weaker" --> X[dropped: stays not known]:::grey
  H --> F[places_links.json<br/>Overture id to atlas id or OSM tag]:::done
  F --> P1[map draws the rating badge]:::done
  F --> P2[tap opens the atlas place, or an OSM-rated card with a match note]:::done
  P2 --> R[visitor stars and reports<br/>id ov- plus Overture id]:::done
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef ext fill:#e6e6e6,stroke:#666
  classDef grey fill:#f5f5f5,stroke:#999,color:#555
```

## 24. A map that shows more as you zoom in, and details that say who said what (D-135, D-151 to D-154; the live pages switched on 2026-12-09)

Since 2026-12-09 (D-154) the six map pages run on the vector map: `map_app.render()` builds on MapLibre by default, and `engine="leaflet"` builds the map as it was (USGS picture tiles), kept as the way back. The app's own files are not edited; an adapter answers their Leaflet calls. Research and choices: [map_redesign_proposal.md](map_redesign_proposal.md); the earlier handout: [basemap_handout.md](basemap_handout.md).

```mermaid
flowchart LR
  B[map_app.render<br/>engine maplibre, the default]:::done --> PG[index and five city pages]:::done
  APP[map.js, nav.js, streets.js, report.js<br/>unchanged]:::done --> AD[engine-gl.js adapter<br/>answers the Leaflet calls]:::done
  PG --> APP
  AD --> ML[MapLibre GL JS 5.24.1<br/>file in data/map/vendor]:::done
  LB[OpenFreeMap Liberty style]:::ext --> MS[make_map_style.py<br/>no place names, house numbers, dark copy]:::done --> ST[basemap light and dark]:::done --> ML
  ML --> OF[OpenFreeMap tiles, fonts, icons]:::ext
  OV[Overture places file]:::ext --> MK[make_place_tiles.py --v2<br/>tier by kind of place]:::done --> PM[region_places_v2.pmtiles]:::done
  PM --> PL[places-gl.js<br/>more names with each zoom step]:::done --> ML
  LK[link_places.py<br/>twins and wheelchair tags]:::done --> PL
  AD -. no WebGL .-> LS[List, search and cards only]:::done
  B -. way back: engine leaflet .-> OLD[Leaflet with USGS tiles]:::done
  PG -. still to do .-> CHK[Checks on a real phone, Firefox,<br/>keyboard only, screen reader]:::plan
  FACTS[facts in the page<br/>p.facts and p.keys]:::done --> SRC[sources.js<br/>answer rows, then one box per source]:::done --> APP
  CR[crawler facts<br/>places_*.facts.parquet]:::done --> WF[web_facts.py<br/>keeps physical access only]:::done --> LKF[links file, key f]:::done --> FACTS
  classDef done fill:#d4edda,stroke:#2e7d32
  classDef plan fill:#d6e6f8,stroke:#1565c0
  classDef ext fill:#e6e6e6,stroke:#666
```

What shows at each zoom (the app's zoom numbers; MapLibre's are one less):

| Zoom | On the map |
|---|---|
| up to 13 | streets and town names; atlas places as counted groups |
| 14 and 15 | landmarks by name (tier 1); atlas pins begin to stand alone |
| 16 and 17 | places people visit by name (tier 2); every atlas pin alone and named |
| 18 and closer | every place (tier 3), a dot for each even where names would overlap; house numbers |

## 25. Reported problems on the place card, shown like reviews (D-136, 2026-12-07, published 2026-12-07, database script run)

The card shows what visitors sent about a place the way a map app shows reviews: photos to swipe through and each person's
note. A note or photo is public only when the form told its sender it would be shown. The card asks once per city, so the
database is not told which place is opened.

```mermaid
sequenceDiagram
  participant P as Person
  participant C as Place card
  participant F as Rate or report form
  participant S as Supabase functions
  participant T as Reports table
  P->>C: Open a place
  C->>S: place reports for the city
  S->>T: open reports, last 180 days
  T-->>S: place, type, date, public note, has public photo
  S-->>C: list without contact or device
  C-->>P: Photo strip and the newest report with its note
  C->>S: place report photo for each tile near the screen
  S-->>C: the photo, only if the report is public
  P->>C: Tap a photo
  C-->>P: Large photo with its note, Previous and Next
  P->>C: See more
  C-->>P: The rest of the reports, in the card
  P->>F: Report a problem with a note or photo
  F-->>P: Says it is shown on this place's page
  F->>S: submit problem report
  F->>S: publish report with report id and device id
  S->>T: is public is true
  F-->>C: report sent, ask again
```

```mermaid
flowchart TD
  FORM["Rate or report form<br/>says note and photo are shown"]:::plan -->|"submit_problem_report"| TAB["problem_reports table<br/>locked, contact private"]:::built
  FORM -->|"publish_report<br/>only the sender"| FLAG["is_public"]:::plan
  FLAG --> TAB
  TAB -->|"place_reports by city"| RULE["Rule: no note with a web address,<br/>email or phone number"]:::plan
  RULE -->|"type, date, note"| CARD["Place card<br/>photo strip, newest report"]:::plan
  TAB -->|"place_report_photo<br/>only public photos"| CARD
  CARD -->|"tap a photo"| VIEW["Large photo with its note"]:::plan
  CARD -->|"See more"| REST["The rest of the reports,<br/>opened in the card"]:::plan
  CARD -->|"More details"| DET["Place details<br/>every report"]:::plan
  TEAM["Team in the dashboard<br/>status fixed, wont_fix or duplicate"]:::ext -->|"hides a report"| TAB
  OLD["Reports sent before this change"]:::ext -->|"type and date only"| TAB
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef plan fill:#e0f2fe,stroke:#0369a1,color:#111
  classDef ext fill:#eee,stroke:#888,color:#111
```

## 26. Street problems on the map and in routes (D-137 and D-138, 2026-12-07, published 2026-12-07, database script run)

A visitor's street report becomes a sign on the map and a line in the route as soon as it is sent, with no checking step. The page asks once per city, the walking
network is not changed (the reports are laid over it in the browser). A "can't get past" report closes its spot for routes, and
of several reports about one spot the latest counts (D-138).

```mermaid
flowchart TD
  F[Street problem form] -->|submit, public at once| DB[(street_reports<br/>locked table)]
  DB -->|street_reports_open<br/>one request per city, again every 5 min| L[List of open reports<br/>kind, level, spot, date, note, photo count]
  DB -->|street_report_photo<br/>only when opened| PH[Photo]
  L --> K[Keep the latest report per spot<br/>same kind, within 10 m, an hour or more later]
  K --> S[Signs on the map<br/>disc, triangle, diamond]
  K --> ST[Street problems list on Start]
  S --> C[Problem card<br/>photos and note]
  ST --> C
  PH --> C
  K -->|kind, level, spot| B[Tie each report to its sidewalk<br/>within 30 m, same street within 12 m]
  G[(Walking network file)] --> B
  B --> P{Level and kind}
  P -->|cannot get past: closed<br/>hard to get past: cost x1.5| R[Route search over the laid-over network]
  P -->|annoying or caution kind| N[Named only]
  R --> A{Another way exists?}
  A -->|yes| AR[Goes around<br/>says what and how much longer<br/>button for the shorter way]
  A -->|no, closed spot| NW[No way around notice<br/>route still shown]
  A -->|no, costly spot| ON[Passes it<br/>named on the step and spoken]
  NW --> ON
  K -->|new report while a route is open| RE[Route found again<br/>while following only if it is ahead]
  RE --> R
  N --> ON
  T[Is this still a problem?<br/>Yes or No, section 28] --> DB
  classDef built fill:#d9f2e0,stroke:#2e7d4f,color:#10212b
  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#10212b
  classDef ext fill:#e5e7eb,stroke:#59646c,color:#10212b
  class F,L,K,S,ST,C,PH,B,P,R,N,A,AR,NW,RE,ON,T built
  class DB,G ext
```

Green is built (locally), blue is planned, grey is stored data. Files: `src/atlas/web/map/streets.js` (signs, list,
card, route lines), `src/atlas/web/routereports.js` (tying reports to the network and the search, runs in the routing
worker), `supabase/street_reports.sql` (the three public functions). Tests: `tests/test_street_map.py`,
`tests/js/routereports.test.js`.

## 27. A route that starts at a bus stop marked for wheelchair boarding (D-141, 2026-12-07, published)

The stops come from the transit feed already collected for the city. Only stops the operator marks for wheelchair
boarding are offered. The walking part uses the same route search as every other route, so visitors' street reports
count here too. The bus ride itself is not planned.

```mermaid
flowchart TD
  G[(Transit feed<br/>stops with a boarding code)] --> X[Keep stops coded 1<br/>marked for wheelchair boarding]
  X --> D[(City map data<br/>boardable stops)]
  D --> N{A marked stop within<br/>half a mile of the place?}
  N -->|no| P[Route panel as before]
  N -->|yes| C[Start from<br/>Where I am or Bus stop]
  C -->|Bus stop| R[Step-free route search<br/>from the stop to the place]
  SR[(Visitors street reports)] --> R
  R --> O[Route steps, bus marker on the map<br/>From the stop name]
  D --> DT[Place details<br/>nearest stop with wheelchair boarding]
  T[Bus lines and times] -.-> C
  classDef built fill:#d9f2e3,stroke:#1e7a46,color:#0d3b22
  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#0b2a66
  classDef ext fill:#eceff1,stroke:#59646c,color:#1f2a30
  class X,N,P,C,R,O,DT built
  class T planned
  class G,D,SR ext
```

Green is built (locally), blue is not built, grey is stored data. Files: `boardable_stops` in `src/atlas/export_map.py`,
the "Start from" choice in `src/atlas/web/map/nav.js`. Tests: `tests/test_bus_stop_start.py`.

## 28. "Is this still a problem?" on street reports (D-144, 2026-12-08, published 2026-12-08, database script run)

Any visitor can say whether a reported street problem is still there. The question is on the problem card and, when the
device is within 30 m of a report, on a slim bar at the top of the map. Yes keeps the report; No takes it off the map and out of
the routes at once, and an open route is found again. Only the report's code and the browser's random id are sent.

```mermaid
flowchart TD
  C[Problem card<br/>question at the bottom] --> Q{Is this still a problem?}
  POS[Device position<br/>following a route, Show my location, Near me] --> NEAR{Within 30 m of a report<br/>not asked today}
  NEAR -->|yes| POP[Slim bar at the top of the map<br/>does not take the focus<br/>closes 80 m past the spot]
  NEAR -->|no| NONE[Nothing shown]
  POP --> Q
  Q -->|Yes| A1[answer_street_report<br/>still_there]
  Q -->|No| A2[answer_street_report<br/>gone]
  Q -->|Not now| LATER[Asked again another day]
  A1 --> DB[(street_reports and<br/>street_report_answers<br/>locked tables)]
  A2 --> DB
  DB -->|Yes| KEEP[Report stays<br/>still there today on the card<br/>kept 60 more days]
  DB -->|No| CLOSE[Status fixed, row kept for the team<br/>older reports of the kind within 10 m close too]
  CLOSE --> OFF[Sign leaves the map<br/>list count goes down]
  CLOSE --> RT[Open route found again<br/>Route updated, a reported problem is gone]
  CLOSE --> UNDO[Removed from the map, with Undo<br/>30 minutes]
  UNDO -->|undo| DB
  OTHER[Other open pages] -->|list asked again every 5 min| OFF
  classDef built fill:#d9f2e0,stroke:#2e7d4f,color:#10212b
  classDef ext fill:#e5e7eb,stroke:#59646c,color:#10212b
  class C,Q,POS,NEAR,POP,NONE,A1,A2,LATER,KEEP,CLOSE,OFF,RT,UNDO,OTHER built
  class DB ext
```

Green is built, grey is stored data. Files: `src/atlas/web/map/streets.js` (the question, the bar over the map, Undo),
`src/atlas/web/map/nav.js` (`navReportsChanged`: the route when a report is gone), `supabase/street_reports.sql`
(`answer_street_report`, table `street_report_answers`). Tests: `tests/test_street_still_there.py`.

## 29. App feedback and the team dashboard (D-148 and D-149, published 2026-12-08; open to every visitor by D-157)

Any visitor sends feedback about the app from the map page (D-157; a partner tester's feedback keeps its partner's code). The team reads that feedback, and the problems visitors
reported on places and streets, in one page for every city. The page is static like the rest of the site: it gets in
with a key per device, and the database checks the key on every call. Details: [`team_feedback.md`](team_feedback.md).

```mermaid
flowchart TD
  VIS[Any visitor<br/>the open code everyone] --> PING{Code switched on}
  PL[Partner link<br/>map page with a code] --> PING
  PING -->|yes| BTN[Feedback button on the map]
  PING -->|no| NOBTN[No button]
  BTN --> FORM[One screen<br/>problem or idea, words, one photo]
  FORM -->|submit_app_feedback| FB[(app_feedback<br/>locked table)]
  FB -->|status and reply| MINE[Your feedback<br/>on the sender's device]

  TL[Team link<br/>dashboard page with a key] --> KEY[Key kept in the browser<br/>removed from the address]
  KEY --> CHECK{Hash of the key<br/>known and switched on}
  CHECK -->|no| LOCK[This team link is switched off]
  CHECK -->|yes| DASH[Team dashboard]
  DEV[(team_devices<br/>hash only)] --> CHECK
  FB -->|team_feedback_list| DASH
  RP[(problem_reports and<br/>street_reports)] -->|team_reports_list| DASH
  DASH --> TAB1[Map reports<br/>table or map]
  DASH --> TAB2[App feedback<br/>To do, Working on it, Fixed]
  TAB1 --> WIN[Details window<br/>fields, photos, spot, team note]
  TAB2 --> WIN
  WIN -->|Mark as resolved or Reopen| UPD1[team_report_update]
  WIN -->|status, reply, note| UPD2[team_feedback_update]
  UPD1 --> RP
  UPD2 --> FB
  RP -->|resolved reports leave| MAP[Public map and routes]
  DASH --> EXP[CSV and Excel with photos<br/>made in the browser]
  classDef built fill:#d9f2e0,stroke:#2e7d4f,color:#10212b
  classDef ext fill:#e5e7eb,stroke:#59646c,color:#10212b
  class PL,PING,BTN,NOBTN,FORM,MINE,TL,KEY,CHECK,LOCK,DASH,TAB1,TAB2,WIN,UPD1,UPD2,MAP,EXP built
  class FB,DEV,RP ext
```

Green is built, grey is stored data. Files: `src/atlas/web/report/feedback.js` (the button and the form),
`src/atlas/dashboard_page.py` and `src/atlas/web/dashboard/` (the page), `supabase/app_feedback.sql`,
`supabase/team_dashboard.sql`. Tests: `tests/test_app_feedback.py`, `tests/test_team_dashboard.py`.

## 30. Online model behind our own server (D-158, 2026-11-26, trial)

Green = exists, grey = external. Setup and limits: [`hosted_backend.md`](hosted_backend.md).

```mermaid
flowchart LR
  P["Chat page<br/>static site"] -->|"Guided mode<br/>nothing leaves the device"| G["Rules and templates<br/>in the browser"]
  P -->|"Online model<br/>question, city, needs, location"| F["Front door script<br/>shared machine, HTTPS<br/>no key"]
  F --> S["Assistant server<br/>plan, tools, compose, verify<br/>holds the key, counts questions"]
  S -->|"question text and<br/>place records only"| O["Claude API<br/>or OpenRouter"]
  O --> M["Small hosted model"]
  S -->|"over a limit or model fails"| R["Rules answer<br/>same server"]
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef planned fill:#dbeafe,stroke:#1d4ed8,color:#111
  classDef ext fill:#eeeeee,stroke:#777,color:#111
  class P,G,R built
  class F,S built
  class O,M ext
```

What the server does with one message in model mode (D-159):

```mermaid
flowchart TD
  Q["Message and the last six turns"] --> SF{"Emergency, trust, out of area,<br/>no data or live information"}
  SF -->|yes| T["Preset answer<br/>model not called"]
  SF -->|no| M1["Model call 1<br/>lookup or talk"]
  M1 -->|"lookup, slots hold together"| PL["Rules plan from the slots"]
  M1 -->|"talk"| CH["Short reply in its own words<br/>no cards, labelled not from the data"]
  M1 -->|"model fails or slots rejected"| RP["Rules plan from the message"]
  PL --> TL["Tools read the saved data"]
  RP --> TL
  TL -->|"places found"| M2["Model call 2<br/>one sentence about the first place"]
  TL -->|"nothing found, route or slope"| TP["Template wording"]
  M2 --> V["Verifier checks every sentence<br/>cards, sources, route and map buttons added"]
  TP --> V
  CH --> V
  classDef built fill:#d4edda,stroke:#2e7d32,color:#111
  classDef ext fill:#eeeeee,stroke:#777,color:#111
  class Q,SF,T,PL,CH,RP,TL,TP,V built
  class M1,M2 ext
```
