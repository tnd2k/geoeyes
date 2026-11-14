"""Automatic APS decision, ``subtr_tropo = "auto"`` (docs/en/research/aps-selection.md §3, step A1).

Pure functions, no I/O. One decision for the whole run (not per interferogram: a per-date on/off judged on the
variance reduction alone would be fooled by subsidence that correlates with height, which an a·h fit lowers too).
Three checks on the pass-1 result:

1. **relief** - terrain p5-p95 of the stack DEM over the PS. The stratified delay change between two dates is at
   most ~k·Δh (k ~ 10 mm/km, generous); below ``relief_min_m`` there is no height range to measure a·h on.
2. **leakage** - the linear rate of the APS series at every PS (v_aps, scene median removed). It leaks when its
   p5-p95 spread exceeds ``leak_spread`` mm/yr **and** |corr(v_aps, v_def)| > ``leak_corr``, v_def the rate of the
   phase without APS, **and** the trend takes more of the APS variance than chance allows (F-test at
   ``leak_alpha``; added in A1: a random stratified delay drifts by chance, and that drift sits in v_def too, so
   spread and correlation alone call a correct removal a leak).
3. **benefit** - residual phase = phase - (c + v·t + K·B⊥) per PS, with and without the APS; per interferogram the
   variance reduction. The trend is removed first, so leakage cannot pass for benefit. Helps when the median
   reduction exceeds ``benefit_min`` (0) and fewer than ``worse_max`` (1/3) of the interferograms get worse: a guard
   against harm only, since in relief a turbulent atmosphere hides a small but real stratified part (QL6 asc 128:
   median +0.5 %, worse in 17 %; the plan's 5 % would drop a correct APS; owner agreed 2026-11-14).

Decision (§3.4): low relief -> off; no benefit -> off; benefit without leak -> on; benefit with leak -> on with the
APS detrended per PS (``detrend_aps``: its linear trend removed, so it cleans the series and leaves the rate).

Units: phase in rad, heights in m, time in years, rates in mm/yr (sign not used: spreads and correlations only).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

APS_AUTO_VERSION = 2                # bump when the rule changes (part of the step-7 checkpoint key once wired)


@dataclass(frozen=True)
class ApsAutoParams:
    relief_min_m: float = 100.0      # check 1: terrain p5-p95 below this -> off
    leak_spread: float = 1.0         # check 2: v_aps p5-p95 (mm/yr) ...
    leak_corr: float = 0.1           # ... and |corr(v_aps, v_def)| above these ...
    leak_alpha: float = 0.01         # ... and a trend share significant at this level (F-test) -> leaks
    benefit_min: float = 0.0         # check 3: median per-ifg variance reduction above this ...
    worse_max: float = 1.0 / 3.0     # ... and fewer ifgs made worse than this share -> helps (a harm guard: in relief
                                     # a turbulent atmosphere hides a small real stratified part, QL6 +0.5 %, §5.6)
    n_sub: int = 200_000             # PS used for checks 2-3
    seed: int = 0


@dataclass
class ApsAutoDecision:
    action: str                      # "off" | "on" | "detrend"
    reason: str
    relief_m: float
    v_aps_p5: float                  # mm/yr, scene median removed
    v_aps_p95: float
    leak_corr: float                 # corr(v_aps, v_def)
    trend_share: float               # share of the APS variance that is the per-PS linear trend
    trend_share_crit: float          # its chance level (F-test at leak_alpha)
    leaks: bool
    reduction: np.ndarray            # (n_ifg,) variance reduction per interferogram (1 - var_with / var_without)
    benefit_median: float
    helps: bool

    def summary(self) -> dict:
        d = asdict(self)
        r = d.pop("reduction")
        d.update(reduction_gt_min=float(np.mean(r > 0)), worse=float(np.mean(r < 0)), n_ifg=int(r.size))
        return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items()}


def _rad_to_mm(wavelength: float) -> float:
    return wavelength * 1000.0 / (4.0 * np.pi)


def _subsample(n: int, prm: ApsAutoParams) -> np.ndarray:
    if n <= prm.n_sub:
        return np.arange(n)
    return np.sort(np.random.default_rng(prm.seed).choice(n, prm.n_sub, replace=False))


def terrain_relief(height: np.ndarray) -> float:
    """Check 1: p5-p95 of the terrain height (m) over the PS (the stack DEM, not the PS height with buildings)."""
    h = np.asarray(height, np.float64)
    h = h[np.isfinite(h)]
    return float(np.percentile(h, 95) - np.percentile(h, 5)) if h.size else 0.0


def _rates(a: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Per-row least-squares slope of ``a`` (n, m) over ``t`` (m,)."""
    tc = t - t.mean()
    return (a - a.mean(axis=1, keepdims=True)) @ tc / float(tc @ tc)


