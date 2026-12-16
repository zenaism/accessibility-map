"""USGS 3DEP 1 m DEM tiles: discover, download (parallel, resumable), sample locally.

Local sampling replaces thousands of getSamples calls against a public server, and pins
the exact tiles (project + publication date) used, which is good for reproducibility.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import requests
from pyproj import Transformer

from .core import ROOT, USER_AGENT, boundary, log

DEM_DIR = ROOT / "data" / "dem"
TNM = "https://tnmaccess.nationalmap.gov/api/v1/products"
PREFERRED_PROJECT = "OH_Statewide_Phase3_2021"  # one consistent LiDAR collection where available


def tiles(region: str) -> list[dict]:
    """One product per 10 km tile: the preferred Ohio project if present, else the newest."""
    items = requests.get(
        TNM,
        timeout=120,
        params={
            "datasets": "Digital Elevation Model (DEM) 1 meter",
            "bbox": ",".join(map(str, boundary(region).bounds)),
            "max": 200,
        },
    ).json()["items"]
    best: dict[str, dict] = {}
    for it in items:
        key = re.search(r"x\d+y\d+", it["title"]).group(0)
        rank = (PREFERRED_PROJECT in it["title"], it["publicationDate"])
        if key not in best or rank > best[key]["_rank"]:
            best[key] = {**it, "_rank": rank}
    return sorted(best.values(), key=lambda t: t["title"])


def _download(t: dict) -> Path:
    path = DEM_DIR / Path(t["downloadURL"]).name
    if path.exists() and path.stat().st_size == t["sizeInBytes"]:
        return path
    tmp = path.with_suffix(".part")
    with requests.get(t["downloadURL"], stream=True, timeout=120, headers={"User-Agent": USER_AGENT}) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 22):
                f.write(chunk)
    tmp.rename(path)
    log.info("downloaded %s (%.0f MB)", path.name, t["sizeInBytes"] / 1e6)
    return path


def download(region: str, workers: int = 4) -> list[Path]:
    DEM_DIR.mkdir(parents=True, exist_ok=True)
    ts = tiles(region)
    log.info("[%s] %d DEM tiles, %.2f GB", region, len(ts), sum(t["sizeInBytes"] for t in ts) / 1e9)
    cols = ("title", "publicationDate", "sizeInBytes", "downloadURL")
    pd.DataFrame([{k: t[k] for k in cols} for t in ts]).to_csv(  # provenance: exact tiles used
        DEM_DIR / f"{region}_tiles.csv", index=False
    )
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(_download, ts))


def sample(region: str, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Elevation (m) at WGS84 points from the region's downloaded tiles; NaN where no data."""
    z = np.full(len(lon), np.nan)
    files = pd.read_csv(DEM_DIR / f"{region}_tiles.csv").downloadURL.map(lambda u: DEM_DIR / Path(u).name)
    for f in files:
        with rasterio.open(f) as src:
            x, y = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True).transform(lon, lat)
            b = src.bounds
            m = np.isnan(z) & (x >= b.left) & (x < b.right) & (y > b.bottom) & (y <= b.top)
            if not m.any():
                continue
            vals = np.fromiter((v[0] for v in src.sample(zip(x[m], y[m], strict=True))), float, m.sum())
            if src.nodata is not None:
                vals[vals == src.nodata] = np.nan
            z[m] = vals
    return z


def _products(region: str, tries: int = 5) -> list[dict]:
    """Every 1 m product that overlaps the region (several projects can cover the same 10 km tile). The
    listing service sometimes answers with an error page instead of the list, so ask again a few times."""
    params = {
        "datasets": "Digital Elevation Model (DEM) 1 meter",
        "bbox": ",".join(map(str, boundary(region).bounds)),
        "max": 200,
    }
    for attempt in range(1, tries + 1):
        try:
            return requests.get(TNM, timeout=120, params=params).json()["items"]
        except (requests.RequestException, KeyError, ValueError) as e:
            if attempt == tries:
                raise
            log.warning("tile listing failed (%s: %s), retry %d/%d", type(e).__name__, e, attempt, tries)
            time.sleep(15 * attempt)
    raise AssertionError("unreachable")


