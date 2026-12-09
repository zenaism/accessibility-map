# ruff: noqa: E501
"""Build the two basemap styles of the MapLibre map (D-150) from OpenFreeMap's Liberty style.

    python scripts/make_map_style.py

Reads the unchanged copy in src/atlas/web/vendor/openfreemap/liberty.json and writes
src/atlas/web/map/style/basemap-light.json and basemap-dark.json. What changes:

- OpenFreeMap's own place names and icons are removed (transit stops stay): every place on the map is one of ours,
  so every name can be tapped and opens our card.
- House numbers are drawn from zoom 17 (the tiles carry them, no ready-made style shows them).
- Buildings stay flat (the 3D layer is removed), which reads calmer and keeps pins on the ground.
- The dark style is the light one with every colour turned: dark ground, light text, roads a step lighter than the ground.

Rerun after replacing liberty.json with a newer copy. The tiles, fonts and icons still come from tiles.openfreemap.org.
"""

from __future__ import annotations

import colorsys
import copy
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/atlas/web/vendor/openfreemap/liberty.json"
OUT = ROOT / "src/atlas/web/map/style"
FONT = ["Noto Sans Regular"]
DROP = {"poi_r1", "poi_r7", "poi_r20", "building-3d"}

NUM = r"\s*([\d.]+)%?\s*"
RGB = re.compile(rf"^rgba?\({NUM},{NUM},{NUM}(?:,{NUM})?\)$")
HSL = re.compile(rf"^hsla?\({NUM},{NUM},{NUM}(?:,{NUM})?\)$")
HEX = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def parse(s: str):
    """A CSS colour as (hue 0-1, saturation 0-1, lightness 0-1, alpha), or None when the string is not a colour."""
    s = s.strip()
    m = HEX.match(s)
    if m:
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
        hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
        return hh, ss, ll, 1.0
    m = RGB.match(s)
    if m:
        r, g, b = (float(m.group(i)) / 255 for i in (1, 2, 3))
        hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
        return hh, ss, ll, float(m.group(4)) if m.group(4) else 1.0
    m = HSL.match(s)
    if m:
        return (
            float(m.group(1)) / 360,
            float(m.group(2)) / 100,
            float(m.group(3)) / 100,
            float(m.group(4)) if m.group(4) else 1.0,
        )
    return None


def fmt(h, s, light, a) -> str:
    body = f"{round(h * 360)},{round(s * 100)}%,{round(light * 100)}%"
    return f"hsl({body})" if a >= 1 else f"hsla({body},{round(a, 2)})"


def role(layer: dict) -> str:
    i = layer["id"]
    if layer["type"] == "line" and re.match(r"^(road|bridge|tunnel)_", i):
        if i.endswith("_casing"):
            return "casing"
        if not re.search(r"rail|hatching|arrow|path|pattern", i):
            return "road"
    return "other"


def turn(value, kind: str):
    """The dark version of one paint value: colours are turned, everything else is kept."""
    if isinstance(value, str):
        c = parse(value)
        if not c:
            return value
        h, s, light, a = c
        if kind == "road":  # a step lighter than the ground, so streets read as streets
            return fmt(h, s * 0.12, 0.24 + (1 - light) * 0.38, a)
        if kind == "casing":
            return fmt(h, s * 0.3, 0.06 + (1 - light) * 0.1, a)
        return fmt(h, s * 0.55, 0.10 + (1 - light) * 0.78, a)
    if isinstance(value, list):
        return [turn(v, kind) for v in value]
    if isinstance(value, dict):
        return {k: turn(v, kind) for k, v in value.items()}
    return value


def light_style() -> dict:
    s = json.loads(SRC.read_text())
    vec = next(k for k, v in s["sources"].items() if v["type"] == "vector")
    layers = []
    for layer in s["layers"]:
        if layer["id"] in DROP:
            continue
        if layer["id"] == "building":
            layer.pop("maxzoom", None)  # flat buildings at every zoom, now that the 3D layer is gone
        layers.append(layer)
        if layer["id"] == "building":
            layers.append(
                {
                    "id": "atlas_housenumber",
                    "type": "symbol",
                    "source": vec,
                    "source-layer": "housenumber",
                    "minzoom": 17,
                    "layout": {
                        "text-field": ["get", "housenumber"],
                        "text-font": FONT,
                        "text-size": 10.5,
                        "text-padding": 4,
                    },
                    "paint": {"text-color": "#6c7a84", "text-halo-color": "#ffffff", "text-halo-width": 1},
                }
            )
    s["layers"] = layers
    s["name"] = "Accessibility Map basemap (light)"
    s["metadata"] = {
        "atlas:source": "OpenFreeMap Liberty (https://tiles.openfreemap.org/styles/liberty), edited by scripts/make_map_style.py",
        "atlas:licence": "Style code BSD 3-Clause, design CC BY 4.0 (OSM Liberty / OSM Bright); see vendor/openfreemap/LICENSE-styles.md",
    }
    return s


def dark_style(light: dict) -> dict:
    s = copy.deepcopy(light)
    s["name"] = "Accessibility Map basemap (dark)"
    out = []
    for layer in s["layers"]:
        if layer["type"] == "raster" or "fill-pattern" in layer.get("paint", {}):
            continue  # a light shaded-relief picture and a light paving pattern: both glare on a dark map
        if "paint" in layer:
            layer["paint"] = turn(layer["paint"], role(layer))
        out.append(layer)
    s["layers"] = out
    s["sources"] = {k: v for k, v in s["sources"].items() if v["type"] != "raster"}
    return s


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    light = light_style()
    for name, style in (("light", light), ("dark", dark_style(light))):
        f = OUT / f"basemap-{name}.json"
        f.write_text(json.dumps(style, separators=(",", ":"), ensure_ascii=False) + "\n")
        print(f"{f.relative_to(ROOT)}: {len(style['layers'])} layers, {f.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