def leakage(ph: np.ndarray, aps: np.ndarray, t_years: np.ndarray, wavelength: float):
    """Check 2. ``ph`` the phase without APS (unwrapped minus SCLA / ramps), ``aps`` the APS estimate, both (n, m)
    over the same interferograms. Returns (v_aps p5, p95 in mm/yr with the median removed, corr(v_aps, v_def),
    share of the APS variance that is the per-PS trend)."""
    t = np.asarray(t_years, np.float64)
    k = _rad_to_mm(wavelength)
    v_aps = _rates(aps, t) * k
    v_def = _rates(ph, t) * k
    v_aps = v_aps - np.median(v_aps)
    corr = float(np.corrcoef(v_aps, v_def)[0, 1]) if v_aps.std() > 0 and v_def.std() > 0 else 0.0
    tc = t - t.mean()
    var_tot = float(((aps - aps.mean(axis=1, keepdims=True)) ** 2).sum())
    var_trend = float(((_rates(aps, t)[:, None] * tc[None, :]) ** 2).sum())
    share = var_trend / var_tot if var_tot > 0 else 0.0
    return float(np.percentile(v_aps, 5)), float(np.percentile(v_aps, 95)), corr, share


def trend_share_critical(m: int, alpha: float) -> float:
    """Share of the variance a linear trend takes by chance in ``m`` independent dates, at level ``alpha``: the
    F(1, m - 2) critical value as a share, F / (F + m - 2). A stratified delay that changes at random from date to
    date drifts by chance too, so its APS has a rate that also sits in the phase (high corr with v_def): only a
    trend share above this means the fit followed a steady signal, the motion (hcm_d18: 0.26 over 97 ifgs)."""
    from scipy.stats import f
    if m <= 3:
        return 1.0
    fc = float(f.ppf(1.0 - alpha, 1, m - 2))
    return fc / (fc + m - 2)


def _detrended(a: np.ndarray, t: np.ndarray, bperp: np.ndarray) -> np.ndarray:
    """Residual of ``a`` (n, m) about its per-PS least squares c + v·t + K·B⊥ (B⊥ (n, m) of the PS itself)."""
    g = np.stack([np.ones_like(bperp), np.broadcast_to(t, bperp.shape), bperp], axis=2)        # (n, m, 3)
    inv = np.linalg.pinv(np.einsum("nip,niq->npq", g, g))
    return a - (g @ (inv @ np.einsum("nip,ni->np", g, a)[..., None]))[..., 0]


def benefit(ph: np.ndarray, aps: np.ndarray, t_years: np.ndarray, bperp: np.ndarray) -> np.ndarray:
    """Check 3: per interferogram, 1 - var(residual with the APS) / var(residual without), the residual being the
    phase minus its per-PS c + v·t + K·B⊥ (the variance over the PS, centred per interferogram)."""
    t = np.asarray(t_years, np.float64)
    b = np.asarray(bperp, np.float64)
    r0 = _detrended(ph, t, b)
    r1 = _detrended(ph - aps, t, b)
    v0 = r0.var(axis=0)
    v1 = r1.var(axis=0)
    return np.where(v0 > 0, 1.0 - v1 / np.where(v0 > 0, v0, 1.0), 0.0)


