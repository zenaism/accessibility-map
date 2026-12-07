# ruff: noqa: E501
"""A local dashboard and Excel file with every report: street reports and place reports.

Run through `python scripts/export_reports.py` (needs SUPABASE_SERVICE_KEY, see reports_export.py). Writes next to the
gallery under data/private/reports/: `dashboard.html` (open it in a browser: counts, filters, search, map link, Download
Excel) and `reports.xlsx` (one sheet per kind, plus a summary sheet). The output holds personal data (contact, photos),
so it stays under data/private/ and is never published.
"""

from __future__ import annotations

import html
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from .reports_export import CATEGORY, fetch_all, photo_from

STREET_CATEGORY = {
    "curb_ramps": "Curb ramps, new/repair",
    "sidewalk_repair": "Sidewalk repair",
    "sidewalk_obstructions": "Sidewalk obstructions",
    "audible_signal": "Audible signal repair",
    "handrails": "Handrails, repair",
    "public_wall": "Wall, public",
    "water_ponding": "Water ponding",
    "signal_timing": "Signal timing request",
    "traffic_signal": "Traffic signal, new or change",
    "accessible_parking_sign": "Sign, accessible parking",
    "street_sign": "Street sign, new/change",
    "streetcar": "Streetcar, accessibility issue",
    "accessibility_complaint": "Accessibility complaint",
    "reasonable_accommodation": "Reasonable accommodation request",
    "trash_cart_exemption": "Trash cart - exemption",
    "trash_cart_pickup": "Trash cart - pickup service",
}
# the words the form shows (D-139): a street report keeps its older codes, a place report keeps the level itself
SEVERITY = {
    "annoying": "Low",
    "hard": "Moderate",
    "blocked": "High",
    "low": "Low",
    "moderate": "Moderate",
    "high": "High",
}
STREET_COLS = [
    "ref",
    "created_at",
    "observed_at",
    "status",
    "category",
    "severity",
    "street_label",
    "lat",
    "lon",
    "location_source",
    "accuracy_m",
    "region",
    "note",
    "photo_count",
    "photos",
    "team_notes",
    "trust",
    "node_id",
    "graph_id",
    "page_url",
]
PLACE_COLS = [
    "ref",
    "created_at",
    "status",
    "category",
    "severity",
    "place_name",
    "link_id",
    "region",
    "description",
    "contact",
    "photo",
    "page_url",
    "team_notes",
]
PHOTO_SELECT = "report_id,position,photo"


def street_rows(rows: list[dict], photos: list[dict], out: Path) -> list[dict]:
    """Flatten street reports, save their photos as files and add a map link."""
    (out / "street_photos").mkdir(parents=True, exist_ok=True)
    files: dict[str, list[str]] = {}
    for p in sorted(photos, key=lambda p: (p["report_id"], p["position"])):
        data = photo_from(p.get("photo"))
        if data:
            name = f"street_photos/{p['report_id'][:8].upper()}_{p['position']}.jpg"
            (out / name).write_bytes(data)
            files.setdefault(p["report_id"], []).append(name)
    flat = []
    for r in rows:
        d = {k: r.get(k) for k in STREET_COLS}
        d["ref"] = r["id"][:8].upper()
        d["category"] = STREET_CATEGORY.get(r["category"], r["category"])
        d["severity"] = SEVERITY.get(r.get("severity"), r.get("severity"))
        d["photos"] = ", ".join(files.get(r["id"], []))
        d["map"] = (
            f"https://www.openstreetmap.org/?mlat={r['lat']}&mlon={r['lon']}#map=19/{r['lat']}/{r['lon']}"
        )
        flat.append(d)
    return flat


def place_rows(rows: list[dict]) -> list[dict]:
    flat = []
    for r in rows:
        d = {k: r.get(k) for k in PLACE_COLS}
        d["ref"] = r["id"][:8].upper()
        d["category"] = CATEGORY.get(r["category"], r["category"])
        d["severity"] = SEVERITY.get(r.get("severity"), r.get("severity"))
        d["photo"] = f"photos/{d['ref']}.jpg" if r.get("photo") else ""
        flat.append(d)
    return flat


