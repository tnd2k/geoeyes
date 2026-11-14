"""DEM access: ellipsoidal heights at lat/lon (port of ``modules/utils/dem.py``).

Sources:
  * SRTM 1" tiles ``N19W099.SRTMGL1.hgt(.zip)`` in a folder — by default SNAP's cache
    ``~/.snap/auxdata/dem/SRTM 1Sec HGT`` (heights above the EGM96 geoid), missing tiles downloaded from
    the ESA mirror SNAP uses;
  * Copernicus GLO-30 (``copernicus-30``, EGM2008), tiles downloaded from AWS open data into the workspace
    cache — also covers latitudes above 60 deg where SRTM has no data;
  * Google GEM-15 (``gem-15-dsm`` / ``gem-15-dtm``, 15 m from sub-metre optical stereo, EGM96, CC-BY; public
    COGs in UTM zones, read by range requests and copied onto a 0.5" lat/lon grid over the area of interest; water
    and other voids filled from GLO-30);
  * any single-band GeoTIFF in EPSG:4326 (pass ``datum``).

Orthometric heights become ellipsoidal with the EGM96 15' grid shipped with SNAP
(``~/.snap/auxdata/dem/egm96/ww15mgh_b.zip``). EGM96 and EGM2008 differ by well under a metre over
most land, so EGM96 is also used for EGM2008 DEMs.
"""
from __future__ import annotations

import logging
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates

from geoeyes.core.errors import DataError

log = logging.getLogger(__name__)

SNAP_DEM_ROOT = Path.home() / ".snap" / "auxdata" / "dem"
SRTM1_DIR = SNAP_DEM_ROOT / "SRTM 1Sec HGT"
EGM96_ZIP = SNAP_DEM_ROOT / "egm96" / "ww15mgh_b.zip"
SRTM1_URL = "https://step.esa.int/auxdata/dem/SRTMGL1/"           # the mirror SNAP downloads from
GLO30_URL = "https://copernicus-dem-30m.s3.amazonaws.com/"        # Copernicus GLO-30 COGs (AWS open data)


def _sample(grid: np.ndarray, r: np.ndarray, c: np.ndarray, order: int = 1, **kw) -> np.ndarray:
    """Spline sample of ``grid`` at fractional (row, col) of any shape."""
    shape = np.shape(r)
    r, c = np.ravel(r).astype(float), np.ravel(c).astype(float)
    for v, n in ((r, grid.shape[0] - 1), (c, grid.shape[1] - 1)):
        cl = np.clip(v, 0, n)
        near = np.abs(v - cl) < 1e-6
        v[near] = cl[near]
    out = map_coordinates(grid, [r, c], order=order, **kw)
    return out.reshape(shape) if shape else out[0]


class Geoid:
    """EGM96 undulation N (m) from the NGA 15' text grid (north-to-south rows, lon 0..360)."""

    def __init__(self, path: Path = EGM96_ZIP):
        path = Path(path)
        if not path.exists():
            raise DataError(f"geoid grid not found: {path}")
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as zf:
                text = zf.read(zf.namelist()[0]).decode("ascii")
        else:
            text = path.read_text(encoding="ascii")
        vals = np.array(text.split(), dtype=float)
        self.lat_min, self.lat_max, self.lon_min, self.lon_max, self.dlat, self.dlon = vals[:6]
        ny = int(round((self.lat_max - self.lat_min) / self.dlat)) + 1
        nx = int(round((self.lon_max - self.lon_min) / self.dlon)) + 1
        self.grid = vals[6:6 + ny * nx].reshape(ny, nx)

    def undulation(self, lat, lon) -> np.ndarray:
        lat, lon = np.broadcast_arrays(np.asarray(lat, float), np.asarray(lon, float))
        r = (self.lat_max - lat) / self.dlat
        c = np.mod(lon - self.lon_min, 360.0) / self.dlon
        return _sample(self.grid, r, c, mode="nearest")


