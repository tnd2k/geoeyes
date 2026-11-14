"""subtr_tropo "auto" (processing.ps.steps.aps_auto, aps-selection.md §3): flat ground with subsidence that follows
height -> off; mountains with a stratified delay -> on; a helpful APS that also takes the motion -> detrend."""
import numpy as np

from geoeyes.processing.ps.steps import aps_auto as aa

WL = 0.0555
MM = WL * 1000 / (4 * np.pi)          # mm per rad


def _scene(relief, n=4000, m=30, seed=1):
    rng = np.random.default_rng(seed)
    h = rng.uniform(0, relief, n)
    t = np.arange(1, m + 1) * 12 / 365.25
    bp = np.broadcast_to(rng.normal(0, 60, m), (n, m)).copy()
    noise = rng.normal(0, 0.3, (n, m))
    return rng, h, t, bp, noise


def _linear_aps(ph, h):
    """The engine's a·h + b per interferogram (deformation included)."""
    A = np.c_[h, np.ones_like(h)]
    coef, *_ = np.linalg.lstsq(A, ph, rcond=None)
    return A @ coef


def test_flat_subsidence_following_height_is_off():
    rng, h, t, bp, noise = _scene(relief=12.0)
    v = (-40 + 3.0 * (h - 6)) / MM                        # rad/yr: low ground subsides more
    ph = v[:, None] * t[None, :] + noise
    d = aa.decide(h, ph, _linear_aps(ph, h), t, bp, WL)
    assert d.action == "off" and "relief" in d.reason
    assert d.leaks and d.v_aps_p95 - d.v_aps_p5 > 10          # the fit took the height-correlated motion
    assert abs(d.benefit_median) < 0.05                       # and did not help once the trend is out


def test_mountains_with_stratified_delay_is_on():
    rng, h, t, bp, noise = _scene(relief=1500.0)
    k = rng.normal(0, 4e-3, t.size)                          # rad per m of height, per date (~ 0.25 mm/km .. )
    strat = h[:, None] * k[None, :]
    v = rng.normal(0, 2, h.size) / MM                        # motion unrelated to height
    ph = v[:, None] * t[None, :] + strat + noise
    d = aa.decide(h, ph, _linear_aps(ph, h), t, bp, WL)
    assert d.action == "on", d.reason
    assert d.benefit_median > 0.5 and not d.leaks


def test_helpful_but_leaking_aps_is_detrended():
    rng, h, t, bp, noise = _scene(relief=800.0)
    k = rng.normal(0, 2e-3, t.size)       # with 4e-3 the 24 mm/yr leak is t ~ 2.7 over 30 dates: borderline
    v = (-10 - 0.03 * (h - 400)) / MM                        # a slope moving faster higher up: follows height
    ph = v[:, None] * t[None, :] + h[:, None] * k[None, :] + noise
    aps = _linear_aps(ph, h)
    d = aa.decide(h, ph, aps, t, bp, WL)
    assert d.action == "detrend", d.reason
    clean = aa.detrend_aps(aps, t * 365.25)
    d2 = aa.decide(h, ph, clean, t, bp, WL)
    assert not d2.leaks and abs(d2.v_aps_p95 - d2.v_aps_p5) < 0.5
    assert d2.benefit_median > 0.5                           # still cleans the series


def test_detrend_aps_keeps_master_zero_and_removes_rate():
    rng = np.random.default_rng(3)
    t_days = np.arange(10) * 12.0
    aps = rng.normal(0, 1, (50, 10)) + 0.5 * t_days[None, :] / 365.25 * rng.normal(0, 5, (50, 1))
    aps[:, 4] = 0.0
    out = aa.detrend_aps(aps, t_days, master_ix=4)
    assert np.all(out[:, 4] == 0.0)
    cols = np.arange(10) != 4
    tc = t_days[cols] / 365.25
    slope = (out[:, cols] - out[:, cols].mean(1, keepdims=True)) @ (tc - tc.mean())
    assert np.allclose(slope, 0.0, atol=1e-9)


def test_small_real_benefit_under_turbulence_stays_on():
    """QL6-like: relief, a weak stratified part under strong turbulence -> median benefit of a few 0.1 %: on."""
    rng, h, t, bp, noise = _scene(relief=800.0, m=60)
    k = rng.normal(0, 1.5e-3, t.size)
    turb = rng.normal(0, 3.0, (h.size, t.size))              # 3 rad of turbulence per PS and date
    ph = h[:, None] * k[None, :] + turb
    d = aa.decide(h, ph, _linear_aps(ph, h), t, bp, WL)
    assert 0 < d.benefit_median < 0.05 and d.action == "on", d.reason


def test_tropo_mode():
    import pytest

    from geoeyes.processing.ps.params import tropo_mode
    assert [tropo_mode(v) for v in ("auto", "y", "yes", "n", "off")] == ["auto", "y", "y", "n", "n"]
    with pytest.raises(ValueError):
        tropo_mode("maybe")


def test_summary_is_plain():
    rng, h, t, bp, noise = _scene(relief=12.0, n=500, m=12)
    ph = noise
    s = aa.decide(h, ph, _linear_aps(ph, h), t, bp, WL).summary()
    assert s["action"] == "off" and s["n_ifg"] == 12 and "reduction" not in s
