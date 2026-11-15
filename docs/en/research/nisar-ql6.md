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

## N3 plan: arc network solution (owner, 2026-11-15)

Instead of unwrapping every date over space (StaMPS-like engine), solve on the edges of a point network
(Kampes / SARPROZ style): short arcs cancel the atmosphere and ionosphere left over, and a date is never unwrapped
over kilometres.

1. **A1 prototype, HCMC desc 47** (the sign is known, plain-PS and PL runs exist; analysis script in the project):
   - points: PS with amplitude dispersion ≤ 0.4 on `slc`, DS with linked coherence ≥ 0.7 on `slc_linked`, thinned
     to the best point per 20 m cell;
   - network: Delaunay triangulation, edges ≤ 150 m;
   - edge estimate: periodogram over (Δv, Δh) of the wrapped arc phase, γ of the edge; threshold set from the
     noise γ of random phases with the same dates and grid (false alarms ≤ 1 %);
   - integration: weighted sparse least squares of Δv and Δh from the reference area (SARPROZ point, r 300 m),
     edges with residuals > 3σ removed and the solve repeated, points outside the reference's connected part dropped;
   - series: the unwrapped arcs (model + wrapped residual) integrated per date in the same way.
2. **A2 compare** with the engine runs v1 (PL) and v2 (no PL): share of |v| > 100 mm/yr, velocity NMAD over 300 m
   cells, sign test of N2b, residual closure of the triangles. Fixed before the run: the network solution is better
   if it lowers both the share of |v| > 100 and the NMAD, and passes the sign test. **Review gate.**
3. **A3** if better: QL6 asc 54 / desc 76, then a `ps` engine option.

### A1–A2 result, HCMC Binh Chanh (2026-11-15)

Script `hcmbinhchanh_nisar/analyses/n3_network.py`, comparison `n3_compare.py`. Ranking the points by amplitude
dispersion first left only 7.9 k of 421 k points connected (with 10 dates, DA ≤ 0.4 passes 1.8 M pixels whose phase
is noise); linked DS first: 289 k (desc 47) and 331 k (asc 155) connected, no triangle with a closure above π
(515 k / 603 k triangles). Noise γ of the periodogram (99 %): 0.79 with 10 dates, 0.90 with 7.

