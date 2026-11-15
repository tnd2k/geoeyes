"""Arc network engine ([arcnet], processing.arcnet)."""
import numpy as np


def _grid(nd=10, lam=0.24):
    from geoeyes.processing.arcnet.solve import Grid
    t = np.r_[0, 12, 24, 36, 60, 72, 84, 96, 108, 120][:nd] / 365.25
    return Grid(t=t, wavelength=lam, v=np.arange(-300.0, 300.01, 1.0), kh=np.zeros(nd))


def test_periodogram_recovers_an_edge_rate_and_the_noise_threshold():
    from geoeyes.processing.arcnet.solve import noise_threshold, periodogram
    g = _grid()
    rng = np.random.default_rng(0)
    true = np.array([-80.0, 0.0, 45.0])
    a = 4 * np.pi / g.wavelength * true[:, None] / 1000 * g.t[None, :] + 1.3 + rng.normal(0, 0.05, (3, g.t.size))
    a = np.angle(np.exp(1j * a))
    dv, _, gam, unw = periodogram(a, g)
    # L band over 4 months: 0.05 rad of noise is already ~3 mm/yr on an edge rate (0.2 rad: ~11 mm/yr)
    assert np.allclose(dv, true, atol=6) and (gam > 0.95).all()
    assert np.allclose(np.angle(np.exp(1j * (unw - a))), 0, atol=1e-5)       # unwrapped = observed mod 2π
    thr = noise_threshold(g, 0.01)
    assert 0.7 < thr < 0.9                                                    # 10 dates: random arcs reach ~0.8


def test_integration_with_reference_drops_an_outlier_edge():
    from geoeyes.processing.arcnet.solve import delaunay_edges, integrate
    rng = np.random.default_rng(2)
    x, y = rng.uniform(0, 1000, 400), rng.uniform(0, 1000, 400)
    v = -0.05 * np.hypot(x - 500, y - 500)                                    # a cone, mm/yr
    e, _ = delaunay_edges(x, y, 200.0)
    dv = v[e[:, 1]] - v[e[:, 0]] + rng.normal(0, 0.3, len(e))
    dv[7] += 40.0                                                             # one wrong edge
    ref = np.flatnonzero(np.hypot(x - 500, y - 500) < 60)
    it, keep, rounds = integrate(400, e, dv, np.full(len(e), 0.9), ref)
    est = it.solve(dv[keep])
    assert not keep[7] and rounds[0]["removed"] >= 1
    on = it.on                                                                # a point left alone is dropped
    assert on.sum() > 390
    assert np.abs((est - est[ref].mean()) - (v - v[ref].mean()))[on].max() < 2.0


def test_bridge_candidates_tie_a_part_across_a_gap():
    from geoeyes.processing.arcnet.solve import bridge_candidates, components, delaunay_edges
    x = np.r_[np.repeat(np.arange(0, 200, 20.0), 10), np.repeat(np.arange(500, 700, 20.0), 10)]
    y = np.r_[np.tile(np.arange(0, 200, 20.0), 10), np.tile(np.arange(0, 200, 20.0), 10)]
    e, _ = delaunay_edges(x, y, 50.0)
    lab = components(len(x), e)
    assert len(np.unique(lab)) == 2
    b = bridge_candidates(x, y, lab, lab[0], 400.0, 4, 10)
    assert len(b) == 4 and (np.isin(b[:, 0], np.flatnonzero(lab == lab[0])) |
                            np.isin(b[:, 1], np.flatnonzero(lab == lab[0]))).all()
    assert not len(bridge_candidates(x, y, lab, lab[0], 200.0, 4, 10))      # gap of 300 m > 200 m


def _stack(tmp_path, n_dates=10, n=96, lam=0.24, max_mm=40.0, noise=0.15, gap=(44, 64)):
    """Flattened stack (range increase d: slc ∝ exp(−4πd/λ)): stable amplitudes (PS), a bowl subsiding to
    ``max_mm`` at the last date, and a band of columns with random amplitudes (no PS: a gap wider than the edges)."""
    from geoeyes.io.stack import StackStore
    rng = np.random.default_rng(1)
    dates = np.array([np.datetime64("2026-06-01") + np.timedelta64(12 * k, "D") for k in range(n_dates)],
                     "datetime64[ns]")
    y, x = np.mgrid[0:n, 0:n].astype(float)
    bowl = np.exp(-((y - n / 2) ** 2 + (x - 25) ** 2) / (2 * (n / 8) ** 2))
    psi = rng.uniform(-np.pi, np.pi, (n, n))
    frac = np.linspace(0, 1, n_dates)
    slc = []
    for f in frac:
        amp = np.full((n, n), 2.0) + rng.normal(0, 0.05, (n, n))
        amp[:, gap[0]:gap[1]] = rng.exponential(1.0, (n, gap[1] - gap[0])) + 0.01
        ph = psi - 4 * np.pi * (max_mm / 1000 * f * bowl) / lam + rng.normal(0, noise, (n, n))
        ph[:, gap[0]:gap[1]] = rng.uniform(-np.pi, np.pi, (n, gap[1] - gap[0]))
        slc.append(amp * np.exp(1j * ph))
    s = StackStore.create(tmp_path / "stack.zarr", coords={"date": dates, "y": np.arange(n), "x": np.arange(n)},
                          attrs={"reference_date": "2026-06-01", "wavelength_m": lam, "sensor": "test",
                                 "track": "test-desc", "heading_deg": 190.0, "look_side": "left",
                                 "stack_id": "test-desc"})
    s.write("slc", np.stack(slc).astype(np.complex64), ("date", "y", "x"))
    s.write("bperp", np.zeros(n_dates), ("date",))
    for k, v in {"hgt": np.zeros((n, n)), "incidence": np.full((n, n), 35.0), "lat": 15 + y * 1e-4,
                 "lon": 108 + x * 1e-4}.items():
        s.write(f"geometry_{k}", v.astype(np.float32), ("y", "x"))
    return s, bowl


