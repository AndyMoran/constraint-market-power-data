# Event audit: worked examples, method window

*For a reviewer checking the event-audit method (`PLAN.md` §5.7) before the freeze. Draft for Part 1's addendum. Run 3 December 2026 on winter 2024–25 (6 November 2024 to 31 March 2025), behind SEIMPPR23.*

The method found 157 events and 2 unexplained by the headline rule in the method window. That is inside the first prediction's 90% intervals for both counts, but the headline count sits close to its low end. Four events checked by hand found three faults in the code, all fixed before these counts were made. Every count here is conditional on the near-limit forecast, the system-action flag as the proxy for relief actions, and Gate 0's side assignment (`PLAN.md` §5.1–5.2, §5.4).

Terms are `PLAN.md` §5.7's. An *event* is a half-hour *t* and a gas unit *p* with a flagged offer acceptance in force in *t* above its PN. In the same half-hour, at least one relief-side battery *b* offered and had no acceptance of any kind. Times are UTC unless marked local.

## 1. Counts

The primary run, with Enfield counted inside, gives these counts. Source: `data/interim/event_audit/summary.json` from `python -m cmpd.event_audit run`, at commit aea72fc plus patch 0025.

| Count | Value |
|---|---|
| Half-hours with a forecast row | 6,459 |
| Near-limit half-hours | 197 (3.05%) |
| Half-hours with at least one event | 73 |
| Events (*t*, *p*) | 157 |
| Event–battery pairs (*t*, *p*, *b*) | 859 |
| Unexplained, headline rule | 2 (cannot be tested: 2) |
| Unexplained, pooled rule | 2 (cannot be tested: 4) |
| Events with a peaker as *p* | 0 |

Each explanation's result, ruled out if any one passed-over battery rules it out:

| Test | Ruled out | Not ruled out | Cannot be tested |
|---|---|---|---|
| E1 cheaper battery | 108 | 45 | 4 |
| E2 gas already committed | 79 | 18 | 60 |
| E3 battery headroom | 15 | 142 | 0 |
| E4 battery declared energy | 15 | 142 | 0 |

E5, E6 and E8 cannot be tested. E7's day mark is not yet computed: NESO's Constraint Breakdown has not been pulled.

The labelled runs:

| Run | Events | Headline | Pooled |
|---|---|---|---|
| Primary, Enfield inside | 157 | 2 | 2 |
| Primary, Enfield outside | 155 | 1 | 1 |
| Mixed gas and storage as gas | 157 | 2 | 2 |
| PV hybrids left out | 157 | 2 | 2 |
| No plant type counted as battery | 157 | 2 | 2 |
| Flagged acceptance covering *t* | 218 | 1 | 1 |
| Unflagged acceptances included | 539 | 4 | 4 |

The mixed, PV and untyped runs change nothing. Thurrock is never *p* in an event, no PV hybrid is ever passed over, and Hutton adds pairs but no unexplained event. Each run's Enfield-outside twin is in `summary.json`.

## 2. What limits the count: battery size

Battery headroom, not price, keeps the headline count low. E1 is ruled out in 108 of 157 events: some idle battery offered below the gas unit's accepted price. E3 is ruled out in 15: an idle battery's offered headroom in *t* covered the gas unit's energy in *t*. The median gas energy in an event is 149 MWh. The median battery headroom in a pair is 3.0 MWh, and the largest is 38.8 MWh.

Only 8 of the 20 relief-side batteries are ever passed over in an event. By number of pairs they are E_TOLLB-1 (152 pairs), T_RICHB-2 (130), T_RICHB-1 (124), E_CONTB-1 (107), E_BROAB-1 (95), T_KEMB-1 (86), E_CLAYB-1 (85) and E_CLAYB-2 (80). In every event half-hour, each of the other 12 had no offer pair above zero or had an acceptance.

Events concentrate in the winter's middle months: 3 half-hours in November, 12 in December, 19 in January, 30 in February and 9 in March. Damhead Creek (T_DAMC-1) is *p* in 56 events and Shoreham (E_SHOS-1) in 47.

## 3. Four events checked by hand

Each event's raw rows were taken from the saved BMRS and NESO files in `data/raw/method_window/` and read line by line.

