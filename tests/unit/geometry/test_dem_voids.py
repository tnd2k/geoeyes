"""Dem.orthometric near voids: NaN wherever a void enters the interpolation (the old -1e4 sentinel cut at -1e3 let a
void with weight < ~0.27 through as a wrong height); without voids the values are unchanged."""
import numpy as np
from scipy.ndimage import map_coordinates

from geoeyes.geometry.dem import Dem


def _dem(h):
    return Dem(h, 20.0, 105.0, 0.001, 0.001, "EGM96", "stub")


def test_small_void_weight_gives_nan_not_a_wrong_height():
    h = np.full((10, 10), 2225.0, np.float32)
    h[5, 5] = np.nan
    d = _dem(h)
    # 0.2 of a cell from the void: bilinear weight of the void 0.2 * 0.8 = 0.16 (the old code returned ~210 m)
    lat, lon = 20.0 - 5.0 * 0.001 + 0.0002, 105.0 + 4.8 * 0.001
    assert np.isnan(d.orthometric(lat, lon))
    assert float(d.orthometric(20.0 - 2 * 0.001, 105.0 + 2 * 0.001)) == 2225.0       # away from it: the height
    assert np.isfinite(d.orthometric(20.0 - 5 * 0.001, 105.0 + 7.5 * 0.001))


def test_no_voids_unchanged():
    rng = np.random.default_rng(0)
    h = rng.normal(100, 20, (30, 30)).astype(np.float32)
    d = _dem(h)
    r, c = rng.uniform(1, 28, 50), rng.uniform(1, 28, 50)
    lat, lon = 20.0 - r * 0.001, 105.0 + c * 0.001
    for order in (1, 3):
        ref = map_coordinates(h, [(20.0 - lat) / 0.001, (lon - 105.0) / 0.001], order=order, mode="constant",
                              cval=np.nan)
        assert np.array_equal(d.orthometric(lat, lon, order=order), ref)


def test_spline_order_grows_the_void_margin():
    h = np.full((12, 12), 50.0, np.float32)
    h[6, 6] = np.nan
    d = _dem(h)
    near = (20.0 - 6 * 0.001, 105.0 + 7.5 * 0.001)        # 1.5 cells away
    assert np.isfinite(d.orthometric(*near, order=1))
    assert np.isnan(d.orthometric(*near, order=3))
