# Unwrapping errors on short stacks — whole-cycle patches found by their edges: design and work plan

> Plan, 2026-11-13. Steps P0–P4, each ending with the owner's review. **P0 done 2026-11-13**
> ([`unwrap-patch-edges/p0_metric.md`](unwrap-patch-edges/p0_metric.md)): metric M1 = excess of calm neighbour
> pairs in the jump band [1.5π, 2.5π] over a log-linear floor; CSK Hanoi +72 per 10,000 (time-model correction:
> +80, worse), ql6 asc +134. P-A1 / P-A3 restated there in these units.
> **P1–P3 done 2026-11-14** ([`unwrap-patch-edges/p3_results.md`](unwrap-patch-edges/p3_results.md)): the spatial
> fix alone fails P-A1 (−8 %); the errors are PS-group cycle flips from the 80 m grid prefilter, not large patches;
> with a second metric in time (M4), σ 40 m + spatial fix is the only variant better in space, time and fit (M1
> −39 %, M4 −26 %, fit RMSE 3.78 → 3.71 mm). **P4 (owner, 2026-11-14): CSK preset `unwrap_grid_filter_sigma = 40`,
> `unwrap_patch_cycles = "spatial"`**; ICEYE unchanged (untested); the golden's frozen config keeps the old values.
> Open: P-A3 on ql6 asc (S1), M4 into the module.

## 1. Why

`[ps] unwrap_patch_cycles` (unwrap/patch_cycles.py) finds regions of one interferogram a whole cycle off by comparing
every PS with its own **time model** (offset, rate, annual sine / cosine, look-angle term). On long stacks it works
(hcm_d18, 97 interferograms: patches of up to 49 % of the PS on one date removed). On the CSK Hanoi stack
(17 interferograms, 2026-11-13) it made things worse:

- it moved 1.9 % of the PS-epochs (pass 1) and 0.7 % (pass 2), and the median fit RMSE fell slightly (3.78 → 3.71 mm);
- but the share of neighbour pairs (≤ 15 m) whose phase differs by about 2π — the edges of unwrapping patches —
  **rose on 16 of 17 dates** (pairs with |Δφ| > π: 3.77 % → 4.12 %);
- oval patches with sharp edges ~2π high stay visible before and after (2012-05-28, 2013-10-06, 2014-06-19,
  2014-12-12).

Five terms fitted on 17 dates follow the errors: the model is not a reference. Since 2026-11-13 the correction is
skipped below `unwrap_patch_cycles_min_ifg` (40) interferograms, and the CSK chain has no unwrapping-error correction.
A single-master stack has no closure phase to test either. What is left is **space**: a patch has an edge, and across
the edge the phase jumps by about 2π·k where the ground does not.

## 2. Method

Per interferogram, on the phase after SCLA and APS (and before, for the record):

1. **Edges.** Pairs of neighbouring PS (Delaunay arcs ≤ 30 m, or unwrapping-grid neighbours) whose difference is within
   a tolerance of 2π·k, k ≠ 0 (proposed |Δφ − 2πk| < 0.25·2π).
2. **Regions.** Cut the jump arcs and take the connected parts of the rest: a patch is a part (≥ N PS, proposed 30)
   whose boundary is mostly jump arcs of the same k (proposed ≥ 60 % of its boundary arcs).
3. **Decision.** Move a patch by −2π·k only when all hold:
   - *space*: after the move, its boundary has fewer jump arcs than before, and no new ones appear elsewhere;
   - *time*: the move does not raise the robust misfit of its PS to a **low-order** model (offset + rate only on
     short stacks), so a real step (a building settling) is not "corrected";
   - *size*: the patch is not the larger side (the reference side of the scene stays put).
4. **Passes.** Repeat until no patch qualifies (at most 3), then the usual steps 7–8.

## 3. Metric and criteria (fixed before P2 is run)

- **M1, neighbour jumps**: share of PS pairs ≤ 15 m with |Δφ| near 2π·k, per interferogram, after SCLA / APS. With
  its **noise floor**: the same share for pairs whose difference is pure noise of the observed phase scatter
  (simulation from each interferogram's local residual σ).
- **M2, time misfit**: median fit RMSE of the product.
- **M3, velocity change**: RMS change against the uncorrected product, and its spatial pattern (a correction must
  not paint new structure).

| # | Criterion | Target |
|---|---|---|
| P-A1 | M1 falls on CSK Hanoi | on ≥ 14 of 17 dates, total ≥ 30 % of the excess over the noise floor removed |
| P-A2 | M2 not worse | median fit RMSE ≤ uncorrected |
| P-A3 | no harm on a long S1 stack (ql6 asc 103 dates, or hcm_d18 if rebuilt) | M1 not up on any date by more than its noise; result close to the time-model method where both act |
| P-A4 | synthetic | planted oval patches (k = ±1, 2) found ≥ 90 %, real steps (one PS group settling once) left ≥ 95 % |

## 4. Work plan P0–P4

| Step | Content | Output | Gate |
|---|---|---|---|
| **P0** Metric | M1 with its noise floor, M2, M3 as a function (`ps/unwrap/qc_jumps.py`), on CSK Hanoi v1 / v2 and ql6 asc | `p0_metric.md`, the baseline numbers | owner review of the metric |
| **P1** Synthetic | test stacks with planted patches and real steps; edge detection and regions | unit tests | P-A4 detection part |
| **P2** Decision | the three conditions of §2.3, passes; option `unwrap_patch_cycles = "spatial"` | code + tests | P-A4 |
| **P3** Real data | CSK Hanoi, ql6 asc; maps before / after; M1–M3 | `p3_results.md`, figures | P-A1..A3 |
| **P4** Default | if P-A1..A3 hold: CSK preset `unwrap_patch_cycles = "spatial"`; S1 keeps the time model or takes both | preset, docs | owner decides |

## 5. Risks

- **Real edges.** A building block settling as one, a filled pond: a sharp step, but not 2π and not on one date only;
  the time condition and the tolerance on k guard against it.
- **Sparse areas.** Fields and water break the network; a patch bounded by an empty area has no measured edge and is
  left alone (a known gap, reported).
- **X band.** 2π is 15.6 mm at CSK against 27.7 mm at S1: noise reaches a whole cycle more often; the noise floor of M1
  is therefore measured, not assumed.
