"""Arc network: pure functions, no I/O.

Phase of a point at date k: φ_i(k) = arg z_i(k) (unit-modulus SLC or phase-linked SLC). Arc phase of an edge (i, j):
a(k) = wrap(φ_j(k) − φ_i(k)). Model of an edge: a(k) ≈ 4π/λ · Δv · t_k − kh_k · Δh + c (the constant absorbs the
scatterers' own phases); the periodogram maximises γ = |mean_k exp(i(a(k) − model(k)))| over a grid of Δv (and Δh
when the height sensitivity is large enough to matter). The unwrapped arc is model + wrap(a − model).

A random arc reaches a high γ by chance with few dates (QL6 / HCMC NISAR: γ99 % = 0.79 with 10 dates, 0.90 with 7),
so the threshold comes from the same periodogram on random phases (false-alarm share ``false_alarm``).

Integration: v (n points) from the kept edges, min Σ w (Δv − (v_j − v_i))², w = γ²/(1 − γ²), with the reference
area's mean set to zero after the solve (a vanishing pull of every point to zero makes the system regular). Edges with
residuals > ``outlier_sigma`` σ are dropped and the solve repeated; the unwrapped arcs of every date are integrated
with the same factorised system.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu
from scipy.spatial import Delaunay, cKDTree


@dataclass(frozen=True)
class Grid:
    """Search grid of the edge periodogram (velocity in mm/yr, height in m; ``dh`` = (0,) without height)."""

    t: np.ndarray                     # (nd,) years from the first date
    wavelength: float
    v: np.ndarray                     # (nv,) mm/yr
    kh: np.ndarray                    # (nd,) rad per metre of height, at the reference date 0
    dh: np.ndarray = field(default_factory=lambda: np.zeros(1))      # (nh,) m

    @property
    def phase_v(self) -> np.ndarray:  # (nv, nd)
        return 4 * np.pi / self.wavelength * (self.v[:, None] / 1000.0) * self.t[None, :]


def delaunay_edges(x: np.ndarray, y: np.ndarray, max_len: float) -> tuple[np.ndarray, np.ndarray]:
    """Unique edges (m, 2), i < j, of the Delaunay triangulation not longer than ``max_len``; and the triangles
    (k, 3) of point indices."""
    tri = Delaunay(np.c_[x, y]).simplices
    e = np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [0, 2]]]), 1)
    e = np.unique(e, axis=0)
    ln = np.hypot(x[e[:, 1]] - x[e[:, 0]], y[e[:, 1]] - y[e[:, 0]])
    return e[ln <= max_len], tri


def periodogram(a: np.ndarray, g: Grid, chunk: int = 20000) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Edge estimates from the wrapped arc phases ``a`` (m, nd): Δv (mm/yr), Δh (m), γ and the unwrapped arcs
    (m, nd), in the phase convention of ``a``."""
    m, nd = a.shape
    pv = g.phase_v
    bv = np.exp(-1j * pv).astype(np.complex64).T                          # (nd, nv)
    dv, dh, gam = np.empty(m), np.empty(m), np.empty(m)
    unw = np.empty((m, nd), np.float32)
    for s in range(0, m, chunk):
        ea = np.exp(1j * a[s:s + chunk]).astype(np.complex64)
        best = np.full(len(ea), -1.0)
        kv = np.zeros(len(ea), int)
        kh_ = np.zeros(len(ea), int)
        cst = np.zeros(len(ea))
        for ih, h in enumerate(g.dh):
            e_h = ea * np.exp(1j * g.kh * h).astype(np.complex64) if h else ea   # remove −kh·h
            G = e_h @ bv / nd
            k = np.abs(G).argmax(1)
            val = G[np.arange(len(k)), k]
            better = np.abs(val) > best
            best[better], kv[better], kh_[better], cst[better] = np.abs(val)[better], k[better], ih, \
                np.angle(val)[better]
        model = pv[kv] - np.outer(g.dh[kh_], g.kh) + cst[:, None]
        dv[s:s + chunk], dh[s:s + chunk], gam[s:s + chunk] = g.v[kv], g.dh[kh_], best
        unw[s:s + chunk] = model + np.angle(np.exp(1j * (a[s:s + chunk] - model)))
    return dv, dh, gam, unw


def noise_threshold(g: Grid, false_alarm: float, n: int = 20000, seed: int = 0) -> float:
    """γ that random arc phases exceed with probability ``false_alarm`` on this grid."""
    a = np.random.default_rng(seed).uniform(-np.pi, np.pi, (n, len(g.t)))
    return float(np.quantile(periodogram(a, g)[2], 1.0 - false_alarm))