def decide(terrain_height: np.ndarray, ph: np.ndarray, aps: np.ndarray, t_years: np.ndarray, bperp: np.ndarray,
           wavelength: float, prm: ApsAutoParams | None = None) -> ApsAutoDecision:
    """The three checks and the decision table. ``terrain_height`` (n,) stack DEM at the PS; ``ph`` (n, m) pass-1
    phase without APS (rad); ``aps`` (n, m) the APS the engine would remove (rad, master column dropped);
    ``t_years`` (m,) time of each interferogram from the master; ``bperp`` (n, m) B⊥ per PS (m). All three checks
    are computed even when the first one decides, for the report."""
    prm = prm or ApsAutoParams()
    relief = terrain_relief(terrain_height)
    ph, aps, bperp = (np.asarray(a, np.float64) for a in (ph, aps, bperp))
    t_years = np.asarray(t_years, np.float64)
    cols = (np.isfinite(ph).mean(axis=0) > 0.5) & (np.isfinite(aps).mean(axis=0) > 0.5)   # dropped ifgs: NaN columns
    ph, aps, bperp, t_years = ph[:, cols], aps[:, cols], bperp[:, cols], t_years[cols]
    ok = np.all(np.isfinite(ph), axis=1) & np.all(np.isfinite(aps), axis=1) & np.all(np.isfinite(bperp), axis=1)
    rows = np.flatnonzero(ok)[_subsample(int(ok.sum()), prm)]
    p, a, b = ph[rows], aps[rows], bperp[rows]
    p5, p95, corr, share = leakage(p, a, t_years, wavelength)
    share_crit = trend_share_critical(len(t_years), prm.leak_alpha)
    leaks = (p95 - p5) > prm.leak_spread and abs(corr) > prm.leak_corr and share > share_crit
    red = benefit(p, a, t_years, b)
    med = float(np.median(red)) if red.size else 0.0
    worse = float(np.mean(red < 0)) if red.size else 1.0
    helps = med > prm.benefit_min and worse < prm.worse_max
    if relief < prm.relief_min_m:
        action, why = "off", f"relief {relief:.0f} m < {prm.relief_min_m:.0f} m: no height range to fit a·h on"
    elif not helps:
        action, why = "off", f"the APS does not lower the residual phase (median {med * 100:+.1f} %, worse in " \
                             f"{worse * 100:.0f} % of the interferograms)"
    elif leaks:
        action, why = "detrend", f"the APS helps ({med * 100:.1f} %) but its rate leaks (spread {p95 - p5:.1f} " \
                                 f"mm/yr, corr {corr:+.2f} with the motion): APS detrended per PS"
    else:
        action, why = "on", f"the APS helps ({med * 100:.1f} %) and does not take the motion " \
                            f"(spread {p95 - p5:.1f} mm/yr, corr {corr:+.2f})"
    return ApsAutoDecision(action, why, relief, p5, p95, corr, share, share_crit, leaks, red, med, helps)


def detrend_aps(aps: np.ndarray, t_days: np.ndarray, master_ix: int | None = None) -> np.ndarray:
    """The APS with its per-PS linear trend in time removed (mean kept): it still cleans the series but no longer
    changes the rate. ``aps`` (n, m); with ``master_ix`` the master column (zero) is left out of the fit and kept
    zero, the other columns shifted so the master stays the zero of the series."""
    a = np.asarray(aps, np.float64).copy()
    t = np.asarray(t_days, np.float64) / 365.25
    cols = np.arange(a.shape[1]) if master_ix is None else np.flatnonzero(np.arange(a.shape[1]) != master_ix)
    sub, ts = a[:, cols], t[cols]
    v = _rates(sub, ts)
    a[:, cols] = sub - v[:, None] * (ts - ts.mean())[None, :]
    if master_ix is not None:
        a[:, master_ix] = 0.0
    return a
