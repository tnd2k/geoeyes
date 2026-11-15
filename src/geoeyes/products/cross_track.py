"""Cross-track check of fast points (docs/en/research/nisar-ql6.md, N4 C1).

A point of one track is a candidate when its velocity departs from its neighbourhood by at least
max(``dv_min`` mm/yr, ``k_sigma`` × its own velocity σ). It is confirmed when another track, within ``radius_m``,
departs from its own neighbourhood there by more than that track does at ``false_confirm`` of random places
(at least ``dv_confirm`` mm/yr): any sign (ascending and descending tracks see east-west motion with opposite signs, and a slide may project
weakly on one track, rarely on all). Column ``extra_cross_track``: 0 confirmed or not a candidate, 1 candidate not
confirmed by any other track, NaN candidate with no other track there. The points stay in the product.

On QL6 NISAR (3 tracks, 4 months) the fast clusters of one track (|v − median| ≥ 150 mm/yr, 50-70 m: the size of a
phase-linking window) showed only the usual noise on the two other tracks, with the same sign on 41-63 % of them.
"""
from __future__ import annotations

import json
import logging
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)
COLUMN = "extra_cross_track"


@dataclass(frozen=True)
class CrossTrackParams:
    dv_min: float = 100.0            # mm/yr, smallest departure from the neighbourhood that is judged
    k_sigma: float = 4.0             # ... and at least this many σ of the point's own velocity
    neighbourhood_m: float = 300.0   # the background of a point (median and noise)
    radius_m: float = 50.0           # the other track's points at the same place
    false_confirm: float = 0.05      # confirmation: departure the other track reaches at only 5 % of random places
    dv_confirm: float = 30.0         # ... and ≥ this (mm/yr)
    min_points: int = 3              # other-track points needed at the place
    # tracks whose lines of sight are within this angle see a motion alike: their confirmation must have the same
    # sign and at least ``same_los_ratio`` of the departure (QL6 asc 54 / asc 155: the geometry-free rule accepted
    # departures of 0.2-0.3 of the point's, with the same sign on only 62-68 %)
    same_los_deg: float = 20.0
    same_los_ratio: float = 0.5


def _xy(lon, lat, lat0):
    return np.c_[np.asarray(lon) * 111_320.0 * math.cos(math.radians(lat0)), np.asarray(lat) * 110_540.0]


def _background(tree, xy_all, v_all, xy, radius, cap=200):
    """Median and robust spread of ``v_all`` within ``radius`` of every ``xy`` (at most ``cap`` points)."""
    d, i = tree.query(xy, k=cap, distance_upper_bound=radius)
    ok = np.isfinite(d)
    V = np.where(ok, v_all[np.where(ok, i, 0)], np.nan)
    med = np.nanmedian(V, 1)
    mad = 1.4826 * np.nanmedian(np.abs(V - med[:, None]), 1)
    return med, mad, ok.sum(1)


_THR: dict = {}


def confirm_threshold(name: str, prepared, p: CrossTrackParams, n: int = 4000, seed: int = 0) -> float:
    """Departure (mm/yr) of the ``radius_m`` mean from its neighbourhood that this track exceeds at only
    ``false_confirm`` of random places of its own: its clustered noise (phase-linking windows) confirms by chance
    otherwise (QL6 NISAR: 30-40 % of the candidates with a 3σ-of-the-mean rule)."""
    xy, v, tree = prepared
    key = (name, v.size, float(np.nansum(v[:100])), p)
    if key in _THR:
        return _THR[key]
    rng = np.random.default_rng(seed)
    s = rng.choice(v.size, size=min(n, v.size), replace=False)
    med, _, _ = _background(tree, xy, v, xy[s], p.neighbourhood_m)
    dev = []
    for k, idx in enumerate(tree.query_ball_point(xy[s], p.radius_m)):
        if len(idx) >= p.min_points and np.isfinite(med[k]):
            dev.append(abs(np.median(v[idx]) - med[k]))
    q = float(np.quantile(dev, 1.0 - p.false_confirm)) if dev else np.inf
    _THR[key] = max(p.dv_confirm, q)
    return _THR[key]


