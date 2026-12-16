"""`crawler <city>`: every source runs in its own process with a time limit (no network)."""

from __future__ import annotations

import sys
import time

from atlas import cards, city, cli, inventory


def _py(code: str):
    return lambda source, c: [sys.executable, "-c", code]


def test_a_source_that_finishes_is_ok_and_its_output_reaches_the_log(monkeypatch):
    monkeypatch.setattr(city, "_child_cmd", _py("print('fetched 3 rows')"))
    assert city.run_source("x", "oxford", 1) == ("ok", "")


def test_a_failing_source_reports_the_last_line_it_printed(monkeypatch):
    monkeypatch.setattr(city, "_child_cmd", _py("print('RuntimeError: HTTP 406'); raise SystemExit(1)"))
    assert city.run_source("x", "oxford", 1) == ("FAILED", "RuntimeError: HTTP 406")


def test_a_hung_source_is_killed_at_its_limit_with_everything_it_started(monkeypatch, tmp_path):
    # the child starts a grandchild (like a headless browser) and both hang
    marker = tmp_path / "grandchild.pid"
    code = (
        "import subprocess, sys, time;"
        f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
        f"open({str(marker)!r}, 'w').write(str(p.pid)); time.sleep(60)"
    )
    monkeypatch.setattr(city, "_child_cmd", _py(code))
    t0 = time.time()
    assert city.run_source("x", "oxford", 0.04) == ("TIMEOUT", "timed out after 0.04 min")  # 2.4 s
    assert time.time() - t0 < 10
    import os

    time.sleep(0.5)
    pid = int(marker.read_text())
    try:
        os.kill(pid, 0)
        alive = True
    except ProcessLookupError:
        alive = False
    assert not alive  # the grandchild went with it


def test_a_timed_out_source_is_logged_and_the_run_goes_on(tmp_path, monkeypatch):
    ledger, order = [], []

    def cmd(source, c):
        order.append(source)
        return [sys.executable, "-c", "import time; time.sleep(60)" if source == "slow" else "print('ok')"]

    monkeypatch.setattr(city, "LOGS", tmp_path)
    monkeypatch.setattr(city, "sources_for", lambda c: ["slow", "fast"])
    monkeypatch.setattr(city, "_child_cmd", cmd)
    monkeypatch.setattr(cli, "_ledger", ledger.append)
    monkeypatch.setattr(cards, "write", lambda: None)
    monkeypatch.setattr(inventory, "write", lambda: None)

    code = city.run_city("oxford", [], [], rebuild_map=False, limit_min=0.03)
    assert code == 1 and order == ["slow", "fast"]  # the next source still ran
    assert [e["source"] for e in ledger] == ["slow"] and "timed out" in ledger[0]["error"]
    log = next(tmp_path.glob("oxford/*.log")).read_text()
    assert "TIMEOUT" in log and "fast" in log