@dataclass
class Dem:
    """Regular lat/lon grid; ``height`` is orthometric (datum != 'ellipsoid') or ellipsoidal."""

    height: np.ndarray           # (ny, nx), NaN = void; row 0 = north edge
    lat0: float                  # latitude of row 0 (pixel centre)
    lon0: float                  # longitude of column 0 (pixel centre)
    dlat: float                  # > 0, rows go south
    dlon: float
    datum: str                   # 'EGM96' | 'EGM2008' | 'ellipsoid'
    source: str
    geoid: Geoid | None = None

    def _voids(self, order: int):
        """(grid with the voids filled by the nearest height, void mask grown to the interpolation support) or
        (height, None) without voids; cached per height array and order."""
        key = (id(self.height), order)
        cache = self.__dict__.setdefault("_void_cache", {})
        if key not in cache:
            void = np.isnan(self.height)
            if not void.any():
                cache[key] = (self.height, None)
            else:
                from scipy.ndimage import binary_dilation, distance_transform_edt
                idx = distance_transform_edt(void, return_distances=False, return_indices=True)
                filled = self.height[tuple(idx)]
                grow = binary_dilation(void, iterations=order - 1) if order > 1 else void
                cache[key] = (filled, grow.astype(np.float32))
        return cache[key]

    def orthometric(self, lat, lon, order: int = 1) -> np.ndarray:
        """Height at (lat, lon); NaN where a void enters the interpolation. The voids used to be a -1e4 sentinel
        cut at -1e3, which let a void with weight < ~0.27 through as a wrong height (Mexico City, GEM-15: 121 m and
        -542 m next to 2225 m ground)."""
        lat, lon = np.broadcast_arrays(np.asarray(lat, float), np.asarray(lon, float))
        r = (self.lat0 - lat) / self.dlat
        c = (lon - self.lon0) / self.dlon
        grid, void = self._voids(order)
        h = _sample(grid, r, c, order=order, mode="constant", cval=np.nan)
        if void is not None:
            touched = _sample(void, r, c, order=1, mode="constant", cval=0.0)
            h = np.where(touched > 0, np.nan, h)    # a void in the neighbourhood -> NaN
        return h

    def ellipsoidal(self, lat, lon, order: int = 1) -> np.ndarray:
        h = self.orthometric(lat, lon, order)
        if self.datum == "ellipsoid":
            return h
        if self.geoid is None:
            self.geoid = Geoid()
        return h + self.geoid.undulation(lat, lon)

    def covers(self, lat, lon) -> bool:
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        s = self.lat0 - (self.height.shape[0] - 1) * self.dlat
        e = self.lon0 + (self.height.shape[1] - 1) * self.dlon
        return bool(np.all((lat <= self.lat0) & (lat >= s) & (lon >= self.lon0) & (lon <= e)))


def _srtm_tile_name(lat: int, lon: int) -> str:
    return f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}{'E' if lon >= 0 else 'W'}{abs(lon):03d}"


