"""Whole-cycle patches of single interferograms found by their edges in space (``[ps] unwrap_patch_cycles =
"spatial"``; docs/en/research/unwrap-patch-edges.md).

The grid unwrapping can put a region of one interferogram a whole cycle (2π·k) off the rest of the scene. Along the
region's edge, neighbouring cells differ by about 2π·k where the ground does not; inside, nothing shows. The
time-model method (``patch_cycles``) needs a long series; this one reads the edges, per interferogram:

1. *cells*: the PS phase averaged per unwrapping-grid cell (every PS of a cell shares the cell's cycle);
2. *arcs*: the 4-neighbour pairs of occupied cells; an arc is *consistent* when |Δφ| < ``tol``·2π, a *jump* of k
   when |Δφ − 2πk| < ``tol``·2π, k ≠ 0, and *cut* when not consistent (jump or noise). The cut at ``tol``·2π and
   not at π: one noisy arc just under π would join a patch to the scene and hide it, while the cells inside a
   region stay connected with far fewer than half of their arcs consistent (bond percolation on the 4-grid);
3. *regions*: the connected parts of the cells over the consistent arcs; a *candidate* is a part of >= ``min_cells``
   cells and >= ``min_ps`` PS holding at most ``max_share`` of the PS (the reference side of the scene stays put)
   whose cut boundary arcs — those to parts of >= ``min_cells`` cells; a cell noise cut off its region is no
   neighbour — are jumps of one k for at least ``boundary_vote`` of them (moving the part by −2π·k then removes
   more boundary jumps than it makes). A smaller part (a cell left behind in a patch) moves only on the unanimous
   word of >= 2 such arcs;
4. *one date*: the same boundary is not a jump on the other dates (median jump share < ``other_dates_max``): a
   region off on one date is a patch, a lasting step is not — and a real step is not a whole number of cycles;
5. *time*: the move does not take the part's PS away from their own linear trend fitted on the other dates
   (leave-one-out offset + rate; the median |residual| after the move at most ``trend_slack`` rad above before);
6. the candidates of a date are moved together by −2π·k; ``passes`` rounds, since parts merge once an edge is gone.

Everything is per part through ``bincount`` (no loop over the parts: thousands of noise fragments on a real grid).
"""
from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger(__name__)

TWO_PI = 2 * np.pi
KS = np.array([-2, -1, 1, 2])