### 3.1 Enfield, 4 March 2025, 22:00 (settlement period 45): a headline event that rests on one rule

Enfield is *p* in a headline event only because NESO replaced its flagged acceptances with unflagged ones. Enfield's PN fell to zero by 21:44; NESO kept it running. Acceptance 167913 (flagged, issued 21:18) held it at 250 MW from 21:35 and ramped it to zero by 22:30. Acceptance 167915 (flagged, issued 21:41) held 250 MW from 22:05 to 22:35. Later unflagged acceptances, 167917 (issued 21:43) and 167919 (issued 22:03), cover most of the half-hour at 250 to 435 MW.

Under the BSC, the highest-numbered acceptance sets the level at each instant. So the flagged acceptances are in force for about two minutes of *t*, 22:04 to 22:06, and Enfield's flagged energy in *t* is 8.3 MWh. Battery E_CLAYB-2 was charging (PN −37 MW), offered 37 MW at £93/MWh against Enfield's £117.50/MWh, and had 38.8 MWh of headroom. It rules out E1, E3 and E4 alone, and E2 is ruled out, so the event is unexplained by the headline rule.

If energy counts while any flagged acceptance covers the instant, Enfield's energy in *t* is 179.2 MWh and no battery covers it. The event then has E3 and E4 not ruled out. That is why the covering run exists (§5, choice 2).

### 3.2 Damhead Creek, 17 January 2025, 11:00 (period 23): the typical event

This event shows why most events stay explained: the cheaper batteries are too small. Damhead's PN is zero all day. NESO ran it on back-to-back flagged acceptances at 480 MW, one per half-hour, each issued about an hour ahead (167242, issued 10:01, covers *t*). Unflagged 167245 and 167246 raised it to 540 MW from 11:07 to 11:23. Flagged energy in *t* is 112.0 MWh; under the covering rule it is 253.0 MWh.

Damhead's highest accepted offer price in *t* is £154.90/MWh. Eight batteries were passed over. Only T_KEMB-1 offered below that, at £147.61/MWh, and its headroom was zero: its PN was at or above its MEL. The other seven offered £164 to £257/MWh, with up to 24.5 MWh of headroom. E2 cannot be tested: Damhead rose from zero under an acceptance, and it published no MNZT in the window.

### 3.3 Medway, 13 January 2025, 16:00 (period 33): E2 not ruled out

Medway was inside its minimum run time, so a battery could not have replaced it. Medway rose from zero at 13:49 under flagged acceptance 130502 (issued 12:30). Successive flagged acceptances stepped it up to 170 MW by 16:14. The MNZT Medway had notified before 12:30 was 480 minutes (notified 12 January, 19:17), so the run could not end before 21:49. *t* starts at 16:00, inside that run. Medway's MNZT notices in the window are 360, 480 or 600 minutes.

### 3.4 Damhead Creek, 29 November 2024, 18:30 (period 38): E2 cannot be tested

The event shows the commonest reason E2 cannot be tested: no MNZT. Damhead had run at 480 MW since at least 16:46 on unflagged acceptances; flagged 165217 (issued 17:31) and later ones cover *t*. Its energy in *t* is 240.0 MWh under either rule. Damhead published no MNZT in the window, so whether *t* lies inside a minimum run cannot be tested. MNZT is missing in 60 of the 157 events, and 34 of 40 MNZT requests in the window returned no rows.

## 4. Sign convention, one period per group

Both groups' forecasts are positive and near or above positive limits in event half-hours, as Gate 0's arrows require (§5.1). At 22:00 local on 4 March 2025, SEIMPPR23's forecast flow is 6,515 MW against a 5,800 MW limit (112%), and FLOWSTH's is 12,375 MW against 10,100 MW (123%). Near-limit uses positive flow at or above 98% of a positive limit, so both half-hours qualify. Nothing seen contradicts the sign fixed at Gate 0.

## 5. Method choices, confirmed or changed

