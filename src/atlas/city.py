"""`crawler <city>`: fetch every source for one city, with a log file and a summary at the end.

    crawler oxford                  all sources that need no credentials
    crawler oxford --only osm,gtfs_bcrta   just these sources
    crawler oxford --skip slope_3dep_local leave these out
    crawler oxford --no-map         fetch only, leave the map as it is
    crawler oxford --time-limit 10  give each source at most 10 minutes (default 20; 0 = no limit)
    crawler oxford --dry-run        show what would run
    crawler add "Springfield, Ohio" new city: find its OSM boundary, register it, fetch, build its map
    crawler list                    cities and how many sources each has
    crawler logs oxford             path of the newest log

Logs: data/logs/<city>/<YYYYMMDD-HHMMSS>.log (everything, including the web crawler's own output).
After the fetch the map is rebuilt (`atlas map`) so it uses the new data.
Sources are the same ones `atlas fetch` runs; a failed or timed-out source is logged and the run goes on.
A source can set its own limit with `time_limit_min:` in config/sources.yaml. Each source runs in its own
process, so a source that hangs (a stuck request, a browser) is killed at its limit and the run goes on.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime

from .core import ROOT, config, log

LOGS = ROOT / "data" / "logs"


DEFAULT_LIMIT_MIN = 20


def _child_cmd(source: str, city: str) -> list[str]:
    return [sys.executable, "-m", "atlas.city", "_run", source, city]


def _kill(proc: subprocess.Popen) -> None:
    """Stop the source and everything it started (a headless browser, a crawler)."""
    try:
        if hasattr(os, "killpg"):
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except (ProcessLookupError, PermissionError):
        pass


def run_source(source: str, city: str, minutes: float) -> tuple[str, str]:
    """Run one source in its own process, relay its output into the log, kill it after `minutes`.

    Returns (status, message): ok, FAILED (message = the last line it printed) or TIMEOUT."""
    proc = subprocess.Popen(
        _child_cmd(source, city),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,  # its own process group, so one kill reaches the browsers it started
    )
    expired = threading.Event()

    def stop() -> None:
        expired.set()
        _kill(proc)

    timer = threading.Timer(minutes * 60, stop) if minutes else None
    if timer:
        timer.start()
    last = ""
    try:
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                log.info("  | %s", line)
                last = line
        code = proc.wait()
    finally:
        if timer:
            timer.cancel()
        if proc.poll() is None:
            _kill(proc)
            proc.wait()
    if expired.is_set():
        return "TIMEOUT", f"timed out after {minutes:g} min"
    return ("ok", "") if code == 0 else ("FAILED", last[:90])


def run_one(source: str, city: str) -> int:
    """The child side of run_source: fetch one source for one city (same code as `atlas fetch`)."""
    from .cli import _run

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        _run(source, city)
    except Exception:
        log.exception("[%s] %s failed", city, source)  # the traceback ends with the error the parent shows
        return 1
    return 0


def resolve_city(text: str) -> str | None:
    """'oxford', 'Oxford, Ohio' and 'OXFORD' all find the region key; None if there is no such city."""
    want = text.strip().lower()
    for key, r in config("regions").items():
        names = (key, r["name"].lower(), r.get("short", "").lower(), r["name"].split(",")[0].lower())
        if want in names:
            return key
    return None


def sources_for(city: str) -> list[str]:
    return [k for k, s in config("sources").items() if city in s["regions"] and not s.get("credentials")]


def list_cities() -> None:
    print(f"{'city':12} {'tier':8} sources")
    for key, r in config("regions").items():
        print(f"{key:12} {r['tier']:8} {len(sources_for(key))}   {r['name']}")
    print("\nrun one:  crawler <city>      e.g.  crawler oxford")


SOURCES_FILE = ROOT / "config" / "sources.yaml"


# Connectors that work for any city from its boundary alone (OSM, Overture); the others are per-city feeds.
GENERIC_TYPES = {"overpass", "overture", "osm_destinations", "osm_entrances"}


def register_sources(key: str) -> list[str]:
    """Add a new city to every generic source (osm, overture_places, osm_destinations, osm_entrances).

    A text edit of the `regions: [...]` line, so sources.yaml comments stay. Returns the sources changed."""
    import re

    cfg = config("sources")
    names = [n for n, s in cfg.items() if s["type"] in GENERIC_TYPES and key not in s["regions"]]
    lines, current, changed = SOURCES_FILE.read_text().splitlines(), None, []
    for i, line in enumerate(lines):
        m = re.match(r"^([A-Za-z0-9_]+):", line)
        if m:
            current = m.group(1)
        r = re.match(r"^(  regions: \[)(.*)(\].*)$", line)
        if r and current in names:
            lines[i] = f"{r.group(1)}{r.group(2)}, {key}{r.group(3)}"
            changed.append(current)
    SOURCES_FILE.write_text("\n".join(lines) + "\n")
    config.cache_clear()
    return changed


def add_city(query: str, key: str | None = None, buffer_km: float = 15) -> int:
    """Find the city's OSM boundary, register it, fetch everything, then switch its map on."""
    import re

    from . import regions as reg

    key = key or re.sub(r"[^a-z0-9]+", "_", query.split(",")[0].lower()).strip("_")
    if key in config("regions"):  # a retry after a failed fetch: do not register twice
        print(f"{key} is already registered; fetching again")
        register_sources(key)
    else:
        found = [
            c
            for c in reg.search(query)
            if c["admin_level"] in ("6", "7", "8") or "administrative" in c["category"]
        ]
        if not found:
            print(
                f'no city boundary found for {query!r}; try: atlas region search "{query}"', file=sys.stderr
            )
            return 2
        best = found[0]
        print(f"using OSM relation {best['osm_relation']}: {best['name']}")
        name = query if "," in query else best["name"].split(",")[0]
        note = f"admin_level={best['admin_level']}"
        info = reg.add(key, name, best["osm_relation"], buffer_km, note=note)
        print(f"registered {key}: {info['area_km2']} km2")
        print("added to sources:", ", ".join(register_sources(key)) or "none")
    code = run_city(key, [], [], rebuild_map=False)
    need = [f"{s}.entities.parquet" for s in ("osm", "osm_destinations", "overture_places")]
    from .core import PROCESSED

    if all((PROCESSED / key / n).exists() for n in need):
        reg.set_map(key, True)
        res = _rebuild_map(key)
        log.info("map for %s: %s %s", key, res[1], res[3])
        code = code or (1 if res[1] == "FAILED" else 0)
    else:
        log.warning(
            "%s: not all of %s were fetched, so its map is left off (map: false)", key, ", ".join(need)
        )
        code = 1
    return code


