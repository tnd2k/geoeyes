# P0 — the metric of unwrapping patches, and the baseline (2026-11-13)

Plan: [`../unwrap-patch-edges.md`](../unwrap-patch-edges.md). Code: `ps/unwrap/qc_jumps.py` (`neighbour_pairs`,
`patch_edges`), tests `tests/unit/processing/test_ps_unwrap_qc_jumps.py`. Scratch scripts of the session:
`p0_metric.py`, `p0_isolated.py`, `p0_floor.py`.

## 1. What was tried, and why the first form failed

**Idea.** Two points a few metres apart see the same ground and atmosphere, so their unwrapped phase difference Δφ is
noise about 0. A patch unwrapped a whole cycle off leaves pairs about 2π·k apart along its edge. M1 = the share of
neighbour pairs (≤ 15 m; CSK Hanoi: 4.39 M pairs of 343 k points) with |Δφ − 2πk| < 0.25·2π, k ≠ 0.

**First form (rejected).** Share against a Gaussian floor of the robust σ, plus a "bump" test (density at 2π over
the density at 1.5π). On the real data the floor is 0.00 % everywhere — the noise is heavy-tailed, a Gaussian says
nothing about its tails — and the bump is below 1 on every date, including the dates with patches plain on the maps
(2013-02-24, 2014-06-19, 2014-09-11, 2014-12-12): the edges are too few among all the pairs to turn the tail up.

**Second form (kept).** Two changes:
1. *Calm pairs only.* A pair whose median |Δφ| over the other dates (the largest left out) is ≥ π/2 holds a noisy
   point: it is far apart on many dates and tells nothing about patches. CSK: 3.4 % of the pairs; ql6 asc: 4.3 %.
2. *Floor from the bands beside the jump band.* Among the calm pairs, the counts in [π, 1.5π], **[1.5π, 2.5π]** and
   [2.5π, 3π] on each date. Noise has a density falling steeply across these bands (CSK 2011-07-01: 318, 65, 1.4 per
   10,000 calm pairs). With an exponential tail the density is log-linear across the band, so the floor of the middle
   band is the geometric mean of its neighbours' densities times its width. (The arithmetic mean, 319, is a bound that
   the convex tail makes useless.)

M1 = *observed − floor* in the jump band, per interferogram, per 10,000 calm pairs.

## 2. Baseline

Phase after SCLA and APS (pass 2). Mean over the dates; "excess > 0" counts the dates.

| Run | Points | Calm pairs | Observed | Floor | **Excess** | obs / floor (median) | Dates with excess > 0 |
|---|---|---|---|---|---|---|---|
| CSK Hanoi v1 (no correction) | 342,967 | 4.24 M | 97.9 | 26.1 | **+71.8** | 4.3 | 17 / 17 |
| CSK Hanoi v2 (time-model correction, min_ifg 12) | 342,967 | 4.23 M | 115.6 | 35.5 | **+80.1** | 3.9 | 17 / 17 |
| ql6 asc v7 (S1, 102 ifgs, time-model correction on) | 1,314,075 | 5.10 M | 256.3 | 122.5 | **+133.7** | 2.1 | 102 / 102 |

CSK per date (excess per 10,000 calm pairs), v1 → v2: 2011-07-01 +23 → +28; 08-14 +115 → +106; 10-17 +20 → +18;
12-20 +27 → +25; 2012-05-28 +69 → +100; 07-31 +15 → +16; 10-19 +27 → +26; 11-08 +51 → +78; 2013-02-24 +162 → +157;
05-19 +76 → +83; 07-06 +57 → +64; 10-06 +76 → +94; 11-11 +47 → +63; 2014-01-10 +50 → +51; 06-19 +95 → +125;
09-11 +169 → +166; 12-12 +143 → +164. Up on 12 of 17 dates, down on 5 (all by < 10).

**Reading.**
- The dates the maps show as patched are the dates with the largest excess (2013-02-24, 2014-09-11, 2014-12-12,
  2014-06-19, 2011-08-14, 2012-05-28): the metric sees what the eye sees.
- The time-model correction (`unwrap_patch_cycles`) **raises** the excess on CSK (+72 → +80, up on 12 of 17 dates),
  as the cruder count of the plan's §1 said. The gate `unwrap_patch_cycles_min_ifg = 40` stands.
- ql6 asc (S1, mountains, PSDS with DA 0.6) has a higher excess than CSK even with the correction on: the long stack
  does not make it clean; P-A3 (no harm there) and a possible gain there are both live.
- M2 (fit RMSE median): v1 3.78 mm, v2 3.71 mm. M3: velocity RMS change v1 → v2 0.57 mm/yr, 9.6 % of the points by
  more than 1 mm/yr. The time fit improves while the spatial consistency worsens: M2 alone would have approved the
  wrong correction. This is why M1 is the primary criterion.

**Limits.** The floor rests on the band [2.5π, 3π], which holds 0–3.5 per 10,000 pairs: a dozen to a few hundred
pairs per date on CSK. The floor is therefore uncertain by tens of per cent, but it is 4 × below the observation,
so the excess is robust. The tail may be heavier than exponential between π and 1.5π (then the floor is slightly
under-estimated and the excess over-estimated by the same amount on every run, which does not change comparisons).

## 3. P-A1 restated with the metric

P-A1: the mean excess on CSK Hanoi falls by ≥ 30 % (from +72 to ≤ +50 per 10,000 calm pairs) and falls on ≥ 14 of
17 dates. P-A3: on ql6 asc the excess does not rise on any date by more than 10 per 10,000. Unchanged otherwise.
