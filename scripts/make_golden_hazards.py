"""Write tests/golden_hazards_oxford.json: a hand-made 311 overlay on golden Oxford routes, with the result
Python's routing.route(hazards=...) gives. tests/js/hazards.test.js loads the same overlay into the browser
code and must get the same path, wording and totals.

The overlay is made here, not from real 311 data, so the test never depends on today's date or a refetch.
Two edges on each chosen route get a price multiplier and a note (a big one for the first case, so that it
reroutes). Needs the exported graph (data/map/routing/oxford.graph.json).

Run: PYTHONPATH=src python scripts/make_golden_hazards.py
"""

from __future__ import annotations

import json

from atlas import export_routing, routing
from atlas.core import ROOT

REGION = "oxford"
OUT = ROOT / "tests" / "golden_hazards_oxford.json"
GRAPH = ROOT / "data" / "map" / "routing" / f"{REGION}.graph.json"
MULTS = [
    [3.0, 2.5],
    [1.02, 1.05],
    [1.02, 1.05],
]  # case 1 reroutes around the reports; the others stay and carry the notes
NOTES = [
    "open City report as of 2026-11-07: hazardous sidewalk, filed 2026-10-01",
    "open City reports as of 2026-11-07: sidewalk obstruction, filed 2026-11-05; "
    "broken curb, filed 2026-09-12",
]


def main() -> None:
    golden = json.loads((ROOT / "tests" / "golden_routes_oxford.json").read_text())
    g, nodes, _, _ = routing.network(REGION)
    order, index = export_routing.edge_order(g, nodes)
    where = {(a, b): i for i, (a, b) in enumerate(order)} | {(b, a): i for i, (a, b) in enumerate(order)}
    graph_id = json.loads(GRAPH.read_text())["id"]

    cases = []
    used = set()
    for pair in golden["pairs"]:
        r = pair["results"]["wheelchair"]
        if not r.get("result") or r["result"]["length_feet"] < 1500 or len(r["result"]["directions"]) < 4:
            continue
        a, b = pair["from"], pair["to"]
        path_nodes = [int(nodes.node_id[i]) for i in r["path"]]
        mid = len(path_nodes) // 3
        edges = [(path_nodes[mid], path_nodes[mid + 1]), (path_nodes[2 * mid], path_nodes[2 * mid + 1])]
        if len({where[e] for e in edges}) < 2 or any(where[e] in used for e in edges):
            continue
        used |= {where[e] for e in edges}
        overlay = {
            "version": 1,
            "region": REGION,
            "asof": "2026-11-07",
            "valid_until": "2099-01-01",
            "graph_id": graph_id,
            "edges": [where[e] for e in edges],
            "mult": MULTS[len(cases)],
            "note": NOTES,
            "u": [e[0] for e in edges],
            "v": [e[1] for e in edges],
        }
        hz = {
            "mult": {k: m for e, m in zip(edges, overlay["mult"], strict=True) for k in (e, e[::-1])},
            "note": {k: t for e, t in zip(edges, NOTES[:2], strict=True) for k in (e, e[::-1])},
        }
        out = {}
        for profile in ("wheelchair", "blind"):
            res = routing.route(REGION, a[0], a[1], b[0], b[1], profile, hazards=hz)
            plain = routing.route(REGION, a[0], a[1], b[0], b[1], profile)
            out[profile] = {
                "directions": res["directions"],
                "length_feet": res["length_feet"],
                "confidence_text": res["confidence_text"],
                "hazards": res.get("hazards", []),
                "same_route_as_without": res["line"] == plain["line"],
                "line": res["line"],
            }
        cases.append({"label": pair["label"], "from": a, "to": b, "overlay": overlay, "results": out})
        if len(cases) == 3:
            break
    OUT.write_text(json.dumps({"region": REGION, "cases": cases}, indent=1))
    changed = sum(not c["results"]["wheelchair"]["same_route_as_without"] for c in cases)
    print(
        f"{len(cases)} cases -> {OUT} ({changed} reroute, {len(cases) - changed} keep the route, notes shown)"
    )


if __name__ == "__main__":
    main()
