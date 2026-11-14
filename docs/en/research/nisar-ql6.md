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
