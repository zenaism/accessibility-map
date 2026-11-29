"""`type: crawl` sources: run the crawler (docs/crawler_plan.md) for one source, in its own process."""

from __future__ import annotations

import subprocess
import sys

from ..core import log


def run(name: str, spec: dict, region: str) -> None:
    cmd = [sys.executable, "-m", "atlas.crawler.run", name, "--region", region]
    if spec.get("delay"):
        cmd += ["--delay", str(spec["delay"])]
    log.info("[%s] %s: crawling", region, name)
    # relay the crawler's output through the log, so `crawler <city>` keeps it in the run's log file
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in proc.stdout:
        log.info("  | %s", line.rstrip())
    if proc.wait():
        raise subprocess.CalledProcessError(proc.returncode, cmd)
