"""Patch edges (unwrap/patch_edges.py, P1 of docs/en/research/unwrap-patch-edges.md): an oval region a cycle off on
one date is found by its edge and moved back; a real step (not a whole cycle, lasting) and a lone noisy PS are left;
the reference side of the scene stays put; the metric of P0 falls."""
import numpy as np

from geoeyes.processing.ps.unwrap.patch_edges import fix_patch_edges
from geoeyes.processing.ps.unwrap.qc_jumps import neighbour_pairs, patch_edges

SHAPE = (60, 80)                        # cells of 10 m
TWO_PI = 2 * np.pi


def _scene(n=12_000, m=12, seed=0, sigma=0.5):
    """PS on a grid of 10 m cells (~2.5 per cell), a smooth deformation field (neighbours move alike, as on the
    ground: a random field of 1 rad/yr smoothed over ~5 cells) plus a small rate of their own, and phase noise."""
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(seed)
    ij = np.c_[rng.integers(0, SHAPE[0], n), rng.integers(0, SHAPE[1], n)]
    t = np.linspace(0, 3, m)
    field = gaussian_filter(rng.normal(0, 1.0, SHAPE), 5, mode="nearest")
    field *= 1.0 / field.std()
    rate = field[ij[:, 0], ij[:, 1]] + rng.normal(0, 0.1, n)        # rad/yr
    ph = rate[:, None] * t[None, :] + rng.normal(0, sigma, (n, m))
    return rng, ij, t, ph


def _oval(ij, ci=30, cj=40, ri=10, rj=15):
    return ((ij[:, 0] - ci) / ri) ** 2 + ((ij[:, 1] - cj) / rj) ** 2 < 1


def test_oval_patch_found_by_its_edge_and_moved_back():
    rng, ij, t, ph = _scene()
    truth = ph.copy()
    inside = _oval(ij)
    ph[inside, 4] += TWO_PI                                        # a patch on date 4 only
    fixed, k = fix_patch_edges(ph, ij, SHAPE, t)
    assert np.mean(k[inside, 4] == -1) > 0.9                      # found and moved back (P-A4: >= 90 %)
    assert np.mean(k[~inside] != 0) < 0.01                        # nothing else moved
    assert np.allclose(fixed[inside][:, 4], truth[inside][:, 4], atol=1e-9) or \
        np.mean(np.abs(fixed[inside, 4] - truth[inside, 4]) < 1e-9) > 0.9


def test_two_cycles_and_two_patches_on_different_dates():
    rng, ij, t, ph = _scene(seed=1)
    p1 = _oval(ij, 20, 25, 8, 12)
    p2 = _oval(ij, 40, 60, 9, 10)
    ph[p1, 2] -= 2 * TWO_PI                                        # k = -2
    ph[p2, 7] += TWO_PI
    fixed, k = fix_patch_edges(ph, ij, SHAPE, t)
    assert np.mean(k[p1, 2] == 2) > 0.9 and np.mean(k[p2, 7] == -1) > 0.9
    assert np.mean(k[~(p1 | p2)] != 0) < 0.01


def test_real_step_and_lone_noisy_ps_left_alone():
    rng, ij, t, ph = _scene(seed=2)
    inside = _oval(ij)
    ph[inside, 5:] += 3.0                                          # a group settling once: a lasting step, not 2π
    noisy = rng.random(ph.shape[0]) < 0.03
    ph[noisy] += rng.uniform(-3 * np.pi, 3 * np.pi, (noisy.sum(), ph.shape[1]))
    fixed, k = fix_patch_edges(ph, ij, SHAPE, t)
    assert np.mean(k[inside] != 0) < 0.05                         # P-A4: real steps left >= 95 %
    assert np.mean(k[noisy] != 0) < 0.05


def test_lasting_whole_cycle_offset_is_not_a_patch():
    rng, ij, t, ph = _scene(seed=3)
    inside = _oval(ij)
    ph[inside, 5:] += TWO_PI                                       # exactly a cycle, but lasting: not one date
    fixed, k = fix_patch_edges(ph, ij, SHAPE, t)
    assert np.mean(k[inside] != 0) < 0.05


def test_reference_side_stays_put():
    rng, ij, t, ph = _scene(seed=4)
    inside = _oval(ij, 30, 40, 25, 35)                             # most of the scene
    assert inside.mean() > 0.5
    ph[~inside, 3] += TWO_PI                                       # the small outside is the one off
    fixed, k = fix_patch_edges(ph, ij, SHAPE, t)
    assert np.mean(k[inside, 3] != 0) < 0.01                      # the large side is the reference
    assert np.mean(k[~inside, 3] == -1) > 0.8


def test_metric_of_p0_falls_after_the_fix():
    rng, ij, t, ph = _scene(seed=5)
    inside = _oval(ij)
    ph[inside, 4] += TWO_PI
    lon, lat = 105.83 + ij[:, 1] * 1e-4 + rng.random(ij.shape[0]) * 1e-4, 21.02 + ij[:, 0] * 9e-5
    pairs = neighbour_pairs(lon, lat, 15.0)
    before = patch_edges(ph, pairs)
    fixed, _ = fix_patch_edges(ph, ij, SHAPE, t)
    after = patch_edges(fixed, pairs)
    assert after.excess[4] < 0.3 * before.excess[4]