def cell_arcs(occupied: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(a, b) flat indices of the 4-neighbour pairs of occupied cells on the ``occupied`` (n_i, n_j) raster."""
    n_i, n_j = occupied.shape
    flat = np.arange(n_i * n_j).reshape(n_i, n_j)
    right = occupied[:, :-1] & occupied[:, 1:]
    down = occupied[:-1, :] & occupied[1:, :]
    a = np.concatenate([flat[:, :-1][right], flat[:-1, :][down]])
    b = np.concatenate([flat[:, 1:][right], flat[1:, :][down]])
    return a, b


def _loo_trend_residual(ph: np.ndarray, t: np.ndarray, j: int) -> np.ndarray:
    """Residual of column ``j`` of ``ph`` (n, m) to the line (offset + rate) fitted on the other columns."""
    keep = np.ones(ph.shape[1], bool)
    keep[j] = False
    tt = t[keep]
    A = np.c_[np.ones(tt.size), tt - tt.mean()]
    coef, *_ = np.linalg.lstsq(A, ph[:, keep].T, rcond=None)         # (2, n)
    pred = coef[0] + coef[1] * (t[j] - tt.mean())
    return ph[:, j] - pred


def _per_part(values: np.ndarray, parts: np.ndarray, n_parts: int) -> np.ndarray:
    return np.bincount(parts, values, minlength=n_parts)


def fix_patch_edges(ph: np.ndarray, cell_ij: np.ndarray, shape: tuple[int, int], t: np.ndarray | None = None, *,
                    tol: float = 0.25, min_ps: int = 30, min_cells: int = 3, max_share: float = 0.5,
                    boundary_vote: float = 0.6, other_dates_max: float = 0.5, trend_slack: float = 0.5,
                    passes: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """``ph`` (n, m) unwrapped phase of the PS (rad; master column excluded), ``cell_ij`` (n, 2) 0-based grid cell
    of every PS on a grid of ``shape``, ``t`` (m,) years (None: the time test is skipped). Returns (corrected phase,
    k (n, m) int8 cycles removed)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n, m = ph.shape
    ph = np.asarray(ph, np.float64).copy()
    K = np.zeros((n, m), np.int8)
    if n == 0 or m < 2:
        return ph, K
    n_i, n_j = shape
    cell = (np.asarray(cell_ij[:, 0], np.int64) * n_j + np.asarray(cell_ij[:, 1], np.int64))
    occupied = np.zeros(n_i * n_j, bool)
    occupied[cell] = True
    a, b = cell_arcs(occupied.reshape(n_i, n_j))
    if a.size == 0:
        return ph, K
    cid = np.full(n_i * n_j, -1, np.int64)
    occ_ix = np.flatnonzero(occupied)
    cid[occ_ix] = np.arange(occ_ix.size)
    n_c = occ_ix.size
    ps_cell = cid[cell]
    ps_per_cell = np.bincount(ps_cell, minlength=n_c)
    a, b = cid[a], cid[b]
    half = tol * TWO_PI
    for _ in range(passes):
        moved_this_pass = 0
        cph = np.vstack([np.bincount(ps_cell, ph[:, j], minlength=n_c) for j in range(m)]).T / ps_per_cell[:, None]
        d = cph[a] - cph[b]                                          # (n_arcs, m)
        kk = np.rint(d / TWO_PI)
        jump = (kk != 0) & (np.abs(d - TWO_PI * kk) < half)
        cut = np.abs(d) >= half
        for j in range(m):
            keep = ~cut[:, j]
            g = coo_matrix((np.ones(int(keep.sum())), (a[keep], b[keep])), shape=(n_c, n_c))
            n_parts, lab = connected_components(g, directed=False)
            if n_parts < 2:
                continue
            ps_part = lab[ps_cell]
            ps_in_part = np.bincount(ps_part, minlength=n_parts)
            cells_in_part = np.bincount(lab, minlength=n_parts)
            big = (ps_in_part >= min_ps) & (cells_in_part >= min_cells)
            la, lb = lab[a], lab[b]
            # every cut arc between two parts votes on both sides: for part la with k = kk, for lb with k = -kk;
            # an arc to a tiny part says nothing
            on = cut[:, j] & (la != lb)
            side_a, side_b = on & big[lb], on & big[la]
            n_bound = np.bincount(la[side_a], minlength=n_parts) + np.bincount(lb[side_b], minlength=n_parts)
            votes = np.zeros((n_parts, KS.size))
            for q, k in enumerate(KS):
                votes[:, q] = (np.bincount(la[side_a & jump[:, j] & (kk[:, j] == k)], minlength=n_parts)
                               + np.bincount(lb[side_b & jump[:, j] & (kk[:, j] == -k)], minlength=n_parts))
            best = votes.max(axis=1)
            k0 = KS[votes.argmax(axis=1)]
            need = np.where(big, boundary_vote, 1.0) * n_bound
            cand = (best > 0) & (best >= need) & (ps_in_part <= max_share * n) & (n_bound >= np.where(big, 1, 2))
            if not cand.any():
                continue
            # the same boundary on the other dates: a lasting edge is not a patch
            bound_arc = (side_a & cand[la]) | (side_b & cand[lb])
            others = [o for o in range(m) if o != j]
            if others:
                share = np.empty((n_parts, len(others)))
                for q, o in enumerate(others):
                    jo = bound_arc & jump[:, o]
                    share[:, q] = (np.bincount(la[jo & side_a], minlength=n_parts)
                                   + np.bincount(lb[jo & side_b], minlength=n_parts)) / np.maximum(n_bound, 1)
                cand &= np.median(share, axis=1) < other_dates_max
            if t is not None and m >= 4 and cand.any():
                sel = cand[ps_part]
                r_before = _loo_trend_residual(ph[sel], t, j)
                r_after = r_before - TWO_PI * k0[ps_part[sel]]
                # median |residual| per part, before and after
                order = np.argsort(ps_part[sel], kind="stable")
                parts_sorted = ps_part[sel][order]
                starts = np.r_[0, np.flatnonzero(np.diff(parts_sorted)) + 1]
                ids = parts_sorted[starts]
                med_b = np.array([np.median(np.abs(r_before[order][s:e]))
                                  for s, e in zip(starts, np.r_[starts[1:], order.size], strict=True)])
                med_a = np.array([np.median(np.abs(r_after[order][s:e]))
                                  for s, e in zip(starts, np.r_[starts[1:], order.size], strict=True)])
                bad = ids[med_a > med_b + trend_slack]
                cand[bad] = False
            if not cand.any():
                continue
            sel = cand[ps_part]
            shift = k0[ps_part[sel]]
            ph[sel, j] -= TWO_PI * shift
            K[sel, j] = np.clip(K[sel, j].astype(np.int64) - shift, -127, 127).astype(np.int8)
            moved_this_pass += int(sel.sum())
        if moved_this_pass == 0:
            break
    touched = int(np.count_nonzero(K.any(axis=0)))
    log.info("patch edges: %.2f %% of the PS-epochs moved by whole cycles (%d epochs touched)",
             100.0 * np.count_nonzero(K) / max(n * m, 1), touched)
    return ph, K