def newest_log(city: str):
    files = sorted((LOGS / city).glob("*.log")) if (LOGS / city).exists() else []
    return files[-1] if files else None


def _rebuild_map(city: str) -> tuple[str, str, float, str]:
    """Rebuild the map when the city has one, and the city's walking graph when it has Directions."""
    from .regions import map_regions

    if city not in map_regions():
        log.info("%s has no map page (dataset cards only): map not rebuilt", city)
        return ("map rebuild", "skipped", 0.0, "map: false in regions.yaml")
    t0 = time.time()
    try:
        from .export_map import write as write_map
        from .export_routing import write as write_graph
        from .routing import PROCESSED
        from .routing_ui import ROUTING_REGIONS

        files = write_map()  # one combined pass: the pages and city switcher are shared
        note = f"{len(files)} files"
        if city in ROUTING_REGIONS and (PROCESSED / city / "walk_edges.parquet").exists():
            write_graph(city)
            note += ", walking graph"
        return ("map rebuild", "ok", time.time() - t0, note)
    except Exception as exc:
        log.exception("map rebuild failed")
        return ("map rebuild", "FAILED", time.time() - t0, f"{type(exc).__name__}: {exc}"[:90])


def run_city(
    city: str,
    only: list[str],
    skip: list[str],
    rebuild_map: bool = True,
    limit_min: float = DEFAULT_LIMIT_MIN,
) -> int:
    from .cli import _ledger

    todo = [s for s in sources_for(city) if (not only or s in only) and s not in skip]
    LOGS.joinpath(city).mkdir(parents=True, exist_ok=True)
    logfile = LOGS / city / f"{datetime.now():%Y%m%d-%H%M%S}.log"
    fh = logging.FileHandler(logfile)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(fh)
    root.addHandler(sh)

    log.info(
        "crawler %s: %d sources, log %s",
        city,
        len(todo),
        logfile.relative_to(ROOT) if logfile.is_relative_to(ROOT) else logfile,
    )
    results: list[tuple[str, str, float, str]] = []
    for i, s in enumerate(todo, 1):
        log.info("[%d/%d] %s", i, len(todo), s)
        t0 = time.time()
        spec = config("sources").get(s, {})
        minutes = spec.get("time_limit_min", limit_min)
        status, msg = run_source(s, city, minutes)
        if status == "TIMEOUT":
            log.error("[%s] %s %s; going on with the next source", city, s, msg)
            _ledger(
                {
                    "source": s,
                    "region": city,
                    "type": spec.get("type", ""),
                    "url": spec.get("url", ""),
                    "started": datetime.fromtimestamp(t0).astimezone().isoformat(timespec="seconds"),
                    "status": "error",
                    "error": msg,
                    "seconds": round(time.time() - t0, 1),
                }
            )
        elif status == "FAILED":
            log.error("[%s] %s failed: %s", city, s, msg)
        results.append((s, status, time.time() - t0, msg))
    try:  # keep the source list and dataset cards current, as `atlas fetch` does
        from .cards import write as write_cards
        from .inventory import write as write_inventory

        write_inventory()
        write_cards()
    except Exception:
        log.exception("could not refresh the source inventory and cards")

    if rebuild_map:
        results.append(_rebuild_map(city))

    failed = [r for r in results if r[1] not in ("ok", "skipped")]
    log.info("summary for %s", city)
    for s, status, sec, err in results:
        log.info("  %-34s %-7s %6.0fs  %s", s, status, sec, err)
    log.info("%d of %d sources fetched; log: %s", len(results) - len(failed), len(results), logfile)
    root.removeHandler(fh)
    root.removeHandler(sh)
    fh.close()
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["_run"] and len(args) == 3:  # child process of run_source
        return run_one(args[1], args[2])
    ap = argparse.ArgumentParser(prog="crawler", description="Fetch all the data for one city.")
    ap.add_argument("city", nargs="?", help="city name, e.g. oxford (or: list, logs <city>)")
    ap.add_argument("extra", nargs="?", help="for `logs`: the city")
    ap.add_argument("--only", default="", help="comma-separated sources to run")
    ap.add_argument("--skip", default="", help="comma-separated sources to leave out")
    ap.add_argument("--no-map", action="store_true", help="fetch only; do not rebuild the map afterwards")
    ap.add_argument(
        "--time-limit",
        type=float,
        default=DEFAULT_LIMIT_MIN,
        metavar="MIN",
        help="minutes per source (0 = no limit)",
    )
    ap.add_argument("--dry-run", action="store_true", help="show what would run, fetch nothing")
    a = ap.parse_args(argv)

    if not a.city or a.city == "list":
        list_cities()
        return 0
    if a.city == "add":
        if not a.extra:
            print('usage: crawler add "Springfield, Ohio"', file=sys.stderr)
            return 2
        return add_city(a.extra)
    if a.city == "logs":
        city = resolve_city(a.extra or "")
        f = newest_log(city) if city else None
        print(f if f else "no logs yet")
        return 0
    city = resolve_city(a.city)
    if not city:
        print(f"unknown city {a.city!r}. Known: {', '.join(config('regions'))}", file=sys.stderr)
        return 2
    only = [x for x in a.only.split(",") if x]
    skip = [x for x in a.skip.split(",") if x]
    bad = [x for x in only + skip if x not in config("sources")]
    if bad:
        print(f"unknown source(s): {', '.join(bad)}. See: python -m atlas.cli sources", file=sys.stderr)
        return 2
    if a.dry_run:
        for s in sources_for(city):
            if (not only or s in only) and s not in skip:
                print(s)
        return 0
    return run_city(city, only, skip, not a.no_map, a.time_limit)


if __name__ == "__main__":
    sys.exit(main())
