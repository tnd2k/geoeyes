# NISAR L band on the QL6 landslides: test plan

> Plan, 2026-11-14, owner: "we need to try this urgently". Why: at the surveyed cut slopes of QL6 Km118–141 the
> Sentinel-1 C-band phase is noise over 2023–2026 (short-arc gamma 0.22–0.24 = the noise level, see
> [`active-slopes-ql6.md`](active-slopes-ql6.md) §6a). L band (24 cm) keeps coherence longer under vegetation. NISAR
> data over the stretch: asc paths 54 and 155 (frame 12), desc path 76 (frame 78), 20+5 MHz, HH(+HV), 12-day repeat,
> 10–11 dates each 2026-06-17..10-29 (instrument gap 2026-07-27..08-10). GSLC (L2, UTM 48N, 10 m × 5 m posting,
> topographic flattening applied) can be interfered directly.

## Steps

| Step | Content | Output | Gate |
|---|---|---|---|
| **N0** Coherence | desc path 76 GSLC HH, window of the ql6_km124_141 bbox read remotely (HTTP range, no full download); coherence of 12/24/36/…-day pairs (boxcar ≈ 50 × 45 m); the same for the S1 desc 91 stack over 2026-06..10 at the same ground window; at the 6 surveyed sites (30 m), on the Q2 classes (seen / not seen slopes), forest vs open | `analyses/nisar/n0_*`, a table and a map | owner: go / no go for N1 |
| N1 | GSLC reader in GeoEyes (`sensors/nisar`), stack of GSLC windows, the split-spectrum ionosphere from frequency B | code, tests | review |
| N2 | Time series at the sites and on the slopes (PSDS / SBAS on L band) as more dates arrive; asc paths 54 and 155 | product | review |

## Decision rule for N0 (fixed before the run)

- **Go** if at ≥ 3 of the 6 sites the 12-day NISAR coherence median is ≥ 0.4 and ≥ 0.15 above the S1 12-day
  coherence there, and the 24-day coherence stays ≥ 0.3 at those sites.
- **No go** if the sites stay at the level of S1 (difference < 0.1): the cuts decorrelate at L band too, and the
  answer is corner reflectors or in-situ monitoring.
- Coherence is biased upward at low values (≈ 0.13 with ~45 looks): the noise level is reported next to every number.

## N0 result (2026-11-14)

Scripts `analyses/nisar/` (`nisar_remote.py` HTTP range reads with the Earthdata login, `n0_fetch.py`,
`n0_coherence.py`); 11 GSLC windows (1890 × 1580 px, ~55 MB read each instead of 6–11 GB). Median coherence over
the pairs of each lag (NISAR 9/8/7/6 pairs, S1 6/5/5/3, same season 2026-06..10); noise level 0.12 (45 looks).

| Site | NISAR 12 d | S1 12 d | NISAR 24 d | S1 24 d | NISAR 48 d | S1 48 d | rule |
|---|---|---|---|---|---|---|---|
| 118+600 | 0.49 | 0.25 | 0.31 | 0.24 | 0.33 | 0.20 | pass |
| 124+300 | 0.48 | 0.20 | 0.43 | 0.23 | 0.46 | 0.20 | pass |
| 125+940 | 0.41 | 0.29 | 0.42 | 0.36 | 0.33 | 0.21 | no (+0.12) |
| 128+400 | 0.49 | 0.25 | 0.43 | 0.30 | 0.43 | 0.24 | pass |
| 129+500 | 0.59 | 0.33 | 0.54 | 0.33 | 0.55 | 0.27 | pass |
| 141+200 | 0.46 | 0.38 | 0.41 | 0.34 | 0.35 | 0.29 | no (+0.08) |

By Q2 class, 12 d: slopes seen by neither C-band track 0.33 (S1 0.24), gentle ground 0.41 (0.25); at 48 d the
slopes fall to 0.21–0.25 while the sites stay 0.33–0.55 (bare cuts keep L-band coherence, forest less so).
**4 of 6 sites pass → go for N1.** Limits: four months of data in the rainy season; coherence is not yet a
displacement (ionosphere at 20° N, phase bias of short pairs to be checked); the sites are located to ~10 m.

## N1 status (2026-11-15)

