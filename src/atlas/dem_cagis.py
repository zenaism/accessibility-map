"""A second elevation model for Cincinnati: the Hamilton County (CAGIS) LiDAR DEM, as local raster tiles.

The routing slopes come from USGS 3DEP (atlas.dem). A slope is only as good as its elevation model, so
docs/routing_data_plan.md phase 7 cross-checks it against a second, independent one. CAGIS publishes its DEM
as an ArcGIS ImageServer. Asking it for the height of every walking node (getSamples) takes about five
hours; asking it for raster tiles (exportImage) takes about 25 s a tile and 24 tiles cover the city. The
tiles are written to data/dem/ (git-ignored, re-downloadable) and sampled locally, like the 3DEP tiles.

  python -m atlas.dem_cagis --region cincinnati   download any missing tiles (resumable)

Cells are 10 ft (3 m) square, bilinear, in EPSG:3735 (Ohio South, US survey feet). That is coarser than the
1 m 3DEP data, so this model smooths small features: it is a cross-check on grades over 10 m or more, not a
rival. Heights are in US survey feet and are converted to metres here.
"""

from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import requests
from pyproj import Transformer

from .core import USER_AGENT, boundary, log, now
from .dem import DEM_DIR

URL = "https://cagisonline.hamilton-co.org/arcgis/rest/services/CAGIS_Elevation_Current/ImageServer"
CRS = "EPSG:3735"
FT_TO_M = 0.3048006096  # US survey foot
CELL_FT = 10
TILE_PX = 2000
NODATA = -9999.0
MARGIN_FT = 600  # past the city boundary, so nodes just outside it are still covered


def tile_grid(region: str, cell_ft: int = CELL_FT, px: int = TILE_PX) -> list[dict]:
    """Square tiles of px x px cells covering the region's boundary, snapped to multiples of the tile size."""
    lon0, lat0, lon1, lat1 = boundary(region).bounds
    to_ft = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    xs, ys = to_ft.transform([lon0, lon1, lon0, lon1], [lat0, lat0, lat1, lat1])
    side = cell_ft * px
    i0, i1 = math.floor((min(xs) - MARGIN_FT) / side), math.floor((max(xs) + MARGIN_FT) / side)
    j0, j1 = math.floor((min(ys) - MARGIN_FT) / side), math.floor((max(ys) + MARGIN_FT) / side)
    return [
        {"i": i, "j": j, "xmin": i * side, "ymin": j * side, "xmax": (i + 1) * side, "ymax": (j + 1) * side}
        for j in range(j0, j1 + 1)
        for i in range(i0, i1 + 1)
    ]


def tile_path(region: str, t: dict) -> Path:
    return DEM_DIR / f"cagis_{region}_x{t['i']}y{t['j']}.tif"


def _export(t: dict, cell_ft: int, px: int) -> bytes:
    r = requests.get(
        f"{URL}/exportImage",
        params={
            "bbox": f"{t['xmin']},{t['ymin']},{t['xmax']},{t['ymax']}",
            "bboxSR": 3735,
            "imageSR": 3735,
            "size": f"{px},{px}",
            "format": "tiff",
            "pixelType": "F32",
            "interpolation": "RSP_BilinearInterpolation",
            "noData": NODATA,
            "f": "image",
        },
        timeout=300,
        headers={"User-Agent": USER_AGENT},
    )
    r.raise_for_status()
    if "tiff" not in r.headers.get("content-type", ""):
        raise RuntimeError(f"CAGIS did not return a TIFF: {r.text[:200]}")
    return r.content


