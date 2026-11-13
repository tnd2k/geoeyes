"""Metric M1 (unwrap/qc_jumps.py): noise alone sits on its floor with no bump at 2π; an oval patch a cycle off is seen
as excess pairs of k = ±1 and a bump."""
import numpy as np

from geoeyes.processing.ps.unwrap.qc_jumps import jump_stats, neighbour_pairs


def _scene(n=40_000, seed=0):
    rng = np.random.default_rng(seed)
    lon = 105.83 + rng.random(n) * 0.01                  # ~1 km x 1.1 km, ~30 m² per point
    lat = 21.02 + rng.random(n) * 0.01
    return rng, lon, lat


def test_noise_alone_on_its_floor():
    rng, lon, lat = _scene()
    ph = rng.normal(0, 1.0, (lon.size, 3))
    pairs = neighbour_pairs(lon, lat, 15.0)
    s = jump_stats(ph, pairs)
    assert s.n_pairs > 100_000
    assert np.allclose(s.sigma, np.sqrt(2), rtol=0.1)   # difference of two N(0, 1)
    assert np.all(np.abs(s.excess) < 0.003)
    assert np.all(s.bump < 1)


def test_patch_a_cycle_off_is_seen():
    rng, lon, lat = _scene(seed=1)
    ph = rng.normal(0, 0.6, (lon.size, 2))
    x, y = (lon - 105.835) / 0.002, (lat - 21.025) / 0.0015
    ph[(x ** 2 + y ** 2) < 1, 1] += 2 * np.pi             # an oval patch on the second interferogram only
    s = jump_stats(ph, neighbour_pairs(lon, lat, 15.0))
    assert abs(s.excess[0]) < 0.002 and s.bump[0] < 1
    assert s.excess[1] > 0.005 and s.bump[1] > 1
    assert s.k_share[1][1] + s.k_share[-1][1] > 0.9 * s.share[1]


def test_patch_edges_ignore_noisy_points_and_count_patch_edges():
    from geoeyes.processing.ps.unwrap.qc_jumps import patch_edges
    rng, lon, lat = _scene(seed=2)
    ph = rng.normal(0, 0.5, (lon.size, 12))
    noisy = rng.random(lon.size) < 0.05                    # 5 % of the points: phase noise over all dates
    ph[noisy] = rng.uniform(-3 * np.pi, 3 * np.pi, (noisy.sum(), 12))
    pairs = neighbour_pairs(lon, lat, 15.0)
    m = patch_edges(ph, pairs)
    assert m.noisy_share > 0.05                             # the pairs with a noisy point are left out
    assert np.all(m.excess < 0.001)                         # and do not count as edges
    x, y = (lon - 105.835) / 0.002, (lat - 21.025) / 0.0015
    ph[((x ** 2 + y ** 2) < 1) & ~noisy, 4] -= 2 * np.pi  # a patch on date 4 only
    m2 = patch_edges(ph, pairs)
    assert m2.excess[4] > 0.003 and m2.observed[4] > 5 * max(m2.floor[4], 1e-4)
    assert np.all(np.delete(m2.excess, 4) < 0.001)