Code: `sensors/nisar` (`gslc.py` reader / AOI subset / ASF search, `remote.py` HTTP range reads, `acquire.py`),
`processing/stack/native/gslc_stack.py` (no coregistration; kh, B⊥, incidence and slant range from the orbits with
the `common` functions), sensor `nisar` + preset, the acquire and build_stack phases. Project `ql6_nisar`
(desc 76 frame 78): 11 dates subset from ASF in 15 min (~1 min each), stack in 27 s.

- **Phase convention:** on the clean pair 2026-08-30 / 09-11 the GSLC interferogram equals the NISAR GUNW
  (|⟨ours·conj(gunw)⟩| 0.87, conjugate 0.14). The physical sign (range increase → positive phase, ISCE3) still to
  be confirmed on a known motion.
- **Damaged date:** the provisional GSLC (CRID P05023) has `rfiMitigationApplied = False`; 2026-10-05 loses
  coherence in both pairs with it (0.16 / 0.17 against 0.28–0.62 elsewhere) while the GUNW of the same pair (from
  the RFI-mitigated RSLC) has 0.5. New test in the builder (`corrupt_dates`): a date is left out when the pair over
  it is more coherent than both pairs with it by > 0.1 (recorded in the stack attribute `dates_left_out`).
- **PSDS (10 dates, product v1):** 1,281,950 points, 268,412 DS (S1 desc: 2,175 DS). 30 m cells with a point on
  the slopes C band does not see: 99 % (S1 59 %). Points within 30 m of the sites: 22–55 (S1 0–29); Km141+200 is
  outside the window.
- **Not yet a measurement:** the series are dominated by a common ±20–40 mm signal shared by the sites and their
  surroundings (ionosphere: the GUNW shows several fringes over the window); temporal coherence (0.98) is not
  meaningful with 10 dates; the SCLA DEM error is poorly determined at B⊥ −2..+62 m.
- **Next:** split-spectrum ionosphere from frequency B (5 MHz) in the stack; the dates from 2026-10-21 (validated,
  RFI-mitigated) and the reprocessed first year as they come; the asc tracks 54 / 155.

## N1b: ionosphere and unwrapping (2026-11-15, owner)

- **S band** (owner asked for L + S): not on ASF (L-SAR only); NISAR S band is distributed by ISRO (Bhoonidhi), its
  coverage of QL6 is unknown (the L granules carry `jointObservation = True`). `iono.estimate_wide(freqs=…)` takes
  any two frequencies, but for L/S the cross phase wraps: both bands must be unwrapped (to add with the data).