def _read_hgt(path: Path) -> np.ndarray:
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as zf:
            name = next(n for n in zf.namelist() if n.lower().endswith(".hgt"))
            raw = zf.read(name)
    else:
        raw = path.read_bytes()
    n = int(round(np.sqrt(len(raw) // 2)))
    a = np.frombuffer(raw, dtype=">i2").reshape(n, n).astype(np.float32)
    a[a == -32768] = np.nan
    return a


def _download(url: str, dest: Path, attempts: int = 3) -> bool:
    """``url`` -> ``dest`` (atomic); False when the server has no such file (404: an all-ocean tile)."""
    import time

    import requests

    from geoeyes.core import netrate
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    for k in range(1, attempts + 1):
        try:
            with requests.get(url, stream=True, timeout=300) as r:
                if r.status_code == 404:
                    return False
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                        netrate.add(len(chunk))
            tmp.replace(dest)
            log.info("downloaded DEM tile %s", dest.name)
            return True
        except requests.RequestException as exc:
            if k == attempts:
                raise DataError(f"DEM tile download failed: {url} ({exc})") from exc
            time.sleep(5 * k)
    return False


def load_srtm1(south: float, north: float, west: float, east: float, folder: Path = SRTM1_DIR, *,
               download: bool | None = None) -> Dem:
    """Mosaic the SRTM 1" tiles covering the box (tiles share their edge rows/columns). Missing tiles are
    downloaded from the ESA mirror SNAP uses (``download``, default: only into SNAP's own cache); a tile the
    server does not have is ocean (0 m)."""
    folder = Path(folder)
    if download is None:
        download = folder == SRTM1_DIR
    lats = range(int(np.floor(south)), int(np.floor(north)) + 1)
    lons = range(int(np.floor(west)), int(np.floor(east)) + 1)
    rows, missing = [], []
    for la in sorted(lats, reverse=True):
        row = []
        for lo in lons:
            name = _srtm_tile_name(la, lo)
            hits = list(folder.glob(f"{name}*.hgt*")) if folder.is_dir() else []
            if not hits and download:
                dest = folder / f"{name}.SRTMGL1.hgt.zip"
                if _download(f"{SRTM1_URL}{dest.name}", dest):
                    hits = [dest]
                else:
                    log.info("SRTM tile %s does not exist (ocean): 0 m", name)
                    row.append(np.zeros((3601, 3601), np.float32))
                    continue
            if not hits:
                missing.append(name)
                row.append(None)
                continue
            row.append(_read_hgt(hits[0]))
        rows.append(row)
    if missing:
        raise DataError(f"missing SRTM 1\" tiles in {folder}: {', '.join(missing)}")
    n = rows[0][0].shape[0]
    mosaic = np.vstack([np.hstack([t if j == 0 else t[:, 1:] for j, t in enumerate(r)]) if i == 0 else
                        np.hstack([t[1:] if j == 0 else t[1:, 1:] for j, t in enumerate(r)])
                        for i, r in enumerate(rows)])
    step = 1.0 / (n - 1)
    return Dem(mosaic, float(max(lats) + 1), float(min(lons)), step, step, "EGM96", f"SRTM 1\" ({folder})")


def load_geotiff(path: Path, datum: str = "EGM2008", bbox=None) -> Dem:
    """Single-band GeoTIFF in EPSG:4326, optionally windowed by bbox = (south, north, west, east)."""
    import rasterio
    from rasterio.windows import Window

    with rasterio.open(path) as ds:
        if ds.crs is not None and not ds.crs.is_geographic:
            raise DataError(f"{path}: DEM must be geographic (EPSG:4326), got {ds.crs}")
        win = None
        if bbox is not None:
            s, n, w, e = bbox
            pad = 0.01
            t = ds.transform
            c0 = max(int(np.floor((w - pad - t.c) / t.a)), 0)
            c1 = min(int(np.ceil((e + pad - t.c) / t.a)), ds.width)
            r0 = max(int(np.floor((t.f - (n + pad)) / -t.e)), 0)
            r1 = min(int(np.ceil((t.f - (s - pad)) / -t.e)), ds.height)
            if c1 <= c0 or r1 <= r0:
                raise DataError(f"{path}: DEM does not cover {bbox}")
            win = Window(c0, r0, c1 - c0, r1 - r0)
        h = ds.read(1, window=win, masked=True).astype(np.float32).filled(np.nan)
        t = ds.window_transform(win) if win is not None else ds.transform
    return Dem(h, t.f + t.e / 2, t.c + t.a / 2, -t.e, t.a, datum, str(path))


def _glo30_name(lat: int, lon: int) -> str:
    return (f"Copernicus_DSM_COG_10_{'N' if lat >= 0 else 'S'}{abs(lat):02d}_00_"
            f"{'E' if lon >= 0 else 'W'}{abs(lon):03d}_00_DEM")


def load_copernicus30(south: float, north: float, west: float, east: float, cache: Path) -> Dem:
    """Copernicus GLO-30 (EGM2008 heights) over the box: tiles downloaded once into ``cache`` and mosaicked
    (tiles absent from the archive are ocean, 0 m)."""
    import rasterio
    from rasterio.merge import merge
    cache = Path(cache)
    files = []
    for la in range(int(np.floor(south)), int(np.floor(north)) + 1):
        for lo in range(int(np.floor(west)), int(np.floor(east)) + 1):
            name = _glo30_name(la, lo)
            dest = cache / f"{name}.tif"
            if dest.exists() or _download(f"{GLO30_URL}{name}/{name}.tif", dest):
                files.append(dest)
            else:
                log.info("GLO-30 tile %s does not exist (ocean): 0 m", name)
    if not files:
        raise DataError(f"no Copernicus GLO-30 tile over {south}..{north}, {west}..{east}")
    srcs = [rasterio.open(f) for f in files]
    try:
        step = min(abs(s.transform.a) for s in srcs)     # tiles above 50 deg are coarser in longitude
        mosaic, transform = merge(srcs, bounds=(west - 0.01, south - 0.01, east + 0.01, north + 0.01),
                                  res=(step, step), nodata=np.nan, resampling=rasterio.enums.Resampling.bilinear)
    finally:
        for s in srcs:
            s.close()
    h = np.nan_to_num(mosaic[0].astype(np.float32), nan=0.0)   # outside the tiles = ocean
    return Dem(h, transform.f + transform.e / 2, transform.c + transform.a / 2, -transform.e, transform.a,
               "EGM2008", "Copernicus GLO-30")


AW3D30_URL = "https://ai4edataeuwest.blob.core.windows.net/alos-dem/AW3D30_global/"
AW3D30_TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/alos-dem"


def load_aw3d30(south: float, north: float, west: float, east: float, cache: Path) -> Dem:
    """JAXA ALOS World 3D-30m (AW3D30, PRISM stereo 2006–2011, EGM96 heights), from the Microsoft Planetary Computer
    copy (anonymous SAS token): tiles downloaded once into ``cache``; voids NaN."""
    import json
    import urllib.request

    import rasterio
    from rasterio.merge import merge
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    files, token = [], None
    for la in range(int(np.floor(south)), int(np.floor(north)) + 1):
        for lo in range(int(np.floor(west)), int(np.floor(east)) + 1):
            name = f"ALPSMLC30_{'N' if la >= 0 else 'S'}{abs(la):03d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}_DSM.tif"
            dest = cache / name
            if not dest.exists():
                if token is None:
                    with urllib.request.urlopen(AW3D30_TOKEN, timeout=60) as r:
                        token = json.load(r)["token"]
                if not _download(f"{AW3D30_URL}{name}?{token}", dest):
                    continue
            files.append(dest)
    if not files:
        raise DataError(f"no AW3D30 tile over {south}..{north}, {west}..{east}")
    srcs = [rasterio.open(f) for f in files]
    try:
        step = min(abs(s.transform.a) for s in srcs)
        mosaic, transform = merge(srcs, bounds=(west - 0.01, south - 0.01, east + 0.01, north + 0.01),
                                  res=(step, step), nodata=-9999, resampling=rasterio.enums.Resampling.bilinear)
    finally:
        for s in srcs:
            s.close()
    h = mosaic[0].astype(np.float32)
    h[h <= -9000] = np.nan
    return Dem(h, transform.f + transform.e / 2, transform.c + transform.a / 2, -transform.e, transform.a,
               "EGM96", "JAXA AW3D30")


GEM15_URL = "https://storage.googleapis.com/climate-and-sustainability/gem-15/"
GEM15_STEP = 0.5 / 3600                  # 0.5 arcsec grid of the lat/lon copy (~15 m)
GEM15_PAD = 0.02                         # margin of fine heights around the area of interest (deg, ~2 km)


def _gem15_group(lat: int, lon: int) -> str:
    """STAC group catalog of a 1-degree cell: 10 deg of latitude x 100 deg of longitude, ``p``/``m`` for the sign
    (``p20_p100`` holds w105s21: lon 105..106 E, lat 21..22 N)."""
    la, lo = int(np.floor(lat / 10.0)) * 10, int(np.floor(lon / 100.0)) * 100
    return f"{'p' if la >= 0 else 'm'}{abs(la)}_{'p' if lo >= 0 else 'm'}{abs(lo)}"


def _gem15_items(group: str, cache: Path) -> list[dict]:
    """The items of a group catalog ({id, bbox, dsm, dtm}), read once and kept in ``cache``."""
    import json
    import urllib.request
    index = cache / f"index_{group}.json"
    if index.exists():
        return json.loads(index.read_text(encoding="utf-8"))
    base = f"{GEM15_URL}stac/gem-15/{group}/"
    with urllib.request.urlopen(base + "catalog.json", timeout=60) as r:
        cat = json.load(r)
    items = []
    for link in cat.get("links", []):
        if link.get("rel") != "item":
            continue
        href = link["href"] if link["href"].startswith("http") else base + link["href"].lstrip("./")
        with urllib.request.urlopen(href, timeout=60) as r:
            it = json.load(r)
        items.append({"id": it["id"], "bbox": it["bbox"], "dsm": it["assets"]["dsm"]["href"],
                      "dtm": it["assets"]["dtm"]["href"]})
    cache.mkdir(parents=True, exist_ok=True)
    index.write_text(json.dumps(items), encoding="utf-8")
    return items


def _gem15_window(url: str, south: float, north: float, west: float, east: float) -> np.ndarray:
    """One layer of a GEM-15 COG (UTM, 15 m) over the box, reprojected onto the 0.5" lat/lon grid of the box
    (row 0 = north, NaN voids), read through range requests."""
    import rasterio
    from rasterio.warp import Resampling, reproject, transform_bounds
    from rasterio.windows import from_bounds
    H, W = int(round((north - south) / GEM15_STEP)), int(round((east - west) / GEM15_STEP))
    out = np.full((H, W), np.nan, np.float32)
    env = rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif")
    with env, rasterio.open(f"/vsicurl/{url}") as src:
        x0, y0, x1, y1 = transform_bounds("EPSG:4326", src.crs, west, south, east, north)
        win = from_bounds(x0, y0, x1, y1, src.transform).round_offsets().round_lengths()
        win = win.intersection(rasterio.windows.Window(0, 0, src.width, src.height))
        if win.width <= 0 or win.height <= 0:
            return out
        data = src.read(1, window=win)
        reproject(data, out, src_transform=src.window_transform(win), src_crs=src.crs,
                  dst_transform=rasterio.Affine(GEM15_STEP, 0, west, 0, -GEM15_STEP, north), dst_crs="EPSG:4326",
                  src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.bilinear)
    return out


def load_gem15(south: float, north: float, west: float, east: float, cache: Path, layer: str = "dsm",
               focus: tuple[float, float, float, float] | None = None, fill: str = "copernicus-30") -> Dem:
    """Google GEM-15 (15 m, EGM96; ``layer`` ``dsm`` or ``dtm``) over ``focus`` (south, north, west, east; default
    the box) plus a margin, as a 0.5" lat/lon grid read from the public COGs (one window per 1-degree cell, kept in
    ``cache`` as a GeoTIFF of the box), inside ``fill`` (Copernicus GLO-30 or SRTM 1") over the whole box: GEM-15
    masks water (plus a 9 m buffer), snow and low-texture ground as voids, which the fill heights replace; outside
    its coverage (China, Russia, Mongolia, Greenland) the fill DEM alone. EGM96 and EGM2008 differ by well under a
    metre, so the composite keeps one datum."""
    import rasterio
    if layer not in ("dsm", "dtm"):
        raise DataError(f"GEM-15 layer {layer!r}: dsm | dtm")
    cache = Path(cache)
    fs, fn, fw, fe = focus or (south, north, west, east)
    s, n, w, e = fs - GEM15_PAD, fn + GEM15_PAD, fw - GEM15_PAD, fe + GEM15_PAD
    tif = cache / "gem-15" / f"gem15_{layer}_{s:.4f}_{n:.4f}_{w:.4f}_{e:.4f}.tif"
    if not tif.exists():
        H, W = int(round((n - s) / GEM15_STEP)), int(round((e - w) / GEM15_STEP))
        h = np.full((H, W), np.nan, np.float32)
        for la in range(int(np.floor(s)), int(np.floor(n)) + 1):
            for lo in range(int(np.floor(w)), int(np.floor(e)) + 1):
                items = _gem15_items(_gem15_group(la, lo), cache / "gem-15")
                cell = next((it for it in items if it["bbox"][0] <= lo + 0.5 <= it["bbox"][2]
                             and it["bbox"][1] <= la + 0.5 <= it["bbox"][3]), None)
                if cell is None:
                    log.info("GEM-15: no cell over lat %d lon %d (excluded country or ocean)", la, lo)
                    continue
                cs, cn, cw, ce = max(s, la), min(n, la + 1), max(w, lo), min(e, lo + 1)
                if cn <= cs or ce <= cw:
                    continue
                part = _gem15_window(cell[layer], cs, cn, cw, ce)
                r0 = int(round((n - cn) / GEM15_STEP))
                c0 = int(round((cw - w) / GEM15_STEP))
                hh, ww = min(part.shape[0], H - r0), min(part.shape[1], W - c0)
                h[r0:r0 + hh, c0:c0 + ww] = part[:hh, :ww]
                log.info("GEM-15 %s cell %s: %.1f %% void over the box part", layer, cell["id"],
                         np.isnan(part).mean() * 100)
        tif.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(tif, "w", driver="GTiff", height=H, width=W, count=1, dtype="float32", crs="EPSG:4326",
                           transform=rasterio.Affine(GEM15_STEP, 0, w, 0, -GEM15_STEP, n), nodata=np.nan,
                           compress="deflate") as dst:
            dst.write(h, 1)
            dst.update_tags(source=f"Google GEM-15 {layer} (EGM96)")
    fine = load_geotiff(tif, "EGM96")
    base = _fill_dem(fill, south, north, west, east, cache)
    return CompositeDem(base.height, base.lat0, base.lon0, base.dlat, base.dlon, "EGM96",
                        f"Google GEM-15 {layer.upper()} inside {base.source.split(' (')[0]}", fine=fine)


FILL_SOURCES = ("copernicus-30", "srtm-1")


def _fill_dem(fill: str, south: float, north: float, west: float, east: float, cache: Path) -> Dem:
    """The DEM a fine one (GEM-15, lidar) sits in and takes its voids from: Copernicus GLO-30 or SRTM 1"."""
    if fill == "srtm-1":
        return load_srtm1(south, north, west, east)
    if fill == "copernicus-30":
        return load_copernicus30(south, north, west, east, Path(cache) / "copernicus-30")
    raise DataError(f"[stack] dem_fill = {fill!r}: one of {', '.join(FILL_SOURCES)}")


@dataclass
class CompositeDem(Dem):
    """A fine DEM over the area of interest inside a coarser one: the fine heights where it has them, the coarse
    ones around (lidar DSM inside Copernicus GLO-30)."""

    fine: Dem | None = None

    def orthometric(self, lat, lon, order: int = 1) -> np.ndarray:
        coarse = super().orthometric(lat, lon, order)
        if self.fine is None:
            return coarse
        h = self.fine.orthometric(lat, lon, order)
        return np.where(np.isfinite(h), h, coarse)


LIDAR_MARGIN_DEG = 0.005             # ~500 m of lidar DSM around the area of interest


def load_lidar(south: float, north: float, west: float, east: float, cache: Path,
               focus: tuple[float, float, float, float] | None = None, fill: str = "copernicus-30") -> Dem:
    """USGS 3DEP lidar top surface (``geometry.lidar``) over ``focus`` (south, north, west, east; default the box)
    plus a margin, inside ``fill`` (Copernicus GLO-30 or SRTM 1") over the box."""
    from geoeyes.geometry.lidar import lidar_dsm
    s, n, w, e = focus or (south, north, west, east)
    m = LIDAR_MARGIN_DEG
    tif = lidar_dsm((w - m, s - m, e + m, n + m), Path(cache) / "lidar-3dep")
    fine = load_geotiff(tif, "EGM96")
    base = _fill_dem(fill, south, north, west, east, cache)
    import rasterio
    with rasterio.open(tif) as ds:
        label = ds.tags().get("source", "USGS 3DEP lidar")
    return CompositeDem(base.height, base.lat0, base.lon0, base.dlat, base.dlon, base.datum,
                        f"{label} inside {base.source.split(' (')[0]}", fine=fine)


def load_dem(source: str | Path | None, south: float, north: float, west: float, east: float,
             datum: str | None = None, cache: Path | None = None,
             focus: tuple[float, float, float, float] | None = None, fill: str = "copernicus-30") -> Dem:
    """``source``: None/'' or ``srtm-1`` -> SNAP's SRTM 1" cache (missing tiles downloaded); ``copernicus-30`` ->
    Copernicus GLO-30 (downloaded into ``cache``, default ``<workspace>/cache/dem``); ``lidar-3dep`` -> a USGS 3DEP
    lidar DSM over ``focus`` (south, north, west, east: the AOI) inside ``fill``; ``gem-15-dsm`` / ``gem-15-dtm`` ->
    Google GEM-15 (15 m) over ``focus`` inside ``fill``; a folder -> SRTM tiles there; a file -> GeoTIFF. ``fill``
    (``[stack] dem_fill``): the DEM around the fine one and in its voids, "copernicus-30" or "srtm-1"."""
    if not source or source == "srtm-1":
        return load_srtm1(south, north, west, east)
    if source in ("copernicus-30", "lidar-3dep", "gem-15-dsm", "gem-15-dtm"):
        if cache is None:
            from geoeyes.config.settings import load_settings
            cache = load_settings().workspace_layout().cache_dir("dem")
        if source == "lidar-3dep":
            return load_lidar(south, north, west, east, Path(cache), focus, fill=fill)
        if source.startswith("gem-15-"):
            return load_gem15(south, north, west, east, Path(cache), source[7:], focus, fill=fill)
        return load_copernicus30(south, north, west, east, Path(cache) / "copernicus-30")
    p = Path(source)
    if p.is_dir():
        return load_srtm1(south, north, west, east, p)
    if re.search(r"\.hgt(\.zip)?$", p.name, re.I):
        return load_srtm1(south, north, west, east, p.parent)
    return load_geotiff(p, datum or "EGM2008", (south, north, west, east))
