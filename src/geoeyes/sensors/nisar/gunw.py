"""NISAR GUNW (L2 geocoded unwrapped interferogram): the ``ionospherePhaseScreen`` of the consecutive pairs of a
track, read remotely on a window and cached, to correct a GSLC stack.

The screen is NISAR's split-spectrum estimate over the whole frame from the RFI-mitigated RSLCs (80 m posting,
radians at frequency A, sign of the GUNW interferogram reference·conj(secondary), the convention of the GSLC stack:
docs/en/research/nisar-ql6.md). On QL6 2026 the screens of the AOI-window estimate (``stack.native.iono``) were up
to 10x noisier than the GUNW ones on the dawn passes (asc 54 2026-07-23 / 08-16: 1.80 rad against 0.15).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)
UNW = "science/LSAR/GUNW/grids/frequencyA/unwrappedInterferogram/"


@dataclass(frozen=True)
class GunwRef:
    reference: date
    secondary: date
    granule: str
    url: str


def _dates(name: str) -> tuple[date, date]:
    ds = re.findall(r"_(\d{8})T", name)                 # reference start, end, secondary start, end
    if len(ds) < 3:
        raise ValueError(f"{name}: no reference / secondary dates in the granule name")
    return tuple(date(int(x[:4]), int(x[4:6]), int(x[6:])) for x in (ds[0], ds[2]))


def search(bbox_lonlat, *, track: int, frame: int | None = None) -> list[GunwRef]:
    """GUNW granules of the track over the AOI (one per pair: the latest release)."""
    import asf_search as asf
    w, s, e, n = bbox_lonlat
    from geoeyes.sensors.nisar.remote import retry
    res = retry(asf.geo_search, dataset=asf.DATASET.NISAR, processingLevel=["GUNW"], relativeOrbit=int(track),
                intersectsWith=f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))", maxResults=1000)
    best: dict[tuple[date, date], tuple[str, GunwRef]] = {}
    for r in res:
        p = r.properties
        if frame is not None and p.get("frameNumber") != frame:
            continue
        d0, d1 = _dates(p["sceneName"])
        ref = GunwRef(d0, d1, p["sceneName"], p["url"])
        key = str(p.get("crid", ""))
        if (d0, d1) not in best or key > best[(d0, d1)][0]:
            best[(d0, d1)] = (key, ref)
    return sorted((v[1] for v in best.values()), key=lambda g: (g.reference, g.secondary))


def iono_screen(g: GunwRef, xs: np.ndarray, ys: np.ndarray, cache: Path, pol: str = "HH", sess=None) -> np.ndarray:
    """The pair's ionospheric phase (rad at frequency A) at the map pixels ``ys`` x ``xs`` (bilinear from the 80 m
    grid), cached as .npy under ``cache`` (granule + window)."""
    from scipy.interpolate import RegularGridInterpolator
    key = f"{g.granule}_{xs[0]:.0f}_{ys[0]:.0f}_{xs.size}x{ys.size}.npy"
    path = Path(cache) / key
    if path.exists():
        return np.load(path)
    from geoeyes.sensors.nisar.gslc import open_h5
    with open_h5(g.url, sess) as h:
        u = f"{UNW}{pol}/"
        gx, gy = h[u + "xCoordinates"][:], h[u + "yCoordinates"][:]
        c = np.flatnonzero((gx >= xs.min() - 200) & (gx <= xs.max() + 200))
        r = np.flatnonzero((gy >= ys.min() - 200) & (gy <= ys.max() + 200))
        blk = np.asarray(h[u + "ionospherePhaseScreen"][r[0]:r[-1] + 1, c[0]:c[-1] + 1], np.float64)
    blk[~np.isfinite(blk) | (blk == 0)] = np.nan
    if np.isnan(blk).any():                              # fill holes (water, no data) from the nearest value
        from scipy.ndimage import distance_transform_edt
        idx = distance_transform_edt(np.isnan(blk), return_distances=False, return_indices=True)
        blk = blk[tuple(idx)]
    gyc, gxc = gy[r[0]:r[-1] + 1], gx[c[0]:c[-1] + 1]
    order_y = np.argsort(gyc)
    f = RegularGridInterpolator((gyc[order_y], gxc), blk[order_y], bounds_error=False, fill_value=None)
    Y, X = np.meshgrid(ys, xs, indexing="ij")
    out = f((Y, X)).astype(np.float32)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, out)
    return out


def reachable(dates: list[date], reference: date, pairs: list[GunwRef]) -> set[date]:
    """The stack dates joined to the reference by consecutive GUNW pairs (a date without one: NISAR has not
    processed the pair yet, typically the latest acquisition of a track)."""
    nodes = sorted({d for g in pairs for d in (g.reference, g.secondary)} | set(dates))
    step = {(g.reference, g.secondary) for g in pairs}
    seg, sid = {}, 0
    for k, d in enumerate(nodes):
        if k and (nodes[k - 1], d) not in step:
            sid += 1
        seg[d] = sid
    return {d for d in dates if seg[d] == seg[reference]}


def chain(dates: list[date], reference: date, pairs: list[GunwRef], screen,
          fallback=None) -> tuple[dict[date, np.ndarray], dict]:
    """The ionosphere of every stack date against the reference, summed along the consecutive GUNW pairs of the track
    (they may pass through dates the stack left out). ``screen(g)`` reads one pair. A missing pair between two
    acquisitions is asked to ``fallback(d0, d1)`` (another estimate, or None); without one the chain breaks there and
    the dates without a path of pairs to the reference get None."""
    nodes = sorted({d for g in pairs for d in (g.reference, g.secondary)} | set(dates))
    step = {(g.reference, g.secondary): g for g in pairs}
    cum: dict[date, np.ndarray | float] = {nodes[0]: 0.0}
    seg: dict[date, int] = {nodes[0]: 0}
    info: dict[str, str] = {}
    for prev, d in pairwise(nodes):                       # the acquisitions in time order
        alt = None
        if (prev, d) not in step and fallback is not None:
            alt = fallback(prev, d)
        if (prev, d) in step:
            cum[d], seg[d] = cum[prev] + screen(step[(prev, d)]), seg[prev]
            info[f"{prev}/{d}"] = step[(prev, d)].granule
        elif alt is not None:
            cum[d], seg[d] = cum[prev] + alt, seg[prev]
            info[f"{prev}/{d}"] = "no GUNW pair: fallback estimate"
        else:                                             # no pair: the chain breaks, a new segment starts
            cum[d], seg[d] = 0.0, seg[prev] + 1
            info[f"{prev}/{d}"] = "no GUNW pair: chain broken"
    out: dict[date, np.ndarray | None] = {}
    for d in dates:
        if seg[d] != seg[reference]:
            out[d] = None
        else:
            v = cum[d] - cum[reference]
            out[d] = np.asarray(v, np.float32) if np.ndim(v) else None if d != reference else np.float32(0.0)
    return out, info