- **L main / side band split-spectrum** in `gslc_stack` (`[stack] ionosphere = "split_spectrum"`): f_A 1229 MHz,
  f_B 1293.5 MHz, cells of 400 m, estimated on **consecutive pairs** and chained to the reference (a date 72 days
  from it, 2026-06-19, had too few coherent cells directly). Against the GUNW `ionospherePhaseScreen` of
  2026-08-30 / 09-11: quadratic model r 0.92 (RMS difference 0.49 rad, GUNW 1.28) but 2026-10-17 blew up;
  **plane: r 1.00, RMS difference 0.17 rad**; it brings the GUNW unwrapped phase from 1.30 to 0.55 rad RMS (the
  GUNW's own screen: 0.54).
- **Unwrapping errors** (owner's map of v3: blocks of ~1 km): measured as whole-cycle steps (±122 mm LOS) between
  neighbouring 300 m cells, against the 0.3–0.5 / 1.6–1.8 cycle floor:

| Product | Settings | ~1 cycle | floor | points |
|---|---|---|---|---|
| v1 | DA 0.6, no ionosphere | 0.09 % | 0.95 % | 1.28 M |
| v3 | DA 0.6, ionosphere against the reference (2026-06-19 not corrected) | **0.60 %** | 0.27 % | 1.28 M |
| v4 | DA 0.4 (owner), chained ionosphere | 0.21 % | 0.87 % | 641 k (293 k DS) |
| v5 | v4 + `unwrap_patch_cycles = "spatial"`, `scla_deramp = "auto"`, `ramp_auto_allow_planar` | 0.15 % | 1.09 % | 641 k |

  v4 kept a NW block ~1 cycle off on three steps and a W-E velocity ramp (−200..+150 mm/yr, ionosphere left after
  the chained plane, amplified by a 4-month series); v5 removed both (the NW corner keeps ±50 mm around 2026-09-23,
  opposite on the two steps: a one-date local delay, not a cycle). Velocities at the sites (30 m): −5..−15 mm/yr
  over 4 months, not yet a rate.

## N2 start: the ascending tracks (2026-11-15)

The v5 settings became the NISAR preset (owner). Ionosphere over the window from the GUNW of every pair: planar
on all three tracks (RMS left after a plane ≤ 0.24 rad); the ascending passes (~05:20 local) carry 0.6–2 rad, the
descending (~18:40 local) up to 13 rad.

| Track | dates | points (DS) | DS threshold | patch-edge cycles | floor |
|---|---|---|---|---|---|
| desc 76 v5 | 10 (2026-10-05 RFI) | 641 k (293 k) | 0.5 | 0.15 % | 1.09 % |
| asc 155 v1 | 9 (2026-09-16 RFI) | 679 k (293 k) | 0.5 | 0.06 % | 0.21 % |
| asc 54 v1 | 11 | 1.31 M (581 k) | 0.5 | **3.39 %** | 0.88 % |
| asc 54 v2 | 11 | 1.16 M (434 k) | 0.7 | 0.17 % | 0.07 % |

asc 54 has the highest linked coherence (439 k DS candidates even at 0.7); at 0.5 its weakest DS broke the
unwrapping on four steps. v2 keeps one block on the west edge one cycle off on the first step (2026-06-17 → 06-29),
which offsets the whole series of that block (≈ +200 mm/yr there), and its ramp trend was kept ("plane depends on
the frame"). The project now has `ds_coherence_min = 0.7` for all tracks; desc 76 and asc 155 were made at 0.5.

## N2b: velocities of hundreds of mm/yr (owner, 2026-11-15)

- **Not single-point cycle errors:** only 11–42 % of the points with |v| > 100 mm/yr carry a whole-cycle step against
  their 100 m neighbourhood; whole regions are fast (asc 54: 34 % of the points).
- **Cause: the AOI-window split-spectrum, pair by pair against the GUNW screens:** asc 54 2026-07-23/08-16 1.80 rad
  against 0.15 (r 0.13), 08-16/08-28 0.93 against 0.11; desc 76 2026-06-19/07-01 r −0.93; good on strong dusk pairs
  (r 0.93–1.00), noise on the weak dawn ones. The single-pair validation of N1b (r 1.00) had picked the best pair.
- **Fix:** `[stack] ionosphere = "gunw"` (now the preset): the GUNW `ionospherePhaseScreen` of the consecutive pairs,
  chained (through dates the stack left out). Dates without a chain to the reference (the latest acquisition, not yet
  paired by NISAR) are left out until NISAR processes the pair: leaving them uncorrected made a 40–60 mm ramp (HCMC
  desc 47), the main / side band fallback raised the velocity NMAD from 20.9 to 37.6 mm/yr (QL6 desc 76).
- **Phase sign confirmed on HCMC Binh Chanh:** of the 185–188 cells in the lowest 5 % of either track, 67–71 % are
  negative on both tracks and 0 % positive on both (subsidence is vertical, both tracks see it with the same sign);
  south Binh Chanh against the reference area: about −5 to −7 mm of vertical in 4 months (≈ −15 to −20 mm/yr,
  SARPROZ −15 to −25).
- **What 4 months can give:** over the same period S1 velocities also spread ±16–17 mm/yr (NMAD; 0.7 over 2023–2026).
  NISAR spreads 21–43 mm/yr depending on which end dates the series has: a 4-month linear rate is set by the
  atmosphere of its first and last dates (desc 47 / desc 76 at ~18:40 local in the rainy season: convective delays,
  which no split-spectrum removes; HCMC desc 47 keeps a −30..−50 mm east-edge band that asc 155 does not see).
  NISAR desc ≈ S1 asc geometry and NISAR asc ≈ S1 desc (NISAR looks left). Until a year of data: read local
  differences (site vs 100–500 m ring, 1.5–5.5 mm per date on QL6) and steps, not rates.