def flag(fields: dict[str, dict], p: CrossTrackParams = CrossTrackParams()) -> dict[str, dict]:
    """``fields``: track → {"lon", "lat", "v", "v_std", optional "los" (3,) mean east / north / up unit vector}
    arrays. Returns track → {"flag": (n,) float, "summary"}."""
    from scipy.spatial import cKDTree
    lat0 = float(np.mean([np.nanmean(f["lat"]) for f in fields.values()]))
    prep = {}
    for tr, f in fields.items():
        xy = _xy(f["lon"], f["lat"], lat0)
        prep[tr] = (xy, np.asarray(f["v"], float), cKDTree(xy))
    out = {}
    for tr, f in fields.items():
        xy, v, tree = prep[tr]
        med, _, _ = _background(tree, xy, v, xy, p.neighbourhood_m)
        dev = v - med
        sd = np.nan_to_num(np.asarray(f.get("v_std", np.zeros_like(v)), float))
        cand = np.abs(dev) >= np.maximum(p.dv_min, p.k_sigma * sd)
        res = np.zeros(v.size)
        ci = np.flatnonzero(cand)
        confirmed = np.zeros(ci.size, bool)
        covered = np.zeros(ci.size, bool)
        thrs = {}
        for other, (xo, vo, to) in prep.items():
            if other == tr or not ci.size:
                continue
            thr = thrs[other] = confirm_threshold(other, prep[other], p)
            alike = False
            la, lb = fields[tr].get("los"), fields[other].get("los")
            if la is not None and lb is not None:
                cosang = float(np.clip(np.dot(la, lb) / (np.linalg.norm(la) * np.linalg.norm(lb)), -1, 1))
                alike = math.degrees(math.acos(cosang)) <= p.same_los_deg
            bmed, _, _ = _background(to, xo, vo, xy[ci], p.neighbourhood_m)
            near = to.query_ball_point(xy[ci], p.radius_m)
            for k, idx in enumerate(near):
                if len(idx) < p.min_points or not np.isfinite(bmed[k]):
                    continue
                covered[k] = True
                d_o = np.median(vo[idx]) - bmed[k]
                if abs(d_o) < thr:
                    continue
                if alike and (np.sign(d_o) != np.sign(dev[ci[k]]) or abs(d_o) < p.same_los_ratio * abs(dev[ci[k]])):
                    continue
                confirmed[k] = True
        res[ci] = np.where(confirmed, 0.0, np.where(covered, 1.0, np.nan))
        fast = np.abs(dev) >= 200
        out[tr] = {"flag": res, "summary": {
            "points": int(v.size), "candidates": int(cand.sum()), "confirmed": int(confirmed.sum()),
            "flagged": int((res == 1).sum()), "no_other_track": int(np.isnan(res).sum()),
            "flagged_share": float(np.mean(res == 1)),
            "fast_200": int(fast.sum()), "fast_200_flagged": int((fast & (res == 1)).sum()),
            "fast_200_flagged_share": float(np.mean(res[fast] == 1)) if fast.any() else None,
            "confirm_threshold_mm_yr": {k: round(x, 1) for k, x in thrs.items()}}}
    return out


def latest_products(project_root: Path, track_ids: list[str]) -> dict[str, Path]:
    """The newest product folder of every track (by its manifest time, else the folder time)."""
    found = {}
    for tr in track_ids:
        cands = [d for d in (Path(project_root) / "products").glob(f"*_{tr}_*_v*") if (d / "points.parquet").exists()]
        if cands:
            found[tr] = max(cands, key=lambda d: (d / "manifest.json").stat().st_mtime
                            if (d / "manifest.json").exists() else d.stat().st_mtime)
    return found


def apply(products: dict[str, Path], p: CrossTrackParams = CrossTrackParams()) -> dict[str, dict]:
    """Flag the products in place (column ``extra_cross_track``, ``cross_track.json``). Needs ≥ 2 tracks."""
    import pyarrow.parquet as pq

    from geoeyes.io.points import read_points, write_points
    if len(products) < 2:
        return {}
    gdfs, fields = {}, {}
    for tr, d in products.items():
        g = read_points(d / "points.parquet")
        gdfs[tr] = g
        fields[tr] = {"lon": g["lon"].to_numpy(), "lat": g["lat"].to_numpy(), "v": g["vel_los_mm_yr"].to_numpy(),
                      "v_std": g["vel_std_mm_yr"].to_numpy() if "vel_std_mm_yr" in g else None}
        if fields[tr]["v_std"] is None:
            fields[tr].pop("v_std")
        if all(c in g for c in ("los_e", "los_n", "los_u")):
            fields[tr]["los"] = np.array([np.nanmean(g[c].to_numpy()) for c in ("los_e", "los_n", "los_u")])
    res = flag(fields, p)
    for tr, d in products.items():
        path = d / "points.parquet"
        meta_raw = (pq.read_schema(path).metadata or {}).get(b"geoeyes")
        meta = json.loads(meta_raw) if meta_raw else None
        g = gdfs[tr]
        g[COLUMN] = res[tr]["flag"].astype(np.float32)
        write_points(path, g, metadata=meta)
        summary = {**res[tr]["summary"], "other_tracks": {o: products[o].name for o in products if o != tr},
                   "params": asdict(p)}
        (d / "cross_track.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
        log.info("cross-track check %s: %d candidates, %d confirmed by another track, %d flagged (%.2f %%); "
                 "|v - median| >= 200: %d, flagged %d", d.name, summary["candidates"], summary["confirmed"],
                 summary["flagged"], 100 * summary["flagged_share"], summary["fast_200"],
                 summary["fast_200_flagged"])
    return res