def test_arcnet_run_recovers_the_bowl_and_bridges_the_gap(tmp_path):
    import pandas as pd

    from geoeyes.config.schema import ArcnetSection
    from geoeyes.io.points import read_points
    from geoeyes.processing.arcnet.runner import run
    store, bowl = _stack(tmp_path)
    out = tmp_path / "run"
    ref = (108.0085, 15.0015)                                  # stable corner east of the gap
    smy = run(store, out, ArcnetSection(enabled=True), da_max=0.4, ds_min=None, reference=ref, ref_radius_m=150,
              track_id="test-desc")
    assert smy["arcnet"]["bridges"] >= 2
    pts = read_points(out / "points.parquet")
    ts = pd.read_parquet(out / "timeseries.parquet")
    last = ts[ts.date == ts.date.max()].set_index("point_uid").disp_mm
    truth = pd.Series(-40.0 * bowl[pts.line.to_numpy(), pts["sample"].to_numpy()], index=pts.point_uid.to_numpy())
    err = last.reindex(truth.index) - truth
    centre = pts[(pts.line - 48).abs().le(4) & (pts["sample"] - 25).abs().le(4)].point_uid
    west = pts[pts["sample"] < 44].point_uid
    east = pts[pts["sample"] > 70].point_uid
    assert len(centre) and len(west) > 500                            # the west part is on the network
    assert truth[centre].median() < -35                               # subsidence (away from the satellite)
    assert abs(err[centre].median()) < 2 and abs(err[west].median()) < 2   # across the bridge
    assert abs(err[east].median()) < 1.5 and err.abs().quantile(0.9) < 8
    assert not ((pts["sample"] >= 46) & (pts["sample"] < 62)).any()  # nothing inside the gap
    from geoeyes.products.builder import build_product
    assert build_product(out, tmp_path / "products", project="t", track_id="test-desc")


def test_nisar_preset_selects_arcnet_and_takes_the_ps_reference():
    from geoeyes.config.loader import load_dict
    from geoeyes.controller.phases.ps import arcnet_reference, engine_of
    cfg = load_dict({"project": {"name": "t", "method": "psds"},
                     "tracks": [{"sensor": "nisar", "direction": "descending", "relative_orbit": 47}],
                     "ps": {"ref_centre_lonlat": [106.6, 10.7], "ref_radius": 250}})
    assert engine_of(cfg) == "arcnet" and cfg.arcnet.deramp == "auto"
    assert arcnet_reference(cfg) == ((106.6, 10.7), 250.0)
    s1 = load_dict({"project": {"name": "t", "method": "psds"},
                    "tracks": [{"sensor": "sentinel1", "direction": "descending"}]})
    assert engine_of(s1) == "ps" and arcnet_reference(s1) == (None, 300.0)
    off = load_dict({"project": {"name": "t", "method": "psds"}, "arcnet": {"enabled": False},
                     "tracks": [{"sensor": "nisar", "direction": "descending", "relative_orbit": 47}]})
    assert engine_of(off) == "ps"


def test_integer_cycle_correction_moves_only_the_wrong_arc_date():
    from geoeyes.processing.arcnet.solve import Integrator, delaunay_edges, integrate_dates
    rng = np.random.default_rng(3)
    x, y = rng.uniform(0, 1000, 300), rng.uniform(0, 1000, 300)
    e, _ = delaunay_edges(x, y, 250.0)
    phi = np.cumsum(rng.normal(0, 0.3, (300, 8)), 1)                       # true point phases (rad)
    phi -= phi[:, :1]
    u = phi[e[:, 1]] - phi[e[:, 0]]
    u += 2 * np.pi * rng.integers(-1, 2, (len(e), 1))                       # constant per arc: harmless
    u[5, 4] += 2 * np.pi                                                    # one arc wrapped wrongly on date 4
    it = Integrator(300, e, np.full(len(e), 0.9), np.zeros(0, int), np.ones(300, bool))
    est, fixed = integrate_dates(it, u)
    assert fixed[0] == 1 and fixed[-1] == 0
    est -= est[:, :1]
    assert np.abs((est - est.mean(0)) - (phi - phi.mean(0))).max() < 1e-4
