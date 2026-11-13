"""Whole-cycle jumps between neighbouring points: the metric of unwrapping patches (docs/en/research/
unwrap-patch-edges.md, P0, metric M1).

Two points a few metres apart see the same ground motion and atmosphere: their unwrapped phase difference is noise,
centred on 0. A patch unwrapped a whole cycle off leaves, along its edge, pairs about 2π·k apart. Per interferogram:

- ``share``: pairs (≤ ``max_dist`` m) with |Δφ − 2πk| < ``tol``·2π for some k ≠ 0;
- ``sigma``: robust scatter of Δφ (1.4826 × MAD of the pairs with |Δφ| < π, so the jumps do not inflate it);
- ``floor``: the share a zero-mean Gaussian of that σ puts in the same windows (the noise floor);
- ``excess``: share − floor (≥ 0 when patches add jumps; noise heavier-tailed than Gaussian adds to it as well);
- ``bump``: density of |Δφ| in a window around 2π over the density in the same-width window around 1.5π. Noise alone
  has a density falling with |Δφ| (bump < 1, whatever its tails); patch edges make a bump at 2π (bump > 1).

P0 (2026-11-13) found the Gaussian floor useless on real data (the noise is heavy-tailed: floor 0.00 % everywhere)
and the bump below 1 even on dates with visible patches (edges are few among all pairs). ``patch_edges`` is the
metric kept (M1): among the **calm** pairs (median |Δφ| over the other dates below ``quiet``; a pair with a noisy
point is far apart on many dates and is left out) the share in the jump band [1.5π, 2.5π] on each date, against a
floor read from the two bands beside it ([π, 1.5π] and [2.5π, 3π]) with a log-linear (exponential) tail across the
band: noise alone fills the band at about the floor, patch edges above it. CSK Hanoi: 98 per 10,000 calm pairs
observed against a floor of 26 (4.3 ×); the time-model correction raised it to 116.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

TWO_PI = 2 * np.pi
M_PER_DEG_LAT = 110_540.0
M_PER_DEG_LON = 111_320.0


@dataclass
class JumpStats:
    n_pairs: int
    share: np.ndarray        # (n_ifg,)
    sigma: np.ndarray
    floor: np.ndarray
    excess: np.ndarray
    bump: np.ndarray
    k_share: dict[int, np.ndarray]   # share per k (±1, ±2)


def neighbour_pairs(lon: np.ndarray, lat: np.ndarray, max_dist: float = 15.0) -> np.ndarray:
    """(m, 2) indices of the point pairs closer than ``max_dist`` metres."""
    from scipy.spatial import cKDTree
    lat0 = float(np.nanmedian(lat))
    xy = np.c_[np.asarray(lon, np.float64) * M_PER_DEG_LON * np.cos(np.radians(lat0)),
               np.asarray(lat, np.float64) * M_PER_DEG_LAT]
    return cKDTree(xy).query_pairs(max_dist, output_type="ndarray")


def _gauss_window(sigma: float, lo: float, hi: float) -> float:
    """P(lo < |x| < hi) for x ~ N(0, σ²)."""
    from scipy.stats import norm
    if not sigma > 0:
        return 0.0
    return float(2 * (norm.cdf(hi / sigma) - norm.cdf(lo / sigma)))


def jump_stats(ph: np.ndarray, pairs: np.ndarray, *, tol: float = 0.25, kmax: int = 2,
               chunk: int = 4_000_000) -> JumpStats:
    """Metric M1 of ``ph`` (n_points, n_ifg) unwrapped phase (rad) over the neighbour ``pairs``."""
    n_ifg = ph.shape[1]
    half = tol * TWO_PI
    ks = [k for k in range(-kmax, kmax + 1) if k]
    share, sigma, floor, bump = (np.zeros(n_ifg) for _ in range(4))
    k_share = {k: np.zeros(n_ifg) for k in ks}
    for j in range(n_ifg):
        hits = {k: 0 for k in ks}
        n = 0
        inner: list[np.ndarray] = []
        near2, near15 = 0, 0
        for a in range(0, len(pairs), chunk):
            p = pairs[a:a + chunk]
            d = ph[p[:, 0], j].astype(np.float64) - ph[p[:, 1], j]
            d = d[np.isfinite(d)]
            n += d.size
            for k in ks:
                hits[k] += int(np.count_nonzero(np.abs(d - TWO_PI * k) < half))
            ad = np.abs(d)
            inner.append(d[ad < np.pi])
            w = 0.25 * np.pi                                   # windows of the bump test: ±π/4
            near2 += int(np.count_nonzero(np.abs(ad - TWO_PI) < w))
            near15 += int(np.count_nonzero(np.abs(ad - 1.5 * np.pi) < w))
        if n == 0:
            share[j] = sigma[j] = floor[j] = bump[j] = np.nan
            continue
        for k in ks:
            k_share[k][j] = hits[k] / n
        share[j] = sum(hits.values()) / n
        c = np.concatenate(inner)
        sigma[j] = 1.4826 * float(np.median(np.abs(c - np.median(c)))) if c.size else np.nan
        floor[j] = sum(_gauss_window(sigma[j], abs(k) * TWO_PI - half, abs(k) * TWO_PI + half) for k in ks) / 2
        bump[j] = near2 / near15 if near15 else np.nan
    return JumpStats(n_pairs=int(len(pairs)), share=share, sigma=sigma, floor=floor, excess=share - floor, bump=bump,
                     k_share=k_share)


@dataclass
class PatchEdges:
    """Metric M1, per interferogram, over the calm pairs."""
    n_pairs: int
    n_calm: int
    observed: np.ndarray     # share of calm pairs in the jump band [1.5π, 2.5π]
    floor: np.ndarray        # the share noise alone would put there (log-linear tail from the bands beside it)
    excess: np.ndarray       # observed − floor: the patch edges
    bands: np.ndarray        # (n_ifg, 3) counts in [π, 1.5π], [1.5π, 2.5π], [2.5π, 3π]

    @property
    def noisy_share(self) -> float:
        return 1 - self.n_calm / self.n_pairs if self.n_pairs else float("nan")


BANDS = np.array([1.0, 1.5, 2.5, 3.0]) * np.pi


def patch_edges(ph: np.ndarray, pairs: np.ndarray, *, quiet: float = np.pi / 2, chunk: int = 1_000_000) -> PatchEdges:
    """Metric M1 of ``ph`` (n_points, n_ifg) unwrapped phase over the neighbour ``pairs``. A pair is *calm* when the
    median |Δφ| over its dates, the largest left out (the jump date, if any), is below ``quiet``; the others hold a
    noisy point and are left out. On each date the calm pairs are counted in the three bands of ``BANDS``; the
    floor of the middle (jump) band is the geometric mean of the densities beside it times its width."""
    n_ifg = ph.shape[1]
    bands = np.zeros((n_ifg, 3))
    n_calm, n = 0, 0
    for a in range(0, len(pairs), chunk):
        p = pairs[a:a + chunk]
        d = ph[p[:, 0]].astype(np.float32) - ph[p[:, 1]].astype(np.float32)      # (m, n_ifg)
        d = d[np.isfinite(d).all(axis=1)]
        n += d.shape[0]
        ad = np.abs(d)
        srt = np.sort(ad, axis=1)
        calm = (np.median(srt[:, :-1], axis=1) if n_ifg >= 3 else srt[:, 0]) < quiet
        ad = ad[calm]
        n_calm += ad.shape[0]
        for j in range(n_ifg):
            bands[j] += np.histogram(ad[:, j], BANDS)[0]
    width = np.diff(BANDS)
    if n_calm == 0:
        nan = np.full(n_ifg, np.nan)
        return PatchEdges(n, 0, nan, nan, nan, bands)
    dens = bands / width / n_calm
    floor = np.sqrt(dens[:, 0] * dens[:, 2]) * width[1]
    observed = bands[:, 1] / n_calm
    return PatchEdges(n, n_calm, observed, floor, observed - floor, bands)