def tile_key(easting: float, northing: float) -> str:
    """USGS 10 km tile name of a UTM point. A tile is named by its west column and its NORTH edge's row: y431
    covers northing 4,300,000 to 4,310,000 m, so a point at 4,306,000 m is in y431 (not y430)."""
    return f"x{int(easting // 10000)}y{int(northing // 10000) + 1}"


def fill_gaps(region: str, step_m: float = 500, min_missing: float = 0.05) -> list[Path]:
    """The tile picker takes the newest project per 10 km tile, but a newer project can cover only a sliver of
    it (central Washington DC: a 17 MB 2026 product beside a 484 MB 2014 one that covers the whole city).
    Sample a grid across the region, and for every tile where more than `min_missing` of the points have no
    height, download the largest other product for that tile and add it to the tile list. `sample` fills
    gaps from later files, so the newest data is still used wherever it exists."""
    import shapely
    from pyproj import Transformer

    poly = boundary(region)
    lon0, lat0, lon1, lat1 = poly.bounds
    dlat = step_m / 111_320
    dlon = step_m / (111_320 * float(np.cos(np.radians((lat0 + lat1) / 2))))
    lon, lat = np.meshgrid(np.arange(lon0, lon1, dlon), np.arange(lat0, lat1, dlat))
    lon, lat = lon.ravel(), lat.ravel()
    inside = shapely.contains_xy(poly, lon, lat)
    lon, lat = lon[inside], lat[inside]
    zone = int((poly.centroid.x + 180) // 6) + 1
    x, y = Transformer.from_crs("EPSG:4326", f"EPSG:326{zone:02d}", always_xy=True).transform(lon, lat)
    key = np.array([tile_key(a, b) for a, b in zip(x, y, strict=True)])
    missing = np.isnan(sample(region, lon, lat))
    csv = DEM_DIR / f"{region}_tiles.csv"
    have = pd.read_csv(csv)
    products, new = _products(region), []
    for k in sorted(set(key)):
        share = missing[key == k].mean()
        if share <= min_missing:
            continue
        cands = [
            t
            for t in products
            if k in t["title"]
            and Path(t["downloadURL"]).name not in set(have.downloadURL.map(lambda u: Path(u).name))
        ]
        if not cands:
            log.warning(
                "[%s] tile %s is %.0f%% without height and has no other product", region, k, 100 * share
            )
            continue
        best = max(cands, key=lambda t: t["sizeInBytes"])
        log.info("[%s] tile %s: %.0f%% without height; adding %s", region, k, 100 * share, best["title"])
        new.append(best)
    if not new:
        return []
    paths, cols = [], ("title", "publicationDate", "sizeInBytes", "downloadURL")
    for t in new:
        for attempt in range(1, 4):  # the tile servers time out now and then
            try:
                paths.append(_download(t))
                break
            except requests.RequestException as e:
                if attempt == 3:
                    raise
                log.warning("%s failed (%s), retry %d/3", t["title"], e, attempt)
                time.sleep(20 * attempt)
        have = pd.concat([have, pd.DataFrame([{k: t[k] for k in cols}])])
        have.to_csv(csv, index=False)  # kept after every tile, so a stopped run loses nothing
    now_missing = np.isnan(sample(region, lon, lat)).mean()
    log.info("[%s] after filling gaps, %.1f%% of grid points still have no height", region, 100 * now_missing)
    return paths


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Download 1 m DEM tiles for a region, or fill the gaps in them")
    ap.add_argument("--region", required=True)
    ap.add_argument("--fill-gaps", action="store_true", help="add products for tiles with missing heights")
    a = ap.parse_args()
    for f in fill_gaps(a.region) if a.fill_gaps else download(a.region):
        print(f.name)