def components(n: int, edges: np.ndarray) -> np.ndarray:
    """Connected-component label of every point."""
    m = len(edges)
    adj = sp.csr_matrix((np.ones(m), (edges[:, 0], edges[:, 1])), shape=(n, n))
    return connected_components(adj, directed=False)[1]


def bridge_candidates(x: np.ndarray, y: np.ndarray, lab: np.ndarray, main: int, max_len: float, per_part: int,
                      min_size: int) -> np.ndarray:
    """Edges (k, 2) from every part of at least ``min_size`` points (other than ``main``) to the ``main`` part: its
    ``per_part`` shortest links not longer than ``max_len``, from distinct points of the part."""
    on = np.flatnonzero(lab == main)
    if not on.size:
        return np.zeros((0, 2), int)
    tree = cKDTree(np.c_[x[on], y[on]])
    sizes = np.bincount(lab)
    out = []
    for c in np.flatnonzero(sizes >= min_size):
        if c == main:
            continue
        pts = np.flatnonzero(lab == c)
        d, k = tree.query(np.c_[x[pts], y[pts]], distance_upper_bound=max_len)
        ok = np.isfinite(d)
        if not ok.any():
            continue
        order = np.argsort(d[ok])[:per_part]
        out.append(np.c_[pts[ok][order], on[k[ok][order]]])
    if not out:
        return np.zeros((0, 2), int)
    e = np.sort(np.vstack(out), 1)
    return np.unique(e, axis=0)


class Integrator:
    """Weighted least squares over the kept edges; ``ref`` the pinned points (empty: mean-zero solution)."""

    def __init__(self, n: int, edges: np.ndarray, gamma: np.ndarray, ref: np.ndarray, on: np.ndarray):
        m = len(edges)
        self.A = sp.csr_matrix((np.r_[-np.ones(m), np.ones(m)],
                                (np.r_[np.arange(m), np.arange(m)], np.r_[edges[:, 0], edges[:, 1]])), shape=(m, n))
        gg = np.clip(gamma, 0.0, 0.99)
        self.w = gg ** 2 / (1.0 - gg ** 2)
        N = (self.A.T @ sp.diags(self.w) @ self.A).tocsc()
        # a vanishing pull of every point to 0 (the mean-zero solution); the reference is applied after the solve
        # by its mean: pinning every reference point to 0 forced their own noise into the edges around them,
        # which the outlier test then removed, cutting the reference area off the network
        pen = np.zeros(n)
        scale = float(np.median(self.w)) if m else 1.0
        ref_on = ref[on[ref]] if ref.size else ref
        pen[on] = 1e-6 * scale
        pen[~on] = 1.0                                 # parts not connected: pinned to 0, dropped by the caller
        self.lu = splu((N + sp.diags(pen)).tocsc())
        self.ref, self.on = ref_on, on

    def solve(self, d: np.ndarray) -> np.ndarray:
        """Point values from edge differences ``d`` (m,) or (m, k), referenced to the pinned points (or their mean
        over the connected part)."""
        rhs = self.A.T @ (self.w[:, None] * d if d.ndim == 2 else self.w * d)
        x = self.lu.solve(np.asarray(rhs, np.float64))
        base = self.ref if self.ref.size else np.flatnonzero(self.on)
        return x - x[base].mean(0)


def outlier_floor(t: np.ndarray, wavelength: float, phase_rad: float = np.pi / 4, minimum: float = 2.0) -> float:
    """Smallest residual (mm/yr) called an outlier: the edge-rate error that ``phase_rad`` of noise per date gives
    over these dates. The robust σ of the residuals is far smaller (neighbouring DS of one phase-linking window share
    their phase: 0.3-0.4 mm/yr on QL6 NISAR) and, used alone, removed 10 % of the edges of asc 54, cutting the
    network in half; at L band over 4 months a sound edge can be off by tens of mm/yr (floor ~40 mm/yr)."""
    tc = np.asarray(t, float) - np.mean(t)
    return max(minimum, wavelength / (4 * np.pi) * 1000.0 * phase_rad / float(np.sqrt(tc @ tc)))


