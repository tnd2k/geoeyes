# P3 — the spatial fix on CSK Hanoi, and what the metric found (2026-11-13 / 14)

Plan: [`../unwrap-patch-edges.md`](../unwrap-patch-edges.md); metric: [`p0_metric.md`](p0_metric.md). Code:
`ps/unwrap/patch_edges.py` (`[ps] unwrap_patch_cycles = "spatial"`), P1 tests
`tests/unit/processing/test_ps_unwrap_patch_edges.py` (6: planted ovals found ≥ 90 %, two patches and two cycles,
a real step of 3 rad and a lasting whole-cycle offset left, the reference side put still, M1 falls). Runs: steps 6–8 of
`hanoi_csk` on the v1 steps 1–5, in `workspace/tmp/p3_*`.

## 1. The spatial fix alone: P-A1 not met

| | M1 space (excess / 10k calm pairs) | dates down | M2 fit RMSE | M3 velocity RMS change |
|---|---|---|---|---|
| v1 (σ 80 m, no fix) | 71.8 | – | 3.78 mm | – |
| **spatial fix** | 66.1 (**−8 %**) | 13 / 17 | 3.74 | 0.60 mm/yr |

P-A1 asked for −30 % and ≥ 14 dates. **Not met.** The maps (`p3_maps.png`) show the fix moving a few coherent
regions (the north river bank on 2014-09-11, strips in the south-east), and leaving the large bands that the eye
takes for patches.

**Why (diagnosis, `p3_diagnose.py`).** On the worst dates the scene splits into a few large parts (2014-12-12: 31 %,
18 %, 13 %, 7 % of the PS) whose boundaries are mostly *noise* arcs, with 22–32 % jump arcs — below the 60 % vote —
and whose move by 2π would take their PS *away* from their own time trend (median |residual| 1.5 → 5 rad). They are
not whole-cycle patches: they are real large-scale phase (atmosphere, residual ramp). The rule was right to leave
them.

**What the M1 excess is, then (`p3_composition.py`).** Among the calm pairs in the jump band, 13 % involve a lone
PS (a jump against ≥ 70 % of its own neighbours); 87 % are edges between *small groups* of PS, each side consistent
with most of its neighbours. The errors sit at the scale of a few PS to a few cells, below the region method and
above the lone-PS level.

**Mechanism.** The grid unwrapping on CSK smooths the cell phase with σ = 80 m (`unwrap_gold_n_win = 64`, σ "auto"
= 64/8 × 10 m) and every PS then adds its *wrapped* residual to its cell. Where the local phase differs from the
80 m field by more than π — a building block, a date with strong atmosphere — the residual wraps and the whole group
flips by a cycle on that date only. Hence the jump pairs scale with the date's phase scatter (2014-09-11, 12-12).

## 2. A second metric: cycle flips in time (M4)

M1 sees edges only (a region wrong as a whole shows at its rim); M2 (fit RMSE) is continuous and sees no cycles.
M4 (`p3_m4_time.py`): per PS and date, the residual to the line (offset + rate) fitted on the other dates; share
of PS-epochs in [1.5π, 2.5π] against the log-linear floor, as M1 in space. PS whose median |residual| is ≥ π/2
(34–40 % of them: a line on 17 dates with residual atmosphere) are left out, as the noisy pairs are in M1.

## 3. All variants

| Variant | M1 space | M4 time | M2 fit RMSE | M3 vel RMS change |
|---|---|---|---|---|
| v1: σ 80 m, no fix | 71.8 | 170 | 3.78 | – |
| time-model fix (`y`, min_ifg 12) | +12 % (6/17) | **−25 %** (15/17) | 3.71 | 0.57 |
| spatial fix | −8 % (14/17) | −14 % (13/17) | 3.74 | 0.60 |
| σ 40 m | −29 % (17/17) | −18 % (11/17) | 3.89 | 0.88 |
| σ 20 m | −49 % (17/17) | **+19 %** (7/17) | 4.08 | 1.00 |
| **σ 40 m + spatial fix** | **−39 %** (17/17) | **−26 %** (11/17) | **3.71** | 0.78 |
| σ 40 m + both fixes | −36 % (17/17) | −25 % (12/17) | 3.69 | 0.86 |

Reading.
- **Each method flatters its own metric.** The time-model fix lowers M4 and raises M1; σ 20 lowers M1 and raises
  M4. Judged on one metric, both "win". Both metrics are needed, and a change must move both the same way.
- **σ 20 is out**: the grid gets too noisy and the space–time unwrapping of the grid makes region-scale errors that
  M1 cannot see (interior consistent) and M4 can.
- **σ 40 + spatial fix** is the only variant that improves space, time and the fit together: M1 −39 %, M4 −26 %,
  M2 3.78 → 3.71 mm. The spatial fix adds −10 % (M1) and −8 % (M4) on top of σ 40 and brings M2 back below v1.
  Adding the time-model fix on top gains nothing (M1 worse, M4 equal).
- The velocity changes by 0.78 mm/yr RMS against v1: of the order of the chain's own sensitivity (0.3 mm/yr from a
  float-rounding change, [`../resampling-kernel.md`](../resampling-kernel.md)) — and no independent data exist for
  Hanoi 2011–2014 to say which is closer to the truth. What can be said is which product is more consistent with
  itself in space and in time.

## 4. Criteria

| # | Target | Spatial fix alone | σ 40 + spatial |
|---|---|---|---|
| P-A1 | M1 −30 %, ≥ 14/17 dates down | **no** (−8 %, 13) | yes (−39 %, 17) — with a parameter change, not the fix alone |
| P-A2 | M2 ≤ uncorrected | yes (3.74) | yes (3.71) |
| P-A3 | no harm on ql6 asc | not run (owner: CSK first) | not run |
| P-A4 | synthetic ≥ 90 % found, ≥ 95 % real steps left | yes | yes |
| M4 (added in P3) | down | yes (−14 %) | yes (−26 %) |

## 5. Proposal for P4 (owner's decision)

1. CSK preset: `unwrap_grid_filter_sigma = 40` and `unwrap_patch_cycles = "spatial"` (the `hanoi_csk` project runs
   with them as v4 for the web map). ICEYE (same `unwrap_gold_n_win = 64`) untested: unchanged until tried.
2. S1 keeps σ "auto" (20 m) and the time-model fix (≥ 40 interferograms); P-A3 on ql6 asc when the owner wants it.
3. The metric pair M1 + M4 becomes the standard check of an unwrapping change (`ps/unwrap/qc_jumps.py` for M1; M4
   to be moved from the scratch script into the module).
4. Open: the noisy 34–40 % of PS that M4 cannot judge; a time model with the annual term where the stack allows.
