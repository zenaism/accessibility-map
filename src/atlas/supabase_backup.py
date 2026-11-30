"""Incremental backup of the visitor data in Supabase (ratings and problem reports) to a local folder.

    SUPABASE_SERVICE_KEY=... python scripts/backup_supabase.py [--out data/private/backups/supabase]

Each run asks only for rows that are new or changed since the last run (by `updated_at`), merges them
into a growing copy (`ratings.csv`, `reports.csv`, `photos/`) and appends one line to `backup_log.jsonl`.
Nothing is deleted from the copy, so a row removed in Supabase (by mistake or on purpose) stays in the
backup. Copy the folder to private storage afterwards (scripts/weekly_backup.sh does that). The folder
holds personal data (contact field, photos): it lives under data/private/, which git ignores, and it must
never go in a public place.
"""

from __future__ import annotations

import csv
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import requests

from .core import ROOT
from .reports_export import COLUMNS as REPORT_VIEW_COLUMNS  # noqa: F401  (documented column order for reports)
from .reports_export import config, photo_from

PAGE = 20  # report rows carry photos, so keep requests small
REPORT_COLUMNS = [
    "id", "created_at", "updated_at", "status", "category", "place_name", "link_id", "region", "description",
    "contact", "photo", "page_url", "user_agent", "team_notes", "device_id",
]  # fmt: skip
RATING_COLUMNS = [
    "id", "link_id", "region", "device_id", "overall", "entrance", "restroom", "parking", "inside", "profile",
    "visited", "comment", "created_at", "updated_at",
]  # fmt: skip

ROUTE_FEEDBACK_COLUMNS = [
    "id", "feedback_id", "device_id", "region", "link_id", "score", "route_source", "route_feet",
    "created_at", "updated_at",
]  # fmt: skip


def fetch_changed(url: str, key: str, table: str, since: str | None, order: str = "updated_at") -> list[dict]:
    """Rows of `table` whose updated_at is at or after `since` (all rows when None), oldest change first."""
    rows, start = [], 0
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    while True:
        q = f"{url}/rest/v1/{table}?select=*&order={order}.asc,id.asc"
        if since:
            q += "&updated_at=gte." + requests.utils.quote(since, safe="")
        r = requests.get(
            q, headers={**headers, "Range-Unit": "items", "Range": f"{start}-{start + PAGE - 1}"}, timeout=120
        )
        r.raise_for_status()
        batch = r.json()
        rows += batch
        if len(batch) < PAGE:
            return rows
        start += PAGE


def read_csv(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(newline="") as f:
        return {row["id"]: row for row in csv.DictReader(f)}


def write_csv(path: Path, rows: dict[str, dict], columns: list[str]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for row in sorted(rows.values(), key=lambda r: (r.get("created_at") or "", r["id"])):
            w.writerow(row)
    tmp.replace(path)  # a crash mid-write never leaves a half-written backup


def merge(rows: dict[str, dict], changed: list[dict], columns: list[str]) -> tuple[int, int]:
    """Put changed rows into the copy. Returns (new, updated)."""
    new = upd = 0
    for r in changed:
        rid = str(r["id"])
        flat = {c: ("" if r.get(c) is None else r.get(c)) for c in columns}
        flat["id"] = rid
        if rid in rows:
            upd += 1
        else:
            new += 1
        rows[rid] = {**rows.get(rid, {}), **{k: str(v) for k, v in flat.items()}}
    return new, upd


def backup(url: str, key: str, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    (out / "photos").mkdir(exist_ok=True)
    state_file = out / "state.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    summary: dict = {"at": datetime.now(UTC).isoformat(timespec="seconds")}

    # reports (with photos)
    path = out / "reports.csv"
    rows = read_csv(path)
    changed = fetch_changed(url, key, "problem_reports", state.get("problem_reports"))
    for r in changed:
        data = photo_from(r.get("photo"))
        ref = r["id"][:8].upper()
        if data:
            p = out / "photos" / f"{ref}.jpg"
            if not p.exists():
                p.write_bytes(data)
        r["photo"] = f"photos/{ref}.jpg" if data else ""
    new, upd = merge(rows, changed, REPORT_COLUMNS)
    write_csv(path, rows, REPORT_COLUMNS)
    if changed:
        state["problem_reports"] = max(r["updated_at"] for r in changed)
    summary["reports"] = {"new": new, "updated": upd, "total": len(rows)}

    # ratings
    path = out / "ratings.csv"
    rows = read_csv(path)
    changed = fetch_changed(url, key, "ratings", state.get("ratings"))
    new, upd = merge(rows, changed, RATING_COLUMNS)
    write_csv(path, rows, RATING_COLUMNS)
    if changed:
        state["ratings"] = max(r["updated_at"] for r in changed)
    summary["ratings"] = {"new": new, "updated": upd, "total": len(rows)}

    # route feedback (the faces shown after a walk)
    path = out / "route_feedback.csv"
    rows = read_csv(path)
    changed = fetch_changed(url, key, "route_feedback", state.get("route_feedback"))
    new, upd = merge(rows, changed, ROUTE_FEEDBACK_COLUMNS)
    write_csv(path, rows, ROUTE_FEEDBACK_COLUMNS)
    if changed:
        state["route_feedback"] = max(r["updated_at"] for r in changed)
    summary["route_feedback"] = {"new": new, "updated": upd, "total": len(rows)}

    # state is saved last: a run that fails halfway is simply repeated next time
    state_file.write_text(json.dumps(state, indent=1))
    with (out / "backup_log.jsonl").open("a") as f:
        f.write(json.dumps(summary) + "\n")
    return summary


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "data" / "private" / "backups" / "supabase"))
    a = ap.parse_args(argv)
    if not os.environ.get("SUPABASE_SERVICE_KEY"):
        raise SystemExit("Set SUPABASE_SERVICE_KEY first (the secret key; never put it in a file).")
    url, key = config()
    s = backup(url, key, Path(a.out))
    r, g = s["reports"], s["ratings"]
    print(f"reports: {r['new']} new, {r['updated']} changed, {r['total']} in backup")
    print(f"ratings: {g['new']} new, {g['updated']} changed, {g['total']} in backup")
    f = s["route_feedback"]
    print(f"route feedback: {f['new']} new, {f['updated']} changed, {f['total']} in backup")
    print(f"saved in {a.out}")
    return 0