def integrate(n: int, edges: np.ndarray, dv: np.ndarray, gamma: np.ndarray, ref: np.ndarray, *,
              outlier_sigma: float = 3.0, floor: float = 2.0, rounds: int = 3) -> tuple[Integrator, np.ndarray, list]:
    """Velocity integration with the removal of outlier edges (residual > max(``outlier_sigma`` σ, ``floor``)); a
    round whose removal would cut more than 5 % of the connected points off is undone. Returns the final
    integrator, the mask of the edges kept (over ``edges``) and the log of every round."""
    keep = np.ones(len(edges), bool)
    log = []
    first = None
    prev = None
    for _ in range(rounds + 1):
        on, ref_on = main_part(n, edges[keep], ref)
        if first is None:
            first = int(on.sum())
        elif on.sum() < 0.95 * first:                  # the removal cut the network: undo that round
            keep = prev
            on, ref_on = main_part(n, edges[keep], ref)
            it = Integrator(n, edges[keep], gamma[keep], ref_on, on)
            log.append({"edges": int(keep.sum()), "points": int(on.sum()), "sigma": log[-1]["sigma"], "removed": 0,
                        "note": "last removal undone: it cut the network"})
            break
        it = Integrator(n, edges[keep], gamma[keep], ref_on, on)
        v = it.solve(dv[keep])
        r = dv[keep] - it.A @ v
        live = on[edges[keep][:, 0]]
        sig = 1.4826 * float(np.median(np.abs(r[live] - np.median(r[live])))) if live.any() else 0.0
        bad = live & (np.abs(r) > max(outlier_sigma * sig, floor))
        log.append({"edges": int(keep.sum()), "points": int(on.sum()), "sigma": sig, "removed": int(bad.sum())})
        if not bad.any() or len(log) > rounds:
            break
        prev = keep.copy()
        idx = np.flatnonzero(keep)
        keep[idx[bad]] = False
    return it, keep, log


def integrate_dates(integ: Integrator, unw: np.ndarray, rounds: int = 6) -> tuple[np.ndarray, list[int]]:
    """Point phases (n, nd) from the unwrapped arcs (m, nd) of the kept edges, with integer-cycle correction:
    after each solve, an arc that disagrees with the solution by more than π on a date was wrapped to the wrong cycle
    there (its residual to the edge's linear model passed ±π: noisy DS in forest, wet canopy) and is moved by the
    nearest whole number of cycles, then the dates are solved again. Without it, least squares spread the 2π of a
    few arcs over weakly tied points: one-date steps of 0.8-0.9 cycle (93-112 mm at L band), which a 4-month series
    turns into ±300-900 mm/yr (QL6 NISAR, forest DS). Returns the phases and the arcs corrected per round."""
    # the change of every arc since the first date: the arcs carry the constant phase of their two scatterers, and a
    # triangle of constants may close on 2π at every date (harmless once the series start at 0, but a residual of
    # ±2π/3 that the cycle test would "fix" differently on each date)
    u = np.asarray(unw, np.float64) - np.asarray(unw, np.float64)[:, :1]
    fixed = []
    phi = integ.solve(u)
    for _ in range(rounds):
        r = u - integ.A @ phi
        k = np.round(r / (2 * np.pi))
        k[np.abs(r) <= np.pi] = 0
        nk = int(np.count_nonzero(k))
        fixed.append(nk)
        if not nk:
            break
        u -= 2 * np.pi * k
        phi = integ.solve(u)
    return phi, fixed


def main_part(n: int, edges: np.ndarray, ref: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The points of the main part of the network and the reference points on it: the largest part holding a
    reference point, unless it is less than half the largest part (the reference cut off by gaps or by removed
    edges): then the largest part with no reference (mean of the network)."""
    lab = components(n, edges)
    counts = np.bincount(lab, minlength=lab.max() + 1)
    biggest = int(counts.argmax())
    if ref.size:
        parts = np.unique(lab[ref])
        best = int(parts[np.argmax(counts[parts])])
        if counts[best] >= 0.5 * counts[biggest]:
            on = lab == best
            return on, ref[on[ref]]
    return lab == biggest, np.zeros(0, int)


def closure_share(tri: np.ndarray, edges: np.ndarray, keep: np.ndarray, unw: np.ndarray) -> tuple[int, float]:
    """Triangles with all three edges kept, and the share of their (triangle, date) closures above π."""
    key = {(int(a), int(b)): k for k, (a, b) in enumerate(edges)}
    t = np.sort(tri, 1)
    ks = [np.array([key.get((int(a), int(b)), -1) for a, b in t[:, p]]) for p in ([0, 1], [1, 2], [0, 2])]
    full = (ks[0] >= 0) & (ks[1] >= 0) & (ks[2] >= 0)
    full[full] = keep[ks[0][full]] & keep[ks[1][full]] & keep[ks[2][full]]
    if not full.any():
        return 0, float("nan")
    c = unw[ks[0][full]] + unw[ks[1][full]] - unw[ks[2][full]]
    return int(full.sum()), float(np.mean(np.abs(c - c[:, :1]) > np.pi))
