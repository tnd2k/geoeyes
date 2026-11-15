"""NISAR GSLC (L2 geocoded single-look complex, product specification 1.6).

The image is on a fixed map grid of the frame (UTM, ``frequencyA`` 10 m x 5 m, ``frequencyB`` 40 m x 5 m in the
20+5 MHz mode), with the ellipsoid and the DEM topography already removed from the phase
(``topographicFlatteningApplied``): two GSLCs of a frame interfere directly, without coregistration.

``subset`` writes a small HDF5 with the same internal paths (identification, orbit, the grids of the window), so
that ``read_metadata`` / ``read_window`` read a full product, a remote one (URL) and a subset alike.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import h5py
import numpy as np

from geoeyes.core.errors import DataError, SensorError
from geoeyes.geometry.orbit import StateVectors

log = logging.getLogger(__name__)

C = 299_792_458.0
ROOT = "science/LSAR/"
IDENT = ROOT + "identification/"
GSLC = ROOT + "GSLC/"
ORBIT = GSLC + "metadata/orbit/"
PARAMS = GSLC + "metadata/processingInformation/parameters/"
SUBSET_ATTR = "geoeyes_subset"


def grid_path(freq: str = "A") -> str:
    return f"{GSLC}grids/frequency{freq}/"


def _s(v) -> str:
    if isinstance(v, np.ndarray) and v.shape == ():
        v = v[()]
    return v.decode() if isinstance(v, bytes | np.bytes_) else str(v)


def _time(text: str) -> datetime:
    text = _s(text).strip().replace("Z", "")
    head, _, frac = text.partition(".")
    t = datetime.strptime(head, "%Y-%m-%dT%H:%M:%S")
    return t + timedelta(microseconds=int((frac + "000000")[:6])) if frac else t


@dataclass(frozen=True)
class GslcMeta:
    granule: str
    sensing_start: datetime
    sensing_end: datetime
    wavelength: float
    orbit: StateVectors
    look_side: str                      # "left" for NISAR
    pass_direction: str                 # "ascending" | "descending"
    track: int
    frame: int
    epsg: int
    x: np.ndarray                       # map coordinates of the columns / rows (pixel centres), frequency A
    y: np.ndarray
    polarizations: tuple[str, ...]
    frequencies: tuple[str, ...]
    range_bandwidth_hz: float
    flattened: bool

    @property
    def date(self) -> date:
        return self.sensing_start.date()

    @property
    def sensing_mid(self) -> datetime:
        return self.sensing_start + (self.sensing_end - self.sensing_start) / 2

    @property
    def dx(self) -> float:
        return float(self.x[1] - self.x[0])

    @property
    def dy(self) -> float:
        return float(self.y[1] - self.y[0])


def open_h5(src: str | Path, sess=None) -> h5py.File:
    """A local GSLC (full or subset) or a remote one (``https://`` URL, partial reads)."""
    if str(src).startswith("http"):
        from geoeyes.sensors.nisar.remote import RangeFile, session
        return h5py.File(RangeFile(str(src), sess or session()), "r")
    return h5py.File(src, "r")


def _meta(h: h5py.File) -> GslcMeta:
    if _s(h[IDENT + "productType"][()]) != "GSLC":
        raise SensorError(f"{h.filename}: not a NISAR GSLC ({_s(h[IDENT + 'productType'][()])})")
    t = h[ORBIT + "time"]
    epoch = _time(_s(t.attrs["units"]).replace("seconds since", "").strip())
    times = [epoch + timedelta(seconds=float(s)) for s in t[:]]
    orbit = StateVectors.from_lists(times, h[ORBIT + "position"][:], h[ORBIT + "velocity"][:])
    g = grid_path("A")
    flat = PARAMS + "topographicFlatteningApplied"
    return GslcMeta(
        granule=_s(h[IDENT + "granuleId"][()]),
        sensing_start=_time(h[IDENT + "zeroDopplerStartTime"][()]),
        sensing_end=_time(h[IDENT + "zeroDopplerEndTime"][()]),
        wavelength=C / float(h[g + "centerFrequency"][()]), orbit=orbit,
        look_side=_s(h[IDENT + "lookDirection"][()]).lower(),
        pass_direction=_s(h[IDENT + "orbitPassDirection"][()]).lower(),
        track=int(h[IDENT + "trackNumber"][()]), frame=int(h[IDENT + "frameNumber"][()]),
        epsg=int(h[g + "projection"][()]), x=h[g + "xCoordinates"][:], y=h[g + "yCoordinates"][:],
        polarizations=tuple(_s(p) for p in h[g + "listOfPolarizations"][:]),
        frequencies=tuple(_s(f) for f in h[IDENT + "listOfFrequencies"][:]),
        range_bandwidth_hz=float(h[g + "rangeBandwidth"][()]),
        flattened=_s(h[flat][()]) == "True" if flat in h else True)


def read_metadata(src: str | Path, sess=None) -> GslcMeta:
    with open_h5(src, sess) as h:
        return _meta(h)


def window_of(meta: GslcMeta, bbox_lonlat: tuple[float, float, float, float], margin_m: float = 0.0) -> tuple:
    """(row0, row1, col0, col1) of the frequency-A grid covering ``bbox_lonlat`` (w, s, e, n) plus ``margin_m``."""
    from pyproj import Transformer
    w, s, e, n = bbox_lonlat
    tr = Transformer.from_crs(4326, meta.epsg, always_xy=True)
    lon = np.r_[np.linspace(w, e, 9), np.full(9, e), np.linspace(e, w, 9), np.full(9, w)]
    lat = np.r_[np.full(9, s), np.linspace(s, n, 9), np.full(9, n), np.linspace(n, s, 9)]
    xs, ys = tr.transform(lon, lat)
    x0, x1, y0, y1 = min(xs) - margin_m, max(xs) + margin_m, min(ys) - margin_m, max(ys) + margin_m
    cols = np.flatnonzero((meta.x >= x0) & (meta.x <= x1))
    rows = np.flatnonzero((meta.y >= y0) & (meta.y <= y1))
    if not len(cols) or not len(rows):
        raise DataError(f"{meta.granule}: the AOI is outside the product")
    return int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1


def read_window(src: str | Path, window: tuple[int, int, int, int] | None = None, pol: str = "HH",
                freq: str = "A", sess=None) -> np.ndarray:
    """complex64 window (row0, row1, col0, col1) of the grid of ``freq``; NaN (no data) as 0."""
    with open_h5(src, sess) as h:
        d = h[grid_path(freq) + pol]
        r0, r1, c0, c1 = window if window is not None else (0, d.shape[0], 0, d.shape[1])
        a = d[r0:r1, c0:c1]
    a = np.asarray(a, np.complex64)
    a[~np.isfinite(a)] = 0
    return a


def band_frequency(src: str | Path, freq: str, sess=None) -> float | None:
    """Centre frequency (Hz) of ``freq`` in the product, None when the product (or subset) does not have it."""
    with open_h5(src, sess) as h:
        g = grid_path(freq)
        return float(h[g + "centerFrequency"][()]) if g + "centerFrequency" in h else None


def read_on_grid(src: str | Path, xs: np.ndarray, ys: np.ndarray, pol: str = "HH", freq: str = "B",
                 sess=None) -> np.ndarray:
    """The ``freq`` image at the pixels (``ys`` rows x ``xs`` columns, map coordinates of another grid, e.g. the
    frequency-A window), by nearest pixel: the 5 MHz side band (40 m east) repeated on the 10 m main-band grid.
    Outside the band's grid: 0."""
    with open_h5(src, sess) as h:
        g = grid_path(freq)
        bx, by = h[g + "xCoordinates"][:], h[g + "yCoordinates"][:]
        c = np.rint((np.asarray(xs) - bx[0]) / (bx[1] - bx[0])).astype(int)
        r = np.rint((np.asarray(ys) - by[0]) / (by[1] - by[0])).astype(int)
        okc, okr = (c >= 0) & (c < bx.size), (r >= 0) & (r < by.size)
        out = np.zeros((len(ys), len(xs)), np.complex64)
        if not okc.any() or not okr.any():
            return out
        c0, c1, r0, r1 = c[okc].min(), c[okc].max() + 1, r[okr].min(), r[okr].max() + 1
        blk = np.asarray(h[g + pol][r0:r1, c0:c1], np.complex64)
    blk[~np.isfinite(blk)] = 0
    out[np.ix_(okr, okc)] = blk[np.ix_(r[okr] - r0, c[okc] - c0)]
    return out


def subset(src: str | Path, out: str | Path, bbox_lonlat, *, margin_m: float = 300.0, pols: tuple[str, ...] = ("HH",),
           freqs: tuple[str, ...] = ("A", "B"), sess=None) -> dict:
    """Write the AOI window of a GSLC (``src``: path or URL) to ``out`` (HDF5, same internal paths): identification,
    orbit, the processing flags, and per frequency the polarizations asked for with their coordinates. Returns
    {"granule", "shape", "bytes_read"}."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    with open_h5(src, sess) as h:
        meta = _meta(h)
        win = window_of(meta, bbox_lonlat, margin_m)
        x0m, x1m = float(meta.x[win[2]]), float(meta.x[win[3] - 1])
        y_lo, y_hi = sorted((float(meta.y[win[0]]), float(meta.y[win[1] - 1])))
        with h5py.File(tmp, "w") as o:
            o.attrs[SUBSET_ATTR] = 1
            o.attrs["source"] = str(src)
            o.attrs["bbox_lonlat"] = np.asarray(bbox_lonlat, np.float64)
            o.attrs["margin_m"] = margin_m
            for grp in (IDENT, ORBIT):
                h.copy(h[grp.rstrip("/")], o, name=grp.rstrip("/"))
            for name in ("topographicFlatteningApplied", "ellipsoidalFlatteningApplied"):
                if PARAMS + name in h:
                    o.create_dataset(PARAMS + name, data=h[PARAMS + name][()])
            for f in freqs:
                g = grid_path(f)
                if g.rstrip("/") not in h:
                    continue
                xc, yc = h[g + "xCoordinates"][:], h[g + "yCoordinates"][:]
                cols = np.flatnonzero((xc >= x0m - 1e-6) & (xc <= x1m + 1e-6))
                rows = np.flatnonzero((yc >= y_lo - 1e-6) & (yc <= y_hi + 1e-6))
                sl = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))
                o.create_dataset(g + "xCoordinates", data=xc[sl[1]])
                o.create_dataset(g + "yCoordinates", data=yc[sl[0]])
                for k in ("centerFrequency", "projection", "rangeBandwidth", "slantRangeSpacing",
                          "xCoordinateSpacing", "yCoordinateSpacing"):
                    if g + k in h:
                        o.create_dataset(g + k, data=h[g + k][()])
                have = [p for p in pols if g + p in h]
                o.create_dataset(g + "listOfPolarizations", data=np.array([p.encode() for p in have]))
                for p in have:
                    o.create_dataset(g + p, data=h[g + p][sl], chunks=True, compression="gzip", compression_opts=4)
    tmp.replace(out)
    return {"granule": meta.granule, "window": win, "bytes": out.stat().st_size}


# ---------------------------------------------------------------------------------------------------- catalogue
@dataclass(frozen=True)
class GslcRef:
    date: date
    granule: str
    url: str
    track: int
    frame: int
    direction: str
    polarizations: tuple[str, ...]
    full: bool
    crid: str


def search(bbox_lonlat, *, track: int | None = None, frame: int | None = None, direction: str | None = None,
           start: date | None = None, end: date | None = None) -> list[GslcRef]:
    """GSLC granules on ASF over the AOI; one per date (a full frame preferred, then the latest release)."""
    import asf_search as asf
    w, s, e, n = bbox_lonlat
    kw = {"dataset": asf.DATASET.NISAR, "processingLevel": ["GSLC"],
          "intersectsWith": f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))", "maxResults": 5000}
    if track is not None:
        kw["relativeOrbit"] = int(track)
    if direction:
        kw["flightDirection"] = direction.upper()
    if start:
        kw["start"] = datetime.combine(start, datetime.min.time())
    if end:
        kw["end"] = datetime.combine(end, datetime.max.time())
    best: dict[date, GslcRef] = {}
    from geoeyes.sensors.nisar.remote import retry
    for r in retry(asf.geo_search, **kw):
        p = r.properties
        if frame is not None and p.get("frameNumber") != frame:
            continue
        ref = GslcRef(date=date.fromisoformat(p["startTime"][:10]), granule=p["sceneName"], url=p["url"],
                      track=int(p.get("pathNumber") or 0), frame=int(p.get("frameNumber") or 0),
                      direction=str(p.get("flightDirection", "")).lower(),
                      polarizations=tuple(p.get("mainBandPolarization") or ()),
                      full=p.get("frameCoverage") == "Full", crid=str(p.get("crid", "")))
        cur = best.get(ref.date)
        if cur is None or (ref.full, ref.crid) > (cur.full, cur.crid):
            best[ref.date] = ref
    return [best[d] for d in sorted(best)]