def write_xlsx(street: list[dict], place: list[dict], path: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append(["Exported (UTC)", f"{datetime.now(UTC):%Y-%m-%d %H:%M}"])
    ws.append(["Street reports", len(street)])
    ws.append(["Place reports", len(place)])
    ws.append([])
    for title, rows in (("Street reports by status", street), ("Place reports by status", place)):
        ws.append([title, "Count"])
        ws[ws.max_row][0].font = ws[ws.max_row][1].font = Font(bold=True)
        for k, n in Counter(r["status"] for r in rows).most_common():
            ws.append([k, n])
        ws.append([])
    ws.append(["Street reports by type", "Count"])
    ws[ws.max_row][0].font = ws[ws.max_row][1].font = Font(bold=True)
    for k, n in Counter(r["category"] for r in street).most_common():
        ws.append([k, n])
    ws.column_dimensions["A"].width = 40

    def sheet(name: str, cols: list[str], rows: list[dict]) -> None:
        s = wb.create_sheet(name)
        s.append(cols)
        for c in s[1]:
            c.font = Font(bold=True)
        for r in rows:
            s.append([_cell(r.get(c)) for c in cols])
        s.freeze_panes = "A2"
        s.auto_filter.ref = s.dimensions
        for i, c in enumerate(cols, 1):
            width = max([len(c)] + [len(str(_cell(r.get(c)) or "")) for r in rows[:200]])
            s.column_dimensions[get_column_letter(i)].width = min(width + 2, 60)

    sheet("Street reports", [*STREET_COLS, "map"], street)
    sheet("Place reports", PLACE_COLS, place)
    wb.save(path)
    return path


def _cell(v):
    """Excel cannot hold timezone-aware times or very long strings; keep text as text."""
    if v is None:
        return None
    if isinstance(v, str):
        return v[:32000]
    return v


def write_dashboard(street: list[dict], place: list[dict], path: Path) -> Path:
    data = json.dumps({"street": street, "place": place}, ensure_ascii=False).replace("<", "\\u003c")
    stamp = html.escape(f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC")
    path.write_text(PAGE.replace("__DATA__", data).replace("__STAMP__", stamp))
    return path


def build_all(url: str, key: str, place_raw: list[dict], out: Path, status: str | None = None):
    street_raw = fetch_all(url, key, status, table="street_reports")
    photos = fetch_all(url, key, None, table="street_report_photos", select=PHOTO_SELECT, order="report_id")
    street = street_rows(street_raw, photos, out)
    place = place_rows(place_raw)
    xlsx = write_xlsx(street, place, out / "reports.xlsx")
    dash = write_dashboard(street, place, out / "dashboard.html")
    return dash, xlsx, len(street)


PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Reports dashboard</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;margin:0;color:#111827;background:#f9fafb}
main{max-width:1200px;margin:0 auto;padding:20px 16px}
h1{font-size:22px;margin:0 0 4px}.m{color:#4b5563;font-size:13px}
.tiles{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}
.tile{background:#fff;border:1px solid #d1d5db;border-radius:10px;padding:10px 14px;min-width:120px}
.tile b{display:block;font-size:24px}
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:end;margin:12px 0}
label{display:flex;flex-direction:column;font-size:13px;color:#374151}
select,input{font:inherit;padding:6px 8px;border:1px solid #9ca3af;border-radius:6px;background:#fff}
button,a.btn{font:inherit;padding:7px 14px;border:0;border-radius:6px;background:#1d4ed8;color:#fff;cursor:pointer;text-decoration:none}
button.alt{background:#fff;color:#1d4ed8;border:1px solid #1d4ed8}
.tabs{display:flex;gap:6px;margin-top:12px}.tabs button{background:#e5e7eb;color:#111827}.tabs button[aria-pressed=true]{background:#111827;color:#fff}
.wrap{overflow:auto;background:#fff;border:1px solid #d1d5db;border-radius:10px}
table{border-collapse:collapse;width:100%}th,td{padding:7px 10px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top;font-size:14px}
th{position:sticky;top:0;background:#f3f4f6;cursor:pointer;white-space:nowrap}
td.n{max-width:360px;white-space:pre-wrap}
.s-new{color:#b45309;font-weight:600}.s-fixed{color:#047857}
</style>
<main>
<h1>Reports dashboard</h1>
<p class="m">Generated __STAMP__ · contains personal data (contact, photos): do not share or publish.
Photos are in the folder next to this file.</p>
<div class="tiles" id="tiles" aria-live="polite"></div>
<div class="tabs" role="group" aria-label="Kind of report">
<button id="t-street" aria-pressed="true">Street reports</button><button id="t-place" aria-pressed="false">Place reports</button></div>
<div class="bar">
<label>Search<input id="q" type="search"></label>
<label>Status<select id="status"><option value="">All</option></select></label>
<label>Type<select id="cat"><option value="">All</option></select></label>
<label>Region<select id="region"><option value="">All</option></select></label>
<button id="csv" class="alt">Download shown rows (CSV)</button>
<a class="btn" href="reports.xlsx" download>Download everything (Excel)</a>
</div>
<div class="wrap"><table><thead id="head"></thead><tbody id="body"></tbody></table></div>
<p class="m" id="count"></p>
</main>
<script>
const D=__DATA__;
const COLS={
 street:["ref","created_at","status","category","severity","street_label","note","region","location_source","photos","map","team_notes"],
 place:["ref","created_at","status","category","severity","place_name","description","region","contact","photo","team_notes"]};
let kind="street",sortBy="created_at",desc=true;
const $=id=>document.getElementById(id);
function fill(sel,vals){const keep=sel.value;sel.length=1;[...new Set(vals)].filter(Boolean).sort().forEach(v=>sel.add(new Option(v,v)));sel.value=keep}
function shown(){
 const q=$("q").value.toLowerCase(),s=$("status").value,c=$("cat").value,r=$("region").value;
 return D[kind].filter(x=>(!s||x.status===s)&&(!c||x.category===c)&&(!r||x.region===r)&&(!q||JSON.stringify(x).toLowerCase().includes(q)))
  .sort((a,b)=>{const A=a[sortBy]??"",B=b[sortBy]??"";return (A>B?1:A<B?-1:0)*(desc?-1:1)});
}
function tile(label,n){const d=document.createElement("div");d.className="tile";const b=document.createElement("b");b.textContent=n;d.append(b,label);return d}
function render(){
 const rows=shown(),cols=COLS[kind];
 fill($("status"),D[kind].map(x=>x.status));fill($("cat"),D[kind].map(x=>x.category));fill($("region"),D[kind].map(x=>x.region));
 const t=$("tiles");t.replaceChildren(tile("street reports",D.street.length),tile("place reports",D.place.length));
 const by={};D[kind].forEach(x=>by[x.status]=(by[x.status]||0)+1);
 Object.entries(by).forEach(([k,n])=>t.append(tile(kind+" · "+k,n)));
 const h=document.createElement("tr");
 cols.forEach(c=>{const th=document.createElement("th");th.textContent=c.replace(/_/g," ")+(c===sortBy?(desc?" ▼":" ▲"):"");th.onclick=()=>{desc=c===sortBy?!desc:false;sortBy=c;render()};h.append(th)});
 $("head").replaceChildren(h);
 $("body").replaceChildren(...rows.map(x=>{const tr=document.createElement("tr");
  cols.forEach(c=>{const td=document.createElement("td");let v=x[c]??"";
   if(c==="created_at")v=String(v).slice(0,16).replace("T"," ");
   if(c==="map"&&v){const a=document.createElement("a");a.href=v;a.textContent="open map";a.target="_blank";a.rel="noopener";td.append(a)}
   else if((c==="photo"||c==="photos")&&v){String(v).split(", ").forEach(p=>{const a=document.createElement("a");a.href=p;a.textContent="photo ";a.target="_blank";td.append(a)})}
   else{td.textContent=v}
   if(c==="status")td.className="s-"+v;if(c==="note"||c==="description"||c==="team_notes")td.classList.add("n");tr.append(td)});return tr}));
 $("count").textContent=rows.length+" of "+D[kind].length+" shown";
}
function pick(k){kind=k;sortBy="created_at";desc=true;["street","place"].forEach(x=>$("t-"+x).setAttribute("aria-pressed",x===k));["status","cat","region"].forEach(i=>$(i).value="");render()}
$("t-street").onclick=()=>pick("street");$("t-place").onclick=()=>pick("place");
["q","status","cat","region"].forEach(i=>$(i).oninput=render);
$("csv").onclick=()=>{const cols=COLS[kind],e=v=>'"'+String(v??"").replace(/"/g,'""')+'"';
 const t=[cols.join(","),...shown().map(r=>cols.map(c=>e(r[c])).join(","))].join("\n");
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\ufeff"+t],{type:"text/csv"}));a.download=kind+"_reports.csv";a.click()};
render();
</script></html>
"""


SHARE_STREET = [
    "ref",
    "observed_at",
    "category",
    "severity",
    "street_label",
    "lat",
    "lon",
    "note",
    "status",
    "map",
]
SHARE_PLACE = ["ref", "created_at", "category", "severity", "place_name", "description", "status"]
THUMB = 160  # pixels, longest side


def _thumb(path: Path):
    """A small copy of a photo for a spreadsheet cell, so the file stays light."""
    from io import BytesIO

    from openpyxl.drawing.image import Image as XImage
    from PIL import Image

    im = Image.open(path)
    im.thumbnail((THUMB, THUMB))
    buf = BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=80)
    buf.seek(0)
    x = XImage(buf)
    x.width, x.height = im.size
    return x


def write_share_xlsx(street: list[dict], place: list[dict], out: Path, path: Path) -> Path:
    """An Excel file to send to someone else: the photos sit inside the cells, and no contact details are included."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)

    def sheet(name, cols, rows, photo_of, n_photos):
        s = wb.create_sheet(name)
        head = [*cols, *[f"Photo {i + 1}" for i in range(n_photos)]]
        s.append(head)
        for c in s[1]:
            c.font = Font(bold=True)
        for r in rows:
            s.append([_cell(r.get(c)) for c in cols])
            row = s.max_row
            for c in s[row]:
                c.alignment = Alignment(vertical="top", wrap_text=True)
            files = [f for f in photo_of(r) if (out / f).exists()]
            for i, f in enumerate(files[:n_photos]):
                img = _thumb(out / f)
                s.add_image(img, f"{get_column_letter(len(cols) + 1 + i)}{row}")
                s.row_dimensions[row].height = max(s.row_dimensions[row].height or 15, img.height * 0.75 + 4)
        for i, c in enumerate(cols, 1):
            width = max([len(c)] + [min(len(str(r.get(c) or "")), 45) for r in rows[:200]])
            s.column_dimensions[get_column_letter(i)].width = width + 2
        for i in range(n_photos):
            s.column_dimensions[get_column_letter(len(cols) + 1 + i)].width = THUMB / 7 + 1
        s.freeze_panes = "A2"

    sheet(
        "Street reports",
        SHARE_STREET,
        street,
        lambda r: [p for p in (r.get("photos") or "").split(", ") if p],
        3,
    )
    sheet("Place reports", SHARE_PLACE, place, lambda r: [r["photo"]] if r.get("photo") else [], 1)
    wb.save(path)
    return path
