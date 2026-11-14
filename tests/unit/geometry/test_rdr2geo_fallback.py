"""rdr2geo: points that do not converge on the DEM are solved again on the box-averaged DEM (AveragedDem), so a
stopped iteration on a rough 15 m DSM no longer leaves a height tens of metres off."""
import numpy as np

from geoeyes.geometry import rdr2geo as rg
from geoeyes.geometry.dem import Dem


def test_averaged_dem_smooths_a_spike_and_skips_voids():
    h = np.full((201, 201), 100.0, np.float32)
    h[100, 100] = 1000.0                                   # one 15 m pixel spike
    h[:, :20] = np.nan                                     # a void on the west edge
    d = Dem(h, 21.01, 105.0, 0.5 / 3600, 0.5 / 3600, "ellipsoid", "stub")
    lat, lon = np.array([21.01 - 100 * d.dlat]), np.array([105.0 + 100 * d.dlon])
    assert float(d.ellipsoidal(lat, lon)[0]) == 1000.0
    a = rg.AveragedDem(d).ellipsoidal(lat, lon)
    assert abs(float(a[0]) - 100.0) < 30.0                 # the spike is one sample in 49
    near_void = rg.AveragedDem(d).ellipsoidal(np.array([21.0]), np.array([105.0 + 22 * d.dlon]))
    assert np.isfinite(near_void[0])


def test_non_converged_points_are_solved_on_the_averaged_dem(monkeypatch):
    calls = []

    def fake(orbit, t, rng, dem, lat, lon, max_iter, tol_h):
        calls.append(type(dem).__name__)
        n = t.size
        avg = isinstance(dem, rg.AveragedDem)
        return {"lat": lat, "lon": lon, "h": np.full(n, 7.0 if avg else -100.0), "xyz": np.zeros((n, 3)),
                "converged": np.ones(n, bool) if avg else np.arange(n) != 1, "height_mismatch": np.zeros(n)}

    monkeypatch.setattr(rg, "_rdr2geo", fake)
    t = np.zeros((2, 2))
    out = rg.rdr2geo(None, t, t + 8e5, object(), t + 19.4, t - 99.0)
    assert calls == ["object", "AveragedDem"]
    assert out["h"].shape == (2, 2) and out["xyz"].shape == (2, 2, 3)
    assert out["h"].ravel().tolist() == [-100.0, 7.0, -100.0, -100.0] and out["converged"].all()