def download(region: str, cell_ft: int = CELL_FT, px: int = TILE_PX, retries: int = 3) -> list[Path]:
    """Download every missing tile (resumable); data/dem/cagis_<region>_tiles.csv records what was used."""
    DEM_DIR.mkdir(parents=True, exist_ok=True)
    grid = tile_grid(region, cell_ft, px)
    log.info("[%s] %d CAGIS DEM tiles (%d ft cells)", region, len(grid), cell_ft)
    out = []
    for t in grid:
        path = tile_path(region, t)
        if not path.exists():
            for attempt in range(1, retries + 1):
                try:
                    data = _export(t, cell_ft, px)
                    break
                except (requests.RequestException, RuntimeError) as e:
                    if attempt == retries:
                        raise
                    log.warning(
                        "CAGIS tile x%dy%d failed (%s), retry %d/%d", t["i"], t["j"], e, attempt, retries
                    )
                    time.sleep(20 * attempt)
            tmp = path.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.rename(path)
            log.info("downloaded %s (%.1f MB)", path.name, len(data) / 1e6)
            time.sleep(1.0)  # be polite to a public server
        out.append(path)
    pd.DataFrame(
        [
            {
                "file": tile_path(region, t).name,
                **{k: t[k] for k in ("xmin", "ymin", "xmax", "ymax")},
                "cell_ft": cell_ft,
            }
            for t in grid
        ]
    ).assign(source=URL, crs=CRS, retrieved=now()).to_csv(DEM_DIR / f"cagis_{region}_tiles.csv", index=False)
    return out


def bilinear(a: np.ndarray, row: np.ndarray, col: np.ndarray) -> np.ndarray:
    """Bilinear interpolation of array `a` at fractional (row, col) cell-centre coordinates; NaN where a
    neighbour is missing. Coordinates are clipped to the array (a point on the edge uses the edge cells)."""
    r = np.clip(row, 0, a.shape[0] - 1)
    c = np.clip(col, 0, a.shape[1] - 1)
    r0 = np.minimum(np.floor(r).astype(int), a.shape[0] - 2)
    c0 = np.minimum(np.floor(c).astype(int), a.shape[1] - 2)
    fr, fc = r - r0, c - c0
    out = np.zeros(len(r))
    bad = np.zeros(len(r), bool)
    for dr, dc, w in (
        (0, 0, (1 - fr) * (1 - fc)),
        (0, 1, (1 - fr) * fc),
        (1, 0, fr * (1 - fc)),
        (1, 1, fr * fc),
    ):
        v = a[r0 + dr, c0 + dc]
        bad |= np.isnan(v) & (w > 0)  # a missing cell only matters if the point leans on it
        out += np.where(w > 0, np.nan_to_num(v), 0.0) * w
    out[bad] = np.nan
    return out


def sample(region: str, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Elevation (m) at WGS84 points from the region's CAGIS tiles; NaN where there is no data. Raises if the
    tiles have not been downloaded."""
    csv = DEM_DIR / f"cagis_{region}_tiles.csv"
    if not csv.exists():
        raise FileNotFoundError(
            f"no CAGIS tiles for {region}: run python -m atlas.dem_cagis --region {region}"
        )
    tiles = pd.read_csv(csv)
    x, y = Transformer.from_crs("EPSG:4326", CRS, always_xy=True).transform(lon, lat)
    z = np.full(len(x), np.nan)
    for t in tiles.itertuples():
        m = (x >= t.xmin) & (x < t.xmax) & (y > t.ymin) & (y <= t.ymax)
        if not m.any():
            continue
        with rasterio.open(DEM_DIR / t.file) as src:
            a = src.read(1).astype(float)
            a[(a == NODATA) | (a <= 0)] = np.nan
            cell = src.transform.a
            col = (x[m] - src.bounds.left) / cell - 0.5
            row = (src.bounds.top - y[m]) / cell - 0.5
            z[m] = bilinear(a, row, col) * FT_TO_M
    return z


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--region", default="cincinnati")
    a = ap.parse_args()
    files = download(a.region)
    size = sum(f.stat().st_size for f in files)
    print(f"{a.region}: {len(files)} tiles, {size / 1e6:.0f} MB in {DEM_DIR}")


if __name__ == "__main__":
    main()