| # | Choice | Result of the worked examples |
|---|---|---|
| 1 | The forecast time field is the half-hour's start, local time | Kept. PROVISIONAL: no NESO document seen says so; a NESO data dictionary or reply would settle it |
| 2 | The highest-numbered acceptance sets the level at each instant (BSC) | Kept for the main count. A labelled run counts energy while any flagged acceptance covers the instant; Andy chose this on 3 December 2026 after §3.1 |
| 3 | MEL at an instant is the latest notice made by that instant | Changed (patch 0023). MELS arrive as short rolling notices made 0–7 minutes ahead; reading MEL at the half-hour's start missed 34–43% of instants |
| 4 | An unknown input gives "cannot be tested", never zero | Changed (patch 0023). Headline and pooled now take three results; pooled had treated unknown headroom as zero |
| 5 | E2's rise from zero is found on *p*'s instructed level | Changed (patch 0024). Walking back over PN alone showed Damhead rising afresh each half-hour (§3.2); the code now walks back up to 24 hours over the level in force |
| 6 | Energy is integrated in 10-second steps at their midpoints | Kept. BMRS times are whole minutes, so each step lies in one linear segment and is exact, except where a level crosses PN inside a step |
| 7 | A gas step smaller than the 0.5 MWh energy tolerance counts as an event | Open: see §6 |

## 6. Observations

**Tiny gas steps.** Three events have gas energy in *t* below 0.5 MWh, the tolerance for whole-MW rounding. One is a headline event: Sevington (E_SEVINGTN), 19 February 2025, 19:00, with 0.18 MWh at £178/MWh, against E_BROAB-1's offer at £138.43/MWh and 4.5 MWh of headroom. Whether such events are reported apart is Andy's choice before the freeze (choice 7).

**Offer prices of £9,999/MWh and above.** E_TOLLB-1 offered £99,999/MWh in 57 of its 152 pairs. E_BROAB-1, E_CONTB-1 and T_RICHB-1 offered £9,999 or £10,000/MWh at times, and E_CLAYB-2 £2,509.68/MWh in §3.4's half-hour. E1 handles these as written: a battery so priced never rules out E1. Why the units priced so is not known from public data (E8).

**A charging battery as the passed-over battery.** In §3.1, E_CLAYB-2 was charging and offered to stop. Headroom then runs from its negative PN up to MEL, so a 37 MW battery offers up to 74 MW of relief. 89 of 859 pairs have a battery with negative PN.

**Enfield kept running.** In §3.1, NESO held Enfield on after its PN had fallen to zero, partly under flagged acceptances. Enfield is *p* in 2 of the 157 events.

## 7. Against the first prediction

Both counts fall inside the first prediction's 90% intervals; the headline count sits near the low end. The first prediction is `predictions/event_audit_method_window.yaml` (commit 2188e11).

| Figure | Predicted, central (90% interval) | Method window |
|---|---|---|
| Events | 258 (36 to 1,343) | 157 |
| Unexplained, headline | 26 (1 to 312) | 2 |
| Unexplained, pooled | 39 (2 to 426) | 2 |

Stage by stage, against the low, central and high scenarios:

| Stage | Low / central / high | Method window |
|---|---|---|
| Near-limit share of row half-hours | 0.05 / 0.10 / 0.18 | 0.031, below low |
| Gas acceptance × passed-over battery | 0.075 / 0.20 / 0.385 | 0.37 (73 of 197), near high |
| Gas units per qualifying half-hour | 1.5 / 2.0 / 3.0 | 2.15 |
| E2 ruled out | 0.35 / 0.50 / 0.65 | 0.50 |
| E2 cannot be tested | 0.05 | 0.38 |
| E1 ruled out | 0.20 / 0.45 / 0.70 | 0.69 |
| E3 ruled out | 0.30 / 0.60 / 0.85 | 0.10, below low |
| Headline share of events | 0.031 / 0.10 / 0.23 | 0.013, below low |
| Enfield's share of events | 0.10 / 0.30 / 0.60 | 0.013, below low |
| Peaker share of events | 0.01 / 0.05 / 0.15 | 0, below low |

The first two stages missed in opposite directions and roughly cancelled. SEIMPPR23 was near its limit less often than in the low scenario. But a gas call with a passed-over battery came in a larger share of those half-hours. Battery size missed hardest: E3 is ruled out in a tenth of events, not three fifths. The gas steps are large, a median of 149 MWh. Missing MNZT was not foreseen: 38% of events cannot test E2, against 5% predicted. These lessons go into the second prediction (step 8).
