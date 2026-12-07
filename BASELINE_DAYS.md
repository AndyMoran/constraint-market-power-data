# Baseline winter 2025–26 by day: an exploratory description

*For a reader of the baseline results who wants to know when the scored half-hours fell and how long they lasted. Written 7 December 2026, after the freeze and after the baseline was read (`PLAN.md` §14). Everything here is description found after the results were seen. None of it is a test, and the scoring run in April does not depend on it.*

The baseline's results for SEIMPPR23 rest mostly on one day. All 49 scored half-hours fall on 6 days, and 17 December 2025 holds 28 of them in one unbroken 14-hour stretch. All 9 half-hours in which the three largest gas portfolios were jointly pivotal with batteries counted fall on that day.

Every figure is from `python -m cmpd.describe --window baseline`: SEIMPPR23, main run, lead-party portfolios, Enfield inside. Every figure is conditional on the day-ahead near-limit forecast, on R as the stand-in for relief needed, and on Gate 0's side assignment (`PLAN.md` §5). Times are UTC, which is UK time in winter.

## 1. When the scored half-hours fell

| Day | Near-limit | Scored | R below 1 MWh | Three jointly pivotal, V0 | Three jointly pivotal, V1 | SEIMP cost above zero |
|---|---|---|---|---|---|---|
| 11 Dec 2025 | 13 | 2 | 11 | 0 | 0 | no |
| 13 Dec 2025 | 13 | 4 | 9 | 0 | 0 | yes |
| 17 Dec 2025 | 28 | 28 | 0 | 11 | 9 | yes |
| 6 Jan 2026 | 23 | 8 | 15 | 7 | 0 | yes |
| 26 Jan 2026 | 7 | 6 | 1 | 1 | 0 | yes |
| 29 Jan 2026 | 10 | 1 | 9 | 0 | 0 | yes |
| 19 other days | 87 | 0 | 87 | 0 | 0 | 4 of 19 |
| **Total** | **181** | **49** | **132** | **19** | **9** | **13 days** |

No single gas portfolio was pivotal on any day. Four days had a SEIMP cost above zero and no near-limit half-hour. The SEIMP mark is `PROVISIONAL: GROUP MAPPING` until NESO confirms that SEIMP covers SEIMPPR23 (`PLAN.md` §5.1).

- **The forecast and the cost record often disagree.** 25 days had a near-limit half-hour; 9 of them had a SEIMP cost above zero. On 27 November (15 near-limit half-hours) and 19 December (20), NESO accepted under 1 MWh inside the boundary in every half-hour and recorded no SEIMP cost.
- **Near-limit half-hours concentrate in midwinter.** 170 of 181 fall between 27 November and 29 January.

## 2. How long each stretch lasted

| Day | Stretch (UTC) | Half-hours |
|---|---|---|
| 11 Dec 2025 | 05:00–05:30 | 2 |
| 13 Dec 2025 | 21:00–22:30 | 4 |
| 17 Dec 2025 | 05:00–18:30 | 28 |
| 6 Jan 2026 | 18:30–22:00 | 8 |
| 26 Jan 2026 | 16:30–18:00 | 4 |
| 26 Jan 2026 | 19:00–19:30 | 2 |
| 29 Jan 2026 | 09:30 | 1 |

A stretch is a run of scored half-hours each starting 30 minutes after the last. The times give the start of the first and last half-hour.

## 3. What decided the joint result on the two main days

The three largest gas portfolios are jointly pivotal when every other portfolio's offered energy, added up, is below R (`PLAN.md` §5.5).

- **17 December.** R was 467 to 470 MWh per half-hour from 13:30 to 17:00. Over the day, the offered energy of everyone outside the three largest fell from 615 MWh to about 100 MWh with batteries left out. Battery offers stayed between 159 and 276 MWh per half-hour. With batteries counted, the rest offered 304 to 456 MWh from 13:30 to 17:30, below R in all 9 of those half-hours.
- **6 January.** R held at 240 MWh from 19:00 to 21:30. Everyone outside the three largest offered 120 to 194 MWh without batteries, below R in 7 half-hours. Battery offers of 166 to 175 MWh took the rest to 288 to 368 MWh, above R in every half-hour.

Battery offers were of similar size on both days. What differed was R: 470 MWh on 17 December, 240 MWh on 6 January.

**What this does not show.** Under V1 last winter, each battery counts the smaller of its offer headroom and MEL × 0.5 h in each half-hour, because no battery had MDO before 25 June 2026 (`PLAN.md` §5.6). Nothing links one half-hour's battery energy to the next. On 17 December battery offers sum to about 5,500 MWh across 28 half-hours, and no public record says whether the batteries held that much energy (Part 1, row 2a). The description does not say why NESO accepted any action, or that SEIMPPR23 bound on any day.

---

Contains BMRS data © Elexon Limited copyright and database right 2025–2026. Supported by National Energy SO Open Data.