The same robust plane removed from every field (the engine's `scla_deramp` had removed one on asc 155 v2):

| Track | solution | points | \|v\| > 100 | NMAD | NMAD of 300 m cells | spread inside 300 m cells |
|---|---|---|---|---|---|---|
| desc 47 | **network** | 289 k | **1.2 %** | **23.2** | **16.4** | **15.3** |
| desc 47 | engine, PL (v1) | 1.22 M | 4.3 % | 25.2 | 19.3 | 16.8 |
| desc 47 | engine, no PL (v2) | 645 k | 8.6 % | 40.1 | 26.0 | 32.6 |
| asc 155 | **network** | 331 k | **1.4 %** | **16.6** | **9.1** | **13.0** |
| asc 155 | engine, PL (v2) | 1.74 M | 3.5 % | 19.9 | 11.1 | 16.6 |
| asc 155 | engine, no PL (v3) | 1.11 M | 3.6 % | 31.2 | 11.4 | 29.3 |

- The network solution meets the rule on both tracks; it removes the dark-red road / paddy streaks of the south
  (unwrapping errors of the engine) but keeps the east-edge band of desc 47 (long-wave atmosphere comes back in the
  integration: arcs remove cycle errors, not the troposphere).
- Sign test on the network solutions: of 160 lowest cells, 41 % negative on both tracks, 0 % positive on both.
- Plain PS (no PL) is the worst on both tracks: with 7–10 dates DA does not select stable phases.
- Caveats: one point per 20 m cell (fewer points); 31 % (desc) / 22 % (asc) of the points not connected to the
  reference; the edge residual σ (0.2–0.3 mm/yr) is optimistic, DS of one PL window share their phase.
- **Review gate before A3.**

### A3 on QL6 (2026-11-15, owner: try it)

Same script (`ql6_nisar/analyses/n3_network.py`, reference Mai Chau town r 300 m); same plane removed from every field:

| Track | solution | points | \|v\| > 100 | NMAD | NMAD of 300 m cells | spread inside 300 m cells |
|---|---|---|---|---|---|---|
| desc 76 | network | 254 k | 12.7 % | 42.4 | 23.7 | 33.9 |
| desc 76 | engine v1 | 625 k | 13.3 % | 48.8 | 26.7 | 37.6 |
| asc 54 | network | 104 k (31 % connected) | 7.7 % | 37.4 | 18.8 | 32.1 |
| asc 54 | engine v1 | 1.25 M | 9.1 % | 48.0 | 23.9 | 39.8 |
| asc 155 | network | 248 k | 10.8 % | 42.5 | 25.2 | 32.9 |
| asc 155 | engine v2 | 639 k | 9.6 % | 49.7 | 33.2 | 35.0 |

- No closure error, NMAD 12–24 % lower, but the share of fast points barely moves: on QL6 unwrapping is not the
  main problem. (The share against 0 depends on the reference: the network medians are −18..−36 mm/yr against the
  valley of Mai Chau.)
- **Noise floor:** the residuals of the network series to a line are 8.6–15.2 mm per date (HCMC 5.3–12.3), i.e. a
  velocity σ of 25–46 mm/yr per point over 0.33 yr (HCMC 18–36): the NMAD is mostly that noise; |v| > 100 is 2–4σ.
- Height-correlated troposphere is small: per date −23..+32 mm per km of height; removing a velocity–height term
  leaves the NMAD at 37–42.
- asc 54: the network does not cross the Mai Chau valley (paddies, edges ≤ 150 m), only the western block is
  connected; longer bridging edges or a central reference would be needed.
- Conclusion: the network solution is never worse in spread and removes cycle errors where they exist (HCMC); on QL6
  the 4-month rates are limited by the per-date noise, whatever the solver.

### Engine `[arcnet]`, NISAR default (2026-11-15, owner)

`processing/arcnet` (solve.py, runner.py), `[arcnet] enabled = true` in the NISAR preset (ramp auto with the planar
trend allowed, as `[ps]`). On top of the prototype:

- **Reference** applied by its mean after the solve: pinning every reference point to 0 pushed their own noise into
  the edges around them, which the outlier test removed, cutting the reference area off.
- **Outlier floor** from the dates (edge-rate error of π/4 rad per date, ~40–50 mm/yr at L band over 4 months): the
  robust σ of the residuals is 0.3–0.4 mm/yr (DS of one PL window share their phase) and alone removed 10 % of the
  edges of asc 54, cutting the network in half (109 k → 263 k points connected with the floor); a round that cuts
  more than 5 % of the points off is undone.
- **Bridges** up to 1 km across gaps (38–77 per QL6 track).
- **Integer-cycle correction** of the arc-date values, on the change since the first date (the constant phases of
  the scatterers may close a triangle on 2π at every date): 17–482 arc-dates moved.
- **Owner: velocities of −500..−600 mm/yr remain.** They were one-date steps of 93–112 mm (≈ λ/2 = 121 mm,
  0.8–0.9 cycle) on 2–3 dates (desc 76: 07-01, 08-18; asc 54: 06-29), 88–96 % on forest DS at height, not the GUNW
  screens (smooth: ≤ 0.06 rad per 4 px). The phase noise of the point reached ±π on that date and wrapped to the
  other side on all its arcs alike (so the triangles still close); a 0.33-year series turns the step into
  ±300–900 mm/yr. Fix: the temporal coherence of each series against its line, threshold = the γ random phases reach
  on those dates (the edge threshold, 0.79–0.94). A real one-date event is left out as well.

| Track | engine | dates | points | \|v − med\| > 100 | > 200 | min / max |
|---|---|---|---|---|---|---|
| QL6 desc 76 | arcnet | 9 | 219 k | 6.1 % | 0.17 % | −422 / 273 |
| QL6 desc 76 | ps | 9 | 625 k | 15.7 % | 2.35 % | −438 / 440 |
| QL6 asc 54 | arcnet | 10 | 232 k | 4.4 % | 0.21 % | −403 / 392 |
| QL6 asc 54 | ps | 10 | 1.25 M | 9.7 % | 1.06 % | −524 / 483 |
| QL6 asc 155 | arcnet | 8 | 195 k | 5.4 % | 0.25 % | −356 / 323 |
| QL6 asc 155 | ps | 9 | 639 k | 10.8 % | 1.96 % | −573 / 538 |
| HCMC desc 47 | arcnet | 10 | 257 k | 0.37 % | 0.006 % | −490 / 189 |
| HCMC desc 47 | ps | 10 | 1.22 M | 3.1 % | 0.48 % | −558 / 451 |
| HCMC asc 155 | arcnet | 6 | 307 k | 3.8 % | 0.04 % | −399 / 265 |
| HCMC asc 155 | ps | 7 | 1.74 M | 3.4 % | 0.96 % | −656 / 645 |

Fewer dates than before on QL6 asc 155 / HCMC asc 155: new acquisitions (2026-11-03) rebuilt the stacks and the
dates without a GUNW chain (2026-10-22, 11-03) wait for NISAR's pairs.

### Remaining fast clusters and the N4 plan: cross-track check (owner, 2026-11-15)

After arcnet 0.3, 0.006–0.25 % of the points still have |v − median| ≥ 200 mm/yr. They are **not unwrapping
errors**: largest date-to-date step ~30 mm (λ/2 = 121 mm; > 80 mm on 0–7 %), series coherence 0.83–0.97, rate 5–7×
the point's own σ. They are **clusters of 50–70 m**, the size of a phase-linking window (11 × 7 px = 55 × 70 m), in
a neighbourhood (150 m) that is not fast. **Not seen by the other tracks:** on QL6, where a track has a fast cluster
(|v − med| ≥ 150), the two other tracks show the usual noise (median deviation 28–37 mm/yr) with the same sign on
41–63 % of them, near chance, even between asc 54 and asc 155 (almost the same line of sight). Likely a DS phase
drift (soil moisture / vegetation in the rainy season, phase-linking bias); not proven.

Single-track filters do not separate them: the product's spatial filter (> 4 MAD of the neighbours) has a threshold
of 130–180 mm/yr on QL6 (4-month noise); requiring a supporting neighbour within 45 m removes only 10–20 % of them
(the cluster supports itself). Lowering thresholds would cut real slides.

**N4 plan** (projects with ≥ 2 tracks over the same ground):

1. **C1 flag:** after the products of all tracks, for every point with |v − local median| ≥ max(100 mm/yr, 4σ of its
   own series), the deviation of each other track within 50 m against its own local noise. Flag `extra_cross_track`
   = 0 (confirmed by at least one other track at ≥ 3σ), 1 (not confirmed), NaN (no other track there). Geometry-free:
   any sign (asc / desc see east-west motion with opposite signs; a slide may project weakly on one track, rarely on
   all).
2. **C2 view:** the web map hides `extra_cross_track = 1` by default (toggle to show); the points stay in the
   product and the export.
3. **C3 check:** QL6 (3 tracks) and HCMC (2): share flagged, the |v| ≥ 200 left, and the surveyed QL6 slides and the
   HCMC subsidence bowl must not be flagged.
4. Fixed before the run: C1 is kept if it flags ≥ 70 % of the |v − med| ≥ 200 points and < 2 % of all points.
   **Review gate after C3.**

Risk: a motion almost perpendicular to the line of sight of every other track is flagged; with a single track
nothing is flagged. Longer series (~1 year) will expose drifting clusters by themselves (not linear).

### N4 C1 result (2026-11-15)

`products/cross_track.py`, run at the end of `geoeyes run` when ≥ 2 tracks have a product (column
`extra_cross_track`, `cross_track.json` in the product). First variant (confirmation ≥ max(30 mm/yr, 3σ of the
mean)): 54–57 % of the QL6 fast points flagged, because the other track's own clustered noise confirmed by chance.
Changed to an empirical threshold: the departure the other track reaches at only 5 % of random places of its own
(QL6: 45–59 mm/yr; HCMC: the 30 mm/yr floor).

| Track | candidates | flagged (share of all points) | fast (|v − local median| ≥ 200) | flagged | confirmed | no other track |
|---|---|---|---|---|---|---|
| QL6 desc 76 | 2 265 | 1 573 (0.72 %) | 153 | 68 % | 22 % | 10 % |
| QL6 asc 54 | 3 776 | 2 791 (1.20 %) | 321 | 67 % | 21 % | 11 % |
| QL6 asc 155 | 2 872 | 2 253 (1.15 %) | 327 | 65 % | 30 % | 6 % |
| HCMC desc 47 | 81 | 36 (0.01 %) | 8 | 0 % | 75 % | 25 % |
| HCMC asc 155 | 645 | 240 (0.08 %) | 42 | 14 % | 21 % | 64 % |

- **Rule fixed before the run not met:** 65–68 % of the fast QL6 points flagged (target ≥ 70 %); the share of all
  points is well under 2 %.
- The QL6 confirmations are weak: between asc 54 and asc 155 (almost the same line of sight, a real motion should
  give the same rate) only 62–68 % have the same sign and the other track's departure is 0.19–0.30 of the point's.
- HCMC: few fast points, mostly confirmed (desc 47) or outside the other track (asc 155, 6 dates).
- Products of QL6 and HCMC carry the column (nothing hidden yet: C2 not done). **Review gate:** accept C1 as is,
  or make the confirmation geometry-aware for tracks of the same pass direction (rate ratio), which the plan had
  left out.

### N4 C1b, C2, C3 (2026-11-15, owner: both directions)

- **C1b, geometry-aware confirmation:** tracks whose mean lines of sight are within 20° (QL6 asc 54 / asc 155) confirm
  only with the same sign and at least half the departure; other pairs keep any sign. Fast points flagged: QL6
  desc 76 68 % (its other tracks are both ascending: unchanged), asc 54 79 %, asc 155 78 %; all three together 77 %
  (rule: ≥ 70 %, met overall, not on desc 76 alone); share of all points 0.72–1.28 % (< 2 %). HCMC unchanged
  (0 % / 14 % of 8 / 42 fast points; 0.01 / 0.08 % of all).
- **C2, map:** the layer cache carries the flag (cache v10); `coherence.bin` and the hexagons leave the flagged points
  out unless `unconfirmed=true`; the layer panel shows "Show N points not confirmed by another track" (off by
  default). The flag is applied again at the end of every run with ≥ 2 tracks (`geoeyes run`). Vector tiles (products
  above 2.5 M points) are not filtered.
- **C3:** surveyed QL6 sites (7): one or two isolated flagged points within 100 m of one site per track, a different
  site on each track (125+940: −146 / −112 mm/yr on desc 76; 124+300: −81 on asc 54; 129+500: −154 on asc 155),
  while the site medians are +18..+26 mm/yr: no site motion is hidden. **Review gate.**

### HCMC: asc and desc unlike, a W-E ramp on asc (owner, 2026-11-15)

- arcnet without ramp removal, with and without the GUNW correction (velocity plane, mm/yr per 10 km, E / N):
  asc 155 −68 / +12 corrected, −7 / +45 uncorrected; desc 47 −34 / −4 corrected, −98 / +3 uncorrected. The GUNW
  screens help on the dusk descending passes but add a W-E (range) ramp on the dawn ascending passes, whose ionosphere
  (0.6–2 rad) is below the screens' own stated uncertainty (1.4–3.3 rad).
- Ramp auto kept these trends ("plane depends on the frame", 16 km frame). New `[arcnet] deramp = "plane"`
  (engine 0.4): as auto, and the robust velocity plane (500 m cells) always removed; set for hcmbinhchanh_nisar
  (subsidence of Binh Chanh is local). Removed: desc −44 E / −16 N, asc −95 E / +55 N mm/yr per 10 km.
- After it the tracks still differ: 300 m cells correlate +0.14 (difference NMAD 18 mm/yr). desc sits ~36 mm/yr below
  asc over the scene: around the reference (SARPROZ point, r 300 m) desc is ~+30 mm/yr above its surroundings, which
  shifts the whole map. South Binh Chanh against the reference: desc −28.7, asc +5.4 mm/yr LOS (SARPROZ −15..−25).
  With 6 (asc, 0.26 yr) and 10 dates (desc, 0.33 yr) the local noise (18–25 mm/yr per track) is as large as the
  subsidence: the tracks cannot agree yet. Open: an ionosphere choice per pass from the GUNW uncertainty layer; a
  wider reference.

### N5 plan: ionosphere chosen per pair (owner, 2026-11-15, option 1)

- **The GUNW uncertainty layer cannot decide:** its median over the window is 0.8–2.6 rad on every track, above the
  window-scale variation of the screens (std 0.04–3 rad) even where the correction clearly helps (HCMC desc 47: std
  0.14–0.77 rad against 1.0–1.26; correction −98 → −34 mm/yr per 10 km). It describes the absolute error over the
  100+ km frame. NISAR processes only the consecutive pairs (24 / 36 days only across missing dates): no closure.
- **Rule from the data:** at 15 km the ionosphere is a plane. For every consecutive pair, the phase gradient of the
  wrapped interferogram (mean product of neighbouring multilooked pixels on coherent cells, no unwrapping) against
  the gradient of the pair's GUNW screen; the screen is used when |g_data − g_screen| < |g_data| (it explains part of
  the data's plane), else the pair is left uncorrected in the chain.
- **Steps:** I1 analysis script on the five tracks (decisions, then arcnet with the selected screens, deramp none);
  I2 kept if the velocity plane is no larger than the smaller of "all" / "none" + 10 mm/yr per 10 km on every track
  and HCMC asc/desc agree better; then `[stack] ionosphere_select = "gradient"` (NISAR preset). **Gate after I1.**

### N5 I1 result (2026-11-15): the gradient rule fails

`ql6_nisar/analyses/nisar/n5_iono_select.py`. Velocity plane |g| (mm/yr per 10 km, arcnet, deramp none) with all
GUNW screens / none / the pairs the rule kept:

| Track | all | none | selected (pairs kept) |
|---|---|---|---|
| QL6 desc 76 | **49** | 217 | 136 (5/8) |
| QL6 asc 54 | **10** | 73 | 22 (6/9) |
| QL6 asc 155 | 66 | **34** | 55 (2/7) |
| HCMC desc 47 | **35** | 98 | 124 (7/9) |
| HCMC asc 155 | 69 | **45** | 48 (1/5) |

- **Rule not met** (selected ≤ min + 10 on every track: only HCMC asc 155). The wrapped interferograms' own planes are
  5–150 rad across the window, 3–100× the screens (≤ 8 rad): something else dominates them (likely the orbits of the
  provisional GSLC, which ramp auto removes date by date), so the test reduces to a sign comparison.
- **What the table shows instead:** the screens help desc 76, asc 54 (a dawn pass as well) and desc 47, and hurt
  **track 155 on both of its frames** (QL6 frame 12, HCMC frame 7): the problem looks specific to the GUNW screens of
  track 155, not to the dawn passes. **Review gate:** a per-track switch (`ionosphere` off for asc 155), or keep all
  and remove the plane (`deramp = "plane"`, as HCMC now).
